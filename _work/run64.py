# -*- coding: utf-8 -*-
"""64 首王晰录音室曲目：touch_map（GAP_TOL=10, HIGH_HOLD=15）+ entry_type 分型。"""
import csv
import json
import os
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

CSV = r'D:\wx409.github.io\_work\corpus72_fixed.csv'
OUT = Path(r'D:\wx409.github.io\_work\run64')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'run.log'
LOG.write_text('', encoding='utf-8')

rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig')))
tracks = [dict(song=r['song'], album=r['album'], low_note=r['low_note'],
               src=r['vocals_path']) for r in rows if r['vocals'] == '有']
tracks.append(dict(song='静止了的夜晚', album='重游往昔', low_note='B1',
                   src=r'D:\wx409.github.io\_work\ctl\jingzhi_vocals16.wav'))
print('tracks', len(tracks), flush=True)


def to16(src, dst):
    x, sr = sf.read(src, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    if sr != 16000:
        g = gcd(16000, sr)
        x = ss.resample_poly(x, 16000 // g, sr // g)
    sf.write(dst, np.asarray(x, dtype=np.float32), 16000, subtype='PCM_16')


per_song = []
all_touches = []
for i, t in enumerate(tracks, 1):
    wav = OUT / ('%02d.wav' % i)
    if not wav.exists():
        to16(t['src'], wav)
    res = touch_map.analyze(wav, 'viterbi', LOG, device='cuda')
    res['song'] = t['song']
    res['album'] = t['album']
    res['low_note_legacy'] = t['low_note']
    (OUT / ('%02d.json' % i)).write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')

    for d in res['touches']:
        all_touches.append(dict(
            song=t['song'], album=t['album'], t_start=d['t_start'], dur_s=d['dur_s'],
            median_hz=d['median_hz'], min_hz=d['min_hz'], entry_type=d['entry_type'],
            tier=d['tier'], jump_in_semi=d['jump_in_semi'],
            connected_tight=(d['connected_in_tight'] or d['connected_out_tight']),
            low_band_hit=False))

    row = dict(song=t['song'], album=t['album'], dur=res['duration_s'],
               n=res['n_touches'], main=res['n_main'], sec=res['n_secondary'],
               other=res['n_other'], xiata=res['n_xiata'], huaru=res['n_huaru'],
               none=res['n_none'])
    per_song.append(row)
    print('%02d/%d %s  n=%d 下探=%d 滑入=%d 无=%d' % (
        i, len(tracks), t['song'], res['n_touches'], res['n_xiata'],
        res['n_huaru'], res['n_none']), flush=True)

with open(OUT / 'per_song.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(per_song[0].keys()))
    w.writeheader()
    w.writerows(per_song)

with open(OUT / 'all_touches.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(all_touches[0].keys()) if all_touches else
                       ['song', 'album', 't_start', 'dur_s', 'median_hz', 'min_hz',
                        'entry_type', 'tier', 'jump_in_semi', 'connected_tight', 'low_band_hit'])
    w.writeheader()
    w.writerows(all_touches)

summary = dict(
    tracks=len(tracks),
    touches=sum(r['n'] for r in per_song),
    main=sum(r['main'] for r in per_song),
    secondary=sum(r['sec'] for r in per_song),
    other=sum(r['other'] for r in per_song),
    xiata=sum(r['xiata'] for r in per_song),
    huaru=sum(r['huaru'] for r in per_song),
    none=sum(r['none'] for r in per_song),
)
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                  encoding='utf-8')
print('SUMMARY', summary, flush=True)
print('DONE', flush=True)
