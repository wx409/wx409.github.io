# -*- coding: utf-8 -*-
"""音区回归：spr_db ~ low_share + rms_dbfs，album 随机截距 + song 嵌套。
对比 M0(截距) / M1(rms) / M2(low_share+rms)，并做 C2/C#3 敏感性。
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

OUT = Path(r'D:\wx409.github.io\_work\spr_reg')
df = pd.read_csv(OUT / 'per_window_enriched.csv')
df = df[(df['mode'] == '唱')].dropna(subset=['spr_db', 'low_share_c3', 'rms_dbfs']).copy()
df['song_id'] = df['album'] + '|' + df['song']
print('obs', len(df), 'songs', df['song_id'].nunique(), 'albums', df['album'].nunique())


def fit(formula):
    return smf.mixedlm(formula, df, groups=df['album'], re_formula='~1',
                       vc_formula={'song': '0 + C(song_id)'}).fit()


def vc(m):
    return dict(album=float(m.cov_re.iloc[0, 0]),
                song=float(np.asarray(m.vcomp).ravel()[0]),
                resid=float(m.scale))


m0 = fit('spr_db ~ 1')
m1 = fit('spr_db ~ rms_dbfs')
m2 = fit('spr_db ~ low_share_c3 + rms_dbfs')
print(m2.summary())

for name, m in (('M0', m0), ('M1', m1), ('M2', m2)):
    v = vc(m)
    tot = sum(v.values())
    print('%s var album=%.3f song=%.3f resid=%.3f total=%.3f  ICC=%.1f/%.1f/%.1f%%' % (
        name, v['album'], v['song'], v['resid'], tot,
        100 * v['album'] / tot, 100 * v['song'] / tot, 100 * v['resid'] / tot))

ci = m2.conf_int()
params = m2.params
print('\nM2 coefficients:')
for k in ('low_share_c3', 'rms_dbfs'):
    print('%s coef=%.4f CI=[%.4f, %.4f] p=%.4g' % (
        k, params[k], ci.loc[k, 0], ci.loc[k, 1], m2.pvalues[k]))

# 敏感性
sens = {}
for key in ('low_share_c2', 'low_share_cs3'):
    df2 = df.dropna(subset=[key]).copy()
    mm = smf.mixedlm('spr_db ~ %s + rms_dbfs' % key, df2, groups=df2['album'],
                     re_formula='~1', vc_formula={'song': '0 + C(song_id)'}).fit()
    c = mm.conf_int()
    sens[key] = dict(coef=float(mm.params[key]), lo=float(c.loc[key, 0]),
                     hi=float(c.loc[key, 1]), p=float(mm.pvalues[key]),
                     n=int(len(df2)))
    print('SENS %s coef=%.4f CI=[%.4f, %.4f] p=%.4g' % (
        key, sens[key]['coef'], sens[key]['lo'], sens[key]['hi'], sens[key]['p']))

# 逐曲 Pearson r
rows = []
for (song, album), g in df.groupby(['song', 'album']):
    if len(g) >= 3 and g['low_share_c3'].std() > 0 and g['spr_db'].std() > 0:
        r = float(np.corrcoef(g['spr_db'], g['low_share_c3'])[0, 1])
        rows.append(dict(song=song, album=album, n=len(g), r=r))
corr = pd.DataFrame(rows)
corr.to_csv(OUT / 'per_song_corr.csv', index=False, encoding='utf-8-sig')
neg = int((corr['r'] < 0).sum())
print('\nper-song r n=%d median=%.3f negative=%d (%.1f%%) min=%.3f max=%.3f' % (
    len(corr), corr['r'].median(), neg, 100 * neg / len(corr), corr['r'].min(), corr['r'].max()))

summary = dict(n_obs=int(len(df)), n_song=int(df['song_id'].nunique()),
               n_album=int(df['album'].nunique()),
               models={k: vc(m) for k, m in (('M0', m0), ('M1', m1), ('M2', m2))},
               m2=dict(low_share=dict(coef=float(params['low_share_c3']),
                                      lo=float(ci.loc['low_share_c3', 0]),
                                      hi=float(ci.loc['low_share_c3', 1]),
                                      p=float(m2.pvalues['low_share_c3'])),
                       rms=dict(coef=float(params['rms_dbfs']),
                                lo=float(ci.loc['rms_dbfs', 0]),
                                hi=float(ci.loc['rms_dbfs', 1]),
                                p=float(m2.pvalues['rms_dbfs']))),
               sensitivity=sens,
               per_song_r=dict(n=int(len(corr)), median=float(corr['r'].median()),
                               negative=neg, neg_frac=float(neg / len(corr)),
                               min=float(corr['r'].min()), max=float(corr['r'].max())))
json.dump(summary, open(OUT / 'regression_summary.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('DONE')
