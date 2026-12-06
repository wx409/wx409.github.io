# -*- coding: utf-8 -*-
import time
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins

import sys
sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast


def run(T):
    torch.manual_seed(0)
    x = torch.randn(1, 360, T)
    minidx = int(frequency_to_bins(torch.tensor(45.)))
    maxidx = int(frequency_to_bins(torch.tensor(400.), torch.ceil))
    x[:, :minidx] = -float('inf')
    x[:, maxidx:] = -float('inf')

    t0 = time.time()
    b1, p1 = torchcrepe.decode.viterbi(x.clone())
    t1 = time.time()
    b2, p2 = viterbi_fast.viterbi(x.clone().cuda())
    t2 = time.time()

    same = (b1.cpu() == b2.cpu()).float().mean().item()
    print('T=%d  official %.2fs  fast %.2fs  bin agreement %.4f' % (T, t1 - t0, t2 - t1, same))
    if same < 1.0:
        d = (b1.cpu() - b2.cpu()).abs()
        print('  max bin diff', int(d.max()), 'n_diff', int((d > 0).sum()))


for T in (100, 300):
    run(T)
