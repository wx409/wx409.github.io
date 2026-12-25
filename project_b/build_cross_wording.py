# -*- coding: utf-8 -*-
"""Cross-source wording v2: per-source date identity, no inferred exact match from city alone."""
from __future__ import annotations
import argparse, json, re, tempfile
from collections import defaultdict, Counter
from datetime import date
from pathlib import Path

SITE=Path(__file__).resolve().parents[1]
RAW=Path(r'E:\wx\论文素材_王晰作传\原始材料')
FIELD_MAP={
 'activity_master':{'file':'data/activity_master.json','container':'rows','text_fields':['title','city','note','kind'],'date_field':'date','verified':True,'note':'以日期、城市、类别与长表命中明示字段检查；同日其他城市或冲突日期不算同一场。'},
 'tour_talks_sentences':{'file':'data/tour_talks_sentences.json','container':'groups[].items[].sentences[]','text_fields':['text'],'date_field':'items[].source / items[].part_title','verified':True,'note':'逐来源核对完整日期或末尾月日；多场无明确日期不匹配，单一场次仅候选。机器稿不作为公开逐字引文。'},
 'setlists':{'file':'data/setlists.json','container':'setlists（按场次键的字典）','text_fields':['songs[].title','theme','venue'],'date_field':'date','verified':True,'note':'实际日期、巡次、城市联合校验。'} }

def read(path):
 return json.loads(path.read_text(encoding='utf-8-sig'))
def norm_city(s):return re.sub(r'(收官|首演|站)$','',str(s or '').strip()) if str(s or '').strip().lower() not in ('nan','none','?') else ''
def iso(y,m,d):
 try:return date(int(y),int(m),int(d)).isoformat()
 except ValueError:return None
FULL=re.compile(r'(?<!\d)(20\d{2})[-年_./]?(0[1-9]|1[0-2])[-月_./]?(0[1-9]|[12]\d|3[01])(?!\d)')
TAIL_MD=re.compile(r'(?<!\d)(0?[1-9]|1[0-2])[.月/-](0?[1-9]|[12]\d|3[01])(?:日)?\s*$')

def dates_from_source(item,candidates):
 source=str(item.get('source') or '');title=str(item.get('part_title') or ''); explicit={iso(*m.groups()) for m in FULL.finditer(source+' '+title)}-{None};
 md=TAIL_MD.search(title)
 if md:
  yrs={x['date'][:4] for x in candidates}; resolved={iso(y,*md.groups()) for y in yrs}-{None};resolved={x for x in resolved if x in {c['date'] for c in candidates}}
  if not resolved:return explicit, 'title_month_day_not_in_candidate'
  if explicit and not explicit.intersection(resolved):return explicit|resolved,'source_title_conflict'
  explicit=explicit.intersection(resolved) if explicit else resolved
 return explicit,None

def choose(item,candidates):
 ds,err=dates_from_source(item,candidates)
 if err:return None,err
 if ds:
  matches=[c for c in candidates if c['date'] in ds]
  if len(ds)==1 and len(matches)==1:return matches[0], 'source_date'
  return None,'source_date_ambiguous_or_no_match'
 if len(candidates)==1:return candidates[0],'unique_tour_city_candidate'
 return None,'no_exact_date_multiple_or_zero_candidates'

def act_join(e,rows):
 exact=[];candidates=[]; excluded=Counter()
 for r in rows:
  if str(r.get('date'))!=e['date']:continue
  if norm_city(r.get('city'))!=norm_city(e['city']):excluded['different_or_unknown_city']+=1;continue
  if r.get('kind')!='巡演/音乐会':excluded['different_kind']+=1;continue
  tit=str(r.get('title') or '');note=str(r.get('note') or '')
  if any(w in tit for w in ('彩排','预售','开票','分享','超话','官宣')):excluded['not_performance_record']+=1;continue
  m=re.search(r'长表命中\s*=\s*(\d{4}-\d{2}-\d{2})\s*([^｜；;\n]+)',note)
  if m:
   if m.group(1)!=e['date'] or norm_city(m.group(2))!=norm_city(e['city']):excluded['explicit_date_or_city_conflict']+=1;continue
   exact.append(tit)
  else:candidates.append(tit)
 return {'n_rows':len(exact),'title':exact[0] if exact else '', 'note':'仅按明确长表命中对齐，不代表独立信源或准确性结论。' if exact else '无可确认的事务层同场记录。', 'matched_titles':exact,'same_date_city_pending':candidates,'excluded_counts':dict(excluded)}

def build(activity,talkdb,sl,canon):
 rows=activity['rows'];groups=talkdb['groups'];setlists=sl['setlists'];
 if not isinstance(rows,list) or not isinstance(groups,list) or not isinstance(setlists,dict):raise ValueError('上游容器格式变化')
 events=[];by=defaultdict(list);known={}
 for k,v in setlists.items():
  if not isinstance(v,dict) or not v.get('date') or not v.get('city') or not v.get('tour') or not isinstance(v.get('songs'),list):raise ValueError(f'场次字段异常 {k}')
  event={'key':str(k),'date':v['date'],'city':v['city'],'tour':v['tour'],'venue':v.get('venue') or '', 'songs':[x['title'] for x in v['songs'] if isinstance(x,dict) and x.get('title')]}
  date.fromisoformat(event['date']);events.append(event);by[(event['tour'],norm_city(event['city']))].append(event);known[event['key']]=event
 bucket=defaultdict(list);unresolved=[];seen=set();total=0
 for g in groups:
  tour,city=g['tour'],norm_city(g['city']);cand=by.get((tour,city),[])
  for item in g['items']:
   if not isinstance(item.get('sentences'),list):raise ValueError('talk 句子容器异常')
   item_id=(item.get('bv'),item.get('part'),item.get('source'));n=sum(bool(str(s.get('text') or '').strip()) for s in item['sentences']);total+=n
   if item_id in seen:
    unresolved.append({'tour':tour,'city':city,'bv':item.get('bv'),'part':item.get('part'),'n_sent':n,'reason':'duplicate_source_part','candidate_dates':[x['date'] for x in cand]});continue
   seen.add(item_id); e,method=choose(item,cand)
   if not e:unresolved.append({'tour':tour,'city':city,'bv':item.get('bv'),'part':item.get('part'),'n_sent':n,'reason':method,'candidate_dates':[x['date'] for x in cand]});continue
   bucket[e['key']].append((item,n,method))
 aliases=canon.get('aliases') or {};alias2canon={str(n):k for k,v in aliases.items() if isinstance(v,list) for n in v}
 out=[]
 for key,parts in bucket.items():
  e=known[key];n=sum(x[1] for x in parts);ex=sum(x[1] for x in parts if x[2]=='source_date');prov=[{'bv':x.get('bv'),'part':x.get('part'),'part_title':x.get('part_title',''),'n_sent':num,'match_basis':basis} for x,num,basis in parts];
  out.append({'date':e['date'],'tour':e['tour'],'city':e['city'],'venue':e['venue'],'n_songs':len(e['songs']), 'talk_layer':{'n_sent':n,'source_date_sentences':ex,'candidate_sentences':n-ex,'sample':'','timecode':'','src':'','asr_quote_status':'machine_transcript_not_quoted','parts':prov},'act_layer':act_join(e,rows),'list_layer':{'songs_head':e['songs'][:6],'alias_written':[x for x in e['songs'] if x in alias2canon],'alias_note':'仅曲名写法对照，不评准确性；规范表 data/song_aliases.json'}})
 out.sort(key=lambda x:(-x['n_songs'],x['date'],x['city']));matched=sum(x['talk_layer']['n_sent'] for x in out);unm=sum(x['n_sent'] for x in unresolved)
 assert matched+unm==total
 return {'schema':2,'generated_at':date.today().isoformat(),'field_map':FIELD_MAP,'layer_counts':{'talk_sentences':total,'talk_groups':len(groups),'talk_counts_from_file':talkdb.get('counts'),'activity_events':len(rows),'setlist_shows':len(events),'date_supported_sentences':sum(x['talk_layer']['source_date_sentences'] for x in out),'candidate_sentences':sum(x['talk_layer']['candidate_sentences'] for x in out),'unresolved_sentences':unm},'events':out,'unmatched_talk_groups':unresolved,'caliber':'逐来源日期证据或单一巡次城市候选；同日异城、异类或内部明确日期冲突排除；机器转写不作公开逐字引文，绝不以“基本一致”替代核实。'}

def markdown(d):
 co=d['layer_counts'];l=['# 跨源措辞差表 v2（场次身份校订）','',f"> 生成 {d['generated_at']}｜{len(d['events'])} 场｜talk {co['talk_sentences']} 句：来源日期支持 {co['date_supported_sentences']}，唯一巡次城市候选 {co['candidate_sentences']}，未匹配 {co['unresolved_sentences']}；活动表 {co['activity_events']} 条，长表 {co['setlist_shows']} 场。",'> 候选不是确认；机器转写不作逐字引文；原始资料保留。','']
 for i,e in enumerate(d['events'],1):
  t=e['talk_layer'];a=e['act_layer'];l.extend([f"## {i}. {e['date']}｜{e['tour']}·{e['city']}（{e['venue']}）",'',f"- 口语层：{t['n_sent']} 句；来源日期支持 {t['source_date_sentences']}，唯一巡次城市候选 {t['candidate_sentences']}。机器转写须回原记录复核。",'- 来源分段：'+ '；'.join(f"{p['bv']} P{p['part']}（{p['match_basis']}）" for p in t['parts']),f"- 事务层：{a['n_rows']} 条有明确长表命中；{'；'.join(a['matched_titles']) or '无可确认记录'}",'- 同日同城待核：'+'；'.join(a['same_date_city_pending']) if a['same_date_city_pending'] else '- 同日同城待核：无',f"- 排除：{a['excluded_counts'] or '无'}",f"- 曲目层：{e['n_songs']} 首；{ '、'.join(e['list_layer']['songs_head']) }",''])
 l+=['## 未匹配记录','']+[f"- {x['tour']} {x['city']} {x['bv']} P{x['part']}（{x['reason']}；候选 {x['candidate_dates']}）" for x in d['unmatched_talk_groups']]
 l+=['','## 旧版撤回说明','旧版按巡次+城市默认选首场、再仅按日期合并活动数据，可能把不同场次、同日异城和机器稿错误关联。旧版只能作为历史衍生记录，不作研究事实。','']
 return '\n'.join(l)

def write_atomic(p,txt):
 p.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=p.parent,delete=False,newline='\n') as f:f.write(txt);tmp=Path(f.name)
 tmp.replace(p)

def main():
 a=argparse.ArgumentParser();a.add_argument('--data-dir',type=Path,default=SITE/'data');a.add_argument('--out-json',type=Path);a.add_argument('--out-md',type=Path,default=RAW/'跨源措辞差表_v2.md');x=a.parse_args();d=x.data_dir
 res=build(read(d/'activity_master.json'),read(d/'tour_talks_sentences.json'),read(d/'setlists.json'),read(d/'song_aliases.json'))
 if not res['events']:raise ValueError('没有有效场次，拒绝覆写')
 write_atomic(x.out_json or d/'cross_source_wording.json',json.dumps(res,ensure_ascii=False,indent=1));write_atomic(x.out_md,markdown(res));print(json.dumps(res['layer_counts'],ensure_ascii=False));print('events',len(res['events']))
if __name__=='__main__':main()
