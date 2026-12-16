# -*- coding: utf-8 -*-
"""10 个主口径触点：前后各 2 秒的 voiced 占比 + 后段低能量时长 -> 收尾三类。"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

OUT = Path(r'D:\wx409.github.io\_work\ending')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'ending.log'
LOG.write_text('', encoding='utf-8')

per65 = pd.read_csv(r'D:\wx409.github.io\_work\run65\per_song_final_65.csv')
path_map = {}
for i, r in per65.iterrows():
    path_map[r['song']] = (Path(r'D:\wx409.github.io\_work\run65\想游泳的星_16k.wav')
                           if r['song'] == '想游泳的星'
                           else Path(r'D:\wx409.github.io\_work\run64') / ('%02d.wav' % (i + 1)))

df = pd.read_csv(r'D:\wx409.github.io\_work\run65\all_touches_65.csv')
main = df[df['tier'] == 'main'].copy()

rows = []
for _, r in main.iterrows():
    p = path_map[r['song']]
    sr = sf.info(str(p)).samplerate
    t = float(r['t_start'])
    s = max(0.0, t - 2.0)
    x, sr = sf.read(str(p), start=int(s * sr), frames=int(4.0 * sr), dtype='float64', always_2d=True)
    x = x.mean(axis=1).astype(np.float32)
    f0, per = touch_map.crepe(x, 'viterbi', device='cuda', log=LOG)
    ok = (per > 0.55) & np.isfinite(f0) & (f0 > 0)
    before = float(np.mean(ok[:200]))
    after = float(np.mean(ok[200:]))
    # 能量包络：50ms 帧
    n = 800
    nf = len(x) // n
    rms = np.array([np.sqrt(np.mean(x[i * n:(i + 1) * n].astype(np.float64) ** 2)) for i in range(nf)])
    med = float(np.median(rms))
    thr = med * 10 ** (-20 / 20)
    low = rms < thr
    # 后 2 秒（从第 2 秒起）最长低能量连续段
    seg = low[40:]
    best = cur = 0
    for v in seg:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    after_rest_s = best * 0.05
    if after_rest_s >= 0.4:
        cls = '句尾收住'
    elif before >= 0.5 and after >= 0.5:
        cls = '前后都在唱'
    else:
        cls = '句中经过'
    rows.append(dict(song=r['song'], t_start=t, dur_s=float(r['dur_s']),
                     median_hz=float(r['median_hz']), before_voiced=round(before, 3),
                     after_voiced=round(after, 3), after_rest_s=round(after_rest_s, 2),
                     ending=cls))

out = pd.DataFrame(rows)
out.to_csv(OUT / 'ending_table.csv', index=False, encoding='utf-8-sig')
print(out.to_string(index=False))
from collections import Counter
print('CLASS', dict(Counter(out['ending'])))
