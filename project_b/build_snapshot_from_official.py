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
    # Same exclusive name as legacy writers. Windows closes even on process death.
    temporary=getattr(os,"O_TEMPORARY",0)
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|temporary)
    try:
        os.write(fd,str(os.getpid()).encode());yield
    finally:
        os.close(fd)
        if not temporary:p.unlink()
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
def make(root,base,priv,day,now,stage,*,record=True,capture=False):
    if not base.is_dir():raise ValueError("source_dir_missing")
    catalog_error=None
    try:
        cat={}
        for x in json.loads((root/"data/platform_catalog.json").read_text("utf-8-sig"))["rows"]:
            if x["platform"]!="qqmusic":continue
            mid,title=str(x["platform_song_id"]),x["title"]
            if not mid or not isinstance(title,str) or not title.strip() or cat.setdefault(mid,title)!=title:
                raise ValueError("ambiguous_catalog")
        if not cat:raise ValueError("empty_catalog")
    except (OSError,ValueError,KeyError,TypeError,RecursionError) as exc:
        cat={}
        catalog_error="catalog_unavailable:"+type(exc).__name__
    old={k:(b"" if capture else read_existing(root,k)) for k in PATHS}
    rows=json.loads(old[PATHS[0]] or b"[]"); history=old[PATHS[1]]
    state=dict(schema="qq_terminal_snapshot/1",expected_data_day=str(day),processed_at=now.isoformat(timespec="seconds"),stage=stage,status="incomplete",reason="terminal_table_not_found")
    source=latest_source(base,day)
    if source:
        try:
            observed,n,digest=rows_from(source,day,cat,now,stage)
            if catalog_error:
                state["identity_pending"]=True
            private_record=dict(data_day=str(day),source_file=source.name,source_sha256=digest,source_rows=n,observations=observed)
            p=priv/(str(day)+"_"+digest+".json")
            if not p.exists() and record:atomic(p,jbytes(private_record))
            else:
                previous=json.loads(p.read_bytes())
                if previous["source_sha256"]!=digest or previous["source_rows"]!=n:raise ValueError("capture_metadata")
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
            else:state["reason"]=catalog_error or "no_verified_index_rows"
        except (ValueError,KeyError,AssertionError,OSError,IndexError,BadZipFile,InvalidFileException) as exc:
            state["reason"]="source_read_failed:"+type(exc).__name__
    if state["status"]!="ok" and rows:state["last_good_data_day"]=rows[0].get("date") if rows[0].get("source_sha256") else None
    # Raw source and each run record are private, even on failure or duplicate.
    if record:atomic(priv/(now.strftime("%Y%m%d_%H%M%S")+"_"+stage.replace(":","")+"_"+uuid.uuid4().hex[:8]+".json"),jbytes(state))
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
        for k in changed:
            if read_existing(root,k)!=old[k]:raise RuntimeError("concurrent_output_change")
            atomic(root/k,new[k]);done.append(k)
        if any(read_existing(root,k)!=new[k] for k in changed):raise RuntimeError("output_hash")
    except Exception:
        for k in reversed(done):
            if read_existing(root,k)!=new[k]:continue
            i=changed.index(k)
            if (backup/f"{i}.bak").exists():atomic(root/k,old[k])
            else:(root/k).unlink()
        raise
    return changed
def git(root,*args):
    p=subprocess.run(["git","-C",str(root),*args],check=True,timeout=45,capture_output=True,encoding="utf8",errors="replace")
    return p.stdout.strip()
def waiting_now(line,current):
    started=dt.datetime.strptime(line[:19],"%Y-%m-%d %H:%M:%S")
    match=re.search(r"下次[^:]*: (\d{2}-\d{2} \d{2}:\d{2})",line)
    if not match:return False
    year=started.year+int(started.month==12 and match[1].startswith('01-'))
    target=dt.datetime.strptime(str(year)+"-"+match[1],"%Y-%m-%d %H:%M")
    return started<=current<target and target-started<=dt.timedelta(hours=12)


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
            if not waiting_now(line,dt.datetime.now()):return True
        except (ValueError,OSError,IndexError):return True
    return False

def queue_dir(priv):
    return priv/"publish_pending_v1"


def source_check(base, job):
    day=dt.date.fromisoformat(job["day"])
    src=latest_source(base,day)
    if (not src or src.name!=job['file'] or sha(src.read_bytes())!=job['digest']
            or src.stat().st_mtime_ns!=job['mtime_ns']):
        raise RuntimeError('source_changed_or_missing')
    return day


def ticket(priv,base,state):
    day=state["expected_data_day"]
    digest=state["source_sha256"]
    key=day+"_"+digest
    rec=priv/(key+".json")
    src=base/state["source_file"]
    job=dict(day=day,digest=digest,file=src.name,mtime_ns=src.stat().st_mtime_ns,
             capture=sha(rec.read_bytes()),processed=state["processed_at"],stage=state["stage"])
    q=queue_dir(priv)/key/"request.json"
    if not q.exists():
        atomic(q,jbytes(job))
    return q


def check_history(old,day,job):
    hist=[json.loads(x) for x in old[PATHS[1]].splitlines() if x.strip()]
    ids={}
    for row in hist:
        oid=row.get("observation_id")
        if not oid:
            continue
        if oid in ids or oid!=f"{row['date']}:{row['source_sha256']}:{row['source_row']}":
            raise RuntimeError("history_identity")
        ids[oid]=row
    live=json.loads(old[PATHS[0]])
    last=json.loads(old[PATHS[2]]).get("published_data_day")
    if last and dt.date.fromisoformat(last)>day:
        raise RuntimeError("newer_snapshot")
    for row in live+list(ids.values()):
        d=dt.date.fromisoformat(row['date'])
        if d>day:
            raise RuntimeError("newer_snapshot")
        if d==day and row.get("source_sha256")!=job["digest"]:
            raise RuntimeError("same_day_conflict")
    return ids


def raw_fields(row):
    return {k:v for k,v in row.items() if k not in ("processed_at","stage","identity_status")}


def verify_raw(base,priv,job):
    day=source_check(base,job)
    data=(priv/(job["day"]+"_"+job["digest"]+".json")).read_bytes()
    cap=json.loads(data)
    rows,n,digest=rows_from(base/job["file"],day,{},dt.datetime.fromisoformat(job["processed"]),job["stage"])
    if (sha(data)!=job["capture"] or digest!=job["digest"] or cap["source_file"]!=job["file"]
        or cap["source_sha256"]!=digest or cap["data_day"]!=job["day"] or n!=cap["source_rows"]
        or [raw_fields(x) for x in rows]!=[raw_fields(x) for x in cap["observations"]]):
        raise RuntimeError("raw_capture_mismatch")
    return cap


def newer_proof(root,base,priv,q,head,old,job):
    # Require our own later receipt and intact public bytes, not just a later date.
    status=json.loads(old[PATHS[2]])
    day=dt.date.fromisoformat(status["published_data_day"])
    digest=status["source_sha256"]
    folder=queue_dir(priv)/(str(day)+"_"+digest)
    later=json.loads((folder/"request.json").read_bytes())
    tip=json.loads((folder/"done.json").read_bytes())["head"]
    if day<=dt.date.fromisoformat(job["day"]) or later["day"]!=str(day) or later["digest"]!=digest:
        raise RuntimeError("receipt_identity")
    git(root,"merge-base","--is-ancestor",tip,head)
    verify_raw(base,priv,later)
    ids=check_history(old,day,later)
    rows=json.loads(old[PATHS[0]])
    if (status["status"]!="ok" or not rows or len(rows)!=status["eligible_rows"]
        or status["held_rows"] or len(rows)!=status["observed_rows"]
        or len({r["observation_id"] for r in rows})!=len(rows)
        or any(r["date"]!=str(day) or ids[r["observation_id"]]!=r for r in rows)
        or any(sp_blob(root,tip,k).replace(b"\r\n",b"\n")!=old[k].replace(b"\r\n",b"\n") for k in PATHS)
        or render(rows,status).replace(b"\r\n",b"\n")!=old[PATHS[3]].replace(b"\r\n",b"\n")):
        raise RuntimeError("later_incomplete")
    # Never certify or backfill the older day. Preserve it for manual disposition.
    atomic(q.parent/"manual_review.json",jbytes(dict(reason="later_verified",later_day=str(day),
           later_commit=tip,checked_head=head,old_request_sha=sha(q.read_bytes()),at=dt.datetime.now().isoformat())))
    return None


def deliver(root,base,priv,q):
    from publish_guard import ensure_remote_main,push_checked
    job=json.loads(q.read_bytes())
    day=source_check(base,job)
    if q.parent.name!=str(day)+"_"+job['digest']:
        raise RuntimeError("ticket_key")
    rec=priv/(q.parent.name+".json")
    if sha(rec.read_bytes())!=job["capture"]:
        raise RuntimeError("capture_changed")
    if git(root,'symbolic-ref','HEAD')!='refs/heads/main':
        raise RuntimeError('wrong_branch')
    if git(root,'diff','--cached','--name-only'):
        raise RuntimeError('staged_work_present')
    dirty=git(root,'status','--porcelain','--',*PATHS,'data/platform_catalog.json')
    if dirty:
        names=[k for k in (*PATHS,'data/platform_catalog.json') if k in dirty]
        raise RuntimeError("snapshot_targets_modified:"+",".join(names))
    for name in PATHS:
        p=root/name
        if p.resolve()!=p.absolute() or p.stat().st_nlink!=1:
            raise RuntimeError('unsafe_target')
        git(root,'ls-files','--error-unmatch','--',name)
    head=git(root,'rev-parse','HEAD')
    for name in (*PATHS,'data/platform_catalog.json'):
        if sp_blob(root,head,name).replace(b'\r\n',b'\n')!=read_existing(root,name).replace(b'\r\n',b'\n'):
            raise RuntimeError('snapshot_targets_modified:'+name)
    capture=verify_raw(base,priv,job)
    journal=q.parent/'commit.json'
    if journal.exists():
        info=json.loads(journal.read_bytes())
        if head!=info['head'] or any(sha((root/k).read_bytes())!=info['hashes'][k] for k in PATHS):
            raise RuntimeError('unconfirmed_local_commit')
        remote=ensure_remote_main(root,{head,info['parent']})
        if remote!=head:
            push_checked(root,remote,head,PATHS)
        return head
    ensure_remote_main(root,{head})
    if dashboard_busy():
        raise RuntimeError('dashboard_writer_active')
    catalog=root/'data/platform_catalog.json'
    pinned=catalog.read_bytes()
    if pinned.replace(b'\r\n',b'\n')!=sp_blob(root,head,'data/platform_catalog.json').replace(b'\r\n',b'\n'):
        raise RuntimeError("catalog_changed")
    old,new,state=make(root,base,priv,day,dt.datetime.fromisoformat(job['processed']),job['stage'],record=False)
    if catalog.read_bytes()!=pinned:
        raise RuntimeError("catalog_changed")
    if (json.loads(old[PATHS[2]]).get("published_data_day") or "")>str(day):
        return newer_proof(root,base,priv,q,head,old,job)
    if state.get('status')!='ok'  or state['source_sha256']!=job['digest']:
        raise RuntimeError('source_recheck_failed')
    ids=check_history(old,day,job)

    if capture['data_day']!=str(day) or capture['source_sha256']!=job['digest']:
        raise RuntimeError("capture_identity")
    current=json.loads(new[PATHS[0]])
    observed={r['observation_id']:r for r in capture['observations']}
    if len(observed)!=len(capture['observations']) or len(observed)!=state['observed_rows']:
        raise RuntimeError('capture_count')
    def stable(x):
        return {k:v for k,v in x.items() if k not in ('stage','processed_at','listeners_peak','listeners_peak_day')}
    if not current or len(current)!=state['eligible_rows']:
        raise RuntimeError('eligible_count')
    existing=0
    for r in current:
        oid=r['observation_id']
        expected=observed[oid].copy()
        if expected["identity_status"]=="catalog_unknown" and r["identity_status"]=="catalog_match":
            expected["identity_status"]="catalog_match"
        if r['date']!=str(day) or stable(r)!=stable(expected):
            raise RuntimeError('observation_mismatch')
        if oid in ids:
            if stable(ids[oid])!=stable(r):
                raise RuntimeError('history_conflict')
            existing+=1
    if len({r['observation_id'] for r in current})!=len(current):
        raise RuntimeError("duplicate_current")
    if existing:
        status=json.loads(old[PATHS[2]])
        if (existing!=len(current) or json.loads(old[PATHS[0]])!=current or
                status.get('status')!='ok' or status.get('source_sha256')!=job['digest'] or
                status.get('published_data_day')!=str(day)):
            raise RuntimeError('partial_history')
        if render(current,status).replace(b'\r\n',b'\n')!=old[PATHS[3]].replace(b'\r\n',b'\n'):
            raise RuntimeError('existing_page_drift')
        return head
    if not new[PATHS[1]].startswith(old[PATHS[1]]) or new[PATHS[1]]==old[PATHS[1]]:
        raise RuntimeError('history_not_appended')
    check_history(new,day,job)
    source_check(base,job)
    ensure_remote_main(root,{head})
    if git(root,'rev-parse','HEAD')!=head or git(root,'diff','--cached','--name-only'):
        raise RuntimeError('concurrent_git')
    if catalog.read_bytes()!=pinned:raise RuntimeError("catalog_changed")
    changed=replace_transaction(root,priv,old,new)
    if any(read_existing(root,k)!=new[k] for k in PATHS):
        raise RuntimeError('concurrent_output_change')
    git(root,'commit','--only','-m','data: verified QQ terminal index snapshot '+str(day),'--',*changed)
    tip=git(root,'rev-parse','HEAD')
    if git(root,'rev-parse','HEAD^')!=head or git(root,'status','--porcelain','--',*PATHS):
        raise RuntimeError('unexpected_commit')
    for k in PATHS:
        blob=sp_blob(root,tip,k)
        if blob.replace(b'\r\n',b'\n')!=new[k].replace(b'\r\n',b'\n'):
            raise RuntimeError('commit_bytes')
    atomic(journal,jbytes(dict(parent=head,head=tip,hashes={k:sha(new[k]) for k in PATHS})))
    push_checked(root,head,tip,PATHS)
    return tip


def sp_blob(root,tip,name):
    return subprocess.check_output(['git','-C',str(root),'show',tip+':'+name],timeout=30)


def retry(root,base,priv):
    from publish_lock import publish_lock,PublishLockBusy
    tasks=sorted(q for q in queue_dir(priv).glob('*/request.json') if not (q.parent/'done.json').exists() and not (q.parent/'manual_review.json').exists())
    if not tasks:
        return 0
    def event(q,reason):
        atomic(q.parent/('attempt_'+uuid.uuid4().hex+'.json'),jbytes(dict(at=dt.datetime.now().isoformat(),reason=reason)))
        print('QQ pending',q.parent.name,reason,flush=True)
    rc=0
    try:
        with publish_lock('qq-terminal',wait=0):
            for q in tasks:
                if (q.parent/'done.json').exists() or (q.parent/'manual_review.json').exists():
                    continue
                try:
                    tip=deliver(root,base,priv,q)
                    if tip is None:
                        print("QQ manual review",q.parent.name,flush=True)
                        rc=75
                        continue
                    atomic(q.parent/'done.json' ,jbytes(dict(head=tip,at=dt.datetime.now().isoformat())))
                    print('QQ verified',tip,flush=True)
                except Exception as e:
                    event(q,str(e)[:180] if type(e)==RuntimeError else type(e).__name__)
                    rc=75
    except PublishLockBusy:
        for q in tasks:event(q,'publish_lock_busy')
        return 75
    return rc

def main():
    p=argparse.ArgumentParser();p.add_argument("--stage",choices=["2358","0010","repair","retry"],required=True);p.add_argument("--day",type=dt.date.fromisoformat);p.add_argument("--root",type=Path,default=ROOT);p.add_argument("--source",type=Path,default=SOURCE);p.add_argument("--private",type=Path,default=PRIVATE);p.add_argument("--publish",action="store_true");p.add_argument("--fixture-now",type=dt.datetime.fromisoformat)
    a=p.parse_args();now=a.fixture_now or dt.datetime.now()
    if a.publish and a.fixture_now:raise ValueError("fixture cannot publish")
    day=a.day or (now.date()-dt.timedelta(days=1) if a.stage=="0010" else now.date())
    if a.stage=="repair" and not a.day:raise ValueError("explicit repair day required")
    if a.stage!="repair" and a.day:raise ValueError("scheduled day cannot be overridden")
    if a.stage=="2358" and now.time()<dt.time(1):day-=dt.timedelta(days=1)
    if a.stage=="retry":
        if not a.publish or a.day:raise ValueError("retry requires --publish without day")
        return retry(a.root,a.source,a.private)
    with lock(a.private):
        old,new,state=make(a.root,a.source,a.private,day,now,a.stage,capture=(a.publish or a.stage=="2358"))
        print(json.dumps(state,ensure_ascii=False),flush=True)
        if a.stage=="2358":
            print("23:58 observation retained privately",flush=True)
            return 0 if state["status"]=="ok" else 2
        if not a.publish:
            if a.root.resolve() in (ROOT.resolve(),Path(r"D:\wx409.github.io").resolve()):
                raise RuntimeError("offline rendering requires separate --root")
            replace_transaction(a.root,a.private,old,new)
            return 0 if state["status"]=="ok" else 2
        if state["status"]!="ok" and not (state.get("identity_pending") and state.get("observed_rows")):return 2
        ticket(a.private,a.source,state)
    return retry(a.root,a.source,a.private)
if __name__=="__main__":raise SystemExit(main())
