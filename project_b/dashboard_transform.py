#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P4-3：Dashboard 首屏摘要派生 + HTML 异步数据加载变换。

- summary 从现有 dashboard_view.json 派生，只保留已声明的首屏静态元数据/摘要字段；
- transform_html 将同步 XHR 数据加载改为异步 Promise 门，并把后续依赖 dashboardData 的脚本
  延迟到数据就绪后按原顺序执行；完整图表数据仍由 dashboard_view.json 提供（失败回退 dashboard_data.json）。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8))
def _summary_fields():
    p = ROOT / "data" / "dashboard_summary_fields.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8")).get("required_fields") or []
    return ["timestamp", "batch_count", "total_songs", "link_uids", "name_uids", "chart_summaries", "complete_rate", "date_range"]


SUMMARY_FIELDS = _summary_fields()


def build_summary(dashboard_dir: Path | str | None = None, write: bool = True) -> dict:
    d = Path(dashboard_dir) if dashboard_dir else ROOT / "dashboard"
    view_p = d / "dashboard_view.json"
    raw = view_p.read_bytes()
    view = json.loads(raw.decode("utf-8"))
    summary = {k: view[k] for k in SUMMARY_FIELDS if k in view}
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "source": {"path": "dashboard_view.json", "sha256": hashlib.sha256(raw).hexdigest()},
        "summary": summary,
    }
    if write:
        out = d / "dashboard_summary.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload


def transform_html(html: str) -> str:
    """幂等：将同步数据加载块改为异步门，并标记后续脚本延迟执行。"""
    if "dash-data-loader" in html and "dashboardDataReady" in html:
        return html
    m = re.search(r"<script>\s*// 数据加载：从独立的 JSON 加载.*?</script>", html, re.S)
    if not m:
        raise RuntimeError("找不到 dashboard 数据加载脚本块")
    block = m.group(0)
    inner = block[len("<script>"):-len("</script>")]
    split = "var dashboardData = window.dashboardData || {};"
    if split not in inner:
        raise RuntimeError("数据加载脚本缺少 dashboardData 赋值锚点")
    before, after = inner.split(split, 1)
    # after 开头的 if (!window.dashboardData) 失败提示保留在 runLegacy 中；成功时不会触发
    rest = split + after
    new_loader = """<script id="dash-data-loader">
(function(){
  function fetchJSONAsync(u){
    return fetch(u,{cache:'no-store'}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status+' '+u); return r.json(); });
  }
  function applySummary(sum){
    try{
      var s=(sum && sum.summary) || {};
      var el=document.getElementById('snapTime'); if(el && s.timestamp) el.textContent=s.timestamp;
      var tb=document.getElementById('todayBatches'); if(tb && s.batch_count) tb.textContent=s.batch_count;
    }catch(e){}
  }
  var ts='?t='+Date.now();
  window.dashboardSummaryReady = fetchJSONAsync('dashboard_summary.json'+ts).then(function(sum){ window.dashboardSummary=sum; applySummary(sum); return sum; }).catch(function(e){ console.warn('dashboard summary load failed:',e); return null; });
  window.dashboardDataReady = fetchJSONAsync('dashboard_view.json'+ts)
    .catch(function(){ return fetchJSONAsync('dashboard_data.json'+ts); })
    .then(function(d){ window.dashboardData=d; return d; })
    .catch(function(e){
      window.dashboardData=null;
      try{ var fb=document.getElementById('freshnessBar'); if(fb) fb.insertAdjacentHTML('afterend','<div style="color:#ff9f7f;padding:20px;text-align:center;background:rgba(255,159,127,0.08);border:1px solid rgba(255,159,127,0.3);border-radius:12px;margin:20px 0;">数据加载失败，请刷新重试；若持续失败请检查网络。</div>'); }catch(_e){}
      console.error('dashboard data load failed:',e);
      throw e;
    });
  function runDeferredScripts(){
    var list=document.querySelectorAll('script[data-after-dash="1"]');
    function next(i){
      if(i>=list.length) return;
      var tpl=list[i];
      var s=document.createElement('script');
      if(tpl.getAttribute('data-src')){
        s.src=tpl.getAttribute('data-src');
        s.onload=function(){ next(i+1); };
        s.onerror=function(){ next(i+1); };
        document.body.appendChild(s);
      } else {
        s.textContent=tpl.textContent;
        document.body.appendChild(s);
        next(i+1);
      }
    }
    next(0);
  }
  function runLegacy(){
__REST__
  }
  window.dashboardDataReady.then(function(){ runLegacy(); runDeferredScripts(); }).catch(function(){});
})();
</script>""".replace("__REST__", rest)
    tail = html[m.end():]
    def repl(mm):
        attrs = mm.group(1) or ""
        body = mm.group(2)
        if 'application/ld+json' in attrs or 'type="text/plain"' in attrs or 'data-after-dash' in attrs or 'id="dash-lazy-loader"' in attrs:
            return mm.group(0)
        src = re.search(r'src="([^"]+)"', attrs)
        if src:
            return f'<script type="text/plain" data-after-dash="1" data-src="{src.group(1)}"></script>'
        idm = re.search(r'id="([^"]+)"', attrs)
        idattr = f' id="{idm.group(1)}"' if idm else ''
        return f'<script type="text/plain" data-after-dash="1"{idattr}>{body}</script>'
    tail2 = re.sub(r"<script([^>]*)>(.*?)</script>", repl, tail, flags=re.S)
    return html[:m.start()] + new_loader + tail2


def process(dashboard_dir: Path | str | None = None, html: str | None = None) -> tuple[str, dict]:
    d = Path(dashboard_dir) if dashboard_dir else ROOT / "dashboard"
    if html is None:
        html = (d / "index.html").read_text(encoding="utf-8")
    new_html = transform_html(html)
    summary = build_summary(d, write=True) if (d / "dashboard_view.json").exists() else {}
    if html is not None and (d / "index.html").exists():
        (d / "index.html").write_text(new_html, encoding="utf-8")
    return new_html, summary


if __name__ == "__main__":
    new_html, summary = process()
    print(f"[dashboard-transform] html transformed, summary keys={list((summary.get('summary') or {}).keys())}")
