<template>
  <section class="rel-page">
    <PageHeading eyebrow="RELATIONSHIPS, WITH EVIDENCE" title="关系"
                 description="从两个人的来往，到群里的互相接话。只呈现能核对的事实与变化，不打感情分，不做性格诊断。">
      <div class="rel-picker">
        <select v-model="talker" aria-label="选择一段对话" @change="changeTalker">
          <optgroup v-if="directs.length" label="私聊">
            <option v-for="s in directs" :key="s.id" :value="s.id">{{ s.name }}（{{ s.count }} 条）</option>
          </optgroup>
          <optgroup v-if="rooms.length" label="群聊">
            <option v-for="s in rooms" :key="s.id" :value="s.id">{{ s.name }}（{{ s.count }} 条）</option>
          </optgroup>
        </select>
        <div class="segment-control" aria-label="时间范围">
          <button v-for="r in ranges" :key="r.value" :class="{active:days===r.value}" :aria-pressed="days===r.value" @click="pickDays(r.value)">{{ r.label }}</button>
        </div>
      </div>
    </PageHeading>

    <StatePanel v-if="workspace.loading && !talker" kind="loading" title="正在载入会话列表"/>
    <StatePanel v-else-if="loading" kind="loading" title="正在计算这段关系"/>
    <StatePanel v-else-if="error" kind="error" title="关系暂时算不出来" :description="error" @retry="load(false)"/>
    <StatePanel v-else-if="!talker" title="先选一段对话" description="从右上角选一个私聊或群聊，开始看两个人的来往，或者群里的互动。"/>
    <StatePanel v-else-if="data && data.empty" title="这段时间没有消息" description="换一个更长的时间范围，或者换一段对话。"/>
    <template v-else-if="data">
      <article class="panel rel-summary">
        <div class="panel-body">
          <div class="eyebrow">先看事实</div>
          <p v-for="(line, i) in data.summary" :key="i" class="rel-summary-line">{{ line }}</p>
          <p class="rel-rule">{{ data.meta.note }} 全程只读，数据只留在本机。</p>
        </div>
      </article>

      <div class="stats-grid rel-kpis">
        <div class="stat">
          <div class="stat-top"><span>消息</span><span class="stat-icon"><UiIcon name="chat" :size="16"/></span></div>
          <div class="stat-value">{{ num(data.counts.messages) }}<small>条</small></div>
          <div class="stat-bottom">活跃 {{ data.counts.active_days }} 天 · 参与者 {{ data.counts.participants }} 位</div>
        </div>
        <div class="stat">
          <div class="stat-top"><span>聊天段数</span><span class="stat-icon"><UiIcon name="clock" :size="16"/></span></div>
          <div class="stat-value">{{ num(data.counts.sessions) }}<small>段</small></div>
          <div class="stat-bottom">相邻消息间隔超过 {{ data.meta.session_gap_min }} 分钟算新的一段</div>
        </div>
        <div class="stat">
          <div class="stat-top"><span>最长连续活跃</span><span class="stat-icon"><UiIcon name="calendar" :size="16"/></span></div>
          <div class="stat-value">{{ data.counts.longest_streak }}<small>天</small></div>
          <div class="stat-bottom">每天至少有一条消息的最长连续天数</div>
        </div>
        <div class="stat">
          <div class="stat-top"><span>回复等待中位</span><span class="stat-icon"><UiIcon name="bolt" :size="16"/></span></div>
          <div class="stat-value rel-stat-text">{{ data.reply.count ? data.reply.p50_text : '—' }}</div>
          <div class="stat-bottom">九成在 {{ data.reply.count ? data.reply.p90_text : '—' }} 以内（{{ data.reply.count }} 次换人接话）</div>
        </div>
      </div>

      <div class="rel-grid">
        <article class="panel">
          <div class="panel-head">
            <div><h3>每天的消息量</h3><p class="panel-subtitle">{{ rangeText }} · 按本地日期统计</p></div>
            <span class="pill">{{ data.counts.messages }} 条</span>
          </div>
          <div class="panel-body">
            <svg class="rel-line" :viewBox="`0 0 ${chart.W} ${chart.H}`" role="img" aria-label="每天消息量折线图">
              <g v-for="i in 4" :key="i">
                <line class="chart-grid" :x1="chart.pad" :x2="chart.W - chart.pad" :y1="chart.y(i)" :y2="chart.y(i)"/>
                <text class="chart-label" :x="chart.pad - 8" :y="chart.y(i) + 3" text-anchor="end">{{ chart.ytick(i) }}</text>
              </g>
              <path v-if="chart.area" class="chart-area" :d="chart.area"/>
              <polyline v-if="chart.pts.length" class="chart-line" :points="chart.line" fill="none"/>
              <circle v-for="(p, i) in chart.pts" :key="i" class="chart-dot" :cx="p.x" :cy="p.y" :r="p.v === chart.max ? 4 : 2.5">
                <title>{{ p.d }}：{{ p.v }} 条</title>
              </circle>
              <text v-for="(l, i) in chart.labels" :key="'l' + i" class="chart-label" :x="l.x" :y="chart.H - 4" text-anchor="middle">{{ l.t }}</text>
            </svg>
          </div>
          <div class="panel-foot rel-types">
            <span v-for="t in data.types" :key="t.type">{{ t.label }} {{ num(t.value) }}</span>
          </div>
        </article>

        <article class="panel">
          <div class="panel-head">
            <div><h3>回复等待</h3><p class="panel-subtitle">只统计 {{ data.meta.reply_cap_min }} 分钟内换人接话的间隔</p></div>
          </div>
          <div class="panel-body">
            <div class="reply-pair">
              <div><small>中位</small><strong>{{ data.reply.count ? data.reply.p50_text : '—' }}</strong></div>
              <div><small>九成在</small><strong>{{ data.reply.count ? data.reply.p90_text : '—' }}</strong></div>
            </div>
            <ul v-if="data.reply.by_side.length" class="reply-list">
              <li v-for="r in data.reply.by_side" :key="r.name">
                <span class="rl-name truncate">{{ r.name }}</span>
                <span class="rl-val">中位 {{ r.p50_text }} · 九成 {{ r.p90_text }}</span>
                <small>{{ r.count }} 次</small>
              </li>
            </ul>
            <p v-else class="muted rel-hint">这段时间没有符合口径的换人回复。</p>
          </div>
        </article>
      </div>

      <div class="rel-grid">
        <article class="panel">
          <div class="panel-head">
            <div><h3>一周里的聊天时刻</h3><p class="panel-subtitle">周一至周日 · 24 小时分布</p></div>
          </div>
          <div class="panel-body">
            <div class="rel-heat">
              <template v-for="(row, day) in data.heat" :key="day">
                <span class="heat-label">{{ week[day] }}</span>
                <i v-for="(v, h) in row" :key="h" class="rel-heat-cell"
                   :style="{background: v ? `color-mix(in srgb, var(--accent) ${18 + v / heatMax * 82}%, var(--soft))` : 'var(--soft)'}"
                   :title="`${week[day]} ${h}:00 — ${v} 条`"/>
              </template>
            </div>
            <div class="heat-axis"><span>0</span><span>6</span><span>12</span><span>18</span><span>23</span></div>
          </div>
        </article>

        <article class="panel">
          <div class="panel-head">
            <div><h3>{{ data.talker.kind === 'room' ? '群里谁在说' : '双方发言' }}</h3><p class="panel-subtitle">按消息条数排序</p></div>
          </div>
          <div class="panel-body">
            <div class="rel-members">
              <div v-for="m in data.sides" :key="m.name" class="rel-member">
                <span class="rm-name truncate">{{ m.name }}</span>
                <div class="rm-bar"><i :style="{width: Math.max(2, m.share) + '%'}"/></div>
                <span class="rm-val">{{ num(m.messages) }} 条 · {{ m.share }}%</span>
              </div>
            </div>
          </div>
        </article>
      </div>

      <article class="panel rel-panel">
        <div class="panel-head">
          <div><h3>常出现的词</h3><p class="panel-subtitle">不靠词典：按 2–4 字片段出现次数挖掘，已过滤口头词与占位符；权重是次数</p></div>
        </div>
        <div class="panel-body">
          <template v-if="data.words.total.length">
            <div class="rel-cloud">
              <span v-for="(w, i) in data.words.total" :key="w.name" :style="cloudStyle(w, i, data.words.total)" :title="`${w.name}：${w.value} 次`">{{ w.name }}</span>
            </div>
            <div v-if="data.words.sides.length" class="rel-side-clouds">
              <div v-for="s in data.words.sides" :key="s.name" class="rel-side-cloud">
                <strong>{{ s.name }}<small>{{ num(s.messages) }} 条消息</small></strong>
                <div class="rel-cloud small">
                  <span v-for="(w, i) in s.words" :key="w.name" :style="cloudStyle(w, i, s.words)" :title="`${w.name}：${w.value} 次`">{{ w.name }}</span>
                </div>
              </div>
            </div>
          </template>
          <p v-else class="muted rel-hint">这段对话里没有出现 3 次以上的候选词。</p>
        </div>
      </article>

      <div class="rel-grid">
        <article class="panel">
          <div class="panel-head">
            <div><h3>{{ data.talker.kind === 'room' ? '谁跟谁接话' : '谁先开口' }}</h3><p class="panel-subtitle">{{ data.talker.kind === 'room' ? '相邻两条来自不同的人、间隔不超过 10 分钟，算一次接话' : '每段聊天的第一条消息是谁发的' }}</p></div>
          </div>
          <div class="panel-body">
            <template v-if="data.talker.kind === 'room'">
              <svg v-if="net && net.links.length" class="rel-net" :viewBox="`0 0 ${net.W} ${net.H}`" role="img" aria-label="群成员互相接话的网络图">
                <line v-for="(l, i) in net.links" :key="'e' + i" :x1="l.s.x" :y1="l.s.y" :x2="l.t.x" :y2="l.t.y"
                      :stroke-width="Math.max(1, l.value / net.max * 4)" stroke="var(--accent)"
                      :stroke-opacity="0.15 + l.value / net.max * 0.55">
                  <title>{{ l.source }} → {{ l.target }}：{{ l.value }} 次</title>
                </line>
                <g v-for="n in net.nodes" :key="n.name">
                  <circle :cx="n.x" :cy="n.y" :r="n.r" :fill="n.color" fill-opacity="0.9"/>
                  <text :x="n.x" :y="n.y - n.r - 6" text-anchor="middle" class="net-label">{{ n.name }}</text>
                  <text :x="n.x" :y="n.y + 4" text-anchor="middle" class="net-count">{{ n.value }}</text>
                </g>
              </svg>
              <p v-else class="muted rel-hint">这段时间没有抓到成员之间直接接话。</p>
            </template>
            <template v-else>
              <div class="rel-members">
                <div v-for="m in data.initiation" :key="m.name" class="rel-member">
                  <span class="rm-name truncate">{{ m.name }}</span>
                  <div class="rm-bar"><i :style="{width: Math.max(2, Math.round(m.count * 100 / Math.max(1, data.counts.sessions))) + '%'}"/></div>
                  <span class="rm-val">{{ m.count }} 次先开口</span>
                </div>
              </div>
            </template>
          </div>
        </article>

        <article class="panel">
          <div class="panel-head">
            <div><h3>时间线</h3><p class="panel-subtitle">候选事件：首次出现、长时间空白、消息量突变；都是可核对的事实</p></div>
          </div>
          <div class="panel-body">
            <ol v-if="data.timeline.length" class="rel-tl">
              <li v-for="(e, i) in data.timeline" :key="i" :class="'tl-' + e.kind">
                <div class="tl-date">{{ e.date }}</div>
                <div class="tl-body">
                  <strong>{{ e.title }}</strong>
                  <p>{{ e.detail }}</p>
                  <small v-if="e.evidence">{{ e.evidence }}</small>
                </div>
              </li>
            </ol>
            <p v-else class="muted rel-hint">没有足够数据生成时间线。</p>
          </div>
        </article>
      </div>

      <p class="rel-note">口径：{{ data.meta.note }} 数据来自本机 wxsave 索引，只读；页面不连接外网。</p>
    </template>
  </section>
</template>

<script>
import PageHeading from '@/components/ui/PageHeading.vue'
import StatePanel from '@/components/ui/StatePanel.vue'
import UiIcon from '@/components/ui/UiIcon.vue'
import { workspace, loadWorkspace } from '@/lib/workspace'

const COLORS = ['var(--accent)', 'var(--purple)', 'var(--blue)', 'var(--orange)', 'var(--ink)']

export default {
  name: 'ArchiveRelations',
  components: { PageHeading, StatePanel, UiIcon },
  data() {
    return {
      workspace,
      talker: '',
      days: 0,
      ranges: [{ value: 0, label: '全部' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }],
      week: ['一', '二', '三', '四', '五', '六', '日'],
      data: null,
      loading: false,
      error: '',
      seq: 0,
      liveTimer: null,
    }
  },
  computed: {
    sessions() { return (this.workspace.sessions || []).filter(s => s.count > 0) },
    directs() { return this.sessions.filter(s => s.kind !== 'room') },
    rooms() { return this.sessions.filter(s => s.kind === 'room') },
    rangeText() {
      const r = this.data && this.data.range
      return r ? `${String(r.start).slice(0, 10)} 至 ${String(r.end).slice(0, 10)}` : ''
    },
    heatMax() {
      const h = (this.data && this.data.heat) || []
      let m = 1
      h.forEach(row => row.forEach(v => { if (v > m) m = v }))
      return m
    },
    chart() {
      const d = (this.data && this.data.daily) || []
      const W = 660, H = 190, pad = 36
      const max = Math.max(3, ...d.map(x => x.value))
      const n = d.length
      const xs = i => n > 1 ? pad + i * (W - 2 * pad) / (n - 1) : W / 2
      const ys = v => (H - 28) - (v / max) * (H - 28 - 14)
      const pts = d.map((x, i) => ({ x: +xs(i).toFixed(1), y: +ys(x.value).toFixed(1), v: x.value, d: x.date }))
      const line = pts.map(p => `${p.x},${p.y}`).join(' ')
      let area = ''
      if (pts.length) {
        area = 'M' + pts[0].x + ',' + (H - 28) + ' L' + pts.map(p => p.x + ',' + p.y).join(' L') +
          ' L' + pts[pts.length - 1].x + ',' + (H - 28) + ' Z'
      }
      const labels = []
      const step = Math.max(1, Math.ceil(n / 6))
      d.forEach((x, i) => { if (i === 0 || i === n - 1 || i % step === 0) labels.push({ x: +xs(i).toFixed(1), t: x.label }) })
      return {
        W, H, pad, pts, line, area, max, labels,
        y: i => 14 + (i - 1) * (H - 42) / 3,
        ytick: i => Math.round(max * (4 - i) / 3),
      }
    },
    net() {
      const net = this.data && this.data.network
      if (!net || !net.nodes || !net.nodes.length) return null
      const W = 560, H = 340, cx = W / 2, cy = H / 2, R = Math.min(W, H) / 2 - 50
      const nodes = net.nodes.map((n, i) => {
        const a = -Math.PI / 2 + i * 2 * Math.PI / net.nodes.length
        return {
          ...n, x: +(cx + R * Math.cos(a)).toFixed(1), y: +(cy + R * Math.sin(a)).toFixed(1),
          r: +(11 + Math.sqrt(n.value || 1) * 1.3).toFixed(1), color: COLORS[i % COLORS.length],
        }
      })
      const pos = {}
      nodes.forEach(n => { pos[n.name] = n })
      const links = (net.links || []).filter(l => pos[l.source] && pos[l.target]).map(l => ({ ...l, s: pos[l.source], t: pos[l.target] }))
      const max = Math.max(1, ...links.map(l => l.value))
      return { W, H, nodes, links, max }
    },
  },
  methods: {
    num(n) { return Number(n || 0).toLocaleString('zh-CN') },
    cloudStyle(w, i, list) {
      const max = (list[0] && list[0].value) || 1
      const size = 13 + (w.value / max) * 22
      return { fontSize: size.toFixed(1) + 'px', color: i < 3 ? COLORS[i % COLORS.length] : 'var(--ink)', opacity: 1 - Math.min(0.5, i * 0.025) }
    },
    pickDays(v) { this.days = v; this.load(false) },
    changeTalker() {
      if (this.$route.query.talker !== this.talker) {
        this.$router.replace({ path: '/relations', query: { talker: this.talker } }).catch(() => {})
      }
      this.load(false)
    },
    async load(silent) {
      if (!this.talker) { this.data = null; return }
      const my = ++this.seq
      if (!silent) { this.loading = true; this.error = '' }
      try {
        const r = await fetch(`/api/v1/relations?talker=${encodeURIComponent(this.talker)}&days=${this.days}`, { cache: 'no-store' })
        const d = await r.json()
        if (my !== this.seq) return
        if (!r.ok) throw new Error(d.error || `服务返回 ${r.status}`)
        this.data = d
      } catch (e) {
        if (my === this.seq) { this.error = e.message || String(e); if (!silent) this.data = null }
      } finally {
        if (my === this.seq) this.loading = false
      }
    },
    async init() {
      try { await loadWorkspace() } catch (_) { /* 由页面状态兜底 */ }
      const q = this.$route.query.talker
      const list = this.sessions
      if (q && list.some(s => s.id === q)) this.talker = q
      else if (q) this.talker = q
      else if (list.length) this.talker = list[0].id
      if (this.talker) this.load(false)
    },
    onLive() { if (!document.hidden) this.load(true) },
  },
  watch: {
    '$route.query.talker'(v) { if (v && v !== this.talker) { this.talker = v; this.load(false) } },
  },
  mounted() {
    this.init()
    window.addEventListener('wxsave-updated', this.onLive)
    this.liveTimer = setInterval(() => { if (!document.hidden) this.load(true) }, 20000)
  },
  unmounted() {
    window.removeEventListener('wxsave-updated', this.onLive)
    if (this.liveTimer) clearInterval(this.liveTimer)
  },
}
</script>

<style scoped>
.rel-picker{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.rel-picker select{max-width:300px;min-width:200px}
.rel-summary{margin-bottom:18px}
.rel-summary-line{font-size:14px;line-height:1.9;color:var(--ink)}
.rel-rule{font-size:11px;color:var(--muted);margin-top:10px}
.rel-kpis{margin-bottom:18px}
.rel-stat-text{font-size:23px;letter-spacing:-.4px}
.rel-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(280px,1fr);gap:18px;margin-bottom:18px}
.rel-panel{margin-bottom:18px}
.rel-line{display:block;width:100%;height:auto}
.rel-heat{display:grid;grid-template-columns:22px repeat(24,minmax(0,1fr));gap:3px;align-items:center}
.rel-heat-cell{display:block;aspect-ratio:1;border-radius:3px;min-height:12px}
.heat-label{font-size:10px;color:var(--muted);text-align:center}
.heat-axis{display:flex;justify-content:space-between;margin:8px 0 0 26px;font-size:10px;color:var(--muted)}
.rel-members{display:flex;flex-direction:column;gap:11px}
.rel-member{display:flex;align-items:center;gap:10px;font-size:12px}
.rm-name{width:88px;flex-shrink:0;color:var(--ink)}
.rm-bar{flex:1;height:7px;border-radius:4px;background:var(--soft);overflow:hidden;min-width:40px}
.rm-bar i{display:block;height:100%;border-radius:4px;background:var(--accent)}
.rm-val{width:112px;text-align:right;color:var(--muted);font-size:11px;flex-shrink:0}
.rel-types{gap:14px;flex-wrap:wrap}
.reply-pair{display:flex;gap:26px;margin-bottom:14px}
.reply-pair small{display:block;font-size:10px;color:var(--muted);margin-bottom:4px}
.reply-pair strong{font-size:22px;font-weight:600;letter-spacing:-.5px}
.reply-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.reply-list li{display:flex;align-items:center;gap:8px;font-size:12px;border-top:1px solid var(--line);padding-top:8px}
.reply-list li:first-child{border-top:0;padding-top:0}
.rl-name{flex:1;min-width:0}
.rl-val{color:var(--muted);font-size:11px;white-space:nowrap}
.reply-list small{color:var(--subtle);font-size:10px;white-space:nowrap}
.rel-cloud{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:baseline;justify-content:center;padding:12px 4px 6px;line-height:1.25}
.rel-cloud span{font-weight:500;transition:opacity .15s}
.rel-cloud span:hover{opacity:1 !important}
.rel-cloud.small{justify-content:flex-start;gap:4px 11px;padding:8px 0 0}
.rel-side-clouds{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin-top:14px;border-top:1px solid var(--line);padding-top:14px}
.rel-side-cloud strong{font-size:12px;font-weight:650}
.rel-side-cloud strong small{font-weight:400;color:var(--muted);margin-left:7px;font-size:10px}
.rel-net{display:block;width:100%;max-height:380px;height:auto}
.net-label{fill:var(--ink);font-size:11px;font-family:var(--font)}
.net-count{fill:var(--surface);font-size:10px;font-weight:650;font-family:var(--font)}
.rel-tl{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:0}
.rel-tl li{display:flex;gap:12px;padding:0 0 15px;position:relative}
.rel-tl li:before{content:"";position:absolute;left:4px;top:14px;bottom:0;width:1px;background:var(--line)}
.rel-tl li:last-child:before{display:none}
.tl-date{width:78px;flex-shrink:0;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;padding-top:2px}
.tl-body{padding-left:14px;position:relative;min-width:0}
.tl-body:before{content:"";position:absolute;left:-3px;top:5px;width:9px;height:9px;border-radius:50%;background:var(--accent)}
.tl-gap .tl-body:before{background:var(--orange)}
.tl-spike .tl-body:before{background:var(--purple)}
.tl-drop .tl-body:before{background:var(--blue)}
.tl-body strong{font-size:12px;font-weight:650;display:block}
.tl-body p{font-size:11px;color:var(--muted);margin-top:3px}
.tl-body small{display:inline-block;font-size:10px;color:var(--subtle);margin-top:4px;background:var(--soft);padding:2px 6px;border-radius:4px;max-width:100%;overflow-wrap:anywhere}
.rel-hint{font-size:12px;line-height:1.8}
.rel-note{font-size:11px;color:var(--muted);line-height:1.8;margin-top:4px}
@media (max-width:980px){
  .rel-grid{grid-template-columns:1fr}
  .rel-picker select{max-width:100%;flex:1}
  .rm-name{width:64px}
  .rm-val{width:96px}
}
</style>
