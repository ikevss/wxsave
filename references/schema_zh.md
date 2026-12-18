# 微信数据表·字段中文对照（摘要）

来源：微信 4.x 本地库 schema（30 库 / 1841 表 / 406 字段）。
完整版见 `微信数据表字段中文对照_2026-12-18.html`（工作区 wechat-contacts）。

## 主表中文名

| 库 | 表 | 中文含义 |
|---|---|---|
| bizchat/bizchat.db | chat_group | 企业微信群 |
| bizchat/bizchat.db | my_user_info | 我的企微信息 |
| bizchat/bizchat.db | name2id | 用户名映射 |
| bizchat/bizchat.db | user_info | 企业微信联系人 |
| chatbot/chatbot_message.db | chatbot_message | AI 对话消息 |
| chatbot/chatbot_message.db | chatbot_message_v1 | AI 对话消息 v1 |
| chatbot/chatbot_message.db | chatbot_session | AI 对话会话 |
| chatbot/chatbot_message.db | chatbot_sort_info | AI 对话排序 |
| contact/contact.db | biz_info | 公众号/服务号信息 |
| contact/contact.db | chat_room | 群聊基本信息 |
| contact/contact.db | chat_room_info_detail | 群公告/群详情 |
| contact/contact.db | chatroom_member | 群成员关系 |
| contact/contact.db | contact | 联系人/好友（真实好友 486 为主） |
| contact/contact.db | contact_label | 联系人标签（23 个名称） |
| contact/contact.db | encrypt_name2id | 加密用户名映射 |
| contact/contact.db | name2id | 用户名→数字 ID 映射 |
| contact/contact.db | openim_acct_type | 企微账号类型 |
| contact/contact.db | openim_appid | 企微应用 ID |
| contact/contact.db | openim_wording | 企微话术 |
| contact/contact.db | oplog | 操作日志 |
| contact/contact.db | room_verify_application | 入群申请 |
| contact/contact.db | stranger | 陌生人/未加好友 |
| contact/contact.db | stranger_ticket_info | 陌生人票据 |
| contact/contact.db | ticket_info | 票据 |
| contact/contact_fts.db | db_info | 联系人全文检索辅助表 |
| contact/contact_fts.db | name2id | 用户名→数字 ID 映射 |
| contact/contact_fts.db | search_dict_v1 | 联系人全文检索辅助表 |
| emoticon/emoticon.db | kCustomEmoticonOrderTable | 自定义表情排序 |
| emoticon/emoticon.db | kExpressRecentUseEemoticonTable | 最近使用表情 |
| emoticon/emoticon.db | kFavEmoticonOrderTable | 收藏表情排序 |
| emoticon/emoticon.db | kNonStoreEmoticonTable | 表情包（非商店） |
| emoticon/emoticon.db | kStoreEmoticonCaptionsTable | 表情文案 |
| emoticon/emoticon.db | kStoreEmoticonFilesTable | 表情文件 |
| emoticon/emoticon.db | kStoreEmoticonPackageTable | 表情包套餐 |
| favorite/favorite.db | Name2Id | 用户名映射 |
| favorite/favorite.db | buff | 缓冲 |
| favorite/favorite.db | config | 配置 |
| favorite/favorite.db | fav_bind_tag_db_item | 收藏-标签绑定 |
| favorite/favorite.db | fav_db_item | 收藏条目（565 条） |
| favorite/favorite.db | fav_tag_db_item | 收藏标签（23 个） |
| favorite/favorite.db | resync_task | 重同步任务 |
| favorite/favorite.db | sync_client_storage | 同步客户端存储 |
| favorite/favorite_fts.db | table_info | 全文检索内部表（索引/配置/内容） |
| general/general.db | FMessageTable | 好友申请（含备注/标签） |
| general/general.db | ForwardRecent | 最近转发 |
| general/general.db | SearchRecent | 最近搜索 |
| general/general.db | WeAppBizAttrSyncBufferTableV02 | 小程序业务属性 |
| general/general.db | biz_pay_status | 公众号付费状态 |
| general/general.db | biz_subscribe_status | 公众号订阅状态 |
| general/general.db | brand_ecs_search_record | 品牌搜索记录 |
| general/general.db | brand_search_record | 品牌搜索记录 |
| general/general.db | groupPayTable | 群收款 |
| general/general.db | handoff_remind_v0 | 交接提醒 |
| general/general.db | ilink_voip | ilink 语音通话 |
| general/general.db | new_tips | 新提示 |
| general/general.db | redEnvelopeTable | 红包记录 |
| general/general.db | reddot | 红点 |
| general/general.db | reddot_last_notify | 最后红点通知 |
| general/general.db | reddot_record | 红点记录 |
| general/general.db | revokebatchmessage | 批量撤回 |
| general/general.db | revokemessage | 撤回消息 |
| general/general.db | teenager_apply_access_agree_info | 青少年模式协议 |
| general/general.db | transferTable | 转账记录 |
| general/general.db | wacontact | 小程序/应用联系人 |
| general/general.db | wcfinderlivestatus | 视频号直播状态 |
| general/general.db | wcfinderuserpage | 视频号主页 |
| general/general.db | websearch_record | 微信内搜索记录 |
| hardlink/hardlink.db | db_info | 库信息 |
| hardlink/hardlink.db | dir2id | 目录名映射 |
| hardlink/hardlink.db | file_checkpoint_v4 | 文件检查点 |
| hardlink/hardlink.db | file_hardlink_info_v4 | 文件传输记录 |
| hardlink/hardlink.db | image_hardlink_info_v4 | 图片记录 |
| hardlink/hardlink.db | talker_checkpoint_v4 | 会话检查点 |
| hardlink/hardlink.db | video_checkpoint_v4 | 视频检查点 |
| hardlink/hardlink.db | video_hardlink_info_v4 | 视频记录 |
| head_image/head_image.db | head_image | 头像缓存（4081） |
| message/biz_message_0.db | DeleteInfo | 删除信息 |
| message/biz_message_0.db | DeleteResInfo | 删除资源信息 |
| message/biz_message_0.db | Name2Id | 用户名映射 |
| message/biz_message_0.db | TimeStamp | 时间戳 |
| message/biz_message_0.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/biz_message_0.db | Msg_*（235 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/biz_message_1.db | DeleteInfo | 删除信息 |
| message/biz_message_1.db | DeleteResInfo | 删除资源信息 |
| message/biz_message_1.db | Name2Id | 用户名映射 |
| message/biz_message_1.db | TimeStamp | 时间戳 |
| message/biz_message_1.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/biz_message_1.db | Msg_*（1 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/biz_message_2.db | DeleteInfo | 删除信息 |
| message/biz_message_2.db | DeleteResInfo | 删除资源信息 |
| message/biz_message_2.db | Name2Id | 用户名映射 |
| message/biz_message_2.db | TimeStamp | 时间戳 |
| message/biz_message_2.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/biz_message_2.db | Msg_*（3 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/biz_message_3.db | DeleteInfo | 删除信息 |
| message/biz_message_3.db | DeleteResInfo | 删除资源信息 |
| message/biz_message_3.db | Name2Id | 用户名映射 |
| message/biz_message_3.db | TimeStamp | 时间戳 |
| message/biz_message_3.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/biz_message_3.db | Msg_*（7 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/biz_message_4.db | DeleteInfo | 删除信息 |
| message/biz_message_4.db | DeleteResInfo | 删除资源信息 |
| message/biz_message_4.db | Name2Id | 用户名映射 |
| message/biz_message_4.db | TimeStamp | 时间戳 |
| message/biz_message_4.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/biz_message_4.db | Msg_*（8 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/media_0.db | Name2Id | 用户名映射 |
| message/media_0.db | TimeStamp | 时间戳 |
| message/media_0.db | VoiceInfo | 语音消息（2515） |
| message/media_1.db | Name2Id | 用户名映射 |
| message/media_1.db | TimeStamp | 时间戳 |
| message/media_1.db | VoiceInfo | 语音消息（2515） |
| message/message_0.db | DeleteInfo | 删除信息 |
| message/message_0.db | DeleteResInfo | 删除资源信息 |
| message/message_0.db | HistoryAddMsgInfo | 历史添加消息 |
| message/message_0.db | HistorySysMsgInfo | 历史系统消息 |
| message/message_0.db | Name2Id | 用户名映射 |
| message/message_0.db | SendInfo | 发送信息 |
| message/message_0.db | TimeStamp | 时间戳 |
| message/message_0.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_0.db | Msg_*（177 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_1.db | DeleteInfo | 删除信息 |
| message/message_1.db | DeleteResInfo | 删除资源信息 |
| message/message_1.db | HistoryAddMsgInfo | 历史添加消息 |
| message/message_1.db | HistorySysMsgInfo | 历史系统消息 |
| message/message_1.db | Name2Id | 用户名映射 |
| message/message_1.db | SendInfo | 发送信息 |
| message/message_1.db | TimeStamp | 时间戳 |
| message/message_1.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_1.db | Msg_*（186 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_2.db | DeleteInfo | 删除信息 |
| message/message_2.db | DeleteResInfo | 删除资源信息 |
| message/message_2.db | HistoryAddMsgInfo | 历史添加消息 |
| message/message_2.db | HistorySysMsgInfo | 历史系统消息 |
| message/message_2.db | Name2Id | 用户名映射 |
| message/message_2.db | SendInfo | 发送信息 |
| message/message_2.db | TimeStamp | 时间戳 |
| message/message_2.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_2.db | Msg_*（252 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_3.db | DeleteInfo | 删除信息 |
| message/message_3.db | DeleteResInfo | 删除资源信息 |
| message/message_3.db | HistoryAddMsgInfo | 历史添加消息 |
| message/message_3.db | HistorySysMsgInfo | 历史系统消息 |
| message/message_3.db | Name2Id | 用户名映射 |
| message/message_3.db | SendInfo | 发送信息 |
| message/message_3.db | TimeStamp | 时间戳 |
| message/message_3.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_3.db | Msg_*（272 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_4.db | DeleteInfo | 删除信息 |
| message/message_4.db | DeleteResInfo | 删除资源信息 |
| message/message_4.db | HistoryAddMsgInfo | 历史添加消息 |
| message/message_4.db | HistorySysMsgInfo | 历史系统消息 |
| message/message_4.db | Name2Id | 用户名映射 |
| message/message_4.db | SendInfo | 发送信息 |
| message/message_4.db | TimeStamp | 时间戳 |
| message/message_4.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_4.db | Msg_*（223 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_5.db | DeleteInfo | 删除信息 |
| message/message_5.db | DeleteResInfo | 删除资源信息 |
| message/message_5.db | MessageGroupTimeInfo | 消息组时间 |
| message/message_5.db | Name2Id | 用户名映射 |
| message/message_5.db | TimeStamp | 时间戳 |
| message/message_5.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| message/message_5.db | Msg_*（181 张） | 消息表（后缀 = 会话 username 的 MD5） |
| message/message_fts.db | ImgRangeV0 | 全文检索内部表（索引/配置/内容） |
| message/message_fts.db | ImgTableInfo | 全文检索内部表（索引/配置/内容） |
| message/message_fts.db | name2id | 全文检索内部表（索引/配置/内容） |
| message/message_fts.db | table_info | 全文检索内部表（索引/配置/内容） |
| message/message_resource.db | ChatName2Id | 会话名映射 |
| message/message_resource.db | MessageResourceDetail | 消息资源详情 |
| message/message_resource.db | MessageResourceInfo | 消息资源信息 |
| message/message_resource.db | SenderName2Id | 发送者映射 |
| message/weclaw.db | wcdb_builtin_compression_record | WCDB 压缩记录 |
| session/session.db | Name2Id | 用户名映射 |
| session/session.db | SessionDeleteTable | 已删会话 |
| session/session.db | SessionDraft | 会话草稿 |
| session/session.db | SessionNoContactInfoTable | 非联系人会话 |
| session/session.db | SessionRedTipsTable | 会话红点提示 |
| session/session.db | SessionTable | 会话列表（980 条） |
| session/session.db | SessionUnreadListTable_1 | 未读列表 |
| session/session.db | SessionUnreadStatTable_1 | 未读统计 |
| sns/sns.db | SnsAdTimeLine | 朋友圈广告 |
| sns/sns.db | SnsDraft | 朋友圈草稿 |
| sns/sns.db | SnsErrorMessage | 朋友圈错误 |
| sns/sns.db | SnsIgnoredDataItem | 已忽略动态 |
| sns/sns.db | SnsMainTimeLineBreakFlag | 时间线分页标记 |
| sns/sns.db | SnsMessage_tmp3 | 朋友圈消息/评论/点赞 |
| sns/sns.db | SnsNoteVoice | 动态语音 |
| sns/sns.db | SnsPendingDraftDeletionTable | 待删草稿 |
| sns/sns.db | SnsPublishTask | 发布任务 |
| sns/sns.db | SnsTimeLine | 朋友圈时间线（1136 条） |
| sns/sns.db | SnsTopItem_1 | 置顶动态 |
| sns/sns.db | SnsUserTimeLineBreakFlagV2 | 个人时间线分页标记 |
| sns/sns.db | alpha_moments_deleted_v1 | 已删动态 |
| solitaire/solitaire.db | SolitaireFold_c03433281e5d11a69b89738658aa1283 | 群接龙（折叠/完成状态） |
| solitaire/solitaire.db | SolitaireFold_dcc085ea7d27664f1fd3915abc854833 | 群接龙（折叠/完成状态） |
| solitaire/solitaire.db | SolitaireFold_f631d598e7618759cd27844607ec6f0d | 群接龙（折叠/完成状态） |
| solitaire/solitaire.db | SolitaireFold_fc070acd421f698b76c346d5bdcbf2d9 | 群接龙（折叠/完成状态） |
| solitaire/solitaire.db | SolitaireValid_c03433281e5d11a69b89738658aa1283 | 群接龙（有效接龙） |
| solitaire/solitaire.db | SolitaireValid_dcc085ea7d27664f1fd3915abc854833 | 群接龙（有效接龙） |
| solitaire/solitaire.db | SolitaireValid_eca56cc1fec044a9f3983c6d3471b4dc | 群接龙（有效接龙） |
| solitaire/solitaire.db | SolitaireValid_f631d598e7618759cd27844607ec6f0d | 群接龙（有效接龙） |
| solitaire/solitaire.db | SolitaireValid_fc070acd421f698b76c346d5bdcbf2d9 | 群接龙（有效接龙） |
| solitaire/solitaire.db | Solitaire_c03433281e5d11a69b89738658aa1283 | 群接龙（接龙内容） |
| solitaire/solitaire.db | Solitaire_dcc085ea7d27664f1fd3915abc854833 | 群接龙（接龙内容） |
| solitaire/solitaire.db | Solitaire_eca56cc1fec044a9f3983c6d3471b4dc | 群接龙（接龙内容） |
| solitaire/solitaire.db | Solitaire_f631d598e7618759cd27844607ec6f0d | 群接龙（示例表名随机 hash） |
| solitaire/solitaire.db | Solitaire_fc070acd421f698b76c346d5bdcbf2d9 | 群接龙（接龙内容） |
| third_app_icon/third_app_icon.db | third_app_icon | 第三方应用图标 |

## 字段中文对照（全部 406，按出现次数排）

| 字段 | 中文含义 | 出现次数 |
|---|---|---|
| `create_time` | 创建时间（Unix 秒） | 1586 |
| `local_id` | 本地序号/主键 | 1579 |
| `sort_seq` | 排序序号（毫秒级） | 1571 |
| `local_type` | 本地消息类型 | 1561 |
| `server_id` | 服务端消息 ID | 1558 |
| `status` | 状态 | 1550 |
| `upload_status` | 上传状态 | 1546 |
| `packed_info_data` | 附加信息（打包） | 1546 |
| `real_sender_id` | 实际发送者编号（关联 Name2Id） | 1545 |
| `download_status` | 下载状态 | 1545 |
| `server_seq` | 服务端序号 | 1545 |
| `origin_source` | 来源标识 | 1545 |
| `source` | 来源数据 | 1545 |
| `message_content` | 消息正文 | 1545 |
| `compress_content` | 压缩正文 | 1545 |
| `WCDB_CT_message_content` | 正文压缩类型标记 | 1545 |
| `WCDB_CT_source` | 来源压缩类型标记 | 1545 |
| `id` | 主键/编号 | 47 |
| `session_id` | 会话 ID | 24 |
| `user_name` | 用户名/账号 | 23 |
| `username` | 用户名/账号 | 22 |
| `session_name_id` | 会话名称编号 | 21 |
| `message_local_id` | 消息本地 ID | 18 |
| `chat_name_id` | 会话名称编号 | 18 |
| `content` | 内容 | 17 |
| `msg_local_id` | 消息本地 ID | 17 |
| `timestamp` | 时间戳 | 16 |
| `type` | 类型 | 15 |
| `k` | FTS 索引键 | 15 |
| `v` | FTS 值 | 15 |
| `block` | FTS 块 | 15 |
| `sz` | FTS 大小 | 15 |
| `segid` | FTS 段 ID | 15 |
| `term` | FTS 词 | 15 |
| `pgno` | FTS 页号 | 15 |
| `sender_id` | 发送者编号 | 13 |
| `update_time` | 更新时间 | 12 |
| `msg_create_time` | 消息创建时间 | 12 |
| `tableName` | 表名 | 12 |
| `columns` | 列定义 | 12 |
| `rowid` | 行号 | 12 |
| `acontent` | 附加内容（FTS） | 12 |
| `delete_table_name` | 删除标记表名 | 11 |
| `res_path` | 资源路径 | 11 |
| `is_session` | 是否会话 | 11 |
| `history_id` | 历史 ID | 10 |
| `is_revoke` | 是否撤回 | 10 |
| `tid` | 帖子/消息 ID | 9 |
| `c0` | FTS 内容列 0 | 8 |
| `c1` | FTS 内容列 1 | 8 |
| `Key` | 配置键 | 8 |
| `ValueInt64` | 整数值 | 8 |
| `ValueDouble` | 浮点值 | 8 |
| `ValueStdStr` | 字符串值 | 8 |
| `ValueBlob` | 二进制值 | 8 |
| `title` | 标题 | 7 |
| `md5` | MD5 摘要 | 7 |
| `version` | 版本 | 6 |
| `extra_buffer` | 额外缓冲（二进制） | 6 |
| `c2` | FTS 内容列 2 | 6 |
| `db_time_stamp` | 数据库时间戳 | 6 |
| `start_local_id` | 起始本地 ID | 6 |
| `end_local_id` | 结束本地 ID | 6 |
| `ext_buffer` | 扩展缓冲（二进制） | 5 |
| `c3` | FTS 内容列 3 | 5 |
| `valid` | 有效标记 | 5 |
| `header` | 头部/开头 | 5 |
| `footer` | 尾部 | 5 |
| `solitaire_string` | 接龙内容 | 5 |
| `active_time` | 活跃时间 | 5 |
| `search_key` | 检索键 | 4 |
| `session_name` | 会话名 | 4 |
| `c4` | FTS 内容列 4 | 4 |
| `c5` | FTS 内容列 5 | 4 |
| `c6` | FTS 内容列 6 | 4 |
| `client_id` | 客户端 ID | 4 |
| `front_content` | 前段内容 | 4 |
| `behind_content` | 后段内容 | 4 |
| `brand_user_name` | 品牌/企业微信用户名 | 3 |
| `room_id` | 群/房间 ID | 3 |
| `member_id` | 成员编号 | 3 |
| `flag` | 标志位 | 3 |
| `quan_pin` | 全拼 | 3 |
| `sort_order_` | 排序值 | 3 |
| `lang_id` | 语言 ID | 3 |
| `app_id` | 应用 ID | 3 |
| `package_id_` | 套餐 ID | 3 |
| `keyword` | 关键词 | 3 |
| `pay_load_` | 负载数据 | 3 |
| `svr_id` | 服务端 ID | 3 |
| `month_id` | 月份 ID | 3 |
| `md5_hash` | MD5 哈希 | 3 |
| `file_name` | 文件名 | 3 |
| `file_size` | 文件大小 | 3 |
| `modify_time` | 修改时间 | 3 |
| `dir1` | 目录 1 | 3 |
| `dir2` | 目录 2 | 3 |
| `_rowid_` | 行号 | 3 |
| `data_index` | 数据索引 | 3 |
| `packed_info` | 附加信息（打包） | 3 |
| `ui_type` | 界面类型 | 3 |
| `group_id` | 群 ID | 2 |
| `bit_flag` | 位标志 | 2 |
| `head_img_url` | 头像 URL | 2 |
| `add_member_url` | 加成员 URL | 2 |
| `reserved0` | 保留字段 0 | 2 |
| `reserved1` | 保留字段 1 | 2 |
| `reserved2` | 保留字段 2 | 2 |
| `reserved3` | 保留字段 3 | 2 |
| `user_id` | 用户 ID | 2 |
| `svrid` | 服务端 ID | 2 |
| `dialogue_id` | 对话 ID | 2 |
| `ui_state_id` | 界面状态 ID | 2 |
| `app_ui_state` | 应用界面状态 | 2 |
| `direction` | 方向 | 2 |
| `trace_msgid` | 追踪消息 ID | 2 |
| `card_wraplist_buffer` | 卡片包裹列表缓冲 | 2 |
| `extra_info_buffer` | 额外信息缓冲 | 2 |
| `bypass_info_buffer` | 旁路信息缓冲 | 2 |
| `qa_seq` | 问答序号 | 2 |
| `source_type` | 来源类型 | 2 |
| `extra_info` | 额外信息 | 2 |
| `name` | 名称 | 2 |
| `external_info` | 外部信息 | 2 |
| `brand_icon_url` | 品牌图标 URL | 2 |
| `room_id_` | 房间 ID | 2 |
| `alias` | 微信号/别名 | 2 |
| `encrypt_username` | 加密用户名 | 2 |
| `delete_flag` | 删除标记 | 2 |
| `verify_flag` | 验证状态 | 2 |
| `remark` | 备注 | 2 |
| `remark_quan_pin` | 备注全拼 | 2 |
| `remark_pin_yin_initial` | 备注拼音首字母 | 2 |
| `nick_name` | 昵称 | 2 |
| `pin_yin_initial` | 拼音首字母 | 2 |
| `big_head_url` | 大头像 URL | 2 |
| `small_head_url` | 小头像 URL | 2 |
| `head_img_md5` | 头像 MD5 | 2 |
| `chat_room_notify` | 群聊消息提醒 | 2 |
| `is_in_chat_room` | 是否在群聊 | 2 |
| `description` | 描述 | 2 |
| `chat_room_type` | 群聊类型 | 2 |
| `ticket` | 票据 | 2 |
| `click_type` | 点击类型 | 2 |
| `time` | 时间 | 2 |
| `md5_` | MD5 | 2 |
| `type_` | 类型 | 2 |
| `source_id` | 来源 ID | 2 |
| `last_update_time` | 最后更新时间 | 2 |
| `message_create_time` | 消息创建时间 | 2 |
| `message_server_id` | 消息服务端 ID | 2 |
| `tips_uuid` | 提示 UUID | 2 |
| `tips_content` | 提示内容 | 2 |
| `image_buffer` | 图片数据 | 2 |
| `voice_data` | 语音数据 | 2 |
| `message_id` | 消息 ID | 2 |
| `summary` | 摘要 | 2 |
| `username_id` | 用户名 ID | 2 |
| `tid_heigh_bit` | 帖子 ID 高位 | 2 |
| `tid_low_bit` | 帖子 ID 低位 | 2 |
| `break_flag` | 分页中断标记 | 2 |
| `sid` | 会话/服务 ID | 2 |
| `max_member_count` | 最大成员数 | 1 |
| `chat_name` | 群名称 | 1 |
| `owner_id` | 群主 ID | 1 |
| `user_list` | 成员列表 | 1 |
| `profile_url` | 资料页 URL | 1 |
| `db_sync_seq` | 同步序号 | 1 |
| `open_scene` | 开放场景 | 1 |
| `tagid` | 标签 ID | 1 |
| `db_seq` | 数据库序号 | 1 |
| `is_end` | 是否结束 | 1 |
| `accept_type` | 接受类型 | 1 |
| `child_type` | 子类型 | 1 |
| `home_url` | 主页 URL | 1 |
| `brand_info` | 品牌信息 | 1 |
| `brand_list` | 品牌列表 | 1 |
| `brand_flag` | 品牌标记 | 1 |
| `belong` | 归属 | 1 |
| `sync_version` | 同步版本 | 1 |
| `owner` | 群主/所有者 | 1 |
| `username_` | 用户名 | 1 |
| `announcement_` | 群公告 | 1 |
| `announcement_editor_` | 公告编辑者 | 1 |
| `announcement_publish_time_` | 公告发布时间 | 1 |
| `chat_room_status_` | 群状态 | 1 |
| `xml_announcement_` | 群公告 XML | 1 |
| `ext_buffer_` | 扩展缓冲 | 1 |
| `label_id_` | 标签 ID | 1 |
| `label_name_` | 标签名 | 1 |
| `acc_type_id` | 账号类型 ID | 1 |
| `acct_type_id` | 账号类型 ID | 1 |
| `wording_id` | 话术 ID | 1 |
| `wording` | 文案/话术 | 1 |
| `pinyin` | 拼音 | 1 |
| `buffer` | 缓冲数据 | 1 |
| `msg_server_id` | 消息服务端 ID | 1 |
| `chatroom_name` | 群名 | 1 |
| `hash_key` | 哈希键 | 1 |
| `inviter_username` | 邀请人账号 | 1 |
| `state` | 状态 | 1 |
| `read_status` | 已读状态 | 1 |
| `data_json` | JSON 数据 | 1 |
| `a_group_remark` | 群备注 | 1 |
| `caption` | 说明文字/表情文案 | 1 |
| `product_id` | 产品 ID | 1 |
| `aes_key` | AES 密钥 | 1 |
| `thumb_url` | 缩略图 URL | 1 |
| `tp_url` | 缩略图 URL（另一种） | 1 |
| `auth_key` | 鉴权密钥 | 1 |
| `cdn_url` | CDN 地址 | 1 |
| `extern_url` | 外部 URL | 1 |
| `extern_md5` | 外部 MD5 | 1 |
| `encrypt_url` | 加密 URL | 1 |
| `designer_id` | 设计师 ID | 1 |
| `activity_id` | 活动 ID | 1 |
| `language_` | 语言 | 1 |
| `caption_` | 说明文字 | 1 |
| `emoticon_size_` | 表情大小 | 1 |
| `emoticon_offset_` | 表情偏移 | 1 |
| `thumb_size_` | 缩略图大小 | 1 |
| `thumb_offset_` | 缩略图偏移 | 1 |
| `package_name_` | 套餐名 | 1 |
| `payment_status_` | 支付状态 | 1 |
| `download_status_` | 下载状态 | 1 |
| `install_time_` | 安装时间 | 1 |
| `remove_time_` | 移除时间 | 1 |
| `introduction_` | 简介 | 1 |
| `full_description_` | 完整描述 | 1 |
| `copyright_` | 版权 | 1 |
| `author_` | 作者 | 1 |
| `store_icon_url_` | 商店图标 URL | 1 |
| `panel_url_` | 面板 URL | 1 |
| `tag_local_id` | 标签本地 ID | 1 |
| `tag_server_id` | 标签服务端 ID | 1 |
| `fav_local_id` | 收藏本地 ID | 1 |
| `fav_server_id` | 收藏服务端 ID | 1 |
| `op_code` | 操作码 | 1 |
| `update_seq` | 更新序号 | 1 |
| `sync_status` | 同步状态 | 1 |
| `fromusr` | 来源用户 | 1 |
| `fromusr_id` | 来源用户 ID | 1 |
| `realchatname` | 真实会话名 | 1 |
| `realchatname_id` | 真实会话 ID | 1 |
| `ext_buf` | 扩展缓冲 | 1 |
| `upload_error_code` | 上传错误码 | 1 |
| `trans_res_status` | 转存结果状态 | 1 |
| `trans_res_error_code` | 转存错误码 | 1 |
| `star` | 星标 | 1 |
| `star_type` | 星标类型 | 1 |
| `star_biz_key` | 星标业务键 | 1 |
| `seq` | 序号 | 1 |
| `task_id` | 任务 ID | 1 |
| `resync_version` | 重新同步版本 | 1 |
| `key_buf` | 键缓冲 | 1 |
| `selector` | 选择器 | 1 |
| `need_resync` | 需要重新同步 | 1 |
| `key` | 键 | 1 |
| `value` | 值 | 1 |
| `value_version` | 值版本 | 1 |
| `user_name_` | 用户名 | 1 |
| `timestamp_` | 时间戳 | 1 |
| `encrypt_user_name_` | 加密用户名 | 1 |
| `content_` | 内容 | 1 |
| `is_sender_` | 是否发送者 | 1 |
| `ticket_` | 票据 | 1 |
| `scene_` | 场景 | 1 |
| `fmessage_detail_buf_` | 好友申请详情 | 1 |
| `remark_` | 备注 | 1 |
| `label_ids_` | 标签 ID 列表 | 1 |
| `forward_time` | 转发时间 | 1 |
| `query` | 查询词 | 1 |
| `score` | 得分 | 1 |
| `last_click_time` | 最后点击时间 | 1 |
| `url_id` | URL ID | 1 |
| `is_charge_appmsg` | 是否付费服务号消息 | 1 |
| `is_paid` | 是否已支付 | 1 |
| `friend_pay_count_str` | 好友支付人数 | 1 |
| `biz_username` | 公众号账号 | 1 |
| `template_id` | 模板 ID | 1 |
| `is_subscribe` | 是否订阅 | 1 |
| `bill_no` | 账单号 | 1 |
| `item_id` | 条目 ID | 1 |
| `head_icon` | 头部图标 | 1 |
| `desc_type` | 描述类型 | 1 |
| `start_time` | 开始时间 | 1 |
| `expire_time` | 过期时间 | 1 |
| `biz_type` | 业务类型 | 1 |
| `url` | URL | 1 |
| `wx_chatroom_` | 微信群聊 | 1 |
| `millsecond_` | 毫秒时间 | 1 |
| `group_id_` | 群 ID | 1 |
| `room_key_` | 房间密钥 | 1 |
| `route_id_` | 路由 ID | 1 |
| `voice_status_` | 语音状态 | 1 |
| `talker_create_user_` | 通话发起人 | 1 |
| `not_friend_user_list_` | 非好友用户列表 | 1 |
| `members_` | 成员列表 | 1 |
| `is_ilink_` | 是否 ilink | 1 |
| `ever_quit_chatroom_` | 是否曾退出群聊 | 1 |
| `unique_id` | 唯一 ID | 1 |
| `disable` | 禁用 | 1 |
| `new_tips_content` | 新提示内容 | 1 |
| `sender_user_name` | 发送者用户名 | 1 |
| `native_url` | 原生 URL | 1 |
| `send_id` | 发送 ID | 1 |
| `scene_id` | 场景 ID | 1 |
| `hb_status` | 红包状态 | 1 |
| `hb_type` | 红包类型 | 1 |
| `receive_status` | 领取状态 | 1 |
| `business_type` | 业务类型 | 1 |
| `record_content` | 记录内容 | 1 |
| `batch_id` | 批次 ID | 1 |
| `msg_unique_id` | 消息唯一 ID | 1 |
| `to_user_name` | 接收方用户名 | 1 |
| `message_type` | 消息类型 | 1 |
| `revoke_time` | 撤回时间 | 1 |
| `at_user_list` | @ 的用户列表 | 1 |
| `access_content_key` | 访问内容键 | 1 |
| `access_content_type` | 访问内容类型 | 1 |
| `agree_time` | 同意时间 | 1 |
| `transfer_id` | 转账 ID | 1 |
| `transcation_id` | 交易 ID | 1 |
| `second_message_server_id` | 第二条消息服务端 ID | 1 |
| `pay_sub_type` | 支付子类型 | 1 |
| `pay_receiver` | 收款人 | 1 |
| `pay_payer` | 付款人 | 1 |
| `begin_transfer_time` | 开始转账时间 | 1 |
| `last_modified_time` | 最后修改时间 | 1 |
| `invalid_time` | 失效时间 | 1 |
| `delay_confirm_flag` | 延迟确认标记 | 1 |
| `bubble_clicked_flag` | 气泡点击标记 | 1 |
| `contact_pack_data` | 联系人打包数据 | 1 |
| `wx_app_opt` | 微信应用选项 | 1 |
| `head_image_status` | 头像状态 | 1 |
| `finder_live_id` | 视频号直播 ID | 1 |
| `finder_username` | 视频号用户名 | 1 |
| `finder_export_id` | 视频号导出 ID | 1 |
| `live_status` | 直播状态 | 1 |
| `replay_status` | 回放状态 | 1 |
| `charge_flag` | 收费标记 | 1 |
| `talker_id` | 会话对象 ID | 1 |
| `chatname_id` | 会话名称 ID | 1 |
| `initial_sort_seq` | 初始排序号 | 1 |
| `birth_time` | 创建时间 | 1 |
| `max_message_id` | 最大消息 ID | 1 |
| `range_type` | 范围类型 | 1 |
| `resource_id` | 资源 ID | 1 |
| `size` | 大小 | 1 |
| `access_time` | 访问时间 | 1 |
| `chat_id` | 会话 ID | 1 |
| `message_local_type` | 消息本地类型 | 1 |
| `message_svr_id` | 消息服务端 ID | 1 |
| `message_origin_source` | 消息来源 | 1 |
| `delete_time` | 删除时间 | 1 |
| `window_id` | 窗口 ID | 1 |
| `draft_data` | 草稿数据 | 1 |
| `session_title` | 会话标题 | 1 |
| `msg_svr_id` | 消息服务端 ID | 1 |
| `unread_count` | 未读数 | 1 |
| `unread_first_msg_srv_id` | 首条未读消息服务端 ID | 1 |
| `unread_first_pat_msg_local_id` | 首条未读消息本地 ID | 1 |
| `unread_first_pat_msg_sort_seq` | 首条未读消息排序号 | 1 |
| `is_hidden` | 是否隐藏 | 1 |
| `draft` | 草稿 | 1 |
| `last_timestamp` | 最后时间 | 1 |
| `sort_timestamp` | 排序时间 | 1 |
| `last_clear_unread_timestamp` | 最后清未读时间 | 1 |
| `last_msg_locald_id` | 最后消息本地 ID | 1 |
| `last_msg_type` | 最后消息类型 | 1 |
| `last_msg_sub_type` | 最后消息子类型 | 1 |
| `last_msg_sender` | 最后消息发送者 | 1 |
| `last_sender_display_name` | 最后发送者显示名 | 1 |
| `last_msg_ext_type` | 最后消息扩展类型 | 1 |
| `unread_stat` | 未读统计 | 1 |
| `ad_content` | 广告内容 | 1 |
| `ad_create_time` | 广告创建时间 | 1 |
| `exposure_time` | 曝光时间 | 1 |
| `exposure_count` | 曝光次数 | 1 |
| `remind_source_info` | 来源提醒信息 | 1 |
| `remind_self_info` | 自身提醒信息 | 1 |
| `extra_data` | 额外数据 | 1 |
| `error_type` | 错误类型 | 1 |
| `creat_time` | 创建时间（原文拼写） | 1 |
| `feed_id` | 动态 ID | 1 |
| `is_unread` | 是否未读 | 1 |
| `from_username` | 来源用户名 | 1 |
| `from_nickname` | 来源昵称 | 1 |
| `to_username` | 接收用户名 | 1 |
| `to_nickname` | 接收昵称 | 1 |
| `serialized_comment_buf` | 序列化评论 | 1 |
| `serialized_ref_buf` | 序列化引用 | 1 |
| `comment_id` | 评论 ID | 1 |
| `comment64_id` | 评论 64 位 ID | 1 |
| `comment_flag` | 评论标记 | 1 |
| `del_status` | 删除状态 | 1 |
| `is_relative_me` | 是否与我相关 | 1 |
| `data_id` | 数据 ID | 1 |
| `buff` | 缓冲 | 1 |
| `pack_info_buf` | 附加信息包 | 1 |
| `last_read_time` | 最后阅读时间 | 1 |
| `is_read` | 是否已读 | 1 |
| `source_table` | 来源表 | 1 |
| `captured_at_unix_ms` | 捕获时间（毫秒） | 1 |
| `app_key` | 应用键 | 1 |
| `icon_url_md5` | 图标 URL MD5 | 1 |

## local_type 速查

| local_type | 含义 |
|---|---|
| 1 | 文本 |
| 3 | 图片 |
| 34 | 语音 |
| 43 | 视频 |
| 47 | 表情 |
| 49 | 链接/文件/小程序卡片 |
| 10000 | 系统消息 |
