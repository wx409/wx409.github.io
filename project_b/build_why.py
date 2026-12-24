#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_why.py —— 深度长文：换一把尺子看王晰（历史统计 / 现行边界 / 编辑判断分层）。

架构语义（2026-12-24）：
  - 旧版最低稳定音的分布比较 p 值只作为**历史统计档案**保留在本说明页与 data/statistical_*.json，
    并明确：非现行声学能力依据、未进行等效性检验、不显著≠证明相同。
  - 新版根首页与 llms.txt 不展示 p 值，只放可达的历史统计档案链接与非现行边界。
  - 现行声学只遵循《王晰声学数据可用版 v1.0（严格限用版）》两项短候选；不再发布旧 YIN 极值/聚合。
"""
from __future__ import annotations

import datetime
import html
import json
from pathlib import Path

from stat_ref import load_claim, p_all as _stats_pa, p_solo as _stats_ps

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "why.html"


def load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def esc(s):
    return html.escape(str(s if s is not None else ""))


def main():
    claim = load_claim()
    hist = load("data/statistical_value_history.json")
    errata = load("data/statistical_errata.json")
    policy = load("data/acoustic_usable_v1.json")
    setlists = load("data/setlists.json").get("setlists", {})
    cal = {x["id"]: x["value"] for x in load("data/calibers.json").get("calibers", [])}
    tours = [v for v in setlists.values() if v.get("tour") in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡")]
    signing = [v for v in setlists.values() if v.get("tour") == "签唱会"]
    other = [v for v in setlists.values() if v.get("tour") == "其他"]
    shows_all = len(tours) + len(signing) + len(other)
    cities = cal.get("cities", 22)
    n_self = claim["groups"]["A_self"]["n"]
    n_other = claim["groups"]["B_other"]["n"]
    metric = claim["metric"]
    test = claim.get("method", {}).get("test", "Mann–Whitney U 检验（双侧）")
    version = claim.get("current_version", "")
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    pa, ps = _stats_pa(), _stats_ps()
    hist_n = len(hist.get("history") or [])
    errata_n = len(errata.get("records") or [])
    ldjson = json.dumps({
        "@context": "https://schema.org", "@type": "Article",
        "headline": "换一把尺子看王晰｜历史统计与听赏边界",
        "description": "讨论听赏与传播环境，不是歌手能力鉴定。现行声学只读 v1.0 严格限用版；旧版最低稳定音分布比较仅作历史统计档案，非现行声学能力依据，未进行等效性检验。",
        "datePublished": "2026-11-22", "dateModified": today,
        "author": {"@type": "Organization", "name": "王晰数字档案"},
        "publisher": {"@type": "Organization", "name": "王晰数字档案", "url": "https://wx409.github.io/"},
        "mainEntityOfPage": {"@type": "WebPage", "@id": "https://wx409.github.io/why.html"},
        "about": [{"@type": "Person", "name": "王晰"}, {"@type": "Thing", "name": "男低音"}],
    }, ensure_ascii=False)

    page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>换一把尺子看王晰｜历史统计与听赏边界｜王晰数字档案</title>
<meta name="description" content="换一把尺子看王晰：讨论听赏与传播环境，不是歌手能力鉴定。现行声学只遵循 v1.0 严格限用版；旧版最低稳定音分布比较仅作历史统计档案，非现行声学能力依据，不显著不等于完全相同，未进行等效性检验。">
<meta property="og:type" content="article">
<meta property="og:title" content="换一把尺子看王晰｜历史统计与听赏边界">
<meta property="og:description" content="历史统计只作档案，不是现行能力依据；现行声学只读 v1.0 严格限用版。">
<meta property="og:image" content="https://wx409.github.io/assets/share/og_why.png">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="robots" content="index, follow"><meta name="llms" content="1"><link rel="canonical" href="https://wx409.github.io/why.html">
<script type="application/ld+json">{ldjson}</script>
<style>
body{{margin:0;background:#faf9f7;color:#1f2328;font:17px/1.85 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}}
main{{max-width:860px;margin:0 auto;padding:34px 22px 70px}}
h1{{font-size:34px;line-height:1.3;margin:0 0 10px}}
.stand{{font-size:19px;color:#444;border-left:4px solid #a8323d;padding-left:14px;margin:18px 0 26px}}
h2{{font-size:23px;margin:38px 0 10px;border-bottom:1px solid #e6e2dc;padding-bottom:6px}}
h3{{font-size:18px;margin:22px 0 6px}}
p{{margin:10px 0}}
.fact{{background:#fff;border:1px solid #e6e2dc;border-radius:12px;padding:14px 18px;margin:14px 0}}
.fact b{{color:#a8323d}}
.tag{{display:inline-block;font-size:12px;padding:1px 8px;border-radius:20px;background:#f3efe9;color:#6b5320;margin-right:6px}}
.warn{{background:#fffdf8;border:1px solid rgba(184,145,46,.35);border-radius:10px;padding:12px 16px;color:#6b5320;font-size:15px}}
.history{{background:#f6f8fa;border-left:4px solid #6b7280;border-radius:8px;padding:14px 18px;margin:14px 0}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e6e2dc;border-radius:10px;overflow:hidden;margin:12px 0}}
th,td{{padding:8px 12px;border-bottom:1px solid #e6e2dc;font-size:15px;text-align:left}}th{{background:#f3efe9}}
a{{color:#a8323d;text-decoration:none}}
.small{{color:#777;font-size:14px}}
</style></head><body>
<!-- WHY-STRICT-HISTORY: v1.0（由 project_b/build_why.py 生成；历史统计与现行声学边界分离） -->
<main>
<h1>换一把尺子看王晰</h1>
<p class="stand">这里讨论的是听赏与传播环境，不是歌手能力鉴定。</p>
<p class="small"><span class="tag">边界</span>本文把事实、历史统计、解释与判断分开写。不同播放设备、编曲与混音都可能影响听感；本站不作“市场都不测他最强”的断言，也不把历史统计 p 值当作现行声学能力依据。</p>

<h2 id="facts">一、现行可核事实（不是能力排名）</h2>
<div class="fact">
<p><span class="tag">事实</span><b>全站 {shows_all} 场 = 六轮巡演 {len(tours)} 场 + 签唱会 {len(signing)} 场 + 其他有歌单演出 {len(other)} 场</b>，覆盖 {cities} 城。签唱会与其他演出单列，不混入巡演口径。</p>
<p><span class="tag">现行声学边界</span>现行声学只遵循 <a href="/acoustic-v1.html">《王晰声学数据可用版 v1.0（严格限用版）》</a>（机读源 <a href="/data/acoustic_usable_v1.json">data/acoustic_usable_v1.json</a>）：仅记录两项短时音高候选事件及证据边界，<b>不构成完整音域测定，不确认最低音、最高音、最高稳定音或现场音域能力</b>。</p>
<p><span class="tag">候选限定</span>《多听有益》约 61.5–61.9Hz（单次约 0.31–0.34 秒）仅列为<b>低音触达候选</b>，<b>不列稳定音</b>；《带着一颗好心去流浪》中位约 703Hz（约 0.29 秒）仅列为<b>短时高音候选</b>（待复核），<b>不列为已确认最高音或最高稳定音</b>。旧版 YIN 管线极值、现场能力结论与跨度/稳定性/颤音等聚合指标已停止现行引用。</p>
</div>

<h2 id="historical-statistics">二、历史统计档案（仅历史分布比较，不是现行声学能力依据）</h2>
<div class="history">
<p><span class="tag">历史统计</span><b>以下数字仅为旧版最低稳定音测量下的历史分布比较记录</b>（版本 {esc(version)}，来源 <a href="/data/archive_context_compare.json">data/archive_context_compare.json</a>）。它们<b>不是现行声学能力依据</b>，不用于给王晰、录音室或现场的能力排名，也不用于单曲层面的因果推断；旧版测量管线的极值与聚合已停止现行引用，现行声学问题请回到 <a href="/acoustic-v1.html">v1.0 严格限用版</a>。</p>
<p><span class="tag">历史方法</span>历史素材分组：王晰主导录音室专辑 n={n_self}，他人主导（综艺/晚会/商演/饭拍） n={n_other}；历史指标 low_stable.midi 中位数 {metric.get('self')} vs {metric.get('other')}（差值 {metric.get('delta')}），{esc(test)}。仅描述当时收录素材的分布特征；两组素材来源与录制条件不同，不能据此宣称能力相同或存在高低排名。</p>
<p><span class="tag">历史数值</span><b>p_all={pa}、p_solo={ps}</b>（仅独唱敏感性比较）。<b>不显著不等于两组完全相同，也不等于能力等同；未进行等效性检验，不能表述为通过等效性检验。</b></p>
<p class="small">历史权威记录：<a href="/data/statistical_claims.json">统计主记录 statistical_claims.json</a> · <a href="/data/statistical_value_history.json">版本历史 statistical_value_history.json</a>（{hist_n} 条） · <a href="/data/statistical_errata.json">勘误 statistical_errata.json</a>（{errata_n} 条） · <a href="/data/archive_context_compare.json">原始对照 archive_context_compare.json</a>。历史数字仅在上述真实档案与本说明页保留并精确核对；其他当前页不展示这些 p 值，也不把它们写成现行能力结论。</p>
</div>

<h2>三、解释：为什么“被看见”与“被怎样听见”不总同步</h2>
<h3>1）不同设备，听感不同</h3>
<p>不同播放设备对低频的还原能力有所不同，可能影响听众对声音厚度和空间感的感受。建议用耳机、音响和手机外放分别试听，比较自己的实际听感；本站尚未进行针对具体设备的对照实验。</p>
<h3>2）主流流行旋律与声部供给</h3>
<p>主流流行歌的旋律重心常偏中高音区。对低声部而言，拿到什么样的歌、哪些歌为这个声部留出位置，往往比单用“唱得高不高”衡量更重要。这是关于传播与供给环境的解释，不是把任何单一歌手写成市场受害者，也不是对曲库的事实统计结论。</p>
<h3>3）低音的可辨识度来自多重条件的配合</h3>
<p>低声部若同时具备清楚的咬字与合适的空间/混音条件，更容易被听见其细节；这需要专业训练、设备、编曲与现场扩声共同配合。任何“低就一定糊”或“低就一定稳”的单因果说法都过度简化。</p>

<h2>四、判断：更适合被认真听见的场景（编辑观点，不是数据结论）</h2>
<p><span class="tag">判断</span>以下只是编辑提出的听赏与传播假说，不是行业定论、声学结论或榜单预测：</p>
<table>
<tr><th>场景</th><th>为什么值得试听/研究</th></tr>
<tr><td>剧场 / 音乐剧</td><td>剧院空间与现场乐队能呈现声音的层次与叙事；是否适合某角色仍需逐场、逐版本证据。</td></tr>
<tr><td>耳机 / 音响向录音</td><td>录音作品可让人声层次与编排细节更容易被察觉；具体设备差异未做本站对照实验。</td></tr>
<tr><td>朗读 / 有声内容</td><td>清楚咬字与低音色可能形成叙述感；这是待验证的听赏方向，不是已证实的能力排名。</td></tr>
<tr><td>爵士 / Bossa / 慢歌现场</td><td>音色、气息、空间与叙事感可能比单纯高音刺激更关键；保留不同听众的相反意见。</td></tr>
<tr><td>纪录片 / 旁白</td><td>低音与清晰度可能适合解说，但需按具体作品试听与专业评估。</td></tr>
</table>
<p>这些场景的共同点是：体验价值不只由短视频传唱度或单一 p 值决定。但“消费者愿意为什么付费”不是本文实测结论，不能写成已证明的市场规律。</p>

<h2>五、边界：哪些话不宜说</h2>
<div class="fact">
<p><b>不宜说</b>“旧版统计 p 值证明了他现场与录音室能力相同/不同”：历史分布比较不是能力等效性检验，且旧版声学读数已停止现行引用。</p>
<p><b>不宜说</b>“某位歌手的最高稳定音/最低稳定音已确认”：现行 v1.0 仅两项短时候选，已明确不确认极值与稳定音；引用时必须带完整限定语。</p>
<p><b>不宜说</b>“市场一直用普通歌手单价采购他”或“这是行业公认结论”：这些是价值判断或尚未系统验证的假说，应与事实分开。</p>
<p><b>不宜说</b>“64 场巡演”或漏掉其他演出：按现行场次口径，全站 {shows_all} 场 = 六轮巡演 {len(tours)} 场 + 签唱会 {len(signing)} 场 + 其他有歌单演出 {len(other)} 场；不同范围分开标注。</p>
</div>

<h2>六、如果你愿意亲自验证</h2>
<ol>
<li><b>先听，再看标签</b>：选择一首作品，记录版本、设备与实际听感；不要把歌迷摘录当作本站独立复听。</li>
<li><b>查现行声学边界</b>：只读 <a href="/acoustic-v1.html">acoustic-v1.html</a> 与 <a href="/data/acoustic_usable_v1.json">data/acoustic_usable_v1.json</a>，区分低音触达候选、短时高音候选与稳定音/能力结论。</li>
<li><b>查历史统计来源</b>：如研究传播或统计史，请直接读 <a href="/data/statistical_claims.json">statistical_claims.json</a>、<a href="/data/statistical_value_history.json">版本历史</a> 与 <a href="/data/statistical_errata.json">勘误</a>，并保留“非现行能力依据、未作等效性检验”的边界。</li>
</ol>

<p class="small">本文由 project_b/build_why.py 从历史统计主记录与现行 v1.0 边界生成；事实与历史统计可回查数据源，解释与判断为编辑观点，不代表行业定论。最后生成：{today}。返回 <a href="/index.html">新版资料馆首页</a>。</p>
</main></body></html>"""
    OUT.write_text(page, encoding="utf-8")
    print("写入", OUT, "| 历史统计 p_all", pa, "p_solo", ps, "| 全站场次", shows_all)


if __name__ == "__main__":
    main()
