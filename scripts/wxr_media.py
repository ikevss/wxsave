# -*- coding: utf-8 -*-
"""wxr_media — 微信 4.x .dat 图片解密（v2.1 补全）

算法（2026-12-18 本机实测通过）：
  code   = MMKV 统计文件名 key_<code>_...statistic 里的数字（Windows: %APPDATA%/Tencent/xwechat/{net,ilink}/kvcomm）
  aeskey = md5(f"{code}{wxid_clean}").hexdigest()[:16] 作为 16 字节 ASCII 密钥（AES-128-ECB）
  xor    = code & 0xFF
  V2 文件: [6B 魔数 \x07\x08V2\x08\x07][u32 aes_size][u32 xor_size][1B flag]
           + AES-ECB(密文, aes_size) + 16 字节分隔 + XOR(尾, xor_size)
  仅用于本机本人账号；不外传。
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import struct
from collections import Counter

V2_MAGIC = b"\x07\x08V2\x08\x07"
V1_MAGIC = b"\x07\x08V1\x08\x07"

SIGS = [
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF8", "gif"),
    (b"wxgf", "wxgf"),
]


def _magic_ext(blob: bytes):
    for m, e in SIGS:
        if blob.startswith(m):
            return e
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "webp"
    return None


def clean_wxid(wxid: str) -> str:
    """wxid_demo123_da88 -> wxid_demo123"""
    parts = (wxid or "").split("_")
    if wxid.startswith("wxid_") and len(parts) >= 3:
        return "_".join(parts[:2])
    return wxid


def derive_media_key(code: str, wxid: str):
    key = hashlib.md5((str(code) + clean_wxid(wxid)).encode("utf-8")).hexdigest()[:16].encode("ascii")
    return key, (int(code) & 0xFF)


def find_codes():
    """从 MMKV statistic 文件名提取 code 候选（按出现频次）。"""
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    bases = [
        os.path.join(appdata, "Tencent", "xwechat", "net", "kvcomm"),
        os.path.join(appdata, "Tencent", "xwechat", "ilink", "kvcomm"),
        os.path.join(appdata, "Tencent", "WeChat", "kvcomm"),
        os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Tencent", "xwechat", "net", "kvcomm"),
        os.path.join(os.path.expanduser("~"), "Library", "Containers", "com.tencent.xinWeChat", "Data",
                     "Library", "Application Support", "com.tencent.xinWeChat", "net", "kvcomm"),
    ]
    cnt = Counter()
    for b in bases:
        for f in glob.glob(os.path.join(b, "key_*.statistic")):
            m = re.match(r"key_(\d+)_", os.path.basename(f))
            if m:
                cnt[m.group(1)] += 1
    codes = [c for c, _ in cnt.most_common() if c != "0"]
    if "0" in cnt:
        codes.append("0")
    return codes


def iter_dat_files(account_dir: str, max_dirs: int = 40):
    """遍历 msg/attach/<md5>/<YYYY-MM>/Img 下的 .dat（不做全盘 walk）。"""
    attach = os.path.join(account_dir, "msg", "attach")
    if not os.path.isdir(attach):
        return
    for h in sorted(os.listdir(attach))[:max_dirs]:
        hd = os.path.join(attach, h)
        if not os.path.isdir(hd):
            continue
        for ym in sorted(os.listdir(hd), reverse=True)[:2]:
            img = os.path.join(hd, ym, "Img")
            if not os.path.isdir(img):
                continue
            for f in os.listdir(img):
                if f.lower().endswith(".dat"):
                    yield os.path.join(img, f)


def verify_v2_head(path: str, aes_key: bytes) -> bool:
    """解密 V2 头部前 16 字节，检查图像魔数。"""
    try:
        with open(path, "rb") as fh:
            d = fh.read(64)
        if len(d) < 31 or d[:6] != V2_MAGIC:
            return False
        from Crypto.Cipher import AES
        pt = AES.new(aes_key, AES.MODE_ECB).decrypt(d[15:31])
        return _magic_ext(pt) is not None
    except Exception:
        return False


def decrypt_v2(data: bytes, aes_key: bytes, xor_key: int):
    if len(data) < 31 or data[:6] != V2_MAGIC:
        return None, None
    aes_size, xor_size = struct.unpack("<II", data[6:14])
    aes_part = data[15:15 + aes_size]
    if len(aes_part) < aes_size:
        return None, None
    from Crypto.Cipher import AES
    pt_aes = AES.new(aes_key, AES.MODE_ECB).decrypt(aes_part)
    tail = data[15 + aes_size + 16: 15 + aes_size + 16 + xor_size]
    pt_xor = bytes(b ^ xor_key for b in tail)
    out = pt_aes + pt_xor
    ext = _magic_ext(out)
    return (out, ext) if ext else (None, None)


def decrypt_v0(data: bytes):
    """无头（V0）：整文件单字节 XOR，用已知图像签名反推 xor 字节。"""
    for sig, ext in [(b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF8", "gif")]:
        xk = data[0] ^ sig[0]
        if all((b ^ xk) == s for b, s in zip(data[:len(sig)], sig)):
            out = bytes(b ^ xk for b in data)
            if _magic_ext(out):
                return out, ext
    return None, None


def find_media_key(account_dir: str, wxid: str, max_samples: int = 8):
    """枚举 code 候选 → 推导 → 用样本 .dat 头部验签，返回最佳 {code,aes_key,xor_key,hits,tested}。"""
    samples = []
    for p in iter_dat_files(account_dir, max_dirs=60):
        try:
            with open(p, "rb") as fh:
                if fh.read(6) == V2_MAGIC:
                    samples.append(p)
        except Exception:
            pass
        if len(samples) >= max_samples:
            break
    if not samples:
        return None
    best = None
    for code in find_codes():
        aes, xox = derive_media_key(code, wxid)
        hits = sum(1 for p in samples if verify_v2_head(p, aes))
        if hits and (best is None or hits > best["hits"]):
            best = {"code": code, "aes_key": aes.decode("ascii"), "xor_key": xox,
                    "hits": hits, "tested": len(samples), "samples": samples[:3]}
        if hits == len(samples):
            break
    return best


def decrypt_media_dir(account_dir: str, out_dir: str, media_key: dict, limit: int = 50,
                      recent_days: int = 0):
    """解密最近的 .dat 图片到 out_dir。返回统计。"""
    import time
    os.makedirs(out_dir, exist_ok=True)
    aes = media_key["aes_key"].encode("ascii")
    xox = int(media_key["xor_key"])
    cutoff = (time.time() - recent_days * 86400) if recent_days else 0
    stats = {"scanned": 0, "ok": 0, "fail": 0, "by_ext": {}, "saved": 0}
    out_files = []
    files = []
    for p in iter_dat_files(account_dir, max_dirs=120):
        try:
            if cutoff and os.path.getmtime(p) < cutoff:
                continue
            files.append((os.path.getmtime(p), p))
        except Exception:
            pass
    files.sort(reverse=True)
    for _mt, p in files:
        if limit and stats["scanned"] >= limit:
            break
        stats["scanned"] += 1
        try:
            data = open(p, "rb").read()
        except Exception:
            stats["fail"] += 1
            continue
        out = ext = None
        if data[:6] == V2_MAGIC:
            out, ext = decrypt_v2(data, aes, xox)
        elif data[:6] == V1_MAGIC:
            out, ext = None, None  # V1 极少见，未处理
        else:
            out, ext = decrypt_v0(data)
        if out is None:
            stats["fail"] += 1
            continue
        base = os.path.basename(p)[:-4]
        dst = os.path.join(out_dir, f"{base}.{ext}")
        with open(dst, "wb") as fh:
            fh.write(out)
        stats["ok"] += 1
        stats["by_ext"][ext] = stats["by_ext"].get(ext, 0) + 1
        out_files.append(dst)
    stats["saved"] = len(out_files)
    return stats, out_files
