# -*- coding: utf-8 -*-
"""mixedlm 修正：re_formula='~1' 加专辑随机截距；读已生成的 per_window.csv。"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

OUT = Path(r'D:\wx409.github.io\_work\spr65')
df = pd.read_csv(OUT / 'per_window.csv')
df = df.dropna(subset=['spr_db']).copy()
df['song_id'] = df['album'] + '|' + df['song']

print('obs', len(df), 'songs', df['song_id'].nunique(), 'albums', df['album'].nunique())

md = smf.mixedlm('spr_db ~ 1', df, groups=df['album'], re_formula='~1',
                 vc_formula={'song': '0 + C(song_id)'}).fit()
print(md.summary())

v_album = float(md.cov_re.iloc[0, 0])
v_song = float(np.asarray(md.vcomp).ravel()[0])
v_resid = float(md.scale)
tot = v_album + v_song + v_resid
print('VAR album=%.4f song=%.4f resid=%.4f total=%.4f' % (v_album, v_song, v_resid, tot))
print('ICC album=%.3f song=%.3f resid=%.3f' % (v_album / tot, v_song / tot, v_resid / tot))

per = pd.read_csv(OUT / 'per_song.csv')
vals = per['spr_db'].dropna().astype(float).tolist()
peaks = per['sf_peak_hz'].dropna().astype(float).tolist()


def q(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


print('SPR n=%d median=%.2f IQR=%.2f..%.2f min=%.2f max=%.2f' % (
    len(vals), np.median(vals), q(vals, .25), q(vals, .75), min(vals), max(vals)))
print('PEAK n=%d median=%.1f IQR=%.1f..%.1f min=%.1f max=%.1f' % (
    len(peaks), np.median(peaks), q(peaks, .25), q(peaks, .75), min(peaks), max(peaks)))

summary = dict(n_song=len(per), n_window=len(df), n_obs=int(len(df)),
               n_album=int(df['album'].nunique()),
               var=dict(album=v_album, song=v_song, resid=v_resid, total=tot),
               icc=dict(album=v_album / tot, song=v_song / tot, resid=v_resid / tot),
               spr=dict(n=len(vals), median=float(np.median(vals)),
                        q25=float(q(vals, .25)), q75=float(q(vals, .75)),
                        min=float(min(vals)), max=float(max(vals))),
               peak=dict(n=len(peaks), median=float(np.median(peaks)),
                         q25=float(q(peaks, .25)), q75=float(q(peaks, .75)),
                         min=float(min(peaks)), max=float(max(peaks))))
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                  encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False, indent=1))
print('DONE')
