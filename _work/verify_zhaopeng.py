# -*- coding: utf-8 -*-
"""核实：studio_album 层是否含赵鹏；single 层赵鹏行数与 source_ref。"""
import json
import re
from collections import Counter

P = r'D:\wx409.github.io\data\vocal_measurements.json'
d = json.load(open(P, encoding='utf-8'))
rows = d['rows']

studio = [r for r in rows if r.get('layer') == 'studio_album']
single = [r for r in rows if r.get('layer') == 'single']

print('studio_album', len(studio))
print('studio source_ref 含赵鹏:', sum(1 for r in studio if '赵鹏' in str(r.get('source_ref'))))
print('studio album 含赵鹏:', sum(1 for r in studio if '赵鹏' in str(r.get('album'))))
print('studio Low C 行数:', sum(1 for r in studio if r.get('album') in ('Low C的诱惑', 'Low C的诱惑Ⅱ')))

kw = ['赵鹏', '_赵鹏', '人声低音炮', '月光森林', '闪亮的日子',
      '低音共鸣', '震撼2020', '龙源之声', '大江东去']
hits = []
for r in single:
    s = str(r.get('source_ref') or '')
    if any(k in s for k in kw):
        hits.append(r)

print('\nsingle 总行数', len(single))
print('single 命中赵鹏关键字行数', len(hits))
print('source_ref 分布:')
for k, v in Counter(str(r.get('source_ref')) for r in hits).most_common():
    print('  %-40s %d' % (k, v))
print('\n命中行:')
for r in hits:
    m = r.get('metrics') or {}
    print('  %-28s | %-24s | %s | %s' % (
        r.get('song'), r.get('source_ref'), m.get('low_note'), m.get('low_hz')))

# 全库「赵鹏」字符串出现位置
occ = Counter()
for r in rows:
    blob = ' '.join(str(r.get(k)) for k in ('song', 'version', 'source_ref', 'album'))
    if '赵鹏' in blob:
        occ[r.get('layer')] += 1
print('\n全库含「赵鹏」字符串的行，按层:', dict(occ))
