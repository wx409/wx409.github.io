# A/B/C 三链差异审计

> 2026-12-16 08:13｜只报 bug / pending 需人工看；coverage / granularity 是已知差异

## 总账

| 链 | 关键规模 |
|---|---|
| A | detail_songs 20 / song_index 1059 / unique mid 1059 / activity 216 行 208 日期 / long 1255 行 65 场 |
| B | songs_meta 707 / activity 470 行 384 日期 / setlists 66 场 1263 行 / songs_shows 66 场 1263 行 |
| C | songs 712 / facts 1730 / relations 2375 |

## bug（必须修）

- **program_status**：{'kind': 'program_status', 'count': 1, 'detail': '名称像节目但状态不是播客；见 data/graph/program_status_audit.md'}

## pending（待人工判）

- **peak_mismatch**：38｜songs_meta 已停显；尚未 per-mid 重算
- **catalog_scan**：1｜公开指数页只 1/735；不能据此选 canonical
- **base_name_review**：9｜尾部括号/组合曲/节目名；人工核

## coverage（可接受）

- activity_rows：A=216 / B=470｜A 只读王晰演出活动.xlsx；B 合并百科版 + 微博核对版
- activity_dates：A=208 / B=384｜同上；B 日期池更大
- setlist_rows：A=1255 / B=1263｜B = 长表 + extra_setlists（2019-04-14 等）
- setlist_shows：A=65 / B=66｜B 合并口径 66；A 长表 65（不含 extra）
- performance_events：A=72 / B=470｜A 的 performance_events 只是大屏近期窗口，不是全量活动表
- tour_mid_missing：A=0 / B=171｜171 个巡演标题无 xlsx mid（archive/live_only）；work 层 0 待解
- archive_not_in_tour：A=0 / B=149｜song_archive 有记录但未进任何歌单；暂不展示
- songs_meta_no_mid：A=0 / B=305｜301/313 在 song_archive；无 mid 是 archive/live_only 作品的预期，不补

## granularity（可接受，但页面必须标来源）

- identity：A=1059 个 mid / B=707 个名字 / C=712 个 song 实体｜A 按 mid；B/C 按名字，天然多对一
- curated_detail：A=detail_songs=20 / B=songs_meta=707 / C=｜大屏 detail_songs 是精选；B 是全量名字表
- duo_case：A=002KU peak=0；003k peak=23459 / B=songs_meta 002KU peak=null / peak_original=23459 / C=｜同名多 mid 的峰值被名字层重挂；不能反向证明 A 错
