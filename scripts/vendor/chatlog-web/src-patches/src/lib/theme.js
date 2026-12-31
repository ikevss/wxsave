// wxsave 新增：网页主题切换（浅色 / 深色 / 暖纸 / 夜蓝），localStorage 持久化
const KEY = 'wxsave-theme-v1'

export const themes = [
  { id: 'light', label: '浅色', swatch: '#f7f8f5' },
  { id: 'dark', label: '深色', swatch: '#202824' },
  { id: 'paper', label: '暖纸', swatch: '#f6f0e4' },
  { id: 'indigo', label: '夜蓝', swatch: '#172033' },
]

const ids = themes.map((t) => t.id)

export function loadTheme() {
  try {
    const old = localStorage.getItem('chatlog-ui-theme')
    const v = localStorage.getItem(KEY) || old
    if (ids.includes(v)) return v
  } catch (_) {
    /* ignore */
  }
  return 'light'
}

export function applyTheme(id) {
  const v = ids.includes(id) ? id : 'light'
  document.documentElement.dataset.theme = v
  try {
    localStorage.setItem(KEY, v)
    localStorage.setItem('chatlog-ui-theme', v === 'light' ? 'light' : 'dark')
  } catch (_) {
    /* ignore */
  }
  return v
}

export function themeLabel(id) {
  return (themes.find((t) => t.id === id) || themes[0]).label
}

export function nextTheme(id) {
  const i = ids.indexOf(id)
  return ids[(i + 1) % ids.length]
}
