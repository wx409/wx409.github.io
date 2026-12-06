# -*- coding: utf-8 -*-
"""汇总负对照（GAP_TOL=2）与正例。"""
import glob
import json
import os

CTL = r'D:\wx409.github.io\_work\ctl'

FILES = []
for p in sorted(glob.glob(os.path.join(CTL, 's*_vocals16.json'))):
    FILES.append(('人声', p))
for p in sorted(glob.glob(os.path.join(CTL, 's*_novocals16.json'))):
    FILES.append(('伴奏', p))
FILES.append(('正例', os.path.join(CTL, 'qq_mtyy_voc.json')))
FILES.append(('正例', os.path.join(CTL, 'p01_voc.json')))

rows = []
for kind, p in FILES:
    d = json.load(open(p, encoding='utf-8'))
    ts = d['touches']
    chain = sum(1 for t in ts if t['chain_in'] > 0 or t['chain_out'] > 0)
    jumps = [t['jump_in_semi'] for t in ts if t['jump_in_semi'] is not None]
    his = [max(t['hi_run_in'], t['hi_run_out']) for t in ts]
    old = sum(1 for t in ts if t['connected_in'] or t['connected_out'])
    tight = sum(1 for t in ts if t['connected_in_tight'] or t['connected_out_tight'])
    rows.append(dict(kind=kind, name=os.path.basename(p), dur=d['duration_s'],
                     n=len(ts), chain=chain,
                     maxjump=max(jumps) if jumps else None,
                     maxhi=max(his) if his else 0,
                     old=old, tight=tight,
                     minhz=min([t['min_hz'] for t in ts], default=None)))

print('| 类型 | 文件 | 时长 | 触点 | 有链 | 最大进入跨 | 最大≥150Hz停留 | 旧连通 | 收紧后 | 最低Hz |')
print('|---|---|---|---|---|---|---|---|---|---|')
for r in rows:
    print('| %s | %s | %.0fs | %d | %d | %s | %d | %d | %d | %s |' % (
        r['kind'], r['name'].replace('_vocals16.json', '').replace('_novocals16.json', ''),
        r['dur'], r['n'], r['chain'],
        ('%.1f' % r['maxjump']) if r['maxjump'] is not None else '-',
        r['maxhi'], r['old'], r['tight'],
        ('%.1f' % r['minhz']) if r['minhz'] is not None else '-'))

print()
for kind in ('人声', '伴奏', '正例'):
    sub = [r for r in rows if r['kind'] == kind]
    print(kind, 'files=%d touches=%d old=%d tight=%d' % (
        len(sub), sum(r['n'] for r in sub), sum(r['old'] for r in sub),
        sum(r['tight'] for r in sub)))
