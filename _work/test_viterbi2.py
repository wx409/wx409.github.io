# -*- coding: utf-8 -*-
"""用暴力全矩阵 DP 作为参考，验证 viterbi_fast 的路径一致性（小 T）。"""
import time
import numpy as np
import torch
import torchcrepe
from torchcrepe.convert import frequency_to_bins
import sys
sys.path.insert(0, r'D:\wx409.github.io\project_b')
import viterbi_fast


def ref_viterbi(logits):
    # logits [B,360,T] -> bins [B,T]
    x = logits.detach().cpu().numpy()
    B, S, T = x.shape
    z = x - x.max(axis=1, keepdims=True)
    p = np.exp(z)
    p = p / p.sum(axis=1, keepdims=True)
    logp = np.log(np.clip(p, 1e-30, None))
    d = np.arange(S)
    trans = np.maximum(12 - np.abs(d[:, None] - d[None, :]), 0).astype(np.float64)
    trans = trans / trans.sum(axis=1, keepdims=True)
    logT = np.log(np.clip(trans, 1e-30, None))
    dp = logp[:, :, 0].copy()
    back = np.zeros((B, T, S), dtype=np.int16)
    for t in range(1, T):
        cand = dp[:, :, None] + logT[None, :, :]   # [B,i,j]
        idx = cand.argmax(axis=1)                  # [B,j]
        dp = logp[:, :, t] + cand.max(axis=1)
        back[:, t, :] = idx
    bins = np.zeros((B, T), dtype=np.int64)
    cur = dp.argmax(axis=1)
    for t in range(T - 1, -1, -1):
        bins[:, t] = cur
        if t > 0:
            cur = back[:, t, :][np.arange(B), cur]
    return bins


def make(T):
    torch.manual_seed(0)
    x = torch.randn(1, 360, T)
    minidx = int(frequency_to_bins(torch.tensor(45.)))
    maxidx = int(frequency_to_bins(torch.tensor(400.), torch.ceil))
    x[:, :minidx] = -float('inf')
    x[:, maxidx:] = -float('inf')
    return x


for T in (8, 20, 60):
    x = make(T)
    r = ref_viterbi(x)
    b, _ = viterbi_fast.viterbi(x.cuda())
    b = b.cpu().numpy()
    same = (r == b).mean()
    print('T=%d agreement %.4f  maxdiff %d' % (T, same, int(np.abs(r - b).max())))

# 速度：30 秒块 = 3000 帧
x = make(3000)
t0 = time.time()
b, _ = viterbi_fast.viterbi(x.cuda())
torch.cuda.synchronize()
print('T=3000 fast viterbi %.2fs' % (time.time() - t0))
