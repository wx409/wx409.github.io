# -*- coding: utf-8 -*-
"""合成基线敏感性：三套固定共振峰，各自的 SPR vs log2(F0) 斜率 + 320->120Hz 变化。"""
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, r'D:\wx409.github.io\project_b')
from spr_ltas import _synth, ltas, metrics_from_ltas

SETS = {
    'base_500_1500_2500': [(500, 6), (1500, 4), (2500, 2)],
    'with_sf_3000': [(500, 6), (1500, 4), (2500, 2), (3000, 14)],
    'bass_sf_2420': [(500, 6), (1500, 4), (2500, 2), (2420, 12)],
}
F0S = [60, 90, 120, 180, 240, 320]
rows = []
for name, fm in SETS.items():
    sprs = []
    for f0 in F0S:
        y, sr = _synth(f0, fm, dur=6.0)
        f, p = ltas(y, sr)
        sprs.append(metrics_from_ltas(f, p)['spr_db'])
    slope = float(np.polyfit(np.log2(F0S), sprs, 1)[0])
    i120 = F0S.index(120); i320 = F0S.index(320)
    delta = sprs[i120] - sprs[i320]
    rows.append(dict(set=name, slope_dB_per_oct=round(slope, 3),
                     delta_320_to_120_db=round(delta, 2),
                     spr120=round(sprs[i120], 2), spr320=round(sprs[i320], 2)))
    print(name, 'slope', round(slope, 3), 'delta 320->120', round(delta, 2), 'sprs', [round(x, 2) for x in sprs])

pd.DataFrame(rows).to_csv(r'D:\wx409.github.io\_work\spr_reg\synthetic_sensitivity.csv',
                          index=False, encoding='utf-8-sig')
