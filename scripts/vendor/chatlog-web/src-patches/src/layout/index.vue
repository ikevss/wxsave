<template>
  <div class="app-shell">
    <button class="nav-backdrop" :class="{open:mobileOpen}" aria-label="关闭导航" @click="mobileOpen=false"/>
    <aside class="sidebar" :class="{open:mobileOpen}" :inert="isMobile&&!mobileOpen" aria-label="主导航">
      <button class="btn btn-ghost btn-square mobile-close" aria-label="关闭导航" @click="mobileOpen=false"><UiIcon name="close"/></button>
      <div class="brand"><BrandMark/><div><div class="brand-text">wxsave<span style="font-weight:400">.</span></div><small>CHATS, KEPT LOCALLY.</small></div></div>
      <div class="workspace-badge"><span class="small-square"><UiIcon name="folder" :size="16"/></span><span>本机档案 · 只读</span></div>
      <template v-for="group in navigation" :key="group.label"><div class="nav-label">{{ group.label }}</div><nav class="nav-group"><button v-for="item in group.items" :key="item.path" class="nav-item" :class="{active:route.path===item.path}" :aria-current="route.path===item.path?'page':undefined" @click="go(item.path)"><UiIcon :name="item.icon" :size="17"/><span>{{ item.label }}</span><span v-if="item.path==='/chatlog'&&totalUnread>0" class="nav-unread" :aria-label="'未读 '+totalUnread+' 条'">{{ totalUnread>99?'99+':totalUnread }}</span></button></nav></template>
      <div class="sidebar-footer"><p class="privacy-note"><UiIcon name="shield" :size="12"/> wxsave 本机只读档案<br>数据只存在这台电脑</p><div class="profile"><UiAvatar name="我" small/><div><strong>本机只读模式</strong><small>wxsave serve</small></div><button class="btn btn-ghost btn-square" :aria-label="'切换主题（当前：'+themeLabel+'）'" :title="'主题：'+themeLabel+'（点击换下一个）'" @click="cycleTheme"><UiIcon name="palette" :size="16"/></button></div></div>
    </aside>
    <div class="main-shell" :inert="isMobile&&mobileOpen"><header class="topbar"><button class="btn btn-ghost btn-square mobile-menu-btn" aria-label="打开导航" :aria-expanded="mobileOpen" @click="mobileOpen=true"><UiIcon name="menu"/></button><div class="breadcrumb"><span class="breadcrumb-root">工作空间</span><UiIcon name="chevron" :size="11"/><strong>{{ currentTitle }}</strong></div><div class="topbar-actions"><button class="global-search" @click="openSearch"><UiIcon name="search" :size="16"/><span>搜索聊天内容</span><kbd>⌘ K</kbd></button><button class="btn btn-ghost notify-btn" :class="{on:notifyEnabled}" :aria-pressed="notifyEnabled" :title="notifyTitle" @click="toggleNotify"><UiIcon name="bell" :size="16"/><span class="notify-label">{{ notifyLabel }}</span></button><span class="btn btn-ghost connection-state" style="pointer-events:none"><i class="dot" :class="{offline:!workspace.ready && !demoEnabled}"/>{{ liveLabel }}</span><div class="theme-wrap"><button class="btn btn-ghost btn-square theme-btn" :aria-label="'切换主题（当前：'+themeLabel+'）'" :aria-expanded="themeOpen" :aria-haspopup="menu" :title="'主题：'+themeLabel" @click="themeOpen=!themeOpen"><UiIcon name="palette" :size="17"/></button><div v-if="themeOpen" class="theme-backdrop" @click="themeOpen=false"></div><div v-if="themeOpen" class="theme-menu" role="menu" aria-label="选择主题"><button v-for="t in themes" :key="t.id" class="theme-option" :class="{active:theme===t.id}" role="menuitemradio" :aria-checked="theme===t.id" @click="chooseTheme(t.id)"><span class="theme-swatch" :style="{background:t.swatch}" aria-hidden="true"/><span>{{ t.label }}</span><UiIcon v-if="theme===t.id" name="check" :size="14"/></button></div></div></div></header>
      <div v-if="demoEnabled" class="demo-banner"><UiIcon name="info" :size="12"/>演示模式 · 所有人物、对话和图表均为虚构样本，未连接你的聊天数据。<button @click="exitDemo">退出演示</button></div>
      <main id="main-content" class="page-content"><router-view :key="workspace.revision"/><footer class="page-footer"><span><UiIcon name="shield" :size="11"/>只读档案 · 不会发送消息</span><span>wxsave · 本机只读 · 数据仅存本机</span></footer></main>
    </div>
    <UiDialog v-model="settingsOpen" title="连接你的聊天档案" eyebrow="YOUR DATA, YOUR CONTROL"><p class="scope-note">已有明文数据库？<router-link to="/sources" @click="settingsOpen=false">前往数据来源导入</router-link></p><form id="connection-form" @submit.prevent="saveConnection"><label class="field"><span>chatlog 服务地址</span><input v-model="endpoint" placeholder="http://127.0.0.1:5030" autocomplete="off" spellcheck="false"/><p>留空使用同源代理。连接远程服务时，请仅填写你信任的地址。</p></label><div class="notice"><UiIcon name="shield" :size="17"/><p>HTTP 模式只保存服务地址和外观设置，不缓存聊天正文。本地数据库模式由你确认后单独保存档案。HTTPS 网页连接 HTTP 服务可能被浏览器拦截。</p></div><p v-if="settingsError" class="error-text" role="alert">{{ settingsError }}</p><p v-if="demoEnabled" class="error-text">演示模式不会发送连接测试请求。退出演示后再连接真实数据。</p></form><template #footer><button class="btn" @click="settingsOpen=false">取消</button><button class="btn btn-primary" type="submit" form="connection-form" :disabled="demoEnabled">保存并重新连接</button></template></UiDialog>
    <UiDialog v-model="searchOpen" title="找回一段对话" eyebrow="SEARCH YOUR ARCHIVE"><form id="global-search-form" @submit.prevent="submitSearch"><label class="field"><span>搜索聊天内容</span><input ref="globalInput" v-model="globalKeyword" placeholder="输入你记得的一句话、一个关键词…" autofocus/><p>将跳转到聊天记录，搜索当前数据来源中的聊天内容。</p></label></form><template #footer><button class="btn" @click="searchOpen=false">取消</button><button class="btn btn-primary" type="submit" form="global-search-form" :disabled="!globalKeyword.trim()"><UiIcon name="search" :size="15"/>搜索</button></template></UiDialog>
    <div v-if="workspace.toast" class="toast" role="status" aria-live="polite">{{ workspace.toast }}</div>
  </div>
</template>
<script>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import UiIcon from '@/components/ui/UiIcon.vue'
import BrandMark from '@/components/ui/BrandMark.vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { workspace, resetWorkspace, loadWorkspace, notify } from '@/lib/workspace'
import { unreadState, totalUnread, addUnread, updateTitle, setNotifyEnabled } from '@/lib/unread'
import { themes, loadTheme, applyTheme, themeLabel as themeLabelOf, nextTheme } from '@/lib/theme'
import { demoEnabled } from '@/lib/demo'
import { getApiBase, setApiBase } from '@/api'
import { isLocal,selectSource } from '@/data-sources/source'
export default {name:'ArchiveLayout',components:{UiIcon,BrandMark,UiAvatar,UiDialog},setup(){
  const route=useRoute(),router=useRouter(),mobileOpen=ref(false),settingsOpen=ref(false),searchOpen=ref(false),globalKeyword=ref(''),globalInput=ref(null),endpoint=ref(''),settingsError=ref(''),theme=ref(loadTheme()),themeOpen=ref(false),isMobile=ref(window.matchMedia('(max-width:760px)').matches)
  const navigation=[{label:'工作空间',items:[{path:'/dashboard',label:'总览',icon:'grid'},{path:'/analytics',label:'数据分析',icon:'chart'},{path:'/relations',label:'关系',icon:'book'}]},{label:'我的档案',items:[{path:'/chatlog',label:'聊天记录',icon:'chat'},{path:'/contacts',label:'联系人',icon:'user'},{path:'/chatrooms',label:'群聊',icon:'users'},{path:'/sessions',label:'会话',icon:'inbox'}]}]
  const currentTitle=computed(()=>navigation.flatMap(g=>g.items).find(item=>item.path===route.path)?.label || '总览')
  const themeLabel=computed(()=>themeLabelOf(theme.value))
  const connectionLabel=computed(()=>demoEnabled?'演示数据':isLocal.value?'本地档案':workspace.loading?'正在连接':!workspace.ready?'尚未连接':Object.keys(workspace.errors).length===0?'已连接':Object.keys(workspace.errors).length===3?'连接失败':'部分可用')
  const liveOn=ref(false);let liveTimer=null,lastRev=null,lastEid=null,pollBusy=false
  const liveLabel=computed(()=>demoEnabled?'演示数据':workspace.loading&&!workspace.ready?'正在连接':!workspace.ready?'尚未连接':liveOn.value?'已连接 · 实时':'已连接')
  const notifyEnabled=computed(()=>unreadState.notifyEnabled)
  const notifyLabel=computed(()=>notifyEnabled.value?'通知已开':'开启通知')
  const notifyTitle=computed(()=>notifyEnabled.value?'浏览器通知已开启：有新消息时弹系统通知（仅网页开着时生效），点击关闭':'点击开启浏览器系统通知（需要允许通知权限；仅网页开着时有效）')
  const viewedTalkers=computed(()=>{const q=route.query?.talker;if(route.path!=='/chatlog'||!q)return [];return (Array.isArray(q)?q.join(','):String(q)).split(',').map(x=>x.trim()).filter(Boolean)})
  const showNotification=ev=>{if(!notifyEnabled.value||typeof Notification==='undefined'||Notification.permission!=='granted')return;try{const isGroup=ev.kind==='group';const title=isGroup?`${ev.chat_name||ev.chat_id} · ${ev.sender||'有人'}`:(ev.chat_name||ev.sender||'新消息');const body=(ev.text||'').replace(/\s+/g,' ').slice(0,100);const n=new Notification(title,{body,tag:`wxsave-${ev.chat_id}`,icon:'/brand/logo.svg'});n.onclick=()=>{try{window.focus()}catch(_){/* ignore */}try{n.close()}catch(_){/* ignore */}router.push({path:'/chatlog',query:{talker:ev.chat_id}})}}catch(_){/* Browser may block notification display. */}}
  const toggleNotify=async()=>{if(notifyEnabled.value){setNotifyEnabled(false);notify('浏览器通知已关闭');return}if(typeof Notification==='undefined'){notify('当前浏览器不支持系统通知');return}let perm=Notification.permission;if(perm==='default'){try{perm=await Notification.requestPermission()}catch(_){/* ignore */}}if(perm==='granted'){setNotifyEnabled(true);notify('浏览器通知已开启（仅网页开着时生效）');try{new Notification('wxsave 通知已开启',{body:'有新消息时会在这里提醒你；网页关闭后不再弹浏览器通知',icon:'/brand/logo.svg'})}catch(_){/* ignore */}}else{notify(perm==='denied'?'通知权限被拒绝，请在浏览器站点设置里允许':'没有获得通知权限')}}
  const pollUpdates=async()=>{if(pollBusy)return;pollBusy=true;try{const url='/api/v1/updates'+(lastEid!==null?`?after=${lastEid}`:'');const r=await fetch(url,{cache:'no-store'});if(!r.ok)return;const d=await r.json();liveOn.value=!!d.live;if(lastEid===null){lastEid=Number(d.last_eid||0);lastRev=d.rev;return}const incoming=Array.isArray(d.events)?d.events:[];const fresh=[];for(const ev of incoming){const eid=Number(ev.eid||0);if(eid<=lastEid)continue;lastEid=eid;if(!ev.chat_id||ev.is_self)continue;fresh.push(ev)}const viewed=new Set(viewedTalkers.value);for(const ev of fresh){if(viewed.has(ev.chat_id))continue;addUnread(ev.chat_id,1);showNotification(ev)}if(d.rev!==lastRev||fresh.length){lastRev=d.rev;await loadWorkspace(true);window.dispatchEvent(new CustomEvent('wxsave-updated',{detail:d}));if(fresh.length)notify(fresh.length===1?'有新消息，已刷新':`有新消息 ${fresh.length} 条，已刷新`)}}catch(_){/* 服务不支持时静默 */}finally{pollBusy=false}}
  const go=path=>{router.push(path);mobileOpen.value=false}
  const openSettings=()=>{endpoint.value=getApiBase();settingsError.value='';settingsOpen.value=true;mobileOpen.value=false}
  const saveConnection=async()=>{try{setApiBase(endpoint.value);await selectSource('http');resetWorkspace();settingsOpen.value=false;await loadWorkspace();notify(Object.keys(workspace.errors).length?'部分数据未能读取，请查看页面提示。':'服务已连接')}catch(error){settingsError.value=error.message}}
  const chooseTheme=id=>{theme.value=applyTheme(id);themeOpen.value=false}
  const cycleTheme=()=>{theme.value=applyTheme(nextTheme(theme.value))}
  const openSearch=()=>{searchOpen.value=true;nextTick(()=>globalInput.value?.focus())}
  const submitSearch=()=>{const keyword=globalKeyword.value.trim();if(!keyword)return;searchOpen.value=false;go({path:'/chatlog',query:{keyword}})}
  const exitDemo=()=>{if(window.__CHATLOG_PREVIEW__){notify('这是离线演示包。将 src/ 应用到项目后，可连接真实服务。');return}const url=new URL(location.href);url.searchParams.delete('demo');location.assign(url.href)}
  const keyHandler=event=>{if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openSearch()}if(event.key==='Escape'){mobileOpen.value=false;themeOpen.value=false}}
  const viewportChanged=()=>{isMobile.value=window.matchMedia('(max-width:760px)').matches;if(!isMobile.value)mobileOpen.value=false}
  onMounted(()=>{window.addEventListener('resize',viewportChanged);theme.value=applyTheme(loadTheme());document.addEventListener('keydown',keyHandler);updateTitle();loadWorkspace();liveTimer=setInterval(pollUpdates,2500);pollUpdates()})
  onUnmounted(()=>{document.removeEventListener('keydown',keyHandler);window.removeEventListener('resize',viewportChanged);if(liveTimer)clearInterval(liveTimer)})
  return{workspace,isMobile,route,navigation,currentTitle,themeOpen,themes,themeLabel,mobileOpen,settingsOpen,searchOpen,endpoint,settingsError,globalKeyword,globalInput,theme,demoEnabled,connectionLabel,liveLabel,notifyEnabled,notifyLabel,notifyTitle,totalUnread,go,openSettings,saveConnection,chooseTheme,cycleTheme,toggleNotify,openSearch,submitSearch,exitDemo}
}}
</script>

<style>
.nav-unread{margin-left:auto;min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:#dc2626;color:#fff;font-size:11px;line-height:18px;text-align:center;font-weight:600;font-variant-numeric:tabular-nums}
.notify-btn{gap:5px}
.notify-btn.on{color:#047857;border-color:#a7f3d0;background:#ecfdf5}
.notify-btn .notify-label{font-size:12px}
@media(max-width:760px){.notify-btn .notify-label{display:none}}
/* wxsave 主题：暖纸 / 夜蓝（浅色和深色沿用原样式变量） */
html[data-theme="paper"]{color-scheme:light;--bg:#f6f0e4;--surface:#fffaf1;--sidebar:#efe6d5;--soft:#f7f0e4;--ink:#3b3125;--muted:#7c6e5c;--subtle:#8c7d69;--line:#e6dcc9;--accent:#8a5a32;--accent-strong:#6f4524;--accent-soft:#f0e2d2;--purple:#8a7a9c;--orange:#b9793f;--blue:#6f8fa3;--red:#a85b4e;--shadow:0 10px 35px #3b2d1a14}
html[data-theme="indigo"]{color-scheme:dark;--bg:#0f172a;--surface:#172033;--sidebar:#111a2e;--soft:#1c2740;--ink:#e2e8f0;--muted:#9aa8bd;--subtle:#8796ad;--line:#2a3852;--accent:#7aa2f7;--accent-strong:#a9c4ff;--accent-soft:#24365a;--purple:#b7add2;--orange:#e0af68;--blue:#7dcfff;--red:#f7768e;--shadow:0 10px 35px #00000066}
.theme-wrap{position:relative}
.theme-backdrop{position:fixed;inset:0;z-index:40}
.theme-menu{position:absolute;right:0;top:calc(100% + 8px);z-index:41;min-width:150px;background:var(--surface);border:1px solid var(--line);border-radius:10px;box-shadow:var(--shadow);padding:6px;display:flex;flex-direction:column;gap:2px}
.theme-option{display:flex;align-items:center;gap:8px;width:100%;padding:8px 10px;background:transparent;border:0;border-radius:7px;color:var(--ink);font:inherit;font-size:13px;line-height:1.3;cursor:pointer;text-align:left}
.theme-option:hover{background:var(--soft)}
.theme-option.active{background:var(--accent-soft);color:var(--accent-strong);font-weight:600}
.theme-option .ui-icon{margin-left:auto}
.theme-swatch{width:14px;height:14px;border-radius:50%;border:1px solid var(--line);flex:0 0 auto}
</style>
