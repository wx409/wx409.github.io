# 演出效应与口径敏感性：重算说明（公开版）

> 页面：`dashboard/analysis-v2.html` ｜ 公开数据：`dashboard/stats-v2.json` ｜ 市场报告：`analysis/CLAIMS.md`
>
> **范围（2026-12-25 收口）**：本说明与公开页面只覆盖**演出市场效应**与**口径敏感性**。旧版声学测量内容已停止现行引用：其全文、原始数据与历史断言不进入本仓库、公开页面、公开 JSON 或自动报告。撤回状态、版本与 SHA256 凭证见短状态文件 [`analysis/ACOUSTIC_STATUS.md`](ACOUSTIC_STATUS.md)；旧公开 URL `/dashboard/vocal_claims.json` 只保留严格状态 stub。现行声学口径仅见严格限定版：<https://wx409.github.io/acoustic-v1.html>。

## 一、回答什么问题

把「演出之后指数涨了多少」从裸百分比改成带区间、可复核、能说明口径敏感性的结论：

1. **演出后的逐日效应**：同一场演出里，把「歌单上被演唱的曲目」与「同场未演唱的对照曲目」相减，再看相对于演出前的逐日变化（同场 DiD，事件级 bootstrap）。
2. **换个基线结论变不变**：同一批演出更换事前基线窗与事后观察窗，列出效应量级、95% CI、为正场次占比与 n。
3. **口径与限制**：只谈市场指数口径；指数是平台相对值，日期存在断档，短间隔场次窗口可能重叠，相关不等于因果。

本公开页不展示旧版声学测量内容，也不把旧读数与本页市场效应混读。

## 二、现行数据流（全部相对工作树）

```
dashboard/dashboard_view.json              ← 市场事件/曲目日频聚合
dashboard/dashboard_view.json + raw cache  → analysis/out/raw_panel.parquet（build_panel_raw.py；默认只读既有 raw 归档，WX409_ANALYSIS_CACHE_ONLY=1 时仅用本地缓存）
  ├─ build.py          → out/{panel_song_day,event_song,events}.parquet（仅市场面板）
  ├─ stats_did.py      → out/{event_window.parquet,did_stats.json}（pyfixest 可用时附固定效应系数；缺依赖时保留 DiD 标量/事件级 bootstrap 与敏感性所需窗口）
  ├─ stats_sensitivity.py → out/sensitivity.json
  ├─ curve_did.py      → out/curve.json
  ├─ make_assets.py    → out/stats-v2.json（公开投影：仅 source + tour；不含旧声学块）
  └─ render_claims.py  → analysis/CLAIMS.md（仅市场效应与口径敏感性）
PowerShell analysis/run_all.ps1 复制：
  out/stats-v2.json → dashboard/stats-v2.json
  analysis/page_template.html → dashboard/analysis-v2.html
  analysis/vocal_claims_withdrawn_stub.json → dashboard/vocal_claims.json（严格 stub）
```

- 入口：`pwsh -File analysis/run_all.ps1`（相对脚本位置定位工作树；不写固定 `D:\` 或 `E:\` 路径；生产定时任务调用同一脚本，市场指数任务本身保留，不关闭）。
- 依赖环境：优先使用 `analysis/.venv/Scripts/python.exe`；可用 `WX409_ANALYSIS_PY` 覆盖解释器；`WX409_ANALYSIS_CACHE_ONLY=1` 用于隔离复核时不读取外部 raw 归档。
- 逐字稿/旧声学计算脚本不在公开流水线步骤中；旧声学脚本若手工单独运行，只允许写入仓库外的私有 legacy 目录并附 `status=legacy_withdrawn` / `not_for_public_citation=true` / `superseded_by=https://wx409.github.io/acoustic-v1.html`，不得写入 `dashboard/`、`analysis/CLAIMS.md` 或其他公开路径。

## 三、公开 JSON 字段（`dashboard/stats-v2.json`）

- `schema`: `analysis-v2-public/v1`；`status`: `current_market_effects_only`
- `generated_at`
- `source`: 原始日频面板来源文件名（仅 basename）、sha256、行数、日期数、起止日期
- `tour`: `n_events`、`curve`（相对日效应与 95% CI）、`week1_pct`、`heterogeneity`、`sensitivity`（口径敏感性单元格）
- `scope` / `strict_acoustic_url` / `notice`

## 四、撤回声学内容的公开边界

- 只保留短状态文件 `analysis/ACOUSTIC_STATUS.md`（状态/版本/SHA256）与旧 URL 的严格 stub；不包含旧全文、原始数据、旧统计值或旧结论。
- 历史原件（完整原件按 SHA256）只保存在私有 artifacts，不随仓库、站点、sitemap、KB、搜索或公开 payload 发布。

现行声学口径严格限定版：<https://wx409.github.io/acoustic-v1.html>。
