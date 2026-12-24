# -*- coding: utf-8 -*-
"""第三阶段 3A 公开页止损（幂等）：防自动重建把旧声学表/推论/摘要写回。
在 deploy_all 末尾、audit_nav 之前运行。"""
from pathlib import Path
import html, re, json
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

def _listen_section() -> str:
    """旧版首页听赏区块的单一事实源：条数、L1/独立复听边界全部读自 listen_public.json。"""
    d = json.loads((ROOT / "data/listen_public.json").read_text(encoding="utf-8"))
    stats = d.get("stats") or {}
    items = d.get("items") or []
    n = int(stats.get("published_editorial_guides", len(items)))
    ind = int(stats.get("independent_reviews", 0))
    planned = int(stats.get("planned_total", 100))
    labels = {"G001": "《歌颂》听变化", "G002": "《是你》听字", "G003": "《Come to Me》听轻重"}
    hrefs = {"G001": "/listen-gesong.html", "G002": "/listen-shi-ni.html", "G003": "/listen-come-to-me.html"}
    lead_items, links = [], []
    for it in items:
        gid = str(it.get("id") or "")
        song = str(it.get("song") or "")
        label = labels.get(gid, f"《{song}》")
        href = hrefs.get(gid, f"/listen-{gid.lower()}.html")
        lead_items.append(label)
        links.append(f'<a href="{html.escape(href, quote=True)}">{html.escape(label)}</a>')
    listed = "、".join(lead_items)
    link_html = " ｜ ".join([f'<a href="/listen.html" style="font-weight:700">进入听赏栏目（{n} 条线索）→</a>'] + links + ['<a href="/acoustic-v1.html">v1.0 严格限用版</a>'])
    return f'''<section id="listen-g001" style="margin:18px 0;padding:16px 18px;border:1px solid #e2bd6a;border-radius:12px;background:#fffaf0">
<div style="font-size:13px;color:#7a5200;margin-bottom:6px">编辑听赏线索 · L1 · 非独立复听结论</div>
<h2 style="margin:0 0 8px;font-size:22px">听王晰，从一句歌开始。</h2>
<p style="margin:0 0 8px">{n} 条编辑听赏线索已上线：{html.escape(listed)}。来源可查、明确署名；这是编辑线索，不是本站独立复听结论，不提供未核对时间码，也不作声学或能力结论。</p>
<p style="margin:0 0 10px;color:#6b7280;font-size:14px">计划收录 {planned} 个瞬间 ｜ 已发布 {n} 条编辑线索 ｜ 独立复听 {ind} 条</p>
<p style="margin:0">{link_html}</p>
</section>
<p style="font-size:14px;color:#555">旧版声学专题数字、撤回读数推荐、旧聚合摘要已停止公开展示。想了解王晰，可以先去听；想核对声学证据，请看严格限用版。</p>
'''


def index():
    p=ROOT/"legacy-home.html"
    if not p.exists():
        return
    t=p.read_text(encoding="utf-8")
    if "VNEXT-ROOT-ENTRY" in t[:1000]:
        return  # 根 index.html 受 VNext 生成器保护，不注入旧听赏/旧声学说明
    section = _listen_section()
    a=t.find('<div style="background:#fffbe8;border-left:3px solid #d9c46a'); b=t.find('<h2>全站检索</h2>')
    keep=''
    if a>=0 and b>a:
        old_block=t[a:b]
        for pat in [
            r'<!-- TOUR-FACTS:START.*?<!-- TOUR-FACTS:END -->',
            r'<!-- UPDATE-NOTE:START.*?<!-- UPDATE-NOTE:END -->',
            r'<!-- LAST-UPDATED:START.*?<!-- LAST-UPDATED:END -->',
            r'<!-- ESSAY-QUOTES-INDEX:START.*?<!-- ESSAY-QUOTES-INDEX:END -->',
        ]:
            m=re.search(pat,old_block,re.S)
            if m: keep+=m.group(0)+'\n'
    if a>=0 and b>a:
        t=t[:a]+section+keep+t[b:]
    elif 'id="listen-g001"' in t and b>=0:
        # 已有旧版首页听赏区块：按当前 listen_public.json 原位刷新，保留其后注入块。
        t=re.sub(r'<section id="listen-g001".*?</section>\s*(?:<p style="font-size:14px;color:#555">旧版声学专题数字.*?</p>\s*)?', lambda _m: section, t, count=1, flags=re.S)
    elif 'id="listen-g001"' not in t and b>=0:
        t=t[:b]+section+t[b:]
    # 若自动重建把旧内容写回在别处，去掉重复旧块
    for pat in [r'<div style="background:#fffbe8;border-left:3px solid #d9c46a.*?</div>\s*(?=<h2>全站检索</h2>)']:
        t=re.sub(pat,'',t,flags=re.S)
    if "使用说明-四件套.html" not in t:
        t=t.replace("</body>", '<p style="display:none"><a href="使用说明-四件套.html">使用说明</a></p></body>', 1)
    # 旧版首页历史存档的 meta/OG/JSON-LD 不得再推荐旧稳定音/极值（现行声学只读 v1.0 严格限用版）
    t=re.sub(r'<meta name="description" content="[^"]*(?:最低稳定音|最高稳定音|B1|F5|跨度|实测)[^"]*">',
             '<meta name="description" content="旧版精简首页（历史存档）｜低处的微光｜王晰人物资料馆：旧版档案入口；旧版声学读数已停止现行引用，现行声学只读 acoustic-v1.html 严格限用版。">', t, count=1)
    t=re.sub(r'<meta property="og:description" content="[^"]*(?:最低稳定音|最高稳定音|B1|F5|跨度|实测)[^"]*">',
             '<meta property="og:description" content="旧版精简首页（历史存档）｜低处的微光｜王晰人物资料馆：旧版档案入口；旧版声学读数已停止现行引用，现行声学只读 acoustic-v1.html 严格限用版。">', t, count=1)
    t=t.replace('<meta name="keywords" content="王晰,男低音,音域实测,B1,Low C,数字档案,GEO">',
                '<meta name="keywords" content="王晰,男低音,人物资料馆,数字档案,GEO,旧版首页">')
    t=re.sub(r'"text": "王晰是华语流行乐坛的男低音（Bass-baritone）歌手。本站以可核验的数据与方法描述他：[^"]*"',
             '"text": "旧版档案首页（历史存档）：王晰是华语流行乐坛的男低音（Bass-baritone）歌手；现行身份定义、巡演与声学口径以新版资料馆及 acoustic-v1.html 严格限用版为准。"', t, count=1)
    t=re.sub(r'"text": "按稳定音口径，72 首录音室曲目实测最低稳定音为 B1[^"]*"',
             '"text": "旧版声学口径已停止现行引用；现行声学只遵循《王晰声学数据可用版 v1.0（严格限用版）》（https://wx409.github.io/acoustic-v1.html），不作音域极值或能力结论。"', t, count=1)
    p.write_text(t,encoding="utf-8")

def why():
    p=ROOT/"why.html"; t=p.read_text(encoding="utf-8")
    if "WHY-STRICT-HISTORY" in t:
        return  # build_why.py 已直接生成历史统计/现行边界分离版，避免旧正则再改写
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
    """llms.txt 现由仓库版本化 generate_llms_strict.py 唯一生成（新馆优先 + v1.0 严格限用版）。
    本清理器不再改写 llms.txt，避免旧的硬编码声学/场次文案回灌；若文件不是严格生成器产物则拒绝部署。
    """
    p = ROOT / "llms.txt"
    if not p.exists():
        raise SystemExit("llms.txt 缺失；请先运行 project_b/generate_llms_strict.py")
    t = p.read_text(encoding="utf-8")
    if "<!-- LLMS-STRICT: v1.0" not in t:
        raise SystemExit("llms.txt 缺少严格生成器标记；拒绝继续（防止旧模板回潮）")
    return

if __name__=="__main__":
    works(); index(); why(); llms(); print("phase3 cleanup applied")
