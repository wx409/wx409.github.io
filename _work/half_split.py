# -*- coding: utf-8 -*-
"""半窗重复性：每个 30s 窗劈成 [0,15] 与 [15,30]，各算 SPR；Pearson r + Spearman-Brown R。"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
from spr_ltas import ltas, metrics_from_ltas  # noqa: E402

SPR = Path(r'D:\wx409.github.io\_work\spr65')
RUN64 = Path(r'D:\wx409.github.io\_work\run64')
XIANG = Path(r'D:\wx409.github.io\_work\run65\想游泳的星_16k.wav')
OUT = Path(r'D:\wx409.github.io\_work\spr_reg')
OUT.mkdir(parents=True, exist_ok=True)

per65 = pd.read_csv(r'D:\wx409.github.io\_work\run65\per_song_final_65.csv')
path_map = {}
for i, r in per65.iterrows():
    path_map[r['song']] = XIANG if r['song'] == '想游泳的星' else RUN64 / ('%02d.wav' % (i + 1))

win = pd.read_csv(SPR / 'per_window.csv')
rows = []
for _, r in win.iterrows():
    p = path_map.get(r['song'])
    if p is None:
        continue
    sr = sf.info(str(p)).samplerate
    s = float(r['t_start'])
    x, sr = sf.read(str(p), start=int(s * sr), frames=int(30 * sr), dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    vals = []
    for a, b in ((0, 15), (15, 30)):
        seg = x[int(a * sr):int(b * sr)]
        f, pw = ltas(seg, sr)
        m = metrics_from_ltas(f, pw)
        vals.append(m.get('spr_db'))
    h1, h2 = vals
    rows.append(dict(song=r['song'], album=r['album'], window_index=int(r['window_index']),
                     mode=r['mode'], spr_db=r['spr_db'], spr_h1=h1, spr_h2=h2,
                     diff=(h1 - h2) if (h1 is not None and h2 is not None) else None))

df = pd.DataFrame(rows)
df.to_csv(OUT / 'half_split.csv', index=False, encoding='utf-8-sig')
clean = df[(df['mode'] == '唱') & df['spr_h1'].notna() & df['spr_h2'].notna()]
r = float(np.corrcoef(clean['spr_h1'], clean['spr_h2'])[0, 1])
R = 2 * r / (1 + r) if r > -1 else None
print('n_all', len(df), 'n_clean', len(clean))
print('pearson r = %.4f' % r)
print('Spearman-Brown R = %.4f' % R)
print('mean h1 %.2f h2 %.2f mean|diff| %.2f' % (
    clean['spr_h1'].mean(), clean['spr_h2'].mean(), clean['diff'].abs().mean()))
tier = 'A≥0.70' if R >= 0.70 else ('B 0.50-0.70' if R >= 0.50 else 'C<0.50')
print('TIER', tier)
json.dump(dict(n_all=len(df), n_clean=len(clean), pearson_r=r, R=R, tier=tier,
               mean_h1=float(clean['spr_h1'].mean()), mean_h2=float(clean['spr_h2'].mean()),
               mean_abs_diff=float(clean['diff'].abs().mean())),
          open(OUT / 'half_split_summary.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
