# -*- coding: utf-8 -*-
"""看正例前后的 F0：是低音区连续，还是从高音掉下来。"""
import sys
import numpy as np
import soundfile as sf
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins
from torchcrepe.core import periodicity

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast

CASES = [
    ('过客', r'D:\wx409.github.io\_work\ctl\pos01_过客.wav', 65.8, 69.2),
    ('苏幕遮', r'D:\wx409.github.io\_work\ctl\pos04_苏幕遮.wav', 202.2, 205.2),
]

for name, p, a, b in CASES:
    x, sr = sf.read(p, dtype='float32')
    x = x.mean(axis=1) if x.ndim > 1 else x
    seg = x[int(a * sr):int(b * sr)]
    audio = torch.tensor(seg).unsqueeze(0)
    with torch.no_grad():
        pieces = []
        for f in torchcrepe.preprocess(audio, sr, None, 512, 'cuda', True):
            q = torchcrepe.infer(f, 'full', 'cuda', embed=False)
            pieces.append(q.reshape(audio.size(0), -1, torchcrepe.PITCH_BINS).transpose(1, 2))
        probs = torch.cat(pieces, dim=2) if len(pieces) > 1 else pieces[0]
    minidx = int(frequency_to_bins(torch.tensor(45.)))
    maxidx = int(frequency_to_bins(torch.tensor(400.), torch.ceil))
    probs[:, :minidx] = -float('inf')
    probs[:, maxidx:] = -float('inf')
    bins, f0 = viterbi_fast.viterbi(probs)
    per = periodicity(probs, bins)
    f0 = f0.cpu().numpy()[0]
    per = per.cpu().numpy()[0]
    t = np.arange(len(f0)) * 0.01 + a
    print('===', name, 'voiced %.3f' % (per > 0.55).mean())
    for i in np.where((t >= a) & (t <= b))[0][::10]:
        print('  %.2f  f0=%6.1f  per=%.2f  %s' % (t[i], f0[i], per[i], 'OK' if per[i] > 0.55 else '.'))
