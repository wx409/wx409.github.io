# -*- coding: utf-8 -*-
"""86.73s 归案：短窗 viterbi vs argmax。"""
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

seg = x[int(85 * sr):int(89 * sr)]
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

for name, dec in [('viterbi', viterbi_fast.viterbi), ('argmax', torchcrepe.decode.argmax)]:
    bins, f0 = dec(probs.clone())
    per = periodicity(probs, bins)
    f0 = f0.cpu().numpy()[0]
    per = per.cpu().numpy()[0]
    t = np.arange(len(f0)) * 0.01 + 85
    print('===', name, 'voiced', float((per > 0.55).mean()))
    for i in np.where((t >= 86.40) & (t <= 87.20))[0]:
        print('  %.2f  f0=%6.1f  per=%.2f  %s' % (t[i], f0[i], per[i], 'OK' if per[i] > 0.55 else '.'))
