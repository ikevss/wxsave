# -*- coding: utf-8 -*-
"""wxr_send — 发微信消息（可选高风险能力，AI 可直接调用的封装）

做什么：
- 通过 wechatbot-new-debug 里的 wechatauto-replica（模拟界面操作）给指定会话发 文本 / 图片 / 文件；
  支持 文件传输助手 / 联系人 / 群聊（按会话显示名、备注、群名，或 wxid / xxx@chatroom 解析后定位）。
- 给 CLI（wx_reader.py send）、serve 的 POST /api/v1/send、以及 Python 直接调用共用。

边界与风控（必须遵守）：
- 不是官方接口：模拟界面点击/粘贴发送；约 1.7 秒/条，占前台约 1.5 秒，窗口最小化时 UIA 失效。
- 微信 2026-12-03 公告点名模拟按键/自动化脚本/自动回复，有分级处置与封号风险；不做“保证不封号”的承诺。
- 默认只做「预演」：没有 yes=True / CLI --yes 绝不发送；每次发送写 <workdir>/send_log.jsonl。
- 可选白名单：<workdir>/send_allow.json 存在且 targets 非空时，只允许其中的目标。
- 环境配置：<workdir>/send_config.json
    {"app_dir": ".../wechatbot-new-debug", "python": ".../wechatbot-new-debug/.venv/Scripts/python.exe",
     "verify": false, "targets": ["文件传输助手", "张三", "某群"]}
  也可用环境变量 WXSAVE_SEND_APP / WXSAVE_SEND_PYTHON / WXSAVE_SEND_ALLOW。
- 只在本机执行；不写微信库（verify 回读只读）。
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.join(HERE, "wxr_send_rpa.py")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_FILE_BYTES = 200 * 1024 * 1024


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def send_config_path(workdir: str) -> str:
    return os.path.join(workdir, "send_config.json")


def send_log_path(workdir: str) -> str:
    return os.path.join(workdir, "send_log.jsonl")


def load_send_config(workdir: str) -> dict:
    cfg = {}
    p = send_config_path(workdir)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f) or {}
        except Exception:
            cfg = {}
    if os.environ.get("WXSAVE_SEND_APP"):
        cfg["app_dir"] = os.environ["WXSAVE_SEND_APP"]
    if os.environ.get("WXSAVE_SEND_PYTHON"):
        cfg["python"] = os.environ["WXSAVE_SEND_PYTHON"]
    if os.environ.get("WXSAVE_SEND_ALLOW"):
        cfg["targets"] = [x.strip() for x in os.environ["WXSAVE_SEND_ALLOW"].split(",") if x.strip()]
    return cfg


def resolve_target(to: str, out_dir: str = "", workdir: str = "") -> str:
    """把目标转成微信界面里的会话显示名。支持：文件传输助手 / 显示名 / 备注 / 群名 / wxid / xxx@chatroom。"""
    t = (to or "").strip()
    if not t:
        return ""
    if t.lower() in ("filehelper", "文件传输助手"):
        return "文件传输助手"
    # wxid / 群 id / openim id：优先用 contacts.csv 的显示名解析
    if t.startswith("wxid_") or "@" in t:
        for base in (out_dir, workdir):
            if not base:
                continue
            p = os.path.join(base, "contacts.csv")
            if not os.path.isfile(p):
                continue
            try:
                with open(p, encoding="utf-8-sig", newline="") as f:
                    for row in csv.DictReader(f):
                        if (row.get("账号ID") or "").strip() == t:
                            name = (row.get("显示名") or row.get("备注") or row.get("昵称") or "").strip()
                            if name:
                                return name
            except Exception:
                continue
    return t


def _check_allow(cfg: dict, target_input: str, resolved: str):
    targets = cfg.get("targets")
    if not targets:
        return True, ""
    allow = {str(x).strip() for x in targets if str(x).strip()}
    if target_input in allow or resolved in allow:
        return True, ""
    return False, "目标不在白名单（%s）；要发送请先在 send_config.json 的 targets 里加入它" % "、".join(sorted(allow)[:10])


def _log(workdir: str, entry: dict):
    try:
        os.makedirs(workdir, exist_ok=True)
        with open(send_log_path(workdir), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def send_message(out_dir: str, workdir: str, to: str, text: str = "",
                 yes: bool = False, verify: bool | None = None, dry_run: bool = False,
                 image: str | None = None, file: str | None = None) -> dict:
    """发送一条消息：文本(text) / 图片(image=本地图片路径) / 文件(file=本地文件路径)。
    yes=False 或 dry_run=True 时只预演，不真正发送。返回 dict。

    ok=True 才代表界面已操作发送（verify=True 时还代表数据库回读确认）。
    """
    out_dir = os.path.abspath(out_dir) if out_dir else ""
    workdir = os.path.abspath(workdir) if workdir else os.path.expanduser("~/.wxsave")
    to = (to or "").strip()
    text = text if isinstance(text, str) else str(text or "")
    cfg = load_send_config(workdir)
    if verify is None:
        # 默认不回读：wechatauto 自带的 DB 回读在本机微信 4.2 上会因 WAL 合并失败误判
        # （实测消息已落库但报“数据库未确认”）；需要确认可用 wxr_watch / chatlog 核对
        verify = bool(cfg.get("verify", False))
    # 内容类型：三选一（text / image / file）
    kind, att_path = "text", ""
    chosen = [x for x in (text.strip(), image, file) if x]
    if len(chosen) != 1:
        return {"time": _now(), "ok": False, "status": "参数错误",
                "message": "内容只能三选一：text / image / file"}
    if image:
        kind, att_path = "image", os.path.abspath(os.path.expanduser(image))
    elif file:
        kind, att_path = "file", os.path.abspath(os.path.expanduser(file))
    base = {
        "time": _now(), "kind": kind, "target_input": to,
        "text_len": len(text) if kind == "text" else 0,
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if kind == "text" else "",
        "text_preview": text[:60] if kind == "text" else "",
        "verify": bool(verify),
    }
    if not to:
        return {**base, "ok": False, "status": "参数错误", "message": "缺少目标会话 --to"}
    if kind == "text":
        if not text.strip():
            return {**base, "ok": False, "status": "参数错误", "message": "消息内容不能为空"}
        if len(text) > 4000:
            return {**base, "ok": False, "status": "参数错误",
                    "message": "消息太长（%d 字），建议拆成多条或先和用户确认" % len(text)}
    else:
        if not os.path.isfile(att_path):
            return {**base, "ok": False, "status": "参数错误", "message": "%s不存在：%s" % ("图片" if kind == "image" else "文件", att_path)}
        sz = os.path.getsize(att_path)
        name = os.path.basename(att_path)
        if sz <= 0:
            return {**base, "ok": False, "status": "参数错误", "message": "文件是空的：%s" % name}
        if kind == "image":
            ext = os.path.splitext(name)[1].lower()
            if ext not in IMAGE_EXTS:
                return {**base, "ok": False, "status": "参数错误",
                        "message": "图片只支持 %s；其它格式请用 --file" % "/".join(sorted(IMAGE_EXTS))}
            if sz > MAX_IMAGE_BYTES:
                return {**base, "ok": False, "status": "参数错误",
                        "message": "图片超过 20MB（%.1fMB），请压缩后再发" % (sz / 1048576.0)}
        elif sz > MAX_FILE_BYTES:
            return {**base, "ok": False, "status": "参数错误", "message": "文件超过 200MB，不建议通过界面粘贴发送"}
        base.update({"file_name": name, "file_size": sz, "file_ext": os.path.splitext(name)[1].lower()})
    resolved = resolve_target(to, out_dir, workdir)
    base["target"] = resolved
    ok_allow, why = _check_allow(cfg, to, resolved)
    if not ok_allow:
        return {**base, "ok": False, "status": "被白名单拦截", "message": why}
    if dry_run or not yes:
        what = "文本「%s」" % text[:30] if kind == "text" else ("%s「%s」%.1fKB" % ("图片" if kind == "image" else "文件", base.get("file_name"), (base.get("file_size") or 0) / 1024.0))
        return {**base, "ok": False, "status": "需确认", "dry_run": True,
                "message": "预演：未发送。确认要把%s发给「%s」请加 --yes（或 yes=True / confirm:true）；"
                           "会占前台约 1–3 秒，有微信风控风险，内容只在本机。" % (what, resolved),
                "hint": "CLI 加 --yes；HTTP 传 confirm:true；Python 传 yes=True"}
    app_dir = cfg.get("app_dir") or ""
    py = cfg.get("python") or ""
    if not app_dir or not os.path.isdir(app_dir):
        return {**base, "ok": False, "status": "环境缺失",
                "message": "未配置发送环境：在 %s 写 {\"app_dir\": \".../wechatbot-new-debug\", \"python\": \".../.venv/Scripts/python.exe\"}（或设 WXSAVE_SEND_APP / WXSAVE_SEND_PYTHON）" % send_config_path(workdir)}
    if not py or not os.path.isfile(py):
        # 没配 python 时猜常见位置
        for cand in (os.path.join(app_dir, ".venv", "Scripts", "python.exe"),
                     os.path.join(app_dir, ".venv", "bin", "python")):
            if os.path.isfile(cand):
                py = cand
                break
    if not py or not os.path.isfile(py):
        return {**base, "ok": False, "status": "环境缺失", "message": "找不到 wechatauto 虚拟环境的 python: %r" % py}
    if not os.path.isfile(BRIDGE):
        return {**base, "ok": False, "status": "环境缺失", "message": "缺发送桥脚本: %s" % BRIDGE}

    tmp = tempfile.mkdtemp(prefix="wxs_send_")
    req_p = os.path.join(tmp, "req.json")
    res_p = os.path.join(tmp, "res.json")
    t0 = time.time()
    try:
        with open(req_p, "w", encoding="utf-8") as f:
            json.dump({"app_dir": app_dir, "who": resolved, "kind": kind, "text": text,
                       "path": att_path if kind != "text" else "", "verify": bool(verify)}, f, ensure_ascii=False)
        try:
            cp = subprocess.run([py, BRIDGE, req_p, res_p], cwd=app_dir, capture_output=True,
                                timeout=120)
            stderr_tail = (cp.stderr or b"").decode("utf-8", "replace")[-500:]
            stdout_tail = (cp.stdout or b"").decode("utf-8", "replace")[-500:]
        except subprocess.TimeoutExpired:
            stderr_tail = stdout_tail = ""
            out = {"ok": False, "status": "超时", "message": "发送超时（120 秒）；请打开微信看看是否已发出去，别盲目重发",
                   "target": resolved, "data": None}
        else:
            out = None
            if os.path.isfile(res_p):
                try:
                    out = json.load(open(res_p, encoding="utf-8"))
                except Exception:
                    out = None
            if out is None:
                out = {"ok": False, "status": "错误",
                       "message": "发送桥没有返回结果（退出码 %s）" % cp.returncode,
                       "target": resolved, "data": None,
                       "stdout_tail": stdout_tail, "stderr_tail": stderr_tail}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    elapsed_ms = int(round((time.time() - t0) * 1000))
    status = out.get("status") or ("成功" if out.get("ok") else "失败")
    msg = out.get("message") or ""
    maybe_sent = False
    if (not out.get("ok")) and ("已操作发送" in msg or "结果未确认" in msg):
        status = "结果不确定"
        maybe_sent = True
        msg = msg + "（消息可能已经发出：不要自动重发，先核对聊天记录）"
    result = {
        **base,
        "ok": bool(out.get("ok")),
        "verified": bool(out.get("ok") and verify),
        "maybe_sent": maybe_sent,
        "status": status,
        "message": msg,
        "target": out.get("target") or resolved,
        "data": out.get("data"),
        "elapsed_ms": elapsed_ms,
    }
    log_entry = {
        "time": result["time"], "kind": kind, "target_input": to, "target": result["target"],
        "status": result["status"], "ok": result["ok"], "message": result["message"][:200],
        "verify": bool(verify), "elapsed_ms": elapsed_ms,
    }
    if kind == "text":
        log_entry.update({"text_len": len(text), "text_sha256": base["text_sha256"], "text_preview": text[:80]})
    else:
        log_entry.update({"file_name": base.get("file_name"), "file_size": base.get("file_size"),
                          "file_ext": base.get("file_ext")})
    _log(workdir, log_entry)
    return result
