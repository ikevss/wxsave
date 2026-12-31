# -*- coding: utf-8 -*-
"""serve — wxsave 本机聊天可视化服务（只读 + 可选实时追新）。

起一个只绑 127.0.0.1 的小服务，把「一次性静态报告」换成「打开网址就能看」：

  /                     打包好的 chatlog-web 界面（vendor/chatlog-web/）
  /api/v1/session       会话列表（最近消息时间、预览、条数）
  /api/v1/contact       联系人（只列好友 / 群聊 / 企微，不含本人、公众号、陌生人）
  /api/v1/chatroom      群聊
  /api/v1/chatlog       聊天记录：talker / keyword / time / limit / offset / format
  /api/v1/stats         近 N 天全量统计（趋势、类型、7x24 热力、词频、群排行）
  /api/v1/relations     关系分析：私聊双方 / 群成员互动（口径全部返回在 meta 里）
  /api/v1/updates       实时追新的版本号（前端轮询，变了就自动刷新）
  /api/v1/summary       概览与数据新鲜度

安全与边界：
- 默认只监听 127.0.0.1，并校验 Host 头，防 DNS rebinding；--host 才会对外。
- 只读 index/messages.db；只有 --live 时由后台追新线程往索引追加新消息（不动微信原库）。
- 不发消息、不写标签、不改微信数据。
"""
from __future__ import annotations

import csv
import datetime
import glob
import hashlib
import json
import mimetypes
import os
import queue
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import webbrowser
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import wxr_brand as BR
import wxr_index as IX
import wxr_lib as L

DEFAULT_PORT = 8765
DEFAULT_HOST = "127.0.0.1"
SESSION_GAP = 1800      # 30 分钟算一段新聊天
REPLY_CAP = 1800        # 只统计 30 分钟内的换人回复
TYPE_ORDER = [("text", "文本"), ("image", "图片"), ("video", "视频"), ("voice", "语音"), ("file", "文件")]
TYPE_MAP = {"文本": "text", "图片": "image", "视频": "video", "语音": "voice",
            "链接/文件": "file", "文件": "file", "表情": "text", "系统": "text", "其他": "text"}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LAT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{1,}")
_URL_RE = re.compile(r"https?://\S+")
_PH_RE = re.compile(r"\[[^\[\]\n]{1,10}\]")
_AT_RE = re.compile(r"@[^\s\u2005]+")
_STOP_CH = set("的了是吗呢啊吧哦嗯哈呀嘛着啦咯呗")
_STOP_WORDS = set("""
我们 你们 他们 她们 这个 那个 就是 可以 已经 没有 不是 一个 还是 什么 好的 哈哈 一下 今天 明天 然后 现在 谢谢
大家 自己 这样 那样 知道 觉得 可能 应该 但是 因为 所以 如果 怎么 时候 东西 事情 问题 需要 一些 不会 不能
这种 那种 有点 一直 其实 比较 非常 真的 是不是 有没有 为什么 怎么样 还有 之后 以前 以后 这些 那些
""".split())
_LAT_STOP = set("the and that with this for you are was have not but from they will can http https www com".split())


# ---------------------------------------------------------------- 小工具

def _iso(ts) -> str:
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%dT%H:%M:%S")
    except Exception:
        return ""


def _day(ts) -> str:
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d")
    except Exception:
        return ""


def _pct(values, p):
    if not values:
        return 0
    vals = sorted(values)
    k = max(0, min(len(vals) - 1, int(round((p / 100.0) * (len(vals) - 1)))))
    return vals[k]


def fmt_wait(sec) -> str:
    sec = int(sec or 0)
    if sec < 60:
        return f"{sec} 秒"
    if sec < 3600:
        return f"{round(sec / 60)} 分钟"
    if sec < 86400:
        return f"{sec / 3600:.1f} 小时"
    return f"{sec / 86400:.1f} 天"


def mine_words(texts, topn=30):
    """纯标准库中文关键词：2–4 字连续片段按频次挖掘 + 长词压制短词（不依赖分词库）。"""
    grams = Counter()
    latin = Counter()
    for t in texts:
        if not t:
            continue
        s = _URL_RE.sub(" ", t)
        s = _PH_RE.sub(" ", s)
        s = _AT_RE.sub(" ", s)
        for run in _CJK_RE.findall(s):
            n_run = len(run)
            for n in (2, 3, 4):
                if n_run < n:
                    break
                for i in range(n_run - n + 1):
                    g = run[i:i + n]
                    if any(ch in _STOP_CH for ch in g) or g in _STOP_WORDS:
                        continue
                    grams[g] += 1
        for w in _LAT_RE.findall(s):
            w = w.lower()
            if len(w) >= 2 and w not in _LAT_STOP and not w.isdigit():
                latin[w] += 1
    cand = [(g, c) for g, c in grams.items() if c >= 3]
    cand.sort(key=lambda kv: (-kv[1], -len(kv[0])))
    cand = cand[:260]
    keep = []
    for g, c in cand:
        dominated = False
        for h, hc in keep:
            if g in h and hc >= 0.55 * c:
                dominated = True
                break
        if not dominated:
            keep.append((g, c))
    out = [(w, c) for w, c in latin.items() if c >= 3] + keep
    out.sort(key=lambda kv: (-kv[1], -len(kv[0])))
    seen, res = set(), []
    for w, c in out:
        if w in seen:
            continue
        seen.add(w)
        res.append({"name": w, "value": int(c)})
        if len(res) >= topn:
            break
    return res


def _pairs(seq):
    for i in range(len(seq) - 1):
        yield seq[i], seq[i + 1]


# ---------------------------------------------------------------- 提取结果展示

def _short_line(text: str, n: int):
    s = re.sub(r"\s+", " ", (text or "")).strip()
    return s[:n] + ("…" if len(s) > n else "")


def _decorate_content(orig: str, ex):
    """把 content.db 里的提取结果（语音转写 / 文件正文 / 图片文字）接到消息正文后面，
    让网页聊天记录直接能看到（不依赖前端改动）。原文与完整提取结果仍在 extract 字段里。"""
    if not ex:
        return orig or ""
    orig = orig or ""
    kind = ex.get("kind") or ""
    st = ex.get("status") or ""
    text = (ex.get("text") or "").strip()
    if kind == "voice":
        if st == "ok" and text:
            return (orig or "[语音]") + "\n转写：" + text
        hints = {"no_speech": "（未识别到说话内容）", "no_audio": "（本机没有语音数据）",
                 "no_asr": "（未转写：缺语音识别模型）", "no_decoder": "（未转写：缺解码器）",
                 "no_opus_decoder": "（未转写：缺 OPUS 解码组件）", "decode_error": "（未转写：解码失败）",
                 "asr_error": "（未转写：识别出错）"}
        h = hints.get(st)
        return (orig + "\n" + h) if h else orig
    if kind == "file":
        if st == "ok" and text:
            return orig + "\n[文件正文·共 %d 字] %s" % (len(text), _short_line(text, 400))
        hints = {"file_missing": "（本机没有这个文件，未读正文）", "pdf_no_text": "（PDF 无文字层，未读到正文）",
                 "pdf_encrypted": "（PDF 已加密，未读正文）", "unsupported": "（该格式暂不支持读正文）",
                 "error": "（读正文时出错）", "no_extract": "（未读正文）"}
        h = hints.get(st)
        return (orig + "\n" + h) if h else orig
    if kind == "image":
        if st == "ok" and text:
            return (orig or "[图片]") + "\n[图片文字] " + _short_line(text, 160)
        if st == "thumb_only":
            return (orig or "[图片]") + "\n（仅缩略图，文字未识别）"
        return orig
    return orig


# ---------------------------------------------------------------- 数据仓

class Store:
    def __init__(self, out_dir, db_path, dist_dir):
        self.out = out_dir
        self.db = db_path
        self.dist = dist_dir
        self.rev = int(time.time())
        self.added = 0
        self.latest_ts = 0
        self.live = False
        self.live_error = ""
        self.feed = []                 # 最近的新消息事件（给网页通知/未读用）
        self.feed_seq = int(time.time() * 1000)
        self.write_lock = threading.Lock()
        self.cache = {}
        self.cache_lock = threading.Lock()
        self.meta = IX.read_meta(db_path)
        self.content_db = os.path.join(os.path.dirname(os.path.abspath(db_path)), "content.db")
        self.contacts = self._load_contacts()
        try:
            con = self.conn()
            con.execute("PRAGMA journal_mode=WAL")
            con.commit()
            row = con.execute("SELECT max(ts) FROM messages").fetchone()
            self.latest_ts = int(row[0] or 0) if row else 0
            con.close()
        except Exception:
            pass

    def conn(self):
        con = sqlite3.connect(self.db, timeout=8)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=8000")
        if os.path.isfile(self.content_db):
            try:
                con.execute("ATTACH DATABASE ? AS cdb", (self.content_db,))
            except Exception:
                pass
        return con

    def _load_contacts(self):
        p = os.path.join(self.out, "contacts.csv")
        rows = []
        if not os.path.exists(p):
            return rows
        try:
            with open(p, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    rows.append(r)
        except Exception:
            pass
        return rows

    # ---------- 列表接口

    def session_list(self):
        con = self.conn()
        try:
            rows = con.execute("""
                SELECT c.chat_id, c.name, c.kind, c.n, c.first_ts, c.last_ts,
                  (SELECT m.text FROM messages m WHERE m.chat_id = c.chat_id ORDER BY m.ts DESC, m.id DESC LIMIT 1) AS last_text,
                  (SELECT m.sender FROM messages m WHERE m.chat_id = c.chat_id ORDER BY m.ts DESC, m.id DESC LIMIT 1) AS last_sender
                FROM chats c ORDER BY c.last_ts DESC""").fetchall()
        finally:
            con.close()
        out = []
        for r in rows:
            cid = r["chat_id"] or ""
            kind = "room" if (r["kind"] in ("group", "room") or cid.endswith("@chatroom")) else "contact"
            txt = (r["last_text"] or "").replace("\n", " ").strip()
            sender = r["last_sender"] or ""
            preview = (f"{sender}: {txt}" if sender and sender != "我" else txt)[:60]
            out.append({
                "id": cid, "name": r["name"] or cid, "kind": kind, "isChatRoom": kind == "room",
                "count": int(r["n"] or 0), "lastMessageTime": _iso(r["last_ts"]), "preview": preview,
            })
        return out

    def contact_list(self):
        out = []
        for r in self.contacts:
            if (r.get("是否本人") or "").strip() == "是":
                continue
            cat = (r.get("类别") or "").strip()
            friend = (r.get("是否好友") or "").strip() == "是"
            has_chat = (r.get("有私聊会话") or "").strip() == "是"
            # 联系人列表只放“人”：好友、企微联系人、有私聊会话的人；群聊/公众号/系统号不放这里
            if cat in ("群聊", "公众号", "系统号"):
                continue
            if not (friend or has_chat or cat == "企微联系人"):
                continue
            cid = (r.get("账号ID") or "").strip()
            name = (r.get("显示名") or r.get("备注") or r.get("昵称") or cid).strip()
            out.append({
                "UserName": cid, "id": cid, "name": name,
                "NickName": (r.get("昵称") or "").strip(), "nickname": (r.get("昵称") or "").strip(),
                "Remark": (r.get("备注") or "").strip(), "remark": (r.get("备注") or "").strip(),
                "Alias": (r.get("微信号") or "").strip(), "alias": (r.get("微信号") or "").strip(),
                "category": cat, "kind": "contact",
            })
        return out

    def chatroom_list(self):
        out = []
        seen = set()
        for r in self.contacts:
            if (r.get("类别") or "").strip() != "群聊":
                continue
            cid = (r.get("账号ID") or "").strip()
            if not cid:
                continue
            seen.add(cid)
            name = (r.get("显示名") or r.get("备注") or r.get("昵称") or cid).strip()
            out.append({"UserName": cid, "id": cid, "name": name, "NickName": name,
                        "Remark": (r.get("备注") or "").strip(), "Owner": "", "UserCount": None, "kind": "room"})
        # 有聊天记录但通讯录里没归到群聊的，补上
        for s in self.session_list():
            if s["kind"] == "room" and s["id"] not in seen:
                out.append({"UserName": s["id"], "id": s["id"], "name": s["name"], "NickName": s["name"],
                            "Remark": "", "Owner": "", "UserCount": None, "kind": "room"})
        return out

    # ---------- 聊天记录

    def chatlog(self, talker="", keyword="", time_range="", limit=20, offset=0):
        conds, params = [], []
        talkers = [t.strip() for t in re.split(r"[,，\n]", talker or "") if t.strip()]
        if talkers:
            ors, ps = [], []
            for t in talkers:
                ors.append("(m.chat_id = ? OR m.chat = ?)")
                ps += [t, t]
            conds.append("(" + " OR ".join(ors) + ")")
            params += ps
        kw = (keyword or "").strip()
        if kw:
            terms = kw.split()
            like = "%" + kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            has_cdb = os.path.isfile(self.content_db)
            ext_cond = (" OR EXISTS (SELECT 1 FROM cdb.contents c WHERE c.chat_id = m.chat_id "
                        "AND c.local_id = m.local_id AND c.text LIKE ? ESCAPE '\\')")
            if terms and all(len(t) >= 3 for t in terms):
                match = " AND ".join('"' + t.replace('"', '""') + '"' for t in terms)
                if has_cdb:
                    conds.append("(m.id IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)" + ext_cond + ")")
                    params += [match, like]
                else:
                    conds.append("m.id IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)")
                    params.append(match)
            else:
                if has_cdb:
                    conds.append("(m.text LIKE ? ESCAPE '\\'" + ext_cond + ")")
                    params += [like, like]
                else:
                    conds.append("m.text LIKE ? ESCAPE '\\'")
                    params.append(like)
        ts_from, ts_to = _parse_time_param(time_range)
        if ts_from:
            conds.append("m.ts >= ?")
            params.append(ts_from)
        if ts_to:
            conds.append("m.ts <= ?")
            params.append(ts_to)
        where = (" WHERE " + " AND ".join(conds)) if conds else ""
        con = self.conn()
        try:
            total = con.execute("SELECT count(*) FROM messages m" + where, params).fetchone()[0]
            rows = con.execute(
                "SELECT m.id, m.local_id, m.chat_id, m.chat, m.sender, m.ts, m.time, m.type, m.text FROM messages m" + where +
                " ORDER BY m.ts DESC, m.id DESC LIMIT ? OFFSET ?", params + [int(limit), int(offset)]).fetchall()
        finally:
            con.close()
        ex_map = self._extract_map(rows)
        out = []
        for r in rows:
            sender = r["sender"] or ""
            ex = ex_map.get((r["chat_id"], r["local_id"]))
            item = {
                "id": r["id"], "seq": r["id"], "localId": r["local_id"],
                "senderId": "", "senderName": sender or "未知发送者",
                "sender": sender, "time": _iso(r["ts"]),
                "content": _decorate_content(r["text"] or "", ex),
                "type": r["type"] or "文本", "talkerId": r["chat_id"], "talkerName": r["chat"] or r["chat_id"],
                "isSelf": sender == "我",
            }
            if ex:
                item["extract"] = ex
            out.append(item)
        return out, int(total)

    def _extract_map(self, rows):
        """按 (chat_id, local_id) 取 content.db 里的图片/语音/文件提取结果。"""
        pairs = [(r["chat_id"], r["local_id"]) for r in rows if r["local_id"] is not None]
        if not pairs or not os.path.isfile(self.content_db):
            return {}
        out = {}
        try:
            from urllib.parse import quote
            cdb = sqlite3.connect("file:" + quote(self.content_db.replace("\\", "/"), safe="/") + "?mode=ro", uri=True)
            for cid, lid in pairs:
                er = cdb.execute("SELECT kind,status,text,meta FROM contents WHERE chat_id=? AND local_id=?",
                                 (cid, int(lid))).fetchone()
                if not er:
                    continue
                try:
                    meta = json.loads(er[3] or "{}")
                except Exception:
                    meta = {}
                out[(cid, int(lid))] = {"kind": er[0], "status": er[1], "text": er[2] or "", "meta": meta}
            cdb.close()
        except Exception:
            return {}
        return out

    # ---------- 一句话简报（给 AI / 语音对话快速取数）

    def brief(self, days=7, limit=10, msgs=300):
        """近 N 天联系过谁、聊了啥：按最近消息时间列出会话 + 本地关键词 + 最后一句。
        纯 SQLite 查询 + 本地词频，不调用大模型；几十毫秒内返回。"""
        days = max(1, min(365, int(days or 7)))
        limit = max(1, min(50, int(limit or 10)))
        now = int(time.time())
        start = now - days * 86400
        has_cdb = os.path.isfile(self.content_db)
        con = self.conn()
        out = []
        try:
            total = con.execute("SELECT COUNT(DISTINCT chat_id) FROM messages WHERE ts>=?", (start,)).fetchone()[0]
            rows = con.execute(
                "SELECT chat_id, chat, COUNT(*) AS n, MAX(ts) AS last_ts FROM messages "
                "WHERE ts>=? GROUP BY chat_id ORDER BY last_ts DESC LIMIT ?", (start, limit)).fetchall()
            for r in rows:
                cid = r["chat_id"]
                mrows = con.execute(
                    "SELECT text, ts, sender, type FROM messages WHERE chat_id=? AND ts>=? "
                    "ORDER BY ts DESC LIMIT ?", (cid, start, msgs)).fetchall()
                texts = [(x["text"] or "") for x in mrows if x["text"]]
                with_ex = 0
                if has_cdb:
                    try:
                        erows = con.execute(
                            "SELECT text FROM cdb.contents WHERE chat_id=? AND ts>=? AND status='ok' AND text<>'' LIMIT 80",
                            (cid, start)).fetchall()
                        for er in erows:
                            if er[0]:
                                texts.append(er[0])
                                with_ex += 1
                    except Exception:
                        pass
                topics = [w["name"] for w in mine_words(texts, 6)]
                last = mrows[0] if mrows else None
                kind = "群聊" if (cid.endswith("@chatroom") or (r["chat"] or "").startswith("[群]")) else "私聊"
                out.append({
                    "id": cid, "name": r["chat"] or cid, "kind": kind,
                    "messages": int(r["n"]), "last_time": _iso(r["last_ts"]),
                    "last_message": ((last["text"] or "")[:80] if last else ""),
                    "topics": topics, "with_extracted": with_ex,
                })
        finally:
            con.close()
        return {
            "range": {"days": days, "start": _iso(start), "end": _iso(now)},
            "total_chats": int(total or 0), "returned": len(out), "items": out,
            "note": "事实摘要：按最近消息时间排序；topics 是消息文本+已提取的语音/文件/图片文字里的本地高频词，不是大模型总结",
        }

    # ---------- 统计

    def stats(self, days=7):
        days = max(1, min(3650, int(days or 7)))
        key = ("stats", days, self.rev)
        with self.cache_lock:
            if key in self.cache:
                return self.cache[key]
        now = datetime.datetime.now()
        start_day = (now - datetime.timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
        ts_from = int(start_day.timestamp())
        con = self.conn()
        try:
            rows = con.execute(
                "SELECT m.sender, m.ts, m.type, m.text, m.chat_id, m.chat, c.kind AS ckind "
                "FROM messages m LEFT JOIN chats c ON c.chat_id = m.chat_id "
                "WHERE m.ts >= ? ORDER BY m.ts", (ts_from,)).fetchall()
            total_chats = con.execute("SELECT count(*) FROM chats").fetchone()[0]
        finally:
            con.close()
        keys = [(start_day + datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days)]
        daily = Counter()
        hourly = [0] * 24
        heat = [[0] * 24 for _ in range(7)]
        types = Counter()
        senders = set()
        groups = Counter()
        texts = []
        for r in rows:
            ts = int(r["ts"] or 0)
            d = datetime.datetime.fromtimestamp(ts)
            daily[d.strftime("%Y-%m-%d")] += 1
            hourly[d.hour] += 1
            heat[d.weekday()][d.hour] += 1
            types[TYPE_MAP.get((r["type"] or "").strip(), "text")] += 1
            s = (r["sender"] or "").strip() or "未知"
            senders.add(s)
            cid = r["chat_id"] or ""
            if r["ckind"] in ("group", "room") or cid.endswith("@chatroom"):
                groups[(cid, r["chat"] or cid)] += 1
            texts.append(r["text"] or "")
        stats = {
            "total": len(rows),
            "users": len(senders),
            "average": int(round(len(rows) / days)),
            "activeDays": sum(1 for k in keys if daily.get(k)),
            "daily": [{"date": k, "label": k[5:].replace("-", "/"), "value": daily.get(k, 0)} for k in keys],
            "types": [{"type": t, "label": lab, "value": types.get(t, 0)} for t, lab in TYPE_ORDER],
            "hourly": hourly,
            "heat": heat,
            "groups": [{"id": cid, "name": name, "value": c} for (cid, name), c in groups.most_common(10)],
            "words": mine_words(texts, 15),
            "totalSessions": int(total_chats or 0),
            "range": {"start": keys[0], "end": keys[-1], "days": days},
            "local": True,
        }
        with self.cache_lock:
            self.cache[key] = stats
        return stats

    # ---------- 关系

    def relation(self, talker, days=0):
        days = int(days or 0)
        key = ("rel", talker, days, self.rev)
        with self.cache_lock:
            if key in self.cache:
                return self.cache[key]
        res = analyze_relation(self, talker, days)
        if res and not res.get("error"):
            with self.cache_lock:
                if len(self.cache) > 40:
                    self.cache.clear()
                self.cache[key] = res
        return res

    # ---------- 实时追新

    def append_live(self, events):
        if not events:
            return
        added = 0
        with self.write_lock:
            con = self.conn()
            try:
                for ev in events:
                    cid = ev.get("chat_id") or ""
                    if not cid:
                        continue
                    ts = int(ev.get("ts") or 0)
                    tm = str(ev.get("time") or "")[:19].replace("T", " ")
                    sender = ev.get("sender") or ""
                    txt = ev.get("text") or ""
                    typ = ev.get("type") or "文本"
                    chat_name = ev.get("chat") or cid
                    kind = "group" if ev.get("kind") == "group" else "direct"
                    lid = ev.get("msg_id")
                    try:
                        lid = int(lid) if lid is not None else None
                    except Exception:
                        lid = None
                    cur = con.execute(
                        "INSERT INTO messages(chat_id, chat, sender, ts, time, type, text, local_id) VALUES (?,?,?,?,?,?,?,?)",
                        (cid, chat_name, sender, ts, tm, typ, txt, lid))
                    rid = cur.lastrowid
                    con.execute("INSERT INTO messages_fts(rowid, text, sender, chat) VALUES (?,?,?,?)",
                                (rid, txt, sender, chat_name))
                    con.execute(
                        "INSERT INTO chats(chat_id,name,kind,n,first_ts,last_ts) VALUES (?,?,?,1,?,?) "
                        "ON CONFLICT(chat_id) DO UPDATE SET n = n + 1, name = excluded.name, "
                        "first_ts = CASE WHEN chats.first_ts = 0 OR chats.first_ts > excluded.first_ts THEN excluded.first_ts ELSE chats.first_ts END, "
                        "last_ts = CASE WHEN chats.last_ts < excluded.last_ts THEN excluded.last_ts ELSE chats.last_ts END",
                        (cid, chat_name, kind, ts, ts))
                    added += 1
                    self.feed_seq += 1
                    self.feed.append({
                        "eid": self.feed_seq, "time": _iso(ts), "ts": ts,
                        "chat_id": cid, "chat_name": chat_name, "kind": kind,
                        "sender": sender, "type": typ, "text": (txt or "")[:200],
                        "is_self": sender == "我", "mention_me": bool(ev.get("mention_me")),
                    })
                    if len(self.feed) > 120:
                        self.feed = self.feed[-120:]
                    if ts > self.latest_ts:
                        self.latest_ts = ts
                con.commit()
            except Exception as e:
                self.live_error = str(e)
                try:
                    con.rollback()
                except Exception:
                    pass
            finally:
                con.close()
        if added:
            self.added += added
            self.rev += 1

    def updates(self, after=0):
        """给网页轮询：rev 变了就刷新；events 是 after 之后的新消息（给未读/浏览器通知用）。"""
        evs = [e for e in list(self.feed) if int(e.get("eid") or 0) > int(after or 0)][-40:]
        return {
            "rev": self.rev, "added": self.added, "live": bool(self.live),
            "live_error": self.live_error, "latest_ts": self.latest_ts,
            "events": evs, "last_eid": int(self.feed_seq or 0),
        }

    def summary(self):
        con = self.conn()
        try:
            n_msg = con.execute("SELECT count(*) FROM messages").fetchone()[0]
            n_chat = con.execute("SELECT count(*) FROM chats").fetchone()[0]
            rng = con.execute("SELECT min(ts), max(ts) FROM messages").fetchone()
        finally:
            con.close()
        return {
            "name": BR.NAME, "version": BR.VERSION, "license": BR.LICENSE, "repo": BR.REPO_URL,
            "messages": int(n_msg or 0), "chats": int(n_chat or 0),
            "first_time": _iso(rng[0]) if rng and rng[0] else "", "last_time": _iso(rng[1]) if rng and rng[1] else "",
            "generated_at": self.meta.get("archive_generated_at", ""), "built_at": self.meta.get("built_at", ""),
            "live": bool(self.live), "live_error": self.live_error, "added": self.added, "rev": self.rev,
        }


# ---------------------------------------------------------------- 关系分析

def analyze_relation(store, talker, days=0):
    con = store.conn()
    try:
        row = con.execute("SELECT chat_id, name, kind, n, first_ts, last_ts FROM chats WHERE chat_id = ?", (talker,)).fetchone()
        if not row:
            row = con.execute("SELECT chat_id, name, kind, n, first_ts, last_ts FROM chats WHERE name = ? ORDER BY n DESC LIMIT 1", (talker,)).fetchone()
        if not row:
            return None
        cid, cname, ckind = row["chat_id"], row["name"] or row["chat_id"], row["kind"]
        kind = "room" if (ckind in ("group", "room") or (cid or "").endswith("@chatroom")) else "contact"
        now = int(time.time())
        cutoff = now - int(days) * 86400 if days and int(days) > 0 else 0
        if cutoff:
            rows = con.execute("SELECT id, sender, ts, type, text FROM messages WHERE chat_id = ? AND ts >= ? ORDER BY ts, id", (cid, cutoff)).fetchall()
        else:
            rows = con.execute("SELECT id, sender, ts, type, text FROM messages WHERE chat_id = ? ORDER BY ts, id", (cid,)).fetchall()
    finally:
        con.close()

    base = {"talker": {"id": cid, "name": cname, "kind": kind},
            "meta": {"session_gap_min": SESSION_GAP // 60, "reply_cap_min": REPLY_CAP // 60,
                     "note": "会话按相邻消息间隔超过 30 分钟切分；回复等待只统计 30 分钟内换人接话的间隔。"}}
    if not rows:
        base["empty"] = True
        return base

    def sname(s):
        s = (s or "").strip()
        if s:
            return s
        return cname if kind == "contact" else "未知"

    total = len(rows)
    first_ts, last_ts = int(rows[0]["ts"] or 0), int(rows[-1]["ts"] or 0)
    dates = set()
    daily = Counter()
    hourly = [0] * 24
    heat = [[0] * 24 for _ in range(7)]
    type_counts = Counter()
    side_counts = Counter()
    initiations = Counter()
    reply_all = []
    reply_by = defaultdict(list)
    texts_total = []
    texts_by_side = defaultdict(list)
    sessions = 0
    turns = 0
    prev = None
    seq = []
    for r in rows:
        ts = int(r["ts"] or 0)
        s = sname(r["sender"])
        d = datetime.datetime.fromtimestamp(ts)
        day = d.strftime("%Y-%m-%d")
        dates.add(day)
        daily[day] += 1
        hourly[d.hour] += 1
        heat[d.weekday()][d.hour] += 1
        type_counts[TYPE_MAP.get((r["type"] or "").strip(), "text")] += 1
        side_counts[s] += 1
        t = r["text"] or ""
        texts_total.append(t)
        texts_by_side[s].append(t)
        seq.append((ts, s, t))
        if prev is None or ts - prev[0] > SESSION_GAP:
            sessions += 1
            turns += 1
            initiations[s] += 1
        elif s != prev[1]:
            turns += 1
            delay = ts - prev[0]
            if delay >= 0:
                reply_all.append(delay)
                reply_by[s].append(delay)
        prev = (ts, s)

    # 连续每日曲线
    start_d = datetime.datetime.strptime(min(dates), "%Y-%m-%d").date()
    end_d = datetime.datetime.strptime(max(dates), "%Y-%m-%d").date()
    daily_list = []
    cur = start_d
    while cur <= end_d:
        k = cur.strftime("%Y-%m-%d")
        daily_list.append({"date": k, "label": k[5:].replace("-", "/"), "value": daily.get(k, 0)})
        cur += datetime.timedelta(days=1)

    # 最长连续活跃
    longest = 0
    run = 0
    last_d = None
    for k in sorted(dates):
        d0 = datetime.datetime.strptime(k, "%Y-%m-%d").date()
        run = run + 1 if (last_d and (d0 - last_d).days == 1) else 1
        longest = max(longest, run)
        last_d = d0

    def reply_block(vals):
        return {"count": len(vals), "p50_sec": _pct(vals, 50), "p90_sec": _pct(vals, 90),
                "p50_text": fmt_wait(_pct(vals, 50)) if vals else "—",
                "p90_text": fmt_wait(_pct(vals, 90)) if vals else "—"}

    reply = reply_block(reply_all)
    reply["by_side"] = [dict(name=n, **reply_block(v)) for n, v in
                        sorted(reply_by.items(), key=lambda kv: -len(kv[1]))[:6]]

    sides = [{"name": n, "messages": int(c), "share": round(c * 100.0 / total, 1)}
             for n, c in side_counts.most_common(12)]

    words = {"total": mine_words(texts_total, 30), "sides": []}
    for n, c in side_counts.most_common(3 if kind == "room" else 2):
        if c >= 3:
            words["sides"].append({"name": n, "messages": int(c), "words": mine_words(texts_by_side[n], 20)})

    network = None
    if kind == "room":
        top_names = [n for n, _ in side_counts.most_common(10) if n != "未知"]
        top_set = set(top_names)
        links = Counter()
        for (t0, a, _), (t1, b, _) in _pairs(seq):
            if a != b and t1 - t0 <= 600 and a in top_set and b in top_set:
                links[(a, b)] += 1
        network = {
            "nodes": [{"id": n, "name": n, "value": int(side_counts[n])} for n in top_names],
            "links": [{"source": a, "target": b, "value": int(c)} for (a, b), c in links.most_common(60)],
        }

    # 时间线候选事件（事实型，不下结论）
    events = [{
        "date": _day(first_ts), "kind": "start", "title": "开始有记录",
        "detail": f"第一条消息来自 {sname(rows[0]['sender'])}；整个时间段共 {total:,} 条。", "evidence": "",
    }]
    gaps = []
    for (t0, _, _), (t1, _, _) in _pairs(seq):
        if t1 - t0 >= 7 * 86400:
            gaps.append((t1 - t0, t0, t1))
    gaps.sort(key=lambda x: -x[0])
    for gap, t0, t1 in gaps[:4]:
        days_gap = gap // 86400
        events.append({
            "date": _day(t1), "kind": "gap", "title": f"隔了 {days_gap} 天又聊起来",
            "detail": f"上一次是 {_day(t0)}，这次从 {_day(t1)} 开始，中间 {days_gap} 天没有消息。",
            "evidence": f"{gap // 3600} 小时没有新消息",
        })
    weeks = Counter()
    for ts, _, _ in seq:
        d = datetime.datetime.fromtimestamp(ts)
        weeks[(d - datetime.timedelta(days=d.weekday())).strftime("%Y-%m-%d")] += 1
    if len(weeks) >= 4:
        vals = sorted(weeks.values())
        med = vals[len(vals) // 2] or 1
        for wk, c in sorted(weeks.items()):
            if c >= max(30, int(med * 1.8)):
                events.append({"date": wk, "kind": "spike", "title": f"这一周消息明显变多：{c:,} 条",
                               "detail": f"其余周平均每周约 {round(sum(weeks.values()) / len(weeks))} 条。",
                               "evidence": f"{wk} 起一周 {c} 条"})
            elif len(weeks) >= 6 and med >= 20 and c <= int(med * 0.4):
                events.append({"date": wk, "kind": "drop", "title": f"这一周消息变少：{c:,} 条",
                               "detail": f"其余周平均每周约 {round(sum(weeks.values()) / len(weeks))} 条。",
                               "evidence": f"{wk} 起一周 {c} 条"})
    for w in words["total"][:6]:
        needle = w["name"]
        first = None
        hit_days = set()
        cnt = 0
        for ts, _, t in seq:
            if needle in t:
                cnt += 1
                hit_days.add(_day(ts))
                if first is None:
                    first = (ts, t)
        if first and cnt >= 3:
            snip = first[1].replace("\n", " ").strip()[:36]
            events.append({
                "date": _day(first[0]), "kind": "first", "title": f"第一次提到「{needle}」",
                "detail": f"整个时间段出现 {cnt} 次，分布在 {len(hit_days)} 天。",
                "evidence": f"原句：{snip}",
            })
    events.sort(key=lambda e: e["date"])
    seen_t, tl = set(), []
    for e in events:
        k = (e["date"], e["title"])
        if k in seen_t:
            continue
        seen_t.add(k)
        tl.append(e)
    if len(tl) > 16:
        tl = tl[:2] + tl[-14:]

    peak_h = max(range(24), key=lambda h: hourly[h])
    top_w = words["total"][:3]
    summary = [f"这段时间（{_day(first_ts)} 至 {_day(last_ts)}）共 {total:,} 条消息，{len(dates)} 个活跃日，"
               f"最长连续 {longest} 天；按 30 分钟间隔切分，共 {sessions:,} 段聊天。"]
    if kind == "contact":
        sm = side_counts.most_common()
        if len(sm) >= 2:
            summary.append(f"双方消息：{sm[0][0]} {sm[0][1]:,} 条（{round(sm[0][1] * 100 / total)}%），"
                           f"{sm[1][0]} {sm[1][1]:,} 条（{round(sm[1][1] * 100 / total)}%）。")
    else:
        top3 = side_counts.most_common(3)
        tot3 = sum(c for _, c in top3)
        summary.append("发言最多：" + "、".join(f"{n}（{c:,} 条）" for n, c in top3) +
                       f"，合计占 {round(tot3 * 100 / total)}%。")
    if reply["count"]:
        summary.append(f"回复等待：中位 {reply['p50_text']}，九成在 {reply['p90_text']} 以内"
                       f"（只统计 30 分钟内、换人接话的 {reply['count']:,} 次）。")
    if top_w:
        summary.append("最常看到的词：" + "、".join(w["name"] for w in top_w) + "。")
    summary.append(f"消息最多的时段是 {peak_h} 点（{hourly[peak_h]:,} 条）。")

    out = dict(base)
    out.update({
        "empty": False,
        "range": {"start": _iso(first_ts), "end": _iso(last_ts), "days": days},
        "counts": {"messages": total, "participants": len([n for n in side_counts if n not in ("未知",)]),
                   "active_days": len(dates), "longest_streak": longest, "sessions": sessions, "turns": turns},
        "sides": sides,
        "reply": reply,
        "initiation": [{"name": n, "count": int(c)} for n, c in initiations.most_common(12)],
        "daily": daily_list,
        "hourly": hourly,
        "heat": heat,
        "types": [{"type": t, "label": lab, "value": type_counts.get(t, 0)} for t, lab in TYPE_ORDER],
        "words": words,
        "members": sides if kind == "room" else [],
        "network": network,
        "timeline": tl,
        "summary": summary,
    })
    return out


# ---------------------------------------------------------------- 时间参数

def _parse_time_param(s):
    """'YYYY-MM-DD~YYYY-MM-DD' 或单个日期 → (ts_from, ts_to) 本地日闭区间。"""
    s = (s or "").strip()
    if not s:
        return None, None

    def _parse(p, end=False):
        p = p.strip()
        if not p:
            return None
        for fmt, add in (("%Y-%m-%d %H:%M:%S", 0), ("%Y-%m-%d %H:%M", 0), ("%Y-%m-%d", 1 if end else 0)):
            try:
                d = datetime.datetime.strptime(p, fmt)
            except ValueError:
                continue
            if fmt == "%Y-%m-%d":
                if end:
                    d = d.replace(hour=23, minute=59, second=59)
                else:
                    d = d.replace(hour=0, minute=0, second=0)
            return int(d.timestamp())
        return None

    if "~" in s:
        a, b = s.split("~", 1)
        return _parse(a, False), _parse(b, True)
    a = _parse(s, False)
    b = _parse(s, True)
    return a, b


# ---------------------------------------------------------------- 实时追新线程

class LiveTail(threading.Thread):
    """后台用 wxr_watch.Watcher 盯微信消息库，新消息直接追加进本服务的索引。"""

    def __init__(self, store, db_storage, keys, live_dir, interval=1.0, on_events=None):
        super().__init__(daemon=True)
        self.store = store
        self.db_storage = db_storage
        self.keys = keys
        self.live_dir = live_dir
        self.interval = interval
        self.on_events = on_events

    def run(self):
        try:
            import wxr_watch as W
            store = self.store
            on_events = self.on_events

            class _LiveWatcher(W.Watcher):
                def _emit(self_w, events):
                    store.append_live(events)
                    if on_events:
                        try:
                            on_events(events)
                        except Exception:
                            pass

            self.store.live = True
            w = _LiveWatcher(self.db_storage, self.keys, self.live_dir, interval=self.interval,
                             only="all", notify=False)
            w.run()
        except Exception as e:
            self.store.live = False
            self.store.live_error = str(e)


class AutoExtractor(threading.Thread):
    """新消息自动提取：语音转文字 / 文件正文 / 图片文字（只读，结果写 index/content.db）。

    由 LiveTail 把新事件丢进队列，本线程串行处理（OCR/ASR 只加载一次，常驻复用）。
    提取完成后把 store.rev +1，页面轮询 /api/v1/updates 会发现变化并自动刷新。
    """

    TYPE_KIND = {"语音": "voice", "图片": "image", "链接/文件": "file", "文件": "file"}
    RETRY_DELAY = {"no_audio": 2.5, "file_missing": 3.0, "no_local_file": 4.0}

    def __init__(self, store, out_dir, workdir, cache_dir, account_dir, account,
                 db_storage, keys, kinds=("voice", "file", "image")):
        super().__init__(daemon=True)
        self.store = store
        self.out_dir = os.path.abspath(out_dir)
        self.workdir = os.path.abspath(workdir)
        self.cache_dir = os.path.abspath(cache_dir)
        self.account_dir = os.path.abspath(account_dir) if account_dir else ""
        self.account = account or ""
        self.db_storage = db_storage
        self.keys = keys or {}
        self.kinds = set(kinds or ())
        self.q = queue.Queue()
        self.ext = None
        self.cstore = None
        self._aux_stamps = {}
        self.queued = 0
        self.done = 0
        self.ok = 0
        self.last_error = ""

    # ---- 入队
    def submit(self, events):
        for ev in events or []:
            kind = self.TYPE_KIND.get((ev.get("type") or "").strip())
            if not kind or kind not in self.kinds:
                continue
            lid, cid = ev.get("msg_id"), ev.get("chat_id")
            if lid is None or not cid:
                continue
            try:
                self.q.put({"kind": kind, "chat_id": cid, "local_id": int(lid),
                            "ts": int(ev.get("ts") or 0), "sender": ev.get("sender") or "",
                            "chat_name": ev.get("chat") or cid, "attempt": 0})
                self.queued += 1
            except Exception:
                continue

    # ---- 辅助明文库（媒体库 / hardlink 不在 watcher 默认解密范围里，按需解密到缓存）
    def _ensure_aux(self, rel):
        kinfo = self.keys.get(rel)
        if not kinfo or not self.db_storage:
            return False
        src = os.path.join(self.db_storage, *rel.split("/"))
        dst = os.path.join(self.cache_dir, *rel.split("/"))
        if not os.path.exists(src):
            return False
        try:
            st = (os.path.getmtime(src), os.path.getsize(src))
        except OSError:
            return False
        if self._aux_stamps.get(rel) == st and os.path.exists(dst):
            return False
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            L.decrypt_database(src, dst, bytes.fromhex(kinfo["enc_key"]))
            try:
                L.replay_wal(self.db_storage, self.cache_dir, {rel: kinfo})
            except Exception:
                pass
            self._aux_stamps[rel] = st
            return True
        except Exception as e:
            self.last_error = f"解密辅助库 {rel} 失败: {e}"
            return False

    def _fetch_raw(self, chat_id, local_id):
        table = "Msg_" + hashlib.md5(chat_id.encode("utf-8")).hexdigest()
        base = os.path.join(self.cache_dir, "message")
        for p in sorted(glob.glob(os.path.join(base, "message_*.db"))):
            b = os.path.basename(p)
            if "fts" in b or "resource" in b:
                continue
            try:
                con = L.ro_conn(p)
            except Exception:
                continue
            try:
                r = con.execute('SELECT message_content FROM "%s" WHERE local_id=?' % table,
                                (int(local_id),)).fetchone()
                if r and r[0] is not None:
                    return L._decode_content(r[0])
            except Exception:
                pass
            finally:
                try:
                    con.close()
                except Exception:
                    pass
        return None

    def _ensure_extractor(self):
        if self.ext is None:
            import wxr_extract as X
            self.ext = X.Extractor(
                self.out_dir, self.cache_dir, self.account_dir, self.account, self.workdir,
                use_ocr=("image" in self.kinds), use_asr=("voice" in self.kinds),
                use_files=("file" in self.kinds))
            self.cstore = X.ContentStore(X.content_db_path(self.out_dir))
        return self.ext

    def _process(self, item):
        import wxr_extract as X
        ext = self._ensure_extractor()
        cid, lid, kind = item["chat_id"], item["local_id"], item["kind"]
        prev = self.cstore.get(cid, lid)
        if prev is not None and prev not in X.RETRYABLE:
            return False
        raw = ""
        if kind in ("file", "image"):
            raw = self._fetch_raw(cid, lid)
            if raw is None:
                self.last_error = "缓存里没找到这条消息的原文"
                return False
            raw = X._clean_sender_prefix(raw)[1]
            if kind == "file" and "<type>6</type>" not in raw:
                return False          # 普通链接/引用/卡片不是文件，不提取
        if kind == "voice":
            c0 = self._ensure_aux("message/media_0.db")
            c1 = self._ensure_aux("message/media_1.db")
            if c0 or c1:
                ext.reset_voice_cache()
        elif kind == "image":
            if self._ensure_aux("hardlink/hardlink.db"):
                X._HARDLINK_CACHE.pop(self.cache_dir, None)
        it = {"chat_id": cid, "local_id": lid, "chat_name": item.get("chat_name") or cid,
              "sender": item.get("sender") or "", "ts": item.get("ts") or 0,
              "kind": kind, "raw": raw}
        res = ext.extract_one(it)
        # 刚到的语音/文件/图片可能还在落盘：短等重试一次
        delay = self.RETRY_DELAY.get(res.get("status"))
        if delay and item.get("attempt", 0) < 1:
            time.sleep(delay)
            item["attempt"] = item.get("attempt", 0) + 1
            res = ext.extract_one(it)
        self.cstore.upsert(res)
        self.done += 1
        st = res.get("status")
        if st == "ok":
            self.ok += 1
        self.store.rev += 1      # 让页面轮询发现更新并刷新
        txt = (res.get("text") or "").replace("\n", " ")[:40]
        label = {"voice": "语音", "file": "文件", "image": "图片"}.get(kind, kind)
        try:
            print(f"[auto] {label} {item.get('chat_name') or cid} → {st}{(' ' + txt) if txt else ''}",
                  flush=True)
        except Exception:
            pass
        return True

    def run(self):
        try:
            import wxr_extract as X  # noqa: F401
        except Exception as e:
            self.last_error = f"wxr_extract 不可用: {e}"
            return
        while True:
            item = self.q.get()
            if item is None:
                break
            try:
                self._process(item)
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"
                try:
                    print(f"[auto] 提取失败：{self.last_error}", flush=True)
                except Exception:
                    pass


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "wxsave-serve"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ---- helpers
    def _json(self, obj, status=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _text(self, s, status=200, ctype="text/plain; charset=utf-8"):
        body = s.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _file(self, fp):
        try:
            with open(fp, "rb") as f:
                data = f.read()
        except OSError:
            return self._text("文件读取失败", 404)
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if fp.endswith(".js"):
            ctype = "application/javascript"
        elif fp.endswith(".mjs"):
            ctype = "application/javascript"
        elif fp.endswith(".wasm"):
            ctype = "application/wasm"
        elif fp.endswith(".css"):
            ctype = "text/css"
        elif fp.endswith(".svg"):
            ctype = "image/svg+xml"
        elif fp.endswith(".html"):
            ctype = "text/html"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _host_ok(self):
        if getattr(self.server, "allow_remote", False):
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        if host.startswith("["):
            return host.startswith("[::1]")
        return host.split(":")[0] in ("127.0.0.1", "localhost")

    # ---- routing
    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route()

    def do_POST(self):
        if not self._host_ok():
            return self._json({"ok": False, "error": "只接受本机访问"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path).rstrip("/")
        if path != "/api/v1/send":
            return self._json({"ok": False, "error": "未知接口"}, 404)
        if not getattr(self.server, "enable_send", False):
            return self._json({"ok": False, "status": "未启用",
                               "message": "发送接口未启用：用 serve --enable-send 启动后再调用"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 65536:
            return self._json({"ok": False, "error": "请求体为空或过大"}, 400)
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return self._json({"ok": False, "error": "JSON 解析失败"}, 400)
        if not isinstance(body, dict):
            return self._json({"ok": False, "error": "请求体须为 JSON 对象"}, 400)
        to = str(body.get("to") or "").strip()
        text = body.get("text")
        text = "" if text is None else str(text)
        image = body.get("image") if isinstance(body.get("image"), str) else None
        file_ = body.get("file") if isinstance(body.get("file"), str) else None
        if not to or not (text.strip() or image or file_):
            return self._json({"ok": False, "status": "参数错误",
                               "message": "需要 to，以及 text / image / file 三者之一"}, 400)
        confirm = body.get("confirm") is True
        dry = body.get("dry_run") is True
        try:
            import wxr_send as SN
            res = SN.send_message(
                self.server.store.out, getattr(self.server, "workdir", None) or L.default_workdir(),
                to, text, yes=(confirm and not dry),
                verify=body.get("verify") if isinstance(body.get("verify"), bool) else None,
                dry_run=dry, image=image, file=file_)
        except Exception as e:
            return self._json({"ok": False, "status": "错误", "message": f"{type(e).__name__}: {e}"}, 500)
        # 若配置 auto_confirm=true，未传 confirm 也会真正发送；否则返回 400 提示需确认
        code = 400 if (res.get("status") == "需确认" and not dry) else 200
        return self._json(res, code)

    def _route(self):
        if not self._host_ok():
            return self._json({"error": "只接受本机访问"}, 403)
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)
        store = self.server.store

        def q1(name, default=""):
            v = qs.get(name)
            return v[0] if v else default

        try:
            if path.startswith("/api/"):
                return self._api(path, q1, store)
            if path.startswith(("/image/", "/video/", "/voice/", "/file/", "/data/")):
                return self._json({"error": "媒体文件暂未接入（后续版本支持）"}, 404)
            return self._static(path, store)
        except BrokenPipeError:
            pass
        except Exception as e:
            try:
                import traceback
                traceback.print_exc()
            except Exception:
                pass
            try:
                self._json({"error": f"服务内部错误：{e}"}, 500)
            except Exception:
                pass

    def _api(self, path, q1, store):
        p = path.rstrip("/")
        if p in ("/api/v1/session", "/api/v1/sessions"):
            return self._json(store.session_list())
        if p in ("/api/v1/contact", "/api/v1/contacts"):
            return self._json(store.contact_list())
        if p in ("/api/v1/chatroom", "/api/v1/chatrooms"):
            return self._json(store.chatroom_list())
        if p == "/api/v1/chatlog":
            try:
                limit = max(1, min(5000, int(q1("limit", "20") or 20)))
                offset = max(0, int(q1("offset", "0") or 0))
            except ValueError:
                limit, offset = 20, 0
            rows, total = store.chatlog(talker=q1("talker"), keyword=q1("keyword"),
                                        time_range=q1("time"), limit=limit, offset=offset)
            fmt = (q1("format", "json") or "json").lower()
            if fmt == "csv":
                import csv as _csv
                import io as _io
                buf = _io.StringIO()
                w = _csv.writer(buf)
                w.writerow(["发送者", "时间", "内容"])
                for r in rows:
                    w.writerow([r["senderName"], r["time"], r["content"]])
                return self._text("\ufeff" + buf.getvalue(), 200, "text/csv; charset=utf-8")
            return self._json(rows, 200, {"X-Total-Count": total})
        if p == "/api/v1/brief":
            try:
                days = int(q1("days", "7") or 7)
            except ValueError:
                days = 7
            try:
                limit = int(q1("limit", "10") or 10)
            except ValueError:
                limit = 10
            return self._json(store.brief(days=days, limit=limit))
        if p == "/api/v1/stats":
            try:
                days = int(q1("days", "7") or 7)
            except ValueError:
                days = 7
            return self._json(store.stats(days))
        if p == "/api/v1/relations":
            talker = q1("talker")
            if not talker:
                return self._json({"error": "缺少 talker 参数"}, 400)
            try:
                days = int(q1("days", "0") or 0)
            except ValueError:
                days = 0
            res = store.relation(talker, days)
            if res is None:
                return self._json({"error": "找不到这个会话"}, 404)
            return self._json(res)
        if p == "/api/v1/updates":
            try:
                after = int(q1("after", "0") or 0)
            except ValueError:
                after = 0
            return self._json(store.updates(after))
        if p == "/api/v1/summary":
            return self._json(store.summary())
        if p == "/api/v1/health":
            return self._json({"ok": True})
        return self._json({"error": "未知接口"}, 404)

    def _static(self, path, store):
        dist = os.path.abspath(store.dist)
        index = os.path.join(dist, "index.html")
        if not os.path.isfile(index):
            return self._text("界面文件缺失：%s（请重新安装技能包）" % index, 503)
        rel = path.lstrip("/") or "index.html"
        fp = os.path.abspath(os.path.join(dist, *[p for p in rel.split("/") if p not in ("", ".")]))
        if not (fp == dist or fp.startswith(dist + os.sep)):
            return self._text("forbidden", 403)
        if os.path.isdir(fp):
            fp = os.path.join(fp, "index.html")
        if os.path.isfile(fp):
            return self._file(fp)
        if os.path.splitext(rel)[1] and not rel.endswith(".html"):
            return self._text("not found", 404)
        return self._file(index)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = (os.name != "nt")   # Windows 上 SO_REUSEADDR 会允许抢同端口，必须关掉


def _port_busy(port, host="127.0.0.1"):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.25)
    try:
        return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False
    finally:
        s.close()


# ---------------------------------------------------------------- 启动

def _find_dist(dist_dir=None):
    if dist_dir and os.path.isfile(os.path.join(dist_dir, "index.html")):
        return os.path.abspath(dist_dir)
    d = os.path.join(L.vendor_dir(), "chatlog-web")
    if os.path.isfile(os.path.join(d, "index.html")):
        return d
    return None


def run_serve(out_dir, account=None, db_path=None, archive_dir=None, dist_dir=None,
              host=DEFAULT_HOST, port=DEFAULT_PORT, open_browser=False,
              live=True, db_storage=None, keys_path=None, live_interval=1.0,
              workdir=None, auto_extract=True, auto_types="voice,file,image",
              enable_send=False):
    out_dir = os.path.abspath(out_dir)
    dist = _find_dist(dist_dir)
    if not dist:
        raise SystemExit("界面文件缺失：scripts/vendor/chatlog-web/index.html 不存在（请重装技能包）")
    db = os.path.abspath(db_path) if db_path else IX.default_db(out_dir)
    arch = os.path.abspath(archive_dir) if archive_dir else os.path.join(out_dir, "archive", account or "")
    summ_path = os.path.join(arch, "_summary.json")
    status = IX.index_status(db, None)
    if status in ("missing", "stale") or (os.path.exists(summ_path) and IX.index_status(db, _summ_gen(summ_path)) == "stale"):
        if os.path.exists(summ_path):
            print(f"[serve] 索引{'缺失' if status == 'missing' else '过期'}，先重建…", flush=True)
            IX.build_index(arch, db)
        elif not os.path.exists(db):
            raise SystemExit("还没有可用的索引：%s\n请先跑一次 `wx_reader.py all --days 7`（或 index）。" % db)
    store = Store(out_dir, db, dist)

    auto = None
    if live:
        keys = {}
        if keys_path and os.path.exists(keys_path):
            try:
                keys = L.load_keys_file(keys_path)
            except Exception as e:
                store.live_error = f"读取凭据失败：{e}"
        if not keys:
            store.live_error = "没有凭据文件（先跑 all/keys），实时追新已关闭"
        if not db_storage:
            try:
                c, _ = L.pick_db_storage(account=account)
                db_storage = c["path"]
            except Exception as e:
                store.live_error = f"找不到微信数据目录：{e}"
        if keys and db_storage:
            live_dir = os.path.join(out_dir, "serve_live")
            os.makedirs(live_dir, exist_ok=True)
            on_events = None
            if auto_extract:
                kinds = tuple(t.strip().lower() for t in str(auto_types or "").split(",") if t.strip())
                kinds = tuple(k for k in kinds if k in ("voice", "file", "image"))
                if kinds:
                    acct_dir = os.path.dirname(os.path.abspath(db_storage).rstrip("\\/"))
                    auto = AutoExtractor(
                        store, out_dir, workdir or L.default_workdir(),
                        os.path.join(live_dir, "watch_cache"), acct_dir, account or "",
                        db_storage, keys, kinds=kinds)
                    auto.start()
                    on_events = auto.submit
            LiveTail(store, db_storage, keys, live_dir, interval=live_interval,
                     on_events=on_events).start()

    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass
    srv = None
    actual_port = int(port)
    skipped = []
    for i in range(0, 20):
        if not _port_busy(actual_port, "127.0.0.1"):
            try:
                srv = Server((host, actual_port), Handler)
                break
            except OSError:
                pass
        skipped.append(actual_port)
        actual_port += 1
    if srv is None:
        raise SystemExit("端口 %s 起不来：%s~%s 都被占用" % (port, port, int(port) + 19))
    if skipped:
        print("[serve] 端口 %s 被占用，已改用 %s（下面『打开』那行才是实际地址）"
              % ("、".join(str(x) for x in skipped[:4]) + ("…" if len(skipped) > 4 else ""), actual_port),
              flush=True)
    srv.store = store
    srv.allow_remote = host not in ("127.0.0.1", "localhost", "::1")
    srv.enable_send = bool(enable_send)
    srv.workdir = workdir or L.default_workdir()
    url = "http://%s:%d/" % ("127.0.0.1" if host in ("0.0.0.0", "::") else host, actual_port)
    print("\n" + "=" * 56)
    print("  wxsave 聊天可视化服务已启动 · " + BR.VERSION)
    print("=" * 56)
    print("  打开：", url)
    print("  数据：", out_dir)
    print("  索引：", db, "| 消息 %d 条 / 会话 %d 个" % (store.summary()["messages"], store.summary()["chats"]))
    if store.live:
        print("  实时：已开启（新消息会自动进页面）")
    elif live:
        print("  实时：未开启（" + (store.live_error or "等待启动") + "）")
    else:
        print("  实时：已关闭（--no-live）")
    if auto is not None:
        print("  自动提取：已开启（新到的 %s 自动提取 → content.db，页面自动刷新）" % "/".join(
            {"voice": "语音", "file": "文件", "image": "图片"}.get(k, k) for k in ("voice", "file", "image") if k in auto.kinds))
    elif live and store.live:
        print("  自动提取：已关闭（--no-auto-extract）")
    try:
        from shutil import disk_usage
        _free_gb = disk_usage(out_dir).free / (1024.0 ** 3)
        if _free_gb < 1.0:
            print("  警告：磁盘剩余 %.2f GB，空间不足会让实时追新/解密缓存失败，请先清理磁盘！" % _free_gb)
        elif _free_gb < 3.0:
            print("  提示：磁盘剩余 %.1f GB（偏紧）；实时追新需要解密缓存（约 1.5GB）" % _free_gb)
    except Exception:
        pass
    if getattr(srv, "enable_send", False):
        print("  发消息接口：POST /api/v1/send 已开放（需 confirm:true；界面自动化，有风险）")
    else:
        print("  发消息接口：未开放（加 --enable-send 才开放 POST /api/v1/send）")
    print("  停止：Ctrl+C")
    print("=" * 56 + "\n")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        print("\n[serve] 已停止")
    finally:
        try:
            srv.server_close()
        except Exception:
            pass
    return store


def _summ_gen(summ_path):
    try:
        with open(summ_path, encoding="utf-8") as f:
            return json.load(f).get("generated_at")
    except Exception:
        return None


if __name__ == "__main__":
    # 直接运行：py wxr_serve.py --out <输出目录> [--port 8765] [--no-live]
    import argparse
    ap = argparse.ArgumentParser(description="wxsave 聊天可视化服务（本地）")
    ap.add_argument("--out", default=".", help="数据输出目录（all/index 的产物目录）")
    ap.add_argument("--account", default=None)
    ap.add_argument("--db", default=None, help="索引库 messages.db 路径")
    ap.add_argument("--archive", default=None, help="归档目录")
    ap.add_argument("--dist", default=None, help="界面 dist 目录（默认用自带 vendor/chatlog-web）")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--no-live", action="store_true")
    ap.add_argument("--live-interval", type=float, default=1.0)
    ap.add_argument("--no-auto-extract", action="store_true", help="不自动提取新到的语音/文件/图片")
    ap.add_argument("--auto-types", default="voice,file,image", help="自动提取哪些类型（默认 voice,file,image）")
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--enable-send", action="store_true", help="开放 POST /api/v1/send 发消息（需 confirm:true；高风险）")
    ap.add_argument("--keys-file", default=None)
    ap.add_argument("--db-storage", default=None)
    a = ap.parse_args()
    run_serve(a.out, account=a.account, db_path=a.db, archive_dir=a.archive, dist_dir=a.dist,
              host=a.host, port=a.port, open_browser=a.open, live=not a.no_live,
              db_storage=a.db_storage, keys_path=a.keys_file, live_interval=a.live_interval,
              workdir=a.workdir, auto_extract=not a.no_auto_extract, auto_types=a.auto_types,
              enable_send=a.enable_send)
