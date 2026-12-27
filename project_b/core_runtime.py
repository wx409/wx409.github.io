"""Windows core pipeline. Private append-only timings, bounded children, no shell."""
import datetime, hashlib, json, msvcrt, os, subprocess, time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMP = ROOT/'temp'
RUN = os.environ.setdefault('WX_CORE_RUN', datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
DEADLINE = float(os.environ.setdefault('WX_CORE_END',str(time.time()+95*60)))

def event(name, state, start, code=None):
    TEMP.mkdir(exist_ok=True)
    with (TEMP/'core_timings.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(run=RUN, pid=os.getpid(), stage=name, state=state,
            timestamp=datetime.datetime.now().astimezone().isoformat(),
            seconds=round(time.monotonic()-start,3), code=code)), file=f)

@contextmanager
def single(name):
    TEMP.mkdir(exist_ok=True)
    with (TEMP/(name+'.lock')).open('a+b') as f:
        f.seek(0)
        start = time.monotonic()
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            event(name,'busy',start)
            raise SystemExit(75)
        event(name,'start',start)
        try:
            yield
        except BaseException as e:
            event(name,'failed',start,getattr(e,'code',1))
            raise
        else:
            event(name,'ok',start)

def timed(cmd, **kw):
    name = next((Path(str(x)).name for x in cmd if str(x).endswith('.py')),str(cmd[0]))
    start = time.monotonic()
    budget = min(DEADLINE-time.time(),kw.pop('timeout',4500 if name=='deploy_all.py' else 900))
    event(name,'start',start)
    try:
        if budget <= 0:
            raise subprocess.TimeoutExpired(cmd,0)
        if kw.pop('capture_output',False):
            kw.update(stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        check = kw.pop('check',False)
        with subprocess.Popen(cmd,**kw) as p:
            try:
                out,err=p.communicate(timeout=budget)
            except subprocess.TimeoutExpired:
                # Only the child tree created above. Never target an image name.
                if p.poll() is None:
                    subprocess.run(['taskkill.exe','/PID',str(p.pid),'/T','/F'],
                                   capture_output=True,timeout=10,check=True)
                raise
            result=subprocess.CompletedProcess(cmd,p.returncode,out,err)
        if check:
            result.check_returncode()
    except subprocess.TimeoutExpired:
        event(name,'timeout',start)
        raise
    except BaseException:
        event(name,'error',start)
        raise
    event(name,'ok' if result.returncode==0 else 'failed',start,result.returncode)
    return result

# Files owned by separate collectors. Preserve their working copies and
# exclude them from core commits even if they change during the build.
COLLECTOR_OUTPUTS = frozenset("""
dashboard/analysis-v2.html
dashboard/dashboard_data.json
dashboard/index.html
dashboard/index-snapshot.html
dashboard/monthly.html
data/asset_streams.json
data/bili_candidates.json
data/bili_daily.json
data/bili_danmaku.json
data/bili_danmaku_dense.json
data/xhs_watch.json
data/notifications.json
data/holiday_calendar.json
data/bili_fetch_status.json
data/coverage_index.json
data/danmaku_timeline.json
data/pending_releases.json
data/song_intake_log.json
data/today.json
data/today_history.json
data/trend_alerts.json
data/voices.json
today.html
data/vocal_measurements.json
data/index_backfill.json
data/index_freshness.json
data/bili_fill_report.json
data/listener_hourly.jsonl
data/listener_hourly_report.json
data/listener_hourly_report.md
""".split())

def tracking_only(rel):
    # Accept only the exact existing analytics injection, not arbitrary HTML modifications.
    # These are tracked by Git; untracked files and edits to source code still fail closed.
    if not rel.endswith(".html"):
        return False
    try:
        site = json.loads((ROOT/"data/analytics.json").read_text(encoding="utf8")).get("site","").strip()
        import re
        if not site or not re.fullmatch(r"[A-Za-z0-9_-]+",site):
            return False
        old = timed(["git","show","HEAD:"+rel],cwd=ROOT,capture_output=True,check=True).stdout.decode("utf8").replace("\r\n","\n")
        new = (ROOT/rel).read_text(encoding="utf8")
        if "assets/analytics.js" in old or "</body>" not in old:
            return False
        snippet = '<script>window.__ANALYTICS__={site:"%s"};</script>\n<script src="/assets/analytics.js" defer></script>\n' % site
        return new == old.replace("</body>",snippet+"</body>",1)
    except Exception:
        return False

_PREWIP_CACHE = None

def reviewed_preexisting_wip(rel):
    """Exact-byte approval for generated WIP that existed before a CORE rerun.

    The policy is read from the committed HEAD blob, never from the worktree.
    Any byte change to the file fails closed and requires fresh review.
    """
    global _PREWIP_CACHE
    if _PREWIP_CACHE is None:
        entries = {}
        try:
            raw = timed(["git","show","HEAD:project_b/prewip_reviewed.json"], cwd=ROOT,
                        capture_output=True, check=True).stdout
            doc = json.loads(raw.decode("utf8"))
            if isinstance(doc, dict) and doc.get("schema") == "wx409-preexisting-generated-wip/v1":
                for e in doc.get("entries", []):
                    p = e.get("path")
                    if not isinstance(p, str):
                        continue
                    if e.get("match") == "raw":
                        h = e.get("raw_sha256")
                        if isinstance(h, str) and len(h) == 64:
                            entries[p] = {"match": "raw", "sha": h}
                    else:
                        h = e.get("lf_sha256")
                        if isinstance(h, str) and len(h) == 64:
                            entries[p] = {"match": "lf", "sha": h}
        except Exception:
            entries = {}
        _PREWIP_CACHE = entries
    entry = _PREWIP_CACHE.get(rel)
    if not entry:
        return False
    p = ROOT / rel
    try:
        if not p.is_file():
            return False
        raw_bytes = p.read_bytes()
        if entry.get("match") == "raw":
            return hashlib.sha256(raw_bytes).hexdigest() == entry["sha"]
        b = raw_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        return hashlib.sha256(b).hexdigest() == entry["sha"]
    except Exception:
        return False

def require_clean():
    status=timed(['git','--no-optional-locks','status','--porcelain','-z','--untracked-files=all'],
                 cwd=ROOT,capture_output=True,check=True)
    from cycle_boundary import IMMUTABLE
    for row in status.stdout.decode('utf8').strip('\0').split('\0'):
        if row and row[3:] in IMMUTABLE:
            raise SystemExit("Owner path dirty; preserve existing bytes: "+row[3:])
        if row and (not row.startswith(' M ') or (row[3:] not in COLLECTOR_OUTPUTS and not tracking_only(row[3:]) and not reviewed_preexisting_wip(row[3:]))):
            raise SystemExit('Unreviewed work present. Automatic publication blocked: '+row[3:])

def stage_args():
    from publish_guard import core_allowlist
    allowed = core_allowlist(ROOT) - COLLECTOR_OUTPUTS
    raw = timed(["git","diff","--name-only","--no-renames","-z"],cwd=ROOT,capture_output=True,check=True).stdout
    names = set(raw.decode("utf8").split(chr(0))) - {""} - COLLECTOR_OUTPUTS
    from cycle_boundary import validate
    validate(ROOT, names)
    if "tavern/songs_compact.json" in names:
        from operational_raw import require_current_projection
        require_current_projection("compact", ROOT)
    if names - allowed:
        raise SystemExit("Unreviewed generated paths: "+str(sorted(names-allowed)))
    return ["add","-u","--"] + [":(literal)"+p for p in sorted(names)] + [":(exclude,literal)"+p for p in sorted(COLLECTOR_OUTPUTS)] if names else []
