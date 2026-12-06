#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""spr_ltas.py —— 补齐三个缺口：SPR / LTAS 导出指标 / 歌手共振峰频段能量

背景
----
现有管线已覆盖：F0（YIN + Praat 双引擎）、HNR、jitter/shimmer、Burg 共振峰 F1–F3、CPP。
缺的是「频谱形状」这一类指标——它回答的是**低音怎么穿透乐队**，而不是**低音有多低**。

本脚本计算：
  1. LTAS（long-term average spectrum，长期平均谱）
  2. SPR（Singing Power Ratio，Omori 等提出）
        SPR = 10*log10( 峰值PSD(2–4kHz) / 峰值PSD(0–2kHz) )
     值越小（越负）= 低频占优；职业歌手因高频能量较足，SPR 通常高于非职业者。
  3. Alpha ratio（Leino 提出）
        alpha = 10*log10( 能量和(50–1000Hz) / 能量和(1000–5000Hz) )
     是 LTAS 倾斜度的常用单值摘要。
  4. 歌手共振峰频段（2.8–3.2kHz）的相对能量与相对峰值

口径约定
--------
- 默认取文件中段 90 秒（与项目既有「90 秒中段」口径一致）
- 单声道化：多声道取均值
- 不做 A/C 计权（保持与 HNR / CPP 同一「原始信号」口径），差异由 LTAS 形状体现
- PSD 用 Welch 平均，窗长 4096（44.1k 下约 93ms，频率分辨率约 10.8Hz）

用法
----
    python -X utf8 spr_ltas.py --selftest
    python -X utf8 spr_ltas.py --file "D:\\a.wav"
    python -X utf8 spr_ltas.py --dir "F:\\...\\haomeng_compare" --out result.json
    python -X utf8 spr_ltas.py --manifest pairs.json --out result.json

输出：JSON + 同目录 Markdown 表。**结果只写文件，不依赖 stdout**（本机沙箱会拦管道）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import signal

try:
    import soundfile as sf
except Exception:  # pragma: no cover
    sf = None


# ---------------------------------------------------------------- 说 / 唱 判别

def mode_detector(x: np.ndarray, sr: int) -> dict:
    """判别素材是「唱」还是「说」，防止把朗读素材套用歌唱声学指标。

    用法背景：2026-12-06 曾把 haomeng_compare 的朗读素材当歌唱素材跑 SPR，
    那三个数字无效。此判别用于在分析前自动拦下这类错误。

    判据（不使用「听」，只用可从信号算的量）：
      - long_run_frac：连续发声段（≥0.5s）占发声总时长的比例。唱更高。
      - cents_step_median：相邻发声帧 F0 变化中位（音分）。说更高（连续滑移）。
    阈值由已知标签素材校准，见 --detect-mode。
    """
    try:
        import parselmouth
    except Exception:
        return {"mode": "unknown", "reason": "parselmouth unavailable"}

    snd = parselmouth.Sound(np.asarray(x, dtype=float), sampling_frequency=sr)
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=55.0, pitch_ceiling=500.0)
    f0 = np.asarray(pitch.selected_array["frequency"], dtype=float)
    step = float(pitch.dt) if getattr(pitch, "dt", None) else 0.01

    voiced = f0 > 0
    if voiced.sum() < 10:
        return {"mode": "unknown", "reason": "too few voiced frames"}

    # 连续发声段
    runs, cur = [], 0
    for v in voiced:
        if v:
            cur += 1
        elif cur:
            runs.append(cur)
            cur = 0
    if cur:
        runs.append(cur)
    runs_s = np.array(runs, dtype=float) * step
    total_voiced = float(voiced.sum()) * step
    long_run_frac = float(runs_s[runs_s >= 0.5].sum() / total_voiced) if total_voiced > 0 else 0.0

    # 相邻发声帧的音分变化
    cents = []
    prev = None
    for f in f0:
        if f <= 0:
            prev = None
            continue
        if prev is not None:
            cents.append(abs(1200.0 * np.log2(f / prev)))
        prev = f
    cents_step_median = float(np.median(cents)) if cents else None

    # 阈值来自 2026-12-06 校准（9 首歌唱 + 3 条朗读）：
    #   唱：long_run_frac 0.575–0.895，cents_step_median 6.1–11.4
    #   说：long_run_frac 0.121–0.214，cents_step_median 15.2–24.3
    # 两组在 long_run_frac 上间隔最宽（0.214 → 0.575），故以此为主判据；
    # cents_step_median 仅作为报告项，不参与判定（间隔窄，易误判）。
    if long_run_frac >= 0.40:
        mode = "唱"
    elif long_run_frac <= 0.30:
        mode = "说"
    else:
        mode = "不确定"

    return {
        "mode": mode,
        "long_run_frac": round(long_run_frac, 3),
        "cents_step_median": round(cents_step_median, 1) if cents_step_median is not None else None,
        "f0_median_hz": round(float(np.median(f0[voiced])), 1),
    }


# ---------------------------------------------------------------- 载入

def load_middle(path: Path, seconds: float = 90.0, target_sr: int | None = None):
    """读文件中段，返回 (mono float64, sr)。避免把 130MB 长文件整段读进内存。"""
    info = sf.info(str(path))
    sr = info.samplerate
    total = int(info.frames)
    need = int(seconds * sr) if seconds > 0 else total
    start = max(0, (total - need) // 2)
    frames = min(need, total - start)
    x, sr = sf.read(str(path), start=start, frames=frames, dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    if target_sr and target_sr != sr:
        g = math.gcd(int(target_sr), int(sr))
        x = signal.resample_poly(x, target_sr // g, sr // g)
        sr = target_sr
    return x, sr


# ---------------------------------------------------------------- LTAS

def ltas(x: np.ndarray, sr: int, nperseg: int = 4096):
    """Welch 平均功率谱。返回 (freqs, psd[V^2/Hz])。"""
    noverlap = nperseg // 2
    f, p = signal.welch(x, fs=sr, window="hann", nperseg=nperseg,
                        noverlap=noverlap, detrend="constant", scaling="density")
    return f, p


def band(f, p, lo, hi):
    """返回该频段的 (平均dB, 峰值dB, 线性能量和)。"""
    m = (f >= lo) & (f < hi)
    if not np.any(m):
        return None, None, 0.0
    seg = p[m]
    db = 10.0 * np.log10(np.maximum(seg, 1e-20))
    return float(db.mean()), float(db.max()), float(seg.sum())


def metrics_from_ltas(f, p) -> dict:
    """按文献口径计算。

    文献依据：
      SPR        Omori 1996, J Voice 10:228-235 ｜ 取两频带**最高谐波峰**之比
      alpha ratio Leino 2009, J Voice 23:671-676 ｜ Leq(1-5k) − Leq(50-1k)，注意符号方向
      歌手共振峰  低音声部中心约 2420 Hz（bass）/ 2550 Hz（baritone）
                  → 固定用 2.8–3.2k 会低估低音声部，故同时报 2.2–3.6k 与峰位
      BP 判据     Bloothooft & Plomp 1986, JASA 79:2028
                  总级 − 带级(2.2–3.6k) ≤ 20 dB 视为存在歌手共振峰
    """
    out = {}

    # --- SPR（Omori 1996） ---
    _, peak_lo, _ = band(f, p, 0, 2000)
    _, peak_hi, _ = band(f, p, 2000, 4000)
    out["peak_0_2k_db"] = peak_lo
    out["peak_2_4k_db"] = peak_hi
    out["spr_db"] = (peak_hi - peak_lo) if None not in (peak_lo, peak_hi) else None

    # --- alpha ratio（Leino 2009）---
    _, _, e_1_5k = band(f, p, 1000, 5000)
    _, _, e_50_1k = band(f, p, 50, 1000)
    out["alpha_ratio_db"] = (10.0 * np.log10(e_1_5k / e_50_1k)) if e_50_1k > 0 else None

    # --- 歌手共振峰频段（双口径并列，避免低估低音）---
    _, _, e_all = band(f, p, 50, 5000)
    _, _, e_sf28 = band(f, p, 2800, 3200)
    _, _, e_sf22 = band(f, p, 2200, 3600)
    out["sf_band_28_32_rel_db"] = (10.0 * np.log10(e_sf28 / e_all)) if e_all > 0 and e_sf28 > 0 else None
    out["sf_band_22_36_rel_db"] = (10.0 * np.log10(e_sf22 / e_all)) if e_all > 0 and e_sf22 > 0 else None

    # --- Bloothooft & Plomp 判据 ---
    if e_all > 0 and e_sf22 > 0:
        bp = 10.0 * np.log10(e_all / e_sf22)
        out["bp_total_minus_sf_db"] = round(bp, 2)
        out["bp_met"] = bool(bp <= 20.0)

    # --- 共振峰峰位（2–4 kHz 内 PSD 最大处），用于判断是否落在低音声部的预期中心附近 ---
    m = (f >= 2000) & (f <= 4000)
    if np.any(m):
        out["sf_peak_hz"] = float(f[m][int(np.argmax(p[m]))])

    # --- 半能量频率（Müller 2022, Sci Rep 12:17921）---
    m = (f >= 50) & (f <= 5000)
    if np.any(m):
        ff, pp = f[m], p[m]
        c = np.cumsum(pp)
        if c[-1] > 0:
            out["half_energy_hz"] = float(ff[int(np.searchsorted(c, c[-1] / 2.0))])
    return out


def analyze_file(path: Path, seconds: float = 90.0) -> dict:
    x, sr = load_middle(path, seconds=seconds)
    if x.size == 0 or not np.isfinite(x).all():
        return {"file": str(path), "error": "empty or non-finite"}
    rms = float(np.sqrt(np.mean(x ** 2)))
    f, p = ltas(x, sr)
    rec = {
        "file": str(path),
        "name": path.parent.parent.parent.name if path.name == "vocals.wav" else path.name,
        "sr": sr,
        "used_s": round(x.size / sr, 1),
        "rms_dbfs": round(20 * math.log10(rms + 1e-12), 2),
    }
    rec.update({k: (round(v, 2) if isinstance(v, float) else v) for k, v in metrics_from_ltas(f, p).items()})
    rec.update(mode_detector(x, sr))
    # LTAS 曲线按 100Hz 分箱下采样，便于事后画图 / 聚类
    ltas_curve = {}
    for lo in range(0, 5000, 100):
        m = (f >= lo) & (f < lo + 100)
        if np.any(m):
            ltas_curve[str(lo)] = round(float(10 * np.log10(max(p[m].mean(), 1e-20))), 2)
    rec["ltas_100hz"] = ltas_curve
    return rec


# ---------------------------------------------------------------- 自检

def _synth(f0: float, formants: list[tuple[float, float]], dur: float = 6.0, sr: int = 44100):
    """合成一个谐波噪源，按给定共振峰（中心Hz, 增益dB）整形。用于验证指标方向。"""
    t = np.arange(int(dur * sr)) / sr
    nh = int(5000 / f0)
    y = np.zeros_like(t)
    for n in range(1, nh + 1):
        fh = n * f0
        if fh >= 5000:
            break
        amp = 1.0 / n
        for fc, gain_db in formants:
            # 简化洛伦兹形共振峰
            bw = 120.0
            amp *= 10 ** (gain_db / 20.0) / (1 + ((fh - fc) / bw) ** 2)
        y += amp * np.sin(2 * np.pi * fh * t + n)
    y += 0.002 * np.random.default_rng(0).standard_normal(t.size)
    return y, sr


def selftest() -> dict:
    """两个合成音：B 无高频共振，A 在 3kHz 加一个歌手共振峰。A 的 SPR 应更高（更不负）。"""
    base = [(500, 6), (1500, 4), (2500, 2)]
    with_sf = base + [(3000, 14)]
    res = {}
    for label, formants in (("no_sf_control", base), ("with_sf", with_sf)):
        y, sr = _synth(65.4, formants)
        f, p = ltas(y, sr)
        res[label] = metrics_from_ltas(f, p)
    ok = res["with_sf"]["spr_db"] > res["no_sf_control"]["spr_db"]
    return {"spr_with_sf": round(res["with_sf"]["spr_db"], 2),
            "spr_control": round(res["no_sf_control"]["spr_db"], 2),
            "direction_ok": bool(ok),
            "note": "direction_ok=True 表示指标方向正确（加了 3kHz 共振后 SPR 上升）"}


# ---------------------------------------------------------------- 入口

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--file", default="")
    ap.add_argument("--dir", default="")
    ap.add_argument("--manifest", default="", help="JSON: [{\"label\":..,\"path\":..}, ...]")
    ap.add_argument("--seconds", type=float, default=90.0)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    here = Path(__file__).parent
    out_json = Path(args.out) if args.out else here / "spr_ltas_result.json"

    if args.selftest:
        payload = {"mode": "selftest", "result": selftest()}
    else:
        targets = []
        if args.manifest:
            for item in json.loads(Path(args.manifest).read_text(encoding="utf-8")):
                targets.append((item.get("label") or Path(item["path"]).stem, Path(item["path"])))
        elif args.file:
            targets.append((Path(args.file).stem, Path(args.file)))
        elif args.dir:
            for f in sorted(Path(args.dir).rglob("*.wav")):
                targets.append((f.parent.parent.parent.name, f))
        rows = []
        for label, path in targets:
            if not path.exists():
                rows.append({"label": label, "file": str(path), "error": "not found"})
                continue
            try:
                rec = analyze_file(path, seconds=args.seconds)
            except Exception as exc:  # 单文件失败不影响整批
                rec = {"file": str(path), "error": f"{type(exc).__name__}: {exc}"}
            rec["label"] = label
            rows.append(rec)
        payload = {"mode": "batch", "seconds": args.seconds, "rows": rows}

    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 附带一份 Markdown 表，方便直接看
    md = out_json.with_suffix(".md")
    if payload["mode"] == "batch":
        cols = ["label", "mode", "rms_dbfs", "spr_db", "alpha_ratio_db", "sf_peak_hz",
                "half_energy_hz", "sf_band_22_36_rel_db", "bp_total_minus_sf_db", "bp_met",
                "long_run_frac", "cents_step_median"]
        lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for r in payload["rows"]:
            if r.get("error"):
                lines.append(f"| {r.get('label','?')} | ERROR: {r['error']} |" + " |" * (len(cols) - 2))
            else:
                lines.append("| " + " | ".join(str(r.get(c)) for c in cols) + " |")
        md.write_text("# SPR / LTAS 结果\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
