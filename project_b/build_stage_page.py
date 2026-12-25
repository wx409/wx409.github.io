#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 stage.html —— 他人主导现场（综艺/晚会/商演/饭拍）音域实测页。

数据源：data/archive_stage.json（由 音域分析/生成他人主导报告.py 产出）
输出：  stage.html（Schema.org Dataset + 分类对比 + 逐条明细 + 方法与边界）

用法：python project_b/build_stage_page.py [--check]
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path
from stat_ref import p_all as _stats_pa, p_solo as _stats_ps, boundary as _stats_boundary


ROOT = Path(__file__).resolve().parent.parent

def _song_of(lo: dict) -> str:
    """曲名兜底：优先用 song 字段，其次从 tag 的 ___Pxx_曲名 解析，最后标全场素材。"""
    song = (lo.get("song") or "").strip()
    if song:
        return song
    tag = str(lo.get("tag") or "")
    m = re.search(r"___P\d+_(.+)$", tag) or re.search(r"[_ ]p\d+_(.+)$", tag, re.I)
    if m:
        return m.group(1).strip()
    if "_" in tag:
        return tag.rsplit("_", 1)[-1].strip()
    if "全程" in tag or "上半场" in tag:
        return "全场素材（未切分）"
    return "曲目待补"

SRC = ROOT / "data" / "archive_stage.json"
CROSS = ROOT / "data" / "archive_crosscheck.json"
CTX = ROOT / "data" / "archive_context_compare.json"
TOUR = ROOT / "data" / "archive_stage_tour.json"
OUT = ROOT / "stage.html"
# 长表折叠用：<details> 内的表格默认不绘制，但 DOM 仍在（爬虫仍可读、正文不删）；
# content-visibility:auto 让屏外行不参与布局，滚动到附近才渲染。
CV_STYLE = "<div style='content-visibility:auto;contain-intrinsic-size:auto 600px'>"

STYLE = """
:root{--primary:#a8323d;--gold:#b8912e;--ink:#3a322a;--muted:#8a7f6d;--bg:#faf6ef;--card:#fffdf8;--border:rgba(184,145,46,.28)}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.85;max-width:900px;margin:0 auto;padding:24px;color:var(--ink);background:var(--bg)}
.nav{background:var(--card);padding:14px 18px;border-radius:8px;margin-bottom:20px;border:1px solid var(--border);font-size:14px}
.nav a{color:var(--primary);margin-right:18px;text-decoration:none;font-weight:500}
h1{color:var(--primary);font-size:27px;border-bottom:3px solid var(--primary);padding-bottom:12px;margin-bottom:8px}
.sub{color:var(--muted);font-size:13.5px;margin:0 0 22px}
h2{color:var(--ink);margin-top:32px;border-left:4px solid var(--primary);padding-left:12px;font-size:20px}
.hl{background:#fff3cd;border-left:4px solid #e0a800;border-radius:8px;padding:14px 18px;margin:14px 0;font-size:15px}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:18px 22px;margin:14px 0}
table{width:100%;border-collapse:collapse;margin:12px 0;font-size:13.5px;background:var(--card)}
th{background:#f0ead9;text-align:left;padding:8px 10px;font-size:12.5px;color:#5a4a30;border-bottom:2px solid var(--gold)}
td{padding:7px 10px;border-bottom:1px solid #efe6d2}
details.dense{margin:10px 0 18px;border:1px solid var(--border);border-radius:8px;background:var(--card);padding:6px 12px}
details.dense>summary{cursor:pointer;color:var(--primary);font-weight:600;font-size:13.5px;padding:6px 2px}
details.dense[open]>summary{margin-bottom:6px;border-bottom:1px solid var(--border)}
.low{color:#a8323d;font-weight:700}
img{max-width:100%;height:auto;border-radius:10px;margin:12px 0;border:1px solid var(--border)}
.method{background:#eef4f0;border:1px solid #cfe3d6;border-radius:8px;padding:12px 16px;font-size:13.5px;margin:12px 0;color:#3a5545}
.caveat{font-size:12.5px;color:var(--muted);margin-top:28px;border-top:1px dashed #ccc;padding-top:14px}
/* 手机端（≤640px）：宽表在自己的框里横向滚动，避免整页被撑出视口 */
@media(max-width:640px){
 body{padding:16px 12px}
 table{display:block;width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
 th,td{white-space:nowrap;padding:6px 7px}
 details.dense{padding:4px 8px}
}
"""


_TIER_BLOCK = '''<!-- TIER-CALIBER:START（三级读数制度统一文本块，勿手改）-->
<div style="margin:14px 0;padding:12px 16px;background:#fff8f0;border:1px solid #eddcc0;border-radius:8px;font-size:14px;line-height:1.9">
<strong>三级读数制度（本站声学数据统一口径，全站一致）</strong>
<ul style="margin:6px 0 0;padding-left:22px">
<li><strong>稳定音（能力口径）</strong>：过复核门槛的最低音，可作能力结论，可进标题和对外引用句。</li>
<li><strong>触达音</strong>：实际到过的最低 F0，但未满足持续时长/复核门槛——展示但<strong>不作能力依据</strong>，不进汇总计数、不进标题。</li>
<li><strong>低音带读数</strong>：归属未完全确认（人声/乐器/念诵），标<strong>仅供参考</strong>，三不许：不进汇总、不进统计、不进对外引用句。</li>
<li style="margin-top:4px"><strong>权威源</strong>：完整口径、逐条复核状态（可主张／待复核／不可复核／已否决）与全量台账见 <a href="/acoustic-report.html">《王晰声学全量报告》</a>；本页只呈现<strong>已确权</strong>读数，口径冲突时以该报告与 <code>data/calibers.md</code> 为准。</li>
</ul>
</div>
<!-- TIER-CALIBER:END -->'''



def _highlights_block() -> str:
    """本页要点：把最低/最高/最宽等关键发现提到首屏（此前埋在对照表里）。"""
    try:
        t = json.loads(TOUR.read_text(encoding="utf-8"))
    except Exception:
        return ""
    rows = [r for r in (t.get("rows") or []) if r.get("low_hz")]
    if not rows:
        return ""
    n_have_low = len(rows)  # 有最低音读数、进首屏高亮与跨度中位的那一组
    def nm(r, k):
        return f'{esc(r.get(k + "_note"))} {r.get(k + "_hz")} Hz'
    lo = min(rows, key=lambda r: r["low_hz"])
    hi = max((r for r in rows if r.get("high_hz")), key=lambda r: r["high_hz"], default=None)
    sp = max((r for r in rows if r.get("span_octaves") and r.get("high_hz")),
             key=lambda r: r["span_octaves"], default=None)
    newest = [r for r in rows if str(r.get("tag", "")).startswith(
        ("六巡广州20260823_回", "二巡上海2021", "一巡厦门", "一巡北京收官", "四巡上海生日"))]
    # 跨度一律由显示的那一对音现算，防止数据里残留旧派生值（上游曾在极值被降级后没重算）
    def span_calc(r):
        if r.get("low_hz") and r.get("high_hz"):
            return round(math.log2(r["high_hz"] / r["low_hz"]), 2)
        return None
    parts = [
        f'<li><strong>现场最低稳定音</strong>：{nm(lo, "low")}'
        f'（《{esc(_song_of(lo))}》{esc(lo.get("tour"))}｜{esc(lo.get("city"))} '
        f'{esc(lo.get("date"))}）——这是<strong>该场、该素材已测目标段</strong>的读数，'
        f'不是无条件的人身音域下限；复核状态：{esc(lo.get("review_status") or lo.get("a3_final_note") or lo.get("verify") or "—")}</li>',
    ]
    if hi:
        parts.append(f'<li><strong>现场最高稳定音</strong>：{nm(hi, "high")}'
                     f'（《{esc(_song_of(hi))}》{esc(hi.get("tour"))}｜{esc(hi.get("city"))}）</li>')
    if sp:
        parts.append(f'<li><strong>最宽跨度</strong>：<strong>{span_calc(sp) or sp.get("span_octaves")} 个八度</strong>'
                     f'（《{esc(_song_of(sp))}》{esc(sp.get("tour"))}｜{esc(sp.get("city"))}：'
                     f'{nm(sp, "low")} → {nm(sp, "high")}；同一对音现算）</li>')
    try:
        _st = json.loads((ROOT / "data" / "stage_states.json").read_text(encoding="utf-8"))
        st_total = sum((_st.get("counts") or {}).values())
    except Exception:
        st_total = None
    tour_join = "、".join(sorted({esc(r.get("tour")) for r in rows if r.get("tour")}))
    parts.append(f'<li><strong>实测规模（三个分母，不可混用）</strong>：素材共 {len(t.get("rows") or [])} 条；'
                 f'其中有最低音读数、参与本页高亮与跨度中位的 {len(rows)} 条；'
                 + (f'进入三态台账的 {st_total} 条（其余为不可复核/未归态）。' if st_total else '')
                 + "｜" + tour_join + "</li>")
    return ('<div class="hl" style="border-left:4px solid #a8323d">'
            '<strong>📌 本页要点</strong><ul style="margin:6px 0 0 18px">'
            + "".join(parts) + '</ul></div>')

def _note(text, tag) -> str:
    """归档提示（瘦身 2.0 第六阶段）：旧页表格保留为完整快照，只加提示链接。"""
    return (f'<!-- {tag}:START（归档提示，勿手改）-->\n'
            f'<div style="margin:8px 0;padding:8px 14px;background:#faf6ee;'
            f'border-left:3px solid #b8912e;border-radius:6px;font-size:13px;color:#6b5b3a">'
            f'📌 <strong>内容已归档</strong>：{text}。<em>本页表格一律保留为完整快照，不删内容。</em></div>\n'
            f'<!-- {tag}:END -->')


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def stage_query_html() -> str:
    """现场层条件检索（2026-11-14）：把 879 行做成可筛表，纯前端，无后端。"""
    try:
        t = json.loads(TOUR.read_text(encoding="utf-8"))
    except Exception:
        return ""
    rows = t.get("rows") or []
    if not rows:
        return ""
    slim = []
    for r in rows:
        if not r.get("song"):
            continue
        slim.append([
            str(r.get("song", ""))[:40], str(r.get("city", ""))[:20], str(r.get("date", ""))[:10],
            str(r.get("low_note") or ""), r.get("low_hz"), r.get("low_dur_s"),
            r.get("density_per_s"), r.get("stability_cents"), r.get("vibrato_hz"),
            1 if r.get("claimable") else 0, 1 if r.get("claimable_soft") else 0,
        ])
    data = json.dumps(slim, ensure_ascii=False)
    return """
<section id="stage-query">
<h2>条件检索：哪一站、哪首歌</h2>
<p class="note">配套阅读：<a href="../quotes.html">王晰可引用金句总表</a>（278 条，带时间码）。</p>
<p class="note">下方表格由 <code>data/archive_stage_tour.json</code> 实时筛选（纯前端，不上传任何数据）。
常用：<b>低音</b> 最低音 ≤ 70Hz；<b>长音</b> 低音时长 ≥ 0.5 秒；<b>弱唱</b> 勾选“只看弱唱”；<b>一字一音</b> 密度 ≥ 1.8。</p>
<div class="qbar">
  <label>最低音 ≤ <input id="qLow" type="number" value="999" step="1"></label>
  <label>低音时长 ≥ <input id="qDur" type="number" value="0" step="0.1"></label>
  <label>密度 ≥ <input id="qDense" type="number" value="0" step="0.1"></label>
  <label>曲目 <input id="qSong" type="text" placeholder="如 绒花"></label>
  <label>城市 <input id="qCity" type="text" placeholder="如 上海"></label>
  <label><input id="qSoft" type="checkbox"> 只看弱唱</label>
  <label><input id="qClaim" type="checkbox"> 只看可引用</label>
  <button id="qReset" type="button">重置</button>
  <span id="qCount" class="sub"></span>
</div>
<div class="table-wrap"><table id="qTable">
<thead><tr><th>曲目</th><th>城市</th><th>日期</th><th>最低音</th><th>Hz</th><th>时长s</th><th>密度</th><th>稳定(音分)</th><th>颤音Hz</th><th>标记</th></tr></thead>
<tbody></tbody></table></div>
<script>
(function(){
  var D = """ + data + """;
  var tb = document.querySelector('#qTable tbody');
  function render(){
    var lo = parseFloat(document.getElementById('qLow').value) || 999;
    var du = parseFloat(document.getElementById('qDur').value) || 0;
    var de = parseFloat(document.getElementById('qDense').value) || 0;
    var so = (document.getElementById('qSong').value || '').trim();
    var ci = (document.getElementById('qCity').value || '').trim();
    var sf = document.getElementById('qSoft').checked;
    var cl = document.getElementById('qClaim').checked;
    var out = [], n = 0;
    for (var i=0;i<D.length;i++){
      var r = D[i];
      if (r[4] != null && r[4] > lo) continue;
      if ((r[5] || 0) < du) continue;
      if ((r[6] || 0) < de) continue;
      if (so && r[0].indexOf(so) < 0) continue;
      if (ci && r[1].indexOf(ci) < 0) continue;
      if (sf && r[10] !== 1) continue;
      if (cl && r[9] !== 1) continue;
      n++;
      if (out.length < 200) out.push(r);
    }
    out.sort(function(a,b){ return (a[4]||9999) - (b[4]||9999); });
    var html = '';
    for (var j=0;j<out.length;j++){
      var r = out[j];
      html += '<tr><td>' + r[0] + '</td><td>' + (r[1]||'—') + '</td><td>' + (r[2]||'—') + '</td>'
            + '<td class="low">' + (r[3]||'—') + '</td><td>' + (r[4] != null ? r[4] : '—') + '</td>'
            + '<td>' + (r[5] != null ? r[5].toFixed(2) : '—') + '</td>'
            + '<td>' + (r[6] != null ? r[6].toFixed(2) : '—') + '</td>'
            + '<td>' + (r[7] != null ? r[7].toFixed(1) : '—') + '</td>'
            + '<td>' + (r[8] != null ? r[8].toFixed(2) : '—') + '</td>'
            + '<td>' + (r[10] ? '弱唱' : (r[9] ? '可引用' : '')) + '</td></tr>';
    }
    tb.innerHTML = html;
    document.getElementById('qCount').textContent = '命中 ' + n + ' 条' + (n > 200 ? '（显示前 200）' : '');
  }
  ['qLow','qDur','qDense','qSong','qCity','qSoft','qClaim'].forEach(function(id){
    var el = document.getElementById(id);
    el.addEventListener('input', render); el.addEventListener('change', render);
  });
  document.getElementById('qReset').addEventListener('click', function(){
    document.getElementById('qLow').value = 999;
    document.getElementById('qDur').value = 0;
    document.getElementById('qDense').value = 0;
    document.getElementById('qSong').value = '';
    document.getElementById('qCity').value = '';
    document.getElementById('qSoft').checked = false;
    document.getElementById('qClaim').checked = false;
    render();
  });
  render();
})();
</script>
<style>
#stage-query .qbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
#stage-query .qbar input[type=number]{width:80px}
#stage-query .qbar input[type=text]{width:120px}
#stage-query table{width:100%;border-collapse:collapse;font-size:13px}
#stage-query th,#stage-query td{border-bottom:1px solid rgba(255,255,255,.08);padding:6px 8px;text-align:left}
#stage-query td.low{color:#ffc864;font-weight:600}
</style>
</section>
"""


def tour_layer_html() -> str:
    """王晰主导巡演现场层（第一层，2026-09-11）：全部数字由 data/archive_stage_tour.json 派生。"""
    try:
        t = json.loads(TOUR.read_text(encoding="utf-8"))
    except Exception:
        return ""
    s = t.get("summary") or {}
    rows = t.get("rows") or []
    if not rows or not s.get("lowest"):
        return ""
    lo = s["lowest"]
    n = s.get("n_materials")
    ver = s.get("n_verified")
    n_have_low = sum(1 for r in rows if r.get("low_hz"))
    def dash(v):
        return "—" if v is None or v == "" else v

    def _tour_low_cell(x):
        """最低稳定音单元格：已复核值为主；若未复核里存在更低读数，透明标注（防汇总与明细矛盾）。"""
        note = x.get("lowest_note")
        song = (x.get("lowest_song") or "").strip() or _song_of({"tag": x.get("lowest_tag")})
        if song.startswith("BV"):
            song = "曲目待补（" + song + "）"
        song_label = song if song.startswith("曲目待补") else "《" + song + "》"
        if not note:
            return ('<td>—（未过复核）<br><span class="sub">未过者最低 '
                    + str(x.get("lowest_note_all")) + " " + str(x.get("lowest_hz_all"))
                    + " Hz（" + esc(song_label) + "；" + str(x.get("lowest_verify_all")) + "）</span></td>")
        extra = ""
        if x.get("lowest_pending_under"):
            extra = ('<br><span class="sub">未复核中另有更低 '
                     + str(x.get("lowest_note_all")) + " " + str(x.get("lowest_hz_all"))
                     + " Hz（" + esc(_song_of({"tag": x.get("lowest_tag_all")})) + "；" + str(x.get("lowest_verify_all")) + "）</span>")
        return ('<td class="low">' + esc(note) + "（" + str(x.get("lowest_hz"))
                + " Hz，" + esc(song_label) + "）" + extra + "</td>")

    tour_rows = "\n".join(
        f'<tr><td>{esc(x["tour"])}</td><td>{esc("、".join(x.get("cities") or []))}</td>'
        f'<td>{esc((x.get("dates") or ["", ""])[0])}~{esc((x.get("dates") or ["", ""])[1])}</td>'
        f'<td>{x.get("n_materials")}</td>'
        + _tour_low_cell(x)
        + f'<td>{dash(x.get("span_median_octaves"))}</td><td>{dash(x.get("stability_median_cents"))}</td>'
        f'<td>{dash(x.get("vibrato_rate_hz_median"))}</td></tr>'
        for x in t.get("by_tour") or [])
    detail_rows = "\n".join(
        f'<tr><td>{esc(r["tour"])}</td><td>{esc(r["city"])}</td><td>{esc(r["date"])}</td>'
        f'<td class="low">{esc(r["low_note"])}</td><td>{r.get("low_hz")}</td>'
        f'<td>{esc(dash(r.get("high_note")))}</td><td>{dash(r.get("span_octaves"))}</td>'
        f'<td>{dash(r.get("stability_cents"))}</td>'
        f'<td>{str(r.get("vibrato_hz")) + "/" + str(r.get("vibrato_cents")) if r.get("vibrato_hz") else "—"}</td>'
        f'<td>{esc(r.get("a3_final_note"))}</td>'
        f'<td>{esc(dash(r.get("source_layer")))}</td>'
        + (f'<td><a href="https://www.bilibili.com/video/{esc(r.get("bv"))}" rel="noopener nofollow" target="_blank">B站原链接</a></td>'
           if r.get("bv") else "<td>—</td>")
        + '</tr>'
        for r in rows)
    # 同曲跨巡对比：曲目 × 版本，Δ 相对该曲最早的现场版本
    cross_rows = []
    for sg in t.get("by_song") or []:
        if (sg.get("n_versions") or 0) < 2:
            continue
        vers = [v for v in (sg.get("versions") or []) if v.get("low_hz")]
        full = [v for v in vers if re.match(r"^\d{4}-\d{2}-\d{2}$", str(v.get("date") or ""))]
        base = (min(full, key=lambda v: str(v["date"])) if full else (vers[0] if vers else None))
        for v in vers:
            d = ""
            if base is not None and v is base:
                d = "0.0（基线）"
            elif base and base.get("low_hz"):
                try:
                    import math as _m
                    d = f'{12 * _m.log2(float(v["low_hz"]) / float(base["low_hz"])):+.1f}'
                except Exception:
                    d = "—"
            cross_rows.append(
                f'<tr><td>{esc(sg["song"])}</td><td>{esc(v.get("tour"))}｜{esc(v.get("city"))} {esc(v.get("date"))}</td>'
                f'<td class="low">{esc(v.get("low_note"))} {v.get("low_hz")} Hz</td>'
                f'<td class="high">' + (f'{esc(v.get("high_note"))} {v.get("high_hz")} Hz'
                + (' <span class="lv">人耳确认</span>' if v.get("high_listen_verified") else '')
                if v.get("high_hz") else '<span class="src">—（人耳判定非王晰）</span>')
                + f'</td><td>{d}</td>'
                f'<td>{esc(v.get("verify"))}</td>'
                + (f'<td><a href="https://www.bilibili.com/video/{esc(v.get("bv"))}" rel="noopener nofollow" target="_blank">B站原链接</a></td>'
                   if v.get("bv") else "<td>—</td>") + '</tr>')
    # 单版本素材：只有 1 个现场版本的曲目（不进跨巡对比表，但必须可见）
    solo_rows = []
    for sg in t.get("by_song") or []:
        if (sg.get("n_versions") or 0) != 1:
            continue
        v = (sg.get("versions") or [{}])[0]
        if not v.get("low_hz"):
            continue
        bv = v.get("bv") or ""
        link = (f'<a href="https://www.bilibili.com/video/{esc(bv)}" rel="noopener nofollow"'
                f' target="_blank">来源</a>' if bv else "—")
        hi = (f'{esc(v.get("high_note"))} {v.get("high_hz")} Hz'
              + (' <span class="lv">人耳确认</span>' if v.get("high_listen_verified") else '')
              ) if v.get("high_hz") else "—"
        solo_rows.append(
            f'<tr><td>{esc(sg.get("song"))}</td>'
            f'<td>{esc(v.get("tour"))}｜{esc(v.get("city"))} {esc(v.get("date"))}</td>'
            f'<td class="low">{esc(v.get("low_note"))} {v.get("low_hz")} Hz</td>'
            f'<td class="high">{hi}</td>'
            f'<td>{esc(v.get("verify"))}</td><td>{link}</td></tr>')
    solo_html = ""
    if solo_rows:
        solo_html = ("<h3>单版本素材（目前仅 1 个现场版本，暂无可比对象）</h3>"
                     f"<details class='dense'><summary>展开 {len(solo_rows)} 条单版本读数（爬虫可读，正文不删）</summary>"
                     f"{CV_STYLE}<table><tr><th>曲目</th><th>版本（巡次·城市 日期）</th><th>最低稳定音</th>"
                     "<th>最高音</th><th>复核</th><th>来源</th></tr>"
                     + "\n".join(solo_rows) + "</table></div></details>"
                     f"<p class='sub' style='margin-top:0'>共 <strong>{len(solo_rows)} 条</strong>。"
                     "这些曲目目前只有一次现场实测记录，因此没有跨版本差值可比；"
                     "一旦补录同曲第二场，会自动升入上表参与对照。</p>")
    cross_html = ""
    if cross_rows:
        n_songs = len({r.split("</td>")[0] for r in cross_rows})
        cross_html = ("<h3>同曲对照 B：现场 ↔ 现场（跨巡同一首歌）</h3>"
                      f"<details class='dense'><summary>展开 {len(cross_rows)} 行逐版本读数（爬虫可读，正文不删）</summary>"
                      f"{CV_STYLE}<table><tr><th>曲目</th><th>版本（巡次·城市 日期）</th><th>最低稳定音</th><th>最高音</th>"
                      "<th>与最早版本差(半音)</th><th>复核</th><th>来源</th></tr>"
                      + "\n".join(cross_rows) + "</table></div></details>"
                      "<p class='sub' style='margin-top:0'>同一首歌在不同巡次/城市的现场读数，"
                      "差值相对该曲<strong>最早的现场版本</strong>（半音，正=比最早版本高）。"
                      "不同场次的调性、编配、录音条件都会影响读数，差值用于观察版本差异，不作能力排序。</p>"
                      "<p class='sub' style='margin-top:0'><strong>关于「同一场出现两行」</strong>："
                      "当同一位歌手的同一场演出存在<strong>多份独立录音</strong>（不同 UP 的现场录像）时，"
                      "本项目会<strong>分别测量并并列列出</strong> —— 这是<strong>有意为之的双源互证</strong>："
                      "两路独立音源若得出同一结论，可信度高于任何单一来源（复核判据②：同场同刻多源一致）。"
                      "因此「巡次·城市·日期」相同、而来源/BV 不同的两行，<strong>不是重复录入</strong>。</p>")
    song_blocks = []
    pair_rows = "\n".join(
        f'<tr><td>{esc(p["song"])}</td>'
        f'<td>{esc(p["tour"])}｜{esc(p["city"])} {esc(p["date"])}</td>'
        f'<td class="low">{esc(p["live_note"])} {p["live_hz"]} Hz</td>'
        f'<td>{esc(p["studio_album"])}</td>'
        f'<td>{esc(p["studio_note"])} {p["studio_hz"]} Hz</td>'
        f'<td>{p["delta_semitones"]:+.1f}</td></tr>'
        for p in (t.get("live_vs_studio_pairs") or []))
    pair_html = ""
    if pair_rows:
        n_pair_songs = len({p.get("song") for p in (t.get("live_vs_studio_pairs") or [])})
        pair_html = (_note("现场↔录音室同曲对照的最新版本见 live.html", "NOTE-SVL-LIVE-STAGE") + "\n"
                     + f"<h3>同曲对照 A：现场 ↔ 录音室（{len(t.get('live_vs_studio_pairs') or [])} 组 / {n_pair_songs} 首）</h3>"
                     "<table><tr><th>曲目</th><th>现场（巡次·城市）</th><th>现场最低稳定音</th>"
                     "<th>录音室专辑</th><th>录音室最低稳定音</th><th>差(半音)</th></tr>"
                     + pair_rows + "</table>"
                     "<p class='sub' style='margin-top:0'>同一套测量管线（分离 + 逐帧 F0 + 稳健过滤）只能把方法差异降到最小；"
                     "现场与录音室在定调、编配、录音与后期上仍然不同，因此差值只用于观察版本差异，不是能力比较。"
                     "两表覆盖范围随后续实测自动扩大。</p>"
                     + (lambda ps: (f'<p class="sub" style="margin-top:0">另有 <strong>{ps.get("excluded_pending")} 组</strong>未列入：'
                                    "现场侧读数未过复核门槛（"
                                    + esc("；".join(f'{p.get("song")} {p.get("tour")} {p.get("note")} {p.get("hz")}Hz（{p.get("verify")}）'
                                                    for p in (ps.get("excluded_detail") or [])[:4]))
                                    + '）——按本页纪律「待复核/未复核/仅参考」不作能力依据。</p>'
                                    if ps.get("excluded_pending") else "")
                         )(t.get("live_vs_studio_pair_stats") or {}))
    n_cross_songs = len({r2.get("song") for r2 in (t.get("by_song") or []) if (r2.get("n_versions") or 0) >= 2})
    compare_hint = ""
    if pair_rows or cross_rows:
        compare_hint = (f"<div class='card'><strong>本层另有两条同曲对照（就在下方）：</strong>"
                        f"<a href='#cmp-a'>A 现场 ↔ 录音室</a>（{len(t.get('live_vs_studio_pairs') or [])} 组） · "
                        f"<a href='#cmp-b'>B 现场 ↔ 现场</a>（{n_cross_songs} 首有多个现场版本）</div>")
    # 巡演 × 专辑：备注列（EP 提示 / 唱前巡曲目及其中的原唱）
    for a in (t.get("album_tour_sync") or []):
        note = []
        if a.get("album_kind") == "EP":
            note.append("该发行是 EP，无同名巡演")
        if a.get("earlier_tour_songs"):
            note.append(f"唱前巡曲目 {a['earlier_tour_songs']} 首（{a.get('earlier_tour_share_pct')}%）")
        if a.get("earlier_tour_originals"):
            note.append("其中原唱：" + "、".join(a["earlier_tour_originals"]))
        a["sync_note"] = "；".join(note) or "—"
    sync_rows = "\n".join(
        f'<tr><td>{esc(a["tour"])}「{esc(a.get("theme"))}」</td><td>{a.get("shows")}</td>'
        f'<td>{esc((a.get("date_range") or ["", ""])[0])}~{esc((a.get("date_range") or ["", ""])[1])}</td>'
        f'<td>{esc(a.get("album"))}（{esc(a.get("album_ym"))}）'
        + (f'<sup>{esc(a.get("album_kind"))}</sup>' if a.get("album_kind") == "EP" else "")
        + ("<sup>同月发行·口径待核</sup>" if a.get("album_same_month") else "")
        + f'</td><td>{a.get("album_songs_in_setlist")}/{a.get("album_songs_total")}</td>'
        f'<td>{a.get("coverage_pct")}%</td>'
        f'<td class="low">{a.get("originals_count")}/{a.get("originals_total")}（{a.get("originals_pct")}%）</td>'
        f'<td>{esc(a.get("sync_note"))}</td></tr>'
        for a in (t.get("album_tour_sync") or []))
    live_rows = "\n".join(
        f'<li>{esc(r.get("version"))}：<strong>{esc(r.get("note"))} {r.get("hz")} Hz</strong>'
        f'（可信度 {esc(r.get("trust"))}）</li>'
        for r in (t.get("live_vs_studio") or []) if r.get("kind") == "B1 复现")
    sv = next((r for r in (t.get("live_vs_studio") or []) if r.get("kind") == "同曲对照"), None)
    _st = json.loads((ROOT / "data" / "stage_states.json").read_text(encoding="utf-8"))
    _c = _st.get("counts") or {}
    st_total = sum(_c.values()) or 0
    st_claim = _c.get("claimable", 0)
    st_desc = _c.get("descriptive", 0)
    st_pend = _c.get("pending", 0)
    st_excl = _c.get("excluded", 0)
    return f'''<h2>一、王晰主导巡演现场（能力证据层）</h2>
<div class="hl">
<strong>《{esc(_song_of(lo))}》该场本曲已测段落最低 {esc(lo["note"])}（{lo["hz"]} Hz）</strong>——{esc(lo["city"])} {esc(lo["date"])}{esc(_src_note(lo))}。
复核状态：<strong>{esc(lo["verify"])}</strong>{f'，CREPE 交叉校验 {lo["crepe_hz"]} Hz' if lo.get("crepe_hz") else ""}。<br>
本层已有 {n} 条素材（场次音频实测 {s.get("n_stage_measured")} + 十曲精测并入 {s.get("n_from_precision")}），覆盖 {s.get("n_tours")} 个巡次、{s.get("n_songs")} 首曲目，其中 {ver} 条过复核门槛；
跨度中位 {s.get("span_median_octaves")} 个八度（口径：排除人耳否决读数后 n=682；含全部读数为 2.73，两值不可混用）、音符内稳定性中位 {s.get("stability_median_cents")} 音分、颤音 {s.get("vibrato_rate_hz_median")} Hz / {s.get("vibrato_extent_cents_median")} 音分（仅场次音频实测口径的指标参与该项统计）。
</div>
<div class="method">
<strong>为什么这一层才算「现场能力」：</strong>巡演由他本人主导——选曲、调性、编排、曲目位置由他决定，唱什么、唱到多低是他自己的选择。
他人主导的舞台（综艺/晚会/商演/饭拍）由节目组选曲、电视混音、伴唱叠加共同决定，<strong>只能作互证，不能当作他的现场能力上限</strong>。
两层的测量管线相同（人声分离 → 逐帧 F0 → 稳健过滤），方法差异已被压到最小；
但曲目、定调、编配、录音条件与归属判定仍然不同，所以两层只能互证，不能直接相减。
</div>
<div class="method">
<strong>数量口径（五种数量不可混用）：</strong>
<ul style="margin:6px 0 0;padding-left:22px">
<li><strong>巡演轮次</strong>：本页实测覆盖 {s.get("n_tours")} 个巡次标签（含巡演与签售等场次类型；与「六轮巡演」不是同一统计范围，后者专指个人巡回音乐会）</li>
<li><strong>独立场次</strong>：全站 64 场＝六轮巡演 59 + 签唱会 5（不与素材条数混算）</li>
<li><strong>上传／剪辑素材</strong>：{n} 条（同一场可有多个上传或剪辑，仍按素材计）；其中 <strong>{n_have_low}</strong> 条有最低音读数（首屏高亮、跨度中位按这一组算）</li>
<li><strong>进入统计的读数</strong>：{ver} 条过复核门槛；其中达到 claimable 规则 {s.get("n_claimable")} 条——<strong>该状态不等同于 {s.get("n_claimable")} 条独立发布主张</strong></li>
<li><strong>同曲跨场版本</strong>：102 个（12 首，见 <a href="versions.html">同曲跨场矩阵</a>；与"场次""素材"是不同单位）</li>
</ul>
</div>
<div class="method">
<strong>同曲跨场直连（本站不在此页重算）：</strong>
本页只展示现场证据；同一首歌跨场次的版本数、纳入数、待判数与可引用句，
统一由 <a href="versions.html">versions.html</a> 与主张库提供
（当前：12 首 / 102 版 / 纳入 87 / 待判 11 / 未过门槛 4）。
</div>
<div class="method">
<strong>这一页回答什么：</strong>不是"谁最低"，而是——哪些歌有多个现场资料；哪些版本测的是同一目标段；
哪些只在描述读数分布；哪些能支持"在这些素材里反复完成同一个音乐任务"；
以及调性、编配、素材质量还限制了什么。<strong>极端音排不成名次，只能标出它站在哪一层证据上。</strong>
</div>
<div class="method">
<strong>两个词要说清：</strong>「未过门槛」是<strong>测量筛选结果</strong>（时长/HNR/强度不足），不是对演唱质量的评价；
「待判」是<strong>归属或复核未完成</strong>，同样不是否定。
</div>
<div class="method">
<strong>条目三态（{st_total} 条已归态素材；素材总 {n} 条，其余 {n - st_total} 条为不可复核/未归态，不进三态统计）：</strong>
<ul style="margin:6px 0 0;padding-left:22px">
<li><strong>达到测量复核门槛</strong>：{st_claim} 条——可参与已登记主张；<strong>实际发布仍取决于主张绑定及其状态</strong>（claimable 是读数状态，publishable 是主张与出口状态）</li>
<li><strong>只能描述素材</strong>：{st_desc} 条——有录音与读数，但未达可引用门槛，不推出复现或能力结论</li>
<li><strong>待核</strong>：{st_pend} 条——归属或复核未完成，留档待查</li>
<li><strong>排除</strong>：{st_excl} 条——已有明确原因（失真/人声否决等），留档不计数</li>
</ul>
<p style="margin:6px 0 0">「未过门槛」是测量筛选结果，不是对演唱质量的评价；「待核」不是否定；
「暂停主张」只改变发布状态，不否定素材本身。</p>
</div>
<div class="method">
<strong>双人场次为什么单列：</strong>《沉响与长歌》由<strong>王晰（制作人之一）× 傲日其愣</strong>共同完成——
就演出控制权而言，可以算<strong>他主导</strong>；但两条人声同时在场、<strong>无法逐句归属</strong>，
因此不并入「能力证据层」，只做<strong>块级记录</strong>（不逐条引用）。
<strong>主导权与可归属性是两件事</strong>：前者决定"这算不算他的场子"，后者决定"这个音能不能算他唱的"。
</div>
<h3>巡次汇总</h3>
<table>
<tr><th>巡次</th><th>城市</th><th>实测素材日期</th><th>n</th><th>最低稳定音</th><th>跨度中位</th><th>稳定性(音分)</th><th>颤音(Hz)</th></tr>
{tour_rows}
</table>
{compare_hint}
<span id="cmp-a"></span>
{pair_html}
<span id="cmp-b"></span>
{cross_html}
{solo_html}
{"<h3>现场 vs 录音室（B1 复现）</h3><ul>" + live_rows + "</ul>" if live_rows else ""}
{f'<p>同曲对照：录音室 {sv.get("studio_hz")} Hz ↔ 现场 {sv.get("live_hz")} Hz（{esc(sv.get("live_note"))}）——{esc(sv.get("note"))}</p>' if sv else ""}
<h3>巡演 × 专辑：每巡唱的是什么</h3>
<p class="sub" style="margin-top:0">「最近发行」= 该巡开始前最近发行的专辑（发行日期为 QQ 音乐核验的精确日期，见 <code>data/album_release_verify.md</code>）；带 <sup>EP</sup> 标记的是 EP（如《回望》3 首，无同名巡演，勿与巡演主题混淆）。</p>
<table>
<tr><th>巡次</th><th>场次</th><th>起止</th><th>该巡前最近发行</th><th>新专辑曲目进歌单</th><th>覆盖率</th><th>王晰原唱</th><th>备注</th></tr>
{sync_rows}
</table>
<p class="sub" style="margin-top:0"><strong>「王晰原唱」口径（下限）</strong>：录音室专辑曲目（72 首）∪ 网易云目录中「演唱者=王晰（独唱）」且非 Live/综艺/合辑 的曲目（合计 118 首）。
部分原唱以<strong>单曲/影视歌</strong>形式发行、未进上述目录（如《让她降落》《天边》），故实际原唱占比只会更高。
「备注」列的「唱前巡曲目」只有六巡《回》显著（66.7%），其中原唱即《平凡又美好的晚上》。</p>
<h3>逐素材明细</h3>
<details class="dense"><summary>展开 {len(rows)} 条逐场读数（含复核状态与测量入口；爬虫可读，正文不删）</summary>
{CV_STYLE}<table>
<tr><th>巡次</th><th>城市</th><th>日期</th><th>最低稳定音</th><th>Hz</th><th>最高稳定音</th><th>跨度</th><th>稳定性</th><th>颤音(Hz/音分)</th><th>复核</th><th>测量入口</th><th>来源</th></tr>
{detail_rows}
</table></div></details>
<p class="sub" style="margin-top:0">本层两个测量入口、同一口径：<strong>场次音频实测</strong>（巡演现场音轨 → 人声分离 → 逐帧 F0，含跨度/颤音等全指标）与
<strong>十曲精测</strong>（早前逐曲核验的现场个案，只有最低稳定音读数，相应列显示 —）。两者都按「最低稳定音」口径引用。</p>
<p class="sub" style="margin-top:0">⚠️ 标「待复核」「仅参考」的读数只列不判，不作能力依据；现场素材为公开视频音轨，非官方音源。</p>

'''



def cross_section() -> str:
    """双重校验：同一首歌「舞台版 vs QQ音乐官方版」"""
    if not CROSS.exists():
        return ""
    c = json.loads(CROSS.read_text(encoding="utf-8"))
    rows = []
    for p in c["pairs"]:
        f = lambda v, d=2: "—" if v is None else f"{v:.{d}f}"
        rows.append(f'<tr><td>{esc(p["song"])}</td><td>{esc(p.get("qq_name",""))[:26]}</td>'
                    f'<td>{esc(p["stage_low_note"])}（{f(p["stage_low"],0)}）</td>'
                    f'<td class="low">{esc(p["qq_low_note"])}（{f(p["qq_low"],0)}）</td>'
                    f'<td>{f(p["stage_span"])}</td><td>{f(p["qq_span"])}</td>'
                    f'<td>{f(p["stage_stab"],1)}</td><td>{f(p["qq_stab"],1)}</td>'
                    f'<td>{f(p["stage_vib"])}</td><td>{f(p["qq_vib"])}</td>'
                    f'<td>{esc(p.get("tier",""))[:10]}</td></tr>')
    table = "\n".join(rows)
    return f'''<h2>六、双重校验：同一首歌「舞台版 vs QQ音乐官方版」</h2>
<img src="assets/voice/crosscheck.png" alt="同一首歌舞台版与QQ音乐官方版的最低音、跨度、稳定性散点对照图">
<div class="hl">
<strong>结论：测量管线没有系统性偏差。</strong>可配对 <strong>{c["n_pairs"]} 组</strong>同曲：最低稳定音中位差 <strong>0.00 半音</strong>、
音域跨度 +0.09 八度、音符内稳定性 <strong>0.00 音分</strong>、颤音速率 −0.07Hz（均为中位差）。<br>
<strong>关键个案《渡荆门送别》</strong>：舞台版 C#2 69.7Hz ↔ QQ官方版（《经典咏流传》节目音源）<strong>C#2 69.7Hz，完全一致</strong>——
说明该曲的最低稳定音结论不受音源条件影响。
</div>
<table>
<tr><th>曲目</th><th>QQ 官方版</th><th>舞台最低音（MIDI）</th><th>QQ 最低音（MIDI）</th><th>舞台跨度</th><th>QQ跨度</th><th>舞台稳定性</th><th>QQ稳定性</th><th>舞台颤音</th><th>QQ颤音</th><th>来源等级</th></tr>
{table}
</table>
<div class="method">
<strong>怎么读：</strong>① 两侧都是「有损流媒体音源」，差别在录制/播出条件（现场·电视 vs 官方发行或节目官方音源）；
② 中位差≈0 说明管线稳定；个别曲目差 4–6 个半音，核查后多为<strong>不同场次/不同编配</strong>（并非同一录音）；
③ 跨来源不做「谁更准/谁更稳」的结论；④ 标注「待核」的 QQ 版本疑为粉丝上传，仅作交叉核对。
</div>'''

def _cell(v, fmt="+.1f"):
    """数值格式化：None/缺失 → 「—/未测」；字符串原样（防 None 格式化崩溃）。"""
    if isinstance(v, (int, float)):
        return format(v, fmt)
    return str(v) if v not in (None, "") else "—/未测"


def _hdr(v, pct=False):
    """表头数值：None/0 且无数据 → 「—/未测」；有真值 → 数值（+%）。0 与未测是两件事。"""
    if isinstance(v, (int, float)):
        return f"{v:.1f}" + ("%" if pct else "")
    return "—/未测"


def show_blocks_section() -> str:
    """双人场次块级小节（2026-10-10）：数据源 data/archive_stage_tour.json 的 show_blocks
    （由 data/show_blocks/*.json 经 project_b/inject_show_blocks.py 注入）。

    口径（见 data/calibers.md「场次音频切分与歌手归属」）：只写「人耳确认该段有谁的人声」+
    块级**分布型**指标；**极值音（最低/最高稳定音）及其归属一律不写**。
    """
    try:
        _sh = json.loads(TOUR.read_text(encoding="utf-8"))
    except Exception:
        _sh = {}
    shows = _sh.get("show_blocks") or []
    if not shows:
        return ""
    # ── 听辨状态（**数据驱动**，不硬编码开关）────────────────────────────
    # 判据：该场 blocks 为空 且 「听辨回填文件」不存在/不完整 → 视为「未定案」；
    # 回填完整（37/37）或数据里 listening_status 明确为「已定案」→ 自动切回正式表格。
    def listening_pending(sh) -> bool:
        bl = sh.get("blocks") or []
        if bl:
            return False
        if str(sh.get("listening_status") or "") == "已定案":
            return False
        rf = sh.get("listening_return_file")
        need = int(sh.get("listening_items_total") or 0)
        if rf:
            p = TOUR.parent.parent / rf
            if p.exists() and need:
                filled = sum(1 for ln in p.read_text(encoding="utf-8").splitlines()
                             if ln.strip() and not ln.strip().startswith("#")
                             and ln.count("|") >= 4
                             and all(seg.strip() for seg in ln.split("|")[1:4]))
                if filled >= need:
                    return False
        return True

    out = []
    for sh in shows:
        s0 = sh.get("show") or {}
        b = sh.get("budget") or {}
        be = sh.get("budget_extra") or {}
        bl = sh.get("blocks") or []
        n_ok = sum(1 for x in bl if x.get("in_stats"))
        # ── 未定案：只渲染占位说明（零值统计行与空表一律不渲染），观众反馈卡片照旧 ──
        if listening_pending(sh):
            fb0 = sh.get("feedback") or {}
            need = int(sh.get("listening_items_total") or 0)
            out.append(f'''<h2>一之二、双人场次（块级）：{esc(s0.get("name",""))}</h2>
<div class="method">
<strong>本场块级切分待听辨定案</strong>：{need} 条 8 秒片段待归属确认
（唱/说 → 有人声/无人声 → 王晰/傲日其愣/双人重叠/观众/不确定），
定案前本层不发布任何块级统计。方法见 <code>docs/场次声学切分与归属方法论_20261010.md</code>。
</div>
<div class="card"><strong>观众反馈（本场关键词收紧后）：</strong>
{fb0.get("total","—")} 条（{ "、".join(f"{k} {v}" for k, v in (fb0.get("platforms") or {}).items()) }）；
情感：正面 {(fb0.get("sentiment") or {}).get("pos","—")} / 中性 {(fb0.get("sentiment") or {}).get("neu","—")} /
负面 {(fb0.get("sentiment") or {}).get("neg","—")}。<br>
<span class="caveat">{esc(fb0.get("caveat",""))}</span></div>
''')
            continue
        rows = []
        for x in bl:
            nm = x.get("song", "待核")
            tag = "" if (x.get("song_status") == "已确证" or nm == "待核") else '<sup>待核</sup>'
            rows.append(
                f'<tr><td>b{x["no"]:02d}</td><td>{esc(x["who_confirmed"])}</td>'
                f'<td>{esc(x["t0_hms"])}–{esc(x["t1_hms"])}</td><td>{x["dur_s"]:.0f}s</td>'
                f'<td>{esc(nm)}{tag}</td>'
                f'<td>{esc(x["f0_median_note"])}</td><td>{x["stability_cents_median"]}</td>'
                f'<td>{x["intonation_cents_median"]}</td>'
                f'<td>{_cell(x.get("vibrato_hz_median"), ".2f")}/{_cell(x.get("vibrato_cents_median"), ".0f")}</td>'
                f'<td>{x["density_per_s"]}</td><td>{_cell(x.get("low_ratio_db"))}</td>'
                f'<td>{_cell(x.get("hnr_db_median"), ".1f")}</td>'
                f'<td>{"✅" if x.get("in_stats") else "—"}</td></tr>')
        fb = sh.get("feedback") or {}
        out.append(f'''<h2>一之二、双人场次（块级）：{esc(s0.get("name",""))}</h2>
<div class="hl">
<strong>{esc(s0.get("date",""))}｜{esc(s0.get("venue",""))}｜{esc(s0.get("organizer",""))}｜{esc(s0.get("cast",""))}</strong><br>
全场 <strong>{_hdr(b.get("total_s"))}s</strong>：演唱 <strong>{_hdr(b.get("sing_total"))}s（{_hdr(b.get("sing_pct"), pct=True)}）</strong>；
非演唱/未定 <strong>{_hdr(b.get("nonsing_total"))}s</strong>（其中重叠合唱 {_hdr(be.get("overlap_dur_s"))}s 不可归属、观众唱 {_hdr(be.get("audience_sing_s"))}s、口哨等非演唱发声 {_hdr(be.get("whistle_s"))}s）。
共 <strong>{len(bl)} 个演唱块</strong>（进统计 {n_ok}：王晰 {sh.get("n_in_stats",{}).get("wang","—")}、
傲日其愣 {sh.get("n_in_stats",{}).get("aori","—")}），块级指标为该块**人声轨的分布型统计**。
</div>
<div class="caveat">{esc(sh.get("coverage_note",""))}</div>
<div class="method">
<strong>本层为什么只写「谁在唱」与分布型指标：</strong>本场是双人场次且素材为观众手机实录，
<strong>极值音（最低/最高稳定音）的歌手归属不可判定</strong>（8 秒片段只能证明「该窗内有人声/是谁」）；
故本表<strong>不列最低音/最高音、不作音域主张</strong>。口径见
<code>data/calibers.md</code>「场次音频切分与歌手归属」，方法见
<code>docs/场次声学切分与归属方法论_20261010.md</code>。
</div>
<table>
<tr><th>块</th><th>谁在唱<sup>人耳</sup></th><th>时间</th><th>时长</th><th>曲目</th>
<th>F0 中位</th><th>稳定性(c)</th><th>音准(c)</th><th>颤音(Hz/c)</th><th>密度(/s)</th>
<th>低频占比(dB)</th><th>HNR(dB)</th><th>进统计</th></tr>
{"".join(rows)}
</table>
<div class="card"><strong>观众反馈（本场关键词收紧后）：</strong>
{fb.get("total","—")} 条（{ "、".join(f"{k} {v}" for k, v in (fb.get("platforms") or {}).items()) }）；
情感：正面 {(fb.get("sentiment") or {}).get("pos","—")} / 中性 {(fb.get("sentiment") or {}).get("neu","—")} /
负面 {(fb.get("sentiment") or {}).get("neg","—")}。<br>
<span class="caveat">{esc(fb.get("caveat",""))}</span></div>
''')
    return "\n".join(out)


def _src_note(lo: dict) -> str:
    """补素材类型与复核方式；只补已有证据，不升级结论。"""
    tag = str(lo.get("tag") or "")
    bits = []
    if "签售" in tag:
        bits.append("签售会自录存档")
    elif "直拍" in tag:
        bits.append("现场直拍")
    elif "自录" in tag:
        bits.append("自录存档")
    if lo.get("verify"):
        bits.append(str(lo["verify"]))
    if not bits:
        return "（素材类型与复核方式待补）"
    return "｜" + "｜".join(bits) + "（谐波列只支持音高判读，不自动等于人声归属确认，也不提升证据等级）"


def main() -> None:
    import quarantine_legacy_acoustic_pages as legacy
    if legacy.is_quarantined_path(ROOT / "stage.html", ROOT):
        legacy.enforce(ROOT)
        print("stage.html 已隔离为严格 quarantine STUB；跳过旧现场声学页生成")
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    d = json.loads(SRC.read_text(encoding="utf-8"))
    s = d["summary"]
    src = d["source"]

    cat_rows = "\n".join(
        f'<tr><td>{esc(c["cat"])}</td><td>{c["n"]}</td><td>{c["low_midi"]:.0f}</td><td>{c["high_midi"]:.0f}</td>'
        f'<td>{c["span"]:.2f}</td><td>{c["stability"]:.1f}</td><td>{c["density"]:.2f}</td>'
        f'<td>{c["low_share"]*100:.0f}%</td><td>{c["high_share"]*100:.0f}%</td></tr>'
        for c in d["by_category"])

    item_rows = []
    for i, x in enumerate(d["items"], 1):
        vib = f'{x["vibrato_hz"]:.2f}/{x["vibrato_cents"]:.0f}' if x.get("vibrato_hz") else "—"
        item_rows.append(
            f'<tr><td>{i}</td><td>{esc(x["cat"])}</td>'
            f'<td><a href="{esc(x["url"])}" rel="noopener nofollow" target="_blank">{esc(x.get("song") or x["title"][:38])}</a></td>'
            f'<td class="low">{esc(x["low"])}</td><td>{x["low_hz"]:.1f}</td>'
            f'<td>{esc(x["high"])}</td><td>{x["high_hz"]:.0f}</td>'
            f'<td>{x["span"]:.2f}</td><td>{x["notes"]}</td><td>{x["density"]:.2f}</td>'
            f'<td>{x["stability"]:.1f}</td><td>{vib}</td></tr>')
    item_table = "\n".join(item_rows)

    # 情境对比：逐曲中位（与 voice.html 同一统计对象，避免"均值 vs 中位"混读）
    try:
        _ctx = json.loads(CTX.read_text(encoding="utf-8"))
        _mm = {m["key"]: m for m in _ctx["metrics"]}
        def _pair(key, pct=False):
            m = _mm[key]
            f = (lambda x: f"{x*100:.0f}%") if pct else (lambda x: f"{x:.2f}")
            return {"self": f(m["self_median"]), "other": f(m["other_median"]),
                    "p": m.get("p"), "r": m.get("r")}
        reg = {"low_lt_C3": _pair("register_share.low_lt_C3", True),
               "high_ge_C4": _pair("register_share.high_ge_C4", True)}
        span = _pair("span_octaves")
    except Exception:
        reg = {"low_lt_C3": {"self": "—", "other": "—"}, "high_ge_C4": {"self": "—", "other": "—"}}
        span = {"self": "—", "other": "—"}

    # ResearchProject + FAQPage（与 voice.html 共享同一套结构化数据措辞）
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from research_ld import research_project, faq_page, dataset_ref

    # 巡演现场层（第一层）：数据与 HTML 都必须在下方 rp/faq 之前就位
    tour_html = tour_layer_html() + stage_query_html()
    try:
        _tj = json.loads(TOUR.read_text(encoding="utf-8"))
        tour_n = (_tj.get("summary") or {}).get("n_materials")
        _t_lo = (_tj.get("summary") or {}).get("lowest") or {}
        _t_ver = (_tj.get("summary") or {}).get("n_verified")
    except Exception:
        tour_n, _t_lo, _t_ver = None, {}, None
    # 页面更新日期 = 两层数据里较新的那个（原来只取他人主导层，导致日期陈旧）
    try:
        page_updated = max(str(d.get("generated_at") or ""), str(_tj.get("generated_at") or "")) or d.get("generated_at")
    except Exception:
        page_updated = d.get("generated_at")

    _p_low = (reg["low_lt_C3"].get("p") if isinstance(reg.get("low_lt_C3"), dict) else None)
    try:
        _lowp = _mm["low_stable.midi"].get("p")
    except Exception:
        _lowp = None
    rp = research_project(
        name="王晰声学档案：现场音域双层实测（王晰主导巡演现场 + 他人主导舞台）",
        url="https://wx409.github.io/stage.html",
        description=(
            f"同一测量管线分两层语料：能力层为王晰本人主导的巡演现场（{tour_n or '—'} 条已实测素材，"
            f"其中已测目标段的最低稳定音为 {_t_lo.get('note','—')}（{_t_lo.get('hz','—')} Hz，"
            f"属该场该素材的读数，不等于无条件下限））；"
            f"对照层为他人主导场景的 {src['analyzed']} 个舞台素材，"
            "并与 72 首录音室曲目做 Mann–Whitney U 组间对比，用于区分「能力极限」与「使用模式」两类差异。"
        ),
        date_modified=page_updated,
        dataset_url="https://wx409.github.io/data/archive_stage.json",
        based_on=[{
            "@type": "Dataset",
            "name": "方法版本 v1（单点最低值）",
            "version": "v1",
            "description": "方法版本记录，供版本谱系与学术引用追溯；结果以本页现行稳健口径为准。",
        }],
        parts=[
            dataset_ref("王晰主导巡演现场逐素材指标", "https://wx409.github.io/data/archive_stage_tour.json"),
            dataset_ref("32 个舞台素材逐条指标", "https://wx409.github.io/data/archive_stage.json"),
            dataset_ref("专辑 vs 舞台情境对比统计", "https://wx409.github.io/data/archive_context_compare.json"),
            dataset_ref("舞台版 vs QQ 音乐官方版双重校验", "https://wx409.github.io/data/archive_crosscheck.json"),
        ],
        keywords=["王晰", "现场音域", "巡演现场", "舞台实测", "综艺", "晚会", "F0", "人声分离", "情境对比"],
        method=(d.get("method") or {}).get("separation", "") + "；" + (d.get("method") or {}).get("f0", ""),
        scope_note=("最低音组间差异不显著，不可推断「他人主导的舞台唱不到低音」；"
                    "最高音读数含伴唱/和声干扰风险，需听辨。"),
    )
    faq = faq_page([
        ("王晰在巡演现场唱得到多低？",
         (f"以他本人主导的巡演现场语料为准：现行已实测 {tour_n} 条素材中，最低稳定音为 "
          f"{_t_lo.get('note','—')}（{_t_lo.get('hz','—')} Hz），实测于《{_song_of(_t_lo)}》"
          f"{_t_lo.get('city','')} {_t_lo.get('date','')} 场，复核状态为{_t_lo.get('verify','—')}"
          + (f"，并做了 CREPE 交叉校验（{_t_lo.get('crepe_hz')} Hz）" if _t_lo.get("crepe_hz") else "")
          + f"；{tour_n} 条中 {_t_ver} 条过复核门槛。"
          "这一读数是<strong>该场、该素材已测目标段</strong>的最低稳定音，不是无条件的人身音域下限；"
          "能力主张只看「最低稳定音」口径（音符本身 ≥0.2s、HNR ≥5dB、强度达标），未过门槛的读数只列不判。")
         if _t_lo else "巡演现场层数据待首次实测。"),
        ("为什么要把「巡演现场」和「他人主导舞台」分开？",
         "巡演由他本人主导：选曲、调性、编排与曲目位置由他决定，属于他自己的现场选择；"
         "综艺/晚会/商演/饭拍由节目组选曲、电视混音与伴唱叠加共同决定，"
         "因此那一层只作互证，不能当作他的现场能力上限。两层用的测量管线相同，"
         "但曲目、定调、编配、录音条件与归属判定都不同，所以只能互证，不能把两层读数直接相减。"),
        ("他人主导的综艺/晚会上，王晰的音域会变窄吗？",
         (f"按现行稳健口径，「王晰主导（录音室专辑）」与「他人主导（舞台）」的最低稳定音差异不显著"
          f"（p={_lowp:.3f}），" if isinstance(_lowp, float) else "按现行稳健口径，最低稳定音差异不显著，")
         + "因此不能推断他人主导时音域变窄。统计上显著的是使用模式：高音区占比、跨度、音符内稳定性。"),
        ("为什么舞台上的高音区占比明显更高？",
         "综艺与晚会的编曲常升 key、加和声层、缩短单音时长，舞台曲目库与录音室专辑本身不同。"
         "这是曲目库与舞台使用模式带来的客观结果，多重因素叠加，不指向「刻意删掉低音」之类的推断。"),
        ("舞台版和录音室版的差异，是测量误差吗？",
         "已做双重校验：同一首歌的舞台版与 QQ 音乐官方版配对比对 24 组，"
         "最低稳定音中位差 0.00 半音、跨度差 +0.09 八度、音符内稳定性差 0.00 音分，测量系统本身一致。"),
        ("现场最低的 B1 读数可信吗？",
         "低音读数只认「最低稳定音」口径：音符本身 ≥0.2s、HNR ≥5dB、强度达标，并须过"
         "「原始混音谐波列完整性」复核（真·单一低音在 1f0–8f0 逐级都在）。"
         "达不到门槛的孤立读数、单帧极值、以及与同场另一路录音相差整数倍的读数，一律列待复核，不纳入结论。"),
    ], url="https://wx409.github.io/stage.html")
    ld_extra = "\n".join(
        '<script type="application/ld+json">\n' + json.dumps(x, ensure_ascii=False, indent=2) + '\n</script>'
        for x in (rp, faq)
    )

    show_blocks_html = show_blocks_section()
    cross_html = cross_section()
    flagged = s.get("lowest_flagged") or []
    flag_html = ""
    if flagged:
        # 复核结论（低音复核_LowC.py 产出）：把「待复核」升级为「已复核判定」
        verify = {}
        try:
            _v = json.loads((ROOT / "data" / "archive_lowc_verify.json").read_text(encoding="utf-8"))
            verify = {x["name"]: x for x in _v.get("rows", [])}
        except Exception:
            verify = {}
        parts = []
        for x in flagged:
            hit = next((v for k, v in verify.items() if k.startswith(x.get("bvid", "")) or x["title"][:8] in k), None)
            if hit and hit.get("verdict") == "YIN_SUBHARMONIC":
                parts.append(f'{esc(x["title"])[:24]}（{esc(x["note"])} {x["hz"]}Hz）——'
                             f'<strong>已复核为「1/3 次谐波错误」</strong>：'
                             f'CREPE 在同一时刻读到 {hit.get("crepe_at_yin_hz")}Hz，'
                             f'真值约 {float(x["hz"]) * 3:.0f}Hz，<strong>确认不计入</strong>')
            else:
                parts.append(f'{esc(x["title"])[:24]}（{esc(x["note"])} {x["hz"]}Hz）——待人工听辨')
        lst = "；".join(parts)
        flag_html = ''          # 2026-09-10：相关素材已移出统计，页面不留解释


    ld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": f"王晰现场音域实测数据集（王晰主导巡演现场 {tour_n or '—'} 条 + 他人主导舞台 {src['analyzed']} 个素材）",
        "description": (f"分两层：能力层为王晰本人主导的巡演现场 {tour_n or '—'} 条已实测素材（其中已测目标段的最低稳定音为 "
                        f"{_t_lo.get('note','—')}（{_t_lo.get('hz','—')}Hz），属该场该素材的读数，不等于无条件下限）；"
                        f"对照层为他人主导场景（综艺/晚会/盛典商演/饭拍）"
                        f"{src['analyzed']} 个素材：最低音读数（<strong>取证状态见表</strong>） {s['lowest']['note']}（{s['lowest']['hz']}Hz），"
                        f"最高 {s['highest']['note']}（{s['highest']['hz']}Hz，含和声层可能），跨度中位 {s['span_median']} 个八度，"
                        f"音符内稳定性中位 {s['stability_median']} 音分，颤音 {s['vibrato_hz_median']}Hz/{s['vibrato_cents_median']:.0f} 音分。"),
        "url": "https://wx409.github.io/stage.html",
        "dateModified": page_updated,
        "creator": {"@type": "Person", "name": "wx409", "url": "https://wx409.github.io/"},
        "about": {"@type": "Person", "name": "王晰", "url": "https://wx409.github.io/"},
        "measurementTechnique": (d.get("method") or {}).get("separation", "") + "；" + (d.get("method") or {}).get("f0", ""),
        "isPartOf": {"@type": "Dataset", "name": "王晰音域实测数据集", "url": "https://wx409.github.io/voice.html"},
        "image": {"@type": "ImageObject", "url": "https://wx409.github.io/assets/voice/stage_range.png",
                  "caption": f"王晰他人主导现场 {src['analyzed']} 个素材实测音域图"},
        "license": "https://creativecommons.org/licenses/by-nc/4.0/",
    }

    html_out = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>王晰现场音域实测｜巡演现场（能力层）与综艺晚会（对照层）双层实测</title>
<meta name="description" content="王晰现场音域双层实测：能力层为他本人主导的巡演现场 {tour_n or '—'} 条素材（已测目标段最低稳定音 {_t_lo.get('note','—')} {_t_lo.get('hz','—')}Hz，属该场读数、非无条件下限）；对照层为综艺/晚会/盛典商演/饭拍 {src['analyzed']} 个素材（可信最低稳定音 {esc(s['lowest']['note'])} {s['lowest']['hz']}Hz，跨度中位 {s['span_median']} 个八度）。含巡次汇总、同曲跨巡对比、巡演×专辑对照、逐条明细与分层口径说明。">
<link rel="canonical" href="https://wx409.github.io/stage.html">
<meta property="og:title" content="王晰现场音域实测 · 双层">
<meta property="og:description" content="能力层：巡演现场 {tour_n or '—'} 条素材，已测目标段最低稳定音 {_t_lo.get('note','—')} {_t_lo.get('hz','—')}Hz（该场读数，非无条件下限）；对照层：他人主导 {src['analyzed']} 个素材，可信最低 {esc(s['lowest']['note'])}，跨度中位 {s['span_median']} 个八度。">
<meta property="og:type" content="article">
<meta property="og:image" content="https://wx409.github.io/assets/voice/stage_range.png">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
{ld_extra}
<style>
.ttl-note{{font-size:11.5px;color:#8a7f6d;margin-top:2px}}{STYLE}</style>
</head>
<body>
<!-- NAV_START --><!-- NAV_END -->

<h1>🎤 现场音域实测 · 双层</h1>
<p class="sub">能力层：王晰主导巡演现场（{tour_n if tour_n else '—'} 条已实测素材）｜对照层：他人主导综艺 / 晚会 / 盛典商演 / 饭拍（{src['analyzed']} 个素材）· 更新 {esc(page_updated)}</p>

{_highlights_block()}

{_TIER_BLOCK}

{tour_html}

{show_blocks_html}

<div class="hl">
<strong>他人主导层的声学画像：</strong>可信最低稳定音 <strong>{esc(s['lowest']['note'])}（{s['lowest']['hz']} Hz，《{esc(s['lowest']['title'])}》）</strong>；
最高稳定音 <strong>{esc(s['highest']['note'])}（{s['highest']['hz']} Hz，《{esc(s['highest']['title'])}》）</strong>（含和声层可能）；
音域跨度中位 <strong>{s['span_median']} 个八度</strong>；音符内稳定性中位 <strong>{s['stability_median']} 音分</strong>；
颤音 <strong>{s['vibrato_hz_median']} Hz / {s['vibrato_cents_median']:.0f} 音分</strong>。
</div>

<img src="assets/voice/stage_range.png" alt="王晰他人主导现场 32 个素材实测音域长图，横轴频率、纵轴按分类与最低音排序">

<div class="card">
<strong>📐 声区分布（按时长加权，全组平均）</strong>：低音区（&lt;C3）<strong>{s['register_mean']['low_lt_C3']*100:.0f}%</strong>、
中音区（C3–B3）<strong>{s['register_mean']['mid_C3_B3']*100:.0f}%</strong>、
高音区（≥C4）<strong>{s['register_mean']['high_ge_C4']*100:.0f}%</strong>。
对比：他自己的录音室专辑为 23% / 63% / 4%（见 <a href="/voice.html">音域实测</a> 板块四）。
</div>

{flag_html}

<h2>二、他人主导层：语料来源与筛选</h2>
<p>来源：B站收藏夹「{esc(src['fav_title'])}」（fid={esc(src['fav_id'])}，共 {src['fav_count']} 条）。
自动归类 + 逐条人工校准后，纳入实测 <strong>{src['analyzed']} 个</strong>：
综艺 {len([x for x in d['items'] if x['cat']=='综艺'])}、
晚会 {len([x for x in d['items'] if x['cat']=='晚会'])}、
盛典商演 {len([x for x in d['items'] if x['cat']=='盛典商演'])}、
饭拍直拍 {len([x for x in d['items'] if x['cat']=='饭拍直拍'])}。
另有棚版混音 8 条（非现场，单列不计入）与他人分析视频/混剪 3 条（非原始音源，排除）。</p>

<h2>三、分类对比</h2>
<table>
<tr><th>分类</th><th>n</th><th>最低音中位(MIDI)</th><th>最高音中位(MIDI)</th><th>跨度中位</th><th>稳定性(音分)</th><th>密度(/s)</th><th>低音区占比</th><th>高音区占比</th></tr>
{cat_rows}
</table>
<p class="sub" style="margin-top:0">MIDI 参考：C3=48、C4=60、E4=64、C5=72、E5=76、C6=84。</p>

<h2>四、逐条明细（{src['analyzed']} 个素材）</h2>
<table>
<tr><th>#</th><th>分类</th><th>曲目（点击回 B站）</th><th>最低音</th><th>Hz</th><th>最高音</th><th>Hz</th><th>跨度</th><th>音符</th><th>密度</th><th>稳定性</th><th>颤音</th></tr>
{item_table}
</table>

<p class="sub" style="margin-top:0">⚠️ 上表「最高音」列（含 C5 及以上）存在<strong>伴唱/和声干扰风险</strong>，需人工听辨后再引用；「最低音」为 v2 稳健口径的稳定音。</p>

<h2>五、与「王晰主导」的对照</h2>
<div class="hl">
<strong>⚠️ 注意：</strong>「最低稳定音」的组间差异<strong>不显著</strong>（全样本 p={_stats_pa()}、仅独唱敏感性 p={_stats_ps()}）——仅说明当前样本未发现显著差异，不等于证明完全相同，也不做能力排名。<br>
<strong>稳健的差异在「使用模式」而非「能力极限」</strong>：低音区（&lt;C3）占比 <strong>{reg['low_lt_C3']['self']} → {reg['low_lt_C3']['other']}（逐曲中位）</strong>、
高音区（≥C4）占比 <strong>{reg['high_ge_C4']['self']} → {reg['high_ge_C4']['other']}（逐曲中位）</strong>、最高音中位 <strong>F#4 → E5</strong>、跨度中位 <strong>{span['self']} → {span['other']} 个八度</strong>。
<span style="color:#8a7f6d">（此处为「逐曲中位」口径；上方声区分布卡片是「按时长加权的全组平均」，两者统计对象不同：本组加权平均高音区 {s['register_mean']['high_ge_C4']*100:.0f}%、低音区 {s['register_mean']['low_lt_C3']*100:.0f}%，不可与逐曲中位混读。）</span>
</div>
<p>上述差异是<strong>曲目库与舞台使用模式带来的客观结果，多重因素叠加</strong>（选曲、编配、调性、播出条件、伴唱叠加等），
不宜简化为单一因果。可确定的是：他的低音更多出现在自己主导的专辑里，而舞台素材整体偏中高音区——
这是「媒介情境如何改变声学呈现」的观察，而非对任何一方动机的推断。</p>
<p>另一项跨情境稳定的指标：<strong>颤音速率 5.17 → {s['vibrato_hz_median']} Hz（p=0.441，无显著差异）</strong>，
属极具辨识度的演唱习惯特征（<em>属演唱习惯，不作生物特征解读</em>）。详见 <a href="/voice.html">音域实测</a> 板块四（含统计检验与敏感性分析）。</p>

{cross_html}

<h2>七、方法与边界</h2>
<div class="method">
<strong>流程：</strong>B站音轨（yt-dlp 取最佳音频）→ 44.1k wav → demucs(htdemucs) 人声分离 → 自研 numpy YIN 逐帧 F0（fmin=55/fmax=1100/frame=2048/hop=512）→ 音符切分（稳定段 ≥80ms、抖动 &lt;0.6 半音）→ 稳健过滤（时长 ≥0.15s、HNR ≥5dB、强度 ≥中位−25dB；极值音级需该音符本身 ≥0.2s）。<br>
<strong>边界：</strong>① 素材为现场/电视/饭拍音轨，含观众噪声、伴奏比例差异、可能的修音与和声叠加——「稳定性更高」不能读成「现场唱得更准」；
② 本组含 4 个合唱/对唱（其中 1 个因人声轨无法可靠分离已移出统计，见下条），人声轨包含所有演唱者，其最高音可能来自其他歌手；
③ 低③ <strong>人声轨无法可靠分离的合唱素材，不纳入音高统计</strong>（此类素材的最低音读数易出现次谐波误锁，且最高音可能来自其他歌手）。于 B1 的孤立读数已单列「待复核」；
④ 不做排名、不做单曲级因果；
⑤ 音频仅本地留存用于研究，不公开分发；本页只发布测量结果，并给出 B站原链接。
</div>

<p class="caveat">数据底账：<code>data/archive_stage.json</code>（逐条指标）｜逐帧 F0 与逐曲统计存于本地音域分析目录｜
生成脚本：<code>音域分析/生成他人主导报告.py</code> + <code>project_b/build_stage_page.py</code>。</p>
<!-- 问答助手已统一到 /search.html（2026-09-20 合并） -->
<!-- FOOTER_NAV_START --><!-- FOOTER_NAV_END -->
</body>
</html>
"""
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    import re

    def strip_nav(t):
        t = re.sub(r"<!-- NAV_START -->.*?<!-- NAV_END -->", "NAV", t, flags=re.S)
        t = re.sub(r"<!-- FOOTER_NAV_START -->.*?<!-- FOOTER_NAV_END -->", "FOOT", t, flags=re.S)
        return t

    changed = strip_nav(html_out) != strip_nav(old)
    print("=" * 60)
    print("stage.html 生成器")
    print(f"  素材 {src['analyzed']}｜分类 {len(d['by_category'])}｜待复核 {len(flagged)}")
    if args.check:
        print("需更新" if changed else "已是最新 ✅")
        sys.exit(1 if changed else 0)
    if changed:
        OUT.write_text(html_out, encoding="utf-8")
        print(f"[OK] 已生成 {OUT.name}")
    else:
        print("无变化")


if __name__ == "__main__":
    main()
