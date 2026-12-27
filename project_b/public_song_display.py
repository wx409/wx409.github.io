"""Narrow public song display view. Raw collector/metric inputs are never written."""
from pathlib import Path
import hashlib,json,copy,os,tempfile
ROOT=Path(__file__).resolve().parents[1]
SCHEMA='song-display/v1'
def canonical(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def read_review(root=ROOT,approval=None):
 p=Path(approval or os.environ.get('WX409_REGISTRY_REVIEW',str(Path.home()/'.wx409_private/registry_projection_approval.json'))).resolve()
 require(not p.is_relative_to(root.resolve()),'private review must be outside public root')
 a=json.loads(p.read_text('utf-8-sig'));require(a.get('schema')==1,'invalid review')
 r=Path(a['private_originals']).resolve();require(not r.is_relative_to(root.resolve()),'private review receipt required')
 receipts=json.loads(r.read_text('utf-8-sig'));records=a.get('material_records');require(isinstance(records,list) and isinstance(receipts,list) and len(records)==len(receipts),'review coverage mismatch')
 keys={}
 for v in receipts:
  w=v['work'];s=v['version'];matches=[x for x in records if x['mid']==s['mid'] and x['work_id']==w['work_id']]
  require(len(matches)==1 and w['kind']=='material' and s['is_material'] and s['work_id']==w['work_id'],'review identity mismatch')
  x=matches[0];require(canonical(w)==x['work_sha256'] and canonical(s)==x['version_sha256'],'review fingerprint mismatch')
  require(s['mid'] not in keys and isinstance(s['name'],str),'review duplicate/invalid')
  keys[s['mid']]=s['name']
 return keys
