# -*- coding: utf-8 -*-
"""补分离《静止了的夜晚》（B1 61.5 锚点）。"""
import os
import shutil

os.environ['HF_HUB_OFFLINE'] = '1'

import numpy as np
import soundfile as sf
import demucs.api
from math import gcd
from scipy import signal as ss

SRC = r'E:\wx\论文素材_王晰作传\音域分析\专辑音频\重游往昔\静止了的夜晚.mp3'
DST = r'D:\wx409.github.io\_work\ctl\jingzhi.mp3'
OUT44 = r'D:\wx409.github.io\_work\ctl\jingzhi_vocals.wav'
OUT16 = r'D:\wx409.github.io\_work\ctl\jingzhi_vocals16.wav'

shutil.copyfile(SRC, DST)
print('copied', os.path.getsize(DST) / 1e6, 'MB', flush=True)

sep = demucs.api.Separator(model='htdemucs', device='cuda', progress=False)
origin, stems = sep.separate_audio_file(DST)
v = stems['vocals'].detach().cpu().numpy()
sf.write(OUT44, v.T, sep.samplerate, subtype='PCM_16')
print('wrote 44k', v.shape, 'dur', v.shape[1] / sep.samplerate, flush=True)

x, sr = sf.read(OUT44, dtype='float64', always_2d=True)
x = x.mean(axis=1)
g = gcd(16000, sr)
y = ss.resample_poly(x, 16000 // g, sr // g).astype('float32')
sf.write(OUT16, y, 16000, subtype='PCM_16')
print('wrote 16k', len(y) / 16000, flush=True)
