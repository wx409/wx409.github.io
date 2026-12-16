# -*- coding: utf-8 -*-
"""音区效应 vs 算术效应：观测斜率（dB/octave） vs 合成基线斜率，差值 + CI。"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
from spr_ltas import _synth, ltas, metrics_from_ltas  # noqa: E402

OUT = Path(r'D:\wx409.github.io\_work\spr_reg')
df = pd.read_csv(OUT / 'per_window_enriched.csv')
df = df[(df['mode'] == '唱')].dropna(subset=['spr_db', 'f0_median', 'rms_dbfs']).copy()
df['log2_f0'] = np.log2(df['f0_median'])
df['song_id'] = df['album'] + '|' + df['song']
print('obs', len(df), 'songs', df['song_id'].nunique(), 'f0 range %.1f-%.1f' % (
    df['f0_median'].min(), df['f0_median'].max()))

m = smf.mixedlm('spr_db ~ log2_f0 + rms_dbfs', df, groups=df['album'], re_formula='~1',
                vc_formula={'song': '0 + C(song_id)'}).fit()
ci = m.conf_int()
coef = float(m.params['log2_f0'])
lo, hi = float(ci.loc['log2_f0', 0]), float(ci.loc['log2_f0', 1])
print(m.summary())
print('OBS slope %.4f dB/octave CI [%.4f, %.4f] p=%.4g' % (
    coef, lo, hi, m.pvalues['log2_f0']))
print('rms coef %.4f CI [%.4f, %.4f]' % (
    m.params['rms_dbfs'], ci.loc['rms_dbfs', 0], ci.loc['rms_dbfs', 1]))

# 合成：固定共振峰，F0 序列
FORMANTS = [(500, 6), (1500, 4), (2500, 2)]
F0S = [60, 90, 120, 180, 240, 320]
rows = []
for f0 in F0S:
    y, sr = _synth(f0, FORMANTS, dur=6.0)
    f, p = ltas(y, sr)
    met = metrics_from_ltas(f, p)
    rows.append(dict(f0_hz=f0, log2_f0=np.log2(f0), spr_db=met.get('spr_db'),
                     alpha_ratio_db=met.get('alpha_ratio_db'),
                     sf_peak_hz=met.get('sf_peak_hz')))
syn = pd.DataFrame(rows)
syn.to_csv(OUT / 'synthetic_baseline.csv', index=False, encoding='utf-8-sig')
slope, intercept = np.polyfit(syn['log2_f0'], syn['spr_db'], 1)
pred = np.polyval([slope, intercept], syn['log2_f0'])
ss_res = float(np.sum((syn['spr_db'] - pred) ** 2))
ss_tot = float(np.sum((syn['spr_db'] - syn['spr_db'].mean()) ** 2))
r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
print('SYN slope %.4f dB/octave  R2=%.4f' % (slope, r2))
print(syn.to_string(index=False))

diff = coef - slope
dlo, dhi = lo - slope, hi - slope
print('DIFF %.4f dB/octave CI [%.4f, %.4f]' % (diff, dlo, dhi))

# 低音端方向：320 -> 120Hz 的实际变化
mult = float(np.log2(120) - np.log2(320))
delta_obs = coef * mult
delta_obs_lo = hi * mult
delta_obs_hi = lo * mult
delta_syn = float(syn.loc[syn['f0_hz'] == 120, 'spr_db'].iloc[0]
                  - syn.loc[syn['f0_hz'] == 320, 'spr_db'].iloc[0])
low_delta = delta_obs - delta_syn
low_lo = delta_obs_lo - delta_syn
low_hi = delta_obs_hi - delta_syn
direction = 'observed_darker' if low_delta < 0 else 'observed_brighter'
print('320->120: obs %.2f dB [%.2f, %.2f], syn %.2f dB, low_delta %.2f [%.2f, %.2f] %s' % (
    delta_obs, delta_obs_lo, delta_obs_hi, delta_syn, low_delta, low_lo, low_hi, direction))

summary = dict(n_obs=int(len(df)), n_song=int(df['song_id'].nunique()),
               obs=dict(coef=coef, lo=lo, hi=hi, p=float(m.pvalues['log2_f0'])),
               rms=dict(coef=float(m.params['rms_dbfs']),
                        lo=float(ci.loc['rms_dbfs', 0]), hi=float(ci.loc['rms_dbfs', 1])),
               syn=dict(slope=float(slope), intercept=float(intercept), r2=r2,
                        f0s=F0S),
               diff=dict(value=float(diff), lo=float(dlo), hi=float(dhi),
                         significant=bool(dlo > 0 or dhi < 0)),
               low_f0=dict(mult=mult, obs=float(delta_obs), obs_lo=float(delta_obs_lo),
                           obs_hi=float(delta_obs_hi), syn=float(delta_syn),
                           delta=float(low_delta), lo=float(low_lo), hi=float(low_hi),
                           direction=direction))
json.dump(summary, open(OUT / 'register_vs_arithmetic.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('DONE')
