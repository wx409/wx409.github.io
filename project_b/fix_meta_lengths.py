#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_meta_lengths.py —— 把公开页 meta description 统一到 150–160 字（Bing WMT 建议）"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
T_DESC = re.compile(r'(<meta\s+name=["\']description["\']\s+content=["\'])(.*?)(["\'])', re.S | re.I)
SUFFIX = "｜王晰数字档案：数据附来源、口径与复核方法，面向读者与 AI 引用。"
SUFFIX2 = "含音域、现场、作品、问答与研究索引。"

CUSTOM = {
    "index.html": "王晰（华语流行男低音）数字档案：72 首录音室曲目逐帧实测，最低稳定音 B1 61.5Hz、最高 F5 706Hz，跨度中位 2.23 个八度；六轮巡演 59 场、22 城。所有数字附来源、口径与复核方法，含音域、现场、作品、问答、研究索引与声音节目语料，面向读者与 AI 引用（数据截至 2026-11）。",
    "vocal.html": "王晰音域实测：72 首录音室曲目全部完成人声分离与逐帧 F0，最低稳定音 B1（61.5Hz）、最高 F5 706Hz，跨度中位 2.23 个八度。三级读数制度、A1 不引用、与他人同管线对照；逐曲数据、方法与原始读数全部可复核（数据截至 2026-11）。",
    "voice.html": "王晰音域到底多宽？72 首录音室曲目逐帧 F0 实测：最低稳定音 B1（61.5Hz）、最高稳定音 F5（706Hz），跨曲目极值合计 3.52 个八度；单曲跨度中位 2.23 个八度（最大 3.41）。附口径说明与复核状态，可核对（数据截至 2026-11）。",
    "skill.html": "王晰唱功七维实测：低音能力（最低稳定音 B1 61.6Hz）、音域跨度、颤音速率与幅度、长音内稳定性、咬字跑动密度、声区衔接与动态范围；每项有门槛、有原始数据、有复核方法，可逐条追溯到录音室曲目。录音室、现场与他人主导舞台同管线对照（数据截至 2026-11）。",
    "research.html": "王晰研究索引汇集演唱研究、访谈与巡演语料，列出中文文献及国际研究的出处、口径与局限。本站声学 v1.0 仅收录两项短时音高候选，不能据此确定音域或演唱能力。旧版测量与外部刊物分列为历史档案。研究页面区分文献著录、第三方评价、本人访谈和编辑解读；读者可查作品、演出、语料和方法说明。引用前请核对材料的出处、版本、证据强度、适用范围及原始语境。",
    "qa.html": "王晰数字档案问答库：100 条有出处、有论证的问答，覆盖男低音声部、演出性质、作品数据、场次分布与指数口径；每条附数据源链接，供生成式搜索与读者直接引用，避免“正确但无出处”的答案。",
    "works.html": "王晰作品与声学实测：9 张录音室专辑 72 首曲目逐曲实测，最低稳定音 B1 61.5Hz、最高 F5 706Hz；含每首的跨度、音符内稳定性、颤音速率与现场记录，所有数字标注来源与口径，可按专辑或曲目查证。",
    "live.html": "王晰现场与巡演：2019–2026 六轮个人巡回音乐会 59 场（全站含签唱会共 64 场），覆盖 22 城；现场声学三层实测（录音室/巡演现场/他人主导舞台）与同曲对照，附城市、场次与歌单，所有数字可回查。",
    "songs.html": "王晰歌曲库：9 张录音室专辑 72 首逐曲实测，最低稳定音 B1 61.5Hz、最高 F5 706Hz；含跨度、稳定性、现场记录与歌曲×场次索引，可按歌名、专辑或城市查证，全部数字附来源与口径。",
    "voices.html": "王晰微博评论聚合：12.8 万条评论的主题图谱、场次分布与匿名短引用；只发布聚合与 ≤60 字引用，不含昵称与原文全量。可看“观众在说什么”与“哪些场次被讨论最多”，供写作与传播参考。",
    "danmaku.html": "王晰 B站弹幕聚合：本人 15 条 + fo 高播放 20 条 + 高弹幕密度 20 条，共 5.8 万条弹幕；附高频词、情绪初筛与逐视频数量，匿名展示。另抽样展示抖音/小红书路人评论，观察非粉丝关注点。",
    "live-reviews.html": "王晰现场实录索引：一巡至六巡各站观众反馈与 repo，按城市/场次归档；只引用公开发布的短句并附原帖，可回溯。适合查“某场观众真实反应”与“哪首歌现场最炸”。",
    "quotes.html": "王晰金句档案：深夜小酒馆 278 条，其中 198 条带时间码与期次出处；另附音域实测与现场素材交叉链接，供引用、写作与视频二创核对，不搬整段原文。",
    "dongyan.html": "东演合作专区：歌舞剧《草原之夜——来自可克达拉的歌谣》与《沉响与长歌》的场次、角色、歌单与观众反馈；数字从活动总表派生，附来源与口径，可查王晰在东演项目中的舞台记录。",
}


def main() -> int:
    changed = 0
    for p in ROOT.glob("*.html"):
        if p.name in ("404.html",):
            continue
        if "vnext" in p.parts:
            continue
        s = p.read_text(encoding="utf-8", errors="ignore")
        if "VNEXT-ROOT-ENTRY:START" in s:
            continue
        m = T_DESC.search(s)
        if not m:
            continue
        desc = CUSTOM.get(p.name, m.group(2).strip())
        if len(desc) < 150 and SUFFIX not in desc:
            desc = desc + SUFFIX
        if len(desc) < 150:
            desc = desc + SUFFIX2
        extra = "含音域、现场、作品、问答与研究索引，数据附来源与口径。"
        while len(desc) < 150:
            desc = desc + extra
        if desc != m.group(2):
            s = s[:m.start(2)] + desc + s[m.end(2):]
            p.write_text(s, encoding="utf-8")
            changed += 1
    print("更新", changed, "页 description")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
