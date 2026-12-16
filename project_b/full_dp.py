# -*- coding: utf-8 -*-
"""full_dp.py —— 全矩阵 Viterbi（按 librosa.sequence.viterbi 的转移方程）

用途：作为 viterbi_fast 的 ground truth。
- 转移矩阵 360x360：max(12-|i-j|, 0)，按行归一。
- dp[t,j] = logp[t,j] + max_i (dp[t-1,i] + log trans[i,j])。
- 向量化，不用 numba；500 帧约几秒。

接口同 torchcrepe.decode.viterbi：输入 [B,360,T]，输出 (bins, pitch)。
"""
from __future__ import annotations

import torch
import torchcrepe


def viterbi_full(logits: torch.Tensor):
    if logits.dim() != 3:
        raise ValueError('expect [B, 360, T]')
    B, S, T = logits.shape
    device = logits.device
    dtype = logits.dtype

    probs = torch.softmax(logits, dim=1)
    logp = torch.log(probs.clamp_min(1e-30))

    d = torch.arange(S, device=device, dtype=dtype)
    trans = torch.clamp(12 - torch.abs(d[:, None] - d[None, :]), min=0)
    trans = trans / trans.sum(dim=1, keepdim=True).clamp_min(1e-30)
    logT = torch.log(trans.clamp_min(1e-30))

    dp = logp[:, :, 0]
    back = torch.empty((B, T, S), dtype=torch.int16, device=device)
    back[:, 0, :] = 0

    for t in range(1, T):
        cand = dp[:, :, None] + logT[None, :, :]   # [B, i, j]
        best, idx = cand.max(dim=1)                # [B, j]
        dp = logp[:, :, t] + best
        back[:, t, :] = idx.to(torch.int16)

    bins = torch.empty((B, T), dtype=torch.long, device=device)
    cur = dp.argmax(dim=1)
    for t in range(T - 1, -1, -1):
        bins[:, t] = cur
        if t > 0:
            cur = back[:, t, :].gather(1, cur.unsqueeze(1)).squeeze(1).long()

    pitch = torchcrepe.convert.bins_to_frequency(bins)
    return bins, pitch
