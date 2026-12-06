# -*- coding: utf-8 -*-
"""用 QQ 246.5s 原轨重跑 demucs，拿到正式正例的 vocals。"""
import os
import shutil

os.environ['HF_HUB_OFFLINE'] = '1'

import numpy as np
import soundfile as sf
import torch
import demucs.api

SRC = r'E:\wx\论文素材_王晰作传\专辑\6.X自选集\多听有益_QQ无损内录_20261206.flac'
DST = r'D:\wx409.github.io\_work\ctl\qq_mtyy.flac'
OUT = r'D:\wx409.github.io\_work\ctl\qq_mtyy_vocals.wav'

shutil.copyfile(SRC, DST)
print('copied', os.path.getsize(DST) / 1e6, 'MB')

sep = demucs.api.Separator(model='htdemucs', device='cuda', progress=False)
origin, stems = sep.separate_audio_file(DST)
print('stems', {k: tuple(v.shape) for k, v in stems.items()}, 'sr', sep.samplerate)

v = stems['vocals'].detach().cpu().numpy()
sf.write(OUT, v.T, sep.samplerate, subtype='PCM_16')
print('wrote', OUT, v.shape, 'dur', v.shape[1] / sep.samplerate)
