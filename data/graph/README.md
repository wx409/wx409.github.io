# Phase 0 歌曲版本账本（data/graph）

> 2026-12-13 起。目标：让每个数字都能回答「哪个 mid、哪个版本、什么口径」。

## 文件

| 文件 | 用途 |
|---|---|
| `song_registry.json` | 机读账本：733 版本 / 699 work（549 歌 = 361 指数追踪 + 183 巡演档案 + 5 仅现场；+ 138 节目 + 12 宣传物料）/ 161 变体组 / 295 巡演标题 / 测量行 |
| `song_registry_summary.md` | 人读摘要：总账、六版本示例、口径对照、待解清单 |

本地 SQLite：`temp/phase0/phase0.db`（不入 git；视图 `v_duoting`）。

## 三条硬规则

1. **`mid` 是版本身份；`base_name` 是 work 身份。** 不按名字合并版本。
2. **`canonical_mid` 永久留空。** 每个 work 用 `preferred_mid + preferred_reason`；页面取 preferred 时必须显示来源行。
3. **低音带读数（<61.0Hz）与 58.2Hz（A#1）不进统计。** 源记录带 `low_status`。

## 重建

```powershell
python -X utf8 project_b\build_song_registry.py
python -X utf8 project_b\audit_song_registry.py
```

## 场次口径（2026-12-13 裁定）

- `setlist_shows = 66 = 59 巡演 + 5 签唱 + 2 其他`
  - 其他：2019-04-14 忆声有你生日见面会、2021-12-18 重庆新歌分享会
- `activity_dates = 384`（全部公开活动日期，**不与 setlist_shows 混用**）
- 旧「64 场」「65 场」作废。

## 定点补录脚本（生成器不认识 extra 场次时用）

```powershell
python -X utf8 project_b\apply_extra_show_to_graph.py      # entity_index + KB 补 2019-04-14
python -X utf8 project_b\apply_songs_meta_peak_audit.py    # songs_meta peak 审计/停显
python -X utf8 project_b\apply_sub_b1_marks.py            # 低音带 / 58.2 标记与重算
```

> 注意：`build_kb_graph.py` 当前重跑会把 KB 回退到旧版（1543/1217/2108）；修好前不要直接重跑。
