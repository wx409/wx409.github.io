# -*- coding: utf-8 -*-
"""补《想游泳的星》（09 曲目 9），并并入 65 首汇总。"""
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
import lowband_scan  # noqa: E402

touch_map.GAP_TOL = 10
touch_map.HIGH_HOLD_FRAMES = 15

SRC = r'F:\wx_htdemucs\论文素材_王晰作传\专辑_分离\6.X自选集\09 曲目 9\htdemucs\input_ascii\vocals.wav'
RUN = Path(r'D:\wx409.github.io\_work\run64')
OUT = Path(r'D:\wx409.github.io\_work\run65')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'run.log'
LOG.write_text('', encoding='utf-8')

wav = OUT / '想游泳的星_16k.wav'
x, sr = sf.read(SRC, dtype='float64', always_2d=True)
x = x.mean(axis=1)
g = gcd(16000, sr)
y = ss.resample_poly(x, 16000 // g, sr // g).astype('float32')
sf.write(wav, y, 16000, subtype='PCM_16')
print('dur', len(y) / 16000, flush=True)

res = touch_map.analyze(wav, 'viterbi', LOG, device='cuda')
res['song'] = '想游泳的星'
res['album'] = 'X自选集'
(OUT / '想游泳的星.json').write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                     encoding='utf-8')
lb = lowband_scan.scan(wav)
(OUT / '想游泳的星_lowband.json').write_text(json.dumps(lb, ensure_ascii=False, indent=2),
                                             encoding='utf-8')
print('touch n=%d main=%d 下探=%d 滑入=%d 无=%d lowband=%d' % (
    res['n_touches'], res['n_main'], res['n_xiata'], res['n_huaru'], res['n_none'],
    lb['n_hits']), flush=True)

# 合并 64 + 1
base = r'D:\wx409.github.io\_work\lowband\per_song_final.csv'
rows = list(csv.DictReader(open(base, encoding='utf-8-sig')))
rows.append(dict(song='想游泳的星', album='X自选集', dur=round(res['duration_s'], 1),
                 n=res['n_touches'], main=res['n_main'], sec=res['n_secondary'],
                 other=res['n_other'], xiata=res['n_xiata'], huaru=res['n_huaru'],
                 none=res['n_none'], f0_touch_count=res['n_touches'],
                 lowband_hit_count=lb['n_hits']))
with open(OUT / 'per_song_final_65.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)

# 触点明细
old = list(csv.DictReader(open(r'D:\wx409.github.io\_work\run64\all_touches.csv', encoding='utf-8-sig')))
new = []
for d in res['touches']:
    new.append(dict(song='想游泳的星', album='X自选集', t_start=d['t_start'], dur_s=d['dur_s'],
                    median_hz=d['median_hz'], min_hz=d['min_hz'], entry_type=d['entry_type'],
                    tier=d['tier'], jump_in_semi=d['jump_in_semi'],
                    connected_tight=(d['connected_in_tight'] or d['connected_out_tight']),
                    low_band_hit=False))
with open(OUT / 'all_touches_65.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(old[0].keys()))
    w.writeheader(); w.writerows(old + new)

summary = dict(tracks=len(rows), touches=sum(int(r['n']) for r in rows),
               main=sum(int(r['main']) for r in rows),
               secondary=sum(int(r['sec']) for r in rows),
               other=sum(int(r['other']) for r in rows),
               xiata=sum(int(r['xiata']) for r in rows),
               huaru=sum(int(r['huaru']) for r in rows),
               none=sum(int(r['none']) for r in rows))
(OUT / 'summary_65.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                     encoding='utf-8')
print('SUMMARY65', summary, flush=True)
print('DONE', flush=True)
