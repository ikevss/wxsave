# -*- coding: utf-8 -*-
"""wxr_extract — 图片 OCR / 语音转文字 / 文件正文提取（只读）

做什么：
- 图片（type 3）：解密本地 .dat 原图（V2/V0），用本地 OCR（RapidOCR，可选）提取文字
- 语音（type 34）：从 media_*.db 的 VoiceInfo 取 SILK → 解码 WAV → 本地离线 ASR（SenseVoice / sherpa-onnx）转文字
- 文件（type 49 且 appmsg type=6）：按文件名找到 `msg/file/YYYY-MM/` 的本地文件，提取正文
  （txt/md/csv/html/json 等文本、pdf、docx、xlsx、xls、pptx、zip 文件清单）

结果写到 `<out>/index/content.db` 的 `contents` 表，按 (chat_id, local_id) 对应消息；
可重复运行：已出结果的跳过（失败/缺引擎的会重试），可断点续跑。

只读原则：不修改微信数据、不上传任何内容；OCR/ASR 全在本机跑。
可选依赖（缺了会标状态，不会让整批失败）：
- OCR：pip install rapidocr-onnxruntime
- ASR：pip install sherpa-onnx + 下载 SenseVoice int8 模型（≈240MB）
- 文件：pdf 用 pypdf、docx 用 python-docx、xlsx 用 openpyxl、pptx 用 python-pptx（可选）
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import zipfile

import wxr_lib as L
import wxr_media as M

MAX_TEXT = 20000          # 单条内容最多存多少字
MAX_FILE_BYTES = 8 * 1024 * 1024   # 文本类文件最多读多少字节
MAX_PDF_PAGES = 30
MAX_SHEET_ROWS = 200
MAX_XLSX_SHEETS = 5

CONTENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS contents(
  chat_id TEXT NOT NULL,
  local_id INTEGER NOT NULL,
  chat_name TEXT,
  sender TEXT,
  ts INTEGER,
  kind TEXT,
  status TEXT,
  text TEXT,
  meta TEXT,
  parser TEXT,
  updated_at TEXT,
  PRIMARY KEY (chat_id, local_id)
);
CREATE INDEX IF NOT EXISTS idx_contents_ts ON contents(ts);
CREATE INDEX IF NOT EXISTS idx_contents_kind ON contents(kind);
"""

# 可重试的状态（换环境、补装模型后重跑应该再试一次）
RETRYABLE = {"no_ocr", "no_asr", "no_model", "error", "asr_error", "ocr_error",
             "no_decoder", "decode_error", "no_local_file", "thumb_only"}

TEXT_EXTS = {
    "txt", "md", "markdown", "csv", "tsv", "json", "jsonl", "xml", "yaml", "yml", "ini", "log",
    "html", "htm", "css", "js", "ts", "jsx", "tsx", "py", "java", "c", "h", "cpp", "go", "rs",
    "sql", "sh", "bat", "ps1", "cfg", "conf", "toml", "properties", "srt", "vtt",
}


def content_db_path(out_dir: str) -> str:
    return os.path.join(out_dir, "index", "content.db")


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clip(text: str, limit: int = MAX_TEXT):
    s = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if len(s) > limit:
        return s[:limit], True
    return s, False


# ---------------------------------------------------------------- 内容库

class ContentStore:
    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.con = sqlite3.connect(self.db_path)
        try:
            self.con.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        self.con.executescript(CONTENT_SCHEMA)
        self.con.commit()

    def get(self, chat_id, local_id):
        r = self.con.execute(
            "SELECT status FROM contents WHERE chat_id=? AND local_id=?", (chat_id, int(local_id))).fetchone()
        return r[0] if r else None

    def upsert(self, row: dict):
        meta = row.get("meta")
        if not isinstance(meta, str):
            meta = json.dumps(meta or {}, ensure_ascii=False)
        self.con.execute(
            "INSERT OR REPLACE INTO contents(chat_id, local_id, chat_name, sender, ts, kind, status, text, meta, parser, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (row["chat_id"], int(row["local_id"]), row.get("chat_name", ""), row.get("sender", ""),
             int(row.get("ts") or 0), row.get("kind", ""), row.get("status", ""),
             row.get("text", ""), meta, row.get("parser", ""), _now()))
        self.con.commit()

    def close(self):
        try:
            self.con.close()
        except Exception:
            pass


def open_contents(db_path: str):
    """查询用：只读打开；没库返回 None。"""
    if not os.path.isfile(db_path):
        return None
    try:
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        return con
    except Exception:
        return None


def query_contents(db_path: str, chat=None, kind=None, status=None, query=None,
                   days=None, since=None, until=None, limit=30, offset=0):
    con = open_contents(db_path)
    if con is None:
        return []
    conds, params = [], []
    if chat:
        like = "%" + str(chat).replace("%", "\\%").replace("_", "\\_") + "%"
        conds.append("(chat_name LIKE ? ESCAPE '\\' OR chat_id LIKE ? ESCAPE '\\')")
        params += [like, like]
    if kind:
        conds.append("kind = ?")
        params.append(kind)
    if status:
        conds.append("status = ?")
        params.append(status)
    if query:
        like = "%" + str(query).replace("%", "\\%").replace("_", "\\_") + "%"
        conds.append("text LIKE ? ESCAPE '\\'")
        params.append(like)
    if days:
        conds.append("ts >= ?")
        params.append(int(time.time() - int(days) * 86400))
    if since:
        conds.append("ts >= ?")
        params.append(int(since))
    if until:
        conds.append("ts <= ?")
        params.append(int(until))
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    q = "SELECT * FROM contents" + where + " ORDER BY ts DESC, local_id DESC LIMIT ? OFFSET ?"
    rows = con.execute(q, params + [int(limit), int(offset)]).fetchall()
    total = con.execute("SELECT count(*) FROM contents" + where, params).fetchone()[0]
    con.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["meta"] = json.loads(d.get("meta") or "{}")
        except Exception:
            d["meta"] = {}
        d["time"] = L.fmt_ts(d.get("ts"))
        out.append(d)
    return out, int(total)


# ---------------------------------------------------------------- 消息收集

def _clean_sender_prefix(txt: str):
    m = L._SENDER_PREFIX.match(txt or "")
    if m and (m.group(1).startswith(("wxid_", "gh_")) or "@" in m.group(1)
              or re.match(r"^[A-Za-z][A-Za-z0-9_-]{4,}$", m.group(1))):
        return m.group(1), txt[m.end():]
    return "", txt or ""


def collect_targets(dec_dir: str, start: int, end: int, types=("image", "voice", "file"),
                    chat_filter: str | None = None, me: str = ""):
    """从明文 message_*.db 收集范围内的图片/语音/文件消息（只解析 XML 头部，不下载任何东西）。"""
    want = set(types)
    contacts = L.load_contacts(dec_dir)
    names = set(L._read_session_usernames(dec_dir)) | set(contacts.keys())
    h2u = {hashlib.md5(u.encode("utf-8")).hexdigest(): u for u in names}
    out = []
    for p in sorted(glob.glob(os.path.join(dec_dir, "message", "message_*.db"))):
        base = os.path.basename(p)
        if "fts" in base or "resource" in base:
            continue
        try:
            con = L.ro_conn(p)
            tabs = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'")]
        except Exception:
            continue
        n2i = L.read_name2id(con)
        for t in tabs:
            u = h2u.get(t[4:])
            if not u:
                continue
            chat_name = L.display_of(contacts, u)
            if chat_filter and (chat_filter not in u and chat_filter not in (chat_name or "")):
                continue
            try:
                q = (f"SELECT create_time, local_id, local_type, message_content, real_sender_id "
                     f"FROM {t} WHERE create_time>=? AND create_time<=?")
                for ct, lid, lt, content, rsid in con.execute(q, (start, end)):
                    bt = L._base_type(lt)
                    kind = None
                    if bt == 3 and "image" in want:
                        kind = "image"
                    elif bt == 34 and "voice" in want:
                        kind = "voice"
                    elif bt == 49 and "file" in want:
                        kind = "file"
                    if not kind:
                        continue
                    raw = L._decode_content(content)
                    pre, raw = _clean_sender_prefix(raw)
                    if kind == "file" and "<type>6</type>" not in raw:
                        continue  # 链接/位置/小程序等 appmsg 不是文件
                    sender = L.resolve_sender(pre, rsid, n2i, contacts, me)
                    out.append({
                        "chat_id": u, "chat_name": chat_name, "local_id": int(lid), "ts": int(ct),
                        "kind": kind, "raw": raw, "sender": sender,
                    })
            except Exception:
                continue
        con.close()
    out.sort(key=lambda x: x["ts"], reverse=True)
    return out


# ---------------------------------------------------------------- 图片

_HARDLINK_CACHE = {}


def _image_hardlink_map(dec_dir: str):
    """md5（消息 XML 里的图片 md5）→ 本地 .dat 文件名；优先非缩略图。"""
    if dec_dir in _HARDLINK_CACHE:
        return _HARDLINK_CACHE[dec_dir]
    mp = {}
    p = os.path.join(dec_dir, "hardlink", "hardlink.db")
    try:
        con = L.ro_conn(p)
        for md5, fn in con.execute("SELECT md5, file_name FROM image_hardlink_info_v4"):
            if not md5 or not fn:
                continue
            cur = mp.get(md5)
            if cur is None or ("_t.dat" in cur and "_t.dat" not in fn):
                mp[md5] = fn
        con.close()
    except Exception:
        pass
    _HARDLINK_CACHE[dec_dir] = mp
    return mp


def _find_attach_file(account_dir: str, chat_id: str, ts: int, filename: str):
    hd = os.path.join(account_dir, "msg", "attach", hashlib.md5(chat_id.encode("utf-8")).hexdigest())
    if not os.path.isdir(hd):
        return None
    try:
        months = sorted(os.listdir(hd), reverse=True)
    except Exception:
        return None
    # 先按月倒序直接找（一般就在最近几个月）；找不到再整目录兜底
    for m in months:
        p = os.path.join(hd, m, "Img", filename)
        if os.path.isfile(p):
            return p
    for root, _dirs, files in os.walk(hd):
        if filename in files:
            return os.path.join(root, filename)
    return None


def _list_talker_img(dirs_cache: dict, talker_dir: str, months):
    """列出某个会话若干月份的 Img 目录文件（带 mtime/size），带缓存。"""
    out = []
    for m in months:
        key = (talker_dir, m)
        if key not in dirs_cache:
            arr = []
            d = os.path.join(talker_dir, m, "Img")
            if os.path.isdir(d):
                try:
                    with os.scandir(d) as it:
                        for e in it:
                            if e.name.lower().endswith(".dat"):
                                try:
                                    st = e.stat()
                                    arr.append((e.name, st.st_mtime, st.st_size, e.path))
                                except OSError:
                                    pass
                except OSError:
                    pass
            dirs_cache[key] = arr
        out.extend(dirs_cache[key])
    return out


def _candidate_image_files(account_dir: str, chat_id: str, ts: int, hl_fn: str | None,
                           dirs_cache: dict | None = None):
    """返回候选的本地图片 .dat 列表 [(path, by, is_thumb, mtime)]。

    优先用 hardlink 表给的准确文件名；新图还没写进 hardlink 时，退回按同会话同月
    的附件修改时间（±300 秒）筛候选，最终由调用方用缩略图宽高/比例 + 时间挑最匹配的。
    """
    out = []
    seen = set()

    def add(path, by):
        if path and path not in seen:
            seen.add(path)
            try:
                mt = os.path.getmtime(path)
            except OSError:
                mt = 0
            out.append((path, by, "_t.dat" in os.path.basename(path).lower(), mt))

    hd = os.path.join(account_dir, "msg", "attach", hashlib.md5(chat_id.encode("utf-8")).hexdigest())
    if not os.path.isdir(hd):
        return out
    if hl_fn:
        p = _find_attach_file(account_dir, chat_id, ts, hl_fn)
        if p:
            add(p, "hardlink")
        else:
            tfn = hl_fn[:-4] + "_t.dat" if hl_fn.lower().endswith(".dat") else ""
            if tfn:
                p = _find_attach_file(account_dir, chat_id, ts, tfn)
                if p:
                    add(p, "hardlink")
    # 兜底：按修改时间在附近月份找候选（原图可能晚于消息时间下载，所以再看一个 ±300 秒窗口）
    if dirs_cache is None:
        dirs_cache = {}
    try:
        months = sorted(os.listdir(hd), reverse=True)
    except Exception:
        months = []
    t1 = time.strftime("%Y-%m", time.localtime(ts))
    near = [t1]
    for delta in (-1, 1):
        try:
            dt = datetime.datetime.strptime(t1, "%Y-%m") + datetime.timedelta(days=31 * delta)
            near.append(dt.strftime("%Y-%m"))
        except Exception:
            pass
    near = [m for m in near if m in months]

    def gather(month_list):
        for name, mt, sz, path in _list_talker_img(dirs_cache, hd, month_list):
            if abs(mt - ts) <= 300:
                add(path, "mtime")

    gather(near)
    if not out:
        gather([m for m in months if m not in near])
    return out


def _image_dims(blob: bytes):
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as im:
            return im.size
    except Exception:
        return (0, 0)


def _decrypt_dat_file(path: str, aes: bytes, xox: int):
    try:
        data = open(path, "rb").read()
    except Exception:
        return None, "read_error"
    if data[:6] == M.V2_MAGIC:
        try:
            out, ext = M.decrypt_v2(data, aes, xox)
        except Exception:
            return None, "decrypt_error"
        return (out, ext) if out else (None, "decrypt_fail")
    if data[:6] == M.V1_MAGIC:
        return None, "v1_unsupported"
    out, ext = M.decrypt_v0(data)
    return (out, ext) if out else (None, "decrypt_fail")


def _get_ocr():
    """懒加载 RapidOCR；不可用返回 (None, 原因)。"""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except Exception as e:
        return None, f"未安装 rapidocr_onnxruntime（pip install rapidocr-onnxruntime）: {e}"
    try:
        return RapidOCR(), ""
    except Exception as e:
        return None, f"RapidOCR 初始化失败: {e}"


def _ocr_image(engine, path: str):
    """对图片做 OCR，返回文字（按版面顺序，换行分隔）。失败返回空串。"""
    try:
        from PIL import Image
        import numpy as np
        im = Image.open(path)
        w, h = im.size
        if w <= 0 or h <= 0:
            return ""
        m = max(w, h)
        scale = 1.0
        if m < 600:
            scale = min(4.0, 900.0 / m)          # 小图/缩略图放大后识别率明显好一些
        elif m > 2400:
            scale = 2400.0 / m
        if abs(scale - 1.0) > 0.01:
            im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
            arr = np.array(im.convert("RGB"))[:, :, ::-1]
            res, _el = engine(arr)
        else:
            res, _el = engine(path)
    except Exception:
        return ""
    if not res:
        return ""
    lines = []
    for item in res:
        try:
            txt = str(item[1]).strip()
            score = float(item[2]) if len(item) > 2 else 1.0
        except Exception:
            continue
        if txt and score >= 0.45:
            lines.append(txt)
    return "\n".join(lines)


# ---------------------------------------------------------------- 语音

def _find_asr_model(model_dir=None):
    cands = []
    if model_dir:
        cands.append(os.path.expanduser(model_dir))
    env = os.environ.get("WXSAVE_ASR_MODEL") or os.environ.get("WXSAVE_ASR_MODEL_DIR")
    if env:
        cands.append(os.path.expanduser(env))
    home = os.path.expanduser("~")
    wd = L.default_workdir()
    cands += [
        os.path.join(home, ".wxsave", "models", "sense-voice-int8"),
        os.path.join(wd, "models", "sense-voice-int8"),
        os.path.join(wd, "models", "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"),
        os.path.join(home, ".cache", "wxsave", "models", "sense-voice-int8"),
    ]
    for d in cands:
        if not d or not os.path.isdir(d):
            continue
        for mf in ("model.int8.onnx", "model.onnx"):
            mp = os.path.join(d, mf)
            tp = os.path.join(d, "tokens.txt")
            if os.path.isfile(mp) and os.path.isfile(tp):
                return {"dir": d, "model": mp, "tokens": tp, "file": mf}
    return None


class AsrEngine:
    def __init__(self, model_dir=None, threads: int = 2, language: str = "zh"):
        self.ok = False
        self.err = ""
        self.name = ""
        self.info = {}
        try:
            import sherpa_onnx
        except Exception:
            self.err = "未安装 sherpa-onnx（pip install sherpa-onnx）"
            return
        m = _find_asr_model(model_dir)
        if not m:
            self.err = ("找不到 SenseVoice 模型（把 model.int8.onnx + tokens.txt 放到 ~/.wxsave/models/sense-voice-int8/）")
            return
        try:
            self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=m["model"], tokens=m["tokens"], num_threads=int(threads),
                language=(language or "zh"), use_itn=True)
            self.ok = True
            self.name = "sensevoice-int8"
            self.info = {"dir": m["dir"], "file": m["file"], "language": language or "zh"}
        except Exception as e:
            self.err = f"加载 SenseVoice 失败: {e}"

    def transcribe(self, samples):
        stream = self.rec.create_stream()
        stream.accept_waveform(16000, samples)
        self.rec.decode_stream(stream)
        r = stream.result
        return (getattr(r, "text", "") or "").strip()


def _pcm24k_to_16k(pcm: bytes):
    import numpy as np
    a = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0
    if a.size == 0:
        return a
    n16 = max(1, int(round(a.size * 16000.0 / 24000.0)))
    x_old = np.linspace(0.0, 1.0, a.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, n16, endpoint=False)
    return np.interp(x_new, x_old, a).astype("float32")


def _decode_silk_to_pcm(vd: bytes) -> bytes:
    """SILK_V3 → 24kHz 16bit 单声道 PCM（用 vendor/silk_v3_decoder.exe）。"""
    exe = os.path.join(L.vendor_dir(), "silk_v3_decoder.exe")
    if not os.path.isfile(exe):
        raise FileNotFoundError("缺 vendor/silk_v3_decoder.exe")
    tmp = tempfile.mkdtemp(prefix="wxs_")
    try:
        silk_p = os.path.join(tmp, "v.silk")
        pcm_p = os.path.join(tmp, "v.pcm")
        with open(silk_p, "wb") as fh:
            fh.write(vd)
        subprocess.run([exe, silk_p, pcm_p, "-Fs_API", "24000"], capture_output=True, timeout=60)
        if not os.path.isfile(pcm_p):
            raise ValueError("silk 解码失败")
        pcm = open(pcm_p, "rb").read()
        if not pcm:
            raise ValueError("silk 解码为空")
        return pcm
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _decode_opus_raw(vd: bytes):
    """微信新语音 #!OPUS_RAW_V1 → (16k 单声道 float32 采样, 时长秒, 源采样率)。

    容器格式：13 字节 magic + 1 字节采样率档(0..4 → 8/12/16/24/48k) + 1 字节声道 + 1 字节 0，
    之后是 [2 字节小端长度][Opus 包]，长度 0 表示丢包。
    解码用 PyAV（pip install av，自带 ffmpeg/opus）。
    """
    import struct
    import numpy as np
    try:
        import av
    except Exception as e:
        raise ImportError("需要 PyAV 解码 OPUS 语音：pip install av") from e
    magic = b"#!OPUS_RAW_V1"
    if not vd.startswith(magic):
        raise ValueError("不是 OPUS_RAW_V1")
    body = vd[len(magic):]
    if len(body) < 3:
        raise ValueError("OPUS 头不完整")
    rate_code, ch = body[0], body[1]
    rates = {0: 8000, 1: 12000, 2: 16000, 3: 24000, 4: 48000}
    sr = rates.get(rate_code, 48000)
    ch = 1 if ch <= 1 else 2
    ctx = av.CodecContext.create("opus", "r")
    ctx.sample_rate = sr
    ctx.layout = "mono" if ch == 1 else "stereo"
    ctx.extradata = (b"OpusHead" + bytes([1, ch]) + struct.pack("<H", 0)
                     + struct.pack("<I", sr) + struct.pack("<h", 0) + bytes([0]))
    off, chunks, framerate = 3, [], sr
    while off + 2 <= len(body):
        n = int.from_bytes(body[off:off + 2], "little")
        off += 2
        if n == 0:
            continue
        if off + n > len(body):
            break
        pkt = body[off:off + n]
        off += n
        try:
            frames = ctx.decode(av.Packet(pkt))
        except Exception:
            continue
        for f in frames:
            arr = f.to_ndarray()
            if arr.ndim > 1:
                arr = arr.reshape(-1) if ch == 1 else arr.reshape(-1, ch).mean(axis=1)
            chunks.append(arr.astype("float32"))
            if getattr(f, "sample_rate", 0):
                framerate = int(f.sample_rate)
    if not chunks:
        raise ValueError("OPUS 解码无数据")
    pcm = np.concatenate(chunks)
    dur = len(pcm) / float(framerate or sr)
    if framerate and framerate != 16000:
        n16 = max(1, int(round(len(pcm) * 16000.0 / framerate)))
        pcm = np.interp(np.linspace(0.0, 1.0, n16, endpoint=False),
                        np.linspace(0.0, 1.0, len(pcm), endpoint=False), pcm).astype("float32")
    return pcm, dur, sr


# ---------------------------------------------------------------- 文件

def _read_text_bytes(raw: bytes):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def _html_to_text(s: str):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    return s


def extract_file_text(fp: str, ext: str):
    """返回 (status, text, meta, parser)。"""
    ext = (ext or "").lower().lstrip(".")
    meta = {"ext": ext, "size": os.path.getsize(fp)}
    try:
        if ext in TEXT_EXTS:
            with open(fp, "rb") as fh:
                raw = fh.read(MAX_FILE_BYTES)
            if meta["size"] > MAX_FILE_BYTES:
                meta["truncated_bytes"] = True
            text = _read_text_bytes(raw)
            if ext in ("html", "htm"):
                text = _html_to_text(text)
            text, tr = _clip(text)
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr or meta.get("truncated_bytes"))
            return ("ok" if text else "no_text"), text, meta, "text"

        if ext == "pdf":
            from pypdf import PdfReader
            r = PdfReader(fp)
            if getattr(r, "is_encrypted", False):
                try:
                    r.decrypt("")
                except Exception:
                    pass
                if getattr(r, "is_encrypted", False):
                    return "pdf_encrypted", "", meta, "pypdf"
            pages = list(r.pages)[:MAX_PDF_PAGES]
            meta["pages"] = len(r.pages)
            parts = []
            total = 0
            for pg in pages:
                t = (pg.extract_text() or "").strip()
                if t:
                    parts.append(t)
                    total += len(t)
                    if total >= MAX_TEXT:
                        break
            text, tr = _clip("\n\n".join(parts))
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr or len(r.pages) > MAX_PDF_PAGES)
            if not text:
                return "pdf_no_text", "", meta, "pypdf"
            return "ok", text, meta, "pypdf"

        if ext == "docx":
            import docx
            d = docx.Document(fp)
            parts = [p.text for p in d.paragraphs if (p.text or "").strip()]
            for t in d.tables:
                for row in t.rows:
                    cells = [(c.text or "").strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            meta["paragraphs"] = len(d.paragraphs)
            meta["tables"] = len(d.tables)
            text, tr = _clip("\n".join(parts))
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr)
            return ("ok" if text else "no_text"), text, meta, "python-docx"

        if ext == "xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
            parts = []
            sheets = wb.sheetnames[:MAX_XLSX_SHEETS]
            for name in sheets:
                ws = wb[name]
                parts.append(f"[{name}]")
                n = 0
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                    if vals:
                        parts.append(" | ".join(vals))
                        n += 1
                    if n >= MAX_SHEET_ROWS:
                        break
            try:
                wb.close()
            except Exception:
                pass
            meta["sheets"] = len(wb.sheetnames) if hasattr(wb, "sheetnames") else len(sheets)
            text, tr = _clip("\n".join(parts))
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr or len(sheets) < meta.get("sheets", len(sheets)))
            return ("ok" if text else "no_text"), text, meta, "openpyxl"

        if ext == "xls":
            import xlrd
            wb = xlrd.open_workbook(fp)
            parts = []
            for sh in wb.sheets()[:MAX_XLSX_SHEETS]:
                parts.append(f"[{sh.name}]")
                for r in range(min(sh.nrows, MAX_SHEET_ROWS)):
                    vals = [str(v).strip() for v in sh.row_values(r) if str(v).strip()]
                    if vals:
                        parts.append(" | ".join(vals))
            meta["sheets"] = wb.nsheets
            text, tr = _clip("\n".join(parts))
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr)
            return ("ok" if text else "no_text"), text, meta, "xlrd"

        if ext == "pptx":
            from pptx import Presentation
            prs = Presentation(fp)
            parts = []
            for i, slide in enumerate(prs.slides[:30]):
                pieces = []
                for shape in slide.shapes:
                    t = getattr(shape, "text", "")
                    if t and t.strip():
                        pieces.append(t.strip())
                if pieces:
                    parts.append(f"[第{i + 1}页]\n" + "\n".join(pieces))
            meta["slides"] = len(prs.slides)
            text, tr = _clip("\n\n".join(parts))
            meta["chars"] = len(text)
            meta["truncated"] = bool(tr)
            return ("ok" if text else "no_text"), text, meta, "python-pptx"

        if ext == "zip":
            names = []
            try:
                with zipfile.ZipFile(fp) as z:
                    for info in z.infolist()[:120]:
                        if info.is_dir():
                            continue
                        nm = info.filename
                        if not (info.flag_bits & 0x800):   # 非 UTF-8 标记的 zip：Windows 上多为 GBK
                            try:
                                nm = nm.encode("cp437").decode("gbk")
                            except Exception:
                                pass
                        names.append(f"{nm} ({info.file_size} B)")
            except Exception as e:
                return "error", "", {**meta, "error": str(e)}, "zipfile"
            text, _tr = _clip("压缩包内文件：\n" + "\n".join(names))
            meta["entries"] = len(names)
            meta["chars"] = len(text)
            return "ok", text, meta, "zipfile"

        # 老式 Office / 图片 / 压缩包 / 可执行文件等：只记元信息
        return "unsupported", "", meta, ""
    except Exception as e:
        meta["error"] = f"{type(e).__name__}: {e}"
        return "error", "", meta, ext


def _find_file_on_disk(account_dir: str, ts: int, title: str):
    base = os.path.join(account_dir, "msg", "file")
    if not os.path.isdir(base) or not title:
        return None
    name = os.path.basename(title)
    ym = time.strftime("%Y-%m", time.localtime(ts or time.time()))
    p = os.path.join(base, ym, name)
    if os.path.isfile(p):
        return p
    try:
        for m in sorted(os.listdir(base), reverse=True):
            p = os.path.join(base, m, name)
            if os.path.isfile(p):
                return p
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- 提取器

class Extractor:
    def __init__(self, out_dir, dec_dir, account_dir, account, workdir,
                 use_ocr=True, use_asr=True, use_files=True, model_dir=None,
                 keep_audio=False, asr_language="zh", threads=2, asr_model=None):
        self.out_dir = os.path.abspath(out_dir)
        self.dec_dir = os.path.abspath(dec_dir)
        self.account_dir = os.path.abspath(account_dir) if account_dir else ""
        self.account = account or ""
        self.workdir = os.path.abspath(workdir)
        self.use_ocr = use_ocr
        self.use_asr = use_asr
        self.use_files = use_files
        self.model_dir = model_dir
        self.asr_language = asr_language or "zh"
        self.asr_threads = int(threads or 2)
        self.keep_audio = keep_audio
        self.asr_model = asr_model  # 固定模型名（默认自动选 SenseVoice）
        self._ocr = None
        self._ocr_err = ""
        self._ocr_checked = False
        self._asr = None
        self._asr_checked = False
        self._media_key = None
        self._media_key_tried = False
        self._voice_cons = {}
        self._voice_n2i = {}
        self.img_dir = os.path.join(self.out_dir, "content", "images")
        self.audio_dir = os.path.join(self.out_dir, "content", "voices")
        self.tmp_dir = os.path.join(self.out_dir, "content", "tmp")
        self._img_dirs_cache = {}
        self._claimed_images = set()

    # ---- 懒加载资源
    def _get_ocr(self):
        if not self._ocr_checked:
            self._ocr_checked = True
            self._ocr, self._ocr_err = _get_ocr()
        return self._ocr, self._ocr_err

    def _get_asr(self):
        if not self._asr_checked:
            self._asr_checked = True
            self._asr = AsrEngine(self.model_dir, self.asr_threads, self.asr_language)
        return self._asr

    def _get_media_key(self):
        if self._media_key_tried:
            return self._media_key
        self._media_key_tried = True
        mk = None
        mp = os.path.join(self.workdir, "media_key.json")
        if os.path.isfile(mp):
            try:
                mk = json.load(open(mp, encoding="utf-8"))
            except Exception:
                mk = None
        if not mk and self.account_dir:
            try:
                mk = M.find_media_key(self.account_dir, self.account)
                if mk:
                    L.ensure_dir(self.workdir)
                    json.dump(mk, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            except Exception:
                mk = None
        self._media_key = mk
        return mk

    def _voice_conn(self, dbn):
        if dbn in self._voice_cons:
            return self._voice_cons[dbn]
        p = os.path.join(self.dec_dir, "message", dbn)
        if not os.path.isfile(p):
            self._voice_cons[dbn] = None
            return None
        try:
            con = L.ro_conn(p)
        except Exception:
            con = None
        self._voice_cons[dbn] = con
        return con

    def reset_voice_cache(self):
        """媒体库更新后丢弃已打开的 VoiceInfo 连接/映射，下次查询重新打开。"""
        for con in self._voice_cons.values():
            try:
                if con is not None:
                    con.close()
            except Exception:
                pass
        self._voice_cons = {}
        self._voice_n2i = {}

    def close(self):
        for con in self._voice_cons.values():
            try:
                if con is not None:
                    con.close()
            except Exception:
                pass
        self._voice_cons = {}

    # ---- 图片
    def _extract_image(self, item):
        raw = item.get("raw") or ""
        md5m = re.search(r'\bmd5="([0-9a-fA-F]{32})"', raw)
        md5 = md5m.group(1).lower() if md5m else ""
        lengthm = re.search(r'\blength="(\d+)"', raw)
        base_meta = {"md5": md5, "orig_size": int(lengthm.group(1)) if lengthm else 0}
        if not md5:
            return "no_md5", "", base_meta, "image+xml"
        if not self.account_dir:
            return "no_account_dir", "", base_meta, "image"

        hl = _image_hardlink_map(self.dec_dir)
        hl_fn = hl.get(md5)
        tw = re.search(r'\bcdnthumbwidth="(\d+)"', raw)
        th = re.search(r'\bcdnthumbheight="(\d+)"', raw)
        tw_v = int(tw.group(1)) if tw else 0
        th_v = int(th.group(1)) if th else 0
        cands = _candidate_image_files(self.account_dir, item["chat_id"], item["ts"], hl_fn,
                                       self._img_dirs_cache)
        if not cands:
            reason = "hardlink 无此图且同会话附近没有缓存文件（可能未下载到本机）"
            return "no_local_file", "", {**base_meta, "reason": reason}, "image"

        mk = self._get_media_key()
        if not mk:
            return "no_media_key", "", {**base_meta, "file": os.path.basename(cands[0][0])}, "image"
        aes = mk["aes_key"].encode("ascii")
        xox = int(mk["xor_key"])
        desired_ar = (tw_v / th_v) if (tw_v and th_v) else 0.0
        best = None
        wxgf_any = None
        for path, by, is_thumb, mt in cands:
            if path in self._claimed_images:
                continue
            blob, ext = _decrypt_dat_file(path, aes, xox)
            if blob is None:
                if ext == "wxgf" and wxgf_any is None:
                    wxgf_any = (path, by, is_thumb, mt)
                continue
            if ext not in ("jpg", "png", "webp", "gif"):
                continue
            w, h = _image_dims(blob)
            ar_diff = 0.0
            if desired_ar and w and h:
                ar_diff = abs((w / float(h)) - desired_ar) / desired_ar
                if ar_diff > (0.06 if is_thumb else 0.12):
                    continue
            score = (1 if is_thumb else 0, round(ar_diff, 4), abs(mt - item["ts"]))
            if best is None or score < best[0]:
                best = (score, path, by, is_thumb, blob, ext, (w, h), ar_diff, mt)
        if best is None:
            if wxgf_any is not None:
                path, by, is_thumb, mt = wxgf_any
                self._claimed_images.add(path)
                return "unsupported_wxgf", "", {**base_meta, "file": os.path.basename(path), "by": by}, "image"
            return "no_local_file", "", {**base_meta, "reason": "本机没有匹配的缓存图片（未下载或无法解密）"}, "image"
        _score, attach, by, used_thumb, blob, ext, dims, ar_diff, mt = best
        self._claimed_images.add(attach)

        os.makedirs(self.img_dir, exist_ok=True)
        chat8 = hashlib.md5(item["chat_id"].encode("utf-8")).hexdigest()[:8]
        out_name = f"{chat8}_{item['local_id']}.{ext}"
        out_path = os.path.join(self.img_dir, out_name)
        try:
            with open(out_path, "wb") as fh:
                fh.write(blob)
        except Exception as e:
            return "error", "", {**base_meta, "error": f"写图片失败: {e}"}, "image"
        rel = os.path.join("content", "images", out_name).replace("\\", "/")
        meta = {**base_meta, "file": os.path.basename(attach), "ext": ext, "path": rel,
                "bytes": len(blob), "thumb": used_thumb, "by": by,
                "width": dims[0], "height": dims[1], "ar_diff": round(ar_diff, 4)}

        if not self.use_ocr:
            return "no_ocr", "", meta, "image"
        engine, err = self._get_ocr()
        if engine is None:
            meta["reason"] = err
            return "no_ocr", "", meta, "image"
        try:
            from PIL import Image
            with Image.open(out_path) as im:
                meta["width"], meta["height"] = im.size
        except Exception:
            pass
        text = _ocr_image(engine, out_path)
        try:
            from PIL import Image
            with Image.open(out_path) as im:
                meta["width"], meta["height"] = im.size
        except Exception:
            pass
        parser = "rapidocr" + ("+thumb" if used_thumb else "")
        if not text:
            if used_thumb:
                return "thumb_only", "", meta, parser
            return "no_text", "", meta, parser
        text, tr = _clip(text)
        # 缩略图只有一百多像素宽：太短的识别结果基本都是噪声，不写进 text（等原图缓存后重跑再补）
        if used_thumb and len(re.sub(r"\s+", "", text)) < 8:
            meta["ocr_raw"] = text
            return "thumb_only", "", meta, parser
        meta["chars"] = len(text)
        meta["truncated"] = bool(tr)
        return "ok", text, meta, parser

    # ---- 语音
    def _voice_blob(self, chat_id, local_id, ts):
        for dbn in ("media_0.db", "media_1.db"):
            con = self._voice_conn(dbn)
            if con is None:
                continue
            cache = self._voice_n2i.setdefault(dbn, {})
            if chat_id not in cache:
                try:
                    r = con.execute("SELECT rowid FROM Name2Id WHERE user_name=?", (chat_id,)).fetchone()
                    cache[chat_id] = r[0] if r else None
                except Exception:
                    cache[chat_id] = None
            rid = cache[chat_id]
            try:
                if rid is not None:
                    row = con.execute(
                        "SELECT voice_data, create_time FROM VoiceInfo WHERE chat_name_id=? AND local_id=?",
                        (rid, int(local_id))).fetchone()
                    if row and row[0]:
                        return bytes(row[0]), int(row[1] or ts)
                row = con.execute(
                    "SELECT voice_data, create_time FROM VoiceInfo WHERE local_id=? AND create_time BETWEEN ? AND ? "
                    "ORDER BY ABS(create_time-?) LIMIT 1",
                    (int(local_id), int(ts) - 5, int(ts) + 5, int(ts))).fetchone()
                if row and row[0]:
                    return bytes(row[0]), int(row[1] or ts)
            except Exception:
                continue
        return None

    def _extract_voice(self, item):
        blob = self._voice_blob(item["chat_id"], item["local_id"], item["ts"])
        if not blob:
            return "no_audio", "", {}, "voice"
        vd, ct = blob
        meta = {"bytes": len(vd)}
        codec = "silk"
        samples = None
        wav_pcm = None
        wav_rate = 24000
        if vd.startswith(b"#!OPUS_RAW_V1"):
            codec = "opus"
            try:
                samples, dur, src_rate = _decode_opus_raw(vd)
            except ImportError as e:
                return "no_opus_decoder", "", {**meta, "reason": str(e)}, "opus"
            except Exception as e:
                return "decode_error", "", {**meta, "codec": "opus", "error": f"{type(e).__name__}: {e}"}, "opus"
            meta.update({"codec": "opus", "duration_sec": round(dur, 2), "sample_rate": src_rate})
        elif vd.startswith(b"#!OPUS"):
            return "opus_unsupported", "", {**meta, "reason": "未知 OPUS 变体，暂不支持"}, "opus"
        else:
            try:
                pcm = _decode_silk_to_pcm(vd)
            except FileNotFoundError as e:
                return "no_decoder", "", {**meta, "reason": str(e)}, "silk"
            except Exception as e:
                return "decode_error", "", {**meta, "error": f"{type(e).__name__}: {e}"}, "silk"
            wav_pcm, wav_rate = pcm, 24000
            meta["codec"] = "silk"
            meta["duration_sec"] = round(len(pcm) / 2.0 / 24000.0, 2)
            samples = _pcm24k_to_16k(pcm)

        if self.keep_audio:
            os.makedirs(self.audio_dir, exist_ok=True)
            chat8 = hashlib.md5(item["chat_id"].encode("utf-8")).hexdigest()[:8]
            dst = os.path.join(self.audio_dir, f"{chat8}_{item['local_id']}.wav")
            try:
                import wave
                if wav_pcm is not None:
                    frames, rate = wav_pcm, wav_rate
                else:
                    import numpy as np
                    frames = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
                    rate = 16000
                w = wave.open(dst, "wb")
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(frames)
                w.close()
                meta["wav"] = os.path.join("content", "voices", os.path.basename(dst)).replace("\\", "/")
            except Exception:
                pass
        if not self.use_asr:
            return "no_asr", "", meta, codec
        asr = self._get_asr()
        if not asr.ok:
            meta["reason"] = asr.err
            return "no_asr", "", meta, codec
        try:
            text = asr.transcribe(samples)
        except Exception as e:
            meta["error"] = f"{type(e).__name__}: {e}"
            return "asr_error", "", meta, codec
        meta["asr"] = asr.name
        meta["language"] = self.asr_language
        text, tr = _clip(text)
        meta["chars"] = len(text)
        meta["truncated"] = bool(tr)
        if not re.sub(r"[\s，。！？、,.!?…~～\-—:：;；\"“”'‘’()（）]+", "", text):
            return "no_speech", "", meta, codec
        return "ok", text, meta, codec

    # ---- 文件
    def _extract_file(self, item):
        raw = item.get("raw") or ""
        m = re.search(r"<title>(.*?)</title>", raw, re.S)
        title = L._xml_node_text(m.group(1)) if m else ""
        mext = re.search(r"<fileext>(.*?)</fileext>", raw, re.S)
        ext = (L._xml_node_text(mext.group(1)) if mext else "").lower().lstrip(".")
        mtot = re.search(r"<totallen>(.*?)</totallen>", raw, re.S)
        try:
            total = int(L._xml_node_text(mtot.group(1))) if mtot else 0
        except Exception:
            total = 0
        if not ext and "." in title:
            ext = title.rsplit(".", 1)[-1].lower()
        meta = {"filename": title, "ext": ext, "orig_size": total}
        if not self.use_files:
            return "no_extract", "", meta, "file"
        if not self.account_dir:
            return "no_account_dir", "", meta, "file"
        fp = _find_file_on_disk(self.account_dir, item["ts"], title)
        if not fp:
            return "file_missing", "", {**meta, "reason": "本机 msg/file 下没有这个文件（可能未下载或已清理）"}, "file"
        meta["size"] = os.path.getsize(fp)
        meta["path"] = os.path.relpath(fp, self.account_dir).replace("\\", "/")
        status, text, fmeta, parser = extract_file_text(fp, ext)
        meta.update({k: v for k, v in (fmeta or {}).items() if k not in ("ext", "size")})
        return status, text, meta, parser

    def extract_one(self, item):
        kind = item["kind"]
        try:
            if kind == "image":
                status, text, meta, parser = self._extract_image(item)
            elif kind == "voice":
                status, text, meta, parser = self._extract_voice(item)
            elif kind == "file":
                status, text, meta, parser = self._extract_file(item)
            else:
                status, text, meta, parser = "unsupported", "", {}, ""
        except Exception as e:
            status, text, meta, parser = "error", "", {"error": f"{type(e).__name__}: {e}"}, ""
        return {
            "chat_id": item["chat_id"], "local_id": item["local_id"],
            "chat_name": item.get("chat_name", ""), "sender": item.get("sender", ""),
            "ts": item.get("ts", 0), "kind": kind, "status": status,
            "text": text or "", "meta": meta or {}, "parser": parser or "",
        }


# ---------------------------------------------------------------- 批量入口

def run_extract(out_dir, workdir, dec_dir=None, account_dir=None, account="", me="",
                days=7, start=None, end=None, types=("image", "voice", "file"),
                chat=None, limit=0, force=False, use_ocr=True, use_asr=True,
                use_files=True, model_dir=None, keep_audio=False, asr_language="zh",
                threads=2, echo=print, verbose=False):
    """批量提取，写入 <out>/index/content.db。返回统计 dict。"""
    out_dir = os.path.abspath(out_dir)
    workdir = os.path.abspath(workdir)
    dec_dir = os.path.abspath(dec_dir) if dec_dir else os.path.join(workdir, "decrypted")
    if not os.path.isdir(dec_dir):
        raise SystemExit("明文数据目录不存在: %s（先跑 all/decrypt）" % dec_dir)
    now = int(time.time())
    if start is None:
        start = now - int(days or 7) * 86400
    if end is None:
        end = now + 86400
    t0 = time.time()
    targets = collect_targets(dec_dir, int(start), int(end), types=types, chat_filter=chat, me=me)
    db_path = content_db_path(out_dir)
    store = ContentStore(db_path)
    ext = Extractor(out_dir, dec_dir, account_dir, account, workdir,
                    use_ocr=use_ocr, use_asr=use_asr, use_files=use_files,
                    model_dir=model_dir, keep_audio=keep_audio,
                    asr_language=asr_language, threads=threads)
    stats = {"total": len(targets), "processed": 0, "skipped": 0, "ok": 0, "by_status": {}, "by_kind": {},
             "db": db_path, "scanned": len(targets)}
    stopped = False
    try:
        for idx, item in enumerate(targets, 1):
            prev = store.get(item["chat_id"], item["local_id"])
            if prev is not None and not force and prev not in RETRYABLE:
                stats["skipped"] += 1
                continue
            if limit and stats["processed"] >= int(limit):
                stopped = True
                break
            res = ext.extract_one(item)
            store.upsert(res)
            stats["processed"] += 1
            status = res["status"]
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
            k = res["kind"]
            kd = stats["by_kind"].setdefault(k, {"processed": 0, "ok": 0})
            kd["processed"] += 1
            if status == "ok":
                stats["ok"] += 1
                kd["ok"] += 1
            if verbose:
                short = (res.get("text") or "").replace("\n", " ")[:60]
                echo(f"[{idx}/{len(targets)}] {k} {item['local_id']} → {status} {short}")
    finally:
        ext.close()
        store.close()
    stats["seconds"] = round(time.time() - t0, 1)
    stats["stopped_by_limit"] = stopped
    echo("提取完成：扫描 %d 条 → 处理 %d · 跳过(已有结果) %d · 成功 %d · 用时 %ss"
         % (stats["total"], stats["processed"], stats["skipped"], stats["ok"], stats["seconds"]))
    if stats["by_kind"]:
        parts = []
        for k in ("image", "voice", "file"):
            if k in stats["by_kind"]:
                d = stats["by_kind"][k]
                parts.append(f"{k} 处理{d['processed']}/成功{d['ok']}")
        echo("  " + " · ".join(parts))
    if stats["by_status"]:
        echo("  状态：" + " · ".join(f"{k}={v}" for k, v in sorted(stats["by_status"].items(), key=lambda x: -x[1])))
    if not use_ocr or (ext._ocr_checked and ext._ocr is None):
        echo("  OCR 未启用/不可用：pip install rapidocr-onnxruntime（装好后重跑会自动补做）")
    if not use_asr or (ext._asr_checked and ext._asr and not ext._asr.ok):
        msg = (ext._asr.err if (ext._asr is not None and getattr(ext._asr, "err", "")) else "未启用")
        echo("  ASR 未启用/不可用：" + msg)
    echo("  结果库：" + db_path)
    return stats


def print_contents(rows, total, out=print, full=False):
    out(f"共 {total} 条有内容的提取记录")
    for r in rows:
        text = (r.get("text") or "").replace("\r", " ").replace("\n", " ⏎ ")
        if not full:
            text = text[:160] + ("…" if len(text) > 160 else "")
        meta = r.get("meta") or {}
        extra = ""
        if r["kind"] == "file":
            extra = f" [{meta.get('filename', '')}]"
        elif r["kind"] == "voice":
            extra = f" [语音 {meta.get('duration_sec', '?')}s]"
        out(f"[{r.get('time', '')}] {r.get('chat_name') or r.get('chat_id')} · {r.get('sender') or ''} · {r['kind']}/{r['status']}{extra}")
        if text:
            out("    " + text)
