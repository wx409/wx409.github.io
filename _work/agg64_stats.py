# -*- coding: utf-8 -*-
"""64 首分型统计：中位/IQR + Cliff's delta。"""
import csv
import statistics as st

P = r'D:\wx409.github.io\_work\run64\all_touches.csv'
rows = list(csv.DictReader(open(P, encoding='utf-8-sig')))


def q(v, p):
    v = sorted(v)
    if not v:
        return None
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return '-'
    return '%.2f (%.2f–%.2f)' % (st.median(xs), q(xs, 0.25), q(xs, 0.75))


def cliff(a, b):
    if not a or not b:
        return None
    gt = sum(1 for x in a for y in b if x > y)
    lt = sum(1 for x in a for y in b if x < y)
    return (gt - lt) / (len(a) * len(b))


print('| 分型 | n | 主口径 | 时长中位(IQR) | jump_in 中位(IQR) | median_hz 中位(IQR) | min_hz 中位(IQR) |')
print('|---|---|---|---|---|---|---|')
for et in ('下探', '滑入', '无'):
    sub = [r for r in rows if r['entry_type'] == et]
    dur = [float(r['dur_s']) for r in sub]
    jump = [float(r['jump_in_semi']) for r in sub if r['jump_in_semi'] not in ('', 'None')]
    med = [float(r['median_hz']) for r in sub]
    mn = [float(r['min_hz']) for r in sub]
    print('| %s | %d | %d | %s | %s | %s | %s |' % (
        et, len(sub), sum(1 for r in sub if r['tier'] == 'main'),
        stats(dur), stats(jump), stats(med), stats(mn)))

h = [float(r['jump_in_semi']) for r in rows if r['entry_type'] == '滑入' and r['jump_in_semi'] not in ('', 'None')]
w = [float(r['jump_in_semi']) for r in rows if r['entry_type'] == '无' and r['jump_in_semi'] not in ('', 'None')]
hd = [float(r['dur_s']) for r in rows if r['entry_type'] == '滑入']
wd = [float(r['dur_s']) for r in rows if r['entry_type'] == '无']
print('\nCliff delta (滑入 vs 无): jump_in %.3f  dur %.3f' % (cliff(h, w), cliff(hd, wd)))
print('n_jump 滑入=%d 无=%d' % (len(h), len(w)))

print('\n主口径 10 个触点：')
for r in rows:
    if r['tier'] == 'main':
        print('  %-14s %6ss %5sHz %s' % (r['song'], r['t_start'], r['median_hz'], r['entry_type']))
