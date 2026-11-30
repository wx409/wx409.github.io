#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_card_charts.py —— 为三张可发卡片生成「一眼看懂」的竖版图表（1080×1350）

设计原则（社交媒体）：
  · 一屏一个结论，标题就是结论
  · 只放 3–5 个数，数字比图大
  · 对比用长度，时间用位置，不搞复杂坐标轴
  · 底部一行小字给口径（可截图留证）

输出：E:\\wx\\卡片发布素材\\<卡片目录>\\图1.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

OUT = Path(r"E:\wx\卡片发布素材")
RED = "#c41e3a"
INK = "#1d1d1f"
MUTE = "#86868b"
BG = "#ffffff"
SOFT = "#f2f2f4"


def canvas(title, subtitle):
    fig = plt.figure(figsize=(9, 11.25), dpi=120)  # 1080×1350
    fig.patch.set_facecolor(BG)
    fig.text(0.08, 0.955, title, fontsize=30, fontweight="bold", color=INK, va="top")
    fig.text(0.08, 0.905, subtitle, fontsize=15, color=MUTE, va="top")
    return fig


def footer(fig, text):
    fig.text(0.08, 0.035, text, fontsize=10.5, color=MUTE, va="bottom", wrap=True)


def card1():
    rows = [("多听有益（四巡北京）", 61.2, RED),
            ("雾里", 64.5, INK),
            ("在路上", 68.3, INK),
            ("渡荆门送别", 69.1, INK)]
    fig = canvas("他最低能唱到哪？", "同一首歌里最实的低音，比男低音标志音还低 4 赫兹")
    ax = fig.add_axes([0.10, 0.30, 0.82, 0.50])
    ax.set_facecolor(BG)
    n = len(rows)
    for i, (name, hz, color) in enumerate(rows):
        y = n - i - 1
        ax.barh(y, hz, height=0.40, color=color, alpha=0.9 if color == RED else 0.30)
        ax.text(0, y + 0.30, name, va="bottom", ha="left", fontsize=13.5,
                color=INK if color != RED else RED, fontweight="bold" if color == RED else "normal")
        ax.text(hz + 1.0, y, f"{hz} Hz", va="center", fontsize=16,
                color=color if color == RED else INK, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", facecolor=BG, edgecolor="none", alpha=0.92))
    ax.axvline(65.4, color="#0071e3", linestyle=(0, (4, 3)), linewidth=2)
    ax.text(65.4 + 0.8, n - 0.25, "Low C  65.4 Hz", fontsize=12, color="#0071e3")
    ax.set_xlim(0, 84)
    ax.set_ylim(-0.6, n - 0.05)
    ax.set_yticks([])
    ax.set_xticks([])
    for s in ax.spines.values():
        s.set_visible(False)

    fig.text(0.08, 0.255, "61.2 Hz", fontsize=64, fontweight="bold", color=RED)
    fig.text(0.085, 0.205, "出现在 02:33.26 ｜ 稳稳停住 0.61 秒（不是碰一下就跑）", fontsize=15, color=INK)
    footer(fig, "曲目：多听有益 ｜ 版本：四巡北京 2023-11-12 小卡带内录\n"
                "口径：YIN 逐帧（项目主引擎）→ 取 ≥0.30 秒的稳定段，不取单帧最低值")
    fig.savefig(OUT / "01_多听有益_61.2Hz" / "图1.png", facecolor=BG)
    plt.close(fig)


def card2():
    data = [("点歌第 1 遍", 8.84, 0.0218, 0.149),
            ("点歌第 2 遍", 8.16, 0.0197, 0.141),
            ("沉响正式版", 10.60, 0.0194, 0.135)]
    fig = canvas("同一首《敕勒歌》，唱了三遍", "点歌两遍 + 两年后的正式版，差在哪？")
    ax = fig.add_axes([0.10, 0.36, 0.80, 0.42])
    ax.set_facecolor(BG)
    for i, (name, hnr, jit, shim) in enumerate(data):
        ax.bar(i, hnr, width=0.52, color=RED if name.startswith("沉响") else "#d9d9de")
        ax.text(i, hnr + 0.25, f"{hnr:.2f} dB", ha="center", fontsize=18, fontweight="bold",
                color=RED if name.startswith("沉响") else INK)
        ax.text(i, -0.85, name, ha="center", fontsize=13.5, color=INK)
    ax.set_ylim(0, 13)
    ax.set_xlim(-0.7, 2.7)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.axhline(0, color="#ddd", linewidth=1)

    fig.text(0.08, 0.235, "第二遍更「稳」，但环境更吵", fontsize=22, fontweight="bold", color=INK)
    fig.text(0.08, 0.175, "抖动（越小声越稳）：第1遍 0.0218 → 第2遍 0.0197 → 正式版 0.0194\n"
                          "干净度（HNR）：第2遍 8.16 dB ＜ 正式版 10.60 dB",
             fontsize=14.5, color=INK, linespacing=1.7)
    footer(fig, "曲目：敕勒歌 ｜ 版本：2024-12-21 杭州点歌（第1/2遍）· 2026-10-09 北京《沉响与长歌》\n"
                "口径：demucs 分离人声 → Praat（HNR-CC、jitter local），整段中位数；不确定度约 ±1.4 dB")
    fig.savefig(OUT / "02_敕勒歌_三版对比" / "图1.png", facecolor=BG)
    plt.close(fig)


def card3():
    fig = canvas("那首「没唱」的歌，其实在 12:54", "116 分钟完整版里，用旋律指纹把它找出来了")
    ax = fig.add_axes([0.10, 0.42, 0.80, 0.30])
    ax.set_facecolor(BG)
    ax.add_patch(Rectangle((0, 0), 116, 1.6, color=SOFT))
    ax.add_patch(Rectangle((12.9, 0), 4.2, 1.6, color=RED))
    ax.plot([12.9, 12.9], [-0.45, 2.05], color=RED, linewidth=2)
    ax.text(12.9, 2.15, "12:54", ha="center", fontsize=16, color=RED, fontweight="bold")
    ax.text(12.9 + 2.1, -0.75, "《跟着你到天边》≈4 分 10 秒", ha="center", fontsize=13, color=INK)
    ax.text(0, -1.45, "0:00", fontsize=12, color=MUTE)
    ax.text(116, -1.45, "1:56:00", ha="right", fontsize=12, color=MUTE)
    ax.set_xlim(-2, 118)
    ax.set_ylim(-1.9, 2.6)
    ax.axis("off")

    fig.text(0.08, 0.355, "凭什么说是这一首？", fontsize=20, fontweight="bold", color=INK)
    fig.text(0.08, 0.285, "两个独立参考各比一次，都落在同一位置：", fontsize=14.5, color=INK)
    fig.text(0.10, 0.235, "与杭州版相似度 0.697   ｜   与南京版 0.759", fontsize=15, color=INK)
    fig.text(0.10, 0.190, "第二名的候选只有 0.43 —— 不是巧合相似", fontsize=15, color=MUTE)
    footer(fig, "曲目：跟着你到天边 ｜ 版本：一巡广州 2019-08-04（BV1z4411R7DL 完整版 P1+P2）\n"
                "口径：chroma 色度指纹滑动匹配，窗口 = 参考版前 120 秒")
    fig.savefig(OUT / "03_广州_跟着你到天边" / "图1.png", facecolor=BG)
    plt.close(fig)


def main() -> int:
    for c in (card1, card2, card3):
        c()
        print("生成", c.__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
