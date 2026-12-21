# -*- coding: utf-8 -*-
"""v1.1 低音候选谐波复核（证据采集；保守不自动确证）。
对 28 个低音 pending + 多听有益，读取原始混音 mp3 与分离人声 stem，在候选时间窗计算 1f0–8f0 谐波 dB。
状态规则：只有谐波梯完整、无冲突且后续人工/规则复核才可升级；本脚本不自动确认任何 pending。
输出：data/v1_1_low_harmonic_review_20261221.json（内部证据草稿，不发布）。
"""
from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np
import soundfile as sf
ROOT = Path(__file__).resolve().parent.parent
AN = Path(r"E:\wx\论文素材_王晰作传\音域分析")
MET = Path(r"D:\DSH\_lunwen_review\remeasure_20261220\studio_full_crepe\crepe_metrics_20261220.json")
SCR = ROOT / "data" / "v1_1_screening_20261220.json"

def read_mono(path):
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return y.mean(axis=1), sr

def harm_profile(y, sr, center, f0, duration):
    half = max(0.35, min(1.2, duration * 1.5))
    a = max(0, int((center - half) * sr)); b = min(len(y), int((center + half) * sr))
    seg = y[a:b]
    if len(seg) < 4096:
        return None
    seg = seg - seg.mean()
    nfft = 1 << 16
    w = np.hanning(len(seg))
    S = np.abs(np.fft.rfft(seg * w, nfft))
    fr = np.fft.rfftfreq(nfft, 1 / sr)
    vals = []
    for k in range(1, 9):
        f = f0 * k; lo = f * 0.97; hi = f * 1.03
        m = (fr >= lo) & (fr <= hi)
        vals.append(float(S[m].max()) if m.any() else 0.0)
    vals = np.array(vals)
    mx = vals.max() if vals.max() > 0 else 1.0
    rel = [round(20 * math.log10(max(v, 1e-12) / mx), 1) for v in vals]
    # 能量/噪底：40–1000Hz 中位幅度
    med = float(np.median(S[(fr >= 40) & (fr <= 1000)])) + 1e-12
    peaks_db = [round(20 * math.log10(max(v, 1e-12) / med), 1) for v in vals]
    return {"f0": round(float(f0), 2), "rel_db": rel, "peak_over_floor_db": peaks_db,
            "strong_count_-25db": int(sum(1 for x in rel if x > -25.0)),
            "fund_rel_db": rel[0], "harmonics_f0_8f0_hz": [round(f0 * k, 1) for k in range(1, 9)]}

def main():
    metrics = {r["title"]: r for r in json.loads(MET.read_text(encoding="utf-8"))["songs"]}
    scr = json.loads(SCR.read_text(encoding="utf-8"))
    cands = [{"status": "low_touch_candidate_pass_screening", **x} for x in scr["low_candidates_passing_screen"]]
    cands += scr["low_candidates_pending"]
    rows = []
    for c in cands:
        title, album = c["song"], c["album"]; m = metrics.get(title) or {}
        start = m.get("low_start"); dur = c.get("duration_s") or m.get("low_dur") or 0
        f0 = c.get("candidate_hz"); center = (start or 0) + dur / 2
        mix_p = AN / "专辑音频" / album / (title + ".mp3")
        stem_p = AN / "分离_专辑" / album / title / "htdemucs" / "input_ascii" / "vocals.wav"
        ev = {"song": title, "album": album, "screening_status": c["status"], "candidate_hz": f0,
              "start_s": start, "duration_s": dur, "periodicity": c.get("periodicity")}
        for label, p in (("mix", mix_p), ("vocals", stem_p)):
            if not p.exists():
                ev[label] = {"error": "missing_file"}; continue
            y, sr = read_mono(p); ev[label] = harm_profile(y, sr, center, f0, dur)
        # 保守自动状态：任何 pending 不自动升级；只有多听有益保留 screening 级别
        if c["status"] == "low_touch_candidate_pass_screening":
            ev["verdict"] = "touch_candidate_only_not_stable"
        elif ev.get("mix") and ev["mix"].get("strong_count_-25db", 0) >= 6 and ev["mix"].get("fund_rel_db", -99) > -20:
            ev["verdict"] = "pending_harmonic_evidence_available_not_confirmed"
        else:
            ev["verdict"] = "pending_weak_or_ambiguous_harmonic_evidence"
        ev["identity_verified"] = False; ev["harmonic_verified"] = False; ev["f0_verified"] = False
        ev["stable_verified"] = False; ev["claimable"] = False
        rows.append(ev); print(title, ev["verdict"], "mix", (ev.get("mix") or {}).get("rel_db"), flush=True)
    out = {"generated_at": "2026-12-21", "version": "v1.1-low-harmonic-review-draft", "status": "internal_evidence_not_published",
           "method": "original 320k mix + separated vocal stem; Hann-window FFT around candidate start+dur/2; harmonic maxima ±3% for 1f0-8f0; relative dB to strongest harmonic and median 40-1000Hz floor",
           "rule": "conservative: no pending candidate automatically promoted; identity/harmonic/f0/stable/claimable all false; only 多听有益 stays low-touch candidate",
           "rows": rows}
    (ROOT / "data" / "v1_1_low_harmonic_review_20261221.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("rows", len(rows))
if __name__ == "__main__":
    main()
