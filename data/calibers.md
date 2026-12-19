# 口径登记表（单一事实源 · 数字字典）

> 生成时间：2026-12-19 21:24　｜　生成脚本：`project_b/build_calibers.py`（幂等，部署时自动重跑）
>
> **纪律**：任何页面/论文/宣传材料引用数字，必须同时给出本表 id 与范围。
> 不同范围的数字**不是矛盾**，混用才是错误。场次数必须成对出现（全站 = 巡演 + 签唱会）。

| id | 名称 | 数值 | 范围 | 来源 |
|---|---|---|---|---|
| `tracked_songs` | 追踪曲目池 | **733** | 主动追踪并采集指数的曲目清单（池内） | `dashboard/dashboard_data.json` |
| `f0_files` | 逐帧 F0 文件数 | **2412** | 音域分析目录下全部 *_f0.csv（含专辑/场次/他人主导/沉响分段/staging） | `data/approach_all.json` |
| `approach_window` | 极值音到达方式取窗 | **±0.5 半音 / ≥0.15s** | 音符块切分与极值音判定口径 | `project_b/analyze_approach_all.py` |
| `tracked_links` | 追踪链接数 | **733** | 同一首歌的多个平台链接（一首歌可有多条链接） | `dashboard/dashboard_data.json` |
| `entity_songs` | 关系图谱曲目 | **426** | 至少有一条关系（现场/小酒馆/专辑）的曲目 | `entity_index.json` |
| `songs_meta` | 歌曲元数据条目 | **707** | 含元信息（时长/专辑/发行等）的曲目 | `data/songs_meta.json` |
| `song_archive` | 歌曲档案条目 | **737** | 档案库收录的全部曲目条目（含未追踪/无指数） | `data/song_archive.json` |
| `credits_songs` | 署名/演职信息曲目 | **325** | 有公开演职/署名记录的曲目 | `data/credits_full.json` |
| `stage_tet_intonation` | 现场音准偏差中位（TET，伪影） | **21.0** | 王晰主导巡演/签唱会现场素材（demucs 人声分离后 YIN 逐帧测音准偏差） | `data/archive_stage_tour.json` |
| `dongyan_show_count` | 东演合作场次（分列） | **16** | 中国东方演艺集团合作项目：歌舞剧《草原之夜——来自可克达拉的歌谣》（14 场）＋ 双人演唱会《沉响与长歌》（2 场） | `data/activity_master.json（草原之夜行数）＋ data/show_setlists/*（沉响场次文件数）` |
| `topic_card_numbers` | 专题卡数字口径（14 张卡） | **14 张卡 / 主数字 47 项 / caliber-lock 30 项** | data/share/cards/card_*.json（颤音指纹·低音下限·低音动态·长声·情境自觉·巡演规模·一场演出里的自燃·本周发现·自燃信号·低音基线·七张专辑 + 一张数字 EP，颤音极差 0.27Hz·配对 56 组·笔记直接用「低音超绝」当钩子标签（8 处）·一口气 16.5 秒不换气） | `data/share/cards/` |
| `woyaoni_xhs_spread` | 《我要你》北京站小红书端传播实测 | **26 条笔记 / 1542 赞 / 176 条评论** | 样本＝第三方 AI 摘要所列链接集合（去重后 26 条），**非全平台普查**；发布集中度 69.2%（演出当日／次晚）、50.0%（21–23 时） | `data/share/woyaoni_spread.json（由 project_b/build_woyaoni_spread.py 从语料派生）` |
| `woyaoni_comment_rule` | 《我要你》评论触发点分类口径 | **多命中：编曲 20 / 低音 9；主类：编曲 17 / 低音 6** | 关键词规则分类（可复核） | `data/share/woyaoni_spread.json#comment_categories / #comment_categories_main` |
| `context_register_share` | 低音区（<C3）声区占比·跨语境 | **21.3% → 14.5% → 10.7%** | 三个语境：A 录音室专辑(n=105)、C 自录无修现场(n=29)、B 他人主导舞台(n=33) | `data/share/context_shares.json（原口径，源：《现场能力三表对照_20260917》）` |
| `show_block_attribution` | 场次音频切分与歌手归属 | **四判据 + 一 QC；极值音归属未定** | 含 talk/主持/观众的双人或多声部场次素材（逐块：谁在唱 + 块级分布型指标） | `docs/场次声学切分与归属方法论_20261010.md；data/show_blocks/*.json` |
| `stage_claimable` | 现场层可主张素材 | **921** | 过复核门槛（人耳确认/谐波列通过/双引擎一致）的现场素材条数 | `data/archive_stage_tour.json → summary.n_claimable` |
| `vibrato_tier` | 颤音速率的分层归属 | **组内可纵比、跨组谨慎** | 修音敏感度分层中的单列一档（区别于高敏感层的稳定性/音准） | `音频备忘 §21 / acoustic-report「六条纪律」/ 宣传词条库 #8` |
| `feedback_song_mentions` | 观众反馈·曲目提及榜口径 | **两栏：setlist_confirmed / mentioned_unverified（提及≠演唱）** | 各场次观众反馈分析产物（temp/audience_analysis/*.json）的 song_top 字段 | `project_b/analyze_audience_comments.py` |
| `playable_songs` | 可试听曲目 | **117** | 站内提供试听入口的曲目 | `data/playable_songs.json` |
| `netease_songs` | 网易云曲库曲目 | **129** | 网易云音乐侧可核验曲目 | `data/netease_catalog.json` |
| `shows_all` | 全站场次（旧名） | **66** | 六轮巡演 + 签唱会 + 其他有歌单演出 | `data/cities.json（长表派生）` |
| `shows_setlists` | 有歌单记录的场次 | **66** | 至少有 1 条曲目记录的场次 | `data/setlists.json` |
| `setlist_shows` | 有歌单的场次（新名，替代 shows_total） | **66** | 六轮巡演 59 + 签唱会 5 + 其他 2（2021-12-18 重庆新歌分享会、2019-04-14 忆声有你生日见面会） | `data/setlists.json` |
| `activity_dates` | 全部公开活动日期 | **384** | activity_master 的去重日期数（含综艺/晚会/宣传等，不等于有歌单场次） | `data/activity_master.json` |
| `cities` | 巡演城市数 | **22** | 去重城市 | `data/cities.json` |
| `live_songs` | 有现场记录的曲目 | **299** | 至少在一个场次歌单中出现过的曲目 | `entity_index.json` |
| `kb_facts` | 知识库事实条数 | **1736** | 结构化事实 | `data/kb/manifest.json` |
| `kb_entities` | 知识库实体数 | **1704** | 人/歌/专辑/演出/城市等实体 | `data/kb/manifest.json` |
| `kb_relations` | 知识库关系数 | **2373** | 实体间关系 | `data/kb/manifest.json` |
| `semantic_docs` | 语义索引文档数 | **5785** | 可语义检索的文档块 | `data/kb/semantic/manifest.json` |
| `qa_pairs` | 问答对数量 | **102** | 可引用问答（GEO 资产） | `data/qa_bank.json` |
| `shows_tour` | 六轮巡演场次 | **59** | 一巡~六巡的巡演场次（不含签唱会） | `巡演歌单长表（单一事实源）` |
| `setlist_rows` | 歌单曲目记录行 | **1255** | 长表曲目行（含串烧拆分行前的原始记录） | `巡演歌单长表` |
| `setlist_songs_unique` | 歌单唯一曲目（数据层归一名） | **284** | 长表去重后的曲目名 | `巡演歌单长表` |
| `index_days` | 指数数据覆盖天数 | **1384** | 站点图表所用指数长表的实际覆盖天数 | `E:\wx\wx_textmine_out\music_index_long.csv` |
| `pairing_full_56` | 同曲配对（主口径·全量） | **73 组 / 中位 1.6 半音 / 39.7% 在 ±1 半音内** | 同一首歌 studio↔现场 的绝对半音差；**主口径＝全量、不做事后离群筛选** | `data/share/cards/card_pair_54.json#main_numbers` |
| `pairing_excl_outliers_54` | 同曲配对（敏感性·剔除离群） | **71 组 / 1.6 / 40.8%** | 剔除两个约 12 半音的离群配对后的敏感性口径 | `data/share/cards/card_pair_54.json#main_numbers（第 4 项）` |
| `pairing_p_full` | 配对差异 p 值（全部配对） | **0.8461** | 自我场 vs 他人主导舞台的最低稳定音差异检验（全部配对） | `data/archive_context_compare.json#sensitivity_solo_only[key=low_stable.midi].p_all` |
| `pairing_p_solo_only` | 配对差异 p 值（仅独唱） | **0.8898** | 同一检验的敏感性口径（仅独唱场次） | `data/archive_context_compare.json#sensitivity_solo_only[key=low_stable.midi].p_solo` |
| `songs_page_visible` | 歌曲页可见曲目数 | **682** | songs.html 只渲染「王晰独唱/合唱」；他人独唱（用户确认或归属表剔除）不渲染，数据层保留 | `data/songs_attribution.json + data/songs_page_exclusions.json` |
| `songs_page_excluded` | 歌曲页剔除曲目数 | **6** | 判为他人独唱、不在 songs.html 渲染的曲目数 | `data/songs_page_exclusions.json` |
| `point_song_source` | 点歌 4 首测量源（唯一） | **4** | 两晚点歌中**王晰独唱**的 4 首，测量源只能是工作室微博视频（中控台直出）；观众侧素材仅 corroboration_only，不进主读数；缺工作室版本则 missing_studio_source 并剔除，不得顶替 | `data/song_source_of_record.json` |
| `stage_measured_versions` | 现场实测版本数 | **16** | B站音轨人声分离后实测的现场演唱版本（一巡/二巡/六巡的同一首歌多场次） | `音域分析\轨迹\让她降落_四版实测.json` |
| `stage_measured_shows` | 现场实测场次数 | **5** | 上述现场版本覆盖的实际演出场次（同场多源只算一场） | `音域分析\轨迹\让她降落_四版实测.json` |
| `stage_low_reviewed` | 巡演现场低音读数·谐波列复核通过条数 | **853** | archive_stage_tour.json 中复核状态为「谐波列复核通过」的素材条数 | `data\archive_stage_tour.json` |
| `stage_lowest_hz` | 巡演现场最低稳定音（现行） | **61.0** | 王晰主导巡演现场·过复核门槛的最低稳定音（Hz） | `data\archive_stage_tour.json` |
| `reach_多听有益` | 多听有益 念诵段触达音（G#1） | **51.9** | 录音室 MV / 念诵段 @80.0s：混音带限自相关 + 外部耳测；属触达级，**不并入稳定音口径** | `data\archive_vocal.json#songs[].reach_*` |
| `reach_live_多听有益` | 多听有益 现场念诵段低音事件（A1） | **56.5** | 四巡｜北京 2023-11-12（王晰本人号直拍 BV1Ab4y1g7Wj）｜@55.5s（2.0s）：本人现场人声在场（听辨认定）；属触达级，**不并入稳定音口径** | `data\archive_vocal.json#songs[].live_low_events` |
| `reach_live_多听有益` | 多听有益 现场念诵段低音事件（A1） | **54.3** | 四巡｜杭州 2024（BV1ArKxe7E8H）｜@57.8s（1.0s）：本人现场人声在场（听辨认定）；属触达级，**不并入稳定音口径** | `data\archive_vocal.json#songs[].live_low_events` |
| `dynamic_range_B1` | B1 低音区动态范围（P95−P5） | **11.4** | 已过复核门槛的音级 B1（）：pp -22.0 dBFS → mf -10.6 dBFS，n=8 次出现 / 5 曲 | `data\archive_dynamic_range.json#classes[]` |
| `dynamic_range_C2` | C2 低音区动态范围（P95−P5） | **21.3** | 已过复核门槛的音级 C2（）：pp -35.0 dBFS → mf -13.7 dBFS，n=38 次出现 / 16 曲 | `data\archive_dynamic_range.json#classes[]` |
| `dynamic_range_Cs2` | C#2 低音区动态范围（P95−P5） | **15.7** | 已过复核门槛的音级 C#2（）：pp -31.6 dBFS → mf -15.9 dBFS，n=35 次出现 / 16 曲 | `data\archive_dynamic_range.json#classes[]` |
| `dynamic_range_D2` | D2 低音区动态范围（P95−P5） | **16.4** | 已过复核门槛的音级 D2（）：pp -31.1 dBFS → mf -14.7 dBFS，n=106 次出现 / 43 曲 | `data\archive_dynamic_range.json#classes[]` |
| `dynamic_range_Ds2` | D#2 低音区动态范围（P95−P5） | **18.9** | 已过复核门槛的音级 D#2（）：pp -29.9 dBFS → mf -11.0 dBFS，n=75 次出现 / 32 曲 | `data\archive_dynamic_range.json#classes[]` |
| `dynamic_range_E2` | E2 低音区动态范围（P95−P5） | **19.0** | 已过复核门槛的音级 E2（）：pp -32.4 dBFS → mf -13.4 dBFS，n=123 次出现 / 44 曲 | `data\archive_dynamic_range.json#classes[]` |
| `analysis_queue_items` | 自动化分析管线队列条目数 | **2** | data/analysis_queue.json：新增分析对象（含横向对比候选歌手）的唯一入口 | `data\analysis_queue.json#items` |
| `songs_shows_rows` | 歌曲×场次索引记录数 | **1263** | 全站 66 场歌单展开：287 首歌曲 × 场次 | `data\songs_shows_index.json` |
| `songs_shows_songs` | 歌曲×场次索引·歌曲数 | **287** | 同表口径：出现在已收录歌单中的不同歌曲数 | `data\songs_shows_index.json` |
| `song_work_versions` | 歌曲版本数（mid） | **733** | xlsx 全表，一个 mid 一条（含 8 条已下架） | `data/graph/song_registry.json` |
| `song_on_shelf` | 在架歌曲版本数 | **576** | xlsx 状态=在用（不含节目/宣传物料） | `data/graph/song_registry.json` |
| `song_withdrawn` | 已下架歌曲版本数 | **7** | xlsx 已下架（不含节目/宣传物料） | `data/graph/song_registry.json` |
| `song_works` | 歌曲作品数（全集） | **541** | xlsx ∪ 巡演引用的 song_archive ∪ live_only | `data/graph/song_registry.json` |
| `song_works_tracked` | 有指数追踪的歌曲作品数 | **361** | song_registry source=xlsx_tracking | `data/graph/song_registry.json` |
| `song_works_archive` | 巡演档案补入歌曲作品数 | **176** | song_archive 中巡演标题实际引用的作品 | `data/graph/song_registry.json` |
| `song_works_live_only` | 仅现场/无 mid 歌曲作品数 | **4** | 巡演标题无 xlsx/archive 记录，建 live_only work | `data/graph/song_registry.json` |
| `archive_only_full` | song_archive 中 xlsx 之外的作品数 | **325** | song_archive 唯一名 − xlsx 歌曲 work | `data/graph/song_registry.json` |
| `archive_not_in_tour` | archive 有记录但未进巡演的作品数 | **149** | song_archive 中未出现在任何歌单的作品 | `data/graph/song_registry.json` |
| `material_count` | 宣传物料数 | **12** | xlsx 状态=宣传物料 | `data/graph/song_registry.json` |
| `song_honored` | 有荣誉标记的版本数 | **69** | xlsx 荣誉 非空 | `data/graph/song_registry.json` |
| `program_count` | 声音节目数 | **138** | xlsx 状态=播客（小酒馆 106 + 城市漫行 26 + 其他 6） | `data/graph/song_registry.json` |
| `song_tour_songs` | 歌曲×场次索引·标题数 | **287** | 全站有歌单场次的曲目标题数；含 2019-04-14 新增 3 首 | `data/songs_shows_index.json` |
| `song_variant_groups` | 同名多 mid 组 | **161** | xlsx 基名对应 >1 mid 的组数 | `data/graph/song_registry.json` |
| `jazz_repertoire_songs` | 爵士/Bossa Nova 曲目线条目数 | **12** | 站内歌单中判定为爵士/Bossa Nova 的曲目数（依据：歌单备注 + 曲目风格归属） | `project_b\build_jazz_page.py` |
| `weibo_all_posts` | 四源统一微博帖数 | **1722** | 工作室微博 + 百家号 + 本人微博（统一表，本地档案不进 git） | `E:\wx\私有工具\weibo_merged\weibo_all_posts.json` |
| `weibo_personal_visible` | 本人微博当前可见帖数 | **33** | 王晰本人账号（1292815744）经 API 抓取到的全部可见帖 —— **实测确认已抓完**：末页无下一页游标、增量新增 0 条 | `E:\wx\私有工具\weibo_archive\index.json` |
| `weibo_studio_archived` | 工作室微博已归档帖数 | **2206** | 王晰工作室（7215995153）2019-08-08 ~ 2026-09-04 逐条归档 | `E:\wx\私有工具\weibo_archive_studio\index.json` |
| `weibo_book_posts` | 微博书 OCR 基准帖数 | **770** | 微博书（3 册）OCR 帖 —— 2014-2018 本人原话的主干来源 | `E:\wx\私有工具\weibo_merged\weibo_book_posts.json` |
| `shaocheng_wangxi_posts` | 少城时代官博·王晰相关帖数 | **172** | 少城时代（UID 1629398873）2016-08-12 ~ 2021-03-11 的王晰相关帖，含转发 | `E:\wx\私有工具\weibo_merged\shaocheng_posts_wangxi.json` |
| `shaocheng_union_posts` | 少城时代官博·23词搜索并集（含其他艺人） | **1563** | 同账号 23 个关键词并集（多艺人厂牌号：张靓颖/王铮亮/赵露思…） | `E:\wx\私有工具\weibo_merged\shaocheng_posts.json` |
| `baijiahao_articles` | 王晰百家号帖数 | **625** | 百家号（另一账号，非本人微博）：2019-10-28 12:55 ~ 2026-09-10 19:00 | `E:\wx\私有工具\weibo_baijiahao_archive\baijiahao_archive.json` |
| `radio_episodes_archived` | 电台节目已著录单集数 | **68** | 已逐集著录（标题/日期/时长/平台）的单集数，跨 7 个系列 | `data\radio_archive.json#series[].episodes` |
| `radio_singles_archived` | 电台/读诗单条已著录数 | **12** | 单集/读诗/读信类条目（含音乐图书馆专访、好梦时刻第11期等） | `data\radio_archive.json#singles` |
| `radio_unverified_items` | 电台档案·待核项数 | **11** | 无法核验、已单列的条目（含荔枝 63 集清单、ELLE 8 条微博、城市漫行 25 周等） | `data\radio_archive.json#unverified` |
| `voice_corpus_items` | 声音素材转写条目数 | **157** | 已下载并完成转写的音频/视频单集数，跨 18 个系列 | `data\voice_corpus.json#items` |
| `voice_corpus_chars` | 声音素材转写全文字数 | **171098** | 全部转写稿字符数（可检索语料规模） | `data\voice_corpus.json#items[].text` |
| `voice_corpus_minutes` | 声音素材总时长（分钟） | **926.1** | 已下载音频/视频的总时长 | `data\voice_corpus.json#counts` |
| `textmine_corpus` | 文本挖掘语料条数 | **5155** | wx_textmine 管线的 corpus.jsonl 条数，来自 6 个来源 | `E:\wx\wx_textmine_out\corpus.jsonl` |
| `textmine_events` | 文本挖掘抽取事件数 | **3610** | 从语料抽取的带日期事件（LLM 抽取，未经人工复核） | `E:\wx\wx_textmine_out\master_timeline.json` |
| `event_effects_edges` | 事件×歌曲 效应边数 | **32668** | 事件前后窗口的指数变化（baseline/post/effect_pct/spike_z/significant） | `E:\wx\wx_textmine_out\event_effects.json` |
| `media_library_files` | 声音素材库已下载媒体文件数 | **157** | 本地留存的音频/视频文件数（跨 20 个条目，19 个条目已下载） | `E:\wx\声音素材库\manifest\media_manifest.json` |
| `media_library_pending` | 声音素材库待采条目数 | **1** | 因平台限制未下载的条目（荔枝 63 集 / QQ音乐城市漫行 / 三体单曲 / 好梦时刻 等） | `E:\wx\声音素材库\manifest\media_manifest.json` |
| `listeners_peak_daily` | 收听峰值覆盖（曲目×日） | **2084** | 2197 个批次文件 / 145 天（E:\wx\指数vs） | `project_b/QQ音乐大屏生成器_GEO优化版_源码.py → dashboard_data.json` |
| `long_table_listeners` | 指数长表·收听列（曲目×日） | **1973** | 144 天 / 40 首（music_index_long.csv 的 listeners 列） | `E:\wx\wx_textmine\00_build_matrix.py` |

## 常见误用

- ❌ 把 `song_archive`(748) 当作'追踪曲目'——追踪曲目是 `tracked_songs`（见上方登记值）。
- ❌ 把 `tracked_links` 与 `tracked_songs` 混为一谈——前者是链接单位。
- ❌ 用'60 场'或'65 场'描述巡演——正确是 `shows_tour`(59) 或 `setlist_shows`(66 = 59+5+2)。
- ❌ 跨平台比曲目数（QQ 池 vs 网易云）——平台口径不同，不可相加或相减。
