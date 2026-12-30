# -*- coding: utf-8 -*-
"""wxr_archive — 按会话归档：MD + JSON + 索引（v2.0）

输出（在 out_dir 下）：
  archive/<account>/有聊天记录/<会话名>_<短id>.md|json
  archive/<account>/_summary.json
  archive/<account>/_classification.json
  archive/<account>/_account_info.json
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3

import wxr_lib as L

TYPE_JSON = {1: "text", 3: "image", 34: "voice", 43: "video", 47: "emoji", 49: "link", 10000: "system"}


def _safe_name(name: str, limit: int = 60) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", name or "")
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return (s[:limit] or "未命名")


def _iso(ts: int) -> str:
    return datetime.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%dT%H:%M:%S")


def collect_conversations(dec_dir: str, contacts: dict, start: int, end: int, me: str = ""):
    """读明文 message_*.db -> {username: [(ts, local_id, sender, type_zh, content), ...]}"""
    names = set(L._read_session_usernames(dec_dir)) | set(contacts.keys())
    h2u = {hashlib.md5(u.encode("utf-8")).hexdigest(): u for u in names}
    conv = {}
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
            h = t[4:]
            u = h2u.get(h)
            if not u:
                continue
            try:
                q = f"SELECT create_time, local_id, local_type, message_content, real_sender_id FROM {t} WHERE create_time>=? AND create_time<=?"
                for ct, lid, lt, content, rsid in con.execute(q, (start, end)):
                    lt = L._base_type(lt)
                    txt = L._decode_content(content)
                    pre = ""
                    m = L._SENDER_PREFIX.match(txt)
                    if m and (m.group(1).startswith(("wxid_", "gh_")) or "@" in m.group(1)
                              or re.match(r"^[A-Za-z][A-Za-z0-9_-]{4,}$", m.group(1))):
                        pre = m.group(1)
                        txt = txt[m.end():]
                    sender = L.resolve_sender(pre, rsid, n2i, contacts, me)
                    txt = L.readable_text(lt, txt)
                    txt = txt.strip().replace("\r", "")
                    conv.setdefault(u, []).append((int(ct), lid, sender,
                                                   L.LOCAL_TYPES.get(lt, "其他"), txt))
            except Exception:
                continue
        con.close()
    for u in conv:
        conv[u].sort(key=lambda x: (x[0], x[1] or 0))
    return conv


def build_archive(dec_dir: str, out_dir: str, account_id: str, start: int, end: int):
    contacts = L.load_contacts(dec_dir)
    conv = collect_conversations(dec_dir, contacts, start, end, account_id)
    arch_root = os.path.join(out_dir, "archive", account_id or "default")
    # 先写临时目录，成功后原子换名；中途失败不丢旧归档
    base = arch_root + ".tmp"
    if os.path.isdir(base):
        shutil.rmtree(base)
    chat_dir = os.path.join(base, "有聊天记录")
    os.makedirs(chat_dir, exist_ok=True)

    summary_items = []
    total_msgs = 0
    for u, rows in conv.items():
        if not rows:
            continue
        kind = "group" if u.endswith("@chatroom") else "direct"
        name = L.display_of(contacts, u)
        short = hashlib.md5(u.encode("utf-8")).hexdigest()[:8]
        stem = f"{_safe_name(name)}_{short}"
        md_path = os.path.join(chat_dir, stem + ".md")
        js_path = os.path.join(chat_dir, stem + ".json")
        total_msgs += len(rows)

        # ---- JSON ----
        jmsgs = [{
            "id": lid,
            "sender": s,
            "timestamp": _iso(ct),
            "type": lt_zh,
            "content": c,
        } for ct, lid, s, lt_zh, c in rows]
        doc = {
            "version": 1,
            "id": u,
            "name": name,
            "kind": kind,
            "message_count": len(rows),
            "range": {"start": _iso(rows[0][0]), "end": _iso(rows[-1][0])},
            "messages": jmsgs,
        }
        with open(js_path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False)

        # ---- MD ----
        lines = [
            f"# {name}",
            "",
            f"- 会话ID: {u}",
            f"- 类型: {'群聊' if kind == 'group' else '私聊'}",
            f"- 消息数: {len(rows)}",
            f"- 时间范围: {L.fmt_ts(rows[0][0])} ~ {L.fmt_ts(rows[-1][0])}",
            "",
        ]
        cur_day = None
        for ct, lid, s, lt_zh, c in rows:
            d = datetime.datetime.fromtimestamp(ct).strftime("%Y-%m-%d")
            hm = datetime.datetime.fromtimestamp(ct).strftime("%H:%M")
            if d != cur_day:
                cur_day = d
                lines.append(f"## {d}")
                lines.append("")
            body = c.replace("\n", " ").strip()[:500]
            prefix = f"{s}: " if s else ""
            lines.append(f"- {hm} {prefix}{body}")
        lines.append("")
        with open(md_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))

        summary_items.append({
            "id": u, "name": name, "kind": kind, "message_count": len(rows),
            "start": _iso(rows[0][0]), "end": _iso(rows[-1][0]),
            "md": os.path.relpath(md_path, base).replace("\\", "/"),
            "json": os.path.relpath(js_path, base).replace("\\", "/"),
        })

    summary_items.sort(key=lambda x: -x["message_count"])
    now = L.now_str()
    with open(os.path.join(base, "_summary.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated_at": now, "account": account_id,
                   "range": {"start": L.fmt_ts(start), "end": L.fmt_ts(end)},
                   "conversation_count": len(summary_items),
                   "total_messages": total_msgs,
                   "conversations": summary_items}, fh, ensure_ascii=False, indent=1)
    items = [{"id": u, "name": L.display_of(contacts, u), "kind": L.kind_of(u)} for u in contacts]
    with open(os.path.join(base, "_classification.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated_at": now, "total": len(items), "items": items}, fh, ensure_ascii=False)
    with open(os.path.join(base, "_account_info.json"), "w", encoding="utf-8") as fh:
        json.dump({"wxid": account_id, "last_export_at": now,
                   "conversation_count": len(summary_items),
                   "total_messages": total_msgs}, fh, ensure_ascii=False, indent=1)
    # 全部写完才换名：中途失败旧归档完好
    if os.path.isdir(arch_root):
        shutil.rmtree(arch_root)
    os.rename(base, arch_root)
    return {"archive_root": arch_root, "conversation_count": len(summary_items),
            "total_messages": total_msgs}
