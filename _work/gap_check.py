# -*- coding: utf-8 -*-
"""钉死两处：205.3s 低音前的 unvoiced 断点长度；160.1s 的 viterbi 轨迹。"""
import sys
import numpy as np
import soundfile as sf
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins
from torchcrepe.core import periodicity

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast

P = r'D:\wx409.github.io\_work\ctl\qq_mtyy_vocals16.wav'
x, sr = sf.read(P, dtype='float32')
x = x.mean(axis=1) if x.ndim > 1 else x


def frames(a, b):
    seg = x[int(a * sr):int(b * sr)]
    audio = torch.tensor(seg).unsqueeze(0)
    with torch.no_grad():
        pieces = []
        for f in torchcrepe.preprocess(audio, sr, None, 512, 'cuda', True):
            p = torchcrepe.infer(f, 'full', 'cuda', embed=False)
            pieces.append(p.reshape(audio.size(0), -1, torchcrepe.PITCH_BINS).transpose(1, 2))
        probs = torch.cat(pieces, dim=2) if len(pieces) > 1 else pieces[0]
    minidx = int(frequency_to_bins(torch.tensor(45.)))
    maxidx = int(frequency_to_bins(torch.tensor(400.), torch.ceil))
    probs[:, :minidx] = -float('inf')
    probs[:, maxidx:] = -float('inf')
    bins, f0 = viterbi_fast.viterbi(probs)
    per = periodicity(probs, bins)
    return f0.cpu().numpy()[0], per.cpu().numpy()[0]


for a, b, lo, hi in [(204.8, 205.7, 205.05, 205.60), (159.7, 160.6, 159.90, 160.40)]:
    f0, per = frames(a, b)
    t = np.arange(len(f0)) * 0.01 + a
    print('=== %.2f-%.2f' % (a, b))
    for i in np.where((t >= lo) & (t <= hi))[0]:
        print('%.2f  f0=%6.1f  per=%.2f  %s' % (t[i], f0[i], per[i], 'OK' if per[i] > 0.55 else '.'))
