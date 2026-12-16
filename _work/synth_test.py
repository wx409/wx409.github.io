# -*- coding: utf-8 -*-
"""合成行为检验：最优路径解析唯一，看 full_dp / viterbi_fast 是否都走对。
另外造一个「argmax 会跳、Viterbi 不该跳」的陷阱，挡共同错误。"""
import sys

import torch
import torchcrepe

sys.path.insert(0, r'D:\wx409.github.io\project_b')
import full_dp
import viterbi_fast


def build(trap_gain):
    T, S = 60, 360
    logits = torch.full((1, S, T), -10.0)
    true = torch.tensor([100] * 30 + [104] * 30)
    for t in range(T):
        logits[0, true[t], t] = 10.0
    # 第 15 帧在 108 放一个陷阱：比真值高 trap_gain
    logits[0, 108, 15] = 10.0 + trap_gain
    return logits, true


def run(gain):
    logits, true = build(gain)
    b1, _ = full_dp.viterbi_full(logits.clone())
    b2, _ = viterbi_fast.viterbi(logits.clone())
    ba, _ = torchcrepe.decode.argmax(logits.clone())
    b1 = b1[0].cpu(); b2 = b2[0].cpu(); ba = ba[0].cpu()
    print('gain=%.1f' % gain)
    print('  full_dp == true : %s  (diff %d)' % (bool((b1 == true).all()), int((b1 != true).sum())))
    print('  fast    == true : %s  (diff %d)' % (bool((b2 == true).all()), int((b2 != true).sum())))
    print('  argmax  == true : %s  (diff %d)' % (bool((ba == true).all()), int((ba != true).sum())))
    print('  t=15 bins: full=%d fast=%d argmax=%d true=%d' % (
        int(b1[15]), int(b2[15]), int(ba[15]), int(true[15])))


print('=== 陷阱：增益 2 < 转移代价 3.58，Viterbi 应留在 100 ===')
run(2.0)
print('\n=== 对照：增益 20 > 转移代价，Viterbi 应跳到 108 ===')
run(20.0)
