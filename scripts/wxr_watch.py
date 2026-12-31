# -*- coding: utf-8 -*-
"""watch：只看新消息 —— 轮询本地消息库，把新消息按行输出（只读，不碰界面、不发消息）。

设计要点（参考 wechatauto Listener 与 TraceMemo 的教训，独立实现）：
- 不是推送、不是 webhook：就是每秒看一次本地库文件有没有变化；
- 每个会话记一个 sort_seq 水位（watch_state.json，原子落盘），重启不重复；
- 首次运行的起点：默认「现在」；旧会话不重放历史；新出现的会话表按时间过滤；
- 库变化时才解密：主库变了→全量解密；只有 -wal 变了→只回放 WAL 帧；
  回放偶尔会因微信正在写而拿不到帧（salt 瞬变），下次轮询自动重试；
- 输出：stdout 每行一个 JSON（或 --format text），同时追加到 <out>/watch_events.jsonl；
- 过滤（--only）：默认只报重要消息 = 私聊 + 群里 @ 本人（@ 检测用本人在各群的群昵称）；
  --only all 才全报；--only direct / mention 可只取一类。选择会记进 watch_state.json，下次不用重输。
- --notify（Windows）：每条报出的消息弹一个系统气泡 + 提示音；只用系统 API，不装依赖。
"""

import ctypes
import datetime
import glob
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time

import wxr_lib as L

ONLY_ALL = ("all", "direct", "mention")


class _BalloonNotifier:
    """Windows 气泡通知（Shell_NotifyIconW，旧方案；本机实测系统不弹，留作备用）。"""

    WM_USER = 0x0400
    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_STATE = 0x1, 0x2, 0x4, 0x10, 0x8
    NIS_HIDDEN = 0x1
    NIIF_INFO = 0x1

    def __init__(self):
        self.ok = False
        self.hwnd = 0
        self.nid = None
        try:
            if os.name != "nt":
                return
            import ctypes.wintypes as wt
            self.wt = wt
            u = self.u = ctypes.windll.user32
            s = self.s = ctypes.windll.shell32
            k = ctypes.windll.kernel32
            self._wndproc_t = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
            self._wndproc = self._wndproc_t(lambda h, m, w, l: u.DefWindowProcW(h, m, w, l))
            u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
            u.DefWindowProcW.restype = ctypes.c_ssize_t

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [("style", wt.UINT), ("lpfnWndProc", self._wndproc_t), ("cbClsExtra", ctypes.c_int),
                            ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                            ("hCursor", wt.HICON), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                            ("lpszClassName", wt.LPCWSTR)]

            class NOTIFYICONDATAW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                    ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON),
                    ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
                    ("szInfo", wt.WCHAR * 256), ("uTimeoutOrVersion", wt.UINT),
                    ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                    ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON),
                ]

            self._NID = NOTIFYICONDATAW
            hinst = k.GetModuleHandleW(None)
            k.GetModuleHandleW.argtypes = [wt.LPCWSTR]
            k.GetModuleHandleW.restype = wt.HMODULE
            hinst = k.GetModuleHandleW(None)
            cls = "WxsaveWatchNotify"
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = cls
            u.RegisterClassW(ctypes.byref(wc))
            u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
            u.CreateWindowExW.restype = wt.HWND
            hwnd = u.CreateWindowExW(0, cls, "wxsave", 0, 0, 0, 0, 0, 0, 0, hinst, None)
            if not hwnd:
                return
            self.hwnd = hwnd
            u.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
            u.LoadIconW.restype = wt.HICON
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = self.NIF_ICON | self.NIF_TIP | self.NIF_MESSAGE | self.NIF_STATE
            nid.uCallbackMessage = self.WM_USER + 1
            nid.hIcon = u.LoadIconW(0, ctypes.cast(32516, wt.LPCWSTR))  # IDI_INFORMATION
            nid.szTip = "wxsave watch"
            nid.dwState = self.NIS_HIDDEN
            nid.dwStateMask = self.NIS_HIDDEN
            s.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
            s.Shell_NotifyIconW.restype = wt.BOOL
            if not s.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid)):
                return
            self.nid = nid
            self.ok = True
        except Exception as e:
            print(f"[watch] 系统通知初始化失败，只输出文字: {e}", file=sys.stderr)

    def show(self, title, body):
        if not self.ok:
            return
        try:
            nid = self.nid
            nid.uFlags = self.NIF_INFO
            nid.szInfoTitle = (title or "")[:60]
            nid.szInfo = (body or "")[:240]
            nid.dwInfoFlags = self.NIIF_INFO
            self.s.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid))
            try:
                import winsound
                winsound.MessageBeep(0x00000040)  # MB_ICONASTERISK
            except Exception:
                pass
            # 推一会儿窗口消息，让气泡回调/关闭事件能处理
            wt = self.wt
            msg = wt.MSG()
            t0 = time.time()
            while time.time() - t0 < 0.12:
                while self.u.PeekMessageW(ctypes.byref(msg), 0, 0, 0, 1):
                    self.u.TranslateMessage(ctypes.byref(msg))
                    self.u.DispatchMessageW(ctypes.byref(msg))
                time.sleep(0.03)
        except Exception:
            pass

    def close(self):
        if self.ok:
            try:
                self.s.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(self.nid))
            except Exception:
                pass
            self.ok = False


class Notifier:
    """桌面提醒：右下角置顶小窗 + 提示音（Tk；不依赖系统通知/勿扰设置）。

    系统气泡（_BalloonNotifier）本机实测不显示，所以默认换成自绘置顶窗：
    420px 宽、置顶、10 秒自动关、点一下也能关；连续多条合并成一个窗（最多 4 条）。
    Tk 不可用时退回气泡通知。
    """

    W = 420

    def __init__(self):
        self.q = queue.Queue()
        self.ok = False
        self.kind = ""
        self._tk = None
        self.fb = None
        try:
            import tkinter as tk
            self._tk = tk
            self.ok = True
            self.kind = "右下角置顶弹窗 + 提示音（10 秒自动关）"
            threading.Thread(target=self._loop, name="wxr-popup", daemon=True).start()
        except Exception as e:
            self.fb = _BalloonNotifier()
            self.ok = self.fb.ok
            self.kind = "系统气泡（Tk 不可用: %s）" % e

    def show(self, title, body):
        if self._tk is not None and self.ok:
            self.q.put((title, str(body)))
        elif self.fb:
            self.fb.show(title, body)

    def close(self):
        if self._tk is not None:
            self.q.put(None)
        if self.fb:
            self.fb.close()

    @staticmethod
    def _beep():
        try:
            import winsound
            winsound.MessageBeep(0x00000040)  # MB_ICONASTERISK
        except Exception:
            pass

    def _loop(self):
        tk = self._tk
        try:
            root = tk.Tk()
            root.withdraw()
        except Exception as e:
            print(f"[watch] 弹窗初始化失败，退回系统气泡: {e}", file=sys.stderr)
            self.ok = False
            self.fb = _BalloonNotifier()
            return
        while True:
            item = self.q.get()
            if item is None:
                break
            batch = [item]
            time.sleep(0.35)  # 同一波的多条合并成一个窗
            while len(batch) < 4:
                try:
                    nxt = self.q.get_nowait()
                except queue.Empty:
                    break
                if nxt is None:
                    break
                batch.append(nxt)
            try:
                self._popup(root, batch)
            except Exception as e:
                print(f"[watch] 弹窗失败: {e}", file=sys.stderr)

    def _popup(self, root, batch):
        tk = self._tk
        bg, accent, fg, sub = "#1f2937", "#3b82f6", "#f9fafb", "#93c5fd"
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.97)
        except Exception:
            pass
        win.configure(bg=bg)
        w = self.W
        h = 58 + 50 * len(batch)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry("%dx%d+%d+%d" % (w, h, sw - w - 16, sh - h - 72))
        tk.Frame(win, bg=accent, width=5).pack(side="left", fill="y")
        box = tk.Frame(win, bg=bg)
        box.pack(side="left", fill="both", expand=True, padx=(12, 10), pady=(8, 6))
        for i, (title, body) in enumerate(batch):
            tk.Label(box, text=title, bg=bg, fg=sub, anchor="w",
                     font=("Microsoft YaHei UI", 9, "bold")).pack(fill="x", pady=(4 if i else 0, 0))
            tk.Label(box, text=body[:180], bg=bg, fg=fg, anchor="w", justify="left",
                     wraplength=w - 44, font=("Microsoft YaHei UI", 11)).pack(fill="x")
        tk.Label(win, text="", bg=bg)
        for wdg in [win, box] + list(box.winfo_children()):
            wdg.bind("<Button-1>", lambda e, v=win: v.destroy())
        win.after(10000, win.destroy)
        self._beep()
        root.update_idletasks()
        root.wait_window(win)


def _parse_only(s):
    """把 'direct,mention' 解析成集合；'all' 表示不过滤。"""
    parts = [x.strip().lower() for x in (s or "").split(",") if x.strip()]
    bad = [x for x in parts if x not in ONLY_ALL]
    if bad:
        raise SystemExit("--only 只能取 all / direct / mention（可用逗号组合）：%s" % ", ".join(bad))
    if not parts:
        return {"direct", "mention"}
    if "all" in parts:
        return {"all"}
    return set(parts)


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
                 once=False, duration=0, fmt="json", only=None, notify=False):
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
        self._err_seen = {}      # 解密错误节流：rel -> (message, ts)，避免每秒钟刷爆 stderr 管道
        self.watermark = {}     # username -> sort_seq
        self.contacts = {}
        self.h2u = {}
        self.self_names = set()  # 本人昵称 + 各群群昵称（用于判断 @ 我）
        self.only_arg = only
        self.only = _parse_only(only)
        self.notify = bool(notify)
        self.notifier = None
        acct_dir = os.path.basename(os.path.dirname(os.path.abspath(db_storage)))
        m = re.match(r"^(wxid_[0-9A-Za-z]+)", acct_dir) or re.match(r"^([0-9A-Za-z-]+)", acct_dir)
        self.account = m.group(1) if m else acct_dir
        self._load_state()

    # ---------------------------------------------------------------- 状态
    def _load_state(self):
        d = {}
        try:
            d = json.load(open(self.state_path, encoding="utf-8"))
            self.watermark = {str(k): int(v) for k, v in (d.get("chats") or {}).items()}
        except Exception:
            self.watermark = {}
        # 命令行没给 --only 就沿用上次的选择（默认：私聊 + @我）
        if not self.only_arg and d.get("only"):
            try:
                self.only = _parse_only(d.get("only"))
            except SystemExit:
                pass

    def _save_state(self):
        os.makedirs(self.out_dir, exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"updated_at": _iso(time.time()), "only": ",".join(sorted(self.only)),
                       "chats": self.watermark},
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
        self._collect_self_names()

    def _collect_self_names(self):
        """本人可能被 @ 到的名字：全局昵称/备注 + 在各群里设的群昵称。

        群昵称藏在 contact.db 的 chat_room.ext_buffer（protobuf）里，跟在本人 wxid 后面的
        \\x12 <len> <utf8 名字> 就是该群的群名片。
        """
        out = set()
        me = self.contacts.get(self.account) or {}
        for k in ("nick", "remark", "alias"):
            v = (me.get(k) or "").strip()
            if v:
                out.add(v)
        try:
            con = L.ro_conn(os.path.join(self.cache_dir, "contact", "contact.db"))
            me_b = self.account.encode("utf-8")
            for (blob,) in con.execute("SELECT ext_buffer FROM chat_room"):
                if not blob:
                    continue
                b = bytes(blob)
                i = 0
                while True:
                    j = b.find(me_b, i)
                    if j < 0:
                        break
                    k = j + len(me_b)
                    if k + 1 < len(b) and b[k] == 0x12:
                        ln = b[k + 1]
                        try:
                            v = b[k + 2:k + 2 + ln].decode("utf-8").strip()
                            if v:
                                out.add(v)
                        except Exception:
                            pass
                    i = j + 1
            con.close()
        except Exception:
            pass
        self.self_names = out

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
                msg = f"[watch] 解密失败 {rel}: {e}"
                now = time.time()
                last = self._err_seen.get(rel)
                if not last or last[0] != msg or now - last[1] > 30:
                    try:
                        print(msg, file=sys.stderr, flush=True)
                    except Exception:
                        pass
                    self._err_seen[rel] = (msg, now)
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
        n2i = L.read_name2id(con)
        for t in tabs:
            h = t[4:]
            u = self.h2u.get(h)
            if not u:
                continue
            wm = self.watermark.get(u, 0)
            try:
                if wm:
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content, real_sender_id '
                        f'FROM "{t}" WHERE sort_seq > ? ORDER BY sort_seq LIMIT 500', (wm,)).fetchall()
                else:
                    # 没见过的新会话：只用时间门槛，避免把历史消息全部重放
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content, real_sender_id '
                        f'FROM "{t}" WHERE create_time >= ? ORDER BY sort_seq LIMIT 500',
                        (self.since_ts,)).fetchall()
            except Exception:
                continue
            for lid, seq, ct, lt, content, rsid in rows:
                if int(ct) < self.since_ts:
                    continue
                if wm and int(seq) <= wm:
                    continue
                ev = self._make_event(u, lid, seq, ct, lt, content, rsid, n2i)
                events.append(ev)
                self.watermark[u] = max(wm, int(seq or 0))
            # 一次没读干净（超过 500 条）：同一轮里接着往后搬
            while len(rows) >= 500:
                wm = self.watermark.get(u, 0)
                try:
                    rows = con.execute(
                        f'SELECT local_id, sort_seq, create_time, local_type, message_content, real_sender_id '
                        f'FROM "{t}" WHERE sort_seq > ? ORDER BY sort_seq LIMIT 500', (wm,)).fetchall()
                except Exception:
                    break
                if not rows:
                    break
                for lid, seq, ct, lt, content, rsid in rows:
                    if int(ct) < self.since_ts:
                        continue
                    ev = self._make_event(u, lid, seq, ct, lt, content, rsid, n2i)
                    events.append(ev)
                    self.watermark[u] = max(wm, int(seq or 0))
        try:
            con.close()
        except Exception:
            pass
        events.sort(key=lambda e: (e["_seq"], e["_lid"] or 0))
        return events

    def _make_event(self, u, lid, seq, ct, lt, content, rsid=None, n2i=None):
        lt = L._base_type(lt)
        txt = L._decode_content(content)
        pre = ""
        m = L._SENDER_PREFIX.match(txt)
        if m and (m.group(1).startswith(("wxid_", "gh_")) or "@" in m.group(1)
                  or re.match(r"^[A-Za-z][A-Za-z0-9_-]{4,}$", m.group(1))):
            pre = m.group(1)
            txt = txt[m.end():]
        sender = L.resolve_sender(pre, rsid, n2i or {}, self.contacts, self.account)
        txt = L.readable_text(lt, txt).strip().replace("\r", "")
        kind = "group" if u.endswith("@chatroom") else "direct"
        mention_me = (kind == "group") and self._mentions_me(txt)
        important = (kind == "direct") or mention_me
        return {
            "time": _iso(ct),
            "ts": int(ct),
            "chat": L.display_of(self.contacts, u),
            "chat_id": u,
            "kind": kind,
            "sender": sender,
            "type": L.LOCAL_TYPES.get(lt, "其他"),
            "msg_id": int(lid) if lid is not None else None,
            "seq": int(seq or 0),
            "text": txt[:500],
            "mention_me": mention_me,
            "important": important,
            "_seq": int(seq or 0),
            "_lid": lid,
        }

    def _mentions_me(self, text):
        """群里是否 @ 了本人：@ 后面跟本人的昵称/群昵称，再跟 \\u2005 或空白/结尾。"""
        if "@" not in text or not self.self_names:
            return False
        names = sorted(self.self_names, key=len, reverse=True)
        pat = r"(?<![A-Za-z0-9_])@(?:" + "|".join(re.escape(n) for n in names) + r")(?=[\u2005\s]|$)"
        return re.search(pat, text) is not None

    # ---------------------------------------------------------------- 输出
    def _emit(self, events):
        for ev in events:
            if "all" not in self.only:
                if "direct" in self.only and ev["kind"] == "direct":
                    pass
                elif "mention" in self.only and ev.get("mention_me"):
                    pass
                else:
                    continue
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
            if self.notifier:
                body = ("%s: %s" % (ev["sender"], ev["text"])) if ev["sender"] else ev["text"]
                self.notifier.show("wxsave · " + ev["chat"], body.replace("\n", " "))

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
        label = "全部" if "all" in self.only else "+".join(
            x for x in ("direct", "mention") if x in self.only)
        print(f"[watch] 过滤: {label or '（无，等于全部）'}", file=sys.stderr)
        if self.notify:
            self.notifier = Notifier()
            print("[watch] 通知: %s" % (self.notifier.kind if self.notifier.ok else "不可用，仅输出文字"),
                  file=sys.stderr)
        # 首次：记录当前各库时间戳（如果 --once 或指定 --since 则直接处理一轮）
        if self.once or self.since_ts < int(time.time()) - 1:
            self._cycle(force=True)
            if self.once:
                if self.notifier:
                    self.notifier.close()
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
            if self.notifier:
                self.notifier.close()


def run_watch(db_storage, keys, out_dir, interval=1.0, since=None, once=False,
              duration=0, fmt="json", only=None, notify=False):
    w = Watcher(db_storage, keys, out_dir, interval=interval, since=since,
                once=once, duration=duration, fmt=fmt, only=only, notify=notify)
    w.run()
    return w
