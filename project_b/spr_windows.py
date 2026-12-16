# -*- coding: utf-8 -*-
"""SPR 分窗（30s，不重叠，去首尾 10s）+ 65 首 + mixedlm 三层方差。

输出：
  per_window.csv   一行一窗
  per_song.csv     一行一首（窗内中位）
  ltas_curves.json 每首每窗 100Hz 分箱曲线 + 每首中位曲线
"""
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf
import statsmodels.formula.api as smf

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
from spr_ltas import ltas, metrics_from_ltas, mode_detector  # noqa: E402

RUN64 = Path(r'D:\wx409.github.io\_work\run64')
XIANG = Path(r'D:\wx409.github.io\_work\run65\想游泳的星_16k.wav')
PER65 = Path(r'D:\wx409.github.io\_work\run65\per_song_final_65.csv')
OUT = Path(r'D:\wx409.github.io\_work\spr65')
OUT.mkdir(parents=True, exist_ok=True)

WINDOW = 30.0
TRIM = 10.0
SCALARS = ['spr_db', 'alpha_ratio_db', 'sf_peak_hz', 'half_energy_hz',
           'bp_total_minus_sf_db', 'bp_min']


def analyze_windows(path):
    info = sf.info(str(path))
    dur = info.frames / info.samplerate
    start = TRIM
    end = dur - TRIM
    wins = []
    s = start
    idx = 0
    while s + WINDOW <= end + 1e-6:
        x, sr = sf.read(str(path), start=int(s * info.samplerate),
                        frames=int(WINDOW * info.samplerate), dtype='float64', always_2d=True)
        x = x.mean(axis=1)
        f, p = ltas(x, sr)
        m = metrics_from_ltas(f, p)
        md = mode_detector(x, sr)
        curve = {}
        for lo in range(0, 5000, 100):
            mm = (f >= lo) & (f < lo + 100)
            if np.any(mm):
                curve[str(lo)] = round(float(10 * np.log10(max(p[mm].mean(), 1e-20))), 2)
        rec = dict(window_index=idx, t_start=round(s, 1), used_s=round(len(x) / sr, 1))
        rec.update({k: (round(m[k], 2) if m.get(k) is not None else None) for k in SCALARS})
        rec['bp_met'] = m.get('bp_met')
        rec['mode'] = md.get('mode')
        rec['long_run_frac'] = md.get('long_run_frac')
        rec['rms_dbfs'] = round(20 * math.log10(float(np.sqrt(np.mean(x ** 2))) + 1e-12), 2)
        wins.append((rec, curve))
        idx += 1
        s += WINDOW
    return dur, wins


def main():
    per65 = list(csv.DictReader(open(PER65, encoding='utf-8-sig')))
    tracks = []
    for i, r in enumerate(per65, 1):
        if r['song'] == '想游泳的星':
            p = XIANG
        else:
            p = RUN64 / ('%02d.wav' % i)
        tracks.append(dict(song=r['song'], album=r['album'], path=p))

    win_rows, song_rows, curves = [], [], {}
    for i, t in enumerate(tracks, 1):
        dur, wins = analyze_windows(t['path'])
        if not wins:
            print('NO WINDOW', t['song'], dur, flush=True)
            continue
        modes = [w[0]['mode'] for w in wins]
        mode = max(set(modes), key=modes.count)
        curves[t['song']] = {str(w[0]['window_index']): w[1] for w in wins}
        for rec, _ in wins:
            rec.update(song=t['song'], album=t['album'])
            win_rows.append(rec)
        # 每首中位
        song = dict(song=t['song'], album=t['album'], dur=round(dur, 1), n_windows=len(wins),
                    mode=mode)
        for k in SCALARS:
            vals = [w[0][k] for w in wins if w[0].get(k) is not None]
            song[k] = round(float(np.median(vals)), 2) if vals else None
        song['bp_met_rate'] = round(float(np.mean([bool(w[0].get('bp_met')) for w in wins])), 2)
        song_rows.append(song)
        print('%02d/%d %s dur=%.0fs windows=%d mode=%s spr=%.2f' % (
            i, len(tracks), t['song'], dur, len(wins), mode, song['spr_db'] or 0), flush=True)

    # CSV
    wkeys = ['song', 'album', 'window_index', 't_start', 'used_s', 'spr_db',
             'alpha_ratio_db', 'sf_peak_hz', 'half_energy_hz', 'bp_total_minus_sf_db',
             'bp_met', 'mode', 'long_run_frac', 'rms_dbfs']
    with open(OUT / 'per_window.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=wkeys, extrasaction='ignore')
        w.writeheader(); w.writerows(win_rows)
    with open(OUT / 'per_song.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(song_rows[0].keys()))
        w.writeheader(); w.writerows(song_rows)
    (OUT / 'ltas_curves.json').write_text(json.dumps(curves, ensure_ascii=False), encoding='utf-8')

    # mode 分布
    from collections import Counter
    print('MODE_SONG', dict(Counter(s['mode'] for s in song_rows)), flush=True)
    print('MODE_WINDOW', dict(Counter(w['mode'] for w in win_rows)), flush=True)

    # mixedlm：排除 说/不确定
    df = pd.DataFrame(win_rows)
    bad = [s['song'] for s in song_rows if s['mode'] != '唱']
    print('EXCLUDED', bad, flush=True)
    df = df[~df['song'].isin(bad)].copy()
    df = df.dropna(subset=['spr_db'])
    df['song_id'] = df['album'] + '|' + df['song']
    print('N_OBS', len(df), 'N_SONG', df['song_id'].nunique(), 'N_ALBUM', df['album'].nunique(),
          flush=True)
    md = smf.mixedlm('spr_db ~ 1', df, groups=df['album'],
                     vc_formula={'song': '0 + C(song_id)'}).fit()
    v_album = float(md.cov_re.iloc[0, 0])
    v_song = float(np.asarray(md.vcomp)[0])
    v_resid = float(md.scale)
    tot = v_album + v_song + v_resid
    print('VAR album=%.4f song=%.4f resid=%.4f total=%.4f' % (v_album, v_song, v_resid, tot), flush=True)
    print('ICC album=%.3f song=%.3f resid=%.3f' % (v_album / tot, v_song / tot, v_resid / tot), flush=True)
    print(md.summary(), flush=True)

    # SPR 分布
    vals = [s['spr_db'] for s in song_rows if s['spr_db'] is not None]
    peaks = [s['sf_peak_hz'] for s in song_rows if s['sf_peak_hz'] is not None]
    def q(v, p):
        v = sorted(v); k = (len(v) - 1) * p; f = int(k); c = min(f + 1, len(v) - 1)
        return v[f] + (v[c] - v[f]) * (k - f)
    print('SPR n=%d median=%.2f IQR=%.2f..%.2f min=%.2f max=%.2f' % (
        len(vals), np.median(vals), q(vals, .25), q(vals, .75), min(vals), max(vals)), flush=True)
    print('PEAK n=%d median=%.1f IQR=%.1f..%.1f min=%.1f max=%.1f' % (
        len(peaks), np.median(peaks), q(peaks, .25), q(peaks, .75), min(peaks), max(peaks)), flush=True)

    summary = dict(n_song=len(song_rows), n_window=len(win_rows), excluded=bad,
                   n_obs=int(len(df)), n_album=int(df['album'].nunique()),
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
    print('DONE', flush=True)


if __name__ == '__main__':
    main()
