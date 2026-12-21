# -*- coding: utf-8 -*-
"""watch：只看新消息 —— 轮询本地消息库，把新消息按行输出（只读，不碰界面、不发消息）。

设计要点（参考 wechatauto Listener 与 TraceMemo 的教训，独立实现）：
- 不是推送、不是 webhook：就是每秒看一次本地库文件有没有变化；
- 每个会话记一个 sort_seq 水位（watch_state.json，原子落盘），重启不重复；
- 首次运行的起点：默认「现在」；旧会话不重放历史；新出现的会话表按时间过滤；
- 库变化时才解密：主库变了→全量解密；只有 -wal 变了→只回放 WAL 帧；
  回放偶尔会因微信正在写而拿不到帧（salt 瞬变），下次轮询自动重试；
- 输出：stdout 每行一个 JSON（或 --format text），同时追加到 <out>/watch_events.jsonl。
"""

import datetime
import glob
import hashlib
import json
import os
import re
import sys
import time

import wxr_lib as L


def _iso(ts):
    return datetime.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%dT%H:%M:%S")


def _parse_since(s):
    """接受 'YYYY-MM-DD' / 'YYYY-MM-DD HH:MM' / ISO；空则返回现在。"""
    if not s:
        return int(time.time())
    s = s.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return int(datetime.datetime.strptime(s, fmt).timestamp())
        except ValueError:
            continue
    raise SystemExit("--since 时间格式应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM")


class Watcher:
    def __init__(self, db_storage, keys, out_dir, interval=1.0, since=None,
                 once=False, duration=0, fmt="json"):
        self.db_storage = db_storage
        self.keys = keys
        self.out_dir = out_dir
        self.interval = max(0.2, float(interval))
        self.once = once
        self.duration = float(duration or 0)
        self.fmt = fmt
        self.since_ts = _parse_since(since)
        self.cache_dir = os.path.join(out_dir, "watch_cache")
        self.state_path = os.path.join(out_dir, "watch_state.json")
        self.events_path = os.path.join(out_dir, "watch_events.jsonl")
        self.stamps = {}        # rel -> (mtime, size, wal_mtime, wal_size)
        self.main_stamps = {}   # rel -> (mtime, size)  主库未变则复用缓存的明文库
        self.name_stamps = {}   # rel -> (mtime, size)
        self.dirty = set()      # WAL 回放没拿到帧、下次强制重试的库
        self.watermark = {}     # username -> sort_seq
        self.contacts = {}
        self.h2u = {}
        self._load_state()

    # ---------------------------------------------------------------- 状态
    def _load_state(self):
        try:
            d = json.load(open(self.state_path, encoding="utf-8"))
            self.watermark = {str(k): int(v) for k, v in (d.get("chats") or {}).items()}
        except Exception:
            self.watermark = {}

    def _save_state(self):
        os.makedirs(self.out_dir, exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"updated_at": _iso(time.time()), "chats": self.watermark},
                      f, ensure_ascii=False, indent=0)
        os.replace(tmp, self.state_path)

    # ---------------------------------------------------------------- 名字映射
    def _refresh_names(self, force=False):
        """解密 contact.db / session.db 到缓存，建 md5 → username 映射。只在文件变化时重解。"""
        changed = False
        for rel in ("contact/contact.db", "session/session.db"):
            kinfo = self.keys.get(rel)
            if not kinfo:
                continue
            src = os.path.join(self.db_storage, *rel.split("/"))
            dst = os.path.join(self.cache_dir, *rel.split("/"))
            if not os.path.exists(src):
                continue
            try:
                st = self._stat_of(src)
            except OSError:
                continue
            if not force and self.name_stamps.get(rel) == st and os.path.exists(dst):
                continue
            try:
                L.decrypt_database(src, dst, bytes.fromhex(kinfo["enc_key"]))
                try:
                    L.replay_wal(self.db_storage, self.cache_dir, {rel: kinfo})
                except Exception:
                    pass
                self.name_stamps[rel] = st
                changed = True
            except Exception:
                continue  # 下次再试
        if not changed and self.contacts:
            return

        try:
            self.contacts = L.load_contacts(self.cache_dir)
        except Exception:
            self.contacts = {}
        names = set(self.contacts.keys())
        try:
            names |= set(L._read_session_usernames(self.cache_dir))
        except Exception:
            pass
        for u in names:
            self.h2u[hashlib.md5(u.encode("utf-8")).hexdigest()] = u

    # ---------------------------------------------------------------- 库刷新
    def _db_list(self):
        base = os.path.join(self.db_storage, "message")
        out = []
        for p in sorted(glob.glob(os.path.join(base, "message_*.db"))):
            b = os.path.basename(p)
            if "fts" in b or "resource" in b:
                continue
            out.append(p)
        return out

    def _stat_of(self, path):
        wal = path + "-wal"
        return (os.path.getmtime(path), os.path.getsize(path),
                os.path.getmtime(wal) if os.path.exists(wal) else 0.0,
                os.path.getsize(wal) if os.path.exists(wal) else 0)

    def _prepare_db(self, path, rel):
        """把明文库准备到缓存：主库变了→全量解密；只有 -wal 变了→只回放 WAL 帧。"""
        kinfo = self.keys.get(rel)
        if not kinfo:
            return None
        dst = os.path.join(self.cache_dir, *rel.split("/"))
        enc = bytes.fromhex(kinfo["enc_key"])
        try:
            mst = (os.path.getmtime(path), os.path.getsize(path))
        except OSError:
            return None
        if self.main_stamps.get(rel) != mst or not os.path.exists(dst):
            try:
                L.decrypt_database(path, dst, enc)
                self.main_stamps[rel] = mst
            except Exception as e:
                print(f"[watch] 解密失败 {rel}: {e}", file=sys.stderr)
                self.dirty.add(rel)
                return None
        try:
            _, pages = L.replay_wal(self.db_storage, self.cache_dir, {rel: kinfo})
            wal = path + "-wal"
            if pages == 0 and os.path.exists(wal) and os.path.getsize(wal) > 32:
                self.dirty.add(rel)   # 微信可能正在写 WAL，下次再试
            else:
                self.dirty.discard(rel)
        except Exception:
            self.dirty.add(rel)
        return dst

    # ---------------------------------------------------------------- 扫描
    def _scan_db(self, dec_path, rel):
        """读某个明文库里所有 Msg_ 表的增量行，返回事件列表（升序）。"""
        events = []
        try:
            con = L.ro_conn(dec_path)
            tabs = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'")]
        except Exception:
            return events
        for t in tabs:
            h = t[4:]
            u = self.h2u.get(h)
            if not u:
                continue
            wm = self.watermark.get(u, 0)
            try:
                if wm:
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content '
                        f'FROM "{t}" WHERE sort_seq > ? ORDER BY sort_seq LIMIT 500', (wm,)).fetchall()
                else:
                    # 没见过的新会话：只用时间门槛，避免把历史消息全部重放
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content '
                        f'FROM "{t}" WHERE create_time >= ? ORDER BY sort_seq LIMIT 500',
                        (self.since_ts,)).fetchall()
            except Exception:
                continue
            for lid, seq, ct, lt, content in rows:
                if int(ct) < self.since_ts:
                    continue
                if wm and int(seq) <= wm:
                    continue
                ev = self._make_event(u, lid, seq, ct, lt, content)
                events.append(ev)
                self.watermark[u] = max(wm, int(seq or 0))
            # 一次没读干净（超过 500 条）：同一轮里接着往后搬
            while len(rows) >= 500:
                wm = self.watermark.get(u, 0)
                try:
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content '
                        f'FROM "{t}" WHERE sort_seq > ? ORDER BY sort_seq LIMIT 500', (wm,)).fetchall()
                except Exception:
                    break
                if not rows:
                    break
                for lid, seq, ct, lt, content in rows:
                    if int(ct) < self.since_ts:
                        continue
                    ev = self._make_event(u, lid, seq, ct, lt, content)
                    events.append(ev)
                    self.watermark[u] = max(wm, int(seq or 0))
        try:
            con.close()
        except Exception:
            pass
        events.sort(key=lambda e: (e["_seq"], e["_lid"] or 0))
        return events

    def _make_event(self, u, lid, seq, ct, lt, content):
        lt = L._base_type(lt)
        txt = L._decode_content(content)
        sender = ""
        m = L._SENDER_PREFIX.match(txt)
        if m and (m.group(1).startswith(("wxid_", "gh_")) or "@" in m.group(1)
                  or re.match(r"^[A-Za-z][A-Za-z0-9_-]{4,}$", m.group(1))):
            sender = L.conv_name(self.contacts, m.group(1))
            txt = txt[m.end():]
        txt = L.readable_text(lt, txt).strip().replace("\r", "")
        self_tail = txt[:500]
        return {
            "time": _iso(ct),
            "ts": int(ct),
            "chat": L.display_of(self.contacts, u),
            "chat_id": u,
            "kind": "group" if u.endswith("@chatroom") else "direct",
            "sender": sender,
            "type": L.LOCAL_TYPES.get(lt, "其他"),
            "msg_id": int(lid) if lid is not None else None,
            "seq": int(seq or 0),
            "text": self_tail,
            "_seq": int(seq or 0),
            "_lid": lid,
        }

    # ---------------------------------------------------------------- 输出
    def _emit(self, events):
        for ev in events:
            ev = {k: v for k, v in ev.items() if not k.startswith("_")}
            if self.fmt == "text":
                line = "[%s] %s%s: %s" % (ev["time"][11:], ev["chat"],
                                         (" / " + ev["sender"]) if ev["sender"] else "",
                                         ev["text"].replace("\n", " "))
            else:
                line = json.dumps(ev, ensure_ascii=False)
            print(line, flush=True)
            try:
                os.makedirs(self.out_dir, exist_ok=True)
                with open(self.events_path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except Exception:
                pass

    # ---------------------------------------------------------------- 主循环
    def _cycle(self, force=False):
        changed = []
        for path in self._db_list():
            rel = L.norm_rel(os.path.relpath(path, self.db_storage))
            st = self._stat_of(path)
            if force or self.stamps.get(rel) != st or rel in self.dirty:
                changed.append((path, rel, st))
        if not changed:
            return 0
        for path, rel, st in changed:
            dec = self._prepare_db(path, rel)
            if not dec:
                continue
            self.stamps[rel] = st
            evs = self._scan_db(dec, rel)
            if evs:
                self._emit(evs)
                self._save_state()
        return len(changed)

    def run(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        self._refresh_names()
        print(f"[watch] 监视: {self.db_storage}", file=sys.stderr)
        print(f"[watch] 起点: {_iso(self.since_ts)} | 间隔: {self.interval}s | 输出: {self.out_dir}",
              file=sys.stderr)
        # 首次：记录当前各库时间戳（如果 --once 或指定 --since 则直接处理一轮）
        if self.once or self.since_ts < int(time.time()) - 1:
            self._cycle(force=True)
            if self.once:
                return
        else:
            for path in self._db_list():
                rel = L.norm_rel(os.path.relpath(path, self.db_storage))
                self.stamps[rel] = self._stat_of(path)
        t0 = time.time()
        last_refresh = t0
        try:
            while True:
                time.sleep(self.interval)
                self._cycle()
                if self.duration and time.time() - t0 >= self.duration:
                    break
                # 每 60 秒看一眼通讯录（新加好友/改备注），只在文件变化时重解
                if time.time() - last_refresh >= 60:
                    last_refresh = time.time()
                    try:
                        self._refresh_names()
                    except Exception:
                        pass
        except KeyboardInterrupt:
            print("\n[watch] 已停止", file=sys.stderr)
        finally:
            self._save_state()


def run_watch(db_storage, keys, out_dir, interval=1.0, since=None, once=False,
              duration=0, fmt="json"):
    w = Watcher(db_storage, keys, out_dir, interval=interval, since=since,
                once=once, duration=duration, fmt=fmt)
    w.run()
    return w
