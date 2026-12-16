# -*- coding: utf-8 -*-
"""更正语料清单：studio_album 72 行全部王晰；single 层另列赵鹏参照 8 行。"""
import csv
import json
import os
from collections import Counter

OLD = r'D:\wx409.github.io\_work\corpus72.csv'
NEW = r'D:\wx409.github.io\_work\corpus72_fixed.csv'
SINGLE = r'D:\wx409.github.io\_work\corpus_single_ref.csv'
META = r'D:\wx409.github.io\data\vocal_measurements.json'
BASE = r'E:\wx\论文素材_王晰作传\音域分析\分离_专辑'

with open(OLD, encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))

LOWC = {'Low C的诱惑', 'Low C的诱惑Ⅱ'}
for r in rows:
    if r['album'] in LOWC:
        r['subject'] = '王晰'
        r['status'] = 'keep'
        r['reason'] = '王晰录音室专辑（Low C的诱惑 / Ⅱ）'

with open(NEW, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

print('=== 72 行更正后 ===')
print('subject', dict(Counter(r['subject'] for r in rows)))
print('status ', dict(Counter(r['status'] for r in rows)))
print('vocals ', dict(Counter((r['subject'], r['vocals']) for r in rows)))

# ---- single 层赵鹏参照 ----
d = json.load(open(META, encoding='utf-8'))
single = [r for r in d['rows'] if r.get('layer') == 'single']
KW = ['赵鹏', '_赵鹏', '人声低音炮', '月光森林', '闪亮的日子',
      '低音共鸣', '震撼2020', '龙源之声', '大江东去']
hits = [r for r in single if any(k in str(r.get('source_ref') or '') for k in KW)]

by_song = Counter(str(r.get('song')) for r in single)
other = {}
for r in d['rows']:
    if r.get('layer') != 'single':
        other.setdefault(r.get('song'), set()).add(r.get('layer'))

out = []
for r in hits:
    src = str(r.get('source_ref') or '')
    song = str(r.get('song') or '')
    m = r.get('metrics') or {}
    p = os.path.join(BASE, src, song, 'htdemucs', 'input_ascii', 'vocals.wav')
    out.append(dict(
        album=src, song=song, version=r.get('version'), low_note=m.get('low_note'),
        low_hz=m.get('low_hz'), subject='赵鹏', status='reference',
        reason='赵鹏参照歌手（source_ref 命中，不进王晰主分析）',
        identity='source_ref', vocals=('有' if os.path.exists(p) else '缺'),
        vocals_path=(p if os.path.exists(p) else ''),
        other_layers=','.join(sorted(other.get(song, []))),
        dup_in_layer=(by_song[song] > 1),
    ))

with open(SINGLE, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

print('\n=== single 层赵鹏参照 ===')
print('rows', len(out), 'vocals', dict(Counter(x['vocals'] for x in out)))
for x in out:
    print('  %-14s | %-28s | %s %s | vocals=%s' % (
        x['song'], x['album'], x['low_note'], x['low_hz'], x['vocals']))
