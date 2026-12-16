# -*- coding: utf-8 -*-
"""留出验证：4 个已知 >=0.2s、<70Hz、王晰的事件，看新判据能否在对应时间抓到触点。"""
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

CTL = Path(r'D:\wx409.github.io\_work\ctl')
LOG = CTL / 'holdout.log'
LOG.write_text('', encoding='utf-8')

POS = [
    ('过客', r'E:\wx\lunwen_studio\sep\htdemucs\过客\vocals.wav', 67.56, 60.3, 0.34),
    ('罗辑', r'E:\wx\lunwen_studio\sep\htdemucs\罗辑\vocals.wav', 6.19, 64.4, 0.24),
    ('雷美替胺', r'E:\wx\论文素材_王晰作传\音域分析\分离_专辑\不说\雷美替胺\htdemucs\input_ascii\vocals.wav', 93.27, 64.8, 0.32),
    ('苏幕遮', r'E:\wx\lunwen_studio\sep\htdemucs\苏幕遮\vocals.wav', 203.64, 65.3, 0.20),
]

print('| 事件 | 目标时间 | 目标Hz | 目标时长 | 检出触点 | 同窗触点 | 同窗主口径 | 同窗收紧连通 | 最近触点 |')
print('|---|---|---|---|---|---|---|---|---|')

for i, (song, path, t0, hz, dur) in enumerate(POS, 1):
    x, sr = sf.read(path, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    g = gcd(16000, sr)
    y = ss.resample_poly(x, 16000 // g, sr // g).astype(np.float32)
    out = CTL / ('pos%02d_%s.wav' % (i, song))
    sf.write(out, y, 16000, subtype='PCM_16')

    res = touch_map.analyze(out, 'viterbi', LOG, device='cuda')
    ts = res['touches']
    lo, hi = t0 - 0.5, t0 + dur + 0.5
    win = [t for t in ts if not (t['t_start'] + t['dur_s'] < lo or t['t_start'] > hi)]
    main = [t for t in win if t['tier'] == 'main']
    tight = [t for t in win if t['connected_in_tight'] or t['connected_out_tight']]
    near = min(ts, key=lambda t: abs(t['t_start'] - t0)) if ts else None
    near_s = ('%.2fs/%.1fHz/%s' % (near['t_start'], near['median_hz'], near['tier'])) if near else '—'
    print('| %s | %.2fs | %.1f | %.2fs | %d | %d | %d | %d | %s |' % (
        song, t0, hz, dur, len(ts), len(win), len(main), len(tight), near_s))
    for t in win:
        print('    win: %s %.2fs %.2fs %.1fHz tight=%s' % (
            t['tier'], t['t_start'], t['dur_s'], t['median_hz'],
            t['connected_in_tight'] or t['connected_out_tight']))

print('DONE')
