# -*- coding: utf-8 -*-
"""负对照素材准备：从已分离的专辑曲目里取 6 首，
   用 input_ascii.wav - vocals.wav 重建伴奏轨（等价于 demucs 的 no_vocals），
   统一转 16k 单声道，写到 _work/ctl/。
"""
import os
import sys
import numpy as np
import soundfile as sf
from scipy import signal as ss
from math import gcd

BASE = r'E:\wx\论文素材_王晰作传\音域分析\分离_专辑'
OUT = r'D:\wx409.github.io\_work\ctl'
SR = 16000

TRACKS = [
    ('B面图景', '知晓'),
    ('B面图景', '倒叙'),
    ('歌颂', '偏执'),
    ('不说', '勿扰'),
    ('回望', '无人岛上'),
    ('歌颂', '雪地里寄不出的求救信'),
]


def load_mono16(path):
    x, sr = sf.read(path, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    if sr != SR:
        g = gcd(SR, sr)
        x = ss.resample_poly(x, SR // g, sr // g)
    return np.asarray(x, dtype=np.float32)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for i, (album, song) in enumerate(TRACKS, 1):
        d = os.path.join(BASE, album, song)
        inp = os.path.join(d, 'input_ascii.wav')
        voc = os.path.join(d, 'htdemucs', 'input_ascii', 'vocals.wav')
        if not (os.path.exists(inp) and os.path.exists(voc)):
            print('MISSING', album, song, os.path.exists(inp), os.path.exists(voc))
            # 打印该专辑下可用目录，便于修正
            ad = os.path.join(BASE, album)
            if os.path.isdir(ad):
                print('  available:', os.listdir(ad)[:20])
            continue
        a = load_mono16(inp)
        v = load_mono16(voc)
        n = min(len(a), len(v))
        a, v = a[:n], v[:n]
        r = a - v
        tag = 's%02d' % i
        sf.write(os.path.join(OUT, tag + '_vocals16.wav'), v, SR, subtype='PCM_16')
        sf.write(os.path.join(OUT, tag + '_novocals16.wav'), r, SR, subtype='PCM_16')
        rms = lambda z: 20 * np.log10(max(1e-12, float(np.sqrt(np.mean(z ** 2)))))
        rows.append((tag, album, song, n / SR, rms(v), rms(r), rms(a)))
        print('%s %s/%s dur=%.1fs rms_voc=%.1f rms_res=%.1f rms_mix=%.1f'
              % (tag, album, song, n / SR, rms(v), rms(r), rms(a)))

    import json
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump([dict(tag=t, album=a, song=s, dur=d, rms_voc=v, rms_res=r, rms_mix=m)
                   for t, a, s, d, v, r, m in rows], f, ensure_ascii=False, indent=1)
    print('done', len(rows))


if __name__ == '__main__':
    main()
