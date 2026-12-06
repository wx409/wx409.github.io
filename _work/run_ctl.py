# -*- coding: utf-8 -*-
"""负对照批量：6 首人声轨 + 6 首伴奏轨，viterbi（fast）逐条跑 touch_map。"""
import glob
import json
import os
import sys
import time
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

CTL = Path(r'D:\wx409.github.io\_work\ctl')
LOG = CTL / 'batch.log'
LOG.write_text('', encoding='utf-8')

files = sorted(CTL.glob('s*_vocals16.wav')) + sorted(CTL.glob('s*_novocals16.wav'))
print('files =', len(files), flush=True)

summary = []
for f in files:
    t0 = time.time()
    res = touch_map.analyze(f, 'viterbi', LOG, device='cuda')
    out = f.with_suffix('.json')
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    ts = res['touches']
    old = sum(1 for t in ts if t['connected_in'] or t['connected_out'])
    tight = sum(1 for t in ts if t['connected_in_tight'] or t['connected_out_tight'])
    row = dict(file=f.name, dur=res['duration_s'], n=len(ts), old_conn=old,
               tight_conn=tight, secs=round(time.time() - t0, 1),
               min_hz=min([t['min_hz'] for t in ts], default=None))
    summary.append(row)
    print(row, flush=True)

with open(CTL / 'summary.json', 'w', encoding='utf-8') as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=1)
print('DONE', flush=True)
