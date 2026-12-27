# -*- coding: utf-8 -*-
"""Safe incremental public work registry setlist projection; never rebuilds SQLite or raw platform data."""
from pathlib import Path
from collections import Counter
import argparse,copy,hashlib,json,os,re,tempfile
ROOT=Path(__file__).resolve().parents[1]
REG='data/graph/song_registry.json';MD='data/graph/song_registry_summary.md'
def fingerprint(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load(root,rel):return json.loads((root/rel).read_text('utf-8-sig'))
def require(ok,msg):
 if not ok:raise ValueError(msg)
def unique(rows,k):
 out={x[k]:x for x in rows};require(len(out)==len(rows),'duplicate identity '+k);return out
def totals(tour):
 titles=Counter();occ=Counter()
 for x in tour:
  for wid in set(x['work_ids']):titles[wid]+=1;occ[wid]+=int(x['occurrences'])
 return titles,occ
def baseline_counts(reg):
 old=reg['tour_songs'];a,b=totals(old);versions=unique(reg['versions'],'mid');dt=Counter();dc=Counter()
 for x in old:
  for wid in {versions[m]['work_id'] for m in x['candidate_mids'] if m in versions}:dt[wid]+=1;dc[wid]+=x['occurrences']
 changed=[]
 for w in reg['works']:
  k=w['work_id'];cur=(w['tour_title_count'],w['tour_occurrences']);correct=(a[k],b[k]);duplicate=(a[k]+dt[k],b[k]+dc[k]);require(cur in (correct,duplicate),'unexplained legacy work count: '+k)
  if cur!=correct:changed.append({'work_id':k,'old':list(cur),'correct':list(correct)})
 return changed
def occurrence(day,s):return (day,s['title'],s.get('order'),s.get('note') or '')
def role_sensitive(note):return bool(re.search(r'观众|铁铁|粉丝|嘉宾|全场|合唱|对唱|独唱|伴唱|合声',note))
def project(reg,sl,ix,review):
 require(review.get('schema')==1,'private approval missing/invalid');reg=copy.deepcopy(reg);oldwork=unique(reg['works'],'work_id');oldvers=unique(reg['versions'],'mid');oldtour=unique(reg['tour_songs'],'title');unique(reg['tour_songs'],'tour_song_id');legacy=baseline_counts(reg)
 shows=sl['setlists'];groups=Counter(row['tour'] for row in shows.values());require(sl['show_count']==len(shows)==ix['show_count'] and dict(groups)==ix['by_tour'],'show group/index mismatch')
 actual=Counter(occurrence(day,s) for day,row in shows.items() for s in row['songs']);by=unique(ix['songs'],'title');expected=Counter(occurrence(s['date'],dict(title=k,order=s.get('order'),note=s.get('note'))) for k,x in by.items() for s in x['shows']);require(actual==expected and len(by)==ix['song_count'] and sum(actual.values())==ix['row_count'],'song occurrence/index mismatch')
 roles=set(review.get('role_occurrence_sha256',[]));known_titles=set(oldtour);new_titles=set(by)-known_titles;require(not new_titles,'new title requires reviewed identity: '+str(sorted(new_titles)))
 role_review=[]
 for row in actual:
  day,title,order,note=row
  if role_sensitive(note):require(fingerprint(list(row)) in roles,'new or changed performer note requires review: '+day+' '+title)
  if fingerprint(list(row)) in set(review.get('audience_occurrence_sha256',[])):role_review.append({'date':day,'title':title,'order':order,'role':'观众合唱'})
 for x in reg['tour_songs']:
  require(set(x['work_ids'])<=set(oldwork),'unknown work mapping')
  require(all(oldwork[k]['kind']=='song' for k in x['work_ids']),'non-song mapping')
  require(all(mid in oldvers for mid in x['candidate_mids']),'unknown version mapping')
 # Preserve exact reviewed mapping. Known title may gain/lose occurrences. New title/alias needs formal review first.
 fresh=[]
 for x in reg['tour_songs']:
  if x['title'] not in by:continue
  y=by[x['title']];require(set(y['work_ids'])==set(x['work_ids']) and y['work_match']==x['work_mapping'] and y.get('work_id')==x.get('work_id'),'mapping drift '+x['title'])
  require(y['count']==len(y['shows']) and y['distinct_shows']==len({s['date'] for s in y['shows']}),'title count mismatch')
  z=copy.deepcopy(x);z['show_count']=y['distinct_shows'];z['occurrences']=y['count'];fresh.append(z)
 removed=[]
 # Exact private record approval. Never generic name matching, never modify raw source records.
 for item in review.get('material_records',[]):
  wid=item['work_id'];mid=item['mid'];w=oldwork.get(wid);v=oldvers.get(mid)
  if w is None and v is None:continue
  require(w is not None and v is not None and w['kind']=='material' and v['is_material'] and v['work_id']==wid,'material identity mismatch')
  require(fingerprint(w)==item['work_sha256'] and fingerprint(v)==item['version_sha256'],'material review hash mismatch')
  require(len([z for z in reg['versions'] if z['work_id']==wid])==1 and not w['tour_title_count'] and not w['tour_occurrences'],'material unexpectedly has other work relation')
  for key in ('programs','variant_groups','tour_songs','measured','metric_snapshots'):
   require(wid not in json.dumps(reg[key],ensure_ascii=False) and mid not in json.dumps(reg[key],ensure_ascii=False),'material has dependent records '+key)
  removed.append({'work':w,'version':v});reg['works']=[z for z in reg['works'] if z['work_id']!=wid];reg['versions']=[z for z in reg['versions'] if z['mid']!=mid]
 reg['tour_songs']=fresh;a,b=totals(fresh)
 for w in reg['works']:wid=w['work_id'];w['tour_title_count']=a[wid];w['tour_occurrences']=b[wid]
 su=reg['summary'];old_su=copy.deepcopy(su);mids=reg['versions'];works=reg['works'];rounds=[k for k in groups if re.fullmatch(r'[一二三四五六七八九十]+巡',k)];require(set(groups)==set(rounds)|{'签唱会','其他'},'unknown show group')
 tour=sum(groups[k] for k in rounds);sign=groups['签唱会'];other=groups['其他'];su.update(tour_titles=len(fresh),tour_mapped=sum(x['mapping_status']!='unresolved' for x in fresh),tour_single=sum(x['mapping_status']=='single' for x in fresh),tour_multi=sum(x['mapping_status']=='multi' for x in fresh),tour_unresolved=sum(x['mapping_status']=='unresolved' for x in fresh),tour_work_single=sum(x['work_mapping']=='single' for x in fresh),tour_work_multi=sum(x['work_mapping']=='multi' for x in fresh),tour_work_medley=sum(x['work_mapping']=='medley' for x in fresh),tour_work_unresolved=sum(x['work_mapping']=='unresolved' for x in fresh),show_count=len(shows),setlist_shows=len(shows),show_breakdown={'tour':tour,'signing':sign,'other':other})
 active_archive={w['work_id'] for w in works if w.get('source_id')=='song_archive' and a[w['work_id']]};su['archive_not_in_tour']=su['archive_only_full']-len(active_archive);require(su['archive_not_in_tour']>=0,'archive membership exceeds base')
 su.update(versions=len(mids),on_shelf=sum(bool(v['on_shelf']) for v in mids),withdrawn=sum(bool(v['withdrawn']) for v in mids),materials=sum(bool(v['is_material']) for v in mids),material_on_shelf=sum(bool(v['is_material'] and v['on_shelf']) for v in mids),material_withdrawn=sum(bool(v['is_material'] and v['withdrawn']) for v in mids),works_total=len(works),material_works=sum(w['kind']=='material' for w in works),preferred_filled=sum(bool(w['preferred_mid']) for w in works))
 # No unrelated metric fields are touched. Source input totals xlsx_rows and xlsx_unique_mids remain source counts.
 reg['unresolved_counts']['tour_unresolved']=su['tour_unresolved'];su['scope_decision']=f"歌单档案场次 {len(shows)} = 个人巡演 {tour} + 签唱会 {sign} + 其他 {other}；活动日期口径独立"
 reg['caveats']=[(f"歌单 {len(fresh)} 个题名中 {su['tour_unresolved']} 个尚无 xlsx mid（mid 层），work 层待解 {su['tour_work_unresolved']}；single {su['tour_work_single']} / multi {su['tour_work_multi']} / medley {su['tour_work_medley']}。" if (('个标题中' in x or x.startswith('歌单 ')) and 'xlsx mid' in x) else su['scope_decision']+'。' if ('场 = 六轮巡演' in x and 'activity_dates' in x) or x.startswith('歌单档案场次') else x) for x in reg['caveats']]
 for s in reg['sources']:
  if s['id']=='songs_shows_index':s['rows']=ix['row_count'];s['sha256']=fingerprint(ix)[:16];s['as_of']=str(sl.get('generated_at',''))[:10];s['hash_method']='canonical-json-sha256-prefix'
  elif str(s.get('as_of','')).endswith(' 隔离校勘'):s['as_of']=s['as_of'].replace(' 隔离校勘','')
 reg['setlist_projection']={'schema':1,'scope':'歌单登记关联；同场重复保留，串烧关联仅按已有确认组成，非个人实际演唱次数。','show_count':len(shows),'title_count':len(fresh),'occurrences':sum(x['occurrences'] for x in fresh),'distinct_pairs':sum(x['show_count'] for x in fresh),'work_id_relations':sum(a.values()),'work_occurrence_relations':sum(b.values()),'recorded_roles':role_review,'updated_at':str(sl.get('generated_at',''))[:10]}
 return reg,legacy,removed

def render_summary(md,reg):
 s=reg['summary'];m=reg['setlist_projection'];out=md
 def line(prefix,repl):
  nonlocal out
  out,n=re.subn(r'^'+re.escape(prefix)+r'.*$',lambda _:repl,out,flags=re.M);require(n==1,'summary anchor '+prefix)
 line('> 生成：' if '> 生成：' in out else '> 歌单关联版本：',f"> 歌单关联版本：{m['updated_at']}｜脚本：`project_b/build_registry_setlist_projection.py`｜机读：`data/graph/song_registry.json`")
 line('- **版本账**：',f"- **版本账**：登记版本 {s['versions']} 个，{s['variant_groups']} 个基名有多个版本；声音节目 {s['programs']}、物料 {s['materials']} 单列；work {s['works_total']} = 歌曲 {s['song_works']} + 节目 {s['program_works']} + 物料 {s['material_works']}。")
 line('- **现场账**：',f"- **现场账**：{m['title_count']} 个歌单题名，{m['occurrences']} 条登记，{m['distinct_pairs']} 个日期×题名组合；映射至 {m['work_id_relations']} 个题名—作品关系。不是个人完整演唱次数。")
 for k in ('versions','on_shelf','withdrawn','materials','material_on_shelf','material_withdrawn','works_total','material_works','preferred_filled','tour_titles','tour_mapped','tour_single','tour_multi','tour_unresolved','tour_work_single','tour_work_multi','tour_work_medley','tour_work_unresolved','show_count','setlist_shows','archive_not_in_tour'):
  line('| `'+k+'` |',f"| `{k}` | {s[k]} |")
 line('| 巡演标题映射不到 xlsx |',f"| 歌单题名映射不到 xlsx | {s['tour_unresolved']} |") if '| 巡演标题映射不到 xlsx |' in out else line('| 歌单题名映射不到 xlsx |',f"| 歌单题名映射不到 xlsx | {s['tour_unresolved']} |")
 line('| songs_meta 不在 xlsx 基名 |',f"| songs_meta 不在 xlsx 基名 | {reg['unresolved_counts']['songs_meta_not_in_xlsx']} |")
 if re.search(r'^- 巡演 \d+ 个标题中',out,re.M):out=re.sub(r'^- 巡演 \d+ 个标题中.*$',f"- 歌单 {s['tour_titles']} 个题名：mid 层待解 {s['tour_unresolved']}，work 层待解 {s['tour_work_unresolved']}。",out,flags=re.M)
 else:line('- 歌单 ',f"- 歌单 {s['tour_titles']} 个题名：mid 层待解 {s['tour_unresolved']}，work 层待解 {s['tour_work_unresolved']}。")
 out=re.sub(r'^- \d+ 场 = 六轮巡演.*$', '- '+s['scope_decision']+'。',out,flags=re.M)
 if re.search(r'^- 歌单档案场次',out,re.M):line('- 歌单档案场次','- '+s['scope_decision']+'。')
 out=re.sub(r'\n## 七、SQLite\n.*\Z','\n',out,flags=re.S)
 return out

def main(argv=None):
 ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');ap.add_argument('--review-manifest',default=os.environ.get('WX409_REGISTRY_REVIEW',str(Path.home()/'.wx409_private/registry_projection_approval.json')));a=ap.parse_args(argv)
 if not a.review_manifest:raise SystemExit('Private approval manifest is required')
 p=Path(a.review_manifest).resolve();require(not p.is_relative_to(ROOT.resolve()),'approval manifest must remain private');review=json.loads(p.read_text('utf-8-sig'));raw=load(ROOT,REG);sl=load(ROOT,'data/setlists.json');ix=load(ROOT,'data/songs_shows_index.json');new,legacy,removed=project(raw,sl,ix,review);md=render_summary((ROOT/MD).read_text('utf-8-sig'),new);out={REG:json.dumps(new,ensure_ascii=False,indent=1).encode(),MD:md.encode()};changed=[k for k,v in out.items() if (ROOT/k).read_bytes().replace(b'\r\n',b'\n')!=v]
 if a.check:print('registry projection changed',len(changed));return int(bool(changed))
 # Exact material originals must already exist in private approved receipt; never erase raw platform files or db.
 if removed:
  rec=Path(review['private_originals']).resolve();require(not rec.is_relative_to(ROOT.resolve()),'private originals must remain private');require(json.loads(rec.read_text('utf-8-sig'))==removed,'private original receipt mismatch')
 # Stage both artifacts before replacement. On a failed second replace, restore exact earlier bytes.
 originals={};staged={};done=[]
 try:
  for rel in changed:
   dst=ROOT/rel;require(not dst.is_symlink() and dst.resolve().is_relative_to(ROOT.resolve()),'unsafe registry output');originals[rel]=dst.read_bytes()
   with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:f.write(out[rel]);staged[rel]=Path(f.name)
  require(all((ROOT/rel).read_bytes()==originals[rel] for rel in changed),'concurrent registry modification')
  for rel in changed:os.replace(staged[rel],ROOT/rel);done.append(rel)
 except Exception:
  for rel in reversed(done):
   dst=ROOT/rel
   require(dst.read_bytes()==out[rel],'concurrent modification prevents rollback')
   with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:f.write(originals[rel]);restore=Path(f.name)
   os.replace(restore,dst)
  raise
 finally:
  for f in staged.values():
   if f.exists():f.unlink()
 print('registry projection updated',len(changed),'legacy doubled work counts',len(legacy));return 0
if __name__=='__main__':raise SystemExit(main())


