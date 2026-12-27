# -*- coding: utf-8 -*-
"""Refresh only the non-acoustic tour-coverage fact card from current setlists.
No media, no old acoustic generator, no external files or network.
"""
from pathlib import Path
from collections import Counter
import argparse,html,json,re,os,tempfile
ROOT=Path(__file__).resolve().parents[1]
CARD='data/share/cards/card_tour_scale.json';FRAGMENT='data/share/rendered/card_tour_scale.html';PAGE='share/share-tour_scale.html'
def load(root,rel):return json.loads((root/rel).read_text('utf-8-sig'))
def build(root):
 sl=load(root,'data/setlists.json'); ix=load(root,'data/songs_shows_index.json'); cities=load(root,'data/cities.json');cal={v['id']:v['value'] for v in load(root,'data/calibers.json')['calibers']};shows=sl['setlists']
 groups=Counter(x['tour'] for x in shows.values());rounds=sorted(k for k in groups if re.fullmatch(r'[一二三四五六七八九十]+巡',k));known=set(rounds)|{'签唱会','其他'}
 if set(groups)-known or not rounds:raise ValueError('Unclassified show group')
 t=sum(groups[k] for k in rounds);sign=groups.get('签唱会',0);other=groups.get('其他',0);alln=len(shows)
 row_count=sum(len(x['songs']) for x in shows.values());titles={s['title'] for x in shows.values() for s in x['songs']};pairs={(day,s['title']) for day,x in shows.items() for s in x['songs']};city_set={x['city'] for x in shows.values()}
 if alln!=t+sign+other or alln!=sl['show_count'] or alln!=ix['show_count'] or dict(groups)!=ix['by_tour'] or len(titles)!=ix['song_count'] or row_count!=ix['row_count'] or len(pairs)!=ix['distinct_pairs']:raise ValueError('Setlist index mismatch')
 if len(city_set)!=cities['city_count'] or city_set!=set(cities['cities']) or cities['show_count']!=alln:raise ValueError('City index mismatch')
 for k,v in {'shows_all':alln,'shows_tour':t,'cities':len(city_set),'songs_shows_rows':row_count,'songs_shows_songs':len(titles)}.items():
  if cal.get(k)!=v:raise ValueError('Caliber mismatch '+k)
 n=len(titles);c=len(city_set);m=len(rounds);dongyan=cal['dongyan_show_count'];scope=f'歌单档案覆盖 {alln} 场，其中个人巡演 {t} 场、签唱会 {sign} 场、其他演出 {other} 场；个人巡演共 {m} 轮，档案覆盖 {c} 城。';rows=f'已登记 {n} 个不同曲目题名、{row_count} 条曲目记录（{len(pairs)} 个日期×题名组合）；包括重复演唱登记、合唱、观众合唱等已记录环节，不等于歌手本人实际完整演唱次数。';sep=f'东演合作项目 {dongyan} 场另列，不并入上述 {alln} 场歌单档案口径。'
 card={'id':'tour_scale','no':6,'title':'巡演与歌单档案','subtitle':'场次、城市与曲目覆盖','pillar':'事实（歌单档案派生）','main_numbers':[{'value':t,'unit':'场','label':'个人巡演场次','caliber':'shows_tour','source':'data/calibers.json'},{'value':m,'unit':'轮','label':'个人巡演轮次','caliber':'—','source':'data/songs_shows_index.json'},{'value':n,'unit':'个','label':'曲目题名','caliber':'songs_shows_songs','source':'data/songs_shows_index.json'}],'view_reading':[scope,rows,sep],'view_card':[f'个人巡演 {t} 场、{m} 轮',f'歌单覆盖 {alln} 场、{c} 城',f'{n} 个曲目题名、{row_count} 条登记'],'caliber_lock':[{'value':dongyan,'label':'东演合作项目场次（另列）','why':sep}],'gate':{'pass_status':[]},'platform':{'xiaohongshu':{'标题':'王晰的巡演城市地图','封面文案':f'{m}轮巡演的城市地图','正文':scope+' '+rows,'标签':['#王晰','#巡演','#音乐现场'],'互动引导':'哪座城市，是你第一次听他现场？'},'douyin':{'听觉断点（纯文字占位）':'按具体场次选取已授权现场素材，不从登记推断个人演唱。','口播':f'{m}轮个人巡演、{t}场。歌单档案记下了{n}个曲目题名。','must_note':'发布者自备合法素材；本站不提供音视频。'}},'footnote':'统计范围：本站已登记歌单及场次，不是完整演唱清单或声学测量。数据源：data/setlists.json、data/songs_shows_index.json、data/cities.json、data/calibers.json。','coverage':{'show_count':alln,'tour_shows':t,'tour_rounds':m,'signing_shows':sign,'other_shows':other,'cities':c,'titles':n,'row_count':row_count,'distinct_date_title_pairs':len(pairs),'dongyan_separate':dongyan},'generated_at':str(sl['generated_at'])[:10]}
 esc=html.escape;nums=''.join(f"<li><b>{x['value']} {esc(x['unit'])}</b> —— {esc(x['label'])}</li>" for x in card['main_numbers']);paras=''.join(f'<p>{esc(x)}</p>' for x in card['view_reading']);xh=card['platform']['xiaohongshu'];dy=card['platform']['douyin'];plat=''.join(f'<p><b>{esc(k)}</b>：{esc("、".join(v) if isinstance(v,list) else v)}</p>' for k,v in xh.items())+''.join(f'<p><b>抖音·{esc(k)}</b>：{esc(v)}</p>' for k,v in dy.items())
 fragment=f"<section class='card' id='card-tour_scale' data-no='6'><h3>6. {esc(card['title'])}<span class='pill'>{esc(card['pillar'])}</span></h3><p class='sub'>{esc(card['subtitle'])}</p><ul class='nums'>{nums}</ul>{paras}<div class='lock'><b>口径边界</b><p>{esc(sep)}</p></div><details class='plat'><summary>平台模板（文字）</summary>{plat}</details><p class='foot'>{esc(card['footnote'])}</p></section>"
 old=(root/PAGE).read_text('utf-8-sig');pat=r"<section class='card' id='card-tour_scale' data-no='6'>.*?</section>";page,k=re.subn(pat,lambda _:fragment,old,flags=re.S)
 if k!=1 or 'noindex,follow' not in page:raise ValueError('Unexpected share card envelope')
 page=page.replace('<title>巡演规模（分享卡）','<title>巡演与歌单档案（分享卡）')
 return {CARD:json.dumps(card,ensure_ascii=False,indent=1).encode('utf8'),FRAGMENT:fragment.encode('utf8'),PAGE:page.encode('utf8')}
def main(argv=None):
 ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args(argv);out=build(ROOT);changed=[rel for rel,b in out.items() if (ROOT/rel).read_bytes().replace(b'\r\n',b'\n')!=b]
 if a.check:print('tour fact card changed',changed);return int(bool(changed))
 for rel in changed:
  p=ROOT/rel
  if p.is_symlink() or not p.resolve().is_relative_to(ROOT.resolve()):raise ValueError('unsafe output')
  with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:f.write(out[rel]);tmp=Path(f.name)
  os.replace(tmp,p)
 print('tour fact card refreshed',len(changed));return 0
if __name__=='__main__':raise SystemExit(main())
