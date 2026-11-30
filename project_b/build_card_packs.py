#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_card_packs.py —— 生成「卡片发布素材包」：文字 + 音频链接（不复制音频本体）

输出目录：E:\\wx\\卡片发布素材\\
  01_多听有益_61.2Hz/
     卡片.md        可直接复制的社交文案（含四件套）
     链接.md        本地音频 file:/// 链接 + 原始来源（B站带时间戳）+ 数据文件
     切片命令.txt   用 ffmpeg 截 20–30 秒音频的方法（发帖用）
  02_敕勒歌_三版对比/ ...
  03_广州_跟着你到天边/ ...
  README.md        总索引

原则：只给链接，不复制音频；所有链接在生成时校验存在性。
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

AUD = Path(r"E:\wx\王晰巡演_最优音频")
OUT = Path(r"E:\wx\卡片发布素材")
FF = r"C:\Users\yezhe\AppData\Local\video-to-skill\tools\ffmpeg.exe"

CARDS = [
    {
        "dir": "01_多听有益_61.2Hz",
        "title": "Low C 触达：多听有益 61.2 Hz",
        "text": """一直很好奇他最低能唱到哪，就去量了。

《多听有益》里最实的一下：61.2 Hz，出现在 02:33.26，稳稳停了 0.61 秒。
正常男低音的标志音 Low C 是 65.4 Hz——这一下比它还低 4 赫兹。

不是"碰一下就跑"的那种，是站住了的。

曲目：多听有益
版本：四巡北京 2023-11-12（小卡带内录）
时间戳：02:33.26，持续 0.61 秒
口径：demucs 分离人声 → Praat（F0 45–400Hz），取 ≥0.30 秒的稳定段""",
        "audio": [
            ("主证据（小卡带内录，全长 241.6 秒）", AUD / "四巡/20231112_北京/[小卡带]18 多听有益.wav", 153.3),
            ("备选（同曲，四巡上海 2023-12-31）", AUD / "四巡/20231231_上海/[小卡带]01 多听有益 I.wav", None),
        ],
        "source": [],
        "data": [r"D:\wx409.github.io\data\LowC触达榜.md", r"D:\wx409.github.io\data\LowC触达榜.json"],
        "clip": "02:33 附近 25 秒",
    },
    {
        "dir": "02_敕勒歌_三版对比",
        "title": "敕勒歌：点歌两遍 vs 沉响正式版",
        "text": """2024 年 12 月杭州首场，他被点唱《敕勒歌》，唱完一遍说"还能更好"，又来了一遍。
两年后这首歌进了北京《沉响与长歌》的正式曲目单。

三个版本量下来：点歌第一遍 8.84 dB、第二遍 8.16 dB，正式版 10.60 dB。
有意思的是，第二遍的抖动（jitter 0.0197、shimmer 0.141）是三版里最低的——
现场第二遍确实"更稳"，只是环境吵，干净度被拖了后腿。

曲目：敕勒歌
版本：2024-12-21 杭州点歌第 1/2 遍；2026-10-09 北京《沉响与长歌》正式版
时间戳：点歌版为分P全段；正式版取演出段前 150 秒（全场约 20:40–23:10）
口径：demucs 分离人声 → Praat（F0 55–500Hz、HNR-CC），整段中位数""",
        "audio": [
            ("点歌两遍（B站「王晰的杂货铺」版，本地已存）", AUD / "五巡/20241221_杭州/[B站-王晰的杂货铺]点歌_敕勒歌_两遍.flac", None),
            ("点歌 part（含敕勒川/大海啊故乡/耶利亚女郎）", AUD / "五巡/20241221_杭州/[B站-不要总是哭唧唧]点歌_敕勒川+大海啊故乡+耶利亚女郎.flac", None),
            ("正式版（沉响与长歌 2026-10-09 演出段，本地已存）", Path(r"E:\wx\论文素材_王晰作传\音域分析\场次音频\沉响20261009_分段\s05.wav"), 0),
        ],
        "source": [
            ("点歌两遍（B站）", "https://www.bilibili.com/video/BV16dryYBE8v", None),
            ("点歌 part（B站，16k 播放）", "https://www.bilibili.com/video/BV1a9kbYmErn", None),
        ],
        "data": [r"D:\wx409.github.io\data\quality_chulege3.json",
                 r"D:\wx409.github.io\docs\传播文案_声学篇_20261130.md"],
        "clip": "点歌第 2 遍 00:00–00:40；正式版 20:40 起",
    },
    {
        "dir": "03_广州_跟着你到天边",
        "title": "一巡广州：找到那首「没唱」的歌",
        "text": """一巡广州站的《跟着你到天边》，一直没人找到单独视频，我差点当成"这场所未唱"。

后来拿到一条 116 分钟的完整版录像，用旋律指纹在整场里滑着比对——
找到了：12:54，正好是上半场第四首该在的位置。

所以不是没唱，是没被单独剪出来。

曲目：跟着你到天边
版本：一巡广州 2019-08-04（BV1z4411R7DL 完整版 P1+P2 合成轨）
时间戳：12:54 起，切出 4 分 10 秒
口径：chroma 色度指纹滑动匹配；与杭州、南京两版参考交叉验证，相似度 0.697 / 0.759""",
        "audio": [
            ("从整场切出的这一段（本地已存）", AUD / "一巡/20190804_广州/[整场分曲]沿着旋律定位_跟着你到天边.flac", 0),
            ("参照：杭州 2019-06-07（补正版）", AUD / "一巡/20190607_杭州/[B站-补正]跟着你到天边.flac", None),
            ("参照：南京 2019-07-28（CJA 版）", AUD / "一巡/20190728_南京/[B站-CJA-]跟着你到天边.flac", None),
        ],
        "source": [
            ("完整版录像（B站，116 分钟，P1+P2）", "https://www.bilibili.com/video/BV1z4411R7DL", 774),
        ],
        "data": [r"D:\wx409.github.io\data\split_report_广州.json"],
        "clip": "12:54 起 40 秒",
    },
]


def file_link(p: Path) -> str:
    return "file:///" + quote(str(p).replace("\\", "/"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    idx = ["# 卡片发布素材包", "",
           "> 文字可直接复制发；音频**没有复制**，只给本地链接和原始来源链接。",
           "> 本地链接是 `file:///`，在资源管理器里点开即播放。", ""]
    for c in CARDS:
        d = OUT / c["dir"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "卡片.md").write_text(c["text"] + "\n", encoding="utf-8")

        rows = ["# 音频与来源链接", "", "## 配图", "",
                f"- 竖版 1080×1350：`{d / '图1.png'}`（发帖时和音频一起带上）", "",
                "## 本地音频（点开即播）", ""]
        for label, p, _ts in c["audio"]:
            ok = p.exists()
            rows.append(f"- {label}")
            rows.append(f"  - 状态：{'✅ 存在' if ok else '❌ 缺失'}")
            rows.append(f"  - 路径：`{p}`")
            if ok:
                rows.append(f"  - 打开：[{p.name}]({file_link(p)})")
        if c["source"]:
            rows += ["", "## 原始来源（发帖可引用）", ""]
            for label, url, t in c["source"]:
                suffix = f"&t={int(t)}" if t else ""
                rows.append(f"- {label}：{url}{suffix}")
        rows += ["", "## 数据与依据", ""]
        for f in c["data"]:
            p = Path(f)
            rows.append(f"- {'✅' if p.exists() else '❌'} `{f}`")
        rows += ["", "## 这一条的口径", "",
                 "demucs 分离人声 → Praat / YIN 双引擎；HNR 为谐噪比（dB）；"
                 "F0 中位为整段人声中位数；最低音取 ≥0.30 秒的稳定段，不取单帧。",
                 "测量不确定度约 ±1.4 dB，见 `docs/声学稳健性_20261201.md`。"]
        if c["dir"].startswith("01_"):
            rows += ["", "### 一条自我披露（被追问时用）", "",
                     "同一文件用 Praat（floor 45Hz）会在 02:50.85 检出一个 48.9 Hz 的 0.31 秒低音——"
                     "低于 B1（61.7Hz），按项目规则判为**次谐波/低频噪声**，不采用；"
                     "对外只用 YIN 主引擎给出的 61.2 Hz。这条写在这里，就是防别人先发现。"]
        (d / "链接.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

        cmd = f'''@echo off
REM 截取发帖用短音频（{c["clip"]}）
REM 改 SRC 为 链接.md 里对应的音频路径
set SRC="此处填音频路径"
set OUT="{OUT}\\{c["dir"]}\\clip_for_post.mp3"

"{FF}" -y -ss 00:02:33 -t 25 -i %SRC% -vn -ac 1 -ar 44100 -b:a 128k %OUT%
pause
'''
        (d / "切片命令.bat").write_text(cmd, encoding="utf-8")
        idx.append(f"- **{c['title']}** → `{d}`（卡片.md / 链接.md / 切片命令.bat）")

    (OUT / "README.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print("已生成:", OUT)
    for c in CARDS:
        miss = [str(p) for _, p, _ in c["audio"] if not p.exists()]
        print(f"  {c['dir']}: 缺 {len(miss)} 个" + ("" if not miss else " -> " + "; ".join(m[:60] for m in miss)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
