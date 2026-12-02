#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refresh_voice_chain.py —— 声学数据「刷新 → 状态 → 页面动态块」一条链

做什么：
  1 跑 build_vocal_longtable.py，把最新测量汇总进 data/vocal_measurements.json
  2 跑 build_voice_status.py，生成 data/voice_sources_status.json（数据源更新时间）
  3 在 voice.html 里维护一段动态块（<!-- VOICE_LIVE_START --> … <!-- VOICE_LIVE_END -->）：
     运行时 fetch vocal_measurements.json，渲染「覆盖数 / B1 曲目 / 最低音 Top10 / 更新时间」
     —— 这样页面上的关键数字不再靠手写，跟着测量数据走

设计原则：幂等；voice.html 只替换标记之间的内容，不动其余正文。

用法：python -X utf8 project_b/refresh_voice_chain.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
PY = sys.executable
VOICE = ROOT / "voice.html"
START = "<!-- VOICE_LIVE_START -->"
END = "<!-- VOICE_LIVE_END -->"

BLOCK = START + """
<div id="voiceLive" style="max-width:1100px;margin:14px auto 0;padding:14px 18px;border:1px solid #e8e8e8;border-radius:12px;background:#fff;font-size:14px;color:#333;line-height:1.8">
  <div style="font-weight:700;margin-bottom:6px">实时汇总（随测量数据自动更新）</div>
  <div id="voiceLiveBody" style="color:#666">加载中…</div>
</div>
<script>
(function(){
  fetch('data/vocal_measurements.json?t='+Date.now()).then(function(r){return r.json();}).then(function(d){
    var rows=d.rows||[]; var host=document.getElementById('voiceLiveBody'); if(!host) return;
    var songs={}; rows.forEach(function(x){ songs[x.song]=1; });
    var b1=rows.filter(function(x){return (x.metrics||{}).low_note==='B1';});
    var lows=rows.filter(function(x){var m=x.metrics||{}; return typeof m.low_hz==='number';})
      .sort(function(a,b){return a.metrics.low_hz-b.metrics.low_hz;});
    var seen={}; var top=[];
    lows.forEach(function(x){ if(top.length<10 && !seen[x.song]){ seen[x.song]=1; top.push(x);} });
    var h='<div>测量记录 <b>'+rows.length+'</b> 条 ｜ 覆盖曲目 <b>'+Object.keys(songs).length+'</b> 首 ｜ 最低音达 B1 的记录 <b>'+b1.length+'</b> 条</div>';
    h+='<div style="margin-top:8px"><b>最低音 Top10（按读数）</b></div>';
    h+='<table style="width:100%;border-collapse:collapse;margin-top:4px"><tr>'+
       ['曲目','最低音','频率','版本'].map(function(t){return '<th style="text-align:left;color:#888;font-weight:600;border-bottom:1px solid #eee;padding:6px">'+t+'</th>';}).join('')+'</tr>';
    top.forEach(function(x){
      var m=x.metrics||{};
      h+='<tr><td style="padding:6px;border-bottom:1px solid #f2f2f2">'+x.song+'</td>'+
         '<td style="padding:6px;border-bottom:1px solid #f2f2f2">'+(m.low_note||'—')+'</td>'+
         '<td style="padding:6px;border-bottom:1px solid #f2f2f2">'+(m.low_hz?m.low_hz+' Hz':'—')+'</td>'+
         '<td style="padding:6px;border-bottom:1px solid #f2f2f2;color:#888">'+(x.version||'')+'</td></tr>';
    });
    h+='</table><div style="color:#999;font-size:12px;margin-top:8px">数据生成：'+(d.generated_at||'')+' ｜ 口径见页尾“方法与边界”</div>';
    host.innerHTML=h;
  }).catch(function(){ var h=document.getElementById('voiceLiveBody'); if(h) h.textContent='数据读取失败'; });
})();
</script>
""" + END


def run(script: str) -> int:
    r = subprocess.run([PY, "-X", "utf8", str(ROOT / "project_b" / script)], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    tail = (r.stdout or "").strip().splitlines()[-3:]
    for t in tail:
        print("  " + t[:160])
    if r.returncode != 0:
        print("  [FAIL] " + (r.stderr or "")[-200:])
    return r.returncode


def main() -> int:
    print("1) 刷新声学汇总")
    run("build_vocal_longtable.py")
    print("2) 生成数据源状态")
    run("build_voice_status.py")
    print("3) 更新 voice.html 动态块")
    t = VOICE.read_text(encoding="utf-8")
    if START in t and END in t:
        t = re.sub(re.escape(START) + r".*?" + re.escape(END), BLOCK, t, flags=re.S)
    elif "<body>" in t:
        t = t.replace("<body>", "<body>\n" + BLOCK, 1)
    else:
        print("  voice.html 找不到插入点")
        return 1
    # 同步页面上的「更新日期」与 JSON-LD 的 dateModified（之前是写死的 2026-09-11）
    try:
        vm = json.loads((ROOT / "data" / "vocal_measurements.json").read_text(encoding="utf-8"))
        date = (vm.get("generated_at") or "")[:10]
        rows = vm.get("rows") or []
        prec = {r["song"] for r in rows if r.get("layer") == "precision"}
        alb = {r["song"] for r in rows if r.get("layer") == "studio_album"}
        allsongs = {r["song"] for r in rows if r.get("song")}
        b1 = [r for r in rows if (r.get("metrics") or {}).get("low_note") == "B1"]
    except Exception:
        date = ""
    if date:
        t = re.sub(r"更新 \d{4}-\d{2}-\d{2}", f"更新 {date}", t)
        t = re.sub(r'"dateModified": "\d{4}-\d{2}-\d{2}"', f'"dateModified": "{date}"', t)
        # 头部一句改为数据驱动（不再写死“43 首 / 72 曲”）
        t = re.sub(r'<p class="sub">人声分离 F0 分析[^<]*</p>',
                   f'<p class="sub">人声分离 F0 分析 · 低音主区 B1–D2（61.5–75.5Hz） · '
                   f'精测 {len(prec)} 首 / 录音室 {len(alb)} 首 / 全部 {len(allsongs)} 首 · 更新 {date}</p>', t, count=1)
    # 状态条（数据源更新时间）若被别的生成器覆盖，补回来
    if "voiceStatus" not in t:
        bar = ('<div id="voiceStatus" style="max-width:1100px;margin:14px auto 0;padding:10px 16px;'
               'border:1px solid #e5e5e5;border-radius:10px;background:#fafafa;font-size:12.5px;color:#666">'
               '数据源状态加载中…</div>\n<script>\n(function(){\n'
               "fetch('data/voice_sources_status.json?t='+Date.now()).then(function(r){return r.json();}).then(function(d){\n"
               "var el=document.getElementById('voiceStatus'); if(!el) return;\n"
               "var rows=(d.sources||[]).map(function(s){return s.label+'：'+(s.updated||'—')+(s.note?('（'+s.note+'）'):'');}).join(' ｜ ');\n"
               "el.innerHTML='<b>数据源更新时间</b>　'+rows;\n"
               "}).catch(function(){});\n})();\n</script>\n")
        if "<body>" in t:
            t = t.replace("<body>", "<body>\n" + bar, 1)
    VOICE.write_text(t, encoding="utf-8")
    print(f"  已写入动态块；更新日期 → {date}")

    # 新数据日才发一次站内通知（避免每天刷屏）
    try:
        marker = ROOT / "temp" / "voice_last_notified.txt"
        old = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
        if date and date != old:
            import subprocess as _sp
            msg = (f"声学数据已刷新：精测 {len(prec)} 首 / 录音室 {len(alb)} 首 / 全部 {len(allsongs)} 首；"
                   f"最低音达 B1 的记录 {len(b1)} 条；数据日期 {date}。")
            _sp.run([PY, "-X", "utf8", str(ROOT / "project_b" / "notify.py"),
                     "声学数据已更新", msg], cwd=str(ROOT), capture_output=True)
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(date, encoding="utf-8")
            print("  已发站内通知")
    except Exception as e:
        print("  通知失败:", str(e)[:80])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
