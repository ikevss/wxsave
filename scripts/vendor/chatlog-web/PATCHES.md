# chatlog-web 集成说明（wxsave 修改版）

- 上游：https://github.com/sinyu1012/chatlog-web · Apache-2.0
- 快照：main @ c0201d215823bc49ece1100ef6744d01820e6d9e（2026-10-19）
- 构建：`npm run build`（Node 22；界面默认同源，不需要构建期环境变量；不要在 Git Bash 里传 `VUE_APP_API_BASE_URL=/`，MSYS 会把 `/` 转成 Git 安装路径）→ `dist/` 内容放在本目录根部；上游 `LICENSE` 另存为 `LICENSE.chatlog-web`。
- 本目录是修改后的产物，不是上游原样分发。上游版权归其作者所有；wxsave 的修改同样按 Apache-2.0 提供。

## 改了什么（源码见 `src-patches/`，与上游同名路径）

1. `src/views/Relations.vue`（新增）：关系页 —— 选私聊或群，看事实小结、每日消息量、回复等待、7×24 热力、词云、接话网络、时间线。
2. `src/router/index.js`：加 `/relations` 路由。
3. `src/layout/index.vue`：品牌改为 wxsave；移除「数据来源 / 连接设置 / 媒体库」入口；导航加入「关系」；每 2.5 秒轮询 `/api/v1/updates?after=<eid>`，有新消息时刷新并广播 `wxsave-updated` 事件；新增浏览器通知开关（Notification API，仅网页开着时生效）与导航「聊天记录」未读总数角标；页脚改为 wxsave 署名。
4. `src/api/http.js`：加 `getStats(days)` 调 `/api/v1/stats`；接口基地址默认同源（空字符串），不再回退到 `http://127.0.0.1:5030`。
5. `src/lib/workspace.js`：`loadSample` 优先用服务端全量统计 `/api/v1/stats`（失败才退回原来的 10 会话采样）。
6. `src/lib/useSample.js`、`src/views/ChatLog.vue`：监听 `wxsave-updated`，实时刷新统计与当前会话。
7. `src/views/Analytics.vue`：服务端统计模式下导出走 `/api/v1/chatlog` 范围查询。
8. `vue.config.js`：页面标题改为 `wxsave · 我的聊天档案`。
9. `src/lib/unread.js`（新增）：未读计数（localStorage `wxsave-unread-v1`）、总未读与标签页标题 `(N)`、通知开关持久化（`wxsave-notify-v1`）。
10. `src/lib/theme.js`（新增）：主题切换（浅色 / 深色 / 暖纸 / 夜蓝，localStorage `wxsave-theme-v1`）；`layout/index.vue` 顶栏调色板按钮弹出主题菜单、侧栏按钮循环切换，并在样式里加 `[data-theme=paper]` / `[data-theme=indigo]` 变量。
11. `src/lib/icons.js`：新增 `bell`、`palette` 图标。
12. `src/views/ChatLog.vue`：会话列表显示未读红点数字；打开会话/路由进入时清零；监听 `wxsave-updated` 实时刷新消息。

## 怎么更新

改上游源码 → 把 `src-patches/` 里的修改/新增文件按同名路径覆盖 → `npm ci` → `npm run build` → 用新 `dist/` 覆盖本目录（保留 `LICENSE.chatlog-web`、`PATCHES.md`、`src-patches/`）。
