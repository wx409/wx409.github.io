# Reviewed event role; original file/directory and download history are not rewritten.
BV='BV1Q4411n78r'
TITLE='20190602 王晰《生日歌》+《两只老虎》乐华十周年家族演唱会'
NAME='[B站-雪兰沙漏]'+TITLE+'.flac'
NOTE='2019-06-02澳门乐华十周年家族演唱会；2019-06-03上传。原杭州目录仅为历史归档位置，不作6月7日杭州巡演独立证据。'
URLS=['https://k.sina.cn/article_1985593262_7659bfae01900jdc8.html','https://yule.360.com/detail/526858']
def project_index(row):
    if row.get('BV')!=BV:return row
    fname=row.get('文件') or (row.get('音频文件') or '').rsplit('\\',1)[-1]
    if fname!=NAME or (row.get('巡次'),str(row.get('日期')),row.get('城市')) not in [('一巡','20190607','杭州'),('非巡演','20190602','澳门')]:raise ValueError('reviewed archive identity drift')
    if row.get('page') not in (None,'1') or (row.get('UP') or row.get('来源')) not in ('雪兰沙漏','B站-雪兰沙漏'):raise ValueError('reviewed page/uploader drift')
    return dict(row,巡次='非巡演',日期='20190602',城市='澳门',来源日期角色='performance_date',来源上传日期='2019-06-03',来源版本说明=NOTE,可作原杭州场独立证据=False)
def project_live(row,pool,source,stage):
    if row.get('bv')!=BV:return row
    if row.get('song')!='两只老虎' or row.get('title')!=TITLE or pool.get('title')!=TITLE or pool.get('owner')!='雪兰沙漏' or pool.get('pubdate')!='2019-06-03' or source or stage:raise ValueError('reviewed archive live drift')
    return dict(row,date='2019-06-02',tour='其他演出',city='澳门',date_role='reviewed_performance_date',publication_date='2019-06-03',archive_date=None,legacy_fetched_at=row.get('fetched_at'),fetched_at=None,date_evidence_urls=URLS,identity_review_scope='素材归场；非声学或完整演唱复核')
def index_note(row):return '（'+NOTE+'）' if row.get('BV')==BV else ''

# Legacy full export recreates the workbook and would discard reviewed source rows.
def contains_reviewed_archive(xlsx):
    if not xlsx.exists():return False
    from openpyxl import load_workbook
    wb=load_workbook(xlsx,read_only=True,data_only=True)
    try:
        ws=wb['最优音频']; rows=ws.values; header=next(rows); idx={k:i for i,k in enumerate(header)}
        matches=0
        for r in rows:
            if reviewed_archive_cells(r,idx):matches+=1
        if matches>1:raise ValueError('duplicate reviewed archive')
        return matches==1
    finally:wb.close()
def reviewed_archive_cells(row,idx):
    vals=lambda k: row[idx[k]] if k in idx else None
    if vals('BV')!=BV and BV not in str(vals('原始路径') or ''):return False
    if vals('文件名')!=NAME:raise ValueError('reviewed archive filename drift')
    return True
