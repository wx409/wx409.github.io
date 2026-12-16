# -*- coding: utf-8 -*-
"""8 对同曲现场：16 个文件重跑 demucs，输出 16k 人声轨。"""
import json
import os
import shutil
from math import gcd

os.environ['HF_HUB_OFFLINE'] = '1'

import numpy as np
import soundfile as sf
from scipy import signal as ss
import demucs.api

BASE = r'E:\wx\论文素材_王晰作传\音域分析\场次音频'
OUT = r'D:\wx409.github.io\_work\live'
os.makedirs(OUT, exist_ok=True)

PAIRS = [
    ('莫斯科郊外的晚上', r'wav_赵鹏对照\莫斯科郊外的晚上\王晰live_莫斯科郊外的晚上_BV1GG41147af.wav',
     r'wav_赵鹏对照_赵鹏版\莫斯科郊外的晚上\赵鹏_莫斯科郊外的晚上_BV18L411g79o.wav'),
    ('如愿', r'wav_赵鹏对照\如愿\王晰live_如愿_BV1Ar4y1o7ny.wav',
     r'wav_赵鹏对照_赵鹏版\如愿\赵鹏_如愿_BV1mu4y197oh.wav'),
    ('晚风', r'wav_赵鹏对照\晚风\王晰live_晚风_BV1iP4y1E7z2.wav',
     r'wav_赵鹏对照_赵鹏版\晚风\赵鹏_晚风_BV1HU4y1K72R.wav'),
    ('乌兰巴托的夜晚', r'wav_赵鹏对照\乌兰巴托的夜晚\王晰live_乌兰巴托的夜晚_BV1Ct4y167VR.wav',
     r'wav_赵鹏对照_赵鹏版\乌兰巴托的夜晚\赵鹏_乌兰巴托的夜晚_BV1pt4y1f7qM.wav'),
    ('叶塞尼亚', r'wav_赵鹏对照\叶塞尼亚\王晰live_叶塞尼亚_BV1CE421w7Um.wav',
     r'wav_赵鹏对照_赵鹏版\叶塞尼亚\赵鹏_叶塞尼亚_BV1JN411V7px.wav'),
    ('一生守候', r'wav_赵鹏对照\一生守候\王晰live_一生守候_BV1Re411p7XL.wav',
     r'wav_赵鹏对照_赵鹏版\一生守候\赵鹏_一生守候_BV1tb4y1j7yh.wav'),
    ('月亮代表我的心', r'wav_赵鹏对照\月亮代表我的心\王晰live_月亮代表我的心_BV1Jt411s7Qj.wav',
     r'wav_赵鹏对照_赵鹏版\月亮代表我的心\赵鹏_月亮代表我的心_BV12z4y1j7FD.wav'),
    ('这世界那么多人', r'wav_赵鹏对照\这世界那么多人\王晰live_这世界那么多人_BV1cS4y117QZ.wav',
     r'wav_赵鹏对照_赵鹏版\这世界那么多人\赵鹏_这世界那么多人_BV1kf4y137zp.wav'),
]

sep = demucs.api.Separator(model='htdemucs', device='cuda', progress=False)
manifest = []

for i, (song, wang, zhao) in enumerate(PAIRS, 1):
    for side, rel in (('wang', wang), ('zhao', zhao)):
        src = os.path.join(BASE, rel)
        tag = 'p%02d_%s' % (i, side)
        dst = os.path.join(OUT, tag + '_src.wav')
        shutil.copyfile(src, dst)
        origin, stems = sep.separate_audio_file(dst)
        v = stems['vocals'].detach().cpu().numpy()
        sf.write(os.path.join(OUT, tag + '_voc44.wav'), v.T, sep.samplerate, subtype='PCM_16')
        x, sr = sf.read(os.path.join(OUT, tag + '_voc44.wav'), dtype='float64', always_2d=True)
        x = x.mean(axis=1)
        g = gcd(16000, sr)
        y = ss.resample_poly(x, 16000 // g, sr // g).astype('float32')
        sf.write(os.path.join(OUT, tag + '_voc16.wav'), y, 16000, subtype='PCM_16')
        manifest.append(dict(tag=tag, song=song, side=side, dur=len(y) / 16000))
        print(tag, song, side, 'dur', round(len(y) / 16000, 1), flush=True)

with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
    json.dump(manifest, f, ensure_ascii=False, indent=1)
print('DONE', len(manifest), flush=True)
