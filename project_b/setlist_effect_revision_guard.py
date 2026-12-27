"""Gate one known stale setlist effect during authoritative revision, never alter raw monitoring observations.
When next source-derived dashboard run has correct membership, the temporary qualifier disappears automatically.
"""
import copy,hashlib,json,re
from pathlib import Path
TARGET_DAY="2024-05-25"
TARGET_SCENE="杭州"
TITLE_SHA="5ec89b2a79603273254feb6808fe42865f7351ee84b96d9838ced1be3dacb8f8"
NOTE="该场歌单分组效应待按修订歌单重算"
AGG_NOTE="2024-05-25 杭州场歌单分组效应和包含该场的形态聚合仍待按修订歌单同源重算；下列旧版汇总不作现行歌单因果或实际演唱结论。"

def _match(name):return hashlib.sha256(str(name).encode("utf8")).hexdigest()==TITLE_SHA
def stale(e,root):
    if not isinstance(e,dict) or (e.get("date"),e.get("scene"))!=(TARGET_DAY,TARGET_SCENE):return False
    if not any(r.get("on_setlist") and _match(r.get("name")) for r in e.get("songs",[])):return False
    src=Path(root)/"data"/"setlists.json"
    if not src.is_file():raise ValueError("cannot verify revised setlist scope")
    actual=json.loads(src.read_text(encoding="utf8"))["setlists"][TARGET_DAY]
    if actual.get("scene")!=TARGET_SCENE:raise ValueError("setlist scene identity drift")
    return not any(_match(r.get("title")) for r in actual["songs"])

def mask_event(e,root):
    if not stale(e,root):return e
    e=copy.deepcopy(e)
    e.update(setlist_uplift=None,radiance_uplift=None,songs=[],top_songs=[],pattern=NOTE,setlist_scope_status="pending_rebuild",setlist_scope_note=NOTE)
    return e

def mask_dashboard(doc,root):
    rows=doc.get("tour_song_effects",[])
    matches=[i for i,e in enumerate(rows) if stale(e,root)]
    if not matches:return doc
    if len(matches)!=1:raise ValueError("ambiguous revised effect scene")
    out=copy.deepcopy(doc);i=matches[0];out["tour_song_effects"][i]=masked=mask_event(rows[i],root)
    summaries=out.get("chart_summaries",{});summary=summaries.get("tour_song_effects")
    if isinstance(summary,str):
        pat=r"杭州\(2024-05-25\)追踪曲目池[^；]*；"
        total=masked.get("total_uplift")
        repl=("杭州(2024-05-25)追踪曲目池%+.1f%%；%s；"%(total,NOTE)) if total is not None else "杭州(2024-05-25)；"+NOTE+"；"
        summary,n=re.subn(pat,lambda _:repl,summary);
        if n!=1:raise ValueError("old dashboard summary scope ambiguous")
        summaries["tour_song_effects"]=summary
    ra=out.get("radiation_analysis")
    if isinstance(ra,dict):ra["data_quality_note"]=(str(ra.get("data_quality_note") or "")+" "+AGG_NOTE).strip()
    analysis=out.get("analysis")
    if isinstance(analysis,dict) and isinstance(analysis.get("warnings"),list):analysis["warnings"].append(AGG_NOTE)
    out["setlist_revision_scope"]={"pending_event":TARGET_DAY,"scene":TARGET_SCENE,"note":NOTE,"aggregate_note":AGG_NOTE}
    return out

def project_dependents(raw_main,public_main,view_bytes,lite_bytes,stage_dir,root):
    """Owner-stage only; source files stay raw. No changes for an already-current run."""
    if "setlist_revision_scope" not in public_main:return {}
    raw_target=[e for e in raw_main.get("tour_song_effects",[]) if stale(e,root)]
    revised=[e for e in public_main.get("tour_song_effects",[]) if (e.get("date"),e.get("scene"))==(TARGET_DAY,TARGET_SCENE)]
    if len(raw_target)!=1 or len(revised)!=1 or revised[0].get("setlist_scope_status")!="pending_rebuild":raise ValueError("ambiguous owner effect revision")
    old=raw_target[0];new=revised[0]
    view=json.loads(view_bytes);lite=json.loads(lite_bytes)
    oldview=[e for e in view.get("tour_song_effects",[]) if stale(e,root)]
    if oldview!=raw_target:raise ValueError("owner view effect source mismatch")
    view=mask_dashboard(view,root)
    actual=[e for e in view.get("tour_song_effects",[]) if (e.get("date"),e.get("scene"))==(TARGET_DAY,TARGET_SCENE)]
    if actual!=revised:raise ValueError("owner view effect projection mismatch")
    lrows=[e for e in lite.get("tour_song_effects",[]) if (e.get("date"),e.get("scene"))==(TARGET_DAY,TARGET_SCENE)]
    if len(lrows)!=1 or any(lrows[0].get(k)!=old.get(k) for k in ("total_uplift","pattern","top_songs")):raise ValueError("owner lite effect source mismatch")
    lrows[0].update(pattern=new["pattern"],top_songs=[])
    # The lite source has no subgroup fields. Retain its compact contract.
    stage=Path(stage_dir);stage.mkdir(parents=True,exist_ok=True)
    vp=stage/"dashboard_view.json";lp=stage/"dashboard_lite.json"
    vp.write_text(json.dumps(view,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    lp.write_text(json.dumps(lite,ensure_ascii=False,indent=1),encoding="utf8")
    from dashboard_transform import build_summary
    build_summary(stage,write=True)
    return {f"dashboard/{p.name}":p for p in (vp,lp,stage/"dashboard_summary.json")}
