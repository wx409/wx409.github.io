# -*- coding: utf-8 -*-
"""检验 A：同一 labeller 跑 6 首伴奏轨，看会不会产出大量『滑入』。"""
import json
import sys
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

touch_map.GAP_TOL = 10
touch_map.HIGH_HOLD_FRAMES = 15

CTL = Path(r'D:\wx409.github.io\_work\ctl')
LOG = CTL / 'checkA.log'
LOG.write_text('', encoding='utf-8')

tot = dict(n=0, xiata=0, huaru=0, none=0)
for f in sorted(CTL.glob('s*_novocals16.wav')):
    res = touch_map.analyze(f, 'viterbi', LOG, device='cuda')
    (CTL / (f.stem + '_entryA.json')).write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    tot['n'] += res['n_touches']
    tot['xiata'] += res['n_xiata']
    tot['huaru'] += res['n_huaru']
    tot['none'] += res['n_none']
    print(f.name, 'n=%d 下探=%d 滑入=%d 无=%d' % (
        res['n_touches'], res['n_xiata'], res['n_huaru'], res['n_none']), flush=True)

print('TOTAL', tot, flush=True)
print('DONE', flush=True)
