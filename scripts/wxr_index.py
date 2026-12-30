# -*- coding: utf-8 -*-
"""index：把归档（archive/<account>/）压成单个 SQLite 库 + FTS5 全文索引，供 search 秒查。

设计：
- 产物只有一个文件：<out>/index/messages.db（messages 表 + chats 表 + messages_fts 虚表 + meta 表）。
- 全文索引用 FTS5 trigram 分词器（SQLite >= 3.34，Python 3.11+ 自带），中文不需要额外分词库；
  代价：trigram 只对 >=3 个字符的子串走索引，1–2 个字（如「报销」）自动退回 LIKE 扫描（结果一样，只是慢些）。
- 每次整库重建（临时文件 + os.replace 原子替换）；meta 里记归档的 generated_at，search 用它判断索引是否过期。
- 只读查询；库本身不含任何网络行为。
"""

import datetime
import json
import os
import sqlite3
import time


SCHEMA = """
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE chats(
  chat_id TEXT PRIMARY KEY,
  name TEXT,
  kind TEXT,
  n INTEGER,
  first_ts INTEGER,
  last_ts INTEGER
);
CREATE TABLE messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT,
  chat TEXT,
  sender TEXT,
  ts INTEGER,
  time TEXT,
  type TEXT,
  text TEXT,
  local_id INTEGER
);
CREATE VIRTUAL TABLE messages_fts USING fts5(
  text, sender, chat,
  content='messages', content_rowid='id',
  tokenize='trigram'
);
"""


def _ts_of(s):
    """'YYYY-MM-DDTHH:MM:SS' → int 时间戳；解析失败返回 None。"""
    if not s:
        return None
    s = str(s).strip().replace("T", " ")[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return int(datetime.datetime.strptime(s, fmt).timestamp())
        except ValueError:
            continue
    return None


def default_db(out_dir):
    return os.path.join(out_dir, "index", "messages.db")


def _connect(path, ro=False):
    if ro:
        from urllib.parse import quote
        con = sqlite3.connect("file:" + quote(path.replace("\\", "/"), safe="/") + "?mode=ro", uri=True)
    else:
        con = sqlite3.connect(path)
    return con


def build_index(archive_dir, db_path, echo=print):
    """从归档重建索引库。返回统计 dict。"""
    summ_path = os.path.join(archive_dir, "_summary.json")
    if not os.path.exists(summ_path):
        raise SystemExit("归档目录缺少 _summary.json: " + archive_dir + "（先跑 archive/all）")
    summ = json.load(open(summ_path, encoding="utf-8"))
    convs = summ.get("conversations", [])
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        try:
            os.remove(tmp)
        except OSError:
            pass
    t0 = time.time()
    con = sqlite3.connect(tmp)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute("PRAGMA temp_store=MEMORY")
    try:
        con.executescript(SCHEMA)
        n_msg = 0
        for c in convs:
            jp = os.path.join(archive_dir, *str(c.get("json", "")).split("/"))
            if not os.path.exists(jp):
                continue
            try:
                doc = json.load(open(jp, encoding="utf-8"))
            except Exception:
                continue
            cid = str(c.get("id") or doc.get("id") or "")
            name = str(c.get("name") or doc.get("name") or cid)
            kind = str(c.get("kind") or doc.get("kind") or "")
            rows = []
            for m in doc.get("messages", []):
                ts = _ts_of(m.get("timestamp") or m.get("time"))
                lid = m.get("id")
                try:
                    lid = int(lid) if lid is not None else None
                except Exception:
                    lid = None
                rows.append((cid, name, str(m.get("sender") or ""), ts or 0,
                             str(m.get("timestamp") or "")[:19].replace("T", " "),
                             str(m.get("type") or ""), str(m.get("content") or ""), lid))
            if rows:
                con.executemany(
                    "INSERT INTO messages(chat_id, chat, sender, ts, time, type, text, local_id) VALUES (?,?,?,?,?,?,?,?)", rows)
                n_msg += len(rows)
                ts_list = [r[3] for r in rows if r[3]]
                con.execute(
                    "INSERT OR REPLACE INTO chats(chat_id,name,kind,n,first_ts,last_ts) VALUES (?,?,?,?,?,?)",
                    (cid, name, kind, len(rows), min(ts_list) if ts_list else 0, max(ts_list) if ts_list else 0))
        # 一次性灌全文索引（比逐行快很多）
        con.execute("INSERT INTO messages_fts(rowid, text, sender, chat) SELECT id, text, sender, chat FROM messages")
        con.execute("CREATE INDEX idx_msg_chat_ts ON messages(chat_id, ts)")
        con.execute("CREATE INDEX idx_msg_chat_lid ON messages(chat_id, local_id)")
        con.execute("CREATE INDEX idx_msg_ts ON messages(ts)")
        con.execute("CREATE INDEX idx_msg_sender ON messages(sender)")
        meta = {
            "version": "2",
            "built_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "archive_generated_at": str(summ.get("generated_at") or ""),
            "archive_dir": os.path.abspath(archive_dir),
            "account": str(summ.get("account") or ""),
            "n_messages": str(n_msg),
            "n_chats": str(len(convs)),
        }
        con.executemany("INSERT OR REPLACE INTO meta(k,v) VALUES (?,?)", list(meta.items()))
        con.commit()
    finally:
        con.close()
    os.replace(tmp, db_path)
    stats = {
        "db": os.path.abspath(db_path),
        "size_mb": round(os.path.getsize(db_path) / 1e6, 1),
        "messages": n_msg,
        "chats": len(convs),
        "seconds": round(time.time() - t0, 1),
        "archive_generated_at": meta["archive_generated_at"],
    }
    echo(f"索引完成：{stats['messages']:,} 条 / {stats['chats']} 个会话 → {stats['size_mb']} MB，用时 {stats['seconds']}s")
    return stats


def read_meta(db_path):
    try:
        con = _connect(db_path, ro=True)
        d = dict(con.execute("SELECT k, v FROM meta").fetchall())
        con.close()
        return d
    except Exception:
        return {}


def index_status(db_path, summ_generated_at=None):
    """返回 'ok' / 'stale' / 'missing'。"""
    if not os.path.exists(db_path):
        return "missing"
    meta = read_meta(db_path)
    if not meta:
        return "missing"
    if str(meta.get("version") or "") != "2":
        return "stale"   # v1 索引没有 local_id，需要重建才能和 content.db 对齐
    if summ_generated_at and str(meta.get("archive_generated_at") or "") != str(summ_generated_at):
        return "stale"
    return "ok"


def _like(s):
    return "%" + str(s).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search_index(db_path, query, chat=None, sender=None, since=None, until=None, limit=30, offset=0):
    """在索引里搜。返回 (hits, total, mode)。

    hits: [(time, chat, sender, text)]；mode: 'fts'（trigram 索引）或 'like'（1–2 字/特殊短词退回扫描）。
    """
    q = (query or "").strip()
    if not q:
        return [], 0, "fts"
    terms = q.split()
    use_fts = all(len(t) >= 3 for t in terms)  # trigram 至少要 3 个字符
    conds, params = [], []
    if chat:
        conds.append("(m.chat LIKE ? ESCAPE '\\' OR m.chat_id LIKE ? ESCAPE '\\')")
        params += [_like(chat), _like(chat)]
    if sender:
        conds.append("m.sender LIKE ? ESCAPE '\\'")
        params.append(_like(sender))
    ts_from = _ts_of(since)
    ts_to = _ts_of(until)
    if ts_from:
        conds.append("m.ts >= ?")
        params.append(ts_from)
    if ts_to:
        conds.append("m.ts <= ?")
        params.append(ts_to + (86399 if len(str(until).strip()) <= 10 else 0))
    con = _connect(db_path, ro=True)
    try:
        if use_fts:
            match = " AND ".join('"' + t.replace('"', '""') + '"' for t in terms)
            base = "FROM messages_fts f JOIN messages m ON m.id = f.rowid WHERE messages_fts MATCH ?"
            p0 = [match] + params
            where = "" if not conds else " AND " + " AND ".join(conds)
            total = con.execute("SELECT count(*) " + base + where, p0).fetchone()[0]
            rows = con.execute(
                "SELECT m.time, m.chat, m.sender, m.text " + base + where +
                " ORDER BY m.ts DESC, m.id DESC LIMIT ? OFFSET ?", p0 + [limit, offset]).fetchall()
            return rows, total, "fts"
        conds.append("(m.text LIKE ? ESCAPE '\\' OR m.sender LIKE ? ESCAPE '\\' OR m.chat LIKE ? ESCAPE '\\')")
        like = _like(q)
        params += [like, like, like]
        where = " AND ".join(conds)
        total = con.execute("SELECT count(*) FROM messages m WHERE " + where, params).fetchone()[0]
        rows = con.execute(
            "SELECT m.time, m.chat, m.sender, m.text FROM messages m WHERE " + where +
            " ORDER BY m.ts DESC, m.id DESC LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
        return rows, total, "like"
    finally:
        con.close()
