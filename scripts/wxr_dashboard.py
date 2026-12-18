# -*- coding: utf-8 -*-
"""wxr_dashboard — 单文件可交互看板（v2.0）

输入：archive/<account>/（含 _summary.json 与 有聊天记录/*.json）
输出：一个自包含 HTML（离线、无外部依赖）
"""
from __future__ import annotations

import json
import os
import wxr_brand as BR

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>微信聊天看板</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#1f2937;font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.6}
.layout{display:flex;height:100vh}
.side{width:300px;border-right:1px solid #e5e7eb;display:flex;flex-direction:column;background:#fafafa}
.side h2{font-size:15px;margin:0;padding:14px 14px 6px}
.side .sub{color:#6b7280;font-size:12px;padding:0 14px 8px}
.side input{margin:0 10px 8px;padding:7px 10px;border:1px solid #d1d5db;border-radius:6px;font-size:13px}
.clist{flex:1;overflow:auto}
.c{padding:7px 14px;border-bottom:1px solid #f0f0f0;cursor:pointer;font-size:13px;display:flex;justify-content:space-between;gap:8px}
.c:hover{background:#f3f4f6}.c.on{background:#eff6ff;color:#1d4ed8;font-weight:600}
.c .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.c .cnt{color:#9ca3af;font-size:11px;white-space:nowrap}
.main{flex:1;display:flex;flex-direction:column;min-width:0}
.top{padding:12px 18px;border-bottom:1px solid #e5e7eb;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.top h1{font-size:17px;margin:0}.top .st{color:#6b7280;font-size:12px}
.top input{flex:1;min-width:200px;padding:7px 10px;border:1px solid #d1d5db;border-radius:6px}
.feed{flex:1;overflow:auto;padding:12px 18px 40px}
.day{color:#6b7280;font-size:12px;margin:14px 0 6px;border-bottom:1px dashed #e5e7eb}
.m{padding:4px 0;border-bottom:1px solid #f6f6f6;font-size:13px;word-break:break-word}
.m .t{color:#9ca3af;font-size:11px;margin-right:6px}.m .s{color:#1d4ed8;font-weight:600;margin-right:4px}
.m .ty{color:#6b7280;font-size:11px;margin-right:4px}
.empty{color:#9ca3af;padding:30px;text-align:center}
</style></head><body>
<div class="layout">
 <div class="side">
  <h2>微信聊天看板</h2>
  <div class="sub" id="meta"></div>
  <input id="cq" placeholder="搜会话名...">
  <div class="clist" id="clist"></div>
 </div>
 <div class="main">
  <div class="top"><h1 id="title">全部会话</h1><span class="st" id="st"></span><input id="q" placeholder="搜消息内容..."></div>
  <div class="feed" id="feed"></div>
 </div>
</div>
<script>
const DATA = __DATA__;
const INFO = __INFO__;
let cur = null;
document.getElementById('meta').textContent = INFO.range + ' · ' + INFO.conversations + ' 会话 · ' + INFO.messages + ' 消息';
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function renderList(kw){
  kw=(kw||'').toLowerCase();
  const el=document.getElementById('clist');
  el.innerHTML = DATA.map((c,i)=> c.name.toLowerCase().includes(kw) ? (`<div class="c ${cur===i?'on':''}" data-i="${i}"><span class="nm">${esc(c.name)}</span><span class="cnt">${c.messages.length}</span></div>`) : '').join('');
  el.querySelectorAll('.c').forEach(e=>e.onclick=()=>{cur=+e.dataset.i; renderList(document.getElementById('cq').value); renderFeed();});
}
function renderFeed(){
  const kw=document.getElementById('q').value.trim().toLowerCase();
  const convs = cur===null ? DATA : [DATA[cur]];
  const rows=[];
  convs.forEach((c,ci)=>c.messages.forEach(m=>{
    if(kw && !(m[3]||'').toLowerCase().includes(kw) && !(m[1]||'').toLowerCase().includes(kw)) return;
    rows.push([m[0], m[1], m[2], m[3], cur===null?c.name:'']);
  }));
  rows.sort((a,b)=>a[0]<b[0]?-1:1);
  document.getElementById('title').textContent = cur===null ? '全部会话' : DATA[cur].name;
  document.getElementById('st').textContent = rows.length ? ('命中 ' + rows.length + ' 条') : '';
  let html='', day='';
  for(const r of rows){
    const d=(r[0]||'').slice(0,10);
    if(d!==day){ day=d; html+=`<div class="day">${esc(d)}</div>`; }
    const hm=(r[0]||'').slice(11,16);
    html += `<div class="m"><span class="t">${hm}</span>${r[4]?`<span class="s">[${esc(r[4])}]</span>`:''}${r[1]?`<span class="s">${esc(r[1])}</span>`:''}<span class="ty">${esc(r[2]||'')}</span>${esc(r[3]||'')}</div>`;
  }
  document.getElementById('feed').innerHTML = html || '<div class="empty">没有匹配内容</div>';
}
document.getElementById('cq').oninput=e=>renderList(e.target.value);
document.getElementById('q').oninput=renderFeed;
renderList(''); renderFeed();
</script>__BRAND__</body></html>"""


def _js_payload(obj) -> str:
    """JSON 转 <script> 内嵌安全负载：< 转义防 </script> 截断，行分隔符转义防 JS 断行。"""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (s.replace("<", "\\u003c").replace("\u2028", "\\u2028")
             .replace("\u2029", "\\u2029"))


def build_dashboard(archive_dir: str, out_html: str, top: int = 60):
    """读归档目录 -> 写单文件看板 HTML。返回统计 dict。"""
    with open(os.path.join(archive_dir, "_summary.json"), encoding="utf-8") as fh:
        summ = json.load(fh)
    convs = summ.get("conversations", [])[: max(1, top)]
    out_convs = []
    total = 0
    for c in convs:
        jp = os.path.join(archive_dir, *c["json"].split("/"))
        try:
            doc = json.load(open(jp, encoding="utf-8"))
        except Exception:
            continue
        msgs = [[m.get("timestamp", ""), m.get("sender", ""), m.get("type", ""), m.get("content", "")]
                for m in doc.get("messages", [])]
        total += len(msgs)
        out_convs.append({"name": doc.get("name", c["name"]), "kind": doc.get("kind", c.get("kind", "")),
                          "messages": msgs})
    info = {"range": summ.get("range", {}).get("start", "")[:10] + " ~ " + summ.get("range", {}).get("end", "")[:10],
            "conversations": summ.get("conversation_count", len(out_convs)), "messages": summ.get("total_messages", total)}
    # 分段拼接：用户数据不经过 replace 占位符，避免消息文本撞占位符或 </script> 截断
    head, rest = TEMPLATE.split("__DATA__", 1)
    mid, rest2 = rest.split("__INFO__", 1)
    t1, t2 = rest2.split("__BRAND__", 1)
    html = head + _js_payload(out_convs) + mid + _js_payload(info) + t1 + BR.banner() + t2
    os.makedirs(os.path.dirname(os.path.abspath(out_html)), exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(html)
    return {"html": os.path.abspath(out_html), "conversations": len(out_convs), "messages": total,
            "bytes": os.path.getsize(out_html)}
