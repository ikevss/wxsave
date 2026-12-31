# wxsave — 微信数据的储存与记忆

微信聊天记录锁在手机里，换机即丢、想找翻不动、AI 助手也读不到。wxsave 做两件事：

- **储存**：一条命令，把联系人、消息、朋友圈、收藏按会话存进你自己的电脑，长期保存、随时回找；
- **记忆**：整理成 AI 助手能读的文件，让 Claude Code、WorkBuddy 等助手带着你的沟通上下文工作——总结、检索、提醒。

**读取全程只读、不上传、不改动你的微信。可选发消息（文本/图片/文件）默认带落库校验；本机配置 auto_confirm 后可免 --yes。**

> 许可 **MIT**：随便用、随便改、商用也行，唯一要求是保留版权声明。详见 [LICENSE](LICENSE)。

![产品效果示意](docs/assets/product-hero.png)
<p align="center">产品效果示意图（AI 生成）。下方为真实界面的脱敏截图。</p>

## 品牌与版本

- 当前版本 **v2.19.0** · 许可 **MIT** · 仓库 `https://github.com/ikevss/wxsave`
- CLI 与所有产出的网页（报告 / 看板 / 隐私报告）默认带署名横幅：技能名、版本、仓库、许可、数据仅本机（默认行为，不强制保留）。
- 检查版本：`python scripts/wx_reader.py version`；检查 GitHub 最新版：`version --check-update`（显式联网，只查 release，不传用户数据）。
- 仓库地址可用环境变量 `WXSAVE_REPO` 覆盖；未配置时 `--check-update` 会提示无法检查。

## 它解决什么

微信把你的聊天、朋友圈、收藏、文件锁在电脑里的加密文件中。这个工具做一件事：**在只读前提下，把它们变成你能直接打开、能搜索、能备份的普通文件**——想整理人脉、回找聊天、给 AI 助手当上下文，都从这里开始。

导出的联系人会比你的通讯录长——里面混着群成员、公众号和系统账号。真正的朋友工具会标好，别把全表当好友数。

![从加密库到可读文件](docs/assets/data-flow.png)
<p align="center">从加密文件到可读的普通文件：效果示意图（AI 生成）。</p>

## 适用场景

| 场景 | 你会得到 |
|---|---|
| 备份与回忆 | 每个会话一份文档，存在自己指定的文件夹，换设备也不丢 |
| 找东西 | 看板里搜一句话就出来，不用在聊天窗口一屏屏往回滚 |
| 打开网址直接看 | 本机起一个网页服务：翻聊天、搜关键词、看统计和关系页，新消息自动刷进页面（只在本机可访问） |
| 隐私自查 | 一键找出聊天里的手机号、卡号、证件号，片段自动打码 |
| 给 AI 助手当上下文 | 让助手读懂你的沟通记录，帮你总结、整理人脉、提醒该回复谁 |

## 对 AI 助手怎么说（提示词直接抄）

装好技能后（见下），用自然语言说：

- 「导出我最近 30 天的聊天记录」
- 「最近谁和我聊得最多？给个排行」
- 「把我和张三的聊天整理成一份文档」
- 「扫扫我的聊天里存没存过银行卡号」
- 「看看我最近的聊天看板」
- 「把聊天记录做成一个本地网页，能搜、能看统计和关系」
- 「有新消息就告诉我，只报私聊和群里 @ 我的」

## 快速开始

第一次用、没有 Python？把本 README 发给你的 AI 助手，让它带你完成下面三步。

```bash
# 前提：微信 4.x 已登录并在运行；Python 3.10+
pip install pycryptodome zstandard

python scripts/wx_reader.py doctor     # 自检：微信版本、支持度、账号
python scripts/wx_reader.py all --days 30 --out ./wechat-contacts
python scripts/wx_reader.py extract --days 7 --out ./wechat-contacts   # 可选：读懂图片文字、语音、文件正文
python scripts/wx_reader.py serve --out ./wechat-contacts --open   # 打开网址直接看（可选）
```

`all` 一条命令走完八步：找到账号 → 接入 → 读取（含最新消息）→ 导出 → 按人归档 → 看板 → 隐私扫描 → 建搜索索引。想看网页版就再跑 `serve`，浏览器会自动打开 `http://127.0.0.1:8765/`（只本机可访问；新消息默认自动进页面，`--no-live` 可关）。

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
| 联系人 | 昵称/备注/微信号/类别；已标好是否好友（全表含群成员，别当好友数） |
| 聊天 | 时间、会话、发送人、类型、正文；链接/文件取标题+摘要，图片/语音/视频/表情/位置转成可读标注 |
| 朋友圈 | 按发布者、时间、内容、图片数 |
| 收藏 / 文件 / 搜索 / 好友申请 / 头像更新 | 各自导出表格 |
| 语音 | 可转成能直接听的音频文件（**不做语音识别**） |
| 图片原图 | 聊天里的加密图片转回 jpg/png 原图 |
| 看板 | 双击就开的网页：会话排行、时间线、搜索 |
| 可视化服务 | 网址直开：聊天记录搜索、数据统计、关系页（回复等待/词云/接话网络/时间线）；新消息自动刷新，有未读角标/标签数字，可开启浏览器系统通知（网页开着时有效）；支持浅色/深色/暖纸/夜蓝四套主题切换；界面随包自带，不需 Node、不联网 |
| 发消息 / 图片 / 文件（可选） | `send` 命令 / `POST /api/v1/send` 给文件传输助手、联系人、群发文本、图片、文件；默认回读校验（verified），`auto_confirm:true` 时免 `--yes`，`--dry-run` 可预演；图片 ≤20MB、文件 ≤200MB；需 wechatbot-new-debug 的 wechatauto 环境（不随包提供），模拟界面操作，有风控风险 |
| 看懂图和语音 | 图片提文字（本地 OCR）、语音转文字（本地 SenseVoice，不上传）、文件正文（pdf/docx/xlsx/pptx/txt 等）；`serve` 运行时新消息自动提取并刷新页面，网页聊天记录里直接显示转写与文件正文摘要，搜索也能搜到；结果给后续 AI 自动回复当上下文 |
| 盯新消息 | 一条命令常驻，新消息来了逐条打出来，可弹窗+提示音提醒（只读轮询，不是推送） |
| 隐私扫描 | 手机号/邮箱/证件/卡号等五类，报告自动打码 |

完整字段中文对照见 [references/schema_zh.md](references/schema_zh.md)。

## 命令一览（想直接跑命令的人看这节；用 AI 助手可跳过）

```bash
python scripts/wx_reader.py archive         # 按会话导出 MD+JSON + 索引
python scripts/wx_reader.py dashboard       # 单文件看板
python scripts/wx_reader.py serve --open    # 本机网页服务（127.0.0.1:8765；--no-live 关闭实时追新/自动提取，--no-auto-extract 只关自动提取）
python scripts/wx_reader.py extract --days 7 --out ./wechat-contacts   # 图片 OCR / 语音转文字 / 文件正文
python scripts/wx_reader.py content --kind voice --limit 20             # 查看已提取的内容（--query 可搜）
python scripts/wx_reader.py brief --days 7 --json                       # 给 AI/语音对话：最近联系过谁、聊了啥（秒回）
python scripts/wx_reader.py send --to "文件传输助手" --text "测试" --json  # 直接发送并默认回读校验（auto_confirm=true 时）
python scripts/wx_reader.py send --to "文件传输助手" --image ./pic.png       # 发图片（也可 --file ./报告.pdf）
python scripts/wx_reader.py send --to "文件传输助手" --text "测试" --dry-run  # 只看计划不发送
python scripts/wx_reader.py send --to "文件传输助手" --text "测试" --no-verify # 跳过回读校验，约 4 秒直接发
python scripts/wx_reader.py send --to "文件传输助手" --text "测试" --no-verify # 跳过回读校验，约 4 秒直接发
python scripts/wx_reader.py index                          # 建单文件 SQLite+FTS5 索引（全量分析直接 SQL 查它）
python scripts/wx_reader.py search --query "关键词"   # 走索引毫秒级检索（--chat/--sender/--since 可过滤）
python scripts/wx_reader.py archive-status  # 多账号清单 + 新鲜度
python scripts/wx_reader.py watch --interval 1 --notify  # 常驻盯新消息：默认只报私聊 + 群里@我，弹窗+提示音
python scripts/wx_reader.py watch --only direct          # 只报私聊（--only mention 只报群里@我，all 全报）
python scripts/wx_reader.py watch --once --since "2026-12-21 21:50"   # 回补某时刻之后的消息
python scripts/wx_reader.py privacy-scan    # 隐私扫描报告
python scripts/wx_reader.py media-key       # 派生图片密钥
python scripts/wx_reader.py media-decrypt --limit 30
python scripts/wx_reader.py import-archive --src <归档目录>   # Mac 读 Windows 归档
```

通用参数：`--workdir`（默认 `~/.wxsave`）、`--account`、`--db-storage`、`--out`、`--keys-file`。

## 哪些 AI 助手能用

技能采用标准 `SKILL.md` 格式，可被支持该格式的 AI 助手直接读取并调用，包括：

**Claude Code · Codex · Grok · WorkBuddy · Hermes · Antigravity · Cursor · OpenCode**

装法：把本仓库下载下来，将 `SKILL.md` 放进助手的技能目录（各助手的说明见其文档），然后用上面「对 AI 助手怎么说」里的提示词即可。助手会自动执行对应的命令。

## 平台与版本

- **Windows**：已实测（微信 4.2.0.53，30/30 个数据库、读取、导出、归档、看板、隐私、图片原图导出全部通过）。接入过程只读探测运行中的微信，无需管理员、不重启微信。
- **Mac**：核心功能代码兼容；**自动接入未实测** → 可用手动方式传入。见 [references/platform_mac.md](references/platform_mac.md)。
- 版本：`doctor` 读微信版本给支持度；每个数据库都做完整性校验，格式一变立即报错。

## 明确做不到

- 不能代你打微信标签（微信界面不开放自动操作，只给建议清单）
- 语音转文字要另装一个本地小模型（SenseVoice int8 ≈240MB，pip install sherpa-onnx av），装好后完全离线、不上传；不再只是转 WAV
- 图片只提图中文字（OCR）；本机默认只缓存缩略图，没点开过的原图识别质量差（标 `thumb_only`）；不做画面理解
- 不能拿支付账单/零钱/银行卡、真实姓名手机号、已删且无缓存消息
- 不能拿单人完整历史朋友圈（手机里只缓存刷到过的部分）
- 视频原文件未做；个别特殊格式动图只保留原样

## 隐私与安全

- 读取链路**只读**，不修改微信原始数据；唯一的可选写操作 `send` 必须显式 `--yes`/`confirm:true`，默认预演不发送，并记录 `send_log.jsonl`
- 接入凭据只存在你自己电脑上，不出本机
- 归档、看板、隐私报告含真实聊天内容，**只留本机，不要外发或提交 git**
- 本项目对你的数据零网络请求；`serve` 只监听 `127.0.0.1`、默认只开只读 GET 接口；只有加 `--enable-send` 才开放 `POST /api/v1/send`，界面不加载任何外部资源

## 许可

**MIT** —— 最宽松的开源许可，可自由使用、复制、修改、合并、发布、分发、再许可和销售：

- **都能用**：个人、企业内部、商业产品、对外托管平台，均无需授权、无需付费
- **唯一要求**：分发时保留 [LICENSE](LICENSE) 中的版权声明与许可全文
- **署名**：产出 HTML 默认带署名横幅（属默认行为，可以移除）；注明来源是礼貌不是义务
- `scripts/vendor/` 内第三方工具各自许可见 [scripts/vendor/LICENSES.md](scripts/vendor/LICENSES.md)，不受本许可影响

## 致谢

- [wcdb-key-tool](https://github.com/TANGandXUE/wcdb-key-tool) (MIT) — 密钥提取
- [silk-v3-decoder](https://github.com/kn007/silk-v3-decoder) — 语音解码
- [chatlog-web](https://github.com/sinyu1012/chatlog-web) (Apache-2.0) — 可视化界面（已改版并入，见 `scripts/vendor/chatlog-web/`）
- 图片 `.dat` V2 方案参考公开研究（SIWX / pc_wechat_exp / py_wx_key），2026-12-18 本机实测验证
