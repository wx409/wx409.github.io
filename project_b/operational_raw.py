"""Private authoritative source + current public presentation contract.
No collector is run here. No fallback from private operational reads to public files.
"""
from pathlib import Path
import copy,json,hashlib,os,tempfile
from public_song_display import read_review,require
ROOT=Path(__file__).resolve().parents[1]
PUBLIC_PATHS={
 'dashboard':'dashboard/dashboard_data.json',
 'catalog_scan':'data/catalog_index_scan.json',
 'platform_catalog':'data/platform_catalog.json',
 'qq_catalog':'data/qq_singer_songs.json',
 'playable':'data/song_playable.json',
 'compact':'tavern/songs_compact.json',
}
RAW_NAMES={k:Path(v).name for k,v in PUBLIC_PATHS.items()}
def sha(b):return hashlib.sha256(b).hexdigest()
def raw_path(kind,root=ROOT,store=None):
 require(kind in RAW_NAMES,'unknown operational source')
 configured=Path(store or os.environ.get('WX409_OPERATIONAL_RAW_ROOT',str(Path.home()/'.wx409_private/operational_raw_v1')))
 require(not configured.is_symlink(),'unsafe private raw root')
 p=configured.resolve()
 require(not p.is_relative_to(root.resolve()),'operational raw must remain outside public repository')
 q=p/RAW_NAMES[kind];require(q.is_file() and not q.is_symlink() and q.resolve()==q and q.stat().st_nlink==1,'private operational source missing or unsafe')
 return q
def read_raw(kind,root=ROOT,store=None):return json.loads(raw_path(kind,root,store).read_text('utf-8-sig'))
def _match(mid,name,keys):
 if mid not in keys:return False
 require(name==keys[mid],'review identity drift; manual check required')
 return True
def _list(rows,keys,id_func,name_func):
 out=[];seen=set()
 for r in rows:
  mid=id_func(r)
  if _match(mid,name_func(r),keys):
   require(mid not in seen,'duplicate reviewed identity; manual check required');seen.add(mid)
  else:out.append(copy.deepcopy(r))
 return out
def _uid(r):
 u=str(r.get('uid',''));return u[2:] if u.startswith('L:') else ''
def _mid(r):return str(r.get('mid',''))
def _name(r):return r.get('name')
def _platform(r):return str(r.get('platform_song_id','')) if r.get('platform')=='qqmusic' else ''
def audit_projection(obj,keys):
 s=json.dumps(obj,ensure_ascii=False)
 require(not any(mid in s or name in s for mid,name in keys.items()),'public projection contains unreviewed identity relation; manual check required')
def project(kind,raw,keys,dashboard=None):
 require(kind in PUBLIC_PATHS and isinstance(raw,dict),'invalid operational source')
 out=copy.deepcopy(raw)
 if kind=='dashboard':
  out['song_index']=_list(raw['song_index'],keys,_uid,_name)
  if out.get("tour_song_effects"):
   from setlist_effect_revision_guard import mask_dashboard
   out=mask_dashboard(out,ROOT)
 elif kind=='catalog_scan':
  rows=raw['rows'];require(isinstance(rows,dict),'invalid scan rows')
  out['rows']={k:copy.deepcopy(v) for k,v in rows.items() if not _match(str(k),v.get('name'),keys)}
  for f in ('outside_snapshot','outside_known_list'):
   out[f]=_list(raw[f],keys,_mid,_name)
  # The scan cursor is operational state. If it points at a private record, it has no presentation value.
  if str(raw.get('cursor','')) in keys:out['cursor']=None
 elif kind=='platform_catalog':
  out['rows']=_list(raw['rows'],keys,_platform,lambda r:r.get('title'))
 elif kind=='qq_catalog':
  for f in ('songs','missing_in_local'):out[f]=_list(raw[f],keys,_mid,_name)
 elif kind=='playable':
  for f in ('playable','unplayable'):out[f]=_list(raw[f],keys,_mid,_name)
 elif kind=='compact':
  out['songs']=_list(raw['songs'],keys,_uid,_name)
  out['count']=len(out['songs'])
  out['schema']='song-display/v1'
  require(isinstance(dashboard,dict),'dashboard identity view required')
  songs=_list(dashboard['song_index'],keys,_uid,_name)
  out['dashboard_keys']=[[s.get('uid',''),s.get('name','')] for s in songs]
  require(len({tuple(x) for x in out['dashboard_keys']})==len(songs),'duplicate dashboard key')
  out['dashboard_keys_as_of']=dashboard.get('timestamp','')
 # These are scope labels, not exclusion reasons or lists. Original raw totals remain true.
 if kind!='dashboard':out['presentation_scope']='public_catalog'
 if kind in ('catalog_scan','platform_catalog','qq_catalog','playable'):
  out['aggregate_scope']='source_catalog'
 audit_projection(out,keys)
 return out
def encode(kind,obj):
 return json.dumps(obj,ensure_ascii=False,indent=2 if kind=='dashboard' else 1).encode('utf8')
def atomic(path,data,expected=None):
 require(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'unsafe existing operational/public target')
 old=path.read_bytes()
 if expected is not None:require(sha(old)==expected,'concurrent target changed')
 if old==data:return False
 tmp=None
 try:
  with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
   tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
  require(path.read_bytes()==old,'concurrent target changed')
  os.replace(tmp,path)
 finally:
  if tmp and tmp.exists():tmp.unlink()
 return True
def write_raw(kind,data,root=ROOT,store=None):
 # Collection is private even when review is unavailable. Existing seeded raw path mandatory.
 obj=json.loads(data)
 required={'dashboard':('song_index',),'catalog_scan':('rows','outside_snapshot','outside_known_list'),'platform_catalog':('rows','counts'),'qq_catalog':('songs','missing_in_local'),'playable':('playable','unplayable'),'compact':('songs','count')}
 require(isinstance(obj,dict) and all(k in obj for k in required[kind]),'invalid raw source; preserve previous')
 p=raw_path(kind,root,store);return atomic(p,data)
def refresh_public(kind,root=ROOT,store=None,approval=None):
 p=raw_path(kind,root,store);before=p.read_bytes();raw=json.loads(before)
 keys=read_review(root,approval)
 dp=raw_path('dashboard',root,store) if kind=='compact' else None
 db=dp.read_bytes() if dp else None
 dash=json.loads(db) if db is not None else None
 result=encode(kind,project(kind,raw,keys,dash))
 if dp:require(dp.read_bytes()==db,'dashboard operational source changed')
 target=root/PUBLIC_PATHS[kind];require(target.resolve().is_relative_to(root.resolve()),'unsafe public output')
 require(p.read_bytes()==before,'operational source changed')
 return atomic(target,result)
def raw_and_project(kind,data,root=ROOT,store=None,approval=None):
 # Keep true private collection first; if projection fails, the prior public output remains.
 write_raw(kind,data,root,store)
 return refresh_public(kind,root,store,approval)

def require_current_projection(kind,root=ROOT,store=None,approval=None):
    raw=read_raw(kind,root,store)
    dashboard=read_raw("dashboard",root,store) if kind=="compact" else None
    expected=project(kind,raw,read_review(root,approval),dashboard)
    actual=json.loads((root/PUBLIC_PATHS[kind]).read_bytes())
    require(actual==expected,"current public projection mismatch")
    return True
