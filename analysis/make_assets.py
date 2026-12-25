# -*- coding: utf-8 -*-
"""把统计结果投影成【公开】分析页数据（仅市场效应与口径敏感性）。

公开产物：analysis/out/stats-v2.json（再由 run_all.ps1 复制到 dashboard/stats-v2.json）
- 保留：source（指数原始面板来源）、tour（n_events / curve / week1_pct / heterogeneity / sensitivity）。
- 移除：旧声学测量/能力/区间读数整块，不再读取 vocal_*.json 或 vocal.parquet，不进入公开 JSON。
- 历史计算原件已归档到 analysis/legacy/ 并标 legacy_withdrawn，不得重新复制到 dashboard。
"""
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
OUT.mkdir(parents=True, exist_ok=True)
STRICT_ACOUSTIC_URL = "https://wx409.github.io/acoustic-v1.html"


def main():
    curve = json.loads((OUT / "curve.json").read_text(encoding="utf-8"))
    sens = json.loads((OUT / "sensitivity.json").read_text(encoding="utf-8"))
    raw_manifest = json.loads((OUT / "raw_panel.manifest.json").read_text(encoding="utf-8"))

    bundle = {
        "schema": "analysis-v2-public/v1",
        "status": "current_market_effects_only",
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        "source": {"raw": str(raw_manifest["src_file"]).replace("\\", "/").split("/")[-1], "sha256": raw_manifest["sha256"],
                   "rows": raw_manifest["rows"], "dates": raw_manifest["dates"],
                   "from": raw_manifest["date_min"], "to": raw_manifest["date_max"]},
        "tour": {
            "n_events": curve["n_events"], "curve": curve["curve"], "week1_pct": curve["week1_pct"],
            "heterogeneity": curve.get("heterogeneity"),
            "sensitivity": sens["cells"],
        },
        "scope": "market_tour_effects_and_caliber_sensitivity_only",
        "strict_acoustic_url": STRICT_ACOUSTIC_URL,
        "notice": "本数据集仅投影演出市场效应与口径敏感性；旧版声学测量内容已停止现行引用，未包含在本公开 JSON 中。现行声学口径仅见严格限定版 acoustic-v1.html。",
    }
    serialized = json.dumps(bundle, ensure_ascii=False)
    assert "vocal" not in serialized.lower(), "withdrawn layer key leaked"
    (OUT / "stats-v2.json").write_text(
        json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print("写出:", OUT / "stats-v2.json", f"{len(json.dumps(bundle))//1024} KB（仅市场效应+口径敏感性）")


if __name__ == "__main__":
    main()
