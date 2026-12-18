# macOS 说明（代码兼容路径·未实测）

> Windows 已实测（微信 4.2.0.53）。macOS 的密钥提取机制不同，本技能里的 macOS 路径是**尽力而为**，第一次在 Mac 上请留出验证时间。

## 1. 数据目录（自动探测）
候选路径（`wx_reader.py detect` 会依次 glob）：
- `~/Documents/xwechat_files/*/db_storage`
- `~/Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files/*/db_storage`
- `~/Library/Containers/com.tencent.xinWeChat/Data/Library/Application Support/com.tencent.xinWeChat/*/db_storage`

如果微信把数据放在了别处：`--db-storage "/path/to/xwechat_files/wxid_xxx_xxxx/db_storage"` 手动指定。

## 2. 密钥提取（最关键差异）
macOS 上读另一个进程的内存需要 `task_for_pid` 权限。执行：

```bash
sudo python3 scripts/wx_reader.py keys
```

`wxr_lib.py` 会尝试：
1. `pgrep -x Weixin` 找进程；
2. `task_for_pid` 取 task port；
3. 遍历可读内存区，匹配 `x'<64~96 hex>'` 形式的 raw key / key+salt；
4. 用每个库第 1 页 HMAC-SHA512 验证并匹配。

**可能失败的情况**
- 需要 root（sudo），部分系统还要临时关 SIP（`csrutil disable`，重启生效）才能 task_for_pid；
- **微信 4.1+ 的密钥存储方式变了**（在 Config.Cipher 配置对象里做 XOR 掩码，不再长期以明文 `x'...'` 形态驻留），纯模式扫描可能一个都找不到。
- 如果 `keys` 提不到：改用 `--keys-file` 手填密钥。格式：
  ```json
  {"contact/contact.db": {"enc_key": "<64位hex>"}, "sns/sns.db": "<64位hex>"}
  ```
  或直接给一个 64 位 hex 列表的 JSON 文件（配 `--db-storage` 让程序用 HMAC 匹配到每个库）。
  可以用公开工具（如 wx_key、wcdb-key-tool 的 macOS 版本等）先拿密钥再传进来。

## 3. 其余步骤（与 Windows 一致）
```bash
python3 scripts/wx_reader.py detect
python3 scripts/wx_reader.py all --days 30 --out ./wechat-contacts
```
解密（pycryptodome）与导出逻辑跨平台，理论上与 Windows 完全一致。

## 4. 语音 WAV（可选，仅 Windows 自带解码器）
`vendor/silk_v3_decoder.exe` 是 Windows 可执行文件。macOS 想要 WAV：
- 从 kn007/silk-v3-decoder 源码编译 / brew 装 silk 解码器，或
- 跳过该功能（voice.csv 的元数据导出不受影响）。

## 5. 依赖
```bash
python3 -m pip install pycryptodome zstandard
```
