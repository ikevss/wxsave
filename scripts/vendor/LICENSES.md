# 第三方工具来源与许可

本技能内置以下开源工具，仅用于读取本机本人微信账号的数据。

1. `wcdb_key_tool_windows.py`
   - 来源：https://github.com/TANGandXUE/wcdb-key-tool
   - 许可：MIT（Copyright 2025 CloudDreamAI / TANGandXUE）
   - 用途：只读探测运行中的客户端获取本地库凭据 + SQLCipher 4 读取实现参考。

2. `silk_v3_decoder.exe`
   - 来源：https://github.com/kn007/silk-v3-decoder （windows/ 目录预编译）
   - 用途：把微信语音 SILK_V3 解码为 PCM；许可与归属见原仓库。

3. `chatlog-web/`（预览构建产物 + 补丁源码）
   - 来源：https://github.com/sinyu1012/chatlog-web （Apache License 2.0，快照 commit c0201d2，2026-10-19）
   - 许可：Apache-2.0，全文见 `chatlog-web/LICENSE.chatlog-web`；本目录为修改后的构建产物，改动清单见 `chatlog-web/PATCHES.md`。
   - 用途：`wx_reader.py serve` 的本机可视化界面（只读浏览 / 统计 / 关系页）。
