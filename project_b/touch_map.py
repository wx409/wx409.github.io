"""touch_map.py —— 低音触达点检出 + 连通性判据

要回答的问题
------------
"他碰一下 B1 就走" 这件事，能不能变成可批量复算的数字；
同时保证每个触点**归属到人声**而不是伴奏。

连通性判据（本脚本的核心）
--------------------------
一个低音触点，只有在它的**前后**能与同一条 voiced 音高轨迹相连，才算人声触达。
伴奏的独立点音不会连在人的音高轨迹上。

实现：
  - 从触点起点往回逐帧回溯，允许 ≤2 帧（20ms）的断点
  - 若回溯到至少 5 帧（50ms）之外，且那一点的 F0 比触点中位高 ≥7 个半音 → 记为「连通入」
  - 离开方向同理
  - 两侧都不连通 → 标 isolated（疑似伴奏或误检）

解码器
------
开发阶段用 argmax（快）；**正式出数必须换 viterbi**（argmax 在低频段会产生次谐波误读）。
用法：--decoder argmax|viterbi
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal as ss
import torch
import torchcrepe

import viterbi_fast

SR = 16000
LOW_LO, LOW_HI = 45.0, 70.0
PER_MIN = 0.55
GAP_TOL = 2          # 允许的断帧数
MIN_CHAIN = 5        # 最短连通链（帧）
MIN_JUMP_SEMI = 7.0  # 连通入所需的最小音程差
# 2026-12-06 预登记收紧：连通链必须在 >=150Hz 的演唱音区持续 >=200ms，
# 才算「从演唱音区下来」。否则伴奏贝斯线本身也能满足旧的连通判据。
HIGH_GATE_HZ = 150.0
HIGH_HOLD_FRAMES = 20  # 100fps -> 200ms
# 2026-12-07 定案：连通判据从过滤器改为标签。
ENTRY_WINDOW = 60      # 前方 600ms
ENTRY_HOLD_FRAMES = 15  # >=150Hz 持音 >=150ms 记为「下探」


def say(log, msg):
    with log.open("a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        f.flush()


def load16(path):
    info = sf.info(path)
    sr0 = info.samplerate
    x, sr0 = sf.read(path, dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    g = math.gcd(SR, sr0)
    return ss.resample_poly(x, SR // g, sr0 // g).astype(np.float32)


def crepe(x, decoder_name: str, device="cpu", chunk_s: float = 30.0, log: Path | None = None):
    """分块推理，避免整段 246s 一次性展开导致崩溃；每块单独后处理再拼接。"""
    torchcrepe.load.model(device, "full")
    # viterbi：torchcrepe 自带实现依赖 librosa，本机 numba 被禁 -> 极慢；
    # 换用等价的 torch 带限实现（已与暴力 DP 逐帧对齐）。
    dec = viterbi_fast.viterbi if decoder_name == "viterbi" else torchcrepe.decode.argmax
    step = int(chunk_s * SR)
    pad = int(0.5 * SR)          # 前后各留 0.5s 重叠，保证边界不丢帧
    f0_all, per_all = [], []
    n = len(x)
    start = 0
    idx = 0
    while start < n:
        idx += 1
        s = max(0, start - pad)
        e = min(n, start + step + pad)
        seg = x[s:e]
        audio = torch.tensor(seg).unsqueeze(0)
        pieces = []
        # 必须 no_grad：直接调 infer 而不包 no_grad 会让计算图逐批累积，最终 OOM 崩溃
        with torch.no_grad():
            for frames in torchcrepe.preprocess(audio, SR, None, 512, device, True):
                p = torchcrepe.infer(frames, "full", device, embed=False)
                pieces.append(p.reshape(audio.size(0), -1, torchcrepe.PITCH_BINS).transpose(1, 2))
            probs = torch.cat(pieces, dim=2) if len(pieces) > 1 else pieces[0]
            pitch, per = torchcrepe.postprocess(probs, fmin=45., fmax=400., decoder=dec,
                                                return_harmonicity=False, return_periodicity=True)
        f0 = pitch.squeeze(0).detach().cpu().numpy()
        pr = per.squeeze(0).detach().cpu().numpy()
        del pieces, probs, pitch, per
        # 裁掉重叠部分
        lead = int((start - s) / SR * 100)
        tail = int((e - min(n, start + step)) / SR * 100)
        f0c = f0[lead: len(f0) - tail if tail > 0 else len(f0)]
        prc = pr[lead: len(pr) - tail if tail > 0 else len(pr)]
        f0_all.append(f0c)
        per_all.append(prc)
        if log:
            say(log, f"  块 {idx}: {s/SR:.0f}–{e/SR:.0f}s，帧 {len(f0c)}")
        start += step
    return np.concatenate(f0_all), np.concatenate(per_all)


def runs_of(mask, gap_tol=1):
    """返回 [(start, end_exclusive)]，允许合并 ≤gap_tol 的短断点。"""
    out = []
    i, n = 0, len(mask)
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j = i
        while j < n:
            if mask[j]:
                j += 1
                continue
            k = j
            while k < n and k - j <= gap_tol and not mask[k]:
                k += 1
            if k < n and mask[k] and k - j <= gap_tol:
                j = k + 1
            else:
                break
        out.append((i, j))
        i = j
    return out


def chain_back(ok, i0, max_frames=60):
    """从 i0 往回走，返回 (chain_len, far_f0_frames_index) 。"""
    gap = 0
    j = i0 - 1
    last = None
    while j >= 0 and (i0 - j) <= max_frames:
        if ok[j]:
            last = j
            gap = 0
        else:
            gap += 1
            if gap > GAP_TOL:
                break
        j -= 1
    return (i0 - last) if last is not None else 0, last


def chain_fwd(ok, i1, max_frames=60):
    gap = 0
    j = i1
    last = None
    while j < len(ok) and (j - i1) <= max_frames:
        if ok[j]:
            last = j
            gap = 0
        else:
            gap += 1
            if gap > GAP_TOL:
                break
        j += 1
    return (last - i1 + 1) if last is not None else 0, last


def high_run(f0, ok, a, b):
    """[a, b) 内，f0>=HIGH_GATE_HZ 且 voiced 的最长近似连续段（帧）。
    允许 <=GAP_TOL 的断点，与连通链口径一致。"""
    if a is None or b is None or b <= a:
        return 0
    best = 0
    cur = 0
    gap = 0
    for j in range(max(0, a), min(len(f0), b)):
        if ok[j] and f0[j] >= HIGH_GATE_HZ:
            cur += 1
            gap = 0
            best = max(best, cur)
        else:
            gap += 1
            if gap > GAP_TOL:
                cur = 0
                gap = 0
    return best


def entry_type(f0, ok, i0):
    """触点进入方式（2026-12-07 定案）。

    下探：前方 600ms 内有 >=150Hz 的 voiced 持音（>=150ms）。
    滑入：前方 600ms 内无高音持音，但有连续下行（含 unvoiced 段，可跨 gap）。
    无：两者都不满足。
    """
    a = max(0, i0 - ENTRY_WINDOW)
    if high_run(f0, ok, a, i0) >= ENTRY_HOLD_FRAMES:
        return "下探"

    win = np.asarray(f0[a:i0], dtype=float)
    if len(win) < 10:
        return "无"
    n = len(win)
    thirds = []
    for k in range(3):
        seg = win[k * n // 3:(k + 1) * n // 3]
        seg = seg[np.isfinite(seg) & (seg > 0)]
        thirds.append(float(np.median(seg)) if len(seg) >= 2 else None)
    q1, q2, q3 = thirds
    if q1 is None or q3 is None:
        return "无"
    drop = 12 * math.log2(q1 / q3) if q3 > 0 else 0
    # 只要求「起点高于终点、且中段没有反超起点」；末段允许轻微回升。
    if drop >= 2 and q1 > q3 and (q2 is None or q1 >= q2):
        return "滑入"
    if drop >= 4:
        return "滑入"
    return "无"




def analyze(path: Path, decoder_name: str, log: Path, device: str = "cpu"):
    say(log, f"读取 {path.name}")
    x = load16(path)
    say(log, f"CREPE 推理（{decoder_name}，{device}）时长 {len(x)/SR:.1f}s")
    f0, per = crepe(x, decoder_name, device=device, log=log)
    say(log, "推理完成")
    n = len(f0)
    t = np.arange(n) * 0.01
    ok = (per > PER_MIN) & np.isfinite(f0) & (f0 > 0)
    low = ok & (f0 >= LOW_LO) & (f0 < LOW_HI)

    touches = []
    for (i0, i1) in runs_of(low, gap_tol=1):
        dur = (i1 - i0) * 0.01
        if dur < 0.05:
            continue
        med = float(np.median(f0[i0:i1]))
        bl, far = chain_back(ok, i0)
        fl, far2 = chain_fwd(ok, i1)
        pre_f0 = float(f0[far]) if far is not None and far >= 0 else None
        post_f0 = float(f0[far2]) if far2 is not None else None
        jump_in = 12 * math.log2(pre_f0 / med) if pre_f0 else None
        jump_out = 12 * math.log2(post_f0 / med) if post_f0 else None
        connected_in = bool(bl >= MIN_CHAIN and jump_in is not None and jump_in >= MIN_JUMP_SEMI)
        connected_out = bool(fl >= MIN_CHAIN and jump_out is not None and jump_out >= MIN_JUMP_SEMI)
        hi_in = high_run(f0, ok, far, i0) if far is not None else 0
        hi_out = high_run(f0, ok, i1, far2 + 1) if far2 is not None else 0
        connected_in_tight = bool(connected_in and hi_in >= HIGH_HOLD_FRAMES)
        connected_out_tight = bool(connected_out and hi_out >= HIGH_HOLD_FRAMES)

        # 档位（2026-12-07 定案）：
        #   main      >=0.20s，主结论只用这一档；
        #   secondary 0.10–0.20s 且已过连通判据，只作描述，不参与组间比较；
        #   other     其余（含 <0.10s），只进「全部检出」。
        if dur >= 0.20:
            tier = "main"
        elif dur >= 0.10 and (connected_in_tight or connected_out_tight):
            tier = "secondary"
        else:
            tier = "other"

        et = entry_type(f0, ok, i0)
        pre_ok = ok[max(0, i0 - ENTRY_WINDOW):i0]
        pre_voiced_frac = float(pre_ok.mean()) if len(pre_ok) else 0.0

        touches.append({
            "t_start": round(float(t[i0]), 2),
            "dur_s": round(dur, 2),
            "tier": tier,
            "entry_type": et,
            "pre_voiced_frac": round(pre_voiced_frac, 3),
            "min_hz": round(float(f0[i0:i1].min()), 1),
            "median_hz": round(med, 1),
            "pre_f0": round(pre_f0, 1) if pre_f0 else None,
            "post_f0": round(post_f0, 1) if post_f0 else None,
            "jump_in_semi": round(jump_in, 1) if jump_in else None,
            "jump_out_semi": round(jump_out, 1) if jump_out else None,
            "chain_in": int(bl), "chain_out": int(fl),
            "hi_run_in": int(hi_in), "hi_run_out": int(hi_out),
            "connected_in": connected_in, "connected_out": connected_out,
            "connected_in_tight": connected_in_tight,
            "connected_out_tight": connected_out_tight,
            "verdict": "连通（疑人声）" if (connected_in or connected_out) else "孤立（疑伴奏/误检）",
            "verdict_tight": ("连通（过150Hz/200ms）" if (connected_in_tight or connected_out_tight)
                              else "未过收紧（无150Hz停留或链短）"),
        })
    n_main = sum(1 for d in touches if d["tier"] == "main")
    n_secondary = sum(1 for d in touches if d["tier"] == "secondary")
    n_other = sum(1 for d in touches if d["tier"] == "other")
    n_xiata = sum(1 for d in touches if d["entry_type"] == "下探")
    n_huaru = sum(1 for d in touches if d["entry_type"] == "滑入")
    n_none = sum(1 for d in touches if d["entry_type"] == "无")
    return {"file": str(path), "decoder": decoder_name, "frames": n,
            "duration_s": round(n * 0.01, 1), "n_touches": len(touches),
            "n_main": n_main, "n_secondary": n_secondary, "n_other": n_other,
            "n_xiata": n_xiata, "n_huaru": n_huaru, "n_none": n_none,
            "touches": touches}


def main():
    global GAP_TOL, HIGH_HOLD_FRAMES
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--decoder", default="argmax", choices=["argmax", "viterbi"])
    ap.add_argument("--out", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--device", default="")
    ap.add_argument("--gap-tol", type=int, default=GAP_TOL,
                    help="连通链允许的断帧数（默认 2=20ms；负对照校准建议 10=100ms）")
    ap.add_argument("--high-hold", type=int, default=HIGH_HOLD_FRAMES,
                    help=">=150Hz 停留帧数门槛（默认 20=200ms；负对照校准建议 15=150ms）")
    args = ap.parse_args()

    GAP_TOL = args.gap_tol
    HIGH_HOLD_FRAMES = args.high_hold

    here = Path(__file__).parent
    out = Path(args.out) if args.out else here / "touch_map.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    log = Path(args.log) if args.log else out.parent / "touch_map.log"
    log.write_text("", encoding="utf-8")
    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")

    res = analyze(Path(args.file), args.decoder, log, device=device)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    L = [f"# 低音触达点检出（{args.decoder}）", "",
         f"文件：`{res['file']}`　时长 {res['duration_s']}s　检出 {res['n_touches']} 处", "",
         f"主口径（≥0.20s）**{res['n_main']}** 处｜次级（0.10–0.20s 且过连通）**{res['n_secondary']}** 处｜其余 **{res['n_other']}** 处", "",
         f"进入方式：下探 **{res['n_xiata']}**｜滑入 **{res['n_huaru']}**｜无 **{res['n_none']}**", "",
         "| 档位 | 进入 | 起点 | 时长 | 中位 | 进入前 | 离开后 | 进入跨 | 离开跨 | 连通入 | 连通出 | 判定 | 150Hz停留(入/出帧) | 收紧后 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in res["touches"]:
        L.append(f"| {d['tier']} | {d['entry_type']} | {d['t_start']}s | {d['dur_s']}s | {d['median_hz']} | {d['pre_f0']} | {d['post_f0']} | "
                 f"{d['jump_in_semi']} | {d['jump_out_semi']} | {d['connected_in']} | {d['connected_out']} | {d['verdict']} | "
                 f"{d['hi_run_in']}/{d['hi_run_out']} | {d['verdict_tight']} |")
    out.with_suffix(".md").write_text("\n".join(L) + "\n", encoding="utf-8")
    say(log, "完成")


if __name__ == "__main__":
    main()
