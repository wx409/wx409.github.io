# Exact reviewed candidate association; not a global song-name substring rule.
import copy
BV='BV1wvJP6eE5M'
TITLE='王晰【情网】轻易就被你困在网中央【4k字幕】王晰回个人巡回音乐会重庆站20260613'
STATUS='误关联（留档）'
NOTE='该检索名不对应本条素材的独立歌曲记录，不作《你》的演出或测量证据。对应已登记曲目为《情网》。'
AUDIO_REL=r'你\重庆20260613_BV1wvJP6eE5M.m4a'
def project_ledger(row,pool,source,stage):
    if (row['song'],row['bv'])!=('你',BV):return row
    if not (row['title']==pool['title']==source['title']==TITLE and pool['match']=='你' and pool['bv']==source['bv']==BV and source['song']=='情网' and source['pubdate']==pool['pubdate']=='2026-06-14' and len(stage)==1 and stage[0]['bv']==BV and stage[0]['title']==TITLE and stage[0]['song']=='情网' and stage[0]['date']=='2026-06-13'):raise ValueError('reviewed relation drift')
    r=dict(row);r.update(association_status='erroneous_candidate_song_match',eligible_as_performance_evidence=False,verified_song='情网',date=pool['pubdate'],date_role='publication_date',tour='',city='',audio=None,separated=False,has_f0=False,metrics=[],grade='不作此曲证据',status=STATUS,association_note=NOTE);return r

def annotate_audio(item):
    if item.get('src')=='场次音频' and item.get('rel')==AUDIO_REL:
        if item.get('name')!='重庆20260613_BV1wvJP6eE5M.m4a' or item.get('date8')!='20260613':raise ValueError('reviewed audio drift')
        return dict(item,association_status='erroneous_candidate_song_match',eligible_as_performance_evidence=False,association_note=NOTE)
    return item

def audio_note(item):return '（'+NOTE+'）' if item.get('association_status')=='erroneous_candidate_song_match' else ''
def audio_appendix(shows):
    a=[x for s in shows for x in s['files'] if x.get('association_status')=='erroneous_candidate_song_match']
    if not a:return []
    return ['', '## 素材关联核验（原文件保留）', '', *[f"- {BV}：检索目录中的《你》关联已撤回；{NOTE}" for x in a], '']

def annotate_nightly(doc):
    for run in doc['runs']:
        for x in run['songs']:
            if (x.get('song'),x.get('bv'))==('你',BV):x.update(association_status='erroneous_candidate_song_match',eligible_as_performance_evidence=False,association_note=NOTE)
    return doc
