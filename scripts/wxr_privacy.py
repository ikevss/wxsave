# -*- coding: utf-8 -*-
"""wxr_privacy — 消息隐私扫描（v2.0）

扫描归档里的消息文本，找出可能的手机号、邮箱、证件号、长数字、密钥/验证码类关键词。
输出 privacy_report.json + privacy_report.html。
"""
from __future__ import annotations

import html
import json
import os
import re
import wxr_brand as BR

PATTERNS = {
    "手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "邮箱": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "身份证号": re.compile(r"(?<![0-9A-Za-z])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9A-Za-z])"),
    "长数字(疑似卡号)": re.compile(r"(?<!\d)\d{16,19}(?!\d)"),
    "密钥/验证码类": re.compile(r"(密码|口令|passwd|password|pwd|api[ _-]?key|secret|token|密钥|验证码|校验码)", re.I),
}


def _luhn(s: str) -> bool:
    """银行卡/长数字 Luhn 校验，过滤订单号等噪音。"""
    if not s.isdigit() or not (13 <= len(s) <= 19):
        return False
    total = 0
    for i, ch in enumerate(reversed(s)):
        d = ord(ch) - 48
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _mask(cat: str, s: str) -> str:
    if cat == "手机号" and len(s) == 11:
        return s[:3] + "****" + s[-4:]
    if cat == "邮箱":
        if "@" in s:
            a, b = s.split("@", 1)
            return (a[:2] + "***@" + b)
    if cat == "身份证号" and len(s) >= 15:
        return s[:4] + "********" + s[-4:]
    if cat == "长数字(疑似卡号)" and len(s) >= 12:
        return s[:4] + "****" + s[-4:]
    return s[:80]


def _snippet(text: str, m, cat: str) -> str:
    s = m.group(0)
    if cat == "密钥/验证码类":
        a = max(0, m.start() - 16)
        b = min(len(text), m.end() + 24)
        win = text[a:b].replace("\n", " ")
        # 关键词后面的连续长串可能是密码/令牌本体，打码后再展示
        tail = text[m.end():b].replace("\n", " ")
        tail_masked = re.sub(r"\S{6,}", "******", tail)
        win = text[a:m.end()].replace("\n", " ") + tail_masked
        return ("…" + win + "…")[:120]
    masked = _mask(cat, s)
    a = max(0, m.start() - 12)
    ctx = text[a:m.start()].replace("\n", " ")
    return (ctx + masked)[:120]


def scan_archive(archive_dir: str, out_dir: str):
    """扫描 archive/<account>/ 里的会话 JSON。返回统计。"""
    summ_p = os.path.join(archive_dir, "_summary.json")
    summ = json.load(open(summ_p, encoding="utf-8")) if os.path.exists(summ_p) else {"conversations": []}
    counts = {k: 0 for k in PATTERNS}
    samples = {k: [] for k in PATTERNS}
    total_msgs = 0
    for c in summ.get("conversations", []):
        jp = os.path.join(archive_dir, *c["json"].split("/"))
        try:
            doc = json.load(open(jp, encoding="utf-8"))
        except Exception:
            continue
        cname = doc.get("name", c.get("name", ""))
        for m in doc.get("messages", []):
            text = str(m.get("content") or "")
            if not text:
                continue
            total_msgs += 1
            for cat, pat in PATTERNS.items():
                for mm in pat.finditer(text):
                    val = mm.group(0)
                    # 降噪：长数字要过 Luhn；密钥词附近 30 字内要有数字（否则只是普通词）
                    if cat == "长数字(疑似卡号)" and not _luhn(val):
                        continue
                    if cat == "密钥/验证码类" and not re.search(r"\d", text[mm.end():mm.end() + 30]):
                        continue
                    counts[cat] += 1
                    if len(samples[cat]) < 20:
                        samples[cat].append({
                            "conversation": cname,
                            "time": str(m.get("timestamp", ""))[:16].replace("T", " "),
                            "snippet": _snippet(text, mm, cat),
                        })
                    # 每类每条消息只记一次，避免刷屏
                    break
    res = {"generated_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
           "archive": os.path.abspath(archive_dir), "scanned_messages": total_msgs,
           "counts": counts, "samples": samples}
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "privacy_report.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)

    cards = "".join(
        f'<div class="card"><div class="num">{counts[k]:,}</div><div class="lbl">{k}</div></div>'
        for k in PATTERNS)
    secs = ""
    for k in PATTERNS:
        rows = samples[k]
        if not rows:
            secs += f'<h3>{k}（0）</h3><div class="note">无命中</div>'
            continue
        tr = "".join(
            f"<tr><td>{html.escape(r['time'])}</td><td>{html.escape(r['conversation'])}</td><td>{html.escape(r['snippet'])}</td></tr>"
            for r in rows)
        secs += (f'<h3>{k}（{counts[k]:,}，示例 {len(rows)} 条）</h3>'
                 f'<table><tr><th style="width:140px">时间</th><th style="width:180px">会话</th><th>片段（已遮罩）</th></tr>{tr}</table>')

    brand = BR.banner()
    doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>微信隐私扫描报告</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#fff;color:#1f2937;font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.7}}
.wrap{{max-width:1000px;margin:0 auto;padding:32px 22px 70px}}h1{{font-size:23px;margin:0 0 4px}}.sub{{color:#6b7280;font-size:12px;margin-bottom:18px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:14px 0}}
.card{{border:1px solid #e5e7eb;border-radius:8px;padding:11px 13px;background:#fafafa}}.card .num{{font-size:20px;font-weight:650}}.card .lbl{{font-size:12px;color:#6b7280}}
h3{{font-size:15px;margin:22px 0 8px}}table{{width:100%;border-collapse:collapse;font-size:12px}}th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #eef0f3;vertical-align:top}}
th{{background:#f8fafc}}.note{{color:#6b7280;font-size:12px}}
.warn{{background:#fef2f2;border-left:4px solid #ef4444;padding:10px 14px;border-radius:4px;color:#7f1d1d;font-size:12px;margin:10px 0}}
</style></head><body><div class="wrap">
<h1>微信隐私扫描报告</h1>
<div class="sub">扫描消息 {total_msgs:,} 条 · 生成于 {res['generated_at']}</div>
<div class="warn">报告含真实聊天片段（已做部分遮罩）；只留本机，不要外发或提交到 git。</div>
<div class="cards">{cards}</div>
{secs}
{brand}
</div></body></html>"""
    with open(os.path.join(out_dir, "privacy_report.html"), "w", encoding="utf-8") as fh:
        fh.write(doc)
    return res
