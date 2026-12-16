# -*- coding: utf-8 -*-
"""64 首低带扫描：合并 f0_touch_count 与 lowband_hit_count。"""
import csv
import json
import sys
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import lowband_scan  # noqa: E402

SRC = Path(r'D:\wx409.github.io\_work\run64')
OUT = Path(r'D:\wx409.github.io\_work\lowband')
OUT.mkdir(parents=True, exist_ok=True)

per = list(csv.DictReader(open(SRC / 'per_song.csv', encoding='utf-8-sig')))
counts = []
for i, r in enumerate(per, 1):
    wav = SRC / ('%02d.wav' % i)
    res = lowband_scan.scan(wav)
    res['song'] = r['song']
    res['album'] = r['album']
    (OUT / ('%02d.json' % i)).write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                         encoding='utf-8')
    counts.append(res['n_hits'])
    print('%02d/%d %s lowband=%d' % (i, len(per), r['song'], res['n_hits']), flush=True)

for r, c in zip(per, counts):
    r['f0_touch_count'] = r['n']
    r['lowband_hit_count'] = c

with open(OUT / 'per_song_final.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(per[0].keys()))
    w.writeheader(); w.writerows(per)

from collections import Counter
bins = Counter()
for c in counts:
    bins['0' if c == 0 else ('1' if c == 1 else ('2' if c == 2 else '3+'))] += 1
print('DIST', dict(bins), flush=True)

zero = [(r['song'], c) for r, c in zip(per, counts) if int(r['n']) == 0]
still = [s for s, c in zero if c == 0]
print('zero_f0', len(zero), 'still_zero_after_lowband', len(still), flush=True)
print('still', still, flush=True)
print('DONE', flush=True)
