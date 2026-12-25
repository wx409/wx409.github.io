# -*- coding: utf-8 -*-
"""把【市场】统计事实渲染成 analysis/CLAIMS.md（仅演出效应与口径敏感性）。

- 只读取 analysis/out/curve.json、sensitivity.json、raw_panel.manifest.json；
- 不读取任何旧声学输出；不输出旧声学能力/区间/极值/报告文字；
- 旧版报告原件已归档 analysis/legacy/ 并标 legacy_withdrawn；现行声学口径仅指向严格限定版 acoustic-v1.html。
"""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("WX409_ANALYSIS_OUT") or (HERE / "out"))
DEST = Path(os.environ.get("WX409_ANALYSIS_CLAIMS") or (HERE / "CLAIMS.md"))
STRICT_ACOUSTIC_URL = "https://wx409.github.io/acoustic-v1.html"


def main():
    curve = json.loads((OUT / "curve.json").read_text(encoding="utf-8"))
    sens = json.loads((OUT / "sensitivity.json").read_text(encoding="utf-8"))
    manifest = json.loads((OUT / "raw_panel.manifest.json").read_text(encoding="utf-8"))
    c = {x["rel"]: x for x in curve["curve"]}
    L = []
    L.append("# 自动生成的事实清单（市场效应与口径敏感性）")
    L.append("")
    L.append(f"> 生成时间 {pd_now()}；数据根源 `{manifest.get('src_file', 'raw_panel')}`"
             f"（{manifest.get('rows')} 条曲目×日 / {manifest.get('dates')} 个日期；sha256 `{str(manifest.get('sha256',''))[:12]}…`）。")
    L.append("> **本文件由 `analysis/render_claims.py` 生成，勿手改。** 仅包含演出市场效应与口径敏感性。")
    L.append("> 边界：旧版声学测量内容已停止现行引用，本报告不包含；现行声学口径仅见 "
             f"<{STRICT_ACOUSTIC_URL}>。")
    L.append("")
    L.append("## 一、演出效应（同场 DiD，事件级 bootstrap）")
    L.append("")
    L.append("| 相对日 | 效应 | 95% CI | 场次 |")
    L.append("|---|---|---|---|")
    for rel in (0, 1, 2, 3, 7, 14):
        if rel in c:
            x = c[rel]
            L.append(f"| T+{rel} | {x['effect_pct']:+.1f}% | {x['ci_lo_pct']:+.1f} – {x['ci_hi_pct']:+.1f}% | {x['n_events']} |")
    L.append("")
    L.append(f"- 首周均值 **{curve['week1_pct']:+.1f}%**；区间在 0 以上的相对日 "
             f"{sum(1 for x in curve['curve'] if x['ci_lo_pct'] > 0)} / {len(curve['curve'])}。")
    L.append("")
    L.append("## 二、口径敏感性")
    L.append("")
    L.append("| 口径 | 效应 | 95% CI | 为正场次 | n |")
    L.append("|---|---|---|---|---|")
    for cell in sens["cells"]:
        L.append(f"| {cell['label']} | {cell['did_pct']:+.1f}% | {cell['ci_lo_pct']:+.1f} ~ {cell['ci_hi_pct']:+.1f}% | "
                 f"{cell['share_positive']:.0%} | {cell['n_events']} |")
    L.append("")
    L.append("## 三、口径与限制")
    L.append("")
    L.append("- 指数为平台相对值；日期存在断档；场次间隔 <7 天时窗口重叠。")
    L.append("- 同一批演出更换事前基线窗与事后观察窗时，效应量级会随口径移动；需连同区间、场次与为正占比一起引用。")
    L.append("- 本报告仅为市场数据口径；相关不等于因果。")
    L.append(f"- 现行声学口径严格限定版：<{STRICT_ACOUSTIC_URL}>（旧版原件仅存于 `analysis/legacy/`，标 legacy，不公开引用）。")
    text = "\n".join(L) + "\n"
    DEST.write_text(text, encoding="utf-8", newline="\n")
    print(f"写出 {DEST.name}（{len(L)} 行；仅市场效应与口径敏感性）")


def pd_now():
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M")


if __name__ == "__main__":
    main()
