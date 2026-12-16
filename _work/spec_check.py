# -*- coding: utf-8 -*-
"""雷美替胺 93.27s：混音与人声轨的 40-300Hz 峰位。"""
import numpy as np
import soundfile as sf

BASE = r'E:\wx\论文素材_王晰作传\音域分析\分离_专辑\不说\雷美替胺'
FILES = [
    ('mix', BASE + r'\input_ascii.wav'),
    ('vocals', BASE + r'\htdemucs\input_ascii\vocals.wav'),
]

for name, p in FILES:
    x, sr = sf.read(p, dtype='float64', always_2d=True)
    x = x.mean(axis=1)
    a, b = int(93.0 * sr), int(93.6 * sr)
    seg = x[a:b] * np.hanning(b - a)
    n = 1 << 18
    sp = np.abs(np.fft.rfft(seg, n))
    f = np.fft.rfftfreq(n, 1 / sr)
    band = (f >= 40) & (f <= 300)
    fb, sb = f[band], sp[band]
    db = 20 * np.log10(np.maximum(sb, 1e-12) / max(sb.max(), 1e-12))
    # 局部峰
    idx = [i for i in range(1, len(sb) - 1) if sb[i] > sb[i - 1] and sb[i] >= sb[i + 1]]
    idx = sorted(idx, key=lambda i: sb[i], reverse=True)[:8]
    print('===', name, 'sr', sr)
    for i in sorted(idx):
        print('  %7.2f Hz  %6.1f dB' % (fb[i], db[i]))
