# -*- coding: utf-8 -*-
"""viterbi_fast.py —— torchcrepe viterbi 的等价快速实现

背景：torchcrepe.decode.viterbi 内部用 librosa.sequence.viterbi；
本机 numba 被应用控制策略阻止，librosa 退回纯 Python，整轨要十几分钟。

本实现只做一件事：在 torch 上跑同一条带限 Viterbi。
转移矩阵与 torchcrepe 一致：band=12，权重 max(12-|d|, 0)，按行归一。

接口与 torchcrepe.decode.viterbi 相同：
    输入 logits [B, 360, T]
    输出 (bins [B, T] long, pitch [B, T] float)

用法：把它作为 decoder 传给 torchcrepe.postprocess。
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
import torchcrepe

BAND = 12


def _log_weights(device, dtype):
    d = torch.arange(-BAND, BAND + 1, device=device, dtype=dtype)
    w = torch.clamp(BAND - d.abs(), min=0)
    w = w / w.sum()
    return torch.log(w.clamp_min(1e-30))


def viterbi(logits: torch.Tensor):
    """logits: [B, 360, T] -> (bins, pitch)"""
    if logits.dim() != 3:
        raise ValueError('expect [B, 360, T], got %s' % (tuple(logits.shape),))
    B, S, T = logits.shape
    device = logits.device
    dtype = logits.dtype

    probs = torch.softmax(logits, dim=1)
    logp = torch.log(probs.clamp_min(1e-30))
    logw = _log_weights(device, dtype)

    dp = logp[:, :, 0]
    back = torch.empty((B, T, S), dtype=torch.int8, device=device)
    back[:, 0, :] = 0

    for t in range(1, T):
        pad = F.pad(dp, (BAND, BAND), value=-1e30)
        cand = torch.stack(
            [pad[:, BAND + d: BAND + d + S] + logw[BAND + d]
             for d in range(-BAND, BAND + 1)], dim=1)
        best, idx = cand.max(dim=1)
        dp = logp[:, :, t] + best
        back[:, t, :] = (idx - BAND).to(torch.int8)

    bins = torch.empty((B, T), dtype=torch.long, device=device)
    cur = dp.argmax(dim=1)
    for t in range(T - 1, -1, -1):
        bins[:, t] = cur
        if t > 0:
            d = back[:, t, :].gather(1, cur.unsqueeze(1)).squeeze(1).long()
            cur = (cur + d).clamp_(0, S - 1)

    pitch = torchcrepe.convert.bins_to_frequency(bins)
    return bins, pitch
