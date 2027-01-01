# -*- coding: utf-8 -*-
"""build_live_material_ledger.py —— 现场素材台账（机器 + 人读 + 站内页）

数据源（全部现算，不手写数字）：
  · 候选池 `E:\wx\论文素材_王晰作传\音域分析\轨迹\轨迹素材库.json`（songs[].items[]）
  · 来源台账 `E:\wx\论文素材_王晰作传\音域分析\场次音频\来源台账.json`（items[]）
  · 现场层 `D:\wx409.github.io\data\archive_stage_tour.json`（rows[]，逐素材实测）
输出：
  · data/live_material_ledger.json（机器）
  · data/live_material_ledger.md（人读）
  · live-materials.html（站内页，可筛选；进 sitemap/底部索引，不进主导航）
风险/失败/跳过也落台账（不只记成功）。
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SITE = Path(__file__).resolve().parent.parent
D = SITE / "data"
POOL = Path(r"E:\wx\论文素材_王晰作传\音域分析\轨迹\轨迹素材库.json")
LEDGER = Path(r"E:\wx\论文素材_王晰作传\音域分析\场次音频\来源台账.json")
STAGE = D / "archive_stage_tour.json"
OUT_JSON = D / "live_material_ledger.json"
OUT_MD = D / "live_material_ledger.md"
OUT_HTML = SITE / "live-materials.html"
SEARCH = D / "site_search_index.json"


def load(p, d=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return d


def kind_of(title: str) -> str:
    t = str(title)
    if "4K" in t or "字幕" in t:
        return "4K字幕"
    if "串烧" in t or "组曲" in t or "合集" in t:
        return "串烧"
    if "剪辑" in t or "混剪" in t:
        return "剪辑"
    if "直拍" in t or "近景" in t:
        return "直拍"
    return "其他"


HISTORY_NOTE = (
    "候选来自轨迹素材池。历史现场层为旧派生记录。"
    "严格同名历史匹配率仅比较两个集合中的非空曲名，"
    "不核实演出、演唱者、版本、音域或声乐能力。"
    "行内状态、等级及指标保留历史处理含义。"
)

ACOUSTIC_URL = "https://wx409.github.io/acoustic-v1.html"


def title_overlap(rows, rows_out):
    """严格沿用旧曲名取值，不做大小写、空格或别名归并。"""
    candidates = {r["song"] for r in rows if r["song"]}
    historical = {
        r.get("song") for r in rows_out if r.get("song")
    }

    matched = candidates & historical
    gaps = sorted(candidates - historical)
    historical_only = sorted(historical - candidates)

    pct = (
        round(100 * len(matched) / len(candidates), 1)
        if candidates else None
    )

    return {
        "songs": len(candidates),
        "processed_songs": len(historical),
        "matched_songs": len(matched),
        "gap_songs": len(gaps),
        "stage_only_songs": len(historical_only),
        "coverage_pct": pct,
        "candidate_only_titles": gaps,
        "stage_only_titles": historical_only,
    }


def coverage_label(summary):
    value = summary["coverage_pct"]
    if value is None:
        return "未知（候选曲名为空）"
    return f"{value:.1f}%"


def ledger_description(summary):
    return (
        f"候选素材 {summary['candidates']:,} 条"
        f"（{summary['songs']} 个曲名），"
        f"历史现场层 {summary['processed_materials']:,} 条"
        f"（{summary['processed_songs']} 个曲名）。"
        f"严格同名 {summary['matched_songs']} 个，"
        f"候选池独有 {summary['gap_songs']} 个，"
        f"历史层独有 {summary['stage_only_songs']} 个。"
        f"严格同名历史匹配率 {coverage_label(summary)}。"
        "仅为题录统计，不代表实演或声乐能力。"
    )


def display_status(value):
    return {
        "已完成": "历史处理记录",
        "跳过-串烧需人工切分": "历史跳过：串烧需人工切分",
    }.get(value, value)


def display_grade(value):
    return "历史派生标记" if value == "实测" else value



def main() -> int:
    pool = load(POOL)
    led = load(LEDGER)
    stage = load(STAGE)

    if (
        not isinstance(pool, dict)
        or not isinstance(pool.get("songs"), dict)
        or not isinstance(led, dict)
        or not isinstance(led.get("items"), list)
        or not isinstance(stage, dict)
        or not isinstance(stage.get("rows"), list)
    ):
        print("[error] 素材台账输入缺失、不可读或结构异常；未更新输出")
        return 2

    from material_date_roles import load_roles, resolve_live_role, date_cell_html, role_markdown
    from material_identity_roles import project_ledger
    roles = load_roles(D / "material_source_date_roles.json")
    rows_out = stage.get("rows") or []

    # 现场层按 BV/标题索引
    by_bv = defaultdict(list)
    for r in rows_out:
        bv = re.search(r"(BV[0-9A-Za-z]{10})", str(r.get("bv") or r.get("tag") or ""))
        if bv:
            by_bv[bv.group(1)].append(r)
    led_by_bv = {}
    for it in led.get("items") or []:
        m = re.search(r"(BV[0-9A-Za-z]{10})", str(it.get("bv") or ""))
        if m:
            led_by_bv[m.group(1)] = it

    rows = []
    for song, v in (pool.get("songs") or {}).items():
        for it in (v.get("items") or []):
            bv = str(it.get("bv") or "")
            title = str(it.get("title") or "")
            st = by_bv.get(bv) or []
            l = led_by_bv.get(bv) or {}
            status = "已完成" if st else ("跳过-串烧需人工切分" if kind_of(title) == "串烧"
                                          else "候选")
            metrics = []
            if st:
                for k, lab in (("low_hz", "低音"), ("span_octaves", "跨度")):
                    if any(x.get(k) for x in st):
                        metrics.append(lab)
                if any(x.get("vibrato_rate_hz_median") for x in st):
                    metrics.append("颤音")
                if any(x.get("stability_cents_median") for x in st):
                    metrics.append("稳定性")
            row_out = {
                "bv": bv, "title": title, "song": song,
                "tour": (st[0].get("tour") if st else "") or "",
                "city": (st[0].get("city") if st else "") or "",
                "date": (st[0].get("date") if st else "") or str(it.get("pubdate") or "")[:10],
                "kind": kind_of(title), "fetched_at": str(it.get("pubdate") or "")[:10],
                "audio": bool(l), "separated": bool(st),
                "has_f0": bool(st), "metrics": metrics,
                "grade": ("实测" if st else "待复核" if l else "需人耳"),
                "status": status,
            }
            rows.append(project_ledger(resolve_live_role(row_out, it, l, st, roles), it, l, st))

    stat = title_overlap(rows, rows_out)

    summary = {
        "candidates": len(rows),
        "songs": stat["songs"],
        "processed_materials": len(rows_out),
        "processed_songs": stat["processed_songs"],
        "matched_songs": stat["matched_songs"],
        "gap_songs": stat["gap_songs"],
        "stage_only_songs": stat["stage_only_songs"],
        "coverage_pct": stat["coverage_pct"],
        "status": dict(Counter(r["status"] for r in rows)),
    }

    description = ledger_description(summary)

    doc = {
        "schema": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "as_of": max([r.get("date") or "" for r in rows_out] or [""]),
        "note": HISTORY_NOTE,
        "description": description,
        "stage_source_status": stage.get("status"),
        "evidence_scope": "historical_title_overlap_only",
        "coverage_definition": {
            "method": "strict_nonempty_title_intersection_v1",
            "numerator": "matched_songs",
            "denominator": "songs",
            "empty_denominator": None,
            "unit": "distinct_song_title",
            "acoustic_conclusion": False,
        },
        "acoustic_reference": ACOUSTIC_URL,
        "summary": summary,
        "gap_songs": stat["candidate_only_titles"],
        "stage_only_titles": stat["stage_only_titles"],
        "rows": rows,
    }

    OUT_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")

    # 人读 md
    s = doc["summary"]

    status_display = {
        display_status(k): v
        for k, v in s["status"].items()
    }

    md = [
        "# 现场素材台账｜历史题录",
        "",
        f"- 台账更新：{doc['generated_at'][:16].replace('T', ' ')}",
        f"- 历史现场层日期字段最大值：{doc['as_of'] or '未知'}",
        f"- {description}",
        f"- {HISTORY_NOTE}",
        f"- [现行声学结论及使用限制]({ACOUSTIC_URL})",
        f"- 历史状态分布：{json.dumps(status_display, ensure_ascii=False)}",
        "",
        "下表展示前400条候选记录。日期须结合来源角色阅读。",
        "",
        "| BV | 曲目 | 巡次 | 城市 | 日期 | 来源类型 | 历史字段 | 历史等级 | 状态 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for r in rows[:400]:
        date_text = r["date"]
        if r.get("date_role") == "publication_date":
            date_text += "（上传）"

        md.append(
            f"| {r['bv']} | {r['song']} | {r['tour']} | "
            f"{r['city']} | {date_text} | {r['kind']} | "
            f"{'/'.join(r['metrics']) or '—'} | "
            f"{display_grade(r['grade'])} | "
            f"{display_status(r['status'])} |"
        )

    md.extend(role_markdown(rows))

    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    # 站内页
    color = {"已完成": "#1f7a3d", "跳过-串烧需人工切分": "#b8860b", "候选": "#666", "失败": "#a8323d"}
    H = ["<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
         "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
         "<title>现场素材台账｜历史题录与匹配说明｜王晰数字档案</title>",
         f'<meta name="description" content="{html.escape(description, quote=True)}">',

         "<style>body{font:15px/1.7 -apple-system,Segoe UI,Microsoft YaHei,sans-serif;max-width:1100px;"
         "margin:24px auto;padding:0 16px;color:#222}table{border-collapse:collapse;width:100%;font-size:13px}"
         "th,td{border:1px solid #e6e6e6;padding:4px 6px;text-align:left}th{background:#faf7f7;position:sticky;top:0}"
         ".meta{color:#666;font-size:.9em}.b{display:inline-block;padding:1px 6px;border-radius:3px;color:#fff;font-size:12px}"
         "</style></head><body>", "<!-- NAV_START --><!-- NAV_END -->",
         "<h1>现场素材台账｜历史题录</h1>",
         f'<p class="meta">台账更新 '
         f'{doc["generated_at"][:16].replace("T", " ")}'
         f'｜历史现场层日期字段最大值 '
         f'{html.escape(doc["as_of"] or "未知")}</p>',
         f'<p>{html.escape(description)}</p>',
         "<h2>怎样阅读这份台账</h2>",
         f"<p>{html.escape(HISTORY_NOTE)}</p>",
         "<ul>",
         "<li>同名曲目可能来自不同场次或不同版本。</li>",
         "<li>候选池独有表示历史现场层未找到严格同名记录。</li>",
         "<li>历史处理标记仅供追溯，不表示通过现行声学审核。</li>",
         "<li>上传日期与演出日期按来源角色区分。</li>",
         "</ul>",
         '<p><a href="acoustic-v1.html">'
         '查看现行声学结论及使用限制</a></p>',
         '<p class="meta">页面展示非候选状态记录、前800条普通候选，'
         '并保留已复核演出日期记录。统计基于完整输入。</p>',

         "<p><label>巡次 <input id=\"f-tour\" placeholder=\"如 三巡\" size=\"8\"></label> "
         "<label>曲目 <input id=\"f-song\" placeholder=\"曲名\" size=\"10\"></label> "
         "<label>状态 <select id=\"f-status\"><option value=\"\">全部</option>"
         '<option value="已完成">历史处理记录</option>'
         '<option value="跳过-串烧需人工切分">历史跳过：串烧需人工切分</option>'
         '<option value="候选">候选</option>'
         '<option value="误关联（留档）">误关联（留档）</option>'
         '</select></label></p>',

         "<table id=\"tbl\"><thead><tr><th>BV</th><th>曲目</th><th>巡次</th><th>城市</th><th>日期</th>"
         "<th>来源类型</th><th>历史字段</th><th>历史等级</th><th>状态</th></tr></thead><tbody>"]
    shown = ([r for r in rows if r["status"] != "候选"]
             + [r for r in rows if r["status"] == "候选"][:800])
    # Explicit reviewed role remains visible even beyond ordinary candidate cap.
    shown += [r for r in rows if r.get("date_role") == "reviewed_performance_date" and r not in shown]
    for r in shown:
        c = color.get(r["status"], "#666")
        H.append(f"<tr data-tour=\"{html.escape(r['tour'])}\" data-song=\"{html.escape(r['song'])}\" "
                 f"data-status=\"{html.escape(r['status'])}\"><td>{html.escape(r['bv'])}</td>"
                 f"<td>{html.escape(r['song'])}</td><td>{html.escape(r['tour'])}</td>"
                 f"<td>{html.escape(r['city'])}</td><td>{date_cell_html(r)}{('（上传）' if r.get('date_role') == 'publication_date' else '')}</td>"
                 f"<td>{html.escape(r['kind'])}</td><td>{html.escape('/'.join(r['metrics']) or '—')}</td>"
                 f"<td>{html.escape(display_grade(r['grade']))}</td>"
                 f"<td><span class=\"b\" style=\"background:{c}\">"
                 f"{html.escape(display_status(r['status']))}"
                 f"</span></td></tr>")

    H.append("</tbody></table>")
    H.append("<script>(function(){var t=document.getElementById('tbl');"
             "function f(){var tour=document.getElementById('f-tour').value.trim();"
             "var song=document.getElementById('f-song').value.trim();"
             "var st=document.getElementById('f-status').value;"
             "Array.prototype.forEach.call(t.tBodies[0].rows,function(r){"
             "r.style.display=(!tour||r.dataset.tour.indexOf(tour)>=0)&&(!song||r.dataset.song.indexOf(song)>=0)"
             "&&(!st||r.dataset.status===st)?'':'none'})}"
             "['f-tour','f-song','f-status'].forEach(function(i){document.getElementById(i).addEventListener('input',f)})})();</script>")
    H.append("<p class=\"meta\">数据：<code>data/live_material_ledger.json</code>｜"
             "生成：<code>project_b/build_live_material_ledger.py</code></p></body></html>")
    OUT_HTML.write_text("\n".join(H), encoding="utf-8")

    # 搜索索引：upsert 本页
    try:
        idx = load(SEARCH)

        if not isinstance(idx, list) or not all(
            isinstance(x, dict) for x in idx
        ):
            raise ValueError("站内搜索索引不可读，保留原文件")

        idx = [
            x for x in idx
            if x.get("url") != "https://wx409.github.io/live-materials.html"
        ]

        idx.append({
            "type": "page",
            "title": "现场素材台账｜历史题录",
            "url": "https://wx409.github.io/live-materials.html",
            "text": description + " 现行声学结论见 acoustic-v1.html。",
            "keywords": [
                "现场素材",
                "历史台账",
                "候选曲名",
                "严格同名匹配",
                "来源追溯",
            ],
        })

        SEARCH.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
        print("[OK] 搜索索引已 upsert")
    except Exception as e:
        print("[warn] 搜索索引更新失败:", e)

    print(f"[ok] {OUT_JSON.name}｜{description}")
    print(f"[ok] {OUT_MD.name}｜{OUT_HTML.name}"
          f"（{OUT_HTML.stat().st_size} B）")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
