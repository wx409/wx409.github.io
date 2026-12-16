# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r'D:\wx409.github.io\project_b')
import lowband_scan

QQ = r'D:\wx409.github.io\_work\ctl\qq_mtyy_vocals16.wav'
COMBOS = [
    dict(mid_db=3, max_rel_db=12, f0_max=66, odd_even_min=-3, max_dur=1.0),
    dict(mid_db=6, max_rel_db=8, f0_max=65, odd_even_min=-1, max_dur=1.0),
    dict(mid_db=6, max_rel_db=6, f0_max=64, odd_even_min=0, max_dur=0.8),
    dict(mid_db=9, max_rel_db=6, f0_max=64, odd_even_min=0, max_dur=0.6),
]
for c in COMBOS:
    d = lowband_scan.scan(QQ, **c)
    near = [e for e in d['events'] if (85 < e['t_start'] < 89) or (158 < e['t_start'] < 162) or (203 < e['t_start'] < 207)]
    print(c, 'hits=', d['n_hits'], 'near=', [(e['t_start'], e['dur_s'], e['f0_hz']) for e in near])
