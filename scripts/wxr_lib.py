# -*- coding: utf-8 -*-
"""wxr_lib - 微信 4.x 本地数据只读读取核心库

Windows 已实测（微信 4.2.0.53）；macOS 的密钥提取为兼容代码路径，未实测。
所有操作只读源数据库，不修改微信任何原始数据。
"""
from __future__ import annotations

import csv
import datetime
import glob
import hashlib
import hmac as hmac_mod
import html
import json
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import time

import wxr_brand as BR

# ---------------------------------------------------------------- 常量
PAGE_SZ = 4096
SALT_SZ = 16
KEY_SZ = 32
IV_SZ = 16
HMAC_SZ = 64
RESERVE_SZ = 80
SQLITE_HDR = b"SQLite format 3\x00"

SYSTEM_IDS = {
    "notifymessage", "qmessage", "filehelper", "weixin", "medianote",
    "fmessage", "newsapp", "qqmail", "floatbottle", "weibo",
}

LOCAL_TYPES = {1: "文本", 3: "图片", 34: "语音", 43: "视频", 47: "表情", 49: "链接/文件", 10000: "系统"}


def now_ts() -> int:
    return int(time.time())


def now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def fmt_ts(ts) -> str:
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""


def ensure_dir(p: str) -> str:
    os.makedirs(p, exist_ok=True)
    return p


def default_workdir() -> str:
    return os.path.join(os.path.expanduser("~"), ".wxsave")


def vendor_dir() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")


def norm_rel(p: str) -> str:
    return p.replace("\\", "/")


def ro_conn(path: str):
    """只读打开 sqlite；路径做 URI 转义（含 # ? 空格等特殊字符也安全）。"""
    from urllib.parse import quote
    return sqlite3.connect("file:" + quote(path.replace("\\", "/"), safe="/") + "?mode=ro", uri=True)


# ================================================================ 发现账号 / 数据目录

def _candidate_patterns():
    home = os.path.expanduser("~")
    pats = [
        os.path.join(home, "Documents", "xwechat_files", "*", "db_storage"),
        os.path.join(home, "Documents", "WeChat Files", "*", "db_storage"),
    ]
    if sys.platform == "win32":
        for d in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            root = d + ":\\"
            if os.path.isdir(root):
                pats.append(os.path.join(root, "xwechat_files", "*", "db_storage"))
    elif sys.platform == "darwin":
        pats += [
            os.path.join(home, "Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage"),
            os.path.join(home, "Library/Containers/com.tencent.xinWeChat/Data/Library/Application Support/com.tencent.xinWeChat/*/db_storage"),
            os.path.join(home, "Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage"),
        ]
    return pats


def find_db_storages(extra: str | None = None):
    """扫描本机 xwechat_files 下的 db_storage 候选，按最近修改时间倒序。"""
    paths = []
    if extra:
        paths.append(os.path.expanduser(extra))
    if os.environ.get("WECHAT_DB_STORAGE"):
        paths.append(os.path.expanduser(os.environ["WECHAT_DB_STORAGE"]))
    for pat in _candidate_patterns():
        try:
            paths.extend(glob.glob(pat))
        except Exception:
            pass

    seen, out = set(), []
    for p in paths:
        p = os.path.abspath(p)
        if p in seen:
            continue
        seen.add(p)
        if not os.path.isdir(p):
            continue
        if not os.path.exists(os.path.join(p, "contact", "contact.db")):
            continue
        mt = 0.0
        for rel in ("contact/contact.db", "session/session.db", "sns/sns.db",
                    "message/message_5.db", "message/message_0.db"):
            fp = os.path.join(p, *rel.split("/"))
            if os.path.exists(fp):
                mt = max(mt, os.path.getmtime(fp))
        acct_dir = os.path.basename(os.path.dirname(p))
        m = re.match(r"^(wxid_[0-9A-Za-z]+)", acct_dir) or re.match(r"^([0-9A-Za-z-]+)", acct_dir)
        account_id = m.group(1) if m else acct_dir
        out.append({
            "path": p,
            "account_dir": acct_dir,
            "account_id": account_id,
            "mtime": mt,
            "last_active": fmt_ts(mt) if mt else "",
            "looks_active": bool(mt and (time.time() - mt < 3 * 86400)),
        })
    out.sort(key=lambda x: -x["mtime"])
    return out


def pick_db_storage(extra: str | None = None, account: str | None = None):
    """选择当前登录账号的 db_storage；返回候选里最近的（或按 account 过滤）。"""
    cands = find_db_storages(extra)
    if account:
        cc = [c for c in cands if account.lower() in c["account_dir"].lower() or account.lower() in c["path"].lower()]
        if cc:
            cands = cc
    if not cands:
        raise SystemExit(
            "未找到微信 4.x 数据目录（.../xwechat_files/<账号>/db_storage）。\n"
            "请确认微信已登录过，或用 --db-storage 手动指定路径。"
        )
    return cands[0], cands


# ================================================================ SQLCipher 4 解密

def _aes_cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    from Crypto.Cipher import AES
    return AES.new(key, AES.MODE_CBC, iv).decrypt(data)


def verify_page1(enc_key: bytes, page1: bytes) -> bool:
    """用第 1 页 HMAC-SHA512 校验密钥是否正确。"""
    if len(page1) < PAGE_SZ:
        return False
    salt = page1[:SALT_SZ]
    mac_salt = bytes(b ^ 0x3A for b in salt)
    mac_key = hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=KEY_SZ)
    hmac_data = page1[SALT_SZ: PAGE_SZ - RESERVE_SZ + IV_SZ]
    stored = page1[PAGE_SZ - HMAC_SZ:PAGE_SZ]
    hm = hmac_mod.new(mac_key, hmac_data, hashlib.sha512)
    hm.update(struct.pack("<I", 1))
    return hmac_mod.compare_digest(hm.digest(), stored)


def decrypt_page(enc_key: bytes, page: bytes, pgno: int) -> bytes:
    """解密 SQLCipher4 的一页，返回明文页（尾部 80 字节补零）。"""
    iv = page[PAGE_SZ - RESERVE_SZ: PAGE_SZ - RESERVE_SZ + IV_SZ]
    if pgno == 1:
        enc = page[SALT_SZ: PAGE_SZ - RESERVE_SZ]
        return bytes(SQLITE_HDR + _aes_cbc_decrypt(enc_key, iv, enc) + b"\x00" * RESERVE_SZ)
    enc = page[: PAGE_SZ - RESERVE_SZ]
    return _aes_cbc_decrypt(enc_key, iv, enc) + b"\x00" * RESERVE_SZ


def decrypt_database(src: str, dst: str, enc_key: bytes) -> int:
    """解密一个 .db 到 dst；返回页数；密钥/格式错误抛异常。"""
    size = os.path.getsize(src)
    total = size // PAGE_SZ + (1 if size % PAGE_SZ else 0)
    with open(src, "rb") as fin:
        page1 = fin.read(PAGE_SZ)
    if len(page1) < PAGE_SZ:
        raise ValueError("文件太小: " + src)
    if not verify_page1(enc_key, page1):
        raise ValueError("HMAC 校验失败（密钥不对）: " + src)
    ensure_dir(os.path.dirname(os.path.abspath(dst)))
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        for pgno in range(1, total + 1):
            page = fin.read(PAGE_SZ)
            if len(page) < PAGE_SZ:
                if not page:
                    break
                page = page + b"\x00" * (PAGE_SZ - len(page))
            fout.write(decrypt_page(enc_key, page, pgno))
    return total


def _key_for_rel(keys: dict, rel: str):
    rel = norm_rel(rel)
    if rel in keys:
        return keys[rel]
    # 兼容用 basename 匹配（仅当唯一）
    base = os.path.basename(rel)
    hits = [k for k in keys if os.path.basename(k) == base]
    if len(hits) == 1:
        return keys[hits[0]]
    return None


def decrypt_all(db_storage: str, keys: dict, out_dir: str):
    """把 db_storage 下所有 .db 解密到 out_dir。返回 (ok, fail, skipped, total_bytes)。"""
    ensure_dir(out_dir)
    ok = fail = skipped = total_bytes = 0
    for dp, _dn, fn in os.walk(db_storage):
        for f in sorted(fn):
            if not f.endswith(".db"):
                continue
            src = os.path.join(dp, f)
            rel = norm_rel(os.path.relpath(src, db_storage))
            kinfo = _key_for_rel(keys, rel)
            if not kinfo:
                skipped += 1
                continue
            dst = os.path.join(out_dir, *rel.split("/"))
            try:
                encrypt_key = bytes.fromhex(kinfo["enc_key"])
                decrypt_database(src, dst, encrypt_key)
                ok += 1
                total_bytes += os.path.getsize(src)
            except Exception as e:
                fail += 1
                print(f"  [FAIL] {rel}: {e}")
    return ok, fail, skipped, total_bytes


def replay_wal(db_storage: str, dec_dir: str, keys: dict):
    """把 .db-wal 里的有效帧（salt 匹配当前 WAL 头）解密后回放到明文库。

    WAL 帧格式: 24 字节头(pgno, dbsize, salt1, salt2, chk1, chk2) + page_size 数据。
    同一页出现多次取最后一帧。
    """
    files = pages_total = 0
    for rel, kinfo in keys.items():
        src = os.path.join(db_storage, *norm_rel(rel).split("/"))
        wal = src + "-wal"
        dst = os.path.join(dec_dir, *norm_rel(rel).split("/"))
        if not (os.path.exists(wal) and os.path.exists(dst)):
            continue
        if os.path.getsize(wal) < 32:
            continue
        enc = bytes.fromhex(kinfo["enc_key"])
        pages = {}
        try:
            with open(wal, "rb") as f:
                hdr = f.read(32)
                magic, ver, psz, ckpt = struct.unpack(">4I", hdr[:16])
                hs1, hs2 = struct.unpack(">II", hdr[16:24])
                if psz != PAGE_SZ:
                    # 页大小非 4096：帧布局不同，强行解析会错位，宁可不回放
                    print(f"  [WAL] {rel}: 页大小 {psz} != {PAGE_SZ}，跳过回放（主库内容不受影响）")
                    pages = {}
                else:
                    while True:
                        fh = f.read(24)
                        if len(fh) < 24:
                            break
                        pgno, dbsize, s1, s2, c1, c2 = struct.unpack(">6I", fh)
                        data = f.read(psz)
                        if len(data) < psz:
                            break
                        if pgno >= 1 and s1 == hs1 and s2 == hs2:
                            pages[pgno] = data
        except Exception:
            continue
        if not pages:
            continue
        try:
            with open(dst, "r+b") as f:
                for pgno, data in pages.items():
                    f.seek((pgno - 1) * PAGE_SZ)
                    f.write(decrypt_page(enc, data, pgno))
            files += 1
            pages_total += len(pages)
        except Exception:
            pass
    return files, pages_total


# ================================================================ 密钥提取

def load_keys_file(path: str, db_storage: str | None = None) -> dict:
    """读取 keys.json；支持三种格式：本库格式、{rel: hex}、[hex, ...]（需 db_storage 用于 HMAC 匹配）。"""
    raw = json.load(open(path, encoding="utf-8"))
    out = {}
    if isinstance(raw, dict):
        if any(isinstance(v, dict) and "enc_key" in v for v in raw.values()):
            for k, v in raw.items():
                if isinstance(v, dict) and v.get("enc_key"):
                    out[norm_rel(k)] = {"enc_key": v["enc_key"], "salt": v.get("salt", ""),
                                         "size_mb": v.get("size_mb")}
        else:
            for k, v in raw.items():
                if isinstance(v, str) and len(v.strip()) >= 64:
                    h = v.strip().lstrip("x").strip("'")
                    if len(h) >= 64:
                        out[norm_rel(k)] = {"enc_key": h[:64]}
        return out
    if isinstance(raw, list):
        hexes = []
        for x in raw:
            s = str(x).strip().lstrip("x").strip("'")
            if len(s) >= 64:
                hexes.append(s[:64])
        if not db_storage:
            raise SystemExit("keys 文件是纯 hex 列表，需同时提供 --db-storage 做 HMAC 匹配")
        out = match_hex_keys_to_dbs(db_storage, hexes)
        return out
    raise SystemExit("无法识别的 keys 文件格式: " + path)


def match_hex_keys_to_dbs(db_storage: str, hex_keys: list[str]) -> dict:
    """用 HMAC 逐个尝试，把 hex 密钥匹配到对应 db。"""
    dbs = []
    for dp, _dn, fn in os.walk(db_storage):
        for f in fn:
            if f.endswith(".db"):
                dbs.append(os.path.join(dp, f))
    matched = {}
    for p in dbs:
        try:
            with open(p, "rb") as fh:
                p1 = fh.read(PAGE_SZ)
        except Exception:
            continue
        for hk in hex_keys:
            try:
                if verify_page1(bytes.fromhex(hk), p1):
                    rel = norm_rel(os.path.relpath(p, db_storage))
                    matched[rel] = {"enc_key": hk}
                    break
            except Exception:
                continue
    return matched


def _save_keys_normalized(keys: dict, path: str):
    json.dump(keys, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def extract_keys_windows(db_storage: str, keys_path: str) -> dict:
    """Windows: 调 wcdb-key-tool 只读扫描 Weixin.exe 内存（Config.Cipher）取密钥。"""
    tool = os.path.join(vendor_dir(), "wcdb_key_tool_windows.py")
    if not os.path.exists(tool):
        raise SystemExit("缺 vendor/wcdb_key_tool_windows.py")
    cmd = [sys.executable, tool, "extract", "--db-dir", db_storage, "--output", keys_path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    out = (r.stdout or "") + (r.stderr or "")
    tail = "\n".join(out.strip().splitlines()[-12:])
    print(tail)
    if not os.path.exists(keys_path):
        raise SystemExit("未能获取本地库凭据：客户端需处于登录/运行状态，详见上方输出。")
    keys = load_keys_file(keys_path)
    _save_keys_normalized(keys, keys_path)
    return keys


# --- macOS 尽力而为的内存扫描（未实测） ----------------------------------

def _macos_raw_key_candidates():
    """读 Weixin 进程内存，搜 x'<64~96 hex>' 形式密钥。失败/无权限返回 []。"""
    import ctypes
    import subprocess
    libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    try:
        pids = subprocess.run(["pgrep", "-x", "Weixin"], capture_output=True, text=True).stdout.split()
        if not pids:
            pids = subprocess.run(["pgrep", "-f", "Weixin.app/Contents/MacOS"], capture_output=True,
                                  text=True).stdout.split()
        if not pids:
            return []
        pid = int(pids[0])
    except Exception:
        return []
    try:
        mach_task_self_ = ctypes.c_uint.in_dll(libc, "mach_task_self_")
    except Exception:
        return []
    task = ctypes.c_uint(0)
    kr = libc.task_for_pid(mach_task_self_.value, ctypes.c_int(pid), ctypes.byref(task))
    if kr != 0:
        print("  [macOS] task_for_pid 失败 (", kr, ")：需 root 或 SIP 调整，见 references/platform_mac.md")
        return []

    class RegionInfo(ctypes.Structure):
        _fields_ = [("protection", ctypes.c_uint32), ("max_protection", ctypes.c_uint32),
                    ("inheritance", ctypes.c_uint32), ("shared", ctypes.c_int32),
                    ("reserved", ctypes.c_int32), ("offset", ctypes.c_uint64),
                    ("size", ctypes.c_uint64), ("behavior", ctypes.c_int32),
                    ("user_wired_count", ctypes.c_uint16)]

    P = ctypes.c_uint64
    out_hex = set()
    addr = ctypes.c_uint64(0)
    CHUNK = 16 * 1024 * 1024
    while True:
        size = ctypes.c_uint64(0)
        info = RegionInfo()
        cnt = ctypes.c_uint(ctypes.sizeof(info) // 4)
        obj = ctypes.c_uint(0)
        kr = libc.mach_vm_region(task, ctypes.byref(addr), ctypes.byref(size), 9,
                                 ctypes.byref(info), ctypes.byref(cnt), ctypes.byref(obj))
        if kr != 0:
            break
        region_size = size.value
        if region_size == 0:
            break
        readable = bool(info.protection & 1)
        if readable and region_size <= 2 * 1024 ** 3:
            offset = 0
            while offset < region_size:
                n = min(CHUNK, region_size - offset)
                buf = ctypes.create_string_buffer(n)
                got = ctypes.c_uint64(0)
                kr2 = libc.mach_vm_read_overwrite(task, addr.value + offset, ctypes.c_uint64(n),
                                                  buf, ctypes.byref(got))
                if kr2 == 0 and got.value:
                    data = buf.raw[: got.value]
                    for m in re.finditer(rb"x'([0-9a-fA-F]{64,96})'", data):
                        s = m.group(1).decode()
                        out_hex.add(s[:64])
                offset += n
        addr.value += region_size
    return list(out_hex)


def extract_keys_macos(db_storage: str, keys_path: str) -> dict:
    """macOS: 内存扫描（未实测；4.1+ 可能扫不到），按 HMAC 匹配到各 db。"""
    print("[macOS] 尝试自动获取本地库凭据（未实测，4.1+ 版本可能失败）...")
    hexes = _macos_raw_key_candidates()
    print(f"  候选密钥: {len(hexes)}")
    keys = match_hex_keys_to_dbs(db_storage, hexes) if hexes else {}
    if not keys:
        raise SystemExit(
            "macOS 未能自动取到密钥。\n"
            "可改用 --keys-file 手动提供密钥（见 references/platform_mac.md），\n"
            "或使用公开工具（如 wx_key / wxdump 等）导出 keys 后传入。"
        )
    _save_keys_normalized(keys, keys_path)
    return keys


def extract_keys(db_storage: str, keys_path: str) -> dict:
    ensure_dir(os.path.dirname(os.path.abspath(keys_path)))
    if sys.platform == "win32":
        return extract_keys_windows(db_storage, keys_path)
    if sys.platform == "darwin":
        return extract_keys_macos(db_storage, keys_path)
    raise SystemExit("仅支持 Windows / macOS；Linux 请手动提供 --keys-file。")


# ================================================================ 联系人 / 名称

def kind_of(u: str) -> str:
    if u.endswith("@chatroom"):
        return "群聊"
    if u.endswith("@openim"):
        return "企微联系人"
    if u.startswith("gh_"):
        return "公众号"
    if u in SYSTEM_IDS:
        return "系统号"
    return "个人"


def load_contacts(dec_dir: str):
    """读 contact.db -> {username: record}"""
    p = os.path.join(dec_dir, "contact", "contact.db")
    con = ro_conn(p)
    out = {}
    for row in con.execute(
        "SELECT username, nick_name, remark, alias, local_type, flag, delete_flag, verify_flag, description "
        "FROM contact"
    ):
        u, nick, remark, alias, lt, flag, df, vf, desc = row
        out[u] = {"username": u, "nick": nick or "", "remark": remark or "", "alias": alias or "",
                  "local_type": lt, "flag": flag, "delete_flag": df, "verify_flag": vf,
                  "description": desc or ""}
    con.close()
    return out


def display_of(contacts: dict, u: str) -> str:
    r = contacts.get(u)
    if not r:
        return u
    return (r.get("remark") or r.get("nick") or r.get("alias") or u).strip() or u


def conv_name(contacts: dict, u: str) -> str:
    if not u:
        return ""
    d = display_of(contacts, u)
    return ("[群]" + d) if u.endswith("@chatroom") else d


def read_name2id(con):
    """message 库里的 Name2Id 表：rowid -> username。用来把 real_sender_id 翻成发送人。"""
    out = {}
    try:
        for rid, u in con.execute("SELECT rowid, user_name FROM Name2Id"):
            if u:
                out[int(rid)] = str(u)
    except Exception:
        pass
    return out


def resolve_sender(prefix_user: str, real_sender_id, n2i: dict, contacts: dict, me: str = "") -> str:
    """统一发送人显示名：前缀里的 username 或 real_sender_id 反查；本人一律记为「我」。"""
    u = prefix_user or ""
    if not u and real_sender_id not in (None, "", 0, "0"):
        try:
            u = n2i.get(int(real_sender_id), "")
        except Exception:
            u = ""
    if not u:
        return ""
    if me and u == me:
        return "我"
    return conv_name(contacts, u)


def _read_session_usernames(dec_dir: str):
    p = os.path.join(dec_dir, "session", "session.db")
    con = ro_conn(p)
    us = [r[0] for r in con.execute("SELECT username FROM SessionTable")]
    con.close()
    return us


def _csv_safe(v):
    """防公式注入：Excel/WPS 会把 = + - @ 开头的单元格当公式执行。"""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _write_csv(path: str, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow([_csv_safe(c) for c in r])


# ================================================================ 导出：联系人

def export_contacts(dec_dir: str, out_dir: str, account_id: str):
    contacts = load_contacts(dec_dir)
    sess = set(_read_session_usernames(dec_dir))
    rows = []
    n_friend = 0
    for u, r in contacts.items():
        kind = kind_of(u)
        has_remark = bool((r["remark"] or "").strip())
        in_session = u in sess
        is_friend = kind == "个人" and (in_session or has_remark)  # 口径: 个人号 且 (有私聊会话 或 有备注)
        is_self = (u == account_id)
        if is_friend and not is_self:
            n_friend += 1
        rows.append([
            display_of(contacts, u), r["remark"], r["nick"], r["alias"], u, kind,
            "是" if is_friend else "", "是" if is_self else "",
            "是" if in_session else "",
        ])
    rows.sort(key=lambda x: (0 if x[6] == "是" else 1, x[0]))
    _write_csv(os.path.join(out_dir, "contacts.csv"),
               ["显示名", "备注", "昵称", "微信号", "账号ID", "类别", "是否好友", "是否本人", "有私聊会话"],
               rows)
    stats = {
        "contacts_total": len(contacts),
        "friends": n_friend,
        "groups": sum(1 for u in contacts if kind_of(u) == "群聊"),
        "official": sum(1 for u in contacts if kind_of(u) == "公众号"),
        "openim": sum(1 for u in contacts if kind_of(u) == "企微联系人"),
        "system": sum(1 for u in contacts if kind_of(u) == "系统号"),
    }
    return stats, contacts, sess


# ================================================================ 导出：会话

def export_sessions(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int):
    p = os.path.join(dec_dir, "session", "session.db")
    con = ro_conn(p)
    rows = con.execute(
        "SELECT username, unread_count, summary, last_timestamp, last_sender_display_name "
        "FROM SessionTable WHERE last_timestamp>=? AND last_timestamp<=? ORDER BY last_timestamp DESC",
        (start, end),
    ).fetchall()
    con.close()
    out = []
    for u, unread, summary, ts, sender in rows:
        out.append([fmt_ts(ts), conv_name(contacts, u), "群聊" if u.endswith("@chatroom") else "私聊",
                    unread, (str(summary) if summary else "")[:300]])
    _write_csv(os.path.join(out_dir, "sessions_active.csv"),
               ["最近时间", "会话", "类型", "未读", "最后消息"], out)
    return len(out)


# ================================================================ 导出：聊天消息

def _decode_content(raw) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        if raw[:4] == b"\x28\xb5\x2f\xfd":  # zstd
            try:
                import zstandard
                raw = zstandard.ZstdDecompressor().decompress(raw)
            except Exception:
                return "[zstd 解压失败]"
        try:
            return raw.decode("utf-8")
        except Exception:
            return raw.decode("utf-8", "replace")
    return str(raw)


def _base_type(lt) -> int:
    """4.x 的 local_type 可能在高位打包附加信息，低 32 位才是真正的消息类型。"""
    return lt & 0xFFFFFFFF if isinstance(lt, int) and lt >= 1 << 32 else (lt or 0)


_SENDER_PREFIX = re.compile(r"^([^\n:]{3,40}):\s*\n")


def _xml_node_text(s: str) -> str:
    """取出 XML 节点纯文本：先解 CDATA 包裹，再去内嵌标签，最后反转义。"""
    m = re.match(r"^\s*<!\[CDATA\[(.*)\]\]>\s*$", s, re.S)
    if m:
        s = m.group(1)
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def appmsg_summary(txt: str) -> str:
    """type 49 的 appmsg XML → 一行可读摘要（标题 + 描述）；非 appmsg 原样返回。"""
    if "<appmsg" not in txt[:600]:
        return txt
    t = re.search(r"<title>(.*?)</title>", txt, re.S)
    d = re.search(r"<des>(.*?)</des>", txt, re.S)
    title = _xml_node_text(t.group(1)) if t else ""
    des = _xml_node_text(d.group(1)) if d else ""
    if not title and not des:
        ty = re.search(r"<type>(\d+)</type>", txt)
        if ty and ty.group(1) == "57":
            rm = re.search(r"<refermsg>.*?<content>(.*?)</content>", txt, re.S)
            if rm:
                s = re.sub(r"\s+", " ", _xml_node_text(rm.group(1)))[:120]
                if s:
                    return "[引用] " + s
        named = {"8": "[表情]", "87": "[系统通知]"}
        if ty and ty.group(1) in named:
            return named[ty.group(1)]
        return "[链接/文件]"
    out = (title or "[链接/文件]")[:80]
    if des and des != title:
        out += "：" + des[:120]
    return out


def readable_text(lt: int, txt: str) -> str:
    """把常见 XML 载荷换成一行可读摘要（系统/链接/图片/表情/视频/通话）。"""
    if not txt:
        return txt
    head = txt[:400]
    if "<sysmsg" in head:
        mm = re.search(r"<content>(.*?)</content>", txt, re.S)
        inner = _xml_node_text(mm.group(1)) if mm else ""
        return "[系统] " + (re.sub(r"\s+", " ", inner)[:120] or "系统消息")
    if lt == 49:
        return appmsg_summary(txt)
    if "<img " in head and ("<msg" in head or txt.lstrip().startswith("<?xml")):
        return "[图片]"
    if "<emoji" in head:
        return "[表情]"
    if "<videomsg" in head:
        return "[视频]"
    if "<voicemsg" in head:
        return "[语音]"
    if "<location" in head:
        pm = re.search(r'\bpoiname="([^"]*)"', head) or re.search(r'\blabel="([^"]*)"', head)
        return "[位置] " + pm.group(1) if pm and pm.group(1).strip() else "[位置]"
    if "<voipmsg" in head or "<voipinvite" in head:
        return "[通话]"
    return txt


def export_messages(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int, me: str = ""):
    # 会话 MD5 -> username 映射
    all_names = set(_read_session_usernames(dec_dir)) | set(contacts.keys())
    h2u = {hashlib.md5(u.encode("utf-8")).hexdigest(): u for u in all_names}

    out_rows = []
    for p in sorted(glob.glob(os.path.join(dec_dir, "message", "message_*.db"))):
        base = os.path.basename(p)
        if "fts" in base or "resource" in base:
            continue
        try:
            con = ro_conn(p)
            tabs = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'")]
        except Exception:
            continue
        n2i = read_name2id(con)
        for t in tabs:
            h = t[4:]
            u = h2u.get(h)
            talker = conv_name(contacts, u) if u else f"[未知会话 {h[:8]}]"
            try:
                q = f"SELECT create_time, local_type, message_content, real_sender_id FROM {t} WHERE create_time>=? AND create_time<=?"
                for ct, lt, content, rsid in con.execute(q, (start, end)):
                    lt = _base_type(lt)
                    txt = _decode_content(content)
                    pre = ""
                    m = _SENDER_PREFIX.match(txt)
                    if m and (m.group(1).startswith(("wxid_", "gh_")) or "@" in m.group(1)
                              or re.match(r"^[A-Za-z][A-Za-z0-9_-]{4,}$", m.group(1))):
                        pre = m.group(1)
                        txt = txt[m.end():]
                    sender = resolve_sender(pre, rsid, n2i, contacts, me)
                    txt = readable_text(lt, txt)
                    txt = txt.strip().replace("\r", "")[:500]
                    out_rows.append([fmt_ts(ct), talker, sender, LOCAL_TYPES.get(lt, "其他"), txt])
            except Exception:
                continue
        con.close()
    out_rows.sort(key=lambda x: x[0])
    _write_csv(os.path.join(out_dir, "messages.csv"),
               ["时间", "会话", "发送人", "类型", "内容"], out_rows)
    return len(out_rows)


# ================================================================ 导出：朋友圈

def export_moments(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int):
    p = os.path.join(dec_dir, "sns", "sns.db")
    if not os.path.exists(p):
        return 0
    con = ro_conn(p)
    n = 0
    rows = []
    for (content,) in con.execute("SELECT content FROM SnsTimeLine"):
        s = content.decode("utf-8", "replace") if isinstance(content, bytes) else str(content)
        m = re.search(r"<createTime>(\d+)</createTime>", s)
        if not m:
            continue
        ts = int(m.group(1))
        if not (start <= ts <= end):
            continue
        un = re.search(r"<username>(.*?)</username>", s)
        u = un.group(1) if un else ""
        d = re.search(r"<contentDesc>(.*?)</contentDesc>", s, re.S)
        txt = html.unescape(re.sub(r"<[^>]+>", "", d.group(1))).strip() if d else ""
        imgs = len(re.findall(r"<media", s))
        rows.append([fmt_ts(ts), display_of(contacts, u) if u else u, u, txt[:500], imgs])
        n += 1
    con.close()
    rows.sort(key=lambda x: x[0], reverse=True)
    _write_csv(os.path.join(out_dir, "moments.csv"), ["时间", "发布者", "账号ID", "内容", "图片数"], rows)
    return n


# ================================================================ 导出：收藏

def export_favorites(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int):
    p = os.path.join(dec_dir, "favorite", "favorite.db")
    if not os.path.exists(p):
        return 0
    con = ro_conn(p)
    rows = []
    for ut, typ, content, frm in con.execute(
        "SELECT update_time, type, content, fromusr FROM fav_db_item WHERE update_time>=? AND update_time<=? ORDER BY update_time DESC",
        (start, end),
    ):
        s = content.decode("utf-8", "replace") if isinstance(content, bytes) else str(content)
        t = re.search(r"<title>(.*?)</title>", s, re.S)
        title = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
        d = re.search(r"<desc>(.*?)</desc>", s, re.S)
        desc = html.unescape(re.sub(r"<[^>]+>", "", d.group(1))).strip() if d else ""
        text = title or desc or s[:120]
        rows.append([fmt_ts(ut), typ, display_of(contacts, frm) if frm else "", text[:300]])
    con.close()
    _write_csv(os.path.join(out_dir, "favorites.csv"), ["更新时间", "类型", "来源", "内容"], rows)
    return len(rows)


# ================================================================ 导出：文件 / 图片 / 视频

def export_files(dec_dir: str, out_dir: str, start: int, end: int):
    p = os.path.join(dec_dir, "hardlink", "hardlink.db")
    if not os.path.exists(p):
        return {}
    con = ro_conn(p)
    out = []
    for fn, sz, mt in con.execute(
        "SELECT file_name, file_size, modify_time FROM file_hardlink_info_v4 WHERE modify_time>=? AND modify_time<=? ORDER BY modify_time DESC",
        (start, end),
    ):
        out.append([fmt_ts(mt), fn or "", sz or 0, (fn or "").rsplit(".", 1)[-1].lower() if fn else ""])
    _write_csv(os.path.join(out_dir, "files.csv"), ["时间", "文件名", "大小", "扩展名"], out)

    images = con.execute("SELECT count(*) FROM image_hardlink_info_v4 WHERE modify_time>=? AND modify_time<=?",
                         (start, end)).fetchone()[0]
    videos = con.execute("SELECT count(*) FROM video_hardlink_info_v4 WHERE modify_time>=? AND modify_time<=?",
                         (start, end)).fetchone()[0]
    con.close()
    return {"files": len(out), "images": images, "videos": videos}


# ================================================================ 导出：语音

def export_voice(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int):
    rows = []
    for dbn in ("media_0.db", "media_1.db"):
        p = os.path.join(dec_dir, "message", dbn)
        if not os.path.exists(p):
            continue
        try:
            con = ro_conn(p)
            id2name = {}
            try:
                for rowid, un in con.execute("SELECT rowid, user_name FROM Name2Id"):
                    id2name[rowid] = un
            except Exception:
                pass
            for ct, cid, lid, ln in con.execute(
                "SELECT create_time, chat_name_id, local_id, length(voice_data) FROM VoiceInfo WHERE create_time>=? AND create_time<=? ORDER BY create_time DESC",
                (start, end),
            ):
                u = id2name.get(cid, "")
                rows.append([fmt_ts(ct), conv_name(contacts, u) if u else "", lid, ln])
            con.close()
        except Exception:
            continue
    _write_csv(os.path.join(out_dir, "voice.csv"), ["时间", "会话", "local_id", "字节数"], rows)
    return len(rows)


# ================================================================ 导出：搜索 / 好友申请 / 头像

def export_search(dec_dir: str, out_dir: str, start: int, end: int):
    p = os.path.join(dec_dir, "general", "general.db")
    if not os.path.exists(p):
        return 0
    con = ro_conn(p)
    rows = [[fmt_ts(ct), kw] for kw, ct in con.execute(
        "SELECT keyword, create_time FROM websearch_record WHERE create_time>=? AND create_time<=? ORDER BY create_time DESC",
        (start, end))]
    con.close()
    _write_csv(os.path.join(out_dir, "search.csv"), ["时间", "关键词"], rows)
    return len(rows)


def export_friend_requests(dec_dir: str, out_dir: str, start: int, end: int):
    p = os.path.join(dec_dir, "general", "general.db")
    if not os.path.exists(p):
        return 0
    con = ro_conn(p)
    rows = []
    for u, ct, content, is_sender, remark, labels in con.execute(
        "SELECT user_name_, timestamp_, content_, is_sender_, remark_, label_ids_ FROM FMessageTable WHERE timestamp_>=? AND timestamp_<=? ORDER BY timestamp_ DESC",
        (start, end),
    ):
        if isinstance(ct, (int, float)) and ct > 10 ** 11:
            ct = ct / 1000.0
        rows.append([fmt_ts(ct), str(u)[:80], content or "", "我发起" if is_sender else "对方发起", remark or "", labels or ""])
    con.close()
    _write_csv(os.path.join(out_dir, "friend_requests.csv"), ["时间", "账号", "内容", "发起方", "备注", "标签"], rows)
    return len(rows)


def export_heads(dec_dir: str, out_dir: str, contacts: dict, start: int, end: int):
    p = os.path.join(dec_dir, "head_image", "head_image.db")
    if not os.path.exists(p) or not os.path.exists(os.path.join(dec_dir, "contact", "contact.db")):
        return 0
    con = ro_conn(p)
    rows = []
    for u, md5, ln, ut in con.execute(
        "SELECT username, md5, length(image_buffer), update_time FROM head_image WHERE update_time>=? AND update_time<=? ORDER BY update_time DESC",
        (start, end),
    ):
        rows.append([fmt_ts(ut), display_of(contacts, u) if u else "", u, str(md5 or "")[:32], ln])
    con.close()
    _write_csv(os.path.join(out_dir, "heads.csv"), ["更新时间", "对象", "账号ID", "MD5", "字节数"], rows)
    return len(rows)


# ================================================================ 导出总入口

def export_all(dec_dir: str, out_dir: str, start: int, end: int, account_id: str = "", extra: dict | None = None):
    """导出全套数据到 out_dir；返回 summary dict。"""
    ensure_dir(out_dir)
    stats, contacts, sess = export_contacts(dec_dir, out_dir, account_id)
    summary = {"generated_at": now_str(), "range": {"start": fmt_ts(start), "end": fmt_ts(end)},
               "account": account_id, "decrypted_dir": os.path.abspath(dec_dir),
               "counts": dict(stats)}
    if extra:
        summary.update(extra)

    summary["counts"]["sessions_active"] = export_sessions(dec_dir, out_dir, contacts, start, end)
    summary["counts"]["messages"] = export_messages(dec_dir, out_dir, contacts, start, end, account_id)
    summary["counts"]["moments"] = export_moments(dec_dir, out_dir, contacts, start, end)
    summary["counts"]["favorites"] = export_favorites(dec_dir, out_dir, contacts, start, end)

    fstats = export_files(dec_dir, out_dir, start, end)
    summary["counts"].update(fstats)

    summary["counts"]["voice"] = export_voice(dec_dir, out_dir, contacts, start, end)
    summary["counts"]["search"] = export_search(dec_dir, out_dir, start, end)
    summary["counts"]["friend_requests"] = export_friend_requests(dec_dir, out_dir, start, end)
    summary["counts"]["heads"] = export_heads(dec_dir, out_dir, contacts, start, end)

    try:
        g = ro_conn(os.path.join(dec_dir, 'general', 'general.db'))
        summary["counts"]["transfers_total"] = g.execute("SELECT count(*) FROM transferTable").fetchone()[0]
        summary["counts"]["red_envelopes_total"] = g.execute("SELECT count(*) FROM redEnvelopeTable").fetchone()[0]
        g.close()
    except Exception:
        pass

    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    write_report(out_dir, summary)
    return summary


# ================================================================ 报告

def write_report(out_dir: str, s: dict):
    c = s["counts"]
    files = [
        ("contacts.csv", "联系人：显示名、备注、是否好友、是否本人"),
        ("sessions_active.csv", "近期会话：最近时间、未读、最后一条消息"),
        ("messages.csv", "消息明细：时间、会话、发送人、类型、内容"),
        ("moments.csv", "朋友圈：发布者、内容、图片数"),
        ("favorites.csv", "收藏：类型、来源、内容"),
        ("files.csv", "文件：文件名、大小、扩展名"),
        ("voice.csv", "语音：会话、时间、字节数"),
        ("search.csv", "搜索记录：关键词、时间"),
        ("friend_requests.csv", "好友申请：时间、发起方、备注"),
        ("heads.csv", "头像更新：对象、时间、字节数"),
    ]
    hero_n = c.get("messages", 0)
    cards = [
        ("联系人总条数", c.get("contacts_total", 0)),
        ("真实好友", c.get("friends", 0)),
        ("活跃会话", c.get("sessions_active", 0)),
        ("朋友圈", c.get("moments", 0)),
        ("收藏", c.get("favorites", 0)),
        ("文件", c.get("files", 0)),
        ("图片", c.get("images", 0)),
        ("视频", c.get("videos", 0)),
        ("语音", c.get("voice", 0)),
        ("搜索", c.get("search", 0)),
        ("好友申请", c.get("friend_requests", 0)),
        ("头像更新", c.get("heads", 0)),
    ]
    stats_html = "".join(
        f'<div class="stat rise"><div class="n">{v:,}</div><div class="l">{html.escape(k)}</div></div>'
        for k, v in cards)
    files_html = "".join(
        f'<li class="rise" data-k="{html.escape(fn + " " + desc).lower()}">'
        f'<a href="{fn}">{fn}</a><span class="d">{html.escape(desc)}</span></li>'
        for fn, desc in files)
    banner = BR.banner()
    doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>数据读取报告 · wxsave</title>
<script>document.documentElement.className += " js"</script>
<style>
:root{{--ground:#ffffff;--band:#f1f4f8;--ink:#16212b;--ink2:#47556b;--accent:#2563eb;--accent-d:#1d4ed8}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--ground);color:var(--ink);font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:16px;line-height:1.6;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 28px}}
.masthead{{background:var(--band);padding:64px 0 56px}}
.meta{{font-size:15px;color:var(--ink2);margin:0 0 14px}}
h1{{font-size:clamp(38px,4.8vw,56px);line-height:1.03;letter-spacing:-0.03em;margin:0 0 18px;font-weight:800}}
.sub{{font-size:16px;color:var(--ink2);margin:0;max-width:60ch}}
.actions{{margin-top:28px;display:flex;gap:12px;flex-wrap:wrap}}
.btn{{display:inline-flex;align-items:center;min-height:46px;padding:0 24px;background:var(--accent);color:#fff;font-size:16px;font-weight:600;border:0;text-decoration:none;transition:background .15s ease,transform .15s ease}}
.btn:hover{{background:var(--accent-d);transform:translateY(-2px)}}
.btn.ghost{{background:#fff;color:var(--ink)}}
.btn.ghost:hover{{color:var(--accent-d)}}
section{{padding:76px 0}}
section.alt{{background:var(--band)}}
h2{{font-size:27px;letter-spacing:-0.02em;margin:0 0 8px;font-weight:750}}
.lede{{font-size:16px;color:var(--ink2);margin:0 0 34px;max-width:60ch}}
.herostat .n{{font-size:clamp(58px,7.4vw,92px);font-weight:800;letter-spacing:-0.04em;line-height:1;font-variant-numeric:tabular-nums}}
.herostat .l{{font-size:16px;color:var(--ink2);margin-top:8px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-top:36px}}
.stat{{background:var(--band);padding:20px 20px 18px;transition:transform .18s ease}}
section.alt .stat{{background:#fff}}
.stat:hover{{transform:translateY(-3px)}}
.stat .n{{font-size:30px;font-weight:750;letter-spacing:-0.02em;font-variant-numeric:tabular-nums}}
.stat .l{{font-size:16px;color:var(--ink2);margin-top:3px}}
#fq{{margin-top:6px;width:100%;max-width:440px;padding:12px 14px;font-size:16px;border:1px solid #c6d1dc;background:#fff;color:var(--ink)}}
.files{{list-style:none;margin:18px 0 0;padding:0}}
.files li{{display:flex;justify-content:space-between;align-items:baseline;gap:18px;padding:15px 14px;transition:background .15s ease}}
.files li:hover{{background:var(--band)}}
.files a{{color:var(--ink);font-weight:650;font-size:16px;text-decoration:none}}
.files a:hover{{color:var(--accent-d)}}
.files .d{{color:var(--ink2);font-size:16px;text-align:right}}
.js .rise{{opacity:0;transform:translateY(18px);transition:opacity .55s ease,transform .55s ease}}
.js .rise.in{{opacity:1;transform:none}}
@media(prefers-reduced-motion:reduce){{.js .rise{{opacity:1;transform:none;transition:none}}}}
footer{{padding:30px 0 64px}}
.note{{font-size:16px;color:var(--ink2);margin-top:14px;max-width:60ch}}
@media(max-width:640px){{.masthead{{padding:48px 0 44px}}section{{padding:56px 0}}.files li{{flex-direction:column;gap:2px}}.files .d{{text-align:left}}}}
</style></head><body>
<div class="masthead"><div class="wrap">
<p class="meta">账号 {html.escape(str(s.get("account") or "本机"))} · 生成于 {html.escape(s["generated_at"])}</p>
<h1>数据读取报告</h1>
<p class="sub">时间范围 {html.escape(s["range"]["start"])} 至 {html.escape(s["range"]["end"])}。全程只读导出，未改动微信原始数据，所有文件只存本机。</p>
<div class="actions"><a class="btn" href="messages.csv">打开消息明细</a><a class="btn ghost" href="contacts.csv">查看联系人</a></div>
</div></div>
<section><div class="wrap">
<h2 class="rise">这段时间，微信里发生了什么</h2>
<div class="herostat rise"><div class="n">{hero_n:,}</div><div class="l">条消息（近段时间全部导出）</div></div>
<p class="lede rise" style="margin-top:30px">消息量是主指标，其余按类别汇总。数字来自本次导出，点上方按钮看明细。</p>
<div class="stats">{stats_html}</div>
</div></section>
<section class="alt"><div class="wrap">
<h2 class="rise">导出了哪些文件</h2>
<p class="lede rise">都是普通表格文件，双击就能用 Excel / WPS 打开。输入文件名或用途可快速过滤。</p>
<input id="fq" type="search" placeholder="过滤：如 messages、朋友圈、好友申请…" aria-label="过滤导出文件">
<ul class="files">{files_html}</ul>
</div></section>
<footer><div class="wrap">
{banner}
<p class="note">好友口径：个人号且（有私聊会话或有备注）。本报告由 wxsave 生成，只读导出，未修改微信原始数据。</p>
</div></footer>
<script>
(function(){{
  var els = document.querySelectorAll('.rise');
  if (!('IntersectionObserver' in window)) {{
    els.forEach(function(e){{ e.classList.add('in') }});
  }} else {{
    var io = new IntersectionObserver(function(es){{
      es.forEach(function(en){{
        if (en.isIntersecting) {{
          var el = en.target;
          setTimeout(function(){{ el.classList.add('in') }}, (Array.prototype.indexOf.call(els, el) % 8) * 70);
          io.unobserve(el);
        }}
      }});
    }}, {{threshold: .1}});
    els.forEach(function(e){{ io.observe(e) }});
  }}
  var fq = document.getElementById('fq');
  if (fq) {{
    fq.addEventListener('input', function(){{
      var kw = fq.value.trim().toLowerCase();
      document.querySelectorAll('.files li').forEach(function(li){{
        li.style.display = (!kw || li.dataset.k.indexOf(kw) !== -1) ? '' : 'none';
      }});
    }});
  }}
}})();
</script>
</body></html>"""
    open(os.path.join(out_dir, "report.html"), "w", encoding="utf-8").write(doc)


# ================================================================ 语音 WAV 解码（不做识别）

def decode_voice_latest(dec_dir: str, out_dir: str, limit: int = 5,
                         start: int | None = None, end: int | None = None):
    """把最近 N 条语音（SILK_V3）解成 WAV 供播放；不做语音识别。

    依赖 Windows 版 vendor/silk_v3_decoder.exe（kn007/silk-v3-decoder）。
    """
    import wave
    exe = os.path.join(vendor_dir(), "silk_v3_decoder.exe")
    if not os.path.exists(exe):
        raise SystemExit("缺 vendor/silk_v3_decoder.exe；非 Windows 请自行安装 silk 解码器（可选功能）")
    items = []
    for dbn in ("media_0.db", "media_1.db"):
        p = os.path.join(dec_dir, "message", dbn)
        if not os.path.exists(p):
            continue
        con = ro_conn(p)
        try:
            # local_id 按会话独立编号，文件名必须带会话/时间，否则不同会话互覆
            q = "SELECT create_time, chat_name_id, local_id, voice_data FROM VoiceInfo"
            args = []
            if start is not None and end is not None:
                q += " WHERE create_time>=? AND create_time<=?"
                args = [start, end]
            q += " ORDER BY create_time DESC LIMIT ?"
            args.append(max(1, limit))
            for ct, cid, lid, vd in con.execute(q, args):
                items.append((ct, cid, lid, bytes(vd) if vd else b""))
        finally:
            con.close()
    items.sort(key=lambda x: -x[0])
    items = items[:limit]
    ensure_dir(out_dir)
    outputs = []
    for ct, cid, lid, vd in items:
        if not vd:
            continue
        silk_path = os.path.join(out_dir, f"voice_{cid}_{ct}.silk")
        pcm_path = os.path.join(out_dir, f"voice_{cid}_{ct}.pcm")
        wav_path = os.path.join(out_dir, f"voice_{cid}_{ct}.wav")
        open(silk_path, "wb").write(vd)
        subprocess.run([exe, silk_path, pcm_path, "-Fs_API", "24000"], capture_output=True)
        if not os.path.exists(pcm_path):
            continue
        pcm = open(pcm_path, "rb").read()
        w = wave.open(wav_path, "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
        w.close()
        try:
            os.remove(pcm_path)
            os.remove(silk_path)
        except Exception:
            pass
        outputs.append([wav_path, fmt_ts(ct), cid, lid, len(vd)])
    _write_csv(os.path.join(out_dir, "voice_wav_list.csv"),
               ["WAV文件", "时间", "会话ID", "local_id", "silk字节"], outputs)
    return outputs
