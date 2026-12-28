# Reviewed event evidence roles: separate publication dates from performance nodes.
import hashlib,re
from datetime import date
from openpyxl import load_workbook
SHEET='核校六巡重庆证据角色'
EXPECTED={'2026-06-09_王晰晰哥排练':('5307992956474604','2026-06-09','promotion'), '2026-06-08_王晰今日份王':('5307624321979637','2026-06-08','promotion'), '2026-06-12_王晰晰哥排练':('5308960652919920','2026-06-12','promotion'), '2026-06-13_王晰🎤王晰回':('5309373779281157','2026-06-13','promotion'), '2026-06-14_王晰🍃王晰回':('5309673440021612','2026-06-14','after_performance')}
EXPECTED_URLS={'2026-06-09_王晰晰哥排练': 'https://weibo.com/7215995153/R3lVRral6', '2026-06-08_王晰今日份王': 'https://weibo.com/7215995153/R3cli8iZD', '2026-06-12_王晰晰哥排练': 'https://weibo.com/7215995153/R3L6FcfBu', '2026-06-13_王晰🎤王晰回': 'https://weibo.com/7215995153/R3VQZCWs5', '2026-06-14_王晰🍃王晰回': 'https://weibo.com/7215995153/R43Ek05CA'}
EVENT_ID='2026-06-13|重庆|回'
def review_roles(path,df,canonical):
    seen=set(str(x) for x in df['事件key']); present=seen & set(EXPECTED)
    if not present:return {},[]
    if present!=set(EXPECTED):raise ValueError('incomplete reviewed source keys')
    event=canonical['2026-06-13']
    if event.get('city')!='重庆' or event.get('tour')!='六巡' or event.get('theme')!='回':raise ValueError('verified event identity drift')
    wb=load_workbook(path,read_only=True,data_only=True)
    try:
        if SHEET not in wb.sheetnames:raise ValueError('missing reviewed evidence role sheet')
        rows=wb[SHEET].values; header=next(rows); reviews={}
        for row in rows:
            x=dict(zip(header,row));key=x['事件key']
            if key not in EXPECTED or key in reviews:raise ValueError('invalid review identity')
            if (str(x['源帖MID']),x['发帖日期'],x['证据角色'])!=EXPECTED[key] or (x['实际演出日期'],x['实际演出城市'],x['演出关联键'])!=('2026-06-13','重庆',EVENT_ID):raise ValueError('reviewed dates or role drift')
            if x['公开来源'] != EXPECTED_URLS[key] or not re.fullmatch('[a-f0-9]{64}',str(x['证据文本SHA256'])):raise ValueError('review proof absent')
            reviews[key]=x
        if set(reviews)!=set(EXPECTED):raise ValueError('missing reviewed key')
    finally:wb.close()
    out=[]
    for key,x in reviews.items():
        hit=df[df['事件key']==key]
        if len(hit)!=1:raise ValueError('ambiguous reviewed source row')
        r=hit.iloc[0]; txt=str(r['佐证原文'])
        if hashlib.sha256(txt.encode()).hexdigest()!=x['证据文本SHA256']:raise ValueError('source evidence text drift')
        if x['证据角色']=='promotion':
            if str(r['状态'])!='关联宣传证据（非独立演出）' or not __import__('pandas').isna(r['事件日期']) or r['城市']!='重庆' or r['长表命中']!='2026-06-13 重庆':raise ValueError('promotion must not be a performance row')
        elif str(r['事件日期'])[:10]!='2026-06-13' or r['城市']!='重庆':raise ValueError('performance record drift')
        out.append({'source_id':str(x['源帖MID']),'source_url':x['公开来源'],'publication_date':x['发帖日期'],'role':x['证据角色'],'event_id':EVENT_ID,'event_date':'2026-06-13','event_city':'重庆','scope':'宣传关联，非独立演出' if x['证据角色']=='promotion' else '演后回顾；实际演出日期独立核实'})
    return reviews,sorted(out,key=lambda x:x['publication_date'])
