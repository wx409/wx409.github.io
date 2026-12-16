# -*- coding: utf-8 -*-
import csv

P = r'E:\wx\论文素材_王晰作传\音域分析\录音室低音事件_CREPE_20261206.csv'
rows = list(csv.DictReader(open(P, encoding='utf-8-sig')))
print('rows', len(rows), 'cols', list(rows[0].keys()))
c = []
for r in rows:
    try:
        hz = float(r['low_hz']); dur = float(r['low_dur'])
    except (ValueError, TypeError, KeyError):
        continue
    if hz < 70 and dur >= 0.2:
        c.append(r)
print('candidates', len(c))
for r in c:
    print('%-22s | %-18s | %-24s | %5.1fHz | %7.2fs | %4.2fs | suspect=%s | n=%s'
          % (r['song'], r['album'], r['stem'], float(r['low_hz']), float(r['low_time']),
             float(r['low_dur']), r['low_suspect'], r['event_count']))
