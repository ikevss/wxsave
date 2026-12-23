---
name: wxsave
description: 只读读取当前登录微信（4.x）的本地数据——联系人、聊天记录、朋友圈、收藏、文件、图片、语音、搜索、好友申请、头像——并导出 CSV、按会话 MD/JSON 归档、可交互看板、隐私扫描报告与图片原图导出，还能用 watch 持续盯住新消息。当用户提到「读微信」「整理微信联系人」「导出聊天记录」「看朋友圈」「查微信收藏/文件」「分析某人朋友圈」「近 N 天微信数据」「聊天看板」「隐私扫描」「图片原图」「语音转 WAV」「监听新消息/实时收消息」「搜聊天记录/建索引」「版本检查/升级」时使用；换账号、换设备（Windows/macOS）均可用。
agent_created: true
version: 2.9.0
---

# wxsave — 读取 wx 本地沟通上下文（v2.9.0）

## 这是什么

一条命令把当前登录的 wx 4.x 本地数据整理成可读文件：自动发现账号 → 获取本地库凭据 → 打开本地库（含 WAL 增量）→ 导出 10 类 CSV + **按会话 MD/JSON 归档** + **可交互看板** + **隐私扫描**。全程只读，不改动客户端与源库，所有产物只落本机。脚本文件名 `wx_reader.py` 是历史名，即 wxsave CLI，保持不变以兼容旧调用。

## 何时使用

- 用户要读取/整理联系人、导出近 N 天聊天记录、看朋友圈、查收藏/文件/图片/搜索/好友申请/头像更新、要看板或整体情况。
- 用户要做隐私排查、按会话归档、语音导出 WAV、恢复 .dat 原图。
- 换了登录账号或换了设备——自动发现当前账号，不写死 wxid。
- 本文件为标准 `SKILL.md` 格式，支持该格式的 Agent 可读取调用（未逐一实测各平台）。

## 前置条件

1. wx 4.x 已登录且保持运行（凭据从运行中的客户端读取，退了拿不到）。
2. Python 3.10+，依赖：`python -m pip install pycryptodome zstandard`。
3. 本机有多个 Python 时，用**装了上述依赖**的同一个解释器执行所有命令（不要混用解释器）。
4. 命令里的 `scripts/wx_reader.py` 相对本技能目录（项目 `.workbuddy/skills/wxsave/` 或用户级 `~/.workbuddy/skills/wxsave/`）。

## 快速开始

```bash
python scripts/wx_reader.py doctor                        # 环境/wx 版本/账号 自检
python scripts/wx_reader.py detect                        # 账号 + db_storage 候选
python scripts/wx_reader.py all --days 30 --out <输出目录>  # 一条龙（1–7 步）
```

`all` 默认输出 `./wechat-contacts`，依次：① 发现账号（记录 wx 版本）② 获取凭据 ③ 打开本地库+WAL ④ 导出 CSV ⑤ 按会话归档 ⑥ 看板 ⑦ 隐私扫描 ⑧ 建搜索索引（单文件 SQLite + FTS5）。

## 装好后先问用户两件事（只问一次，别自作主张开常驻）

跑完 `doctor`/`all` 后，用选择题问（给默认，别开放式发问）：

1. **要不要开「盯新消息」**——挂着一个小命令常驻，新消息到了一条条报给你？
   - 推荐：先不开；用户说「要盯着」「来了叫我」再开
2. **哪些消息要报**（群聊一天几百上千条，默认不全报）：
   - 推荐（默认）：**私聊 + 群里 @ 我**
   - 只私聊（`--only direct`）
   - 只群里 @ 我（`--only mention`）
   - 全部（`--only all`，不推荐）
3. **要不要弹窗提醒**：只打文字，还是弹窗 + 提示音（`--notify`，右下角置顶小窗）？用户说「要有提示/弹出来」就必须带 `--notify`，否则消息只写进 jsonl，用户看不到。

把用户选的那条翻译成 `--only ...` 记住；用户没说时用默认 `direct,mention`。选了会写进 `<out>/watch_state.json`，下次不带 `--only` 沿用上次，不用再问。

## 分步命令

| 命令 | 作用 |
|---|---|
| `detect` | 发现 `xwechat_files/*/db_storage` 候选（按最近活跃倒序） |
| `doctor` | 自检：依赖、**wx 版本**、账号、vendor 工具 |
| `keys` | 获取本地库凭据 → `<workdir>/keys.json`（失败时提示 `--keys-file`） |
| `decrypt` | 打开全部本地库 → `<workdir>/decrypted`（含 WAL 增量回放） |
| `export` | 10 类 CSV + summary.json + report.html（`--days` / `--since` / `--until`，默认 30 天） |
| `archive` | **按会话 MD+JSON 归档** + `_summary/_classification/_account_info.json` |
| `dashboard` | **单文件可交互看板** `dashboard.html`（会话排行/时间线/搜索） |
| `privacy-scan` | **隐私扫描** `privacy_report.html/json`（手机号/邮箱/证件/卡号 Luhn/密钥词） |
| `import-archive` | 导入别处导出的归档（Mac 读 Windows 归档） |
| `voice-wav` | 最近 N 条语音解码成 WAV（仅解码，不识字） |
| `media-key` | 从 MMKV 派生图片凭据 → `media_key.json` |
| `media-decrypt` | 恢复最近 N 张 `.dat` 原图（V2/V0 → jpg/png/gif/webp；wxgf 原样落盘） |
| `search` | 归档里搜消息/发送人/会话名（`--query`，`--limit`；可选 `--chat` / `--sender` / `--since` / `--until`；有索引走索引，没索引逐条扫） |
| `index` | 把归档压成**单文件 SQLite + FTS5 索引** `<out>/index/messages.db`（search 秒查；归档更新后重跑即整库重建） |
| `archive-status` | 多账号归档清单 + 新鲜度（新鲜/稍旧/过期） |
| `watch` | **盯新消息**（轮询本地库，只读）：每来一条新消息打一行；常驻用 `--interval 1`，回补用 `--once --since "YYYY-MM-DD HH:MM"`；`--only` 控制报哪些（默认私聊+群里@我） |
| `all` | 一条龙；可选 `--no-archive` / `--no-dashboard` / `--no-privacy` / `--no-index` / `--top N` |
| `version` | 查看版本 / 检查 GitHub 更新（`version --check-update`） |

通用参数：`--workdir`（默认 `~/.wxsave`，可用环境变量 `WXSAVE_WORKDIR` 覆盖）、`--account`、`--db-storage`、`--out`、`--keys-file <外部凭据>`（跳过自动获取，Mac 扫不到时的兜底）。

## 标准工作流

1. `doctor` → 确认依赖、wx 版本、支持度、账号
2. `detect` → 有多个账号时确认（默认取最近活跃；`--account` 指定）
3. `all --days N --out <dir>`（默认 30 天）
4. 读 `<dir>/summary.json` 报数字，**不要贴大段 CSV**；`present_files` 打开 `report.html`、`dashboard.html`
5. 具体问题再从 CSV / 归档 / 看板查

常用对应：

- 联系人 → `contacts.csv`（`是否好友=是` 才是好友）- 近一周/近一月聊天 → `--days 7` / `30` → `messages.csv` 或 `archive/<account>/有聊天记录/`
- 某人朋友圈 → `moments.csv` 按发布者筛
- 看整体/翻会话 → `dashboard.html`
- 隐私排查 → `privacy_report.html`；语音 → `voice-wav`

## 输出

- 10 个 CSV：`contacts.csv` / `sessions_active.csv` / `messages.csv` / `moments.csv` / `favorites.csv` / `files.csv` / `voice.csv` / `search.csv` / `friend_requests.csv` / `heads.csv`
- `summary.json`（含 `wechat_version` / `platform` / counts）、`report.html`
- `archive/<account>/有聊天记录/<会话名>_<短id>.md|json` + `_summary.json` + `_classification.json` + `_account_info.json`
- `index/messages.db`（messages/chats 表 + messages_fts 虚表 + meta；全量分析可直接用 SQL 查它，比逐个读 JSON 快）
- `dashboard.html`、`privacy_report.html / .json`、`media_key.json`、`media_decrypted/`（导出的原图）
- `watch` 产物：`<out>/watch_events.jsonl`（每行一条事件）、`<out>/watch_state.json`（每个会话的已读水位，重启不重复）、`<out>/watch_cache/`（明文缓存）

## 搜索与索引（index / search）

```bash
python scripts/wx_reader.py index                        # 从归档重建 <out>/index/messages.db
python scripts/wx_reader.py search --query "发票" --chat "XD交流群" --since 2026-12-01
```

- `index/messages.db` 是**单文件 SQLite**：`messages`（chat_id/chat/sender/ts/time/type/text）、`chats`（每会话条数与首尾时间）、`messages_fts`（FTS5 trigram 全文索引）、`meta`（built_at / archive_generated_at）。全量统计、排行、按人分析**直接写 SQL 查它**，比逐个读归档 JSON 快得多；不需要向量索引。
- 实测（demo 43,185 条 / 103 会话）：建索引 2.6 秒、19.2 MB；4 字以上中文/英文查询走 trigram **毫秒级**（如 superIR 5ms）；1–2 字（如「报销」「发票」）trigram 用不上，自动退回 LIKE 扫描（结果一致，全量 95 万条时约秒级）。
- `search` 自动选路：索引存在且 `archive_generated_at == 归档 _summary.generated_at` 才用；缺失/过期则退回逐条扫并提示重跑 `index`。`--no-index` 可强制扫描。
- 过滤：`--chat`（会话名或群 id 片段）、`--sender`、`--since` / `--until`（YYYY-MM-DD）。
- 归档更新后整库重建（临时文件 + 原子替换），不用手工删旧库。

## 盯新消息（watch）

```bash
python scripts/wx_reader.py watch --out <out> --interval 1 --notify      # 常驻：只报启动之后的新消息，弹窗+提示音
python scripts/wx_reader.py watch --out <out> --only direct,mention --notify    # 默认：私聊 + 群里 @ 我
python scripts/wx_reader.py watch --out <out> --only mention --notify   # 只报群里 @ 我
python scripts/wx_reader.py watch --out <out> --only all                # 全部（群聊每条都报）
python scripts/wx_reader.py watch --out <out> --once --since "2026-12-21 21:50"   # 回补：把那个时刻之后发生过的消息补出来
python scripts/wx_reader.py watch --out <out> --duration 60 --format text        # 跑 60 秒，纯文本行
```

- `--notify`（Windows）：每条报出的消息在**屏幕右下角弹置顶小窗 + 提示音**（Tk，10 秒自动关、点一下关，连续多条合并成一个窗；不依赖系统通知设置。系统气泡 API 本机实测不显示，仅作 Tk 不可用时的兜底）。**不给 `--notify` 就只有后台文字输出，用户看不到任何提示**——用户要「及时提醒」时一定带上。

- `--only`：`direct`（私聊）/ `mention`（群里 @ 我）/ `all`（全部），可逗号组合；默认 `direct,mention`。没传就沿用上次存在 `watch_state.json` 里的选择。
- 「@ 我」怎么认：消息里出现 `@名字` 且后面跟分隔符，名字取自本人昵称、备注，以及 `contact.db` 里各群 `chat_room.ext_buffer` 中的**群昵称**（同一个人在不同群可能叫不同名字）。
- 事件多带两个字段：`mention_me`（是否 @ 我）、`important`（是否重要：私聊或 @ 我）。过滤发生在输出前，水位照常前进，所以被过滤掉的群聊以后也不会补报。
- 原理：每秒看本地库文件的 mtime/size，有变化才解密；主库变了才全量解密，只有 `-wal` 变了就只回放 WAL 帧；按 `sort_seq` 水位增量取 `WHERE sort_seq > 上次水位`。
- **这不是推送**，也没有 hook/webhook：只是定时读本地库，新消息落库后才看得到（wx 通常延迟几秒到几十秒写库；实测发送→库里落行约 10 秒，watch 在下一轮 1 秒内报出）。
- 只读：不碰界面、不点按钮、不发消息、不写源库。
- 退出不丢水位；重启同一 `--out` 不会把看过的消息再报一遍。
- 只在需要「持续盯着」时开；一次性查历史用 `export`/`archive`，不要拿 watch 当导出工具。
- 识别边界（如实说）：@ 是按名字匹配的。别人用表情/符号拼出的名字、微信没写进内容的引用、改过群昵称但库里未落盘的情况可能漏报；`--only mention` 偶有漏时改用 `--only direct,mention` 或 `all` 复核。

## HTML 产出设计要求（不锁模板）

`report.html` / `dashboard.html` / `privacy_report.html` 的内置版式只是**基线兜底**。Agent 可基于导出的 CSV/JSON 重新设计产出页，按下表自由发挥；满足验收清单即为合格。

**设计要求**

1. **数据唯一来源是导出的 CSV/JSON**——不要重读本机库，不要编造数字。
2. **单文件 HTML**：内联 CSS/JS，无外部依赖（系统字体栈可用），双击即开、离线可用。
3. **主流现代设计**：清晰视觉层级（一屏一个重点）、充足留白、对齐栅格、克制的配色（CSS 变量组织主题色，避免硬编码散落）、语义化标签、深浅色不写死（浅色为主，颜色成对出现）。
4. **响应式**：≥360px 窗口可读，表格在小屏可横向滚动。
5. **可访问性**：正文对比度达到 WCAG AA，焦点可见，交互控件有文字说明。
6. **交互**：看板类页面提供会话排行、按日时间线、全文搜索；表格支持排序或筛选。
7. **隐私**：手机号/邮箱/证件/卡号片段必须遮罩，遮罩规则不得放宽。
8. **署名横幅**：页脚原样保留 `wxr_brand.banner()` 产出的横幅（技能名、版本、仓库、许可、数据仅本机），不得删除或遮挡。

**验收清单（逐条过）**

- [ ] 离线双击可开，无网络请求（favicon 除外）
- [ ] 数字与 summary.json 一致，抽查 2 个能对上
- [ ] 360px 宽度下不横向溢出（表格区除外）
- [ ] 对比度抽查正文与次要文字均达标
- [ ] 隐私命中全部遮罩
- [ ] 页脚署名横幅完整可见

## 铁律（必须遵守）

1. **导出的联系人远多于真实好友**：全库混着群成员、公众号、系统号。真实好友按「个人号 且（有私聊会话 或 有备注）」计算。**绝不把 contact 总记录数说成"好友"**。口径细节见 `references/boundaries.md`。
2. `flag=3` 的记录是**公众号**，不是好友。
3. **当前登录账号本人**（`是否本人=是`）——不算好友、关系榜要剔除；以 account_id==username 判定，换账号同样适用。
4. 标签：库里只有 23 个标签名，**无归属分配**；建议标签是推断；**不能自动写 wx 标签**（自绘界面），只出清单手动打。
5. 每次用前重新 `all`（或至少 detect）；别拿上次的导出结果当最新（WAL 会有增量）。
6. 全程**只读**，不改源库；凭据只在 `<workdir>/keys.json`；不出本机。
7. 数据敏感：归档/看板/隐私报告含真实聊天原文，只留本机、不外发、不进 git。

## 平台 / 版本

- **Windows**：已实测（wx 4.2.0.53；30/30 库、WAL、导出、归档、看板、隐私、语音解码通过）。凭据获取走 `vendor/wcdb_key_tool_windows.py`（只读探测运行中的客户端，无需管理员、不重启客户端）。
- **macOS**：路径探测/导出/归档/看板代码兼容，**未实测**。自动获取凭据走 Mach 探测（需 sudo，可能需关 SIP；4.1+ 可能扫不到）→ 失败用 `--keys-file` 或 `import-archive`。见 `references/platform_mac.md`。
- 版本：`doctor` 探测 wx 版本并给支持度；`summary.json` 记录版本；每库 HMAC 校验，结构一变立即报错。
- 换账号：`detect` 自动列出；`--account` 指定。

## 做不到的（如实告知）

支付账单/零钱/银行卡；好友真实姓名手机号；已删且无缓存消息；**视频原文件**；单人完整历史朋友圈（刷到才缓存）；**语音转文字**（仅解码 WAV；需要时再引导下载小 ASR 模型）；自动写 wx 标签。图片原图可导出（V2/V0 `.dat`，wxgf 仅落原样）。

## 身份与版权

- **名称**：wxsave · **版本**：2.9.0 · **许可**：wxsave License（Apache-2.0 + 附加条款：个人与企业内部使用免费 · 保留署名 · 对外托管/嵌入商业产品需授权）· **仓库**：https://github.com/ikevss/wxsave （环境变量 `WXSAVE_REPO` 可覆盖）。
- CLI 输出自带版本标识；产出 HTML 页脚自动带署名横幅，**不要删除**。署名横幅样式只换皮肤不动内容；HTML 版式不锁定，按「HTML 产出设计要求」验收即可。
- 转载、衍生、分发须保留本协议全文与仓库链接；基于 wxsave 构建的产品或服务须注明来源；对外托管服务或嵌入商业产品需作者授权（个人与企业内部使用无需授权）。
- 版本自检：开始前跑 `version`；用户问「是否最新/要不要升级」时跑 `version --check-update`（显式联网查 GitHub release，不传任何用户数据）。升级后重新 `doctor` 确认支持度。

## 参考

- `references/lessons.md` — 避坑
- `references/boundaries.md` — 口径 + 边界 + 实测数字
- `references/platform_mac.md` — macOS 说明
- `references/schema_zh.md` — 表/字段中文对照（406 字段）
- `scripts/vendor/LICENSES.md` — 第三方来源与许可
