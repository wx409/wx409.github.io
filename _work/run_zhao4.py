# -*- coding: utf-8 -*-
"""赵鹏录音室 4 首：个案读数（不做组间）。"""
import csv
import json
import sys
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal as ss

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

touch_map.GAP_TOL = 10
touch_map.HIGH_HOLD_FRAMES = 15

SRC = r'D:\wx409.github.io\_work\corpus_single_id3.csv'
OUT = Path(r'D:\wx409.github.io\_work\zhao4')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'zhao4.log'
LOG.write_text('', encoding='utf-8')

rows = [r for r in csv.DictReader(open(SRC, encoding='utf-8-sig'))
        if r['subject'] == '赵鹏' and r['vocals'] == '有']
print('rows', len(rows), flush=True)


def to16(src, dst):
    x, sr = sf.read(src, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    if sr != 16000:
        g = gcd(16000, sr)
        x = ss.resample_poly(x, 16000 // g, sr // g)
    sf.write(dst, np.asarray(x, dtype=np.float32), 16000, subtype='PCM_16')


def pick(res):
    ts = res['touches']
    if not ts:
        return None
    main = [t for t in ts if t['tier'] == 'main']
    return min(main if main else ts, key=lambda t: t['median_hz'])


for i, r in enumerate(rows, 1):
    wav = OUT / ('%02d.wav' % i)
    to16(r['vocals_path'], wav)
    res = touch_map.analyze(wav, 'viterbi', LOG, device='cuda')
    (OUT / ('%02d.json' % i)).write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                         encoding='utf-8')
    t = pick(res)
    print('%s | n=%d | %s' % (
        r['song'], res['n_touches'],
        ('%.2fs %.2fs %.1fHz jump=%s %s' % (t['t_start'], t['dur_s'], t['median_hz'],
         t['jump_in_semi'], t['entry_type'])) if t else 'none'), flush=True)
print('DONE', flush=True)
