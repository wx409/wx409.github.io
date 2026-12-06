# -*- coding: utf-8 -*-
"""把 GAP_TOL 放到 10 帧（100ms），重跑 6 首伴奏 + QQ 正例，看误报是否增加。"""
import json
import sys
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

touch_map.GAP_TOL = 10

CTL = Path(r'D:\wx409.github.io\_work\ctl')
LOG = CTL / 'gap10.log'
LOG.write_text('', encoding='utf-8')

files = sorted(CTL.glob('s*_novocals16.wav')) + [CTL / 'qq_mtyy_vocals16.wav']
for f in files:
    res = touch_map.analyze(f, 'viterbi', LOG, device='cuda')
    out = CTL / (f.stem + '_gap10.json')
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    ts = res['touches']
    old = sum(1 for t in ts if t['connected_in'] or t['connected_out'])
    tight = sum(1 for t in ts if t['connected_in_tight'] or t['connected_out_tight'])
    print(f.name, 'n=%d old=%d tight=%d' % (len(ts), old, tight), flush=True)
print('DONE', flush=True)
