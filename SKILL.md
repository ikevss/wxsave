---
name: wechat-reader
description: 只读读取当前登录微信（4.x）的本地数据——联系人、聊天记录、朋友圈、收藏、文件、图片、语音、搜索、好友申请、头像——并导出 CSV、按会话 MD/JSON 归档、可交互看板、隐私扫描报告与图片原图解密。当用户提到「读微信」「整理微信联系人」「导出聊天记录」「看朋友圈」「查微信收藏/文件」「分析某人朋友圈」「近 N 天微信数据」「聊天看板」时使用；换账号、换设备（Windows/macOS）均可用。
agent_created: true
version: 2.1.0
---

# 微信读取器 wechat-reader（v2.1.0）

## 身份与版权（每次调用都要遵守）

- **名称**：wechat-reader · **版本**：2.1.0
- **许可**：CC BY-NC-SA 4.0（署名 · 禁止商用 · 相同方式共享）
- **仓库**：https://github.com/ikevss/wechat-reader （也可用环境变量 `WECHAT_READER_REPO` 覆盖）
- **署名要求**：
  1. 本技能的所有 CLI 输出均带 `wechat-reader v2.1.0 · CC BY-NC-SA 4.0 · <仓库>` 标识。
  2. 本技能产出的 **report.html / dashboard.html / privacy_report.html** 已在页脚自动写入署名横幅（技能名、版本、仓库、许可、数据仅本机）。**不要删除该横幅**。
  3. 转载本技能、改造衍生版本、或分发其产物时，必须保留上述署名与许可声明。
  4. 禁止任何商业使用（售卖、SaaS、收费课程/咨询、嵌入商业产品）。
- **版本自检**：开始工作前跑 `version` 查看当前版本；用户问「是否最新/要不要升级」时跑 `version --check-update`（显式联网查 GitHub release，不传任何用户数据）。仓库地址仍是占位时如实说明「无法检查」。升级后重新 `doctor` 确认支持度。

## 调用方式

- 用户说「读微信 / 整理联系人 / 导出聊天记录 / 看朋友圈 / 生成看板 / 隐私扫描 / 图片原图」时启用本技能。
- 本技能是标准 `SKILL.md` 格式，可被 Claude Code、Codex、Grok、WorkBuddy、Hermes、Antigravity、Cursor、OpenCode 等支持该格式的 Agent 直接读取调用。
- 执行前先看本文件的「铁律」与「平台/版本」。

一条命令读当前登录的微信 4.x 本地数据：自动发现账号 → 只读扫描运行中的微信进程取密钥 → SQLCipher 4 解密（含 WAL）→ 导出 10 类 CSV + **按会话 MD/JSON 归档** + **可交互看板** + **隐私扫描** → 全程只读，只落本机。

## 何时使用

- 用户说：读取/整理微信联系人；导出近 N 天聊天记录；看朋友圈；按人看朋友圈；查收藏/文件/图片/搜索/好友申请/头像更新；要“看板/整体情况”。
- 需要基于微信数据做分析或隐私排查。
- 换了登录账号、换了设备——自动发现当前账号，不写死 wxid。

## 前置条件

1. **微信 4.x 已登录且保持运行**（密钥从进程内存读，退了拿不到）。
2. Python 3.10+ 及依赖：`python -m pip install pycryptodome zstandard`
3. 本机多个 python 时用**装了依赖**的那个；本机可用：
   `C:\Users\EDY\.workbuddy\binaries\python\envs\default\Scripts\python.exe`
4. 命令里的 `scripts/wx_reader.py` 相对本技能目录（项目 `.workbuddy/skills/wechat-reader/` 或用户级 `~/.workbuddy/skills/wechat-reader/`）。

## 快速开始

```bash
python scripts/wx_reader.py doctor                        # 环境/微信版本/账号 自检
python scripts/wx_reader.py detect                        # 账号 + db_storage 候选
python scripts/wx_reader.py all --days 30 --out <输出目录>  # 一条龙（1–7 步）
```

`all` 默认输出 `./wechat-contacts`，依次：① 发现账号（记录微信版本）② 取密钥 ③ 解密+WAL ④ 导出 CSV ⑤ 按会话归档 ⑥ 看板 ⑦ 隐私扫描。

## 分步命令

| 命令 | 作用 |
|---|---|
| `detect` | 发现 `xwechat_files/*/db_storage` 候选（按最近活跃倒序） |
| `doctor` | 自检：依赖、**微信版本**、账号、vendor 工具 |
| `keys` | 取密钥 → `<workdir>/keys.json`（Win: Config.Cipher；Mac: Mach 扫描；失败提示 `--keys-file`） |
| `decrypt` | 解密全部库 → `<workdir>/decrypted`（含 WAL 回放） |
| `export` | 10 类 CSV + summary.json + report.html（`--days` / `--since` / `--until`，默认 30 天） |
| `archive` | **按会话 MD+JSON 归档** + `_summary/_classification/_account_info.json` |
| `dashboard` | **单文件可交互看板** `dashboard.html`（会话排行/时间线/搜索） |
| `privacy-scan` | **隐私扫描** `privacy_report.html/json`（手机号/邮箱/证件/卡号 Luhn/密钥词） |
| `import-archive` | 导入别处导出的归档（Mac 读 Windows 归档） |
| `voice-wav` | 最近 N 条语音解成 WAV（仅解码，不识字） |
| `media-key` | 从 MMKV 派生图片密钥（md5(code+wxid)[:16] ASCII + xor=code&0xFF）→ `media_key.json` |
| `media-decrypt` | 解密最近 N 张 `.dat` 原图（V2/V0 → jpg/png/gif/webp；wxgf 原样落盘） |
| `search` | 归档里搜消息/发送人/会话名（`--query`，`--limit`） |
| `archive-status` | 多账号归档清单 + 新鲜度（新鲜/稍旧/过期） |
| `all` | 一条龙；可选 `--no-archive` / `--no-dashboard` / `--no-privacy` / `--top N` |

通用参数：`--workdir`（默认 `~/.wechat-reader`）、`--account`、`--db-storage`、`--out`、`--keys-file <外部密钥>`（跳过自动提取，Mac 扫不到时的兜底）。

## 标准工作流

1. `doctor` → 看依赖、微信版本、支持度、账号
2. `detect` → 有多个账号时确认（默认取最近活跃；`--account` 指定）
3. `all --days N --out <dir>`（默认 30 天）
4. 读 `<dir>/summary.json` 报数字，**不要贴大段 CSV**；`present_files` 打开 `report.html`、`dashboard.html`
5. 具体问题再从 CSV / 归档 / 看板查

常用对应：

- 联系人 → `contacts.csv`（`是否好友=是` 才是好友）→ 报真实好友 ≈486
- 近一周/近一月聊天 → `--days 7` / `30` → `messages.csv` 或 `archive/<account>/有聊天记录/`
- 某人朋友圈 → `moments.csv` 按发布者筛
- 看整体/翻会话 → `dashboard.html`
- 隐私排查 → `privacy_report.html`；语音 → `voice-wav`

## 输出

- 10 个 CSV：`contacts.csv` / `sessions_active.csv` / `messages.csv` / `moments.csv` / `favorites.csv` / `files.csv` / `voice.csv` / `search.csv` / `friend_requests.csv` / `heads.csv`
- `summary.json`（含 `wechat_version` / `platform` / counts）、`report.html`
- `archive/<account>/有聊天记录/<会话名>_<短id>.md|json` + `_summary.json` + `_classification.json` + `_account_info.json`
- `dashboard.html`、`privacy_report.html / .json`、`media_key.json`、`media_decrypted/`（解出的原图）

## 铁律（必须遵守）

1. **真实好友 ≈ 486**（个人号 且 有私聊会话 或 有备注）。**绝不把 2 万+ 的 contact 总记录说成“好友”**（含 1.9 万群成员）。
2. `flag=3` 的 969 是**公众号**，不是好友。
3. **当前登录账号本人**（`是否本人=是`）——不算好友、关系榜要剔除；以 account_id==username 判定，换账号同样适用。
4. 标签：库里只有 23 个标签名，**无归属分配**；建议标签是推断；**不能自动写微信标签**（4.0 自绘界面），只出清单手动打。
5. 每次用前重新 `all`（或至少 detect）；别拿上次的解密结果当最新（WAL 会回放）。
6. 全程**只读**，不改源库；密钥只在 `<workdir>/keys.json`；不出本机。
7. 数据敏感：归档/看板/隐私报告含真实聊天原文，只留本机、不外发、不进 git。

## 平台 / 版本

- **Windows**：已实测（微信 4.2.0.53；30/30 库、2.2GB、WAL、导出、归档、看板、隐私、语音解码通过）。密钥走 `vendor/wcdb_key_tool_windows.py`（只读扫内存 Config.Cipher，无需管理员、不重启微信）。
- **macOS**：路径探测/解密/导出/归档/看板代码兼容，**未实测**。自动扫 key 走 Mach 内存扫描（需 sudo，可能需关 SIP；4.1+ 可能扫不到）→ 失败用 `--keys-file` 或 `import-archive`。见 `references/platform_mac.md`。
- 版本：`doctor` 探测微信版本并给支持度；`summary.json` 记录版本；每库 HMAC 校验，结构一变立即报错。
- 换账号：`detect` 自动列出；`--account` 指定。

## 做不到的（如实告知）

支付账单/零钱/银行卡；好友真实姓名手机号；已删且无缓存消息；**视频原文件**；单人完整历史朋友圈（刷到才缓存）；**语音转文字**（仅解码 WAV；需要时再引导下载小 ASR 模型）；自动写微信标签。图片原图可解（V2/V0 `.dat`，wxgf 仅落原样）。

## 参考

- `references/lessons.md` — 避坑
- `references/boundaries.md` — 口径 + 边界 + 实测数字
- `references/platform_mac.md` — macOS 说明
- `references/schema_zh.md` — 表/字段中文对照（406 字段）
- `scripts/vendor/LICENSES.md` — 第三方来源与许可
