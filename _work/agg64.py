# -*- coding: utf-8 -*-
"""汇总 64 首的 entry_type / tier 分布。"""
import csv
import json
import statistics as st
from collections import Counter, defaultdict

BASE = r'D:\wx409.github.io\_work\run64'
per = list(csv.DictReader(open(BASE + r'\per_song.csv', encoding='utf-8-sig')))
touches = list(csv.DictReader(open(BASE + r'\all_touches.csv', encoding='utf-8-sig')))
summary = json.load(open(BASE + r'\summary.json', encoding='utf-8'))

print('tracks', summary['tracks'])
print('touches', summary['touches'], 'main', summary['main'],
      'secondary', summary['secondary'], 'other', summary['other'])
print('entry', '下探', summary['xiata'], '滑入', summary['huaru'], '无', summary['none'])

print('\n## 分型 × 档位')
for et in ('下探', '滑入', '无'):
    sub = [t for t in touches if t['entry_type'] == et]
    main = [t for t in sub if t['tier'] == 'main']
    sec = [t for t in sub if t['tier'] == 'secondary']
    dur = [float(t['dur_s']) for t in sub]
    jumps = [float(t['jump_in_semi']) for t in sub if t['jump_in_semi'] not in ('', 'None')]
    print('%s: n=%d main=%d sec=%d 时长中位=%.2fs 进入跨中位=%s' % (
        et, len(sub), len(main), len(sec),
        st.median(dur) if dur else 0,
        ('%.1f' % st.median(jumps)) if jumps else '-'))

print('\n## 每首触点数 Top 12')
rows = sorted(per, key=lambda r: int(r['n']), reverse=True)[:12]
for r in rows:
    print('%-16s n=%3s 下探=%3s 滑入=%3s 无=%3s' % (
        r['song'], r['n'], r['xiata'], r['huaru'], r['none']))

print('\n## 有下探触点的曲目')
for r in sorted(per, key=lambda x: int(x['xiata']), reverse=True):
    if int(r['xiata']) > 0:
        print('%-16s 下探=%s 滑入=%s 无=%s' % (r['song'], r['xiata'], r['huaru'], r['none']))

print('\n## 零触点曲目')
zero = [r['song'] for r in per if int(r['n']) == 0]
print(len(zero), zero)
