
"""Verified, exact BV date-role overlay. Never changes legacy acoustic measurement buckets."""
import json,re,html
from datetime import date,datetime
from pathlib import Path

def load_roles(path):
    d=json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("schema")!=1:raise ValueError("material role schema")
    seen=set()
    for r in d["records"]:
        if r["bv"] in seen or not re.fullmatch(r"BV[0-9A-Za-z]{10}",r["bv"]):raise ValueError("duplicate/invalid BV review")
        seen.add(r["bv"])
        a=date.fromisoformat(r["show_date"]);b=date.fromisoformat(r["publication_date"]);c=datetime.fromisoformat(r["downloaded_at"])
        if not a<=b<=c.date():raise ValueError("invalid material role chronology")
        if not r["evidence_urls"] or any(not u.startswith("https://") for u in r["evidence_urls"]):raise ValueError("review evidence absent")
    for c in d["conflicts"]:
        if c["bv"] not in seen or date.fromisoformat(c["publication_date"])>=date.fromisoformat(c["claimed_show_date"]) or c["eligible_as_independent_show_material"] is not False:
            raise ValueError("invalid material source conflict")
    return d

def resolve_live_role(row,pool,source,stage,roles):
    matches=[r for r in roles["records"] if r["bv"]==row.get("bv")]
    if not matches:
        from material_archive_roles import project_live
        return project_live(row,pool,source,stage)
    if len(matches)!=1:raise ValueError("ambiguous reviewed BV")
    r=matches[0]
    if not (row.get("song")==r["song"] and row.get("title")==r["title"] and
            pool.get("bv")==r["bv"] and pool.get("title")==r["title"] and pool.get("pubdate")==r["publication_date"] and
            source.get("bv")==r["bv"] and source.get("song")==r["song"] and source.get("title")==r["title"] and
            source.get("pubdate")==r["publication_date"] and source.get("fetched_at")==r["downloaded_at"] and
            len(stage)==1 and stage[0].get("bv")==r["bv"] and stage[0].get("tag")==r["legacy_stage_tag"] and
            stage[0].get("date")==r["legacy_stage_date"] and stage[0].get("tour")==r["legacy_stage_tour"] and stage[0].get("city")==r["city"]):
        raise ValueError("reviewed material identity/date drift: "+r["bv"])
    result=dict(row)
    result.update({"date":r["show_date"],"tour":r["show_tour"],"city":r["city"],"publication_date":r["publication_date"],"fetched_at":source["fetched_at"],
                   "date_role":"performance_date","date_evidence_urls":r["evidence_urls"],"identity_review_scope":"仅素材归场，非声学复核"})
    return result

def annotate_bili_version(row,roles):
    r=dict(row)
    for c in roles["conflicts"]:
        if r.get("BV")==c["bv"] and str(r.get("日期"))==c["claimed_show_date"].replace("-","") and r.get("城市")==c["city"]:
            r.update({"来源版本状态":c["status"],"可作本场独立证据":False,"来源上传日期":c["publication_date"],"来源版本说明":c["note"]})
    return r

def date_cell_html(row):
    value=html.escape(row["date"])
    if row.get("date_role")=="reviewed_performance_date":
        return value + '<br><small>上传 '+html.escape(row['publication_date'])+'；归档日未核</small>'
    if row.get("date_role")=="performance_date":
        value += '<br><small>上传 '+html.escape(row["publication_date"])+'；原件归档 '+html.escape(row["fetched_at"])+'；仅素材归场，非声学复核</small>'
    return value

def role_markdown(rows):
    a=[r for r in rows if r.get("date_role")=="performance_date"]
    b=[r for r in rows if r.get("date_role")=="reviewed_performance_date"]
    extra=["","## 已核演出归场（上传及原件归档分开）",""]+[f"- [{r['bv']}](https://www.bilibili.com/video/{r['bv']})：{r['song']}，{r['city']}演出 {r['date']}；上传 {r['publication_date']}；原件归档日待核。" for r in b] if b else []
    if not a:return extra
    return extra + ["","## 已核素材日期角色（非声学复核）",""]+[f"- [{r['bv']}](https://www.bilibili.com/video/{r['bv']})：{r['song']}，{r['city']}演出 {r['date']}；上传 {r['publication_date']}；原件归档 {r['fetched_at']}。" for r in a]

def conflict_markdown(rows):
    a=[r for r in rows if r.get("来源版本状态")=="来源版本待核"]
    if not a:return []
    return ["","## 来源版本待核（不影响演出歌单）",""]+[f"- [{r['BV']}]({r['url']})：{r['城市']} {r['日期']}，{r['来源版本说明']}" for r in a]


def bili_link_markdown(row):
    link=f"[{row['BV']}]({row['url']})"
    if row.get("来源版本状态")=="来源版本待核":
        link+="（来源版本待核；不作本场独立证据）"
    return link

def annotate_audio_filename(item,roles):
    for r in roles["records"]:
        pub=r["publication_date"].replace("-","")
        names={r["city"]+pub+"_"+r["bv"]+".m4a",r["city"]+pub+"_"+r["bv"]+".wav"}
        if item.get("src")=="场次音频" and item.get("name") in names:
            if item.get("date8")!=pub:raise ValueError("reviewed material filename date drift")
            out=dict(item)
            out.update({"filename_date_role":"publication_date","verified_performance_date":r["show_date"],"filename_date_note":"文件名日期为上传日期，不是演出日期"})
            return out
    return item

def audio_filename_markdown(item):
    if item.get("filename_date_role")=="publication_date":
        return "（文件名日期为上传日期，非演出日期；核实演出 "+item["verified_performance_date"]+"）"
    return ""
