# -*- coding: utf-8 -*-
"""20 帧 spot check：205.1-205.3s，覆盖 109->61.9Hz 的下落。"""
import sys
import time

import soundfile as sf
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast

P = r'D:\wx409.github.io\_work\ctl\qq_mtyy_vocals16.wav'
x, sr = sf.read(P, dtype='float32')
x = x.mean(axis=1) if x.ndim > 1 else x

seg = x[int(205.1 * sr):int(205.3 * sr)]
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
print('frames', probs.shape, flush=True)

t0 = time.time()
b1, f1 = torchcrepe.decode.viterbi(probs.clone())
print('official %.1fs' % (time.time() - t0), flush=True)

t0 = time.time()
b2, f2 = viterbi_fast.viterbi(probs.clone())
print('fast %.1fs' % (time.time() - t0), flush=True)

same = (b1.cpu() == b2.cpu()).float().mean().item()
diff = (b1.cpu() - b2.cpu()).abs()
print('agreement %.6f  max_bin_diff %d  n_diff %d' % (
    same, int(diff.max()), int((diff > 0).sum())))
print('official bins', b1.cpu().numpy()[0].tolist())
print('fast bins    ', b2.cpu().numpy()[0].tolist())
