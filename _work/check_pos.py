# -*- coding: utf-8 -*-
"""在真实音频的 1 秒窗口上，对比官方 viterbi 与 viterbi_fast，并看 160s 附近的 F0。"""
import sys
import numpy as np
import soundfile as sf
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast

P = r'D:\wx409.github.io\_work\ctl\p01_vocals16.wav'
x, sr = sf.read(P, dtype='float32')
x = x.mean(axis=1) if x.ndim > 1 else x

# 159.5 - 160.5s
seg = x[int(159.5 * sr):int(160.5 * sr)]
audio = torch.tensor(seg).unsqueeze(0)

with torch.no_grad():
    pieces = []
    for frames in torchcrepe.preprocess(audio, sr, None, 512, 'cuda', True):
        p = torchcrepe.infer(frames, 'full', 'cuda', embed=False)
        pieces.append(p.reshape(audio.size(0), -1, torchcrepe.PITCH_BINS).transpose(1, 2))
    probs = torch.cat(pieces, dim=2) if len(pieces) > 1 else pieces[0]

minidx = int(frequency_to_bins(torch.tensor(45.)))
maxidx = int(frequency_to_bins(torch.tensor(400.), torch.ceil))
probs[:, :minidx] = -float('inf')
probs[:, maxidx:] = -float('inf')

print('frames', probs.shape)

t0 = __import__('time').time()
b1, f1 = torchcrepe.decode.viterbi(probs.clone())
print('official %.1fs' % (__import__('time').time() - t0))
b2, f2 = viterbi_fast.viterbi(probs.clone())
print('agree', (b1.cpu() == b2.cpu()).float().mean().item())
print('official f0 median', float(f1.median()), 'fast f0 median', float(f2.median()))
print('official bins', b1.cpu().numpy()[0][:20])
print('fast bins    ', b2.cpu().numpy()[0][:20])

per = torchcrepe.periodicity(probs, b2)
print('periodicity median', float(per.median()), 'max', float(per.max()))
