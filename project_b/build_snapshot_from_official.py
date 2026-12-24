# -*- coding: utf-8 -*-
"""QQ终批快照：原始观测本地保留，公开派生按来源修复，不重写既有历史行。"""
from __future__ import annotations
import argparse,datetime as dt,hashlib,html,json,math,os,pathlib,re,subprocess,sys,time,unicodedata,uuid
from contextlib import contextmanager
from pathlib import Path
import openpyxl
from zipfile import BadZipFile
from openpyxl.utils.exceptions import InvalidFileException
ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(os.environ.get("WX_QQ_TERMINAL_SOURCE",r"E:\wx\指数数据库\增补数据库2025.2.22-"))
PRIVATE=Path(os.environ.get("WX_QQ_TERMINAL_PRIVATE",r"E:\wx\index_records\qq_terminal_observations"))
PAT=re.compile(r"^(\d{4}\.\d{2}\.\d{2})(?:_(\d+))?\.xlsx$")
PATHS=("data/qq_index_live.json","data/qq_index_live_history.jsonl","data/qq_index_snapshot_status.json","dashboard/index-snapshot.html")
def sha(b): return hashlib.sha256(b).hexdigest()
def jbytes(d):return (json.dumps(d,ensure_ascii=False,indent=1)+"\n").encode("utf8")
def latest_source(base,day):
    lo=dt.datetime.combine(day,dt.time(23,55)); hi=dt.datetime.combine(day+dt.timedelta(days=1),dt.time(0,15))
    matches=[]
    for p in base.glob("*.xlsx"):
        m=PAT.fullmatch(p.name)
        if not m:continue
        stamp=dt.datetime.fromtimestamp(p.stat().st_mtime)
        named=dt.datetime.strptime(m.group(1),"%Y.%m.%d").date()
        if lo<=stamp<=hi and named in (day,day+dt.timedelta(days=1)):matches.append((stamp,p))
    return max(matches,default=(None,None))[1]
def norm(s):
    s=unicodedata.normalize("NFKC",str(s or "")).lower()
    s=re.sub(r"\s*\((?:live|完整版|现场|3d版|伴奏)\)\s*$","",s)
    return re.sub(r"[\s·《》,，。!！?？]","",s)
def num(v):
    try:
        n=float(str(v).replace(",","").strip())
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None
def rows_from(p,day,cat,now,stage):
    from io import BytesIO
    stamp=p.stat().st_mtime; contents=p.read_bytes(); digest=sha(contents)
    with BytesIO(contents) as f:
        w=openpyxl.load_workbook(f,read_only=True,data_only=True); rows=list(w.active.values); w.close()
    if sha(p.read_bytes())!=digest or p.stat().st_mtime!=stamp:raise ValueError("source_changed")
    cols=rows[0]
    if not set(("歌曲名称","演唱者","音乐指数","当前时间","链接","状态")).issubset(cols):raise ValueError("source_columns")
    observations=[]
    for i,row in enumerate(rows[1:],2):
        r=dict(zip(cols,row)); idx=num(r["音乐指数"])
        if idx is None:continue
        m=re.search(r"mid=([0-9A-Za-z]+)",str(r["链接"])); mid=m.group(1) if m else ""
        name=str(r["歌曲名称"] or "").strip(); ref=cat.get(mid)
        identity="catalog_match" if ref and norm(name)==norm(ref) else "catalog_conflict" if ref else "catalog_unknown"
        if r["状态"]!="成功":identity="collector_status_unverified"
        observations.append(dict(song=name,singer=str(r["演唱者"] or ""),mid=mid,index=idx,rank=num(r.get("全站排名")),yesterday_index=num(r.get("昨日音乐指数")),yesterday_rank=num(r.get("昨日全站排名")),listeners_now=num(r.get("当前收听人数")),history=str(r.get("历史成绩") or "").replace("\n","；"),date=str(day),stale_days=0,source="QQ音乐每日终批采集表",source_file=p.name,source_sha256=digest,source_written_at=dt.datetime.fromtimestamp(stamp).isoformat(timespec="seconds"),source_row=i,platform_reported_time=str(r.get("当前时间") or ""),processed_at=now.isoformat(timespec="seconds"),stage=stage,identity_status=identity,observation_id=f"{day}:{digest}:{i}"))
    return observations,len(rows)-1,digest
def atomic(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    t=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    with t.open("xb") as f:f.write(b);f.flush();os.fsync(f.fileno())
    os.replace(t,path)
@contextmanager
def lock(priv):
    priv.mkdir(parents=True,exist_ok=True); p=priv/"terminal_snapshot.lock"
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        os.write(fd,str(os.getpid()).encode());os.close(fd);yield
    finally:p.unlink()
def append_history(old,rows):
    parsed=[json.loads(x) for x in old.splitlines() if x.strip()]
    seen={x.get("observation_id") for x in parsed}
    new=[r for r in rows if r["observation_id"] not in seen]
    return old+(b"\n" if old and not old.endswith(b"\n") and new else b"")+b"".join((json.dumps(r,ensure_ascii=False)+"\n").encode("utf8") for r in new)
def render(rows,status):
    esc=lambda s:html.escape(str(s if s is not None else "—"))
    day=rows[0].get("date") if rows else None
    verified=bool(rows and rows[0].get("source_sha256"))
    state=("终批已确认" if status.get("status")=="ok" else "本次终批未确认，保留上次数据")
    desc=f"数据日期：{esc(day or '待核')}｜{esc(state)}｜核验时间：{esc(status.get('processed_at','待核'))}"
    if not verified:desc+="｜旧记录来源日期尚未经终批核验"
    if status.get("legacy_unverified_day_rows"):desc+=f"｜同日旧历史 {esc(status['legacy_unverified_day_rows'])} 条无终批来源指纹，保留原记录但不作今日统计"
    if status.get("held_rows"):desc+=f"｜另有 {esc(status['held_rows'])} 条身份待核，未进入公开榜"
    fmt=lambda v:esc(f"{v:,.0f}" if isinstance(v,(int,float)) else "—")
    body=[]
    for r in sorted(rows,key=lambda x:-(x.get("index") or 0)):
        if not isinstance(r.get("index"),(int,float)):continue
        body.append("<tr>"+''.join(f"<td>{x}</td>" for x in (esc(r.get("song")),fmt(r.get("index")),fmt(r.get("rank")),fmt(r.get("yesterday_index")),fmt(r.get("listeners_now")),esc(r.get("platform_reported_time") or "—"),esc(f"{r.get('listeners_peak')}（{r.get('listeners_peak_day') or '日期待核'}）" if r.get("listeners_peak") is not None else "—"),esc(r.get("history") or "—")))+"</tr>")
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>QQ音乐指数每日快照｜王晰数字档案</title><meta name='description' content='QQ音乐23:55终批采集表中有指数的曲目；23:58快照与次日00:10补核。'><link rel='canonical' href='https://wx409.github.io/dashboard/index-snapshot.html'><style>body{background:#0d1230;color:#dbe3f0;font:16px system-ui;margin:0}.wrap{max-width:1000px;padding:24px 16px;margin:auto}h1{color:white}a{color:#64c5eb}.sub{color:#a6b1c8}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:8px;border-bottom:1px solid #263654}th{color:#a6b1c8}</style></head><body><main class='wrap'><h1>QQ音乐指数 · 每日快照</h1><p class='sub'>"+desc+"</p><p>23:55终批采集，23:58读取，次日00:10补核。曲目时间为平台报告时间，不等于23:58实时观测。仅列平台有指数且本地曲目目录一致的记录，未公布指标显示「—」。</p><div class='scroll'><table><thead><tr><th>曲目</th><th>指数</th><th>全站排名</th><th>昨日指数</th><th>当前收听</th><th>平台时间</th><th>旧档案曲名归并收听峰值</th><th>历史成绩</th></tr></thead><tbody>"+("".join(body) or "<tr><td colspan='8'>暂无已核数据</td></tr>")+"</tbody></table></div><p class='sub'>指数为单一平台指标，不等于播放量或全网热度。旧档案峰值按曲名归并，非该版本实测峰值；缺少可靠记录留空。历史JSONL保留旧记录；缺少来源指纹的旧记录尚未按终批核验，不宜直接作逐日统计。<a href='/dashboard/'>返回数据大屏</a></p></main></body></html>").encode("utf8")
def read_existing(root,rel):p=root/rel;return p.read_bytes() if p.exists() else b""
def make(root,base,priv,day,now,stage):
    if not base.is_dir():raise ValueError("source_dir_missing")
    cat_doc=json.loads((root/"data/platform_catalog.json").read_text("utf-8-sig"))
    cat={str(x["platform_song_id"]):x["title"] for x in cat_doc["rows"] if x["platform"]=="qqmusic"}
    old={k:read_existing(root,k) for k in PATHS}
    rows=json.loads(old[PATHS[0]] or b"[]"); history=old[PATHS[1]]
    state=dict(schema="qq_terminal_snapshot/1",expected_data_day=str(day),processed_at=now.isoformat(timespec="seconds"),stage=stage,status="incomplete",reason="terminal_table_not_found")
    source=latest_source(base,day)
    if source:
        try:
            observed,n,digest=rows_from(source,day,cat,now,stage)
            private_record=dict(data_day=str(day),source_file=source.name,source_sha256=digest,source_rows=n,observations=observed)
            p=priv/(str(day)+"_"+digest+".json")
            if not p.exists():atomic(p,jbytes(private_record))
            else:
                previous=json.loads(p.read_bytes());assert previous["source_sha256"]==digest and previous["source_rows"]==n
            matched=[r for r in observed if r["identity_status"]=="catalog_match"]
            # The same MID repeated in a terminal sheet stays in private evidence; hold ambiguous duplicates.
            counts={r["mid"]:sum(x["mid"]==r["mid"] for x in matched) for r in matched}
            good=[r for r in matched if counts[r["mid"]]==1]
            state.update(source_file=source.name,source_sha256=digest,source_written_at=dt.datetime.fromtimestamp(source.stat().st_mtime).isoformat(timespec="seconds"),source_rows=n,observed_rows=len(observed),eligible_rows=len(good),held_rows=len(observed)-len(good))
            if good:
                if rows and rows[0].get("source_sha256") and rows[0].get("date","")>str(day):raise ValueError("repair_older_than_current")
                same=rows and all(r.get("source_sha256")==digest for r in rows) and str(day)==rows[0].get("date")
                if not same:
                    peaks={(x.get("song"),x.get("mid")):(x.get("listeners_peak"),x.get("listeners_peak_day")) for x in rows if x.get("listeners_peak") is not None}
                    for x in good:
                        pk=peaks.get((x["song"],x["mid"]))
                        if pk:x["listeners_peak"],x["listeners_peak_day"]=pk
                    rows=sorted(good,key=lambda r:-(r["index"]));history=append_history(history,good)
                state.update(status="ok",reason=None,published_data_day=str(day),legacy_unverified_day_rows=sum(x.get("date")==str(day) and not x.get("source_sha256") for x in (json.loads(line) for line in history.splitlines() if line.strip())))
            else:state["reason"]="no_verified_index_rows"
        except (ValueError,KeyError,AssertionError,OSError,IndexError,BadZipFile,InvalidFileException) as exc:
            state["reason"]="source_read_failed:"+type(exc).__name__
    if state["status"]!="ok" and rows:state["last_good_data_day"]=rows[0].get("date") if rows[0].get("source_sha256") else None
    # Raw source and each run record are private, even on failure or duplicate.
    atomic(priv/(now.strftime("%Y%m%d_%H%M%S")+"_"+stage.replace(":","")+"_"+uuid.uuid4().hex[:8]+".json"),jbytes(state))
    new={PATHS[0]:jbytes(rows) if state["status"]=="ok" and (not old[PATHS[0]] or json.loads(old[PATHS[0]])!=rows) else old[PATHS[0]],PATHS[1]:history,PATHS[2]:jbytes(state),PATHS[3]:render(rows,state)}
    return old,new,state
def replace_transaction(root,priv,old,new):
    changed=[p for p in PATHS if old[p]!=new[p]]
    if any(read_existing(root,k)!=old[k] for k in PATHS):raise RuntimeError("concurrent_output_change")
    backup=priv/("backup_"+uuid.uuid4().hex);backup.mkdir()
    for i,k in enumerate(changed):
        if (root/k).exists():atomic(backup/f"{i}.bak",old[k])
    atomic(backup/"manifest.json",jbytes([dict(path=k,exists=(root/k).exists(),sha=sha(old[k])) for k in changed]))
    done=[]
    try:
        for k in changed:atomic(root/k,new[k]);done.append(k)
        if any(read_existing(root,k)!=new[k] for k in changed):raise RuntimeError("output_hash")
    except Exception:
        for k in reversed(done):
            i=changed.index(k)
            if (backup/f"{i}.bak").exists():atomic(root/k,old[k])
            else:(root/k).unlink()
        raise
    return changed
def git(root,*args):
    p=subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True,encoding="utf8",errors="replace")
    return p.stdout.strip()
def safe_git_preflight(root):
    if git(root,"diff","--cached","--name-only"):raise RuntimeError("staged_work_present")
    if git(root,"status","--porcelain","--",*PATHS):raise RuntimeError("snapshot_targets_modified")
    head=git(root,"rev-parse","HEAD")
    if head!=git(root,"rev-parse","origin/main"):raise RuntimeError("git_not_synchronized")
def dashboard_busy():
    # Known scheduled daemon is idle except during its own generation/collection windows.
    # Refuse while its latest actual log does not say it is waiting, or a separate rebuild exists.
    if os.name!="nt":return False
    command="[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | Where-Object {$_.Name -match 'python' -and $_.CommandLine -match 'QQ音乐大屏生成器|collect_platform_metrics|daily_platform_metrics'} | Select-Object Name,CommandLine | ConvertTo-Json -Compress"
    proc=subprocess.run(["powershell","-NoProfile","-Command",command],capture_output=True,encoding="utf8",errors="replace")
    if proc.returncode:return True
    try:
        entries=json.loads(proc.stdout or "[]");entries=[entries] if isinstance(entries,dict) else entries
    except ValueError:return True
    # Exclude unrelated PowerShell; executable name check already applied above.
    if len(entries)>1:return True
    if any("--rebuild" in str(x.get("CommandLine","")) or "collect_platform_metrics" in str(x.get("CommandLine","")) or "daily_platform_metrics" in str(x.get("CommandLine","")) for x in entries):return True
    if entries:
        try:
            log=Path(r"E:\wx\qqmusic_dp_edge.log")
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-128*1024))
                tail=f.read().decode("utf8","replace").splitlines()
            waits=[(i,line) for i,line in enumerate(tail) if "等待中... 下次" in line]
            if not waits:return True
            i,line=waits[-1]
            if any(">>> 开始执行" in x or "QQ音乐双模式定时监测" in x for x in tail[i+1:]):return True
            match=re.search(r"下次[^:]*: (\d{2}-\d{2} \d{2}:\d{2})",line)
            if not match:return True
            current=dt.datetime.now(); target=dt.datetime.strptime(str(current.year)+"-"+match.group(1),"%Y-%m-%d %H:%M")
            if current>target:return True
        except (OSError,IndexError):return True
    return False
def main():
    p=argparse.ArgumentParser();p.add_argument("--stage",choices=["2358","0010","repair"],required=True);p.add_argument("--day",type=dt.date.fromisoformat);p.add_argument("--root",type=Path,default=ROOT);p.add_argument("--source",type=Path,default=SOURCE);p.add_argument("--private",type=Path,default=PRIVATE);p.add_argument("--publish",action="store_true");p.add_argument("--fixture-now",type=dt.datetime.fromisoformat)
    a=p.parse_args();now=a.fixture_now or dt.datetime.now()
    if a.publish and a.fixture_now:raise ValueError("fixture cannot publish")
    day=a.day or (now.date()-dt.timedelta(days=1) if a.stage=="0010" else now.date())
    if a.stage=="repair" and not a.day:raise ValueError("explicit repair day required")
    if a.stage!="repair" and a.day:raise ValueError("scheduled day cannot be overridden")
    if a.stage=="2358" and now.time()<dt.time(1):day-=dt.timedelta(days=1)
    with lock(a.private):
        old,new,state=make(a.root,a.source,a.private,day,now,a.stage)
        print(json.dumps(state,ensure_ascii=False),flush=True)
        if a.publish:
            # In the evening first capture is private until the 23:55 dashboard rebuild has finished.
            if a.stage=="2358":
                print("23:58 actual observation retained privately; 00:10 reconciles and publishes.",flush=True)
                return 0 if state["status"]=="ok" else 2
            # Catch-up may overlap a dashboard build. Defer publication until it is idle.
            for attempt in range(24):
                try:
                    safe_git_preflight(a.root)
                    if dashboard_busy():raise RuntimeError("dashboard_writer_active")
                    break
                except RuntimeError:
                    if attempt==23:raise
                    time.sleep(10)
            # Recompute from current HEAD/copy, preserving the immutable source and local event.
            if any(read_existing(a.root,k)!=old[k] for k in PATHS):raise RuntimeError("outputs_changed_while_waiting")
        changed=replace_transaction(a.root,a.private,old,new)
        if a.publish and changed:
            # only explicit reviewed paths, never stage other dirty work.
            if git(a.root,"diff","--cached","--name-only"):raise RuntimeError("concurrent_staging")
            for k in changed:git(a.root,"ls-files","--error-unmatch","--",k)
            git(a.root,"commit","--only","-m","data: verified QQ terminal index snapshot","--",*changed)
            git(a.root,"push","origin","main")
        return 0 if state["status"]=="ok" else 2
if __name__=="__main__":raise SystemExit(main())
