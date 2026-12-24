"""Windows core pipeline. Private append-only timings, bounded children, no shell."""
import datetime, json, msvcrt, os, subprocess, time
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
dashboard/monthly.html
data/asset_streams.json
data/bili_candidates.json
data/bili_daily.json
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
""".split())

def require_clean():
    status=timed(['git','--no-optional-locks','status','--porcelain','-z','--untracked-files=all'],
                 cwd=ROOT,capture_output=True,check=True)
    for row in status.stdout.decode('utf8').strip('\0').split('\0'):
        if row and (not row.startswith(' M ') or row[3:] not in COLLECTOR_OUTPUTS):
            raise SystemExit('Unreviewed work present. Automatic publication blocked.')

def stage_args():
    return ["add","-u","--","."] + [":(exclude,literal)"+p for p in sorted(COLLECTOR_OUTPUTS)]
