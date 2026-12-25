#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""song_growth.py —— 同曲跨年「成长线」可视化（自动生成）

数据源（自动读取，无需手工整理）：
  data/quality_batch.jsonl   现场逐条（Praat 指标）
  data/quality_studio.jsonl  录音室逐条

产出：
  data/song_growth.json      每首跨年曲的逐年中位数（页面数据源）
  data/成长线_音质.md         可读表格
  growth.html                交互页面（本地 ECharts，无需联网）

判定「跨年曲」：同一首歌（去序号/去重名后缀）在 ≥3 个不同年份有测量记录。

用法：
  python -X utf8 project_b/song_growth.py
  python -X utf8 project_b/song_growth.py --min-years 2    # 放宽到 2 年
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
HTML = ROOT / "growth.html"
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402

METRICS = [
    ("hnr_db", "HNR 干净度", "dB"),
    ("praat_f0_p2", "F0 2%分位（低音触达）", "Hz"),
    ("praat_f0_median", "F0 中位（常用音区）", "Hz"),
    ("f1_med", "F1（声道/元音）", "Hz"),
    ("f2_med", "F2（前后位置）", "Hz"),
    ("jitter_local", "jitter（音高抖动）", ""),
    ("shimmer_local", "shimmer（音量抖动）", ""),
]


def norm_song(s: str) -> str:
    s = str(s or "").strip()
    s = re.sub(r"^\s*\d+[\.\s、_]*", "", s)        # 去前导序号
    s = re.sub(r"^\s*第[一二三四五六七八九十]+[首曲]?\s*", "", s)
    s = re.sub(r"\s*[（(]\s*\d+\s*[)）]\s*$", "", s)  # 去 "(2)" 重复后缀
    s = re.sub(r"[_\-]+\d+$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


SKIP_WORDS = ("talk", "串场", "点歌", "采访", "互动", "花絮", "清唱合", "组曲串烧")


def is_talk(name: str) -> bool:
    low = name.lower()
    return any(w.lower() in low for w in SKIP_WORDS)


def load_rows():
    try:
        from quality_filter import clean
        kept, _ = clean(write_report=False)
        rows = []
        for r in kept:
            song = norm_song(r.get("song") or Path(str(r.get("path") or "")).stem)
            if not song or is_talk(song):
                continue
            d = str(r.get("date") or "")
            r["_song"] = song
            r["_year"] = d[:4] if len(d) >= 4 else "未标注"
            r["_live"] = r.get("tier") in ("S", "B")
            rows.append(r)
        return rows
    except Exception:
        pass
    rows = []
    for name in ("quality_batch.jsonl", "quality_studio.jsonl"):
        p = DATA / name
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            song = norm_song(r.get("song") or Path(str(r.get("path") or "")).stem)
            if not song or is_talk(song):
                continue
            d = str(r.get("date") or "")
            r["_song"] = song
            r["_year"] = d[:4] if len(d) >= 4 else "未标注"
            r["_live"] = r.get("tier") in ("S", "B")
            rows.append(r)
    return rows


def med(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(statistics.median(vals), 2) if vals else None


def build(min_years: int):
    rows = load_rows()
    by_song = defaultdict(list)
    for r in rows:
        by_song[r["_song"]].append(r)

    out = []
    for song, rs in by_song.items():
        years = defaultdict(list)
        for r in rs:
            years[r["_year"]].append(r)
        real_years = [y for y in years if y.isdigit()]
        if len(real_years) < min_years:
            continue
        rec = {"song": song, "total": len(rs), "years": []}
        for y in sorted(real_years):
            grp = years[y]
            item = {"year": y, "n": len(grp)}
            for key, _, _ in METRICS:
                item[key] = med([g.get(key) for g in grp])
            rec["years"].append(item)
        p2s = [y["praat_f0_p2"] for y in rec["years"] if isinstance(y.get("praat_f0_p2"), (int, float))]
        rec["lowest_p2"] = min(p2s) if p2s else None
        rec["is_low"] = bool(p2s and min(p2s) <= 82.0)
        out.append(rec)
    out.sort(key=lambda x: (not x.get("is_low"), -len(x["years"]), -x["total"]))
    return out, len(rows)


def build_yearly():
    """所有测量按年份的汇总（不区分曲目），保证 2019–2026 每年都有数。"""
    rows = load_rows()
    from collections import defaultdict
    by = defaultdict(list)
    for r in rows:
        y = r["_year"]
        if y.isdigit():
            by[y].append(r)
    out = []
    for y in sorted(by):
        rs = by[y]
        item = {"year": y, "n": len(rs)}
        for key, _, _ in METRICS:
            item[key] = med([x.get(key) for x in rs])
        out.append(item)
    return out


def render_md(songs):
    lines = ["# 同曲跨年成长线（音质维度）", "",
             f"共 **{len(songs)}** 首跨年曲（≥3 个年份有测量）。数据由 `project_b/song_growth.py` 自动生成。",
             "", "| 曲目 | 年数 | 年份跨度 | HNR 变化 | 低音触达变化 |", "|---|---|---|---|---|"]
    for s in songs:
        ys = s["years"]
        hnr = [y["hnr_db"] for y in ys if y["hnr_db"]]
        p2 = [y["praat_f0_p2"] for y in ys if y["praat_f0_p2"]]
        h_txt = f"{hnr[0]}→{hnr[-1]}" if len(hnr) >= 2 else "—"
        p_txt = f"{p2[0]}→{p2[-1]}" if len(p2) >= 2 else "—"
        lines.append(f"| {s['song'][:20]} | {len(ys)} | {ys[0]['year']}–{ys[-1]['year']} | {h_txt} | {p_txt} |")
    lines += ["", "> 口径：demucs 分离人声 → Praat；每格为该年所有测量场次的中位数。", ""]
    return "\n".join(lines)


def live_years_map():
    """曲名 -> 实际唱过的年份（来自 songs_meta.live 的演出记录）。"""
    try:
        import json as _j
        from pathlib import Path as _P
        meta=_j.loads((_P(r"D:\wx409.github.io\data\songs_meta.json")).read_text(encoding="utf-8"))["songs"]
    except Exception:
        return {}
    out={}
    for k,v in meta.items():
        name=v.get("name") or k
        ys=set()
        for x in (v.get("live") or []):
            d=str(x.get("date") or "")
            if len(d)>=4 and d[:4].isdigit(): ys.add(d[:4])
        if ys: out[str(name)]=sorted(ys)
    return out


def lowc_rows():
    """读 Low C 触达榜（若存在），返回前 15 行。"""
    import json as _j
    from pathlib import Path as _P
    p = _P(r"D:\wx409.github.io\data\LowC触达榜.json")
    if not p.exists():
        return []
    try:
        d = _j.loads(p.read_text(encoding="utf-8"))
        return (d.get("ranked") or [])[:15]
    except Exception:
        return []


def render_html(songs, total_rows, yearly, lowc=None):
    years_all = sorted({str(y["year"]) for s in songs for y in s["years"] if str(y["year"]).isdigit()})
    data_json = json.dumps({"songs": songs, "metrics": METRICS, "total": total_rows,
                            "years": years_all, "yearly": yearly, "lowc": lowc or []},
                           ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>同曲跨年成长线｜王晰现场与录音室音质变化</title>
<meta name="description" content="同一首歌跨年份（2014–2026）的客观音质指标变化：HNR 干净度、低音触达（F0 2%分位）、音区、共振峰。数据由分离人声 + Praat 实测，每次登记新场次后自动更新。">
<link rel="stylesheet" href="assets/brand.css">
<script src="assets/echarts.min.js"></script>
<style>
 body {{ font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Noto Serif SC",serif;line-height:1.75;max-width:1100px;margin:0 auto;padding:20px;color:#333;background:#fdfbf7; }}
 h1 {{ color:#1a1a1a;border-bottom:3px solid #c41e3a;padding-bottom:10px; }}
 h2 {{ border-left:4px solid #c41e3a;padding-left:12px;margin-top:32px; }}
 .nav {{ background:#f8f9fa;padding:14px;border-radius:8px;margin-bottom:18px; }}
 .nav a {{ color:#c41e3a;margin-right:14px;text-decoration:none;font-weight:500; }}
 .sub {{ color:#666;font-size:14px; }}
 .panel {{ display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start; }}
 #songlist {{ flex:0 0 260px;max-height:620px;overflow:auto;background:#fff;border:1px solid #eee;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.05); }}
 #songlist div {{ padding:8px 12px;cursor:pointer;border-bottom:1px solid #f4f4f4;font-size:14px; }}
 #songlist div:hover {{ background:#fdf3f4; }}
 #songlist div.active {{ background:#c41e3a;color:#fff; }}
 #chartbox {{ flex:1 1 620px;min-width:520px;background:#fff;border:1px solid #eee;border-radius:10px;padding:8px;box-shadow:0 1px 4px rgba(0,0,0,.05); }}
 #chart {{ width:100%;height:420px; }}
 table {{ border-collapse:collapse;width:100%;margin-top:14px;font-size:13px;background:#fff; }}
 th,td {{ border:1px solid #eee;padding:6px 8px;text-align:right; }}
 th {{ background:#faf7f7; }}
 td:first-child,th:first-child {{ text-align:left; }}
 .note {{ color:#777;font-size:13px;margin-top:14px; }}
</style>
</head>
<body>
<div class="nav"><a href="index.html">首页</a><a href="acoustic-report.html">声学报告</a><a href="data-timeline.html">数据时间线</a><a href="voice.html">声线</a></div>
<h1>同曲跨年成长线</h1>
<p class="sub">同一个曲目在不同年份的客观指标变化（🔻 标记 = 现场唱到 E2 82Hz 以下的低音曲，用来对照 Low C 参考线）。数据来源：现场 {total_rows} 条测量（分离人声 + Praat 实测）。
每次夜班登记新场次后，本页自动重新生成。</p>

<div class="panel">
  <div id="songlist"></div>
  <div id="chartbox">
    <div id="chart"></div>
    <div id="meta" class="sub" style="padding:4px 10px"></div>
  </div>
</div>

<h2>低音参考：Low C 触达榜</h2>
<div id="lowctbl" class="sub"></div>
<p class="note">按「最低可持续音」排序（连续发声 ≥0.30 秒、抖动 &lt;1 半音）。Low C = 65.4 Hz；低于它的行标红。</p>

<h2>全部曲目的年度概览（2019–2026）</h2>
<div id="allyears" style="width:100%;height:320px;background:#fff;border:1px solid #eee;border-radius:10px"></div>
<p class="note">这张图不挑曲目，把该年所有测量放在一起取中位数——所以每一年都有数，适合看「整体状态」；上面那张是单曲视角，空着的年份代表这一年没有这首曲目的测量。</p>

<h2>年份覆盖</h2>
<div id="yearcov" class="sub"></div>
<h2>逐年明细</h2>
<table id="tbl"></table>
<p class="note">
口径：每格为该年所有测量场次的中位数。HNR 越大越干净（dB）；F0 2%分位越低说明低音触达越深（Hz）；
F0 中位代表常用音区；F1/F2 与音色有关，不做"好坏"判断。趋势图仅供观察，不作因果结论。
</p>

<script>
const DATA = {data_json};
const echart = echarts.init(document.getElementById('chart'));
const metrics = DATA.metrics;

function renderSong(idx) {{
  document.querySelectorAll('#songlist div').forEach((d,i)=>d.classList.toggle('active', i===idx));
  const s = DATA.songs[idx];
  const span = DATA.years && DATA.years.length ? DATA.years : s.years.map(y=>y.year);
  const map = {{}}; s.years.forEach(y=>map[y.year]=y);
  const series = metrics.slice(0,3).map((m,mi) => ({{
    name: m[1],
    type: 'line',
    smooth: true,
    symbolSize: 8,
    yAxisIndex: mi === 0 ? 0 : 1,
    data: span.map(y=>map[y]?map[y][m[0]]:null),
    connectNulls: true
  }}));
  echart.setOption({{
    tooltip: {{trigger:'axis'}},
    legend: {{bottom:0, itemGap:18}},
    grid: {{left:60,right:60,top:40,bottom:56}},
    xAxis: {{type:'category', data:span, name:'年份'}},
    yAxis: [
      {{type:'value', name:'HNR (dB)', scale:true}},
      {{type:'value', name:'频率 (Hz)', scale:true}}
    ],
    series: series.concat([{{
      name:'Low C（65.4Hz）', type:'line', yAxisIndex:1,
      data: span.map(()=>65.4), symbol:'none',
      lineStyle:{{type:'dashed', width:1.5, color:'#999'}}, itemStyle:{{color:'#999'}}
    }}])
  }}, true);
  const ly = (s.live_years && s.live_years.length) ? ('；唱过（含点歌/非巡演）：' + s.live_years.join('/')) : '';
  document.getElementById('meta').textContent = s.song + ' ｜ 共 ' + s.total + ' 次测量，覆盖 ' + s.years.length + ' 个年份' + ly;
  const keys = metrics.map(m=>m[0]);
  let html = '<tr><th>年份</th><th>次数</th>' + metrics.map(m=>'<th>'+m[1]+'</th>').join('') + '</tr>';
  if (s.live_years && s.live_years.length) {{
    html += '<tr><td><b>唱过</b></td><td colspan="' + (metrics.length + 1) + '" style="text-align:left;color:#c41e3a">' + s.live_years.join('、') + '（含点歌/非巡演；空白年份=当年未唱或没有音源）</td></tr>';
  }}
  for (const y of s.years) {{
    html += '<tr><td>'+y.year+'</td><td>'+y.n+'</td>' + keys.map(k=>'<td>'+(y[k]===null?'—':y[k])+'</td>').join('') + '</tr>';
  }}
  document.getElementById('tbl').innerHTML = html;
}}

const list = document.getElementById('songlist');
DATA.songs.forEach((s,i)=>{{
  const d = document.createElement('div');
  const ys = s.years.map(y=>y.year);
  d.textContent = (s.is_low ? '🔻 ' : '') + s.song + '（' + ys.length + '年：' + ys[0] + '–' + ys[ys.length-1] + '）';
  d.onclick = ()=>renderSong(i);
  list.appendChild(d);
}});
// 默认选「年份最多」的那首，避免一进来就看到有缺口的曲线
let bestI = 0, bestN = -1;
DATA.songs.forEach((s,i)=>{{ if (s.years.length > bestN) {{ bestN = s.years.length; bestI = i; }} }});
if (DATA.songs.length) renderSong(bestI);
// 年份覆盖统计
(function(){{
  const cnt = {{}};
  DATA.songs.forEach(s=>s.years.forEach(y=>{{cnt[y.year]=(cnt[y.year]||0)+1;}}));
  const ys = DATA.years || Object.keys(cnt).sort();
  document.getElementById('yearcov').innerHTML =
    '各年份有测量记录的曲目数：' + ys.map(y=>y+' → '+(cnt[y]||0)+' 首').join('　｜　') +
    '<br><span style="color:#999">空年份代表该年没有这首曲目的测量记录，不代表没唱；曲目列表里的「n」是该年的测量场次数。</span>';
}})();
// Low C 触达榜
(function(){{
  var host = document.getElementById('lowctbl');
  if (!host || !DATA.lowc || !DATA.lowc.length) {{ if (host) host.textContent = '暂无数据'; return; }}
  var h = '<table style="border-collapse:collapse;width:100%;font-size:13px;background:#fff">' +
    '<tr>' + ['#','曲目','最低可持续音','时间戳','时长','来源'].map(function(x){{
      return '<th style="border:1px solid #eee;padding:6px 8px;background:#faf7f7;text-align:left">'+x+'</th>';
    }}).join('') + '</tr>';
  DATA.lowc.forEach(function(r,i){{
    var low = r.freq < 65.406;
    h += '<tr>' + [i+1, r.song, r.freq+' Hz', fmt(r.ts), (r.dur||0).toFixed(2)+'s', r.source].map(function(v,j){{
      return '<td style="border:1px solid #eee;padding:6px 8px;' + (low?'color:#c41e3a;font-weight:'+(j===2?700:400):'') + '">'+v+'</td>';
    }}).join('') + '</tr>';
  }});
  h += '</table>';
  host.innerHTML = h;
  function fmt(t){{ if (t==null) return '—'; var m=Math.floor(t/60), s=(t%60).toFixed(2); return (m<10?'0':'')+m+':'+(s<10?'0':'')+s; }}
}})();

// 年度概览图
try {{ if (DATA.yearly && DATA.yearly.length) {{
  const ec2 = echarts.init(document.getElementById('allyears'));
  ec2.setOption({{
    tooltip: {{trigger:'axis'}},
    legend: {{bottom:0}},
    grid: {{left:56,right:56,top:30,bottom:52}},
    xAxis: {{type:'category', data: DATA.yearly.map(d=>d.year)}},
    yAxis: [{{type:'value', name:'HNR (dB)', scale:true}}, {{type:'value', name:'Hz', scale:true}}],
    series: [
      {{name:'HNR', type:'line', smooth:true, data: DATA.yearly.map(d=>d.hnr_db)}},
      {{name:'低音触达 F0 2%', type:'line', smooth:true, yAxisIndex:1, data: DATA.yearly.map(d=>d.praat_f0_p2)}},
      {{name:'常用音区 F0 中位', type:'line', smooth:true, yAxisIndex:1, data: DATA.yearly.map(d=>d.praat_f0_median)}},
      {{name:'Low C（65.4Hz 参考）', type:'line', yAxisIndex:1, data: DATA.yearly.map(()=>65.4),
        symbol:'none', lineStyle:{{type:'dashed', width:1.5, color:'#888'}}, itemStyle:{{color:'#888'}}}}
    ]
  }});
  window.addEventListener('resize', ()=>ec2.resize());
}} }} catch(e) {{ console.error('yearly chart failed', e); }}
window.addEventListener('resize', ()=>echart.resize());
</script>
</body>
</html>
"""


def main():
    # P0 严格限用：growth.html 属已隔离旧声学页，禁止任何直达调用/守护重新生成旧读数页。
    if legacy.is_quarantined_path(HTML, ROOT):
        legacy.enforce(ROOT)
        print("growth.html 已按 v1.0 严格限用策略隔离（quarantine STUB）；跳过旧成长线声学页重新生成，旧数据文件保留不删")
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-years", type=int, default=2)
    args = ap.parse_args()
    songs, total = build(args.min_years)
    if not songs:
        print("没有满足条件的跨年曲"); return 1
    ly = live_years_map()
    # 文件层面的「唱过」证据（含点歌、非巡演）
    perf = {}
    try:
        perf = json.loads((DATA / "song_performed_years.json").read_text(encoding="utf-8"))
    except Exception:
        perf = {}
    for s_ in songs:
        name = s_["song"]
        cand = set(ly.get(name) or ly.get(re.sub(r"（.*?）", "", name)) or [])
        pv = perf.get(name) or {}
        cand |= set(pv.get("years") or [])
        s_["live_years"] = sorted(cand)
    yearly = build_yearly()
    years_all = sorted({str(y["year"]) for s in songs for y in s["years"] if str(y["year"]).isdigit()})
    (DATA / "song_growth.json").write_text(
        json.dumps({"songs": songs, "metrics": METRICS, "total": total,
                    "years": years_all, "yearly": yearly}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    (DATA / "成长线_音质.md").write_text(render_md(songs), encoding="utf-8")
    HTML.write_text(render_html(songs, total, yearly, lowc_rows()), encoding="utf-8")
    print(f"跨年曲 {len(songs)} 首（≥{args.min_years} 年）；数据源 {total} 条")
    print(f"写出 data/song_growth.json / data/成长线_音质.md / growth.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
