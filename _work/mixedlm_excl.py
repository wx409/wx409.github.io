# -*- coding: utf-8 -*-
"""列出 说/不确定 窗口，并在排除后重拟合 mixedlm。"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

OUT = Path(r'D:\wx409.github.io\_work\spr65')
df = pd.read_csv(OUT / 'per_window.csv').dropna(subset=['spr_db']).copy()
bad = df[df['mode'] != '唱'][['song', 'album', 'window_index', 'mode', 'long_run_frac', 'spr_db']]
print('非唱窗口:')
print(bad.to_string(index=False))

df2 = df[df['mode'] == '唱'].copy()
df2['song_id'] = df2['album'] + '|' + df2['song']
md = smf.mixedlm('spr_db ~ 1', df2, groups=df2['album'], re_formula='~1',
                 vc_formula={'song': '0 + C(song_id)'}).fit()
v_album = float(md.cov_re.iloc[0, 0]); v_song = float(np.asarray(md.vcomp).ravel()[0]); v_resid = float(md.scale)
tot = v_album + v_song + v_resid
print('EXCL n_obs=%d n_song=%d' % (len(df2), df2['song_id'].nunique()))
print('VAR album=%.4f song=%.4f resid=%.4f total=%.4f' % (v_album, v_song, v_resid, tot))
print('ICC album=%.3f song=%.3f resid=%.3f' % (v_album / tot, v_song / tot, v_resid / tot))
(OUT / 'excluded_windows.csv').write_text(bad.to_csv(index=False), encoding='utf-8-sig')
json.dump(dict(n_obs=int(len(df2)), n_song=int(df2['song_id'].nunique()),
               var=dict(album=v_album, song=v_song, resid=v_resid, total=tot),
               icc=dict(album=v_album / tot, song=v_song / tot, resid=v_resid / tot)),
          open(OUT / 'summary_excl.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
