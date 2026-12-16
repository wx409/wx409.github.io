# Phase 0 歌曲版本账本 · 摘要

> 生成：2026-12-16 20:02:16｜脚本：`project_b/build_song_registry.py`｜机读：`data/graph/song_registry.json`
> 原则：mid 是版本身份，base_name 是作品身份；多版本不自动选 canonical。

## 〇、三句话

- **版本账**：733 个 mid，161 个基名有多个版本；138 个声音节目、12 条宣传物料单独隔离；work 691 = 541 歌（361 指数追踪 + 176 巡演档案 + 4 仅现场）+ 138 节目 + 12 物料。
- **入口账**：每个 work 都有 `preferred_mid` + 理由；`canonical_mid` 永久留空。
- **现场账**：287 个巡演标题，116 个有 xlsx mid；mid 层 171 个无 mid（archive/live_only），work 层 0 个待解。
- **数字账**：`songs_meta` 的 peak 只有 44/297 与同 mid 大屏一致；不能当 per-mid 指标。

## 一、总账

| 项 | 数值 |
|---|---:|
| `xlsx_rows` | 733 |
| `xlsx_unique_mids` | 733 |
| `versions` | 733 |
| `on_shelf` | 587 |
| `withdrawn` | 8 |
| `programs` | 138 |
| `materials` | 12 |
| `song_on_shelf` | 576 |
| `song_withdrawn` | 7 |
| `material_on_shelf` | 11 |
| `material_withdrawn` | 1 |
| `honors` | 69 |
| `works_total` | 691 |
| `song_works` | 541 |
| `song_works_tracked` | 361 |
| `song_works_archive` | 176 |
| `song_works_live_only` | 4 |
| `archive_only_full` | 325 |
| `archive_not_in_tour` | 149 |
| `program_works` | 138 |
| `material_works` | 12 |
| `variant_groups` | 161 |
| `variant_groups_on_shelf` | 159 |
| `preferred_filled` | 511 |
| `preferred_multi` | 161 |
| `preferred_honored` | 54 |
| `preferred_indexed` | 39 |
| `preferred_default` | 66 |
| `preferred_warnings` | 38 |
| `tour_titles` | 287 |
| `tour_mapped` | 116 |
| `tour_single` | 50 |
| `tour_multi` | 66 |
| `tour_unresolved` | 171 |
| `tour_work_single` | 271 |
| `tour_work_multi` | 3 |
| `tour_work_medley` | 13 |
| `tour_work_unresolved` | 0 |
| `measured_rows` | 1375 |
| `measured_songs` | 664 |
| `measured_blank_song_rows` | 42 |
| `measured_studio_rows` | 72 |
| `measured_low_band` | 22 |
| `measured_invalid_582` | 2 |
| `songs_meta_rows` | 707 |
| `songs_meta_with_mid` | 401 |
| `songs_meta_no_mid` | 306 |
| `songs_meta_mid_overlap` | 298 |
| `songs_meta_base_overlap` | 195 |
| `songs_meta_norm_collisions` | 90 |
| `songs_meta_simple_spelling_groups` | 12 |
| `catalog_scan_rows` | 735 |
| `catalog_scan_with_index` | 1 |
| `show_count` | 66 |
| `setlist_shows` | 66 |
| `activity_dates` | 384 |

## 二、《黎明前的黑暗》六个版本

| mid | 名称 | 演唱者 | 状态 | 荣誉 | 可播 | 公开指数页 | preferred |
|---|---|---|---|---:|---|---|---|
| `000xy0HM0nAW9n` | 黎明前的黑暗 (DJ版) | 王晰 | 在用 |  | ✅ | — |  |
| `002KUVIg4BPuUY` | 黎明前的黑暗 | 王晰 | 在用 |  | ✅ | — |  |
| `002gROtS1ksyWS` | 黎明前的黑暗 | 王晰 | 在用 |  | ✅ | — |  |
| `002uuII942YBG0` | 黎明前的黑暗(2020 天赐的声音第2期) | 王晰 | 已下架（曲库无此曲） |  | ✅ | — |  |
| `003kT6Nu080HGU` | 黎明前的黑暗 (Live) | 张韶涵/王晰 | 在用 | 6 | ❌ | 464.0 / rank 143.0 | ✅ |
| `004ETrx33Ma9Dg` | 黎明前的黑暗 | 王晰 | 在用 |  | ❌ | — |  |

> preferred：`003kT6Nu080HGU`（xlsx 荣誉=6 且 在用（1 个荣誉在架版本中优先））。`canonical_mid` 永久留空；页面取 preferred 时必须显示来源行。

## 三、同一首歌的多个口径数字（不是三个峰值）

| 来源 | 口径 | 值 | 说明 |
|---|---|---:|---|
| `catalog_index_scan` | single_mid | 464.0 | 公开指数页单点；全库 735 行仅 1 行命中，无 self_check |
| `catalog_index_scan` | single_mid | 143.0 | 公开指数页单点；不是全站排名口径 |
| `songs_meta` | name_level | 23459.0 | songs_meta 原值 mid=002KU、peak=23459；已停显（mismatch）；大屏同 mid peak=0，23,459 实际落在 003k |
| `song_qq_index` | multi(3 names) | 41656.0 | 3 个原始名聚合：黎明前的黑暗 / (Live) / (Live) 张韶涵/王晰 |
| `dashboard_data` | single_mid(L:) | 0 | 大屏 L: 单 mid；该 mid peak=0，说明 23,459 不属于它 |
| `dashboard_data` | single_mid(L:) | 23459.0 | 大屏 L: 单 mid；23,459 落在这个 Live 版本上 |
| `dashboard_data` | name_level(N:) | 41656.0 | 大屏 N: 名字级聚合 |
| `dashboard_data` | name_level(N:) | 30920.0 | 大屏 N: 名字级聚合（Live） |
| `dashboard_data` | single_mid(L:) | -146.7 | 大屏 L: 单 mid 月值，不是峰值 |

## 四、songs_meta 的 peak 与同 mid 大屏值对照

| 状态 | 条数 |
|---|---:|
| `exact` | 42 |
| `different` | 20 |
| `meta_gt_dash_zero` | 15 |
| `null` | 140 |
| `no_dashboard_row` | 81 |

## 五、待解清单

| 类别 | 数量 |
|---|---:|
| 巡演标题映射不到 xlsx | 171 |
| songs_meta 无 mid | 306 |
| songs_meta 不在 xlsx 基名 | 502 |
| xlsx 基名不在 songs_meta | 313 |
| 测量行映射不到 work | 309 首 |

## 六、必须记住的口径

- catalog_index_scan 只有 1/735 命中，且 self_check 缺失；只作公开页快照，不能据此选 canonical mid。
- songs_meta 713 条里 313 条无 mid；与 xlsx 仅 297 个 mid / 193 个基名重合。
- 巡演 287 个标题中 171 个无 xlsx mid（mid 层），但 work 层 0 个待解：271 single / 3 multi / 13 medley。
- 66 场 = 六轮巡演 59 + 签唱会 5 + 其他 2（2019-04-14 忆声有你生日见面会、2021-12-18 重庆新歌分享会）；activity_dates=384 独立。
- 002uuII942YBG0 在 xlsx 已下架，但 song_playable 仍标 playable：可播 ≠ 在架。
- songs_meta 含“第”214 条，但干净节目是 138 条（xlsx 状态=播客；原有 89 + 49 条(节目)状态修正）；214 含空格重复与非节目条目。
- 歌曲编号 654 行为空、39 行 live、4 行 '-'，不能当 version_kind 主字段。
- xlsx 曲名干净，但 URL 列含 qq.com（全表 1466 次）；‘0 命中’只对曲名列成立。
- songs_meta 与 xlsx 重合的 297 个 mid 中，只有 44 个 peak 与大屏同 mid 完全一致；21 个不同、15 个 meta>0 而大屏=0、136 个 null、81 个大屏无行。peak 不能当 per-mid 指标。
- 《黎明前的黑暗》songs_meta 指向 002KU 且 peak=23459；大屏 002KU peak=0，003k peak=23459 → 23,459 属于 003k，不属于 002KU。
- vocal_measurements 有 42 行 song 为空；去空后 663 首，与文件 counts.songs 一致。

## 七、SQLite

`temp/phase0/phase0.db`（本地，不入 git）；视图 `v_duoting` 可直接看六个版本。

