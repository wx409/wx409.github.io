# -*- coding: utf-8 -*-
"""每窗协变量：low_share（C3/C2/C#3）、f0_median、rms_dbfs。
F0 与 touch_map 同参数：viterbi_fast、fmin45/fmax400、per>0.55。
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

SPR = Path(r'D:\wx409.github.io\_work\spr65')
RUN64 = Path(r'D:\wx409.github.io\_work\run64')
XIANG = Path(r'D:\wx409.github.io\_work\run65\想游泳的星_16k.wav')
OUT = Path(r'D:\wx409.github.io\_work\spr_reg')
LOG = OUT / 'f0.log'
LOG.write_text('', encoding='utf-8')

per65 = pd.read_csv(r'D:\wx409.github.io\_work\run65\per_song_final_65.csv')
path_map = {}
for i, r in per65.iterrows():
    path_map[r['song']] = XIANG if r['song'] == '想游泳的星' else RUN64 / ('%02d.wav' % (i + 1))

win = pd.read_csv(SPR / 'per_window.csv')
rows = []
for n, r in win.iterrows():
    p = path_map.get(r['song'])
    if p is None:
        continue
    sr = sf.info(str(p)).samplerate
    s = float(r['t_start'])
    x, sr = sf.read(str(p), start=int(s * sr), frames=int(30 * sr), dtype='float64', always_2d=True)
    x = x.mean(axis=1).astype(np.float32)
    f0, per = touch_map.crepe(x, 'viterbi', device='cuda', log=LOG)
    ok = (per > 0.55) & np.isfinite(f0) & (f0 > 0)
    nv = int(ok.sum())
    if nv == 0:
        continue
    rec = dict(r)
    rec['low_share_c3'] = float(np.mean(f0[ok] < 130.81))
    rec['low_share_c2'] = float(np.mean(f0[ok] < 65.41))
    rec['low_share_cs3'] = float(np.mean(f0[ok] < 138.59))
    rec['f0_median'] = float(np.median(f0[ok]))
    rec['voiced_frac'] = float(nv / len(f0))
    rec['rms_dbfs'] = float(20 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12))
    rows.append(rec)
    if n % 50 == 0:
        print(n, '/', len(win), flush=True)

df = pd.DataFrame(rows)
df.to_csv(OUT / 'per_window_enriched.csv', index=False, encoding='utf-8-sig')
print('rows', len(df), 'songs', df['song'].nunique(), flush=True)
print('DONE', flush=True)
