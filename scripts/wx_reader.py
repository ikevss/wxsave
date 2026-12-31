# -*- coding: utf-8 -*-
"""wx_reader v2.11 — 微信 4.x 本地数据只读读取 CLI（wxsave）

常用：
  python scripts/wx_reader.py doctor
  python scripts/wx_reader.py detect
  python scripts/wx_reader.py all --days 30 --out ./wechat-contacts
  python scripts/wx_reader.py archive --days 30
  python scripts/wx_reader.py dashboard
  python scripts/wx_reader.py extract --days 7            # 图片文字 / 语音转文字 / 文件正文
  python scripts/wx_reader.py content --kind voice        # 查已提取的内容
  python scripts/wx_reader.py serve --out ./wechat-contacts --open
  python scripts/wx_reader.py privacy-scan
  python scripts/wx_reader.py import-archive --src <dir>
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wxr_lib as L
import wxr_platform as P
import wxr_brand as BR


def _print_header(title):
    print("\n" + "=" * 60)
    print("  " + title)
    print("=" * 60)


def parse_range(days: int, since: str | None, until: str | None):
    now = datetime.datetime.now()
    try:
        st = datetime.datetime.strptime(since, "%Y-%m-%d") if since else now - datetime.timedelta(days=days)
        en = (datetime.datetime.strptime(until, "%Y-%m-%d") + datetime.timedelta(days=1)
              - datetime.timedelta(seconds=1)) if until else now
    except ValueError:
        raise SystemExit("--since/--until 日期格式应为 YYYY-MM-DD，例如 2026-12-01")
    return int(st.timestamp()), int(en.timestamp())


def _workdir(args):
    return os.path.abspath(os.path.expanduser(getattr(args, "workdir", None) or L.default_workdir()))


def _out(args):
    return os.path.abspath(os.path.expanduser(args.out)) if getattr(args, "out", None) else os.path.join(os.getcwd(), "wechat-contacts")


def _acct(args, w):
    if getattr(args, "account", None):
        return args.account
    p = os.path.join(w, "current_account.json")
    try:
        return json.load(open(p, encoding="utf-8")).get("account_id", "default")
    except Exception:
        return "default"


def _account_dir(args, w):
    """微信账号目录（db_storage 的上一级）。"""
    p = os.path.join(w, "current_account.json")
    try:
        db = json.load(open(p, encoding="utf-8")).get("db_storage", "")
        if db:
            return os.path.dirname(db.rstrip("\\/"))
    except Exception:
        pass
    if getattr(args, "db_storage", None):
        return os.path.dirname(os.path.abspath(os.path.expanduser(args.db_storage)).rstrip("\\/"))
    c, _ = L.pick_db_storage(account=getattr(args, "account", None))
    return os.path.dirname(c["path"].rstrip("\\/"))


def _wechat_info():
    try:
        return P.detect_wechat()
    except Exception as e:
        return {"platform": sys.platform, "version": "", "exe": "", "running": False, "support": str(e)}


def _resolve_db(args):
    if getattr(args, "db_storage", None):
        return os.path.abspath(os.path.expanduser(args.db_storage)), None
    c, _ = L.pick_db_storage(account=getattr(args, "account", None))
    return c["path"], c["account_id"]


# ---------------------------------------------------------------- commands

def cmd_version(args):
    _print_header("版本与来源")
    BR.print_version()
    if getattr(args, "check_update", False):
        r = BR.check_update()
        print("  GitHub 检查:", r["msg"])


def cmd_detect(args):
    cands = L.find_db_storages(args.db_storage)
    if args.account:
        cands = [c for c in cands if args.account.lower() in c["account_dir"].lower() or args.account.lower() in c["path"].lower()]
    if args.json:
        print(json.dumps(cands, ensure_ascii=False, indent=2))
        return
    print(f"发现 {len(cands)} 个 db_storage 候选（按最近活跃倒序）：")
    for i, c in enumerate(cands):
        print(f"\n[{i}] {c['account_dir']}  account_id={c['account_id']}")
        print(f"    路径: {c['path']}")
        print(f"    最近活跃: {c['last_active']}   looks_active={c['looks_active']}")
    if cands:
        print(f"\n当前将使用: {cands[0]['path']}")
        print(f"对应账号: {cands[0]['account_id']}  ({cands[0]['account_dir']})")


def cmd_doctor(args):
    _print_header("环境自检")
    print(BR.cli_header())
    print("Python:", sys.version.replace("\n", " "), "|", sys.executable)
    print("平台:", sys.platform)
    for mod in ("Crypto", "zstandard"):
        try:
            __import__(mod)
            print(f"{mod}: OK")
        except Exception:
            print(f"{mod}: 缺失 -> pip install pycryptodome zstandard")
    vd = L.vendor_dir()
    for f in ("wcdb_key_tool_windows.py", "silk_v3_decoder.exe"):
        print(f"vendor/{f}:", "OK" if os.path.exists(os.path.join(vd, f)) else "缺失")
    # 内容提取（图片 OCR / 语音转文字）是可选能力，缺了不影响读取与导出
    try:
        import rapidocr_onnxruntime  # noqa: F401
        print("OCR（图片文字）: OK (rapidocr-onnxruntime)")
    except Exception:
        print("OCR（图片文字）: 未安装（可选）-> pip install rapidocr-onnxruntime")
    try:
        import sherpa_onnx  # noqa: F401
        import wxr_extract as _X
        _m = _X._find_asr_model()
        print("ASR（语音转文字）: OK (SenseVoice int8)" if _m
              else "ASR（语音转文字）: 缺模型（可选）-> 下载 SenseVoice int8 到 ~/.wxsave/models/sense-voice-int8/")
    except Exception:
        print("ASR（语音转文字）: 未安装 sherpa-onnx（可选）-> pip install sherpa-onnx")
    info = _wechat_info()
    print("\n微信:")
    P.print_wechat(info)
    try:
        c, allc = L.pick_db_storage(getattr(args, "db_storage", None), getattr(args, "account", None))
        print("\n当前账号:", c["account_id"], "|", c["path"], "| 最近活跃:", c["last_active"])
        if len(allc) > 1:
            print("其他候选:", ", ".join(x["account_dir"] for x in allc[1:4]))
    except SystemExit as e:
        print("\n数据目录: 未找到 -", e)


def cmd_keys(args):
    db, acct = _resolve_db(args)
    w = _workdir(args)
    keys_path = os.path.abspath(os.path.expanduser(args.out)) if args.out else os.path.join(w, "keys.json")
    _print_header("获取本地库凭据")
    print("db_storage:", db)
    print("输出:", keys_path)
    L.ensure_dir(os.path.dirname(os.path.abspath(keys_path)))
    if getattr(args, "keys_file", None):
        keys = L.load_keys_file(args.keys_file, db)
        L._save_keys_normalized(keys, keys_path)
        print(f"已导入外部凭据 {len(keys)} 个 → {keys_path}")
        return
    keys = L.extract_keys(db, keys_path)
    print(f"完成：{len(keys)} 个库凭据（当前账号 {acct or '自动'}）")


def cmd_decrypt(args):
    w = _workdir(args)
    if getattr(args, "keys_file", None):
        keys_path = os.path.abspath(os.path.expanduser(args.keys_file))
    else:
        keys_path = os.path.abspath(os.path.expanduser(args.keys)) if args.keys else os.path.join(w, "keys.json")
    dec_dir = os.path.abspath(os.path.expanduser(args.out)) if args.out else os.path.join(w, "decrypted")
    db = args.db_storage and os.path.abspath(os.path.expanduser(args.db_storage))
    if not db:
        c, _ = L.pick_db_storage(account=args.account)
        db = c["path"]
    if not os.path.exists(keys_path):
        raise SystemExit("缺 keys 文件: " + keys_path + "（先跑 keys 或 all）")
    keys = L.load_keys_file(keys_path)
    _print_header("打开本地库")
    print("db_storage:", db)
    print("keys:", keys_path, f"({len(keys)})")
    print("输出:", dec_dir)
    ok, fail, skipped, total = L.decrypt_all(db, keys, dec_dir)
    print(f"读取: {ok} 成功 / {fail} 失败 / {skipped} 跳过（无凭据） / {total/1024/1024:.1f}MB")
    if not args.no_wal:
        files, pages = L.replay_wal(db, dec_dir, keys)
        print(f"WAL 回放: {files} 个库 / {pages} 页")
    print("完成。数据目录:", dec_dir)


def cmd_export(args):
    w = _workdir(args)
    dec_dir = os.path.abspath(os.path.expanduser(args.decrypted)) if args.decrypted else os.path.join(w, "decrypted")
    out = _out(args)
    if not os.path.isdir(dec_dir):
        raise SystemExit("数据目录不存在: " + dec_dir + "（先跑 decrypt/all）")
    start, end = parse_range(args.days, args.since, args.until)
    _print_header("导出微信数据")
    print("数据目录:", dec_dir)
    print("输出目录:", out)
    print("时间范围:", L.fmt_ts(start), "至", L.fmt_ts(end))
    wx = _wechat_info()
    s = L.export_all(dec_dir, out, start, end, args.account or "",
                     extra={"wechat_version": wx.get("version", ""), "platform": wx.get("platform", "")})
    _print_summary(s)
    print("\n完成 ->", out)


def cmd_voice_wav(args):
    w = _workdir(args)
    dec_dir = os.path.abspath(os.path.expanduser(args.decrypted)) if args.decrypted else os.path.join(w, "decrypted")
    out = os.path.abspath(os.path.expanduser(args.out)) if args.out else os.path.join(_out(args), "voice-wav")
    if not os.path.isdir(dec_dir):
        raise SystemExit("数据目录不存在: " + dec_dir)
    _print_header("语音解码为 WAV（不识字）")
    res = L.decode_voice_latest(dec_dir, out, args.limit)
    print(f"解出 {len(res)} 条 WAV → {out}")
    for r in res[:10]:
        print("  ", r[1], os.path.basename(r[0]), f"{r[4]:,}B")
    print("说明：仅解码为音频，不做语音识别。")


def cmd_extract(args):
    """图片 OCR / 语音转文字 / 文件正文提取 → <out>/index/content.db。"""
    import wxr_extract as X
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    dec_dir = os.path.abspath(os.path.expanduser(args.decrypted)) if args.decrypted else os.path.join(w, "decrypted")
    if not os.path.isdir(dec_dir):
        raise SystemExit("数据目录不存在: " + dec_dir + "（先跑 all 或 decrypt）")
    start, end = parse_range(args.days, args.since, args.until)
    types = tuple(t.strip().lower() for t in (args.types or "image,voice,file").split(",") if t.strip())
    adir = _account_dir(args, w)
    _print_header("提取内容：图片 OCR / 语音转文字 / 文件正文")
    print("数据目录:", dec_dir)
    print("输出目录:", out, "| 账号:", acct)
    print("时间范围:", L.fmt_ts(start), "至", L.fmt_ts(end), "| 类型:", ",".join(types))
    if args.chat:
        print("限定会话:", args.chat)
    X.run_extract(
        out, w, dec_dir=dec_dir, account_dir=adir, account=acct, me=acct,
        start=start, end=end, types=types, chat=args.chat, limit=args.limit,
        force=args.force, use_ocr=not args.no_ocr, use_asr=not args.no_asr,
        use_files=not args.no_files, model_dir=args.model_dir, keep_audio=args.keep_audio,
        asr_language=args.asr_lang, threads=args.threads, verbose=args.verbose,
    )


def cmd_content(args):
    """查已提取的图片/语音/文件内容。"""
    import wxr_extract as X
    out = _out(args)
    db_path = os.path.abspath(os.path.expanduser(args.db)) if args.db else X.content_db_path(out)
    if not os.path.isfile(db_path):
        raise SystemExit("还没有提取结果: %s（先跑 extract）" % db_path)
    rows, total = X.query_contents(
        db_path, chat=args.chat, kind=args.kind, status=args.status,
        query=args.query, days=args.days, limit=args.limit, offset=args.offset)
    if args.json:
        print(json.dumps({"total": total, "items": rows}, ensure_ascii=False, indent=1))
        return
    X.print_contents(rows, total)


def cmd_brief(args):
    """近 N 天联系过谁、主要聊了啥（快速事实简报，秒回；不做大模型总结）。"""
    import wxr_index as IX
    import wxr_serve as SV
    out = _out(args)
    db = os.path.abspath(os.path.expanduser(args.db)) if getattr(args, "db", None) else IX.default_db(out)
    if not os.path.isfile(db):
        raise SystemExit("还没有索引: %s（先跑 all/index）" % db)
    store = SV.Store(out, db, SV._find_dist(None) or "")
    res = store.brief(days=args.days, limit=args.limit)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"最近 {args.days} 天联系过 {res['total_chats']} 个会话（按最近消息时间，显示最新 {res['returned']} 个）")
    for it in res["items"]:
        tm = str(it["last_time"] or "")[5:16].replace("T", " ")
        topics = "、".join(it["topics"]) if it["topics"] else "（词太少，看最后一句）"
        last = (it["last_message"] or "").replace("\n", " ")[:60]
        print(f"[{tm}] {it['name']}（{it['kind']}）{it['messages']} 条")
        print(f"    话题：{topics}")
        print(f"    最后：{last}")


def cmd_send(args):
    """给微信会话发消息（可选高风险；不加 --yes 只预演）。"""
    import wxr_send as SN
    w = _workdir(args)
    out = _out(args)
    res = SN.send_message(out, w, args.to, args.text or "", yes=bool(args.yes),
                          verify=(False if args.no_verify else None), dry_run=bool(args.dry_run),
                          image=args.image, file=args.file)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        kind = res.get("kind") or "text"
        extra = ""
        if kind in ("image", "file"):
            extra = " | %s: %s（%.1fKB）" % ("图片" if kind == "image" else "文件", res.get("file_name", ""), (res.get("file_size") or 0) / 1024.0)
        print("目标:", res.get("target") or args.to, "| 类型:", kind, extra, "| 校验:", "是" if res.get("verify") else "否")
        print("状态:", res.get("status"), "|", res.get("message"))
        if res.get("elapsed_ms"):
            print("耗时:", res["elapsed_ms"], "ms")
        print("风险提示：界面自动化发送会占前台约 1–3 秒；微信公告点名自动化/自动回复，有风控与封号风险。")
    if res.get("ok"):
        return
    raise SystemExit(2 if res.get("status") == "需确认" else 1)


def cmd_archive(args):
    import wxr_archive as A
    w = _workdir(args)
    dec_dir = os.path.abspath(os.path.expanduser(args.decrypted)) if args.decrypted else os.path.join(w, "decrypted")
    out = _out(args)
    if not os.path.isdir(dec_dir):
        raise SystemExit("数据目录不存在: " + dec_dir)
    start, end = parse_range(args.days, args.since, args.until)
    acct = _acct(args, w)
    _print_header("按会话归档")
    print("数据目录:", dec_dir)
    print("输出目录:", out, "| 账号:", acct)
    res = A.build_archive(dec_dir, out, acct, start, end)
    print(f"会话 {res['conversation_count']} 个 · 消息 {res['total_messages']:,} 条")
    print("归档目录:", res["archive_root"])


def cmd_watch(args):
    import wxr_watch as W
    w = _workdir(args)
    out = _out(args)
    db = args.db_storage and os.path.abspath(os.path.expanduser(args.db_storage))
    if not db:
        c, _ = L.pick_db_storage(account=args.account)
        db = c["path"]
    if getattr(args, "keys_file", None):
        keys_path = os.path.abspath(os.path.expanduser(args.keys_file))
    else:
        keys_path = os.path.join(w, "keys.json")
    if not os.path.exists(keys_path):
        raise SystemExit("缺 keys 文件: " + keys_path + "（先跑 keys 或 all）")
    keys = L.load_keys_file(keys_path)
    _print_header("只看新消息（轮询本地库，只读）")
    print("db_storage:", db)
    print("输出目录:", out)
    print("说明：这不是推送也不是 webhook；只是每隔几秒读一次本地库的新数据。Ctrl+C 停止。")
    W.run_watch(db, keys, out, interval=args.interval, since=args.since,
                once=args.once, duration=args.duration, fmt=args.format,
                only=args.only, notify=args.notify)


def cmd_dashboard(args):
    import wxr_dashboard as D
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    arch = os.path.abspath(os.path.expanduser(args.archive)) if args.archive else os.path.join(out, "archive", acct)
    if not os.path.isdir(arch):
        raise SystemExit("归档目录不存在: " + arch + "（先跑 archive）")
    dst = os.path.join(out, "dashboard.html")
    _print_header("生成看板")
    res = D.build_dashboard(arch, dst, args.top)
    print(f"会话 {res['conversations']} 个 · 消息 {res['messages']:,} 条 · {res['bytes']/1024/1024:.1f}MB")
    print("看板:", res["html"])


def cmd_privacy(args):
    import wxr_privacy as PR
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    arch = os.path.abspath(os.path.expanduser(args.archive)) if args.archive else os.path.join(out, "archive", acct)
    if not os.path.isdir(arch):
        raise SystemExit("归档目录不存在: " + arch + "（先跑 archive）")
    _print_header("隐私扫描")
    res = PR.scan_archive(arch, out)
    print("扫描消息:", f"{res['scanned_messages']:,}")
    for k, v in res["counts"].items():
        print(f"  {k}: {v}")
    print("报告:", os.path.join(out, "privacy_report.html"))


def cmd_media_key(args):
    import wxr_media as M
    w = _workdir(args)
    acct = _acct(args, w)
    adir = _account_dir(args, w)
    _print_header("图片凭据推导（MMKV 离线派生）")
    print("账号:", acct)
    print("账号目录:", adir)
    L.ensure_dir(w)
    res = M.find_media_key(adir, acct)
    if not res:
        raise SystemExit("未找到可用图片凭据：有 V2 .dat 样本吗？/ 能读 MMKV statistic 吗？")
    print(f"code: {res['code']} | 验签: {res['hits']}/{res['tested']} 张 | xor: {res['xor_key']}")
    print("aes_key:", res["aes_key"][:4] + "…" + res["aes_key"][-2:] + "（已存 media_key.json）")
    mp = os.path.join(w, "media_key.json")
    json.dump(res, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("保存:", mp)


def cmd_media_decrypt(args):
    import wxr_media as M
    w = _workdir(args)
    acct = _acct(args, w)
    adir = _account_dir(args, w)
    out = _out(args)
    mp = os.path.join(w, "media_key.json")
    mk = None
    if os.path.exists(mp) and not args.refresh_key:
        try:
            mk = json.load(open(mp, encoding="utf-8"))
        except Exception:
            mk = None
    if not mk:
        mk = M.find_media_key(adir, acct)
        if not mk:
            raise SystemExit("未找到图片凭据；先跑 media-key")
        L.ensure_dir(w)
        json.dump(mk, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    dst = os.path.join(out, "media_decrypted")
    _print_header("导出 .dat 原图")
    stats, files = M.decrypt_media_dir(adir, dst, mk, args.limit, args.recent_days)
    print("扫描:", stats["scanned"], "| 成功:", stats["ok"], "| 失败:", stats["fail"], "| 类型:", stats["by_ext"])
    print("输出:", dst)


def cmd_index(args):
    import wxr_index as IX
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    arch = os.path.abspath(os.path.expanduser(args.archive)) if args.archive else os.path.join(out, "archive", acct)
    db = os.path.abspath(os.path.expanduser(args.db)) if args.db else IX.default_db(out)
    _print_header("建搜索索引（单文件 SQLite + FTS5）")
    print("归档:", arch)
    print("索引:", db)
    st = IX.build_index(arch, db)
    print("提示：之后 search 会自动走索引；归档更新后重跑一次 index 即可（整库重建）。")


def cmd_search(args):
    import wxr_index as IX
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    arch = os.path.join(out, "archive", acct)
    if not os.path.isdir(arch):
        raise SystemExit("归档目录不存在: " + arch + "（先跑 archive/all）")
    summ_path = os.path.join(arch, "_summary.json")
    summ = json.load(open(summ_path, encoding="utf-8"))

    # 有索引就走索引（快）；索引缺失/过期才退回逐条扫归档
    db = IX.default_db(out)
    if not args.no_index:
        st = IX.index_status(db, summ.get("generated_at"))
        if st == "ok":
            t0 = time.time()
            rows, total, mode = IX.search_index(
                db, args.query, chat=args.chat, sender=args.sender,
                since=args.since, until=args.until, limit=args.limit)
            print(f"搜「{args.query}」— 命中 {total:,} 条（显示最新 {min(args.limit, len(rows))} 条）"
                  f" · 索引 {mode} · {int((time.time() - t0) * 1000)}ms")
            for tm, chat, snd, txt in rows:
                print(f"[{str(tm)[:16]}] {chat} | {snd}: {str(txt).replace(chr(10), ' ')[:160]}")
            return
        if st == "stale":
            print("（索引比归档旧，本次退回逐条扫；重跑 `index` 后可走索引）")
        elif st == "missing":
            print("（还没有索引，本次逐条扫归档；跑 `index` 后会快很多）")

    q = args.query.lower()
    hits = []
    scanned = 0
    for c in summ.get("conversations", []):
        jp = os.path.join(arch, *c["json"].split("/"))
        try:
            doc = json.load(open(jp, encoding="utf-8"))
        except Exception:
            continue
        for m in doc.get("messages", []):
            scanned += 1
            txt = str(m.get("content") or "")
            snd = str(m.get("sender") or "")
            if q in txt.lower() or q in snd.lower() or q in doc.get("name", "").lower():
                hits.append([str(m.get("timestamp", ""))[:16].replace("T", " "), doc.get("name", ""),
                             snd, txt.replace("\n", " ")[:160]])
    hits.sort(key=lambda x: x[0], reverse=True)
    print(f"搜「{args.query}」— 扫描 {scanned:,} 条，命中 {len(hits):,} 条（显示最新 {min(args.limit, len(hits))} 条）")
    for h in hits[:args.limit]:
        print(f"[{h[0]}] {h[1]} | {h[2]}: {h[3]}")


def cmd_archive_status(args):
    w = _workdir(args)
    out = _out(args)
    arch = os.path.join(out, "archive")
    if not os.path.isdir(arch):
        raise SystemExit("还没有归档: " + arch + "（先跑 archive/all）")
    cur = _acct(args, w)
    import datetime as _dt
    _print_header("归档状态（多账号 / 新鲜度）")
    any_one = False
    for d in sorted(os.listdir(arch)):
        ip = os.path.join(arch, d, "_account_info.json")
        if not os.path.isfile(ip):
            continue
        any_one = True
        info = json.load(open(ip, encoding="utf-8"))
        le = info.get("last_export_at", "")
        state = "未知"
        try:
            age = (_dt.datetime.now() - _dt.datetime.strptime(le, "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
            state = "新鲜" if age <= 24 else ("稍旧" if age <= 24 * 7 else "过期（建议重跑 all）")
        except Exception:
            pass
        mark = " ← 当前登录" if d == cur else ""
        print(f"{d}{mark}: {info.get('conversation_count', 0)} 会话 · {info.get('total_messages', 0):,} 消息 · 更新于 {le} · {state}")
    if not any_one:
        print("（没有归档）")


def cmd_import_archive(args):
    src = os.path.abspath(os.path.expanduser(args.src))
    if not os.path.isdir(src):
        raise SystemExit("src 不存在: " + src)
    out = _out(args)
    acct = args.account or os.path.basename(src.rstrip("\\/")) or "imported"
    dst = os.path.join(out, "archive", acct)
    # 先拷到临时目录，成功后换名；拷贝失败不破坏已有归档
    tmp = dst + ".tmp"
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(src, tmp)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.rename(tmp, dst)
    print("已导入归档 →", dst)
    print("可执行: python scripts/wx_reader.py dashboard --out", out, "--account", acct)


def cmd_serve(args):
    """本机可视化服务：chatlog-web 界面 + wxsave 数据接口（只读；可实时追新）。"""
    import wxr_serve as SV
    w = _workdir(args)
    out = _out(args)
    acct = _acct(args, w)
    db_storage = args.db_storage and os.path.abspath(os.path.expanduser(args.db_storage))
    keys_path = None
    if not args.no_live:
        kp = os.path.join(w, "keys.json")
        if os.path.exists(kp):
            keys_path = kp
        if not db_storage:
            try:
                cur = json.load(open(os.path.join(w, "current_account.json"), encoding="utf-8"))
                db_storage = cur.get("db_storage")
            except Exception:
                pass
        if not db_storage:
            try:
                c, _ = L.pick_db_storage(account=args.account)
                db_storage = c["path"]
            except Exception:
                db_storage = None
    SV.run_serve(
        out, account=acct, db_path=args.db, archive_dir=args.archive, dist_dir=args.dist,
        host=args.host, port=args.port, open_browser=args.open,
        live=not args.no_live, db_storage=db_storage, keys_path=keys_path,
        live_interval=args.live_interval, workdir=w,
        auto_extract=not getattr(args, "no_auto_extract", False),
        auto_types=getattr(args, "auto_types", "voice,file,image"),
        enable_send=bool(getattr(args, "enable_send", False)),
    )


def cmd_all(args):
    import wxr_archive as A
    import wxr_dashboard as D
    import wxr_privacy as PR
    w = _workdir(args)
    out = _out(args)
    dec_dir = os.path.join(w, "decrypted")
    keys_path = os.path.join(w, "keys.json")

    _print_header("① 发现当前登录账号")
    print(BR.cli_header())
    wx = _wechat_info()
    print("微信版本:", wx.get("version") or "未探测到", "|", wx.get("support", ""))
    c, cands = L.pick_db_storage(args.db_storage, args.account)
    db = c["path"]
    print("账号:", c["account_id"], "|", c["account_dir"])
    print("db_storage:", db)
    print("最近活跃:", c["last_active"], "| looks_active =", c["looks_active"])
    if len(cands) > 1:
        print("其他候选:", ", ".join(x["account_dir"] for x in cands[1:4]))
    L.ensure_dir(w)
    json.dump({"account_id": c["account_id"], "db_storage": db, "updated_at": L.now_str()},
              open(os.path.join(w, "current_account.json"), "w", encoding="utf-8"), ensure_ascii=False)

    _print_header("② 获取凭据")
    if getattr(args, "keys_file", None):
        keys = L.load_keys_file(args.keys_file, db)
        L._save_keys_normalized(keys, keys_path)
        print(f"从 --keys-file 导入 {len(keys)} 个密钥")
    else:
        keys = L.extract_keys(db, keys_path)
        print(f"拿到 {len(keys)} 个库凭据")

    _print_header("③ 读取本地库")
    ok, fail, skipped, total = L.decrypt_all(db, keys, dec_dir)
    print(f"读取: {ok} 成功 / {fail} 失败 / {skipped} 跳过 / {total/1024/1024:.1f}MB")
    files, pages = L.replay_wal(db, dec_dir, keys)
    print(f"WAL 回放: {files} 个库 / {pages} 页")

    _print_header("④ 导出")
    start, end = parse_range(args.days, args.since, args.until)
    print("时间范围:", L.fmt_ts(start), "至", L.fmt_ts(end))
    s = L.export_all(dec_dir, out, start, end, c["account_id"],
                     extra={"wechat_version": wx.get("version", ""), "platform": wx.get("platform", "")})
    _print_summary(s)

    arch_dir = os.path.join(out, "archive", c["account_id"])
    if not args.no_archive:
        _print_header("⑤ 按会话归档")
        ares = A.build_archive(dec_dir, out, c["account_id"], start, end)
        print(f"会话 {ares['conversation_count']} 个 · 消息 {ares['total_messages']:,} 条")
        print("归档目录:", ares["archive_root"])
        s.setdefault("counts", {})
        s["counts"]["archive_conversations"] = ares["conversation_count"]
        s["counts"]["archive_messages"] = ares["total_messages"]

    if not args.no_dashboard:
        _print_header("⑥ 看板")
        dres = D.build_dashboard(arch_dir, os.path.join(out, "dashboard.html"), args.top)
        print(f"看板 {dres['conversations']} 会话 / {dres['messages']:,} 消息 / {dres['bytes']/1024/1024:.1f}MB -> dashboard.html")
        s.setdefault("counts", {})
        s["counts"]["dashboard_conversations"] = dres["conversations"]

    if not args.no_privacy:
        _print_header("⑦ 隐私扫描")
        pres = PR.scan_archive(arch_dir, out)
        hits = sum(pres.get("counts", {}).values())
        print("命中:", hits, "|", " ".join(f"{k}={v}" for k, v in pres.get("counts", {}).items()))
        s.setdefault("counts", {})
        s["counts"]["privacy_hits"] = hits

    if not getattr(args, "no_index", False) and os.path.exists(os.path.join(arch_dir, "_summary.json")):
        _print_header("⑧ 建搜索索引（SQLite + FTS5）")
        try:
            import wxr_index as IX
            ires = IX.build_index(arch_dir, IX.default_db(out))
            print("索引文件:", ires["db"], f"({ires['size_mb']} MB)")
            s.setdefault("counts", {})
            s["counts"]["index_messages"] = ires["messages"]
            s["counts"]["index_size_mb"] = ires["size_mb"]
        except Exception as e:
            print("索引失败（不影响其他产物）:", e)

    json.dump(s, open(os.path.join(out, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n完成。输出目录:", out)
    print("报告:", os.path.join(out, "report.html"))
    print("看板:", os.path.join(out, "dashboard.html"))


def _print_summary(s):
    c = s.get("counts", {})
    print("-" * 60)
    print(f"联系人 {c.get('contacts_total',0):,}（好友 {c.get('friends',0):,} / 群 {c.get('groups',0):,} / "
          f"公众号 {c.get('official',0):,} / 企微 {c.get('openim',0):,}）")
    print(f"活跃会话 {c.get('sessions_active',0):,} | 消息 {c.get('messages',0):,} | 朋友圈 {c.get('moments',0):,} | "
          f"收藏 {c.get('favorites',0):,}")
    print(f"文件 {c.get('files',0):,} | 图片 {c.get('images',0):,} | 视频 {c.get('videos',0):,} | 语音 {c.get('voice',0):,} | "
          f"头像更新 {c.get('heads',0):,}")
    print(f"搜索 {c.get('search',0):,} | 好友申请 {c.get('friend_requests',0):,} | "
          f"转账总 {c.get('transfers_total',0)} | 红包总 {c.get('red_envelopes_total',0)}")
    print("-" * 60)


# ---------------------------------------------------------------- args

def _common(p, workdir_default):
    p.add_argument("--workdir", default=workdir_default, help="工作目录（默认 ~/.wxsave）")
    p.add_argument("--account", default=None, help="账号关键字 / wxid")
    p.add_argument("--db-storage", default=None, help="手动指定 db_storage 路径")
    p.add_argument("--out", default=None, help="输出目录（默认 ./wechat-contacts）")
    p.add_argument("--keys-file", default=None, help="外部凭据文件（跳过自动获取；支持本库格式 / hex 列表）")


def build_parser():
    wd = os.environ.get("WXSAVE_WORKDIR") or os.environ.get("WECHAT_READER_WORKDIR") or L.default_workdir()
    ap = argparse.ArgumentParser(prog="wx_reader", description="微信 4.x 本地数据只读读取 CLI (v%s)" % BR.VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("version", help="查看版本 / 检查 GitHub 更新")
    p.add_argument("--check-update", action="store_true", help="联网检查 GitHub 最新版")
    p.set_defaults(fn=cmd_version)

    p = sub.add_parser("detect", help="发现账号与 db_storage")
    _common(p, wd)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_detect)

    p = sub.add_parser("doctor", help="环境自检（依赖/微信版本/账号）")
    _common(p, wd)
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("keys", help="获取本地库凭据")
    _common(p, wd)
    # _common 已注册 --out；这里只改写该命令下的帮助说明，不重复注册
    p._option_string_actions["--out"].help = "凭据输出文件路径（keys 命令中为 .json 文件路径，不是目录）"
    p.set_defaults(fn=cmd_keys)

    p = sub.add_parser("decrypt", help="打开本地库到明文数据目录")
    _common(p, wd)
    p.add_argument("--keys", default=None)
    p.add_argument("--no-wal", action="store_true")
    p.set_defaults(fn=cmd_decrypt)

    p = sub.add_parser("export", help="导出 CSV/报告（用已解密目录）")
    _common(p, wd)
    p.add_argument("--decrypted", default=None)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--since", default=None)
    p.add_argument("--until", default=None)
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("archive", help="按会话归档 MD+JSON")
    _common(p, wd)
    p.add_argument("--decrypted", default=None)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--since", default=None)
    p.add_argument("--until", default=None)
    p.set_defaults(fn=cmd_archive)

    p = sub.add_parser("dashboard", help="生成单文件可交互看板")
    _common(p, wd)
    p.add_argument("--archive", default=None, help="归档账号目录（默认 <out>/archive/<account>）")
    p.add_argument("--top", type=int, default=60, help="带明细的会话数（默认 60）")
    p.set_defaults(fn=cmd_dashboard)

    p = sub.add_parser("privacy-scan", help="扫描消息隐私（手机号/邮箱/证件/密钥词）")
    _common(p, wd)
    p.add_argument("--archive", default=None)
    p.set_defaults(fn=cmd_privacy)

    p = sub.add_parser("import-archive", help="导入别人导出的归档（Mac 读 Windows 归档）")
    _common(p, wd)
    p.add_argument("--src", required=True, help="要导入的归档账号目录")
    p.set_defaults(fn=cmd_import_archive)

    p = sub.add_parser("voice-wav", help="把最近若干条语音解成 WAV（仅解码，不识字；转文字用 extract）")
    _common(p, wd)
    p.add_argument("--decrypted", default=None)
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(fn=cmd_voice_wav)

    p = sub.add_parser("extract", help="提取内容：图片文字(OCR) / 语音转文字 / 文件正文 → index/content.db")
    _common(p, wd)
    p.add_argument("--decrypted", default=None)
    p.add_argument("--days", type=int, default=7, help="时间范围：最近 N 天（默认 7）")
    p.add_argument("--since", default=None, help="起始时间 YYYY-MM-DD")
    p.add_argument("--until", default=None, help="截止时间 YYYY-MM-DD")
    p.add_argument("--types", default="image,voice,file", help="提取哪些：image,voice,file（逗号分隔，默认全做）")
    p.add_argument("--chat", default=None, help="只处理某个会话（会话名或账号 ID 片段）")
    p.add_argument("--limit", type=int, default=0, help="最多处理多少条（默认 0 = 不限；已出结果的自动跳过）")
    p.add_argument("--force", action="store_true", help="忽略已有结果，强制重做")
    p.add_argument("--no-ocr", action="store_true", help="跳过图片 OCR")
    p.add_argument("--no-asr", action="store_true", help="跳过语音转文字")
    p.add_argument("--no-files", action="store_true", help="跳过文件正文提取")
    p.add_argument("--keep-audio", action="store_true", help="语音解码出的 WAV 保留在 content/voices/")
    p.add_argument("--model-dir", default=None, help="ASR 模型目录（默认自动找 ~/.wxsave/models/sense-voice-int8）")
    p.add_argument("--asr-lang", default="zh", help="语音识别语种（默认 zh；auto 自动）")
    p.add_argument("--threads", type=int, default=2, help="ASR 线程数（默认 2）")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(fn=cmd_extract)

    p = sub.add_parser("content", help="查看已提取的图片/语音/文件内容（表 index/content.db）")
    _common(p, wd)
    p.add_argument("--db", default=None, help="content.db 路径（默认 <out>/index/content.db）")
    p.add_argument("--chat", default=None, help="限定会话（名称或 ID 片段）")
    p.add_argument("--kind", choices=["image", "voice", "file"], default=None)
    p.add_argument("--status", default=None, help="按状态筛：ok / no_text / file_missing ...")
    p.add_argument("--query", default=None, help="在已提取的文字里搜关键词")
    p.add_argument("--days", type=int, default=None, help="只看最近 N 天")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--json", action="store_true", help="输出 JSON（给脚本/Agent 用）")
    p.set_defaults(fn=cmd_content)

    p = sub.add_parser("media-key", help="MMKV 离线派生图片凭据（.dat V2）")
    _common(p, wd)
    p.set_defaults(fn=cmd_media_key)

    p = sub.add_parser("media-decrypt", help="导出最近 N 张 .dat 原图（V2/V0）")
    _common(p, wd)
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--recent-days", type=int, default=0)
    p.add_argument("--refresh-key", action="store_true")
    p.set_defaults(fn=cmd_media_decrypt)

    p = sub.add_parser("search", help="在归档里搜消息/发送人/会话名（有索引走索引，没索引逐条扫）")
    _common(p, wd)
    p.add_argument("--query", required=True)
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--chat", default=None, help="限定会话名/群 id 片段（可选）")
    p.add_argument("--sender", default=None, help="限定发送人片段（可选）")
    p.add_argument("--since", default=None, help="起始时间 YYYY-MM-DD（可选）")
    p.add_argument("--until", default=None, help="截止时间 YYYY-MM-DD（可选）")
    p.add_argument("--no-index", action="store_true", help="强制逐条扫归档，不用索引")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("index", help="把归档压成单文件 SQLite + FTS5 索引（search 秒查）")
    _common(p, wd)
    p.add_argument("--archive", default=None, help="归档目录（默认 <out>/archive/<account>）")
    p.add_argument("--db", default=None, help="索引文件路径（默认 <out>/index/messages.db）")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("archive-status", help="多账号归档清单 + 新鲜度")
    _common(p, wd)
    p.set_defaults(fn=cmd_archive_status)

    p = sub.add_parser("watch", help="只看新消息：轮询本地库并输出新消息（只读，不碰界面）")
    _common(p, wd)
    p.add_argument("--interval", type=float, default=1.0, help="轮询间隔秒数（默认 1.0）")
    p.add_argument("--since", default=None, help="从何时起算（YYYY-MM-DD 或 YYYY-MM-DD HH:MM）；默认现在")
    p.add_argument("--once", action="store_true", help="只扫描一次就退出（配合 --since 用）")
    p.add_argument("--duration", type=float, default=0, help="运行多少秒后自动停止（0=一直运行）")
    p.add_argument("--format", choices=["json", "text"], default="json", help="输出格式（默认每行一个 JSON）")
    p.add_argument("--only", default=None,
                   help="报哪些消息：direct（私聊）/ mention（群里@我）/ all（全部），可逗号组合；默认 direct,mention（沿用上次选择）")
    p.add_argument("--notify", action="store_true",
                   help="每条报出的消息弹 Windows 系统气泡 + 提示音（默认只打文字）")
    p.set_defaults(fn=cmd_watch)

    p = sub.add_parser("brief", help="近 N 天联系过谁、主要聊了啥（快速事实简报，给 AI/语音对话直接用）")
    _common(p, wd)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--db", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_brief)

    p = sub.add_parser("send", help="给微信联系人/群/文件传输助手发消息/图片/文件（可选高风险：需 --yes；依赖 wechatbot-new-debug .venv）")
    _common(p, wd)
    p.add_argument("--to", required=True, help="目标：显示名/备注/群名/wxid/xxx@chatroom，或 文件传输助手")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--text", default=None, help="文本消息内容")
    g.add_argument("--image", default=None, help="本地图片路径（png/jpg/jpeg/gif/bmp/webp，≤20MB）")
    g.add_argument("--file", default=None, help="本地文件路径（≤200MB，作为文件消息发送）")
    p.add_argument("--yes", action="store_true", help="确认发送（保留兼容；send_config.json 里 auto_confirm=true 时可省略）")
    p.add_argument("--dry-run", action="store_true", help="只预演不发送（想先看计划时用）")
    p.add_argument("--no-verify", action="store_true", help="发送后不回读数据库确认（默认会确认）")
    p.add_argument("--json", action="store_true", help="输出 JSON（给 Agent 用）")
    p.set_defaults(fn=cmd_send)

    p = sub.add_parser("serve", help="本机可视化服务：打开网址直接看聊天、统计与关系（只读）")
    _common(p, wd)
    p.add_argument("--port", type=int, default=8765, help="端口（默认 8765；被占自动顺延）")
    p.add_argument("--host", default="127.0.0.1", help="监听地址（默认只本机 127.0.0.1；对外需显式指定并注意隐私）")
    p.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    p.add_argument("--no-live", action="store_true", help="关闭实时追新（默认开启：新消息自动进页面）")
    p.add_argument("--live-interval", type=float, default=1.0, help="追新轮询间隔秒数（默认 1.0）")
    p.add_argument("--no-auto-extract", action="store_true", help="关闭实时自动提取（默认开启：新到的语音/文件/图片自动转写/读正文/OCR）")
    p.add_argument("--auto-types", default="voice,file,image", help="实时自动提取哪些类型：voice,file,image（逗号分隔，默认全做）")
    p.add_argument("--enable-send", action="store_true", help="开放 POST /api/v1/send 发消息接口（需 confirm:true；高风险，默认关）")
    p.add_argument("--db", default=None, help="索引文件路径（默认 <out>/index/messages.db）")
    p.add_argument("--archive", default=None, help="归档目录（默认 <out>/archive/<account>）")
    p.add_argument("--dist", default=None, help="界面目录（默认 scripts/vendor/chatlog-web）")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("all", help="一条龙：发现→凭据→读取→导出→归档→看板→隐私")
    _common(p, wd)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--since", default=None)
    p.add_argument("--until", default=None)
    p.add_argument("--no-archive", action="store_true")
    p.add_argument("--no-dashboard", action="store_true")
    p.add_argument("--no-privacy", action="store_true")
    p.add_argument("--no-index", action="store_true", help="跳过 ⑧ 建搜索索引")
    p.add_argument("--top", type=int, default=60)
    p.set_defaults(fn=cmd_all)

    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    try:
        args.fn(args)
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
