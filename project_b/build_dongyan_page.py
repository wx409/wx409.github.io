# -*- coding: utf-8 -*-
"""build_dongyan_page.py —— 东演专区页 → dongyan.html

定位：把「王晰 × 中国东方演艺集团」的合作项目收在一页（当前：歌舞剧《草原之夜》、演唱会《沉响与长歌》）。
数据来源：
  · data/dongyan_projects.json —— 定性内容（角色、说明、主创、出处；人工维护）
  · data/activity_master.json  —— 场次/日期/城市/曲目（派生，**页面里的数字全部从这里算**，禁写死）
  · data/event_lifecycle.json  —— 官宣/开演里程碑与指数窗口（有则展示）
用法：python -X utf8 project_b\\build_dongyan_page.py
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
OUT = ROOT / "dongyan.html"
URL = "https://wx409.github.io/dongyan.html"
TODAY = date.today().isoformat()
CHENXIANG_ID = "chenxiang-yu-changge-2026"
CSS = ("body{font-family:-apple-system,'Segoe UI','Microsoft YaHei',sans-serif;max-width:960px;margin:0 auto;"
       "padding:24px 18px 60px;line-height:1.75;color:#222}h1{font-size:1.7rem;margin:.2em 0 .6em}"
       "h2{font-size:1.25rem;margin:2em 0 .5em;padding-bottom:.25em;border-bottom:2px solid #a8323d}"
       "h3{font-size:1.05rem;margin:1.4em 0 .4em}.lead{color:#555}table{border-collapse:collapse;width:100%;"
       "margin:.6em 0;font-size:.94rem}th,td{border:1px solid #e2e2e2;padding:6px 9px;text-align:left;vertical-align:top}"
       "th{background:#faf7f7}.badge{display:inline-block;background:#a8323d;color:#fff;border-radius:4px;"
       "padding:1px 8px;font-size:.8rem;margin-left:8px;vertical-align:middle}.role{background:#f3f3f3;color:#444}"
       ".meta{color:#666;font-size:.9rem}.box{background:#fafafa;border-left:4px solid #a8323d;padding:10px 14px;"
       "margin:1em 0}ul{padding-left:1.3em}.tag{display:inline-block;background:#f1f1f1;border-radius:10px;"
       "padding:1px 9px;margin:2px 4px 2px 0;font-size:.86rem}.pending{color:#8a6d3b;background:#fcf8e3;"
       "border-left:4px solid #faebcc;padding:8px 12px;font-size:.9rem}")


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


proj = load(D / "dongyan_projects.json", {})
am = load(D / "activity_master.json", {})
lc = load(D / "event_lifecycle.json", {})
rows = am.get("rows", [])
events = lc.get("events", [])


def shows_for(match: str) -> list[dict]:
    out = [r for r in rows if isinstance(r, dict) and match in (r.get("title") or "")]
    out.sort(key=lambda r: r.get("date") or "")
    return out


def songs_for(match: str) -> list[str]:
    seen, out = set(), []
    for r in shows_for(match):
        for s in r.get("songs") or []:
            if s not in seen:
                seen.add(s)
                out.append(s)
    return out


def nights_for(project: dict, root: Path = ROOT) -> list[dict]:
    """仅确切沉响项目；现行分夜歌单编号及展开曲目，不消费旧 delta。"""
    if not isinstance(project, dict) or project.get("id") != CHENXIANG_ID:
        return []
    out = []
    for day in ("2026-10-09", "2026-10-10"):
        f = root / "data" / "show_setlists" / (day+"_北京.json")
        j = json.loads(f.read_text(encoding="utf-8"))
        seg = j["segment_list"]
        flat = [song for item in seg for song in item["songs"]]
        if j["show"]["date"] != day or "沉响与长歌" not in j["show"]["name"] or [x["no"] for x in seg] != list(range(1,len(seg)+1)) or len(seg)!=j["segments_no"] or len(flat)!=j["songs_n"] or len(set(flat))!=len(flat) or set(flat)!=set(j["songs"]):
            raise ValueError("Review current separate concert registration before rendering")
        points=[x["song"] for x in seg if x.get("note","").startswith("点歌 ")]
        extra=j.get("has_encore_extra",[])
        if len(points)!=4 or extra != ([] if day.endswith("09") else ["生日歌"]):
            raise ValueError("Review current audience-request/extra registration")
        composite=[x["songs"] for x in seg if len(x["songs"])>1]
        out.append({"date":day,"segments":len(seg),"songs":len(flat),"titles":flat,"point_song":points,"extra":extra,"composite_count":len(composite),"composite_titles":sum(map(len,composite)),"file":f.name})
    if out[0]["point_song"]==out[1]["point_song"]:
        raise ValueError("Do not reuse audience requests between concerts")
    a,b=out
    b["only_second"]=[x for x in b["titles"] if x not in a["titles"]]
    b["only_first"]=[x for x in a["titles"] if x not in b["titles"]]
    return out


def esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def conversion_rows_for_project(project: dict, root: Path = ROOT) -> list[dict]:
    """编号与展开登记均从现行分夜歌单派生；其他项目一律无此口径。"""
    return [{"date":r["date"],"primary":r["segments"],"total":r["songs"],
             "with_encore":r["songs"]+len(r["extra"]) if r["extra"] else None,
             "extra":r["extra"],
             "conversion":f"{r['segments']} − {r['composite_count']} + {r['composite_titles']} = {r['songs']}"}
            for r in nights_for(project,root)]



def wall_rows(project):
    import hashlib
    from collections import defaultdict
    issues, accepted = [], []
    try:
        obj = json.loads((D / "activity_credits.json").read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [], ["登记文件不可读 " + type(exc).__name__]
    if (not isinstance(obj, dict) or obj.get("work") != project["title"]
            or obj.get("schema") != "activity_credits/v1"
            or not isinstance(obj.get("performances"), list)):
        return [], ["剧目或登记结构不符"]
    groups = defaultdict(lambda: ([], []))
    for side, entries in enumerate((rows, obj["performances"])):
        for x in entries:
            if not side and (not isinstance(x, dict) or project["match"] not in str(x.get("title"))):
                continue
            if not isinstance(x, dict):
                return [], ["登记项无法辨认"]
            day, city = x.get("date"), x.get("city")
            try:
                if date.fromisoformat(day).isoformat() != day or not isinstance(city,str) or not city.strip():
                    raise ValueError
            except (TypeError, ValueError):
                issues.append("日期或城市无效")
                continue
            groups[day,city.strip()][side].append(x)
    if not groups:
        issues.append("缺少场次登记")
    for (day,city),(aa,bb) in sorted(groups.items()):
        label = day+" "+city
        if len(aa)!=1 or len(bb)!=1:
            issues.append(label+"（重复或缺少配对）")
            continue
        a,b = aa[0],bb[0]
        venue,kind = b.get("venue"),b.get("registration")
        key = json.dumps([a,venue,kind],sort_keys=True,ensure_ascii=False)
        pin = b.get("reviewed_pair_sha256")
        paired = (pin == hashlib.sha256(key.encode()).hexdigest() if pin is not None
                  else a.get("venue")==venue)
        if (not paired or not isinstance(venue,str) or not venue.strip()
                or a.get("title") not in (project["title"],project["match"])
                or kind not in ("history","plan") or a.get("registration",kind)!=kind
                or not isinstance(b.get("note",""),str)
                or (kind=="history" and ("计划" in b.get("note","") or day>TODAY))
                or any(w in str(a.get("status")) for w in ("取消","延期","未演"))):
            issues.append(label+"（场馆、状态或登记依据待核）")
            continue
        note = "计划登记，王晰实际参演待核" if kind=="plan" else b.get("note") or "历史登记"
        accepted.append(dict(b,note=note))
    return accepted,issues


parts: list[str] = []
jsonld_events = []
for p in proj.get("projects", []):
    is_chenxiang = isinstance(p, dict) and p.get("id") == CHENXIANG_ID
    conv = ""
    wall = p.get("id") == "changcheng-chang-2026"
    sh = [] if wall else shows_for(p["match"])
    if wall:
        reg, issues = wall_rows(p)
        if issues:
            print("[dongyan] Changcheng pending:",len(issues))
            p = dict(p,venue="场馆与排期待复核",facts=[],sources=["活动表与剧目登记待交叉核定"])
        history = [r for r in reg if r["registration"] == "history"]
        plans = [r for r in reg if r["registration"] == "plan"]
    nts = nights_for(p)
    sg = [] if wall else songs_for(p["match"])
    if is_chenxiang:
        sg = list(dict.fromkeys(x for row in nts for x in sorted(row["titles"])))
    cities = []
    for r in sh:
        c = (r.get("city") or "").strip()
        if c and c not in cities:
            cities.append(c)
    span = ""
    if sh:
        span = sh[0]["date"] if len(sh) == 1 else "%s ~ %s" % (sh[0]["date"], sh[-1]["date"])
    parts.append('<h2>%s<span class="badge">%s</span></h2>' % (esc(p["title"]), esc(p.get("kind", ""))))
    # ★ 2026-10-14：曲目口径改为**两栏并列**（节目编号 23｜实际歌曲 N，换算式同列），
    #   数字从 data/show_setlists/*.json 现算，禁手写。
    if is_chenxiang:
        try:
            _rows = conversion_rows_for_project(p)
            if _rows:
                bits = []
                for r in _rows:
                    line=f"{r['date']}：节目编号 <b>{r['primary']}</b>｜实际歌曲 <b>{r['total']}</b> 首（按歌单展开登记）"
                    if r["extra"]:
                        line+="；另列加唱《"+"、".join(esc(x) for x in r["extra"])+"》，含加唱的实际歌曲 <b>%d</b> 首"%r["with_encore"]
                    bits.append(line)
                conv = ("；".join(bits)
                        + "。换算式：" + (_rows[-1].get("conversion") or "")
                        + "（旧文「19 段 / 26 曲」为早期口径，已作废；此为双人整场登记，不等同王晰个人实唱数）")
        except Exception as e:
            conv = f"（口径读取失败：{e}）"
    if not sg:
        song_cell = "暂无曲目数据（歌舞剧以现场为准）"
    elif is_chenxiang:
        song_cell = conv or ("共 <b>%d</b> 首（按长表去重）" % len(sg))
    else:
        # 非沉响项目：只列已登记线索，不冒称完整场次歌单，更不借用沉响的换算式。
        song_cell = "待核：仅登记曲目线索 <b>%d</b> 条，非完整场次歌单（以现场为准）" % len(sg)
    _date_part = "（%s）" % esc(span) if span else ""
    _city_part = "，覆盖 %s" % "、".join(cities) if cities else ""
    if p.get("id") == "caoyuan-zhiye-2026":
        count_html = ("公开演出表登记 <b>%d</b> 场%s%s；王晰个人出演场次范围待核（不推断其出演全部场次）"
                      % (len(sh), _date_part, _city_part))
    else:
        count_html = "共 <b>%d</b> 场%s%s" % (len(sh), _date_part, _city_part)
    if wall:
        count_html = "历史登记 <b>%d</b> 场，计划登记 <b>%d</b> 场（计划场个人参演待核）" % (len(history), len(plans))
    parts.append('<table><tr><th>王晰的角色</th><td><span class="badge role">%s</span></td></tr>'
                 '<tr><th>主要场馆</th><td>%s</td></tr>'
                 '<tr><th>场次</th><td>%s</td></tr>'
                 '<tr><th>曲目</th><td>%s</td></tr></table>'
                 % (esc(p.get("role", "")), esc(p.get("venue", "")), count_html, song_cell))
    parts.append('<p class="lead">%s</p>' % esc(p.get("summary", "")))
    facts = list(p.get("facts") or [])
    if sh and not wall:
        if p.get("id") == "caoyuan-zhiye-2026":
            facts = ["公开演出表登记 %d 场（%s，%s），场次由 `data/activity_master.json` 派生、非手写；王晰个人出演场次范围待核，不推断其出演全部场次"
                     % (len(sh), span, "、".join(cities))] + facts
        else:
            facts = ["共 %d 场（%s，%s），场次由 `data/activity_master.json` 派生、非手写"
                     % (len(sh), span, "、".join(cities))] + facts
    if facts:
        parts.append("<h3>可引用要点</h3><ul>%s</ul>"
                     % "".join("<li>%s</li>" % esc(f) for f in facts))
    if p.get("credits"):
        parts.append("<h3>关键主创（已核实）</h3><table><tr><th>职务</th><th>姓名</th><th>最亮眼履历</th><th>出处</th></tr>%s</table>"
                     % "".join("<tr><td>%s</td><td><b>%s</b></td><td>%s</td><td class=meta>%s</td></tr>"
                               % (esc(c["role"]), esc(c["name"]), esc(c["highlight"]), esc(c["source"]))
                               for c in p["credits"]))
    if sg:
        heading = "两晚登记曲目去重汇总（不含另列加唱）" if is_chenxiang else "已登记曲目线索（非完整场次歌单）"
        parts.append("<h3>%s</h3><p>%s</p>" % (heading, "".join('<span class="tag">%s</span>' % esc(s) for s in sg)))
    if nts:
        night_rows = []
        for n in nts:
            extra = ["点歌段："+"、".join(esc(x) for x in n["point_song"])]
            if n["extra"]:
                extra.append("另列加唱："+ "、".join(esc(x) for x in n["extra"]))
            if n.get("only_second"):
                extra.append("仅次晚歌单登记："+ "、".join(esc(x) for x in n["only_second"]))
            if n.get("only_first"):
                extra.append("仅首晚歌单登记："+ "、".join(esc(x) for x in n["only_first"]))
            night_rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td class=meta>%s</td></tr>"
                        % (esc(n["date"]), esc(n["segments"]), esc(n["songs"]), "；".join(extra)))
        parts.append("<h3>按夜场次与歌单差异</h3>"
                     "<table><tr><th>日期</th><th>编号数</th><th>展开登记曲目数（另列加唱除外）</th><th>各晚点歌及登记差异</th></tr>%s</table>"
                     "<p class=meta>数据源：<code>data/show_setlists/*.json</code>（按夜独立歌单；登记差集不能推断替换、取消或未唱）｜"
                     "★ 本页场次属「院团合作场次（东演）」，与个人巡演 59 场<b>分列</b>，不得混加</p>"
                     % "".join(night_rows))
    if wall:
        parts.append("<h3>演出记录与计划</h3><table><tr><th>日期</th><th>城市</th><th>登记说明</th></tr>%s</table>"
                     % "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>"
                               % (esc(r["date"]), esc(r["city"]), esc(r["note"])) for r in reg))
        if issues:
            parts.append('<div class="pending">登记异常，待人工核定（不计入历史或计划）'+esc("、".join(issues))+'</div>')
        for r in history:
            jsonld_events.append({"@type":"Event", "name":p["title"],
                                  "startDate":r["date"], "endDate":r["date"],
                                  "location":{"@type":"Place","name":r["venue"],"address":r["city"]},
                                  "performer":{"@type":"Person","name":"王晰"}})
    elif sh:
        parts.append("<h3>场次表</h3><table><tr><th>日期</th><th>城市</th><th>曲目数</th><th>出处</th></tr>%s</table>"
                     % "".join("<tr><td>%s</td><td>%s</td><td>%d</td><td class=meta>%s</td></tr>"
                               % (esc(r.get("date")), esc(r.get("city")), len(r.get("songs") or []), esc(r.get("status") or r.get("source") or ""))
                               for r in sh))
        jsonld_events.append({"@type": "Event", "name": p["title"],
                              "startDate": sh[0]["date"], "endDate": sh[-1]["date"],
                              "location": {"@type": "Place", "name": p.get("venue", ""), "address": "、".join(cities)},
                              "performer": {"@type": "Person", "name": "王晰"}})
    ev = next((e for e in events if p["match"] in (e.get("title") or "")), None)
    if wall and (not history or issues):
        ev = None
    if ev and ev.get("milestones"):
        ms = ev["milestones"]
        parts.append('<h3>数据窗口（里程碑前后指数）</h3><table><tr><th>里程碑</th><th>日期</th><th>窗口统计</th></tr>%s</table>'
                     % "".join("<tr><td>%s</td><td>%s</td><td class=meta>%s</td></tr>"
                               % (esc(m.get("kind")), esc(m.get("date")),
                                  esc(json.dumps(m.get("stats"), ensure_ascii=False)[:300]) if m.get("stats") else "待数据")
                               for m in ms))
    if p.get("pending"):
        parts.append('<div class="pending">%s</div>' % esc(p["pending"]))
    srcs = p.get("sources", [])
    if any(re.search(r"(?:[A-Za-z]:[\\/]|\\\\[A-Za-z0-9]|file://)", str(s)) for s in srcs):
        raise SystemExit("[dongyan] sources 含本机路径；请改为通用表名/公开来源，勿把本机绝对路径渲染到公开页")
    parts.append('<p class="meta">出处：%s</p>' % esc("；".join(srcs)))

jsonld = {
    "@context": "https://schema.org", "@type": "CollectionPage",
    "name": "东演合作专区 · AI 可读数字档案｜GEO 资料站", "url": URL,
    "description": "王晰与中国东方演艺集团合作项目档案：歌舞剧《草原之夜——来自可克达拉的歌谣》、演唱会《沉响与长歌》，含场次、曲目、关键主创与出处。",
    "isPartOf": {"@type": "WebSite", "name": "AI 可读数字档案｜GEO 资料站", "url": "https://wx409.github.io/"},
    "about": {"@type": "PerformingGroup", "name": proj.get("org", {}).get("name", "中国东方演艺集团")},
    "hasPart": jsonld_events,
    "dateModified": TODAY,
}

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>东演合作专区 · AI 可读数字档案｜GEO 资料站</title>
<meta name="description" content="王晰 × 中国东方演艺集团合作项目档案：歌舞剧《草原之夜》、演唱会《沉响与长歌》——场次、曲目、关键主创与逐条出处。">
<meta name="robots" content="index, follow">
<link rel="canonical" href="%(url)s">
<script type="application/ld+json">%(jsonld)s</script>
<style>%(css)s</style>
</head>
<body>
<!-- NAV_START --><!-- NAV_END -->
<main>
<h1>东演合作专区<span class="badge">%(_org)s</span></h1>
<p class="lead">%(orgnote)s</p>
%(body)s
<div class="box"><b>口径提醒</b>：本页收录的是王晰与院团合作的<b>单场 / 驻演项目</b>，与个人巡演、签唱会等歌单活动登记<b>分列</b>，不同资料口径不直接相加；巡演场次见 <a href="live/">演出详情目录</a> 与 <a href="map/">巡演地图</a>。</div>
<p class="meta">页面生成：%(today)s ｜ 数字全部由 <code>data/activity_master.json</code> 派生（不写死）｜ 定性内容维护于 <code>data/dongyan_projects.json</code></p>
</main>
<!-- FOOTER_NAV_START --><!-- FOOTER_NAV_END -->
</body>
</html>
""" % {
    "url": URL, "css": CSS, "today": TODAY,
    "jsonld": json.dumps(jsonld, ensure_ascii=False, indent=1),
    "_org": esc(proj.get("org", {}).get("name", "")),
    "orgnote": esc(proj.get("org", {}).get("note", "")),
    "body": "\n".join(parts),
}

OUT.write_text(html, encoding="utf-8")
print("[OK] %s（%d 项目｜%d 字节）" % (OUT.name, len(proj.get("projects", [])), len(html.encode("utf-8"))))
