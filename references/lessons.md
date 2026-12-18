# 避坑清单（来自 2026-12-17/18 实战）

## 环境
1. **Python 解释器不一致**：本机 `pip` 装到 default 环境，但 `python` 指向别处（缺 Crypto）。用带依赖的解释器执行；本机为 `C:\Users\EDY\.workbuddy\binaries\python\envs\default\Scripts\python.exe`。
2. **缺依赖**：`pip install pycryptodome zstandard`（zstandard 用于解压消息内容；没有它 zstd 消息会显示“[zstd 解压失败]”）。`sqlcipher3-binary` 在本机装有 SSL 错误、装不上——不要依赖它。
3. **reg.exe 被安全策略拦截**（部分环境）——不要走注册表取路径，直接扫磁盘 xwechat_files。
4. **全盘 os.walk 很慢**（会超时转后台）——只用候选路径模式（`*/xwechat_files/*/db_storage`）匹配，不要全盘搜索。

## 密钥 / 解密
5. **只读扫描 Weixin.exe 内存 Config.Cipher** 拿密钥：Windows 微信 4.1.10+ 可行（4.2.0.53 实测 30/30 库成功），无需管理员、无需退出微信。
6. **wcdb-key-tool 的 `decrypt` 默认找 `all_keys.json`**——必须显式 `--keys <keys.json>`。
7. **只解主库会漏新数据**：微信把新写入先放 `xxx.db-wal`。WAL 帧头 24 字节 + page_size(4096) 数据；只有帧的 salt1/salt2 与 WAL 头 salt 一致的帧才有效（SQLite 会忽略旧代帧）；同一页取最后一帧，解密页后按页号覆盖到明文库。
8. WAL 头 salt 被重置后（帧都是上一代），回放会是 0 页——这说明最新数据已 checkpoint 进主库，正常。
9. **哈希**：文件名里的 `Msg_<hash>` 中 hash = md5(会话 username) 的 32 位 hex；用 session.db 的 SessionTable usernames 做映射。
10. **消息压缩**：message_content 可能是 zstd（魔数 `28 b5 2f fd`）——先解压再解码。
11. **群消息发送人**：正文形如 `wxid_xxx:\n内容`（或微信号:\n）；prefix 长度 3–40、不含换行/冒号；解析后用联系人显示名。
12. **系统消息**：正文含 `<sysmsg`，取 `<content>...</content>` 即可。
13. **朋友圈时间不在表字段里**：`SnsTimeLine.content` 是 XML，`createTime` 在 `<createTime>...` 里（Unix 秒）；`<contentDesc>` 是文字；`<media` 出现次数可当图片数。
14. **收藏 content** 是 XML；`<title>`/`<desc>` 不一定有，退化为 `<desc>` 或原文前 120 字。
15. **好友申请字段**：`user_name_, timestamp_, content_, is_sender_, remark_, label_ids_, scene_`——漏 `content_` 会列错位（踩过）。
16. **funds 表无时间列**：`transferTable`（3 条）、`redEnvelopeTable`（2 条）只能给全量，不能按时间筛。
17. **语音在 media_0.db 和 media_1.db 两个库**（不是只在一个）——只查 media_0 会误报“近 1 月 0 条”。
18. **语音是 SILK_V3**（头 `\x02#!SILK_V3`）——不是普通音频；用 `vendor/silk_v3_decoder.exe <in> <out.pcm> -Fs_API 24000` 解码后封 24kHz 16bit mono WAV 可播放。仅解码，**不做文字识别**。
19. **朋友圈是“刷到才缓存”**：不是全量；未缓存的人需要先在微信点开其朋友圈加载，再刷新解密。
20. **头像/图片只拿元数据**：原图/视频是 `.dat` 加密（V2 密钥不可得），只有 head_image.db 里的头像 image_buffer 可以直接用。
21. **微信是自绘界面**：无法用 UI 自动化写标签（无控件可定位，盲点十几轮全失败）——**不要承诺自动写标签**，只给建议清单手动打。

## 口径（详见 boundaries.md）
22. 全库 23,262 记录 ≠ 好友。**真实好友约 486**（个人号 且 有私聊会话 或 有备注），不要再把 2 万+ 当好友数。
23. `flag=3` 的 969 是公众号；登录账号本人（昵称）不是好友，按 `account_id == username` 判定。
24. 数据实时性：每次用前重跑 `all`（或 detect 看最近活跃时间），不要依赖上一次的解密结果。
25. 运行 `all` 前确认微信在运行（进程名 Weixin.exe；旧版是 WeChat.exe）。


## 图片原图（.dat）解密（2026-12-18 实测）
26. V2 `.dat` 头 15 字节：`07 08 56 32 08 07` + u32LE `aes_size`(实测0x400) + u32LE `xor_size` + 1B flag；布局 = AES-ECB(15..15+aes) + 16B 分隔 + XOR(尾) → 总长 `15+aes_size+16+xor_size`（实测吻合）。
27. 图片密钥（账号级，1 账号 1 把）：code 取 `%APPDATA%/Tencent/xwechat/{net,ilink}/kvcomm/key_<code>_*.statistic` 文件名；`aes_key=md5(code+wxid去后缀)[:16].encode('ascii')`；`xor_key=code & 0xFF`；本机 code=1741046803, xor=19。
28. wxid 要去 `_<hash>` 后缀（`wxid_demo123_da88`→`wxid_demo123`）；不带后缀的单账号 wxid 不变。
29. V0 老图 = 整文件单字节 XOR（0x13/自动探测），可用图像签名反推 key；V1 固定 key 未验证，跳过。
30. `wxgf`（微信自研）解出来还是 wxgf，需 `VoipEngine.dll` 转 JPEG（仅 Windows）——v2.1 不做，只落原样。
