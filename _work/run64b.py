# -*- coding: utf-8 -*-
"""64 首重跑（只加 pre_voiced_frac 字段，供检验 B）；复用 run64 的 16k wav。"""
import csv
import json
import sys
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

touch_map.GAP_TOL = 10
touch_map.HIGH_HOLD_FRAMES = 15

CSV = r'D:\wx409.github.io\_work\corpus72_fixed.csv'
SRC = Path(r'D:\wx409.github.io\_work\run64')
OUT = Path(r'D:\wx409.github.io\_work\run64b')
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / 'run.log'
LOG.write_text('', encoding='utf-8')

rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig')))
tracks = [dict(song=r['song'], album=r['album'], low_note=r['low_note'])
          for r in rows if r['vocals'] == '有']
tracks.append(dict(song='静止了的夜晚', album='重游往昔', low_note='B1'))
print('tracks', len(tracks), flush=True)

per_song = []
all_touches = []
for i, t in enumerate(tracks, 1):
    wav = SRC / ('%02d.wav' % i)
    if not wav.exists():
        print('MISSING wav', wav, flush=True)
        continue
    res = touch_map.analyze(wav, 'viterbi', LOG, device='cuda')
    res['song'] = t['song']
    res['album'] = t['album']
    (OUT / ('%02d.json' % i)).write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')

    for d in res['touches']:
        all_touches.append(dict(
            song=t['song'], album=t['album'], t_start=d['t_start'], dur_s=d['dur_s'],
            median_hz=d['median_hz'], min_hz=d['min_hz'], entry_type=d['entry_type'],
            tier=d['tier'], jump_in_semi=d['jump_in_semi'],
            pre_voiced_frac=d['pre_voiced_frac'],
            connected_tight=(d['connected_in_tight'] or d['connected_out_tight']),
            low_band_hit=False))

    per_song.append(dict(song=t['song'], album=t['album'], dur=res['duration_s'],
                         n=res['n_touches'], main=res['n_main'], sec=res['n_secondary'],
                         other=res['n_other'], xiata=res['n_xiata'], huaru=res['n_huaru'],
                         none=res['n_none']))
    print('%02d/%d %s n=%d' % (i, len(tracks), t['song'], res['n_touches']), flush=True)

with open(OUT / 'per_song.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(per_song[0].keys()))
    w.writeheader(); w.writerows(per_song)
with open(OUT / 'all_touches.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(all_touches[0].keys()))
    w.writeheader(); w.writerows(all_touches)

summary = dict(tracks=len(tracks), touches=sum(r['n'] for r in per_song),
               main=sum(r['main'] for r in per_song),
               secondary=sum(r['sec'] for r in per_song),
               other=sum(r['other'] for r in per_song),
               xiata=sum(r['xiata'] for r in per_song),
               huaru=sum(r['huaru'] for r in per_song),
               none=sum(r['none'] for r in per_song))
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                  encoding='utf-8')
print('SUMMARY', summary, flush=True)
print('DONE', flush=True)
