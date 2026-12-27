"""Refresh public setlist records, preserving all other public search records in original order."""
from pathlib import Path
from collections import defaultdict,Counter
import argparse,json,os,tempfile
ROOT=Path(__file__).resolve().parents[1]
def rebuild(base,sl,index):
 if not isinstance(base,list) or any(not isinstance(row,dict) or not row.get('type') for row in base):raise ValueError('bad search base')
 old=[i for i,x in enumerate(base) if x['type']=='setlist']
 if not old or old!=list(range(old[0],old[-1]+1)):raise ValueError('unknown setlist block layout')
 if not sl['setlists'] or sl['show_count']!=len(sl['setlists']) or sl['show_count']!=index['show_count']:raise ValueError('incomplete shows')
 by=defaultdict(dict);counts=Counter();seen=Counter()
 for date,show in sorted(sl['setlists'].items()):
  if date!=show['date'] or not show['songs']:raise ValueError(date)
  for song in show['songs']:
   title=song['title'].strip()
   if not title or title in ('中场休息15分钟','生日特别环节') or (title=='生日快乐' and date=='2026-08-23'):raise ValueError((date,title))
   by[title][date]=show
   counts[title]+=1;seen[title,date,song['order']]+=1
 expected=Counter((a['title'],r['date'],r['order']) for a in index['songs'] for r in a['shows'])
 if seen!=expected or len(by)!=index['song_count'] or sum(counts.values())!=index['row_count']:raise ValueError('stale performance index')
 result=[]
 for t in sorted(by,key=lambda k:(-len(by[k]),k)):
  terms=[];keys=['王晰','歌单',t,'现场'];repeated=[]
  for day,row in by[t].items():
   actor='（中场观众合唱）' if (day,t)==('2024-09-16','月亮代表我的心') else ''
   freq=sum(s['title']==t for s in row['songs'])
   if freq>1:repeated.append(day+' '+row['city']+'收录'+str(freq)+'次')
   terms.append(row['scene']+'（'+day+'，'+(row['venue'] or '场馆待核')+'）'+actor)
   keys.extend([day,row['city']])
  summary='《%s》歌单收录%d场、%d条记录。'%(t,len(terms),counts[t])
  body=summary+'；'.join(terms[:6])+('等' if len(terms)>6 else '')+'。'+('；'.join(repeated)+'。' if repeated else '')+'完整歌单见歌单索引页。'
  result.append(dict(type='setlist',title=t,url='https://wx409.github.io/live/setlists.html',text=body,keywords=list(dict.fromkeys(keys))))
 return base[:old[0]]+result+base[old[-1]+1:]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');args=ap.parse_args()
 data=ROOT/'data';p=data/'site_search_index.json';raw=p.read_bytes()
 load=lambda name:json.loads((data/name).read_bytes())
 base=json.loads(raw);new=rebuild(base,load('setlists.json'),load('songs_shows_index.json'))
 if [x for x in base if x['type']!='setlist']!=[x for x in new if x['type']!='setlist']:raise ValueError('foreign index changed')
 print('records',len(new),'changed',new!=base)
 if args.check:return int(new!=base)
 if base==new:return 0
 with tempfile.NamedTemporaryFile(dir=data,delete=False) as f:
  f.write(json.dumps(new,ensure_ascii=False).encode('utf8'));tmp=Path(f.name)
 if p.read_bytes()!=raw or json.loads(tmp.read_bytes())!=new:raise RuntimeError('changed input or invalid output')
 os.replace(tmp,p);return 0
if __name__=='__main__':raise SystemExit(main())
