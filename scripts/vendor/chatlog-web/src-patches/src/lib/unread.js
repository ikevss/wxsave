import { reactive, computed } from 'vue'

// wxsave 新增：网页端未读计数 + 浏览器通知开关（本机 localStorage 持久化）
const KEY_MAP = 'wxsave-unread-v1'
const KEY_NOTIFY = 'wxsave-notify-v1'
const BASE_TITLE = 'wxsave · 我的聊天档案'

function loadMap() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY_MAP) || '{}')
    return v && typeof v === 'object' && !Array.isArray(v) ? v : {}
  } catch (_) {
    return {}
  }
}

function loadNotify() {
  try {
    return localStorage.getItem(KEY_NOTIFY) === '1'
  } catch (_) {
    return false
  }
}

export const unreadState = reactive({ map: loadMap(), notifyEnabled: loadNotify() })

export const totalUnread = computed(() => Object.values(unreadState.map).reduce((a, b) => a + (Number(b) || 0), 0))

function saveMap() {
  try {
    localStorage.setItem(KEY_MAP, JSON.stringify(unreadState.map))
  } catch(_){/* ignore */}
}

export function updateTitle() {
  try {
    const n = totalUnread.value
    document.title = n > 0 ? `(${n > 99 ? '99+' : n}) ${BASE_TITLE}` : BASE_TITLE
  } catch(_){/* ignore */}
}

export function addUnread(chatId, n = 1) {
  if (!chatId) return
  unreadState.map[chatId] = (Number(unreadState.map[chatId]) || 0) + n
  saveMap()
  updateTitle()
}

export function clearUnread(chatId) {
  if (chatId && Object.prototype.hasOwnProperty.call(unreadState.map, chatId)) {
    delete unreadState.map[chatId]
    saveMap()
  }
  updateTitle()
}

export function clearAllUnread() {
  unreadState.map = {}
  saveMap()
  updateTitle()
}

export function setNotifyEnabled(v) {
  unreadState.notifyEnabled = !!v
  try {
    localStorage.setItem(KEY_NOTIFY, v ? '1' : '0')
  } catch(_){/* ignore */}
}
