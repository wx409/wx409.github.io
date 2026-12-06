# -*- coding: utf-8 -*-
"""看 QQ 正例 205s 附近的逐帧 F0 / periodicity。"""
import sys
import numpy as np
import soundfile as sf
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast

P = r'D:\wx409.github.io\_work\ctl\qq_mtyy_vocals16.wav'
x, sr = sf.read(P, dtype='float32')
x = x.mean(axis=1) if x.ndim > 1 else x

for a, b in [(200, 212), (156, 164), (84, 90)]:
    seg = x[int(a * sr):int(b * sr)]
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
    bins, f0 = viterbi_fast.viterbi(probs)
    from torchcrepe.core import periodicity
    per = periodicity(probs, bins)
    f0 = f0.cpu().numpy()[0]
    per = per.cpu().numpy()[0]
    print('=== %d-%ds  frames=%d  voiced(per>0.55)=%.3f' % (a, b, len(f0), (per > 0.55).mean()))
    # 只打印 205s 附近或低音帧
    t = np.arange(len(f0)) * 0.01 + a
    sel = (t >= a + 3) & (t <= a + 7)
    for i in np.where(sel)[0][::10]:
        print('%.2f  f0=%6.1f  per=%.2f  ok=%s' % (t[i], f0[i], per[i], per[i] > 0.55))
