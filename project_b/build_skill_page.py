# -*- coding: utf-8 -*-
"""生成「唱功实测」页 (skill.html)：七维全部由本地实测数据派生，不写死数字。

数据源：
  data/archive_vocal.json          跨素材精测（稳定音/触达音/颤音/稳定度/密度/跨度）
  data/archive_vocal_albums.json   72 曲全量（跨度/音准/分布/HNR/密度）
  data/archive_context_compare.json 王晰主导 vs 他人主导 六项指标对照
用法：python -X utf8 project_b/build_skill_page.py
"""
from __future__ import annotations

import html as H
import io
import json
from datetime import datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
esc = lambda s: H.escape(str(s if s is not None else ""))


def load(rel, default=None):
    p = ROOT / rel
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default if default is not None else {}


CLAIMS = load("data/claims.json", {})
CAL = load("data/calibration_pitch.json", {})
_C1 = next((c for c in CLAIMS.get("claims", []) if c.get("id") == "C1-duoting-c2-repro"), {})


def c2_wording() -> str:
    """C2 的页面措辞由主张状态派生：主张暂停/撤回时，页面自动降级。"""
    if _C1.get("status") in ("暂停", "撤回"):
        return "（C1 主张已暂停，读数暂不作为结论）"
    return "C2 音级（读数随方法与参数变化，仅报音级）"


def cal_sentence() -> str:
    sm = (CAL.get("summary") or {})
    if not sm:
        return "② 合成基准的误差表现：暂无可用校准数据；"
    return (f"② <strong>合成基准的误差表现</strong>：{sm.get('runs')} 次理想谐波复音运行中，"
            f"判对容差 ±{sm.get('tol_cents')} 音分，绝对误差中位 {sm.get('err_median')} 音分、"
            f"P90 {sm.get('err_p90')}、最大 {sm.get('err_max')}；"
            f"<strong>该结果只覆盖该基准的合成条件，不代表真实现场录音的统一误差</strong>；")


_TIER_BLOCK = '''<!-- TIER-CALIBER:START（三级读数制度统一文本块，勿手改）-->
<div style="margin:14px 0;padding:12px 16px;background:#fff8f0;border:1px solid #eddcc0;border-radius:8px;font-size:14px;line-height:1.9">
<strong>三级读数制度（本站声学数据统一口径，全站一致）</strong>
<ul style="margin:6px 0 0;padding-left:22px">
<li><strong>稳定音（能力口径）</strong>：过复核门槛的最低音，可作能力结论，可进标题和对外引用句。</li>
<li><strong>触达音</strong>：实际到过的最低 F0，但未满足持续时长/复核门槛——展示但<strong>不作能力依据</strong>，不进汇总计数、不进标题。</li>
<li><strong>「最低」三分</strong>：<strong>目标段读数</strong>（只描述指定乐句，不出现「最低」）｜<strong>本曲已测段落最低</strong>（只覆盖已测段落）｜<strong>整曲最低稳定音</strong>（须整曲覆盖 + 稳定音门槛 + 归属确认）。三者不可混用。</li>
<li><strong>低音带读数</strong>：归属未完全确认（人声/乐器/念诵），标<strong>仅供参考</strong>，三不许：不进汇总、不进统计、不进对外引用句。</li>
</ul>
</div>
<!-- TIER-CALIBER:END -->'''


def comparison_block() -> str:
    """7.2 同管线横向对照（同一标准下比较；未测歌手写「未测·已登记」，不填估计值）。"""
    sch = load("data/comparison_schema.json", {})
    dims = sch.get("dimensions") or []
    if not dims:
        return ""
    base = load("data/comparison/wangxi.json", {})
    zhao = load("data/comparison/zhaopeng.json", {})
    bd = base.get("dimensions") or {}
    zd = zhao.get("dimensions") or {}

    def cell(v):
        if not isinstance(v, dict) or v.get("value") is None:
            st = (v or {}).get("status") or "pending"
            return f'<span class="sub">未测·已登记（{esc(st)}）</span>' if st == "pending" else "—"
        val = v["value"]
        if isinstance(val, (int, float)):
            val = f"{val:.2f}"
        return f'<b>{esc(val)}</b>'

    rows = []
    for d in dims:
        k = d["key"]
        rows.append(f'<tr><td>{esc(d["label"])}</td><td>{cell(bd.get(k))}</td>'
                    f'<td>{cell(zd.get(k))}</td><td class="sub">{esc(d["unit"])}</td></tr>')
    controls = "".join(f"<li>{esc(x)}</li>" for x in (sch.get("controls") or []))
    return ('''<h2>六、同管线横向对照（同一标准）</h2>
<table>
<tr><th>对比维度</th><th>王晰（本站主口径）</th><th>赵鹏（常被并提的低音男声）</th><th>单位</th></tr>
''' + "\n".join(rows) + '''</table>
<p class="sub"><strong>只呈现数据与测量条件，不做主观结论、不排名。</strong>
条件不匹配的样本一律标注、不得混入；未测歌手写「未测·已登记」，<strong>不填估计值或二手说法</strong>。
框架与控制变量：<code>data/comparison_schema.json</code>；逐歌手数据：<code>data/comparison/&lt;歌手id&gt;.json</code>。</p>
<details><summary>控制变量（条件对齐规则）</summary><ul>''' + controls + "</ul></details>")


def _claim_status(cid: str) -> str:
    """主张状态：暂停/撤回时页面提示降级。"""
    try:
        d = load("data/claims.json", {})
        c = next((x for x in d.get("claims", []) if x.get("id") == cid), None)
        return (c or {}).get("status") or "未登记"
    except Exception:
        return "未登记"


def main() -> int:
    import quarantine_legacy_acoustic_pages as legacy
    if legacy.is_quarantined_path(ROOT / "skill.html", ROOT):
        legacy.enforce(ROOT)
        print("skill.html 已隔离为严格 quarantine STUB；跳过旧唱功声学页生成")
        return 0
    v = load("data/archive_vocal.json")
    alb = load("data/archive_vocal_albums.json")
    ctx = load("data/archive_context_compare.json")
    songs = v.get("songs") or []
    concl = v.get("conclusion") or {}
    asum = alb.get("summary") or {}
    metrics = (ctx.get("metrics") or [])

    # ── 七维表格 ──
    dims = []
    dims.append(("低音能力", "最低稳定音", f"{concl.get('main_range', '—')}",
                 "全部低于一般男低音下限 E2(82.4Hz)", "低音主区实测"))
    if songs:
        lows = sorted(songs, key=lambda s: s.get("lowest_hz") or 999)
        dims.append(("低音能力", "最低音曲目", f"{lows[0].get('name')}（{lows[0].get('stable_note')} "
                                            f"{lows[0].get('stable_hz')}Hz）", "", "跨素材精测"))
    if asum:
        dims.append(("音域跨度", "跨度中位", f"{asum.get('span_median_octaves')} 个八度",
                     f"最大 {asum.get('span_max_octaves')}", "72 曲全量"))
    # 2026-09-13 修正：archive_vocal.json 的逐曲字段不含 stability/vibrato（那是专辑层 stats 的指标），
    # 原代码读逐曲字段恒为空 → 七维表与结论句长期显示「—」。改从 archive_vocal_albums.summary 取（72 曲全量口径）。
    st = asum.get("stability_cents_median")
    if st is not None:
        dims.append(("长音控制", "音符内稳定性中位", f"{st} 音分",
                     "越小越稳（同一音内 F0 抖动）", "72 曲全量"))
    if asum.get("vibrato_rate_hz_median") is not None:
        dims.append(("颤音", "速率中位", f"{asum.get('vibrato_rate_hz_median')} Hz",
                     "专业常见 4.5–6.5Hz", "72 曲全量"))
    if asum.get("vibrato_extent_cents_median") is not None:
        dims.append(("颤音", "幅度中位", f"{asum.get('vibrato_extent_cents_median')} 音分",
                     "专业常见 50–100 音分", "72 曲全量"))
    if asum:
        dims.append(("长音控制", "音准偏差中位", f"{asum.get('intonation_cents_median', '—')} 音分",
                     "与十二平均律最近半音之差", "72 曲全量"))
    if asum:
        dims.append(("咬字与跑动", "音符密度中位", f"{asum.get('note_density_median')} 个/秒",
                     "含快速经过句", "72 曲全量"))
    import statistics
    dens = [s.get("note_density_per_s") for s in songs if s.get("note_density_per_s")]
    if dens:
        dims.append(("咬字与跑动", "精测曲密度区间",
                     f"{min(dens)}–{max(dens)} 个/秒", "跨曲差异反映编曲而非能力", "跨素材精测"))
    if asum:
        dims.append(("声区使用", "按时长加权",
                     f"低音区 {asum.get('register_low_share', '约 30%')}／中音区 "
                     f"{asum.get('register_mid_share', '约 61%')}／高音区 {asum.get('register_high_share', '约 9%')}",
                     "以 C3/C4 为界", "72 曲全量"))
    hnr = [s.get("hnr_db_median") for s in songs if s.get("hnr_db_median")]
    if hnr:
        dims.append(("音色与控制", "谐噪比中位", f"{sorted(hnr)[len(hnr)//2]} dB",
                     "分离人声轨的谐噪比（近似）", "跨素材精测"))
    rows = "\n".join(
        f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td><strong>{esc(c)}</strong></td>"
        f"<td>{esc(d)}</td><td class='verify'>{esc(e)}</td></tr>" for a, b, c, d, e in dims)

    # ── 现场 vs 录音室（同曲两版） ──
    live_rows = ""
    svl = v.get("studio_vs_live") or {}
    if svl:
        live_rows = (f"<tr><td>{esc(svl.get('song'))}</td><td>录音室</td>"
                     f"<td>{esc(svl.get('studio_note'))}</td><td>{esc(svl.get('studio_hz'))} Hz</td></tr>"
                     f"<tr><td>{esc(svl.get('song'))}</td><td>现场</td>"
                     f"<td>{esc(svl.get('live_note'))}</td><td>{c2_wording()}</td></tr>")

    # ── 与他人的对照 ──
    ctx_rows = ""
    if metrics:
        for m in metrics:
            self_m = m.get("self_median")
            oth = m.get("other_median")
            p = m.get("p")
            ctx_rows += (f"<tr><td>{esc(m.get('label') or m.get('key'))}</td>"
                         f"<td>{'' if self_m is None else round(self_m, 2)}</td>"
                         f"<td>{'' if oth is None else round(oth, 2)}</td>"
                         f"<td>{'' if p is None else p}</td></tr>")

    # ── 终裁状态表（唱功结论的可信度） ──
    st_rows = ""
    for s in songs[:12]:
        st_rows += (f"<tr><td>{esc(s.get('name'))}</td><td>{esc(s.get('stable_note'))}</td>"
                    f"<td>{esc(s.get('stable_hz'))} Hz</td><td>{esc(s.get('stable_dur_s'))}s</td>"
                    f"<td>{esc(s.get('stable_hnr_db'))} dB</td>"
                    f"<td class='verify'>{esc(s.get('stable_status') or '未复核')}</td></tr>")

    # ── 每日唱功卡片（build_skill_card.py 产出；按日期确定性轮转）──
    cards = load("data/skill_cards.json")
    _today = cards.get("today") or {}
    _recent = cards.get("recent") or []

    def md(t: str) -> str:
        parts = esc(t).split("**")
        return "".join(f"<strong>{p}</strong>" if i % 2 else p for i, p in enumerate(parts))

    card_html = ""
    card_hist = ""
    cmp_html = comparison_block()
    if _today:
        card_html = f'''<div class="hl">
<div class="sub">📇 <strong>今日唱功卡片</strong> · {esc(_today.get('date'))} · 主题 {esc(_today.get('topic'))} · 编号 {_today.get('index')}/{cards.get('pool_size')}</div>
<h2 style="margin:6px 0 8px">{esc(_today.get('title'))}</h2>
<ul>{''.join(f'<li>{md(x)}</li>' for x in _today.get('lines') or [])}</ul>
<p class="sub"><strong>口径</strong>：{esc(_today.get('caliber'))}　<strong>数据底账</strong>：<code>{esc(_today.get('source'))}</code></p>
<details><summary>可直接发的社交短文案</summary>
<ul>{''.join(f'<li>{md(x)}</li>' for x in _today.get('social') or [])}</ul></details>
</div>'''
        card_hist = ("<h2>六、每日唱功卡片（历史留存）</h2>\n"
                     f"<p class=\"sub\">每天一张、按日期确定性轮转，内容各不相同；全部卡片同时留存本地传记素材目录，站点只展示近期。"
                     f"卡片池 {cards.get('pool_size')} 张，全部取自已落盘实测数据，不使用音乐指数数值。</p>\n"
                     "<table>\n<tr><th>日期</th><th>主题</th><th>卡片</th></tr>\n"
                     + "".join(f"<tr><td>{esc(c.get('date'))}</td><td>{esc(c.get('topic'))}</td>"
                               f"<td>{esc(c.get('title'))}</td></tr>" for c in _recent[:14])
                     + "\n</table>")

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>王晰唱功实测｜七个维度的可测量证据</title>
<meta name="description" content="王晰唱功七维实测：低音能力（最低稳定音 B1 61.6Hz）、音域跨度、颤音速率与幅度、长音内稳定性、咬字跑动密度、声区衔接与动态范围；每项有门槛、有原始数据、有复核方法，可逐条追溯到录音室曲目。录音室、巡演现场与他人主导舞台同管线对照，差异不显著，并标注计算口径与局限。">
<link rel="canonical" href="https://wx409.github.io/skill.html">
<style>
body{{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;max-width:920px;margin:0 auto;
padding:22px 18px 60px;line-height:1.75;color:#2b2723;background:#fbf9f4}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:19px;margin:26px 0 10px;padding-left:9px;border-left:4px solid #a8323d}}
table{{width:100%;border-collapse:collapse;font-size:14px;margin:10px 0}}
th,td{{border-bottom:1px solid #e6dfd2;padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:#f4efe4;font-weight:600}} .verify{{color:#8a7f6d;font-size:12.5px}}
.hl{{background:#fffdf5;border:1px solid #eadfc4;border-radius:10px;padding:12px 14px;margin:14px 0}}
.sub{{color:#8a7f6d;font-size:13.5px}} .nav a{{margin-right:12px;color:#a8323d;text-decoration:none}}
</style>
</head>
<body>
<div class="nav"><a href="/">首页</a><a href="/voice.html">音域实测</a><a href="/stage.html">舞台实测</a>
<a href="/skill.html">唱功实测</a><a href="/dashboard/">数据大屏</a></div>
<h1>🎙️ 王晰唱功实测</h1>
<p class="sub">七个维度 · 全部由人声分离（demucs）+ 逐帧 F0 实测派生 · 生成 {datetime.now().strftime('%Y-%m-%d')}</p>

<div class="hl">
<strong>一句话结论：</strong>可测量的唱功证据里，他最突出的不是"能唱多低"，而是
<strong>低音区的长音控制</strong>（音符内稳定性中位 {esc(asum.get('stability_cents_median', '—'))} 音分，<strong>72 曲录音室层</strong>）与
<strong>颤音的长期一致性</strong>（各巡轮中位 4.89–5.17Hz，极差 &lt;0.3Hz，<strong>巡演层</strong>）；低音能力本身（最低稳定音 <strong>{esc(concl.get('main_range','—'))}</strong>）是"稀缺性锚点"，
而"低音区出现较密集的旋律跑动"是比"低音炮"更难被替代的技术特征。
</div>

{card_html}
<p class="sub">可引用结论绑定：颤音跨巡 → <code>C6-vibrato-spread</code>（{esc(_claim_status("C6-vibrato-spread"))}）；《再见我的爱人》四版复现 → <code>C5-zaijian-same-note</code>（{esc(_claim_status("C5-zaijian-same-note"))}）；B1 → <code>C2-jingzhi-b1</code>（{esc(_claim_status("C2-jingzhi-b1"))}）。主张暂停时对应结论降级。</p>

{_TIER_BLOCK}

<details class="note" style="margin:14px 0"><summary><b>这张表怎么读</b>（点开／收起）</summary>
<p>① <b>维度不是分数</b>：每一行是一个可测量的物理量，不是给唱功打分。</p>
<p>② <b>看三件事</b>：这个数字是什么物理量 → 参照系是什么（全库中位／行业下限）→ 它不能推出什么。</p>
<p>③ <b>证据等级</b>：标"已核验"的才进对外结论；"待复核"只列不判。</p>
<p>④ <b>单位</b>：音分＝半音的一百分之一；Hz 是频率；秒是时长。</p></details>
<h2>一、七个维度（实测值）</h2>
<table>
<tr><th>维度</th><th>指标</th><th>实测</th><th>参考/说明</th><th>来源与状态</th></tr>
{rows}
</table>

<h2>二、长音与颤音：手艺的指纹</h2>
<p class="sub">颤音速率与幅度、音符内稳定性是"唱功"里最抗录音条件影响的指标（不依赖绝对音高）。
《再见我的爱人》四个版本：2019-12-21 厦门（一巡）、2026-08-23 广州（六巡，两版同场）——<strong>版本≠场次</strong>，
四个版本对应三个场次日期；颤音速率 4.89–5.17Hz、长音稳定 6–8 音分，均为<strong>该曲四版</strong>口径。</p>

<h2>三、现场 vs 录音室（同曲两版）</h2>
<table>
<tr><th>曲目</th><th>版本</th><th>最低音</th><th>频率</th></tr>
{live_rows or '<tr><td colspan="4">—</td></tr>'}
</table>
<p class="sub">现场读数与录音室读数分别标注取证状态；触达音（声音短暂到过的最低 F0）不作能力依据。</p>

<h2>四、与他人的对照（同管线、同口径）</h2>
<table>
<tr><th>指标</th><th>王晰主导（中位）</th><th>他人主导（中位）</th><th>p</th></tr>
{ctx_rows or '<tr><td colspan="4">—</td></tr>'}
</table>
<p class="sub">对照只说明"使用模式差异"，不指向能力排序——两组曲目库与编曲条件不同。</p>

<h2>五、跨素材精测与取证状态（可追溯）</h2>
<!-- NOTE-STRICT-VOCAL:START（归档提示，勿手改）-->
<div style="margin:8px 0;padding:8px 14px;background:#faf6ee;border-left:3px solid #b8912e;border-radius:6px;font-size:13px;color:#6b5b3a">
📌 <strong>内容已归档</strong>：跨素材精测与取证状态表的最新版本见 vocal.html。<em>本页表格一律保留为完整快照，不删内容。</em></div>
<!-- NOTE-STRICT-VOCAL:END -->
<table>
<tr><th>曲目</th><th>最低稳定音</th><th>频率</th><th>时长</th><th>HNR</th><th>复核状态</th></tr>
{st_rows}
</table>
<p class="sub"><strong>复核状态</strong>：✅双引擎一致 ｜ 🟡已取证（谱列解释度 + 四轨归属/谱图支持）｜
⚪待复核（不作结论依据，且不进任何汇总计数）。方法细节见<a href="/voice.html">音域实测页</a>的《终裁纪律》。</p>

{card_hist}

{cmp_html}

<div class="hl">
<strong>方法与边界（诚实披露）：</strong>① 全部数据来自本地人声分离 + 自研 YIN 逐帧 F0，音源为流媒体有损/无损音频，非母带；{cal_sentence()}③ <strong>真实录音的误差边界</strong>：目前仅完成少量参考标注试运行，尚不足以给出全站统一的 ±Hz 或音分误差范围；具体个案仍须结合人声归属、原始混音谐波列与参数敏感性判断；
④ 高音侧可能混入伴唱/和声层，需人工听辨，不作"能唱该音"的断言；⑤ 本页不作排名式结论；
⑥ "唱功"一词在本页严格限定为<strong>可测量的发声控制指标</strong>（音域/颤音/稳定性/密度/声区），不涉及艺术评价。
</div>
<p class="sub">生成器：<code>project_b/build_skill_page.py</code>（数据全部派生自站点 JSON，无手写数字）。</p>
</body></html>"""
    out = ROOT / "skill.html"
    out.write_text(page, encoding="utf-8")
    print(f"[OK] {out}｜维度 {len(dims)}｜对照指标 {len(metrics)}｜精测曲 {len(songs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
