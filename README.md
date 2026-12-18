# wxsave

一条命令，把当前登录 wx 的本地沟通上下文交给你的 Agent：联系人、消息、朋友圈、收藏——可读、可分析、可结构化、可检索。**只读、只在本机、不重启微信、不联网、不写入微信。**

> 许可 **CC BY-NC-SA 4.0**：转载必须署名，禁止商用，衍生作品同许可。详见 [LICENSE](LICENSE)。

![产品效果示意](docs/assets/product-hero.png)
<p align="center">产品效果示意图（AI 生成）。下方为真实界面的脱敏截图。</p>

## 品牌与版本

- 当前版本 **v2.1.0** · 许可 **CC BY-NC-SA 4.0** · 仓库 `https://github.com/ikevss/wxsave`
- CLI 与所有产出的 HTML（report / dashboard / privacy）都自动带署名横幅：技能名、版本、仓库、许可、数据仅本机。**请勿删除**。
- 检查版本：`python scripts/wx_reader.py version`；检查 GitHub 最新版：`version --check-update`（显式联网，只查 release，不传用户数据）。
- 仓库地址可用环境变量 `WECHAT_READER_REPO` 覆盖；未配置时 `--check-update` 会提示无法检查。

## 它解决什么

wx 把你的聊天、朋友圈、收藏、文件锁在本地加密库里。这个工具做一件事：**在只读前提下，把它们变成 Agent 可读、可分析、可结构化的文件**——检索、归档、看板、提醒等上层能力，都从这里打底。

数据库里 23,262 条记录，真正的朋友只有 486 人——这个差值，是这个项目的起点。

![从加密库到可读上下文](docs/assets/data-flow.png)
<p align="center">从加密库到可读的上下文文件：效果示意图（AI 生成）。</p>

## 快速开始

```bash
# 微信 4.x 已登录并在运行；Python 3.10+
pip install pycryptodome zstandard

python scripts/wx_reader.py doctor     # 自检：微信版本、支持度、账号
python scripts/wx_reader.py all --days 30 --out ./wechat-contacts
```

`all` 一条命令走完七步：发现账号 → 获取凭据 → 打开本地库+WAL → 导出 → 按会话归档 → 看板 → 隐私扫描。

## 真实界面

| 终端输出 | 产物目录 |
|---|---|
| ![终端](docs/assets/terminal.png) | ![目录](docs/assets/tree.png) |

| 可交互看板 | 隐私扫描报告 |
|---|---|
| ![看板](docs/assets/dashboard.png) | ![隐私](docs/assets/privacy.png) |

以上四张均为**脱敏示例**，不含真实聊天内容。

## 能拿到什么

| 类别 | 内容 |
|---|---|
| 联系人 | 昵称/备注/微信号/类别；真实好友约 486 人（不是全库 2 万+） |
| 聊天 | 时间、会话、发送人、类型、正文（zstd 已解压） |
| 朋友圈 | 按发布者、时间、内容、图片数 |
| 收藏 / 文件 / 搜索 / 好友申请 / 头像更新 | 各自导出 CSV |
| 语音 | 近一月约 100 条可解成 WAV（**不做语音识别**） |
| 图片原图 | `.dat` V2/V0 导出为 jpg/png（账号级凭据从 MMKV 派生） |
| 看板 | 单文件可交互 HTML：会话排行、时间线、搜索 |
| 隐私扫描 | 手机号/邮箱/证件/卡号(Luhn)/密钥词，报告带遮罩 |

完整字段中文对照见 [references/schema_zh.md](references/schema_zh.md)。

## 命令一览

```bash
python scripts/wx_reader.py archive         # 按会话导出 MD+JSON + 索引
python scripts/wx_reader.py dashboard       # 单文件看板
python scripts/wx_reader.py search --query "关键词"   # 归档里秒级检索
python scripts/wx_reader.py archive-status  # 多账号清单 + 新鲜度
python scripts/wx_reader.py privacy-scan    # 隐私扫描报告
python scripts/wx_reader.py media-key       # 派生图片密钥
python scripts/wx_reader.py media-decrypt --limit 30
python scripts/wx_reader.py import-archive --src <归档目录>   # Mac 读 Windows 归档
```

通用参数：`--workdir`（默认 `~/.wxsave`）、`--account`、`--db-storage`、`--out`、`--keys-file`。

## 哪些 Agent 能调用

技能采用标准 `SKILL.md` 格式（name + description + 正文 + scripts/references），可被支持该格式的 Agent 直接读取并调用，包括：

**Claude Code · Codex · Grok · WorkBuddy · Hermes · Antigravity · Cursor · OpenCode**

调用方式：把本仓库作为技能安装到对应 Agent（或直接把 `SKILL.md` 放进其技能目录），然后用自然语言说「读微信」「导出近 30 天聊天记录」「看朋友圈」「生成看板」即可。Agent 会按 SKILL.md 的工作流执行 CLI。

## 平台与版本

- **Windows**：已实测（微信 4.2.0.53，30/30 库、2.2GB、WAL、导出、归档、看板、隐私、图片原图导出通过）。凭据来自只读探测运行中的客户端（`Config.Cipher`），无需管理员、不重启微信。
- **macOS**：路径探测、本地库读取、导出、归档、看板代码兼容；**自动获取凭据未实测** → 用 `--keys-file` 或 `import-archive`。见 [references/platform_mac.md](references/platform_mac.md)。
- 版本：`doctor` 读微信版本给支持度；每库 HMAC 校验，结构一变立即报错。

## 明确做不到

- 不能写微信标签（4.0 自绘界面，无控件可定位）
- 不能语音转文字（只解 WAV；需要时引导下载小 ASR 模型）
- 不能拿支付账单/零钱/银行卡、真实姓名手机号、已删且无缓存消息
- 不能拿单人完整历史朋友圈（只缓存刷到过的）
- 视频原文件未做；`wxgf` 动图只落原样（需 VoipEngine，仅 Windows）

## 隐私与安全

- 全程**只读**，不修改微信原始数据
- 密钥只落本机 `<workdir>/keys.json`
- 归档、看板、隐私报告含真实聊天原文，**只留本机，不要外发或提交 git**
- 本项目对你的数据零网络请求

## 许可

**CC BY-NC-SA 4.0**：转载/分享必须署名原作者与来源；禁止任何商业使用（售卖、SaaS、收费课程/咨询、嵌入商业产品）；衍生作品同许可。详见 [LICENSE](LICENSE)。

`scripts/vendor/` 内第三方工具各自许可见 [scripts/vendor/LICENSES.md](scripts/vendor/LICENSES.md)，不因本项目许可而改变。

## 致谢

- [wcdb-key-tool](https://github.com/TANGandXUE/wcdb-key-tool) (MIT) — 密钥提取
- [silk-v3-decoder](https://github.com/kn007/silk-v3-decoder) — 语音解码
- 图片 `.dat` V2 方案参考公开研究（SIWX / pc_wechat_exp / py_wx_key），2026-12-18 本机实测验证
