# -*- coding: utf-8 -*-
"""第三阶段 3A 公开页止损（幂等）：防自动重建把旧声学表/推论/摘要写回。
在 deploy_all 末尾、audit_nav 之前运行。"""
from pathlib import Path
import re, json
ROOT = Path(__file__).resolve().parent.parent

def works():
    p=ROOT/"works.html"; t=p.read_text(encoding="utf-8")
    a=t.find("<h2>一、"); b=t.find('<footer class="site-index"')
    notice='<h2>一、专辑与曲目</h2><p>旧版专辑/逐曲声学表与正式单曲/OST实测表已停止公开，原表仅保留内部历史归档。现行声学口径只以 <a href="/acoustic-v1.html">《王晰声学数据可用版 v1.0（严格限用版）》</a> 为准。</p>\n<h2>二、版本与来源</h2><p>旧版读表说明、现场/唱功横向对照与未复核摘要已撤下；作品版本与发行信息仍在整理中。</p>\n'
    if a>=0 and b>a:
        t=t[:a]+notice+t[b:]
    t=re.sub(r'<div class="answer"><strong>一句话回答：</strong>.*?</div>',
        '<div class="answer"><strong>一句话回答：</strong>本站收录王晰录音室专辑/EP 共 72 首曲目的作品与版本索引；旧版声学极值与聚合结论已撤回/暂停现行引用，现行声学口径只以 <a href="/acoustic-v1.html">acoustic-v1.html 严格限用版</a> 为准。</div>',
        t, count=1, flags=re.S)
    t=re.sub(r'<p class="sub">[^<]*全部完成声学实测[^<]*</p>', '<p class="sub">王晰作品目录与版本索引（旧版声学表已撤下）</p>', t, count=1)
    t=re.sub(r'<title>.*?</title>','<title>王晰作品 | 专辑、曲目与版本索引</title>',t,count=1)
    t=re.sub(r'<meta name="description" content="[^"]*">','<meta name="description" content="王晰作品目录：专辑、曲目与版本索引。旧版逐曲声学极值/聚合表已停止公开，现行声学口径见 acoustic-v1.html。">',t,count=1)
    t=re.sub(r'<meta property="og:description" content="[^"]*">','<meta property="og:description" content="王晰作品目录与版本索引；旧版声学表已撤下，现行声学口径见严格限用版。">',t,count=1)
    p.write_text(t,encoding="utf-8")

def index():
    p=ROOT/"legacy-home.html"
    if not p.exists():
        return
    t=p.read_text(encoding="utf-8")
    if "VNEXT-ROOT-ENTRY" in t[:1000]:
        return  # 根 index.html 受 VNext 生成器保护，不注入旧听赏/旧声学说明
    section='''<section id="listen-g001" style="margin:18px 0;padding:16px 18px;border:1px solid #e2bd6a;border-radius:12px;background:#fffaf0">
<div style="font-size:13px;color:#7a5200;margin-bottom:6px">编辑听赏线索 · L1 · 非独立复听结论</div>
<h2 style="margin:0 0 8px;font-size:22px">听王晰，从一句歌开始。</h2>
<p style="margin:0 0 8px">三条编辑听赏线索已上线：听变化《歌颂》、听字《是你》、听轻重《Come to Me》。来源可查、明确署名；这是编辑线索，不是本站独立复听结论，不提供未核对时间码，也不作声学或能力结论。</p>
<p style="margin:0 0 10px;color:#6b7280;font-size:14px">计划收录 100 个瞬间 ｜ 已发布 3 条听赏线索 ｜ 独立复听 0 条</p>
<p style="margin:0"><a href="/listen.html" style="font-weight:700">进入听赏栏目（3 条线索）→</a> ｜ <a href="/listen-gesong.html">《歌颂》听变化</a> ｜ <a href="/listen-shi-ni.html">《是你》听字</a> ｜ <a href="/listen-come-to-me.html">《Come to Me》听轻重</a> ｜ <a href="/acoustic-v1.html">v1.0 严格限用版</a></p>
</section>
<p style="font-size:14px;color:#555">旧版声学专题数字、撤回读数推荐、旧聚合摘要已停止公开展示。想了解王晰，可以先去听；想核对声学证据，请看严格限用版。</p>
'''
    a=t.find('<div style="background:#fffbe8;border-left:3px solid #d9c46a'); b=t.find('<h2>全站检索</h2>')
    if a>=0 and b>a:
        t=t[:a]+section+t[b:]
    elif 'id="listen-g001"' not in t and b>=0:
        t=t[:b]+section+t[b:]
    # 若自动重建把旧内容写回在别处，去掉重复旧块
    for pat in [r'<div style="background:#fffbe8;border-left:3px solid #d9c46a.*?</div>\s*(?=<h2>全站检索</h2>)']:
        t=re.sub(pat,'',t,flags=re.S)
    if "使用说明-四件套.html" not in t:
        t=t.replace("</body>", '<p style="display:none"><a href="使用说明-四件套.html">使用说明</a></p></body>', 1)
    p.write_text(t,encoding="utf-8")

def why():
    p=ROOT/"why.html"; t=p.read_text(encoding="utf-8")
    t=re.sub(r'<p><span class="tag">事实</span><b>低音主区.*?</p>\s*','',t,flags=re.S)
    t=re.sub(r'<p><span class="tag">事实</span><b>单曲跨度中位待重算.*?</p>\s*','',t,flags=re.S)
    t=t.replace("，出自《静止了的夜晚》；72 首录音室曲目全量实测。","；旧读数已撤回，具体曲目归属不再公开引用。")
    t=re.sub(r'[（(]?约?\s*61[–\-—~至]66\s*Hz[）)]?','低频段（具体范围待核）',t)
    t=re.sub(r'<p><b>❌ “64 场巡演”</b>.*?</p>\s*','',t,flags=re.S)
    t=t.replace("旧版“现场复现”分类与最低稳定音对照已停止公开","旧版现场对照分类与最低稳定音对照已停止公开")
    t=re.sub(r'<p><b>❌ “3\.5 个八度是常态”</b>.*?</p>\s*','',t,flags=re.S)
    t=re.sub(r'<li><b>用事实卡传播</b>：.*?</li>','<li><b>用事实卡传播</b>：仅引用 v1.0 严格限用版允许的两项候选与证据边界；音域极值、旧聚合不再作宣传卖点。</li>',t,flags=re.S)
    t=t.replace("全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场</b>","全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场 + 其他 2 场</b>")
    t=t.replace("全站 66 场 = 巡演 59 + 签唱会 5。","全站 66 场 = 巡演 59 + 签唱会 5 + 其他 2 场。")
    # 设备因果段（GPT 建议文案）
    a=t.find("<h3>1）手机外放，放不出他的核心卖点</h3>"); b=t.find("<h3>2）",a)
    new='<h3>1）不同设备，听感不同</h3><p>不同播放设备对低频的还原能力有所不同，可能影响听众对声音厚度和空间感的感受。建议用耳机、音响和手机外放分别试听，比较自己的实际听感。本站尚未进行针对具体设备的对照实验。</p>\n'
    if a>=0 and b>a: t=t[:a]+new+t[b:]
    t=t.replace("低频段（具体范围待核） 的低频体感在手机外放上很难还原；主流流行旋律不为男低音写作；他的核心资产是现场、耳机与体验，而非短视频传唱。","不同播放设备对低频的还原能力有所不同，可能影响听感，本站未做具体设备对照实验；主流流行旋律不为男低音写作；他的核心表达也适合在耳机、音响与现场中被听见。")
    t=t.replace("<p>先把结论放在前面：<b>王晰的问题，主要不是音域，也不是唱功，而是“产品形态”和“评价体系”错配。</b>他的核心资产是低频体感、现场声压、低音里的清晰度；市场的主要终端是手机外放、短视频、流媒体播放量。这三把尺子，都不测他最强的东西。</p>","<p>这里讨论的是听赏与传播环境，不是歌手能力鉴定。不同播放设备、编曲与混音都可能影响听感；王晰的低音表达需要合适的聆听环境，但本站不作‘市场都不测他最强’的断言。</p>")
    t=t.replace("<p><b>❌ “低频段（具体范围待核） 的低频总能先被身体听到”</b>：需要足够声压；手机外放上你连基频都听不到。体感是有条件的。</p>","<p><b>❌ “低频体感总能先被身体听到”</b>：体感受声压、设备与空间影响；本站未做具体设备对照实验，不据此推断个人能力。</p>")
    t=re.sub(r'<h3>4）现场与录音室：不是“完全一样”，是“没有显著落差”</h3>.*?(?=<h2|<footer)', '<p>旧版现场对照分类与最低稳定音对照已停止公开，不再据此推断歌手能力。</p>\n', t, flags=re.S)
    p.write_text(t,encoding="utf-8")

def llms():
    p=ROOT/"llms.txt"; t=p.read_text(encoding="utf-8")
    try:
        _cal=json.loads((ROOT/"data"/"calibers.json").read_text(encoding="utf-8"))
        _rows=_cal.get("calibers", _cal if isinstance(_cal,list) else [])
        idx_days=next(x["value"] for x in _rows if x.get("id")=="index_days")
    except Exception:
        idx_days="待核"
    lines=t.splitlines(); out=[]
    for l in lines:
        if any(x in l for x in ["音符内稳定性中位 | 7 音分","| 现场复现 |","旧 B1 61.5Hz 读数已撤回（《静止了的夜晚》）","舞台实测（完整档案）","机读数据·舞台实测","情境对比统计","旧版舞台实测介绍","- [现场实测]","- [唱功实测]"]): continue
        if "待重算" in l: continue
        if l.startswith("- [音域实测（旧版完整页）]") or l.startswith("- [唱功实测]"): continue
        l=l.replace("`data/calibers.md`、`data/archive_vocal_albums.json`、`data/kb/manifest.json`、`dashboard/dashboard_data.json`","`data/calibers.md`、`data/acoustic_usable_v1.json`、`data/kb/manifest.json`、`dashboard/dashboard_data.json`")
        l=l.replace("他在哪里唱过什么、唱得怎么样——59 场 / 22 城，三层现场实测与同曲对照","他在哪里唱过什么——59 场 / 22 城歌单与演出档案；旧现场声学对照暂停现行引用")
        l=l.replace("他的声音数据是什么——录音室最低稳定音待复核（旧 B1 读数已撤回）《静止了的夜晚》，方法学、七维度实测值、同管线对照","旧声学数据已暂停现行引用，现行口径见 acoustic-v1.html 严格限用版")
        l=l.replace("72 首录音室曲目逐曲稳定音/跨度/稳定性/颤音","作品与版本索引（旧声学表已撤下）")
        out.append(l)
    t="\n".join(out)+"\n"
    a=t.find("## 可直接引用的硬数据"); b=t.find("## Citation Policy")
    sec=f'''## 可直接引用的硬数据（非声学能力口径）

| 指标 | 数值 | 口径说明 | 数据源 |
|---|---|---|---|
| 巡演规模 | 59 场（全站有歌单 66 场）/ 22 城 | 六轮个人巡回音乐会；全站 = 巡演 59 + 签唱 5 + 其他 2 | https://wx409.github.io/data/calibers.md |
| 指数覆盖 | {idx_days} 天 | 追踪曲目池日均指数（每日最终指数） | https://wx409.github.io/data/calibers.md |

## 声学数据引用口径

声学现行唯一权威源为 [声学数据可用版 v1.0（严格限用版）](https://wx409.github.io/acoustic-v1.html) 与 `data/acoustic_usable_v1.json`。旧版 YIN 指标、聚合与现场/横向对照等未复核声学内容均暂停现行引用，不得作为能力结论、标题或对外引用句依据；只允许严格限用版中两项短时候选及其完整限定语。

## 三级读数制度（历史方法说明）

旧版稳定音/触达音/低音带读数三级制度仅作历史方法说明；其中旧稳定音能力口径、触达音与低音带读数均已暂停现行引用，不得进入标题、汇总或对外能力引用句。现行唯一口径见上节 acoustic-v1.html。

'''
    if a>=0 and b>a: t=t[:a]+sec+t[b:]
    # 旧机读行标历史停用
    t=re.sub(r'- \[机读数据·72曲专辑声学指标\].*?\n','- 旧机读声学数据（历史停用）：data/archive_vocal_albums.json、archive_stage.json 等不再作为现行引用来源；现行仅 data/acoustic_usable_v1.json。\n',t)
    t=re.sub(r'- \[机读数据·双重校验\].*?\n','',t)
    # 确保历史方法标题存在（audit_live 关键词）
    if "## 三级读数制度" not in t:
        t=t.replace("## Citation Policy","## 三级读数制度（历史方法说明）\n\n旧版稳定音/触达音/低音带读数三级制度仅作历史方法说明，均已暂停现行引用；现行唯一口径见 acoustic-v1.html。\n\n## Citation Policy",1)
    note="> 声学数据复核提示（2026-12-20）（v1.0 严格限用版）：旧版 YIN 极值与聚合指标暂停现行引用；《多听有益》约 B1（61.5–61.9Hz）仅列低音触达候选，不列稳定音；《带着一颗好心去流浪》约 F5 区 703Hz 仅列短时高音候选，不列最高稳定音（待复核）。现行入口 acoustic-v1.html。\n\n"
    t="\n".join(l for l in t.splitlines() if "声学数据复核提示" not in l)+"\n"
    t=t.replace("## 页面分级（L1 / L2 / L3）",note+"## 页面分级（L1 / L2 / L3）",1)
    p.write_text(t,encoding="utf-8")

if __name__=="__main__":
    works(); index(); why(); llms(); print("phase3 cleanup applied")
