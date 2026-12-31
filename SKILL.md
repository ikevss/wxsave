---
name: wxsave
description: 只读读取当前登录微信（4.x）的本地数据——联系人、聊天记录、朋友圈、收藏、文件、图片、语音、搜索、好友申请、头像——并导出 CSV、按会话 MD/JSON 归档、可交互看板、本机可视化网站服务（聊天记录/统计分析/关系页，可实时刷新、打开网址直接用）、隐私扫描报告与图片原图导出，还能用 watch 持续盯住新消息、网页总览/统计/关系/聊天记录实时刷新并带未读角标与浏览器通知；用 extract 提取图片文字/语音转文字/文件正文；可选 send 给联系人/群/文件传输助手发文本/图片/文件（auto_confirm=true 时无需 --yes；默认回读校验 verify=true，可用 --dry-run 预演）。当用户提到「读微信」「整理微信联系人」「导出聊天记录」「看朋友圈」「查微信收藏/文件」「分析某人朋友圈」「近 N 天微信数据」「聊天看板」「聊天可视化」「打开网页看聊天」「关系分析」「隐私扫描」「图片原图」「语音转 WAV」「监听新消息/实时收消息」「搜聊天记录/建索引」「看图里的字/语音转文字/文件内容/图片识别」「给某人/某个群发消息/图片/文件/回复」「版本检查/升级」时使用；换账号、换设备（Windows/macOS）均可用。
agent_created: true
version: 2.19.1
---

# wxsave — 读取 wx 本地沟通上下文（v2.19.1）

## 这是什么

一条命令把当前登录的 wx 4.x 本地数据整理成可读文件：自动发现账号 → 获取本地库凭据 → 打开本地库（含 WAL 增量）→ 导出 10 类 CSV + **按会话 MD/JSON 归档** + **可交互看板** + **隐私扫描** + **内容提取（图片 OCR / 语音转文字 / 文件正文）**，还能起一个**本机可视化服务**（打开网址直接翻聊天、看统计与关系，新消息自动进页面）。全程只读，不改动客户端与源库，所有产物只落本机。脚本文件名 `wx_reader.py` 是历史名，即 wxsave CLI，保持不变以兼容旧调用。

## 何时使用

- 用户要读取/整理联系人、导出近 N 天聊天记录、看朋友圈、查收藏/文件/图片/搜索/好友申请/头像更新、要看板或整体情况。
- 用户想「打开一个网址直接看聊天记录/统计/关系」，或要边聊边看新消息进页面 → `serve`。
- 用户要知道「这张图里写的什么」「这条语音说了什么」「这个文件是什么内容」→ `extract` / `content`。
- 用户要做隐私排查、按会话归档、语音导出 WAV、恢复 .dat 原图。
- 换了登录账号或换了设备——自动发现当前账号，不写死 wxid。
- 本文件为标准 `SKILL.md` 格式，支持该格式的 Agent 可读取调用（未逐一实测各平台）。

## 前置条件

1. wx 4.x 已登录且保持运行（凭据从运行中的客户端读取，退了拿不到）。
2. Python 3.10+，依赖：`python -m pip install pycryptodome zstandard`。
   - 可选（内容提取才要）：图片 OCR `pip install rapidocr-onnxruntime`；语音转文字 `pip install sherpa-onnx av` + SenseVoice int8 模型（≈240MB，见下文「看图和听语音」）；文件正文 `pip install pypdf python-docx openpyxl python-pptx xlrd`（缺哪个格式就跳过哪个，标 `error`/`unsupported`）。
3. 本机有多个 Python 时，用**装了上述依赖**的同一个解释器执行所有命令（不要混用解释器）。
4. 命令里的 `scripts/wx_reader.py` 相对本技能目录（项目 `.workbuddy/skills/wxsave/` 或用户级 `~/.workbuddy/skills/wxsave/`）。

## 快速开始

```bash
python scripts/wx_reader.py doctor                        # 环境/wx 版本/账号 自检
python scripts/wx_reader.py detect                        # 账号 + db_storage 候选
python scripts/wx_reader.py all --days 30 --out <输出目录>  # 一条龙（1–7 步）
python scripts/wx_reader.py extract --days 7 --out <输出目录>   # 可选：读懂图里的字 / 语音 / 文件正文
python scripts/wx_reader.py serve --out <输出目录> --open   # 起本机网页服务，打开网址直接看
```

`all` 默认输出 `./wechat-contacts`，依次：① 发现账号（记录 wx 版本）② 获取凭据 ③ 打开本地库+WAL ④ 导出 CSV ⑤ 按会话归档 ⑥ 看板 ⑦ 隐私扫描 ⑧ 建搜索索引（单文件 SQLite + FTS5）。

## 装好后先问用户几件事（只问一次，别自作主张开常驻）

跑完 `doctor`/`all` 后，用选择题问（给默认，别开放式发问）：

1. **要不要起「本地网页」看聊天**——`serve` 起一个只在本机可访问的网址，打开就能翻聊天记录、看统计和关系页，新消息会自动刷进页面？
   - 推荐：用户说「想直接看/可视化/做成网页」时再起（`serve --out <dir> --open`）；只是拿数据就别起，避免多开一个常驻进程
   - 注意：默认绑定 `127.0.0.1`，只有本机能打开；不要主动加 `--host 0.0.0.0`
2. **要不要开「盯新消息」**——挂着一个小命令常驻，新消息到了一条条报给你？
   - 推荐：先不开；用户说「要盯着」「来了叫我」再开
3. **哪些消息要报**（群聊一天几百上千条，默认不全报）：
   - 推荐（默认）：**私聊 + 群里 @ 我**
   - 只私聊（`--only direct`）
   - 只群里 @ 我（`--only mention`）
   - 全部（`--only all`，不推荐）
4. **要不要弹窗提醒**：只打文字，还是弹窗 + 提示音（`--notify`，右下角置顶小窗）？用户说「要有提示/弹出来」就必须带 `--notify`，否则消息只写进 jsonl，用户看不到。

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
| `extract` | **读懂多媒体**：图片 OCR 提文字 / 语音转文字（本地 SenseVoice）/ 文件正文（txt、md、pdf、docx、xlsx、pptx、zip 清单等）→ `index/content.db`；`--days` / `--types` / `--chat` / `--limit` / `--force` |
| `content` | 查已提取的内容：`--chat` / `--kind image,voice,file` / `--query` / `--days` / `--json` |
| `brief` | **给 AI / 语音对话的快查**：最近 N 天联系过谁、每个会话的话题关键词与最后一句（`--days 7 --limit 10 --json`；纯本地查询，秒回） |
| `serve` | **本机可视化服务**：打开网址即可搜聊天、看统计与关系页（`--port` / `--open` / `--no-live` / `--no-auto-extract` / `--auto-types`；默认 127.0.0.1:8765） |
| `privacy-scan` | **隐私扫描** `privacy_report.html/json`（手机号/邮箱/证件/卡号 Luhn/密钥词） |
| `import-archive` | 导入别处导出的归档（Mac 读 Windows 归档） |
| `voice-wav` | 最近 N 条语音解码成 WAV（仅解码，不识字） |
| `media-key` | 从 MMKV 派生图片凭据 → `media_key.json` |
| `media-decrypt` | 恢复最近 N 张 `.dat` 原图（V2/V0 → jpg/png/gif/webp；wxgf 原样落盘） |
| `search` | 归档里搜消息/发送人/会话名（`--query`，`--limit`；可选 `--chat` / `--sender` / `--since` / `--until`；有索引走索引，没索引逐条扫） |
| `index` | 把归档压成**单文件 SQLite + FTS5 索引** `<out>/index/messages.db`（search 秒查；归档更新后重跑即整库重建） |
| `archive-status` | 多账号归档清单 + 新鲜度（新鲜/稍旧/过期） |
| `send` | **发消息/图片/文件**（可选高风险）：给 文件传输助手 / 联系人 / 群 发文本、图片（--image）、文件（--file）；默认回读校验（verify=true），配置 `auto_confirm:true` 后无需 `--yes`；`--dry-run` 预演；依赖 wechatbot-new-debug 的 wechatauto `.venv`（不随包提供）；每次写 `send_log.jsonl` |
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
- `serve` 产物：不生成新文件；实时追新水位在 `<out>/serve_live/`，新消息直接追加进 `index/messages.db`（不改 `archive/` 与 CSV）
- `extract` 产物：`index/content.db`（每条图片/语音/文件的提取文字、状态、元信息，按 `chat_id + local_id` 对应消息）、`content/images/`（解密出的图片）、`content/voices/`（仅在 `--keep-audio` 时保留 WAV）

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

## 看图和听语音（extract / content）

```bash
# 近 7 天的全部（图片 OCR + 语音转文字 + 文件正文），可重复跑：已有结果的跳过，失败/没缓存的自动重试
python scripts/wx_reader.py extract --out <out> --days 7
python scripts/wx_reader.py extract --out <out> --types voice,file --days 30      # 只做语音和文件（很快）
python scripts/wx_reader.py extract --out <out> --types image --days 3 --limit 20 # 先做 20 张图试试
python scripts/wx_reader.py extract --out <out> --chat "某群" --force             # 只重做某个会话
# 查结果（给 Agent 用 --json）
python scripts/wx_reader.py content --out <out> --days 7 --kind voice --limit 20
python scripts/wx_reader.py content --out <out> --query "报价" --json
```

**一次性安装可选依赖（不装也能用其他功能；缺了对应状态会标注，装上后重跑会自动补）**

```bash
pip install rapidocr-onnxruntime                 # 图片 OCR（内置中英模型，无需额外下载）
pip install sherpa-onnx av                       # 语音转文字运行时（av 仅用于旧版 OPUS 语音）
mkdir -p ~/.wxsave/models/sense-voice-int8       # SenseVoice int8 ≈240MB（中文优先、离线、本机跑）
curl -L -o ~/.wxsave/models/sense-voice-int8/model.int8.onnx \
  https://www.modelscope.cn/models/poloniumrock/SenseVoiceSmallOnnx/resolve/master/model.int8.onnx
curl -L -o ~/.wxsave/models/sense-voice-int8/tokens.txt \
  https://www.modelscope.cn/models/poloniumrock/SenseVoiceSmallOnnx/resolve/master/tokens.txt
pip install pypdf python-docx openpyxl python-pptx xlrd   # 文件正文（缺哪个少解析哪种格式）
```

- **网页里怎么看**：跑一次 `extract --days 7`（或更久）补历史，再开 `serve`，聊天记录里语音/文件/图片的提取结果就拼在消息正文后面（完整文字和状态仍在接口的 `extract` 字段 / `content.db`）；关键词搜索同时匹配消息原文与提取文字。`serve` 开着的时候，**新到的消息默认自动提取并刷新页面**（`--no-auto-extract` 可关；旧消息/服务关闭期间的用 `extract` 补）。
- **做了什么**
  - 图片（type 3）：用 `hardlink.db` 的 md5 定位本地 `.dat` → `wxr_media` 解密（V2/V0）→ 本地 RapidOCR 提文字；原图没缓存时退回缩略图 `_t.dat`；与本机已有原图按「缩略图宽高比例 + 时间」配对，避免同秒多图配错。
  - 语音（type 34）：从 `media_*.db` 的 `VoiceInfo` 取语音（SILK_V3 用 vendor 解码器；新版 `#!OPUS_RAW_V1` 用 PyAV 解）→ 转 16k → 本地 SenseVoice 转文字（中文、可中英混）。
  - 文件（type 49 且 appmsg type=6）：按文件名去 `msg/file/YYYY-MM/` 找本机文件 → 提正文：txt/md/csv/json/html/代码等文本；pdf（pypdf，前 30 页）；docx；xlsx/xls；pptx；zip（只列文件清单）。
- **写到哪**：`<out>/index/content.db`（`contents` 表：chat_id、local_id、chat_name、sender、ts、kind、status、text、meta、parser）。解密图片在 `<out>/content/images/`。**不改** archive/CSV/微信库。`serve` 的 `/api/v1/chatlog` 每条消息会多一个 `extract` 字段（kind/status/text/meta），没有提取结果就没有该字段。
- **状态码**（`content --status` 可筛；`extract` 会自动重试的部分：`no_local_file` `thumb_only` `no_ocr` `no_asr` 等）
  - `ok`：拿到文字；`no_text` / `no_speech`：确实没文字/静音；`pdf_no_text`：扫描版 PDF 无文字层
  - `thumb_only`：本机只有缩略图（你没点开过原图），文字不可靠已丢弃（原图缓存后重跑会转 `ok`）
  - `no_local_file`：本机没缓存这张图；`file_missing`：本机 `msg/file` 里没这个文件（没下载/被清理）
  - `opus_unsupported` / `no_opus_decoder` / `no_decoder` / `no_asr` / `no_ocr` / `no_media_key` / `decode_error` 等：环境或格式原因，见 `meta.reason`
- **能力边界（如实说）**
  - 图片只做「文字识别（OCR）」，不做画面/物体/表情内容理解；微信默认只自动缓存缩略图（约 180px 宽），多数未点开的图只能标 `thumb_only`，点开过（本机有原图 .dat）才会 `ok` 且质量好；`wxgf` 特殊格式解不了。
  - 语音是离线模型转写，中文效果好但不保证逐字准确（人名、口音、专业词会错）；不处理音乐/环境音；全程不上传。
  - 文件只提文本，不解析图片里的字（扫描 PDF 标 `pdf_no_text`）；老式 `.doc`/`.ppt` 不支持；超大文件/超长内容会截断（`meta.truncated`）。
  - 不进 `messages.csv` / 归档 MD；要给 AI 用就查 `content` 或直接读 `content.db`。

## 给 AI 的快查（brief）

```bash
python scripts/wx_reader.py brief --out <out> --days 7 --limit 10
python scripts/wx_reader.py brief --out <out> --days 7 --limit 10 --json     # 给 Agent / 语音助手用
# 或服务端：GET http://127.0.0.1:8765/api/v1/brief?days=7&limit=10
```

- 一次返回：近 N 天联系过的会话（按最近消息时间倒序，最多 `limit` 个）、每个会话的 `kind`（私聊/群聊）、消息数、最后消息时间、最后一句、本地高频话题词（含已提取的语音/文件/图片文字）、`total_chats`。
- 只查 SQLite + 本地词频，**不调大模型**；本机实测 HTTP 约 0.1–0.2 秒、CLI（含启动）约 0.4 秒，供 AI 再组织语言。
- 回答更细的问题（某人具体说了什么）再按会话查 `/api/v1/chatlog?talker=...&keyword=...` 或 `content --query`；查到的转写/文件正文也能全文命中。
- 如实说明：`topics` 是高频词不是大模型总结，只能当线索；要人话总结由调用它的 AI 完成。

## 发消息 / 图片 / 文件（send，可选高风险，AI 可直接调用）

**默认行为（v2.17.0 起）**
- **默认回读校验**：`verify=true`；发送后由 wxsave 自己只读解密最新消息库 + WAL 回放，确认消息真的落库（不走 wechatauto 自带回读，它在本机微信 4.2 上会误报）。返回 JSON 里看 `verified` / `verify_note`。
- **不用每次加 `--yes`**：`~/.wxsave/send_config.json` 里 `auto_confirm: true` 时，直接调用就发；想每次都确认把 `auto_confirm` 设为 `false`（此时才需 `--yes`）；想先看计划用 `--dry-run`。
- 不想校验：加 `--no-verify`；校验超时（默认 15 秒）只标 `verified=false`，不会把已发出的消息当失败去重发。

```bash
# 直接发送（本机 send_config.json 已开 auto_confirm + verify；不需要 --yes）
python scripts/wx_reader.py send --out <out> --to "文件传输助手" --text "测试" --json
python scripts/wx_reader.py send --out <out> --to "张三" --text "你好" --json
python scripts/wx_reader.py send --out <out> --to 47643631114@chatroom --text "大家好" --json
python scripts/wx_reader.py send --out <out> --to "文件传输助手" --image ./pic.png --json
python scripts/wx_reader.py send --out <out> --to "文件传输助手" --file ./报告.pdf --json

# 只想预演 / 关掉校验
python scripts/wx_reader.py send --out <out> --to "文件传输助手" --text "测试" --dry-run --json
python scripts/wx_reader.py send --out <out> --to "文件传输助手" --text "测试" --no-verify --json

# HTTP（serve 必须加 --enable-send 才开放；auto_confirm=true 时 confirm 可省）
#    POST /api/v1/send   {"to":"文件传输助手","text":"…"}
#    POST /api/v1/send   {"to":"文件传输助手","image":"C:/path/pic.png","confirm":true}
#    POST /api/v1/send   {"to":"文件传输助手","file":"C:/path/报告.pdf","confirm":true}
#    POST /api/v1/send   {"to":"文件传输助手","text":"…","verify":false}   # 跳过回读校验，直接发
```

- **目标**：`文件传输助手`、联系人显示名/备注、群名，或 `wxid_…` / `xxx@chatroom`（用 `contacts.csv` 解析成显示名再定位）；人和群走同一套界面自动化（按会话显示名定位）。
- **首次配置** `~/.wxsave/send_config.json`：
  `{"app_dir": ".../wechatbot-new-debug", "python": ".../.venv/Scripts/python.exe", "verify": true, "auto_confirm": true, "verify_timeout": 15, "targets": ["文件传输助手", "张三"]}`
  也可用环境变量 `WXSAVE_SEND_APP` / `WXSAVE_SEND_PYTHON` / `WXSAVE_SEND_ALLOW`（逗号分隔）。
- **安全闸门**：`targets` 非空即强制白名单；每次真实尝试写 `<workdir>/send_log.jsonl`（kind/目标/状态/verified/文件名/文本 sha256/耗时），不写微信库；`auto_confirm=false` 时必须 `--yes`（HTTP `confirm:true` / Python `yes=True`）。当前本机已设 `auto_confirm=true`。
- **实测（v2.17.0）**：文本直接发送（无 `--yes`、默认校验）约 4.7 秒且 `verified=true`；图片（PNG）约 18.0 秒 `verified=true`；文件（TXT）约 16.8 秒；校验本身只多约 0.5–1 秒（只解密最近改动的消息库）。校验逻辑按类型核对：文本找正文子串、图片找同时间窗图片消息、文件找 appmsg 里的文件名。
- **风险（如实说）**：不是官方接口，模拟界面操作，约占前台 1.5 秒，窗口最小化/锁屏时 UIA 失效；微信 2026-12-03 公告点名自动化脚本/自动回复，有分级处置与封号风险，不承诺不封号。
- **附件限制**：`--image` 支持 png/jpg/jpeg/gif/bmp/webp 且 ≤20MB（其它格式用 `--file`）；`--file` 单文件 ≤200MB；内容只能三选一（text/image/file）；图片/文件发送约 16–18 秒/次，更依赖微信窗口在前台。
- **结果字段**：`ok`（界面已操作发送）、`verified`（回读确认落库）、`verify_note`、`maybe_sent`（界面已操作但未确认：**不要自动重发**）、`status`、`elapsed_ms`。
- **给 Agent 的硬规矩**：用户没有明确说「发给谁、发什么」时不得自行发；发真人/群前先复述目标与内容（用户已明确授权直发时可直接调）；不要循环重试；不确定时用 `--dry-run` 或看 `verified`。

## 可视化服务（serve）

```bash
python scripts/wx_reader.py serve --out <out> --open              # 起服务并打开网址（默认 http://127.0.0.1:8765/）
python scripts/wx_reader.py serve --out <out> --port 8800         # 换端口（被占用会自动顺延）
python scripts/wx_reader.py serve --out <out> --no-live           # 只看已有数据，不追新消息
python scripts/wx_reader.py serve --out <out> --db <messages.db> --dist <界面目录>   # 指定索引/界面
```

- 打开网址就能用：**总览**（消息趋势/类型/最近会话）、**数据分析**（全量统计：每日/时段/类型/高频词）、**关系**（选私聊或群，看事实小结、每日消息量、回复等待、7×24 热力、词云、接话网络、时间线）、**聊天记录**（按会话翻、关键词搜索、时间筛选、分页、导出 CSV；跑过 `extract` 后，语音消息直接显示「转写：…」、文件消息显示「[文件正文·共 N 字] 摘要」、图片显示「[图片文字] …」，搜索也能搜到这些提取文字）、**联系人 / 群聊 / 会话**。
- 数据来源：`<out>/index/messages.db`（缺失/过期会自动先重建）+ `<out>/contacts.csv`；新消息不会改你的 CSV，只进索引库。
- **实时追新**（默认开）：后台复用 `watch` 的只读轮询（`--live-interval` 秒，默认 1），新消息直接进索引库；页面每 2.5 秒问一次服务，有新消息自动刷新，右下角提示「有新消息，已刷新」。需要 `<workdir>/keys.json` 且微信在运行；缺凭据时服务照常起，只是不追新（页面上显示「已连接」而非「已连接 · 实时」）。
- **新消息自动提取**（默认开，和实时追新一起生效）：新到的语音 / 文件 / 图片会自动在后台跑提取（语音转文字、文件正文、图片 OCR），写进 `index/content.db`，随后页面再自动刷新一次，聊天记录里直接出现「转写：…」「[文件正文·…]」「[图片文字]」；实测新图到页面出现约几秒。关闭用 `--no-auto-extract`；只跑部分类型用 `--auto-types voice,file`（可选 `voice,file,image`，默认全做）。语音需要 `<workdir>/keys.json` 中带 `media_0/media_1.db` 凭据（`all/keys` 生成的都有），首次会按需把媒体库解密到 `<out>/serve_live/watch_cache/`；服务没开期间到的新消息不会自动补，手动跑一次 `extract --days 1` 即可补齐。
- 依赖只有 Python 标准库；界面已随技能打包在 `scripts/vendor/chatlog-web/`（Vue 构建产物，4.9MB），**不需要 Node，不联网**。界面改自 chatlog-web（Apache-2.0，署名与源码补丁见该目录 `LICENSE.chatlog-web` / `PATCHES.md` / `src-patches/`）。
- **只绑定 `127.0.0.1`**，只接受本机 Host 头，防止局域网/网页偷读；确实要给别的设备看才用 `--host 0.0.0.0`，并提醒用户这意味着同网段可访问。
- 关系页口径（不评感情分、不做人格诊断，只陈述能核对的事实）：聊天段 = 相邻消息间隔超过 30 分钟切一段；回复等待 = 换人发言且间隔 ≤ 30 分钟，给中位/P90；词云用本地 2–4 字词频（无 jieba）；群接话网络 = 30 分钟内相邻发言人连边；时间线只列有证据的节点（开始、断档 ≥7 天、单周消息量异常、首次提到某词）。群成员数和群主暂未接入（显示为空）。
- 媒体文件（图片/语音/视频/文件）暂未接入界面，点开显示「暂未接入」。
- **网页实时更新（默认开）**：新消息进入索引后，页面 2.5 秒内自动刷新当前聊天记录、会话列表预览/时间/条数、总览/统计/关系页；语音/文件自动提取完成也会再刷新一次显示转写/正文。
- 注意：实时追新要在 `<out>/serve_live/watch_cache/` 下解密消息库（约 1.5GB）；磁盘空间不足会导致解密失败、页面停止更新，`serve` 启动时会检查并警告，报错日志按 30 秒节流不会刷屏卡死；遇到不更新先看磁盘剩余空间。
- 注意：实时追新要在 `<out>/serve_live/watch_cache/` 下解密消息库（约 1.5GB）；磁盘空间不足会导致解密失败、页面停止更新，`serve` 启动时会检查并警告，报错日志按 30 秒节流不会刷屏卡死；遇到不更新先看磁盘剩余空间。
- **未读（v2.19.1）**：左侧导航「聊天记录」显示总未读数；聊天记录页会话列表显示每个会话的未读红点数字；浏览器标签页标题显示 `(N) wxsave · 我的聊天档案`。只统计页面开着时收到、且不是你自己发的、且你当前没在看的会话的新消息；点开/进入该会话自动清零；未读存在浏览器 localStorage（刷新页面保留）。接口 `/api/v1/updates?after=<eid>` 现返回 `events` 与 `last_eid`。
- **浏览器通知（v2.19.1）**：顶栏「开启通知」按钮，首次点击需浏览器允许通知权限；之后新消息会弹系统通知（群聊：`群名 · 发送人`，私聊：联系人；正文取消息摘要，最多 100 字），点击通知跳到对应会话。**仅在网页开着时有效**（含最小化/后台标签）；浏览器/网页完全关闭后收不到，关页面场景用 `watch --notify`（本机弹窗）或把页面常驻后台。自己发的消息、正在看的会话不弹。
- **主题切换（v2.19.1）**：顶栏调色板图标打开主题菜单：浅色 / 深色 / 暖纸 / 夜蓝 四套主题；侧栏底部也有一键循环切换按钮；选择存浏览器 localStorage（`wxsave-theme-v1`），刷新保留。`serve` 无需重启，改完界面后刷新页面即可。
- 默认只读：服务只开 HTTP GET/HEAD；只有显式加 `--enable-send` 才开放 `POST /api/v1/send`（发消息，需 `confirm:true`，默认关闭；其余功能仍不发消息）。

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
8. **署名横幅**：页脚默认保留 `wxr_brand.banner()` 产出的横幅（技能名、版本、仓库、许可、数据仅本机）；用户明确要求去掉时才移除（MIT 许可不强制）。

**验收清单（逐条过）**

- [ ] 离线双击可开，无网络请求（favicon 除外）
- [ ] 数字与 summary.json 一致，抽查 2 个能对上
- [ ] 360px 宽度下不横向溢出（表格区除外）
- [ ] 对比度抽查正文与次要文字均达标
- [ ] 隐私命中全部遮罩
- [ ] 页脚署名横幅默认保留且完整可见（用户要求去掉时除外）

## 铁律（必须遵守）

1. 口径以 `references/boundaries.md` 为准：**全库记录 ≠ 好友**（真实好友 = 个人号且（有私聊会话 或 有备注））；`flag=3` 是公众号；登录账号本人不算好友。
2. 标签只有名字、无归属分配；建议标签是推断；**不能自动写 wx 标签**。
3. 每次用前重新 `all`（或至少 detect）；别拿上次的导出结果当最新。
4. 读取链路全程**只读**、凭据只存 `<workdir>/keys.json`；`send` 是唯一会操作微信界面的可选动作，必须用户明确同意才调用（`auto_confirm=true` 时可直接调，`false` 时加 `--yes`/`confirm:true`），不自动回复；含真实聊天的产物只留本机，不外发、不进 git。

## 做不到的

拿不到：支付/零钱/银行卡、好友真实姓名手机号、已删且无缓存的消息、视频原文件、单人完整历史朋友圈、自动写标签、自动回复/托管（发送需显式调用，不自动）、可视化界面里的媒体文件（暂未接入）、图片画面理解（只做 OCR 提字）、扫描版 PDF/图片里的字（只对聊天图片 OCR）、视频内容理解、绝大多数没点开过的原图（本机只有缩略图，标 `thumb_only`）。完整表与实测数字见 `references/boundaries.md`。图片原图可导出（V2/V0 `.dat`；wxgf 仅落原样）。

## 身份与版权

- **名称**：wxsave · **版本**：2.19.1 · **许可**：MIT（可自由使用、修改、商用、再分发，保留版权声明即可）· **仓库**：https://github.com/ikevss/wxsave （环境变量 `WXSAVE_REPO` 可覆盖）。
- CLI 输出自带版本标识；产出 HTML 页脚默认带署名横幅（可移除，不强制）。署名横幅样式只换皮肤不动内容；HTML 版式不锁定，按「HTML 产出设计要求」验收即可。
- 许可 MIT：无需授权、无需付费，商用与对外托管皆可；分发时保留 `LICENSE` 的版权声明与许可全文即可。
- 版本自检：开始前跑 `version`；用户问「是否最新/要不要升级」时跑 `version --check-update`（显式联网查 GitHub release，不传任何用户数据）。升级后重新 `doctor` 确认支持度。

## 参考

- `references/lessons.md` — 避坑
- `references/boundaries.md` — 口径 + 边界 + 实测数字
- `references/platform_mac.md` — macOS 说明
- `references/schema_zh.md` — 表/字段中文对照（406 字段）
- `scripts/vendor/LICENSES.md` — 第三方来源与许可
