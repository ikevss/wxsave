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
        f'<button class="tab" data-cat="cat-{i}" type="button">'
        f'<span class="tn">{counts[k]:,}</span><span class="tl">{k}</span></button>'
        for i, k in enumerate(PATTERNS))
    secs = ""
    for i, k in enumerate(PATTERNS):
        rows = samples[k]
        if not rows:
            secs += (f'<section class="cat" id="cat-{i}"><div class="wrap">'
                     f'<h2 class="rise">{k}</h2><p class="zero rise">这一类没有命中，不需要处理。</p></div></section>')
            continue
        tr = "".join(
            f"<tr><td>{html.escape(r['time'])}</td><td>{html.escape(r['conversation'])}</td><td>{html.escape(r['snippet'])}</td></tr>"
            for r in rows)
        secs += (f'<section class="cat alt" id="cat-{i}"><div class="wrap">'
                 f'<h2 class="rise">{k} <span class="cnt">{counts[k]:,}</span></h2>'
                 f'<p class="lede rise">命中 {counts[k]:,} 处，这里列出前 {len(rows)} 条示例（时间倒序）。片段已做遮罩。</p>'
                 f'<table class="rise"><thead><tr><th>时间</th><th>会话</th><th>片段（已遮罩）</th></tr></thead><tbody>{tr}</tbody></table>'
                 f'</div></section>')

    banner = BR.banner()
    doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>隐私扫描报告 · wxsave</title>
<script>document.documentElement.className += " js"</script>
<style>
:root{{--ground:#ffffff;--band:#f1f4f8;--ink:#16212b;--ink2:#47556b;--accent:#2563eb;--accent-d:#1d4ed8;--warnbg:#faeaea;--warnink:#7a1d1d}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--ground);color:var(--ink);font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:16px;line-height:1.6;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 28px}}
.masthead{{background:var(--band);padding:64px 0 56px}}
.meta{{font-size:14px;color:var(--ink2);margin:0 0 14px}}
h1{{font-size:clamp(44px,6.4vw,84px);line-height:1.02;letter-spacing:-0.035em;margin:0 0 18px;font-weight:800}}
.sub{{font-size:16px;color:var(--ink2);margin:0;max-width:60ch}}
.warn{{background:var(--warnbg);color:var(--warnink);padding:16px 20px;margin:26px 0 0;font-size:16px}}
.warn b{{font-weight:750}}
.tabs{{display:flex;gap:10px;flex-wrap:wrap;margin:30px 0 6px}}
.tab{{display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-height:64px;padding:10px 18px;background:#fff;border:0;cursor:pointer;font-family:inherit;text-align:left;transition:transform .15s ease,background .15s ease}}
.tab:hover{{transform:translateY(-2px)}}
.tab[aria-pressed="true"]{{background:var(--ink);color:#fff}}
.tab[aria-pressed="true"] .tl{{color:#c8d3de}}
.tab .tn{{font-size:24px;font-weight:750;letter-spacing:-0.02em;font-variant-numeric:tabular-nums}}
.tab .tl{{font-size:16px;color:var(--ink2)}}
section.cat{{padding:64px 0}}
section.cat.alt{{background:var(--band)}}
h2{{font-size:25px;letter-spacing:-0.02em;margin:0 0 8px;font-weight:750}}
h2 .cnt{{color:var(--ink2);font-weight:600;font-size:19px;margin-left:6px;font-variant-numeric:tabular-nums}}
.lede{{font-size:15px;color:var(--ink2);margin:0 0 26px;max-width:60ch}}
.zero{{font-size:16px;color:var(--ink2)}}
table{{width:100%;border-collapse:collapse;font-size:16px}}
th{{text-align:left;padding:10px 12px;font-size:16px;font-weight:650;color:var(--ink2)}}
td{{padding:11px 12px;vertical-align:top}}
tbody tr{{transition:background .12s ease}}
tbody tr:nth-child(even){{background:var(--band)}}
section.cat.alt tbody tr:nth-child(even){{background:#fff}}
tbody tr:hover{{background:#e6edf5}}
td:nth-child(3){{word-break:break-all}}
.js .rise{{opacity:0;transform:translateY(18px);transition:opacity .55s ease,transform .55s ease}}
.js .rise.in{{opacity:1;transform:none}}
@media(prefers-reduced-motion:reduce){{.js .rise{{opacity:1;transform:none;transition:none}}}}
footer{{padding:30px 0 64px}}
.note{{font-size:16px;color:var(--ink2);margin-top:14px;max-width:60ch}}
@media(max-width:640px){{.masthead{{padding:48px 0 44px}}section.cat{{padding:48px 0}}table{{font-size:15px}}th,td{{padding:8px 8px}}}}
</style></head><body>
<div class="masthead"><div class="wrap">
<h1>隐私扫描报告</h1>
<p class="sub">生成于 {res['generated_at']}。扫描了 {total_msgs:,} 条消息，找出可能敏感的内容：手机号、邮箱、证件号、长数字（疑似卡号）、密码与验证码类关键词。全部结果只存在本机。</p>
<div class="warn"><b>报告含真实聊天片段（已做部分遮罩）。</b>只留本机，不要外发，不要提交到 git 或网盘。</div>
<div class="tabs rise" role="group" aria-label="按类别筛选">{cards}</div>
</div></div>
{secs}
<footer><div class="wrap">
{banner}
<p class="note">遮罩规则：手机号留前3后4，证件号留前4后4，长数字留前4后4，邮箱留前2位。点上方分类卡可只看一类；再点「已按下」的卡恢复全部。</p>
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
  var tabs = document.querySelectorAll('.tab');
  var pressed = null;
  tabs.forEach(function(t){{
    t.addEventListener('click', function(){{
      var id = t.dataset.cat;
      if (pressed === id) {{
        pressed = null;
        tabs.forEach(function(x){{ x.setAttribute('aria-pressed', 'false') }});
        document.querySelectorAll('section.cat').forEach(function(s){{ s.hidden = false }});
      }} else {{
        pressed = id;
        tabs.forEach(function(x){{ x.setAttribute('aria-pressed', String(x === t)) }});
        document.querySelectorAll('section.cat').forEach(function(s){{ s.hidden = (s.id !== id) }});
        document.getElementById(id).scrollIntoView({{behavior: 'smooth', block: 'start'}});
      }}
    }});
  }});
}})();
</script>
</body></html>"""
    with open(os.path.join(out_dir, "privacy_report.html"), "w", encoding="utf-8") as fh:
        fh.write(doc)
    return res
