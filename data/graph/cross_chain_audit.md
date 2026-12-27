# A/B/C 三链差异审计

> 2026-12-27 10:29｜只报 bug / pending 需人工看；coverage / granularity 是已知差异

## 总账

| 链 | 关键规模 |
|---|---|
| A | detail_songs 18 / song_index 1141 / unique mid 1141 / activity 215 行 208 日期 / long 1252 行 65 场 |
| B | songs_meta 705 / activity 469 行 384 日期 / setlists 66 场 1260 行 / songs_shows 66 场 1260 行 |
| C | songs 710 / facts 1738 / relations 2378 |

## bug（必须修）

- **program_status**：{'kind': 'program_status', 'count': 1, 'detail': '名称像节目但状态不是播客；见 data/graph/program_status_audit.md'}

## pending（待人工判）

- **peak_mismatch**：37｜songs_meta 已停显；尚未 per-mid 重算
- **catalog_scan**：1｜公开指数页只 1/735；不能据此选 canonical
- **base_name_review**：9｜尾部括号/组合曲/节目名；人工核

## coverage（可接受）

- activity_rows：A=215 / B=469｜A 只读王晰演出活动.xlsx；B 合并百科版 + 微博核对版
- activity_dates：A=208 / B=384｜同上；B 日期池更大
- setlist_rows：A=1252 / B=1260｜B = 长表 + extra_setlists（2019-04-14 等）
- setlist_shows：A=65 / B=66｜B 合并口径 66；A 长表 65（不含 extra）
- performance_events：A=71 / B=469｜A 的 performance_events 只是大屏近期窗口，不是全量活动表
- tour_mid_missing：A=0 / B=169｜169 个歌单题名未映射 xlsx mid；作品层待解 0
- archive_not_in_tour：A=0 / B=149｜song_archive 有记录但未进任何歌单；暂不展示
- songs_meta_no_mid：A=0 / B=304｜300/304 个无 mid 名称与 song_archive 同名，不据此绑定版本

## granularity（可接受，但页面必须标来源）

- identity：A=1141 个 mid / B=705 个名字 / C=710 个 song 实体｜A 按 mid；B/C 按名字，天然多对一
- curated_detail：A=detail_songs=18 / B=songs_meta=705 / C=｜大屏 detail_songs 是精选；B 是全量名字表
- duo_case：A=002KU peak=0；003k peak=23459 / B=songs_meta 002KU peak=null / peak_original=23459 / C=｜同名多 mid 的峰值被名字层重挂；不能反向证明 A 错
