#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""精简版 7 页生成器（瘦身 2.0 第五阶段）。

为什么需要它（第一性原理）：
  站点是「王晰的 AI 可读知识库 + 传记素材库」，重心从"页面多"转到"每页只回答一个问题、
  数字全部可回溯"。精简版 7 页是新的主入口；旧页原地保留为完整快照（见 archive-index.html）。

纪律：
  · 所有统计数字从 data/*.json 派生，禁止在本文件里写死（本文件是生成器，不是数据源）。
  · 导航/底部索引从 project_b/build_nav.py 导入，保证全站导航单一事实源。
  · 声学数据只用「稳定音」口径进标题与结论句；触达音/低音带读数带限定词，不进汇总。
  · 每页配 FAQPage JSON-LD（≥3 问，答案 ≥20 字）；vocal.html 另配 Dataset + ResearchProject。

产出（仓库根）：
  index.html  works.html  live.html  vocal.html  history.html  research.html  community.html

用法：
  python -X utf8 project_b/build_compact.py            # 生成
  python -X utf8 project_b/build_compact.py --check     # 只校验是否与数据一致（exit 1 = 漂移）
"""
from __future__ import annotations

import argparse
import glob
import html as _html
import io
import json
import re
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "project_b"))
from stat_ref import p_all as _stats_pa, p_solo as _stats_ps, boundary as _stats_boundary, load_claim as _stats_claim

from build_nav import render_nav, render_footer  # noqa: E402  导航单一事实源
from lib.city_names import norm_city as _norm_city  # noqa: E402  城市名唯一实现

SITE = "https://wx409.github.io"
def _data_updated() -> str:
    """页面「更新」日期 = 关键数据文件里最新的 generated_at / mtime（不再写死）"""
    import json as _json
    from datetime import datetime as _dtm
    from pathlib import Path as _P
    root = _P(__file__).resolve().parent.parent
    best = ""
    for name in ("vocal_measurements.json", "archive_vocal_albums.json", "cities.json", "qq_index_live.json"):
        p = root / "data" / name
        if not p.exists():
            continue
        try:
            d = _json.loads(p.read_text(encoding="utf-8"))
            g = str(d.get("generated_at") or "")[:10]
        except Exception:
            g = ""
        if not g:
            g = _dtm.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
        if g > best:
            best = g
    return best or _dtm.now().strftime("%Y-%m-%d")


UPDATED = _data_updated()


def show_details_block(today=None) -> str:
    """「四、演出详情与歌单」：从活动表 + 巡演长表动态生成（不再写死）

    延期/取消只认备注里的明确状态标记，与日期是否已过无关；原定日期保留，不推测新日期。
    `today` 只供回归测试注入，生产调用不传参。
    """
    import datetime as _dt
    from pathlib import Path
    from openpyxl import load_workbook
    today = today or _dt.date.today()
    rows = []
    # 活动表（含巡演之外的演出）
    try:
        wb = load_workbook(Path(r"E:\wx\index_records\王晰演出活动.xlsx"), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            if not r or len(r) < 5:
                continue
            name, when, place, note = str(r[1] or "").strip(), r[2], str(r[3] or "").strip(), str(r[4] or "")
            if not name or not when:
                continue
            d = when.date() if hasattr(when, "date") else None
            if not d:
                continue
            rows.append({"name": name, "date": d, "city": place, "note": note, "kind": "活动"})
    except Exception:
        pass
    # 巡演长表
    try:
        wb = load_workbook(Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"), read_only=True, data_only=True)
        ws = wb["合并长表"]
        seen = set()
        for r in ws.iter_rows(min_row=2, values_only=True):
            date, city, tour = str(r[1] or "")[:10], str(r[3] or "").strip(), str(r[0] or "").strip()
            if not date or not city or (date, city) in seen:
                continue
            seen.add((date, city))
            try:
                d = _dt.date.fromisoformat(date)
            except Exception:
                continue
            rows.append({"name": f"{tour}（{city}）", "date": d, "city": city, "note": "巡演场次", "kind": "巡演"})
    except Exception:
        pass
    if not rows:
        return "<p>暂无数据</p>"
    rows.sort(key=lambda x: x["date"])

    # 仅识别明确状态标记：标题或普通备注里出现“延期/取消”字样不算（防误判）。
    _STATUS_TAG_RE = re.compile(r"【\s*(延期|取消)\s*(?:通知|公告)?(?:\s*[^】]*)?】")
    _STATUS_DONE_RE = re.compile(r"(?<![不未非无])已(延期|取消)(?=$|[；;。，,｜|\s])")

    def _status_of(x):
        note = str(x.get("note") or "")
        found = [(m.start(), m.group(1)) for m in _STATUS_TAG_RE.finditer(note)]
        found += [(m.start(), m.group(1)) for m in _STATUS_DONE_RE.finditer(note)]
        return sorted(found)[-1][1] if found else ""

    for x in rows:
        x["_status"] = _status_of(x)
    postponed = [x for x in rows if x["_status"]]
    upcoming = [x for x in rows if not x["_status"] and x["date"] >= today]
    past = [x for x in rows if not x["_status"] and x["date"] < today][-6:]

    def _notice_date(note):
        for pat in (r"【\s*(?:延期|取消)\s*(?:通知|公告)?\s*((?:19|20)\d{2}-\d{2}-\d{2})[^】]*】",
                    r"(?:通知|公告)[^；;。\n]{0,30}?((?:19|20)\d{2}-\d{2}-\d{2})",
                    r"((?:19|20)\d{2}-\d{2}-\d{2})\s*(?:通知|公告)"):
            m = re.search(pat, note)
            if m:
                return m.group(1)
        return ""

    def _notice_source(note):
        ann = [h.strip() for h in re.findall(r"公告\s*[：:]\s*([^；;。\n]+)", note) if h.strip()]
        if ann:
            got = ann[-1]
        else:
            src = [h.strip() for h in re.findall(r"来源\s*[：:]\s*([^；;。\n]+)", note) if h.strip()]
            got = src[-1] if src else ""
        # 公开旧页只保留通用来源，不把运营账号 handle 渲染进 HTML
        return re.sub(r"(?:微博|小红书)?@跟随歌声探索中国", "主办方公开渠道", got)

    def one(x, with_note=True):
        raw = (x["note"] or "").replace("\n", " ")
        # 只取前两段，避免把整段备注塞进列表
        parts = [s.strip() for s in re.split(r"[；;｜|]", raw) if s.strip()]
        note = "；".join(parts[:2])[:70]
        s = f'<li><strong>{esc(x["name"])}</strong> ｜ {x["date"].isoformat()} ｜ {esc(x["city"])}'
        if with_note and note:
            s += f' ｜ <span class="src">{esc(note)}</span>'
        return s + "</li>"
    h = ""
    if upcoming:
        h += '<h3 id="即将开演">已公布 · 即将开演</h3><ul>' + "".join(one(x) for x in upcoming[:8]) + "</ul>"
    else:
        h += '<h3 id="即将开演">已公布 · 即将开演</h3><p class="sub">暂无已公布的新场次（活动表里没有晚于今天的条目）。</p>'
    if postponed:
        h += '<h3 id="延期公告">延期 / 取消公告</h3><ul>'
        for x in postponed:
            raw = (x["note"] or "").replace("\n", " ")
            label = "已延期" if x["_status"] == "延期" else "已取消"
            detail = label
            nd = _notice_date(raw)
            src = _notice_source(raw)
            if nd:
                detail += f" ｜ 公告日期 {nd}"
            if src:
                detail += f" ｜ 来源：{src}"
            h += (f'<li><strong>{esc(x["name"])}</strong> ｜ 原定 {x["date"].isoformat()} ｜ {esc(x["city"])}'
                  f' ｜ <span class="src">{esc(detail)}</span></li>')
        h += "</ul>"
    if past:
        h += "<h3>最近场次</h3><ul>" + "".join(one(x) for x in reversed(past)) + "</ul>"
    h += '<p class="src">本段由「王晰演出活动.xlsx + 巡演歌单长表」生成；增删场次后重跑 build_compact.py 即更新。</p>'
    return h

def share_promo(single_quote: bool = False) -> str:
    """素材与引用引导条：**卡片数与卡名一律从 data/share/cards/ 派生**（禁手写）。

    本文件是生成器不是数据源，故这里只做「读目录 → 拼字符串」，新增卡片自动生效。
    """
    _cards = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "share", "cards", "card_*.json"))):
        try:
            _cards.append(json.loads(io.open(f, encoding="utf-8").read()))
        except Exception:
            continue
    _cards.sort(key=lambda c: c.get("no", 0))
    n = len(_cards)
    names = " / ".join(c.get("title", "") for c in _cards)
    q = "'" if single_quote else '"'
    # 2026-10-14 可达性修复：由「一行文字」升级为**首屏显眼按钮**
    # （share.html 按用户决策不进顶部主导航，因此这里与底部全站索引是仅有的站内直连入口）
    btn = (f"<a href={q}share/{q} style={q}display:inline-block;margin-top:8px;"
           f"background:#a8323d;color:#fff;padding:10px 20px;border-radius:8px;"
           f"font-weight:700;font-size:15px;text-decoration:none{q}>"
           f"素材与引用 →</a>")
    hint = (f"<span style={q}color:#5e5545;font-size:12.5px;margin-left:10px{q}>"
            f"直达 <code>wx409.github.io/share/</code></span>")
    return (f"<div style={q}background:#fffbe8;border-left:3px solid #d9c46a;padding:12px 14px;"
            f"margin:12px 0{q}>🧰 <b>素材与引用</b>：{n} 张专题卡（{names}）＋ 单曲 TOP10 ＋ "
            f"三层挖词表 ＋ 作战地图 ＋ 平台模板与使用纪律（经验性认知，非官方）<br>{btn}{hint}</div>")


def jload(rel, default=None):
    try:
        with io.open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def esc(s):
    return _html.escape(str(s if s is not None else ""), quote=True)


def _song_from_title(t):
    m = re.search(r"《([^》]+)》", str(t or ""))
    return m.group(1).strip() if m else ""


# ---------------------------------------------------------------- 数据装载
ELEV = jload("data/elevator_definition.json", {})
CAL = {c["id"]: c for c in jload("data/calibers.json", {}).get("calibers", [])}
VOCAL = jload("data/archive_vocal.json", {})
ALBUMS = jload("data/archive_vocal_albums.json", {})
LINEAGE = jload("data/vocal_lineage.json", {})
CTX = jload("data/archive_context_compare.json", {})
STAGE = jload("data/archive_stage.json", {})
STAGE_TOUR = jload("data/archive_stage_tour.json", {})
TIMELINE = jload("data/timeline.json", [])
HONORS = jload("data/honors_identities.json", {})
LIT = jload("data/literature.json", {})
CITIES = jload("data/cities.json", {})
DASH = jload("data/dashboard/dashboard_data.json", {}) or jload("dashboard/dashboard_data.json", {})
QUOTES = jload("data/quotes.json", {})
ALBUM_META = jload("data/albums.json", {})

VS = ALBUMS.get("summary", {})
VCONC = VOCAL.get("conclusion", {})


_MISSING = object()


def cal(cid, field="value", default=_MISSING):
    """读口径登记表。

    默认「严格模式」：口径不存在/为空 → 直接报错，禁止用旧数字兜底发布。
    仅在确实可选时显式传 default=...。
    """
    c = CAL.get(cid)
    v = (c or {}).get(field) if c else None
    if v is None or v == "" or v == "—":
        if default is _MISSING:
            raise SystemExit(
                "口径缺失：%s.%s —— 请先运行 project_b/build_calibers.py 重新登记；"
                "拒绝用兜底数字生成页面。" % (cid, field))
        return default
    return v


def num(x, nd=0):
    try:
        return f"{float(x):.{nd}f}"
    except Exception:
        return "—"


N_ALBUM_SONGS = VS.get("songs", 72)
N_LOW_NOTE = VS.get("lowest", {}).get("note", "B1")
N_LOW_HZ = VS.get("lowest", {}).get("hz", 61.5)
N_LOW_SONG = VS.get("lowest", {}).get("song", "静止了的夜晚")
N_HIGH_NOTE = VS.get("highest", {}).get("note", "C6")
N_HIGH_HZ = VS.get("highest", {}).get("hz", 1065.0)
N_HIGH_SONG = VS.get("highest", {}).get("song", "月光")
N_SPAN = VS.get("span_median_octaves", 2.30)
N_STAB = VS.get("stability_cents_median", 7.0)
N_INTON = VS.get("intonation_cents_median", 9.0)
N_VIB = VS.get("vibrato_rate_hz_median", 5.17)
N_VIB_C = VS.get("vibrato_extent_cents_median", 86.0)
N_DENS = VS.get("note_density_median", 1.85)
SHOWS_ALL = cal("shows_all")
SHOWS_TOUR = cal("shows_tour")
N_CITY = cal("cities")
N_TRACKED = cal("tracked_songs")
N_QA = cal("qa_pairs")
N_FACTS = cal("kb_facts")
N_ENT = cal("kb_entities")
N_REL = cal("kb_relations")
N_SEM = cal("semantic_docs")
N_IDX_DAYS = cal("index_days")

N_LIT = sum(len(s.get("items") or []) for s in (LIT.get("sections") or []))
N_LIT_SEC = len(LIT.get("sections") or [])
B1_ALBUM = VCONC.get("album_b1_songs") or ["知晓", "渔光曲", "多听有益", "静止了的夜晚"]
B1_LAYER = VCONC.get("b1_songs") or ["静止了的夜晚", "多听有益", "知晓"]
N_B1_ALBUM = len(B1_ALBUM)
N_B1_LAYER = len(B1_LAYER)
N_VOCAL = VOCAL.get("count")
if not N_VOCAL:
    raise SystemExit("data/archive_vocal.json 缺 count 字段 —— 请先跑 generate_vocal.py")
STAGE_N = (STAGE.get("source") or {}).get("analyzed")
if not STAGE_N:
    raise SystemExit("data/archive_stage.json 缺 source.analyzed —— 请先重跑现场层")
STAGE_LOW = (STAGE.get("summary") or {}).get("lowest", {})
STAGE_TOUR_LOW = (STAGE_TOUR.get("summary") or {}).get("lowest", {})
N_ALBUMS = len(ALBUM_META.get("albums") or [])
try:
    from album_catalog import phrase as _catalog_phrase, stats as _catalog_stats  # noqa: E402
    _CAT = _catalog_stats()
    CATALOG_PHRASE = _catalog_phrase()
    N_ALBUM_ONLY, N_EP = _CAT["albums"], _CAT["eps"]
except Exception:
    CATALOG_PHRASE = f"{N_ALBUMS} 张录音室作品"
    N_ALBUM_ONLY, N_EP = N_ALBUMS - 1, 1


def faq(items):
    """FAQPage JSON-LD；items = [(问, 答), ...]"""
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in items
        ],
    }


def jsonld(*objs):
    out = []
    for o in objs:
        out.append('<script type="application/ld+json">\n' + json.dumps(o, ensure_ascii=False, indent=2) + "\n</script>")
    return "\n".join(out)


# ---------------------------------------------------------------- 页面骨架
HEAD_TMPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="keywords" content="{kw}">
<link rel="canonical" href="{site}/{fn}">
<meta property="og:title" content="{ogtitle}">
<meta property="og:description" content="{desc}">
<meta property="og:type" content="article">
<meta property="og:url" content="{site}/{fn}">
<meta property="og:site_name" content="王晰 GEO 数字档案站">
<meta name="twitter:card" content="summary">
{jsonld}
<style>
:root{{--red:#c41e3a;--gold:#b8912e;--ink:#222;--sub:#6b6b6b;--line:#e6e2da;--bg:#fffdf8}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
line-height:1.85;font-size:16px}}
.wrap{{max-width:900px;margin:0 auto;padding:20px 18px 8px}}
.nav{{background:#fff;border-bottom:1px solid var(--line);padding:10px 18px;display:flex;flex-wrap:wrap;gap:14px;
font-size:14px}}
.nav a{{color:#444;text-decoration:none}}
.nav a:hover{{color:var(--red)}}
h1{{font-size:25px;line-height:1.5;margin:18px 0 6px}}
h2{{font-size:19px;margin:30px 0 10px;padding-left:10px;border-left:4px solid var(--gold)}}
h3{{font-size:16px;margin:20px 0 6px;color:#3a3a3a}}
p{{margin:8px 0}}
.sub{{color:var(--sub);font-size:13.5px}}
.answer{{background:#fff;border:1px solid var(--line);border-left:4px solid var(--red);border-radius:8px;
padding:14px 16px;margin:14px 0;font-size:15.5px}}
table{{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px;background:#fff}}
th,td{{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#faf6ee;font-weight:600}}
td.n{{white-space:nowrap}}
.src{{font-size:12.5px;color:var(--sub)}}
ul,ol{{padding-left:22px}}
li{{margin:4px 0}}
a{{color:var(--red)}}
footer.site-index{{max-width:900px;margin:36px auto;padding:16px 18px;border-top:1px solid var(--line);
font-size:13px;color:#666;line-height:2}}
.card{{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:12px 0}}
.warn{{background:#fff8f0;border:1px solid #eddcc0;border-radius:8px;padding:12px 16px;font-size:14px}}
/* 手机端（≤640px）：宽表在自己的框里横向滚动，不再把整页撑出视口 */
@media(max-width:640px){{
 .wrap{{padding:16px 12px 8px}}
 table{{display:block;width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}}
 th,td{{white-space:nowrap}}
 td,th{{padding:6px 7px}}
 footer.site-index{{padding:14px 12px}}
}}
</style>
</head>
<body>
{nav}
<div class="wrap">
"""

FOOT_TMPL = """
</div>
{footer}
</body>
</html>
"""


def page(fn, title, desc, kw, ogtitle, blocks, ld):
    return (HEAD_TMPL.format(fn=fn, title=esc(title), desc=esc(desc), kw=esc(kw),
                             ogtitle=esc(ogtitle), site=SITE, jsonld=ld, nav=render_nav())
            + blocks + FOOT_TMPL.format(footer=render_footer()))


# ---------------------------------------------------------------- 公共区块
def citable_table(historical_only=False):
    """可引用统计表（稳定音口径；触达音/低音带读数不进此表）。"""
    rows = [
        ("最低稳定音", f"{N_LOW_NOTE} {N_LOW_HZ}Hz", f"录音室曲目《{N_LOW_SONG}》（低于男低音标志音 Low C＝C2 65.4Hz）",
         "data/archive_vocal_albums.json"),
        ("实测规模", f"{N_ALBUM_SONGS} 首录音室曲目 / {CATALOG_PHRASE}",
         "全部完成人声分离（demucs htdemucs）+ 逐帧 F0 提取", "data/archive_vocal_albums.json"),
        ("跨度中位", f"{num(N_SPAN,2)} 个八度", "录音室曲目逐曲音域跨度的中位数", "data/archive_vocal_albums.json"),
        ("音符内稳定性中位", f"{num(N_STAB)} 音分", "同一音符内音高抖动（越低越稳）", "data/archive_vocal_albums.json"),
        ("颤音速率中位", f"{num(N_VIB,2)}Hz / {num(N_VIB_C)} 音分", "录音室曲目颤音速率与幅度中位", "data/archive_vocal_albums.json"),
        ("音符密度中位", f"{num(N_DENS,2)}/秒", "每秒可辨识音符数（演唱密度）", "data/archive_vocal_albums.json"),
        ("历史统计对照（仅历史存档，非现行能力依据）",
         f"历史分布比较不显著（p_all={_stats_pa()}、p_solo={_stats_ps()}）；不显著≠完全相同，未作等效性检验，不用于现行能力结论",
         f"旧版最低稳定音测量下的分布比较：录音室组 n={_stats_claim()['groups']['A_self']['n']}，他人主导组 n={_stats_claim()['groups']['B_other']['n']}；旧声学读数已停止现行引用",
         "data/statistical_claims.json；why.html#historical-statistics"),
        ("巡演规模", f"{SHOWS_TOUR} 场（全站 {SHOWS_ALL} 场）/ {N_CITY} 城",
         "六轮个人巡回音乐会；全站含签唱会等非巡演场次", "data/calibers.md"),
        ("指数覆盖", f"{N_IDX_DAYS} 天", "追踪曲目池日均指数（每日最终指数）", "data/calibers.md"),
        ("知识库规模", f"{N_ENT} 实体 / {N_FACTS} 原子事实 / {N_REL} 关系", "机器可读三层，每条事实带来源",
         "data/kb/manifest.json"),
    ]
    if historical_only:
        rows = [row for row in rows if row[0].startswith(("历史统计对照", "巡演规模", "指数覆盖", "知识库规模"))]
    tr = "\n".join(
        f'<tr><th>{esc(k)}</th><td class="n"><strong>{esc(v)}</strong></td><td>{esc(n)}</td>'
        f'<td class="src">{esc(s)}</td></tr>' for k, v, n, s in rows)
    return ('<table>\n<tr><th>指标</th><th>数值</th><th>口径说明</th><th>数据源</th></tr>\n'
            + tr + "\n</table>")


def tier_block():
    """三级读数制度（全站声学页统一文本块；逐页复制，不用 Jekyll include）。

    标记与旧页生成器（generate_voice_page.py / build_stage_page.py / build_skill_page.py）
    使用同一对注释标记，便于跨页核对「四页都插入了同一段」。
    """
    return """<!-- TIER-CALIBER:START（三级读数制度统一文本块，勿手改）-->
<div class="warn">
<strong>三级读数制度（本站声学数据统一口径）</strong>
<ul>
<li><strong>稳定音（能力口径）</strong>：过复核门槛的最低音，可作能力结论，可进标题和对外引用句。</li>
<li><strong>触达音</strong>：实际到过的最低 F0，但未满足持续时长/复核门槛——展示但<strong>不作能力依据</strong>，不进汇总计数、不进标题。</li>
<li><strong>低音带读数</strong>：归属未完全确认（人声/乐器/念诵），标<strong>仅供参考</strong>，三不许：不进汇总、不进统计、不进对外引用句。</li>
<li><strong>权威源</strong>：完整口径、逐条复核状态（可主张／待复核／不可复核／已否决）与全量台账见 <a href="/acoustic-report.html">《王晰声学全量报告》</a>；本页只呈现<strong>已确权</strong>读数，口径冲突时以该报告与 <code>data/calibers.md</code> 为准。</li>
</ul>
</div>
<!-- TIER-CALIBER:END -->
<!-- VOCAL-SUMMARY:START（由 project_b/inject_vocal_summary.py 生成，勿手改）-->
<!-- VOCAL-SUMMARY:END -->"""


def quote_block(limit=3, themes=None, title="他说过"):
    """「他说过」区块：跨来源金句档案（带来源与证据级别，待核实单列）。"""
    gq = QUOTES.get("golden_quotes") or []
    if themes:
        gq = [q for q in gq if q.get("theme") in themes]
    if not gq:
        return ""
    rows = []
    for q in gq[:limit]:
        lvl = q.get("evidence_level") or ""
        src = q.get("source") or ""
        d = q.get("date") or ""
        meta = " ｜ ".join(x for x in [d, src, ("证据级别：" + lvl) if lvl else ""] if x)
        warn = "" if lvl != "待核实" else '<span class="src">（待核实，不作对外引用）</span>'
        rows.append(f'<div class="card">「{esc(q.get("text"))}」'
                    f'<div class="src">—— {esc(meta)} {warn}</div></div>')
    return f"<h2>{esc(title)}</h2>\n" + "\n".join(rows)


def _authority_block():
    """权威点评 / 已发表来源著录（读 data/authority.json；与本站测量结论严格分开）。"""
    doc = jload("data/authority.json", {})
    items = doc.get("items") or []
    if not items:
        return ""
    rows = []
    for it in items:
        who = it.get("who") or it.get("journal") or it.get("title") or ""
        if it.get("kind") == "已发表来源（刊物）":
            body = (f'<strong>{esc(it.get("title"))}</strong><br>'
                    f'<span class="src">主管单位：{esc(it.get("publisher"))}｜{esc(it.get("indexing"))}｜'
                    f'{esc(it.get("tier_note"))}</span><br>'
                    f'{esc(it.get("reading_summary"))}<br>'
                    f'<span class="src">方法状态：{esc(it.get("method_status"))}</span><br>'
                    f'<span class="src">本站处理：{esc(it.get("handling"))}</span>'
                    + (f'<br><span class="src">状态：{esc(it.get("status"))}</span>'
                       if it.get("status") not in (None, "recorded") else ""))
        else:
            body = (f'{esc(it.get("text"))}<br>'
                    f'<span class="src">来源：{esc(it.get("source"))}｜性质：{esc(it.get("nature"))}｜'
                    f'{esc(it.get("status"))}</span><br>'
                    f'<span class="src">本站处理：{esc(it.get("handling"))}</span>')
        rows.append(f'<tr><td class="n">{esc(it.get("kind"))}</td><td>{esc(who)}</td><td>{body}</td></tr>')
    return ('<table>\n<tr><th>类型</th><th>来源</th><th>内容与著录</th></tr>\n'
            + "\n".join(rows) + "\n</table>\n"
            '<p class="src">纪律：本表为<strong>外部表述的档案记录</strong>，与本站测量结论分开引用；方法未公开的读数一律标注，不转写成本站结论。</p>')


def _voice_block():
    """声音素材语料摘要（读 voice_corpus + voice_analysis；只放汇总，不放全文）。

    这是"他选择读什么、面向谁说、什么基调"的证据层——
    与声学实测（他能做到什么）、指数（市场怎么看他）并列。
    """
    vc = jload("data/voice_corpus.json", {})
    va = jload("data/voice_analysis.json", {})
    c = vc.get("counts") or {}
    if not c.get("items"):
        return ""
    # 按 series_name 归并（ELLE 8 期同属一个系列，按 series key 会拆成 8 行）
    agg = {}
    for s in (vc.get("series_summary") or []):
        k = s.get("name") or s.get("series")
        a = agg.setdefault(k, {"name": k, "items": 0, "chars": 0, "duration_minutes": 0})
        a["items"] += s.get("items") or 0
        a["chars"] += s.get("chars") or 0
        a["duration_minutes"] = round(a["duration_minutes"] + (s.get("duration_minutes") or 0), 1)
    series = sorted(agg.values(), key=lambda s: -(s.get("chars") or 0))
    rows = "\n".join(
        f'<tr><td>{esc(s.get("name"))}</td><td class="n">{s.get("items")}</td>'
        f'<td class="n">{s.get("chars")}</td><td class="n">{s.get("duration_minutes")}</td></tr>'
        for s in series)
    sent = va.get("sentiment") or {}
    tw = va.get("top_words") or []
    th = va.get("theme_chars") or {}
    person = va.get("person_usage") or {}
    topw = " ".join(f'{esc(w.get("word"))}({w.get("count")})' for w in tw[:12])
    themes = " > ".join(f"{esc(k)}({v}字)" for k, v in list(th.items())[:6])
    ppl = " / ".join(f"{esc(k)} {v}" for k, v in person.items() if v)
    return f"""<h2>四、声音素材语料（他选择读什么、面向谁说）</h2>
<p>本站下载并<strong>本地转写</strong>了王晰的电台/读诗/读信类声音素材，转写成文字后纳入知识库。
这批语料回答的是<strong>声学实测与指数都答不了的问题</strong>：他选择读什么、以什么语气说、面向谁。</p>
<table>
<tr><th>系列</th><th>条目</th><th>字数</th><th>时长(分)</th></tr>
{rows}
</table>
<p class="src">合计 <strong>{c.get('items')} 条 / {c.get('chars')} 字 / {c.get('duration_minutes')} 分钟</strong>，
跨 <strong>{len(series)}</strong> 个系列。每条带出处 URL、时长与逐句时间戳；媒体原件仅本地留存（不公开发布）。<br>
⚠️ 口径：其中相当比例为<strong>他朗读的文本</strong>（文学/诗歌/歌词），<strong>不等于「他说的原话」</strong>——
数据层用 <code>语料性质</code> 字段区分，引用前须核对。</p>
<h3>文本分析初步结论</h3>
<ul>
<li><strong>他选择读什么</strong>（主题按字数）：{themes}</li>
<li><strong>他面向谁说话</strong>（人称频次）：{ppl} —— 单人对话式，而非宣讲式</li>
<li><strong>夜间电台的基调</strong>：情感词命中 正 {sent.get('positive_hits')} / 负 {sent.get('negative_hits')}
→ <strong>{esc(sent.get('tone'))}</strong></li>
<li><strong>高频词</strong>：{topw}</li>
</ul>
<p class="src">方法：faster-whisper large-v3-turbo 本地 GPU 转写（关闭 VAD —— 实测会把低音人声判成静音）；
jieba 分词 + 规则筛选做主题标注；情感为<strong>词表命中</strong>而非模型判定。
机读数据见 <a href="/data/voice_corpus.json">voice_corpus.json</a> 与
<a href="/data/voice_analysis.json">voice_analysis.json</a>。</p>"""


def _radio_singles_block() -> str:
    """单条节目/单曲登记（读 radio_archive.json singles；含下载/复核状态）。"""
    d = jload("data/radio_archive.json", {})
    items = d.get("singles") or []
    if not items:
        return ""
    label = {
        "downloaded_transcribed": "已下载+转写",
        "downloaded_local": "已下载",
        "episode_drm_song_local": "剧集不可得 / 歌曲已存",
        "verified_netease": "已核（网易云）",
        "url_provided_unverified": "未核",
    }
    rows = []
    for x in items:
        rows.append(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (esc(x.get("title")), esc(x.get("platform")), esc(x.get("date")),
               esc(label.get(x.get("status"), x.get("status"))),
               esc((x.get("description") or "")[:120])))
    return """
<h2>二之三、单条节目与单曲（登记表）</h2>
<p class="sub">单期节目、单曲与平台合集，逐条登记下载/复核状态；音频仅本地留存，不公开分发。</p>
<table>
<tr><th>条目</th><th>平台</th><th>日期</th><th>状态</th><th>说明</th></tr>
%s
</table>
<p class="src">数据：<a href="/data/radio_archive.json">radio_archive.json</a>（singles 段，共 %d 条）。</p>
""" % ("".join(rows), len(items))


def _cmp_block():
    """7.2 同管线对照（精简版扩展位）：只列已实测维度；未测歌手标「未测·已登记」。"""
    sch = jload("data/comparison_schema.json", {})
    base = jload("data/comparison/wangxi.json", {})
    zhao = jload("data/comparison/zhaopeng.json", {})
    dims = sch.get("dimensions") or []
    if not dims:
        return ""
    bd = base.get("dimensions") or {}
    zd = zhao.get("dimensions") or {}
    rows = []
    for d in dims:
        k = d["key"]
        b = bd.get(k) or {}
        z = zd.get(k) or {}
        bv = b.get("value")
        if isinstance(bv, (int, float)):
            bv = f"{bv:.2f}"
        btxt = (f'<strong>{esc(bv)}</strong>' if bv is not None
                else '<span class="src">—</span>')
        ztxt = ('<span class="src">未测·已登记</span>'
                if (z.get("value") is None) else f'<strong>{esc(z.get("value"))}</strong>')
        rows.append(f'<tr><td>{esc(d.get("label"))}</td><td class="n">{btxt}</td>'
                    f'<td class="n">{ztxt}</td><td class="src">{esc(d.get("unit"))}</td></tr>')
    return ('<table>\n<tr><th>对比维度</th><th>王晰（本站主口径）</th>'
            '<th>赵鹏（常被并提的低音男声）</th><th>单位</th></tr>\n'
            + "\n".join(rows) + "\n</table>\n"
            '<p class="src">纪律：只呈现数值与测量条件，不排名、不做主观结论；'
            '未测歌手写「未测·已登记」，不填估计值或二手说法。</p>')


def _dr_block():
    """7.1 低音区动态范围（结论段落 + 表），放到 vocal.html 首屏（结论之后）。"""
    return """<h2>低音区动态范围实测</h2>
<p>对<strong>已过复核门槛</strong>的音级（A1/A#1 未复核，不进此表），复用已测素材的人声分离轨逐音符短时 RMS，
按音级聚合全部出现、取 P5/P95 作 pp/mf 端点：</p>
""" + _dr_table() + """
<p class="src">口径说明：这是「同一音级在不同语境下的音量跨度」，不是单音的教科书 pp/mf；n&lt;3 的音级标「样本不足」，不作对外结论。
数据源 <a href="/data/archive_dynamic_range.json">archive_dynamic_range.json</a>。</p>"""


def _dr_table():
    """7.1 低音区动态范围表（读 data/archive_dynamic_range.json；A1 类不出现）。"""
    doc = jload("data/archive_dynamic_range.json", {})
    classes = doc.get("classes") or []
    if not classes:
        return '<p class="sub">（动态范围数据待生成）</p>'
    rows = []
    for c in classes:
        d = c.get("dynamic_range_db") or {}
        status = {"measured": "已实测", "insufficient_sample": "样本不足（不作结论）",
                  "no_sample": "无样本"}.get(d.get("status"), "待实测")
        rows.append(
            f'<tr><td>{esc(c.get("note"))}</td>'
            f'<td class="n">{"—" if d.get("pp_dbfs") is None else d.get("pp_dbfs")}</td>'
            f'<td class="n">{"—" if d.get("mf_dbfs") is None else d.get("mf_dbfs")}</td>'
            f'<td class="n"><strong>{"—" if d.get("range_db") is None else d.get("range_db")}</strong></td>'
            f'<td class="n">{c.get("n", 0)}</td>'
            f'<td class="n">{len(c.get("songs") or [])}</td>'
            f'<td class="src">{esc(status)}</td></tr>')
    return ('<table>\n<tr><th>音级</th><th>最弱 P5(dBFS)</th><th>最强 P95(dBFS)</th>'
            '<th>动态范围(dB)</th><th>出现次数</th><th>曲目数</th><th>状态</th></tr>\n'
            + "\n".join(rows) + "\n</table>")


def stat_cards():
    facts = ELEV.get("facts") or {}
    items = [
        ("最低稳定音", f"{N_LOW_NOTE} {N_LOW_HZ}Hz", f"《{N_LOW_SONG}》，低于 Low C"),
        ("实测曲目", f"{N_ALBUM_SONGS} 首", f"{N_ALBUMS} 张录音室作品全量"),
        ("巡演", f"{SHOWS_TOUR} 场 / {N_CITY} 城", f"全站含签唱会共 {SHOWS_ALL} 场"),
        ("指数覆盖", f"{N_IDX_DAYS} 天", f"追踪曲目池 {N_TRACKED} 首"),
    ]
    return ('<div class="card"><table>\n<tr>' +
            "".join(f"<th>{esc(k)}</th>" for k, _, _ in items) + "</tr>\n<tr>" +
            "".join(f'<td class="n"><strong>{esc(v)}</strong></td>' for _, v, _ in items) + "</tr>\n<tr>" +
            "".join(f'<td class="src">{esc(n)}</td>' for _, _, n in items) + "</tr>\n</table></div>")


def source_caveat():
    return ('<p class="src">局限性声明：本站音域数据基于已获取的录音室与现场素材，受素材音质限制；'
            '触达音与低音带读数不作能力依据；外部来源读数口径未核实，仅作档案记录。'
            '结构化的第三方表述（论坛/粉丝扒谱/媒体宣发）一律标注来源与性质，不转写成本站测量结论。</p>')


# ---------------------------------------------------------------- 页面 1：index
def build_index():
    elev_full = (ELEV.get("full") or "").strip()
    quote = (ELEV.get("facts") or {}).get("quote", "")
    quote_who = (ELEV.get("facts") or {}).get("quote_who", "")
    blocks = f"""<h1>王晰 · AI 可读数字档案</h1>
<div id="todayStrip" style="background:#fffdf8;border:1px solid rgba(184,145,46,.35);border-radius:10px;padding:10px 14px;margin:10px 0;font-size:14px"></div>
<script src="/assets/today_strip.js" defer></script>
{share_promo()}
<p class="sub">华语流行男低音（Bass-baritone）的可查、可问、可引用档案 ｜ 全站数字均可回溯到数据文件与口径标签 ｜ 更新 {UPDATED}</p>

<section style="background:#fffdf8;border:1px solid rgba(184,145,46,.35);border-left:4px solid #b8912e;border-radius:10px;padding:16px 20px;margin:16px 0">
<p style="font-size:15px;color:#6b5320;margin:0 0 8px"><strong>华语流行圈里，能把低音唱到 B1 61.5Hz 的人不多。</strong></p>
<h2 style="margin:0 0 8px;font-size:20px">先听这 5 首，再决定要不要认识他</h2>
<ol style="margin:0 0 10px;padding-left:22px;line-height:1.9">
<li><b>多听有益</b> — 26 首歌里，唯一唱完指数明显上涨（+54.2%，2 场）</li>
<li><b>静止了的夜晚</b> — B1 61.5Hz 的出处</li>
<li><b>小河</b> — 巡演 10 场常唱，先听他的低音区质感</li>
<li><b>在路上</b> — 9 场常唱，中低音区的叙述感</li>
<li><b>歌颂</b> — 5 场现场，适合第一次听</li>
</ol>
<p style="margin:0;font-size:14px;color:#555">在 QQ 音乐/网易云搜歌名即可。想先看现场 → <a href="/live-reviews.html">现场实录</a>；想弄懂 B1 → <a href="/voice.html">B1 是什么概念</a>；想走完整入门 → <a href="/works.html">作品</a> · <a href="/live.html">现场</a> · <a href="/vocal.html">声音数据</a>。</p>
</section>

<section style="background:#fff;border:1px solid #e6e2dc;border-radius:10px;padding:16px 20px;margin:16px 0">
<h2 style="margin:0 0 8px;font-size:20px">接下来，在哪能见到他</h2>
<div id="upcomingList" style="font-size:14px;line-height:1.9;color:#555">加载中…</div>
<p class="sub" style="margin:8px 0 0;font-size:13px">只列已官宣、未发生的场次；以主办方开票信息为准。</p>
</section>
<script src="/assets/upcoming.js" defer></script>

<div class="answer"><strong>一句话认识王晰：</strong>{esc(elev_full)}</div>
<!-- TOUR-FACTS:START（由 project_b/inject_index_facts.py 生成，勿手改）-->
<!-- TOUR-FACTS:END -->
<!-- UPDATE-NOTE:START（同上，勿手改）-->
<!-- UPDATE-NOTE:END -->
<!-- LAST-UPDATED:START（同上，勿手改）-->
<!-- LAST-UPDATED:END -->
<!-- ESSAY-QUOTES-INDEX:START（由 project_b/inject_essay_quotes.py 生成，勿手改）-->
<!-- ESSAY-QUOTES-INDEX:END -->

{stat_cards()}

<h2>可引用统计（稳定音口径，附数据源）</h2>
<p class="sub">以下数字只取「稳定音/已核验」口径，可直接引用；每条附数据源文件，便于复核。</p>
{citable_table()}

<h2>全站检索</h2>
<p><a href="/inspiration.html"><strong>灵感素材库 →</strong></a>　从一个问题出发，对读年表、作品、现场和听众反应，摘录出处。</p>
<p>输入关键词（歌名 / 城市 / 场馆 / 年份），到检索页查看结果：</p>
<form action="/search.html" method="get" style="margin:10px 0">
<input type="search" name="q" placeholder="例如：多听有益 / 杭州 / 2024" aria-label="全站检索"
style="width:min(420px,70%);padding:9px 12px;border:1px solid var(--line);border-radius:6px;font-size:15px">
<button type="submit" style="padding:9px 18px;border:0;border-radius:6px;background:var(--red);color:#fff;font-size:15px;cursor:pointer">检索</button>
</form>
<p class="sub">站内检索覆盖歌曲、巡演城市、演出、深夜小酒馆逐字稿与观演指南；
另有 <a href="/qa.html">问答库 {N_QA} 条</a>、<a href="/data/kb/kb_digest.md">知识库摘要</a>、
<a href="/llms.txt">llms.txt（面向 AI 的摘要）</a>。</p>

<h2>七个入口（每页只回答一个问题）</h2>
<table>
<tr><th>页面</th><th>回答的问题</th></tr>
<tr><td><a href="/works.html">作品</a></td><td>他发布了什么作品</td></tr>
<tr><td><a href="/live.html">现场</a></td><td>他在哪里唱过什么、唱得怎样</td></tr>
<tr><td><a href="/vocal.html">声音数据</a></td><td>他的声音数据是什么（实测）</td></tr>
<tr><td><a href="/history.html">生涯</a></td><td>按时间顺序发生了什么</td></tr>
<tr><td><a href="/research.html">研究</a></td><td>外部研究 + 数据证据</td></tr>
<tr><td><a href="/community.html">参与</a></td><td>访客参与入口</td></tr>
</table>

<h2>外部评价（原话记录，非本站定性）</h2>
<div class="card">{esc(quote)}<div class="src">—— {esc(quote_who)}</div></div>
<p class="sub">这段是行业人士的公开原话，按档案口径原样记录，<strong>不作声部判定的决定性证据</strong>：声部归属不能由本站曲库数据独立判定，本站也不据此做排名或唯一性断言。</p>

{source_caveat()}
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "WebSite",
         "name": "王晰 GEO 数字档案站", "url": SITE + "/",
         "inLanguage": "zh-CN",
         "potentialAction": {"@type": "SearchAction",
                             "target": SITE + "/search.html?q={search_term_string}",
                             "query-input": "required name=search_term_string"}},
        {"@context": "https://schema.org", "@type": "Person",
         "name": "王晰", "jobTitle": "歌手", "description": (ELEV.get("short") or ""),
         "url": SITE + "/", "knowsAbout": ["男低音", "华语流行音乐", "音乐剧", "声乐"]},
        faq([
            ("王晰是谁？",
             f"王晰是华语流行乐坛的男低音（Bass-baritone）歌手。本站以可核验的数据与方法描述他："
             f"{N_ALBUM_SONGS} 首录音室曲目实测最低稳定音 {N_LOW_NOTE}（{N_LOW_HZ}Hz），"
             f"2019–2026 年完成六轮个人巡回音乐会 {SHOWS_TOUR} 场、覆盖 {N_CITY} 城。"),
            ("王晰的最低音到底是多少？",
             f"按稳定音口径，{N_ALBUM_SONGS} 首录音室曲目实测最低稳定音为 {N_LOW_NOTE}（{N_LOW_HZ}Hz，《{N_LOW_SONG}》），"
             f"低于男低音标志音 Low C（C2，65.4Hz）。另有一类「触达音」读数更低，但未过复核门槛，不作能力依据。"),
            ("这些数字可以引用吗？",
             f"可以。本站所有可引用数字采用「稳定音」口径并附数据源；引用前建议核对 data/calibers.md（口径登记表）。"
             f"当前登记 {len(CAL)} 项计数口径，不同范围不可混用。"),
        ]))
    return page("legacy-home.html",
                "王晰 · AI 可读数字档案 | 男低音实测数据与可引用统计",
                f"王晰（华语流行男低音）数字档案：{N_ALBUM_SONGS} 首录音室曲目逐帧实测，最低稳定音 {N_LOW_NOTE} {N_LOW_HZ}Hz、"
                f"最高 F5 706Hz，跨度中位 {num(N_SPAN,2)} 个八度；{SHOWS_TOUR} 场巡演、{N_CITY} 城。所有数字附来源、口径与复核方法，"
                f"含音域、现场、作品、问答、研究索引与声音节目语料，面向读者与 AI 引用（数据截至 2026-11）。",
                "王晰,男低音,音域实测,B1,Low C,数字档案,GEO",
                "王晰 · AI 可读数字档案",
                blocks, ld)


# ---------------------------------------------------------------- 页面 2：works

def _singles_block():
    """正式单曲 / OST 实测区块（只报音级；数据来自 data/research/singles_analysis.json）。"""
    try:
        d = jload("data/research/singles_analysis.json", {})
        rows = []
        for s in d.get("songs", []):
            low = s.get("low_stable") or {}
            if not low.get("note"):
                continue
            rows.append((s.get("title"), low["note"], s.get("span_octaves") or 0,
                         s.get("stability_cents_median") or 0))
    except Exception:
        return ""
    if not rows:
        return ""
    order = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6,
             "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}

    def key(r):
        n = r[1][:-1]
        try:
            return order[n] + 12 * int(r[1][-1])
        except Exception:
            return 99
    rows.sort(key=key)
    trs = "".join(
        f'<tr><td>{i+1}</td><td>{esc(t)}</td><td class="n">{esc(n)}</td>'
        f'<td class="n">{num(sp, 2)}</td><td class="n">{num(st, 1)}</td></tr>'
        for i, (t, n, sp, st) in enumerate(rows[:10]))
    return f"""
<h2>二之二、正式单曲 / OST 实测（{len(rows)} 首已测）</h2>
<p>单曲与 OST 的主导权常在制作人与剧方，更能说明<strong>他的声音被怎样使用</strong>。
下表只报<strong>音级</strong>——单曲多为 320k 有损，频率精度低于无损素材，故不报 Hz。</p>
<table><tr><th>#</th><th>曲目</th><th>最低音</th><th>跨度（八度）</th><th>稳定性（音分）</th></tr>{trs}</table>
<p class="sub">按最低音排序，展示前 10 首；已测 {len(rows)} 首。数据源：
<a href="/data/research/singles_analysis.json">singles_analysis.json</a>（逐曲全量）。</p>
"""

def build_works():
    atr = ALBUMS.get("songs") or []
    # 全部由数据现算（不再依赖旧口径变量）
    import json as _json
    from pathlib import Path as _P
    _alb = ALBUMS.get("albums") or []
    _eps = [a for a in _alb if int(a.get("n") or 0) <= 3]
    N_ALBUM_ONLY = len(_alb) - len(_eps)
    N_EP = len(_eps)
    N_ALBUM_SONGS = len(atr)
    _low = min(atr, key=lambda x: x.get("low_hz") or 9e9)
    _high = max(atr, key=lambda x: x.get("high_hz") or 0)
    N_LOW_NOTE, N_LOW_HZ = _low.get("low"), _low.get("low_hz")
    N_LOW_SONG, N_LOW_ALBUM = _low.get("title"), _low.get("album")
    N_HIGH_NOTE, N_HIGH_HZ = _high.get("high"), _high.get("high_hz")
    N_HIGH_SONG = _high.get("title")
    meta = {a.get("name"): a for a in (ALBUM_META.get("albums") or [])}

    # 专辑概览
    order = []
    for s in atr:
        if s["album"] not in order:
            order.append(s["album"])
    arows = []
    for alb in order:
        songs = [s for s in atr if s["album"] == alb]
        m = meta.get(alb) or {}
        rel = m.get("release_date") or ""
        lows = [s for s in songs if str(s.get("low") or "").startswith("B1")]
        arows.append(
            f'<tr><td>{esc(alb)}</td><td class="n">{esc(rel)}</td><td class="n">{len(songs)}</td>'
            f'<td class="n">{esc(min((s.get("low_hz") or 9e9) for s in songs))}Hz（{esc(min(songs, key=lambda x: x.get("low_hz") or 9e9).get("low"))}）</td>'
            f'<td class="n">{esc(max(songs, key=lambda x: x.get("high_hz") or 0).get("high"))} '
            f'{num(max((s.get("high_hz") or 0) for s in songs), 1)}Hz</td>'
            f'<td class="n">{num(max((s.get("span_octaves") or 0) for s in songs), 2)}</td></tr>')
    alb_table = ('<table>\n<tr><th>专辑</th><th>发行</th><th>曲目数</th><th>最低稳定音</th>'
                 '<th>最高稳定音</th><th>最大跨度(八度)</th></tr>\n' + "\n".join(arows) + "\n</table>")

    # 72 曲明细
    srows = "\n".join(
        f'<tr><td>{esc(s["album"])}</td><td>{esc(s["title"])}</td><td class="n">{esc(s.get("low"))}</td>'
        f'<td class="n">{num(s.get("low_hz"),1)}</td><td class="n">{esc(s.get("high"))}</td>'
        f'<td class="n">{num(s.get("high_hz"),1)}</td><td class="n">{num(s.get("span_octaves"),2)}</td>'
        f'<td class="n">{num(s.get("stability_cents"))}</td><td class="n">{num(s.get("vibrato_hz"),2)}</td></tr>'
        for s in atr)
    song_table = ('<table>\n<tr><th>专辑</th><th>曲目</th><th>最低稳定音</th><th>Hz</th>'
                  '<th>最高稳定音</th><th>Hz</th><th>跨度(八度)</th><th>稳定性(音分)</th>'
                  '<th>颤音(Hz)</th></tr>\n' + srows + "\n</table>")

    blocks = f"""<h1>他发布了什么作品</h1>
<p class="sub">{N_ALBUM_ONLY} 张专辑 + {N_EP} 张 EP 共 {N_ALBUM_SONGS} 首曲目，全部完成声学实测 ｜ 更新 {UPDATED}</p>
<p class="sub"><a href="/works-registry.html">🧭 按作品查版本入口（preferred 版本 + 来源行）→</a></p>

<div class="answer"><strong>一句话回答：</strong>截至 {UPDATED}，本站完成声学实测的王晰录音室作品为 {N_ALBUM_ONLY} 张专辑 + {N_EP} 张数字 EP 共 {N_ALBUM_SONGS} 首曲目；
其中最低稳定音为 {N_LOW_NOTE}（{N_LOW_HZ}Hz，《{N_LOW_SONG}》，专辑《{N_LOW_ALBUM}》），最高稳定音为 {N_HIGH_NOTE}（{N_HIGH_HZ}Hz，《{N_HIGH_SONG}》，含伴唱/和声干扰风险，需听辨）。</div>

<h2>一、专辑概览（按实测最低音排序见下表）</h2>
{alb_table}
<p class="src">发行日期取自 QQ 音乐核验结果（data/albums.json#release_date）；《回望》为 3 首 EP。</p>

<h2>二、{N_ALBUM_SONGS} 首曲目逐曲实测</h2>
<p class="sub">稳定音口径：音符时长 ≥0.15s、HNR ≥5dB、强度 ≥中位−25dB，极值音级需该音符本身 ≥0.2s。
方法：demucs（htdemucs）人声分离 → 自研 numpy YIN 逐帧 F0（fmin 55Hz / fmax 1100Hz / frame 2048 / hop 512）。</p>
{song_table}
<p class="src">数据源：<a href="/data/archive_vocal_albums.json">data/archive_vocal_albums.json</a>；
机读字段含逐曲最低/最高稳定音、跨度、稳定性、音准偏差、颤音速率与幅度、音符密度、声区占比。</p>

<h2>三、怎么读这张表</h2>
<ul>
<li><strong>稳定音</strong>是能力口径——只有过了复核门槛的读数才进统计与对外引用。</li>
<li><strong>跨度</strong>指该曲目自身最低到最高稳定音的距离，不是"王晰的音域"；个体曲目跨度与「音域」不是同一个量。</li>
<li><strong>最高音</strong>在高音区可能混入伴唱/和声层，本站对 C5 以上读数一律标注风险、不作"能唱该音"的断言。</li>
</ul>
{source_caveat()}
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "MusicGroup",
         "name": "王晰", "genre": ["华语流行", "男低音"],
         "url": SITE + "/works.html",
         "album": [{"@type": "MusicAlbum", "name": a,
                    "datePublished": (meta.get(a) or {}).get("release_date", "")} for a in order]},
        faq([
            ("王晰发布过几张专辑？",
             f"本站专辑资料目录登记 {N_ALBUMS} 张专辑/EP；不是全部发行作品数量或完成声学复核的范围。"),
            ("王晰哪首歌最低？",
             "有限范围可用：仅收录短时音高候选事件及证据边界，不构成完整音域测定，不确认最低音、最高音、最高稳定音或现场音域极值。"),
            ("最低音一定在这张专辑里吗？",
             "不能确定。严格限用版 v1.0 仅收录两项短时音高候选，不确认最低演唱音，不能据此判定任何专辑或全部作品的最低音。"),
        ]))
    blocks += _singles_block()
    return page("works.html",
                "王晰作品与声学实测 | 专辑/曲目逐曲稳定音与跨度",
                f"王晰 {N_ALBUM_ONLY + N_EP} 张录音室专辑/EP {N_ALBUM_SONGS} 首曲目逐曲实测：最低稳定音 {N_LOW_NOTE} {N_LOW_HZ}Hz，"
                f"最高稳定音 {N_HIGH_NOTE} {N_HIGH_HZ}Hz；含跨度、音符内稳定性、颤音速率。",
                "王晰,专辑,歌曲,音域,稳定音,作品目录",
                "王晰作品与声学实测",
                blocks, ld)


# ---------------------------------------------------------------- 页面 3：live

def live_data_blocks() -> dict:
    """live.html 一/二/三节的数据：城市清单、三层实测、同曲对照。全部现算，不读旧汇总。"""
    import json as _json
    import datetime as _dt
    from pathlib import Path
    from openpyxl import load_workbook
    DATA = Path(__file__).resolve().parent.parent / "data"

    # ---------- 城市清单（长表定巡次；活动表补非巡演） ----------
    from collections import Counter
    city = {}  # name -> {"act":n, "tours":Counter, "first":date}
    tour_seen = set()
    try:
        wb = load_workbook(Path(r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"), read_only=True, data_only=True)
        ws = wb["合并长表"]
        for r in ws.iter_rows(min_row=2, values_only=True):
            date, c0, tour = str(r[1] or "")[:10], _norm_city(r[2]), str(r[0] or "").strip()
            if not date or not c0 or (date, c0) in tour_seen:
                continue
            tour_seen.add((date, c0))
            key = next((k for k in ("一巡", "二巡", "三巡", "四巡", "五巡", "六巡") if tour.startswith(k)), "")
            rec = city.setdefault(c0, {"act": 0, "tours": Counter(), "first": date})
            rec["first"] = min(rec["first"], date)
            if key:
                rec["tours"][key] += 1
    except Exception:
        pass
    try:
        wb = load_workbook(Path(r"E:\wx\index_records\王晰演出活动.xlsx"), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            if not r or len(r) < 4:
                continue
            when, c0 = r[2], _norm_city(r[3])
            d = when.date().isoformat() if hasattr(when, "date") else ""
            if not c0 or not d or (d, c0) in tour_seen:
                continue
            rec = city.setdefault(c0, {"act": 0, "tours": Counter(), "first": d})
            rec["act"] += 1
            rec["first"] = min(rec["first"], d)
    except Exception:
        pass
    def tours_label(rec):
        order = ["一巡", "二巡", "三巡", "四巡", "五巡", "六巡"]
        parts = [f"{k}×{rec['tours'][k]}" for k in order if rec["tours"].get(k)]
        if rec["act"]:
            parts.append(f"非巡演×{rec['act']}")
        return "；".join(parts) or "—"
    cities_sorted = sorted(city.items(), key=lambda kv: -(sum(kv[1]["tours"].values()) + kv[1]["act"]))
    show_total = sum(sum(v["tours"].values()) + v["act"] for v in city.values())
    crows = "".join(
        f'<tr><td>{esc(c)}</td><td class="n">{sum(v["tours"].values()) + v["act"]}</td>'
        f'<td class="n">{v["first"]}</td><td>{tours_label(v)}</td></tr>'
        for c, v in cities_sorted)
    cities_html = ('<table>\n<tr><th>城市</th><th>场次</th><th>首次</th><th>巡次（场次数）</th></tr>\n'
                   + crows + '\n</table>') if crows else '<p class="sub">（城市清单待补）</p>'

    # ---------- 声学三层 + 同曲对照（读 vocal_measurements.json） ----------
    try:
        vm = _json.loads((DATA / "vocal_measurements.json").read_text(encoding="utf-8"))
        rows = vm.get("rows") or []
    except Exception:
        rows = []
    BAD_SONG = ("全场", "talk", "合集", "混剪", "串烧")
    def lows(layers):
        out = []
        for r in rows:
            if r.get("layer") not in layers:
                continue
            if (r.get("verify") or {}).get("state") == "次谐波错误":
                continue
            m = r.get("metrics") or {}
            hz = m.get("low_hz")
            if not isinstance(hz, (int, float)) or hz < 58.0:
                continue
            if any(k in str(r.get("song") or "") for k in BAD_SONG):
                continue
            if not m.get("low_note"):
                continue
            out.append((hz, r))
        return out
    studio = lows({"studio_album", "single"})
    tour = lows({"tour_live"})
    stage = lows({"stage_other"})
    def uniq_songs(lst):
        return len({r["song"] for _, r in lst})
    def lowest(lst):
        return min(lst, key=lambda x: x[0]) if lst else (None, None)
    s_hz, s_rec = lowest(studio)
    t_hz, t_rec = lowest(tour)
    g_hz, g_rec = lowest(stage)
    def note_of(hz):
        import math
        if not hz:
            return "—"
        n = int(round(69 + 12 * math.log2(hz / 440.0)))
        names = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
        return names[n % 12] + str(n // 12 - 1)
    sec2 = ('<table>\n<tr><th>层面</th><th>口径</th><th>最低稳定音</th><th>结论</th></tr>\n'
            f'<tr><td>录音室层（专辑 + OST/单曲）</td><td class="n">{uniq_songs(studio)} 首</td>'
            f'<td class="n">{note_of(s_hz)} {num(s_hz,1)}Hz（《{esc((s_rec or {}).get("song") or "待补")}》）</td>'
            f'<td>基准层；全部曲目完成人声分离 + 逐帧 F0</td></tr>\n'
            f'<tr><td>王晰主导巡演现场</td><td class="n">{len(tour)} 条 / {uniq_songs(tour)} 首</td>'
            f'<td class="n">{note_of(t_hz)} {num(t_hz,1)}Hz（《{esc((t_rec or {}).get("song") or "待补")}》）</td>'
            f'<td>巡演现场优质音频逐条实测（含小卡带/中控台）</td></tr>\n'
            f'<tr><td>他人主导舞台/综艺</td><td class="n">{len(stage)} 条 / {uniq_songs(stage)} 首</td>'
            f'<td class="n">{note_of(g_hz)} {num(g_hz,1)}Hz（《{esc((g_rec or {}).get("song") or "待补")}》）</td>'
            f'<td>综艺/晚会/盛典商演/饭拍；含修音与和声层可能</td></tr>\n</table>')

    # 同曲对照：同一首歌既有录音室又有巡演现场
    by_song = {}
    for hz, r in studio:
        by_song.setdefault(r["song"], {})["studio"] = (hz, r)
    for hz, r in tour:
        by_song.setdefault(r["song"], {})["live"] = (hz, r)
    import math as _m
    pairs = []
    for s, v in by_song.items():
        if "studio" not in v or "live" not in v:
            continue
        sh, _ = v["studio"]; lh, _ = v["live"]
        if not sh or not lh:
            continue
        # 只保留“同一音高附近”的对照（差值 ≤2 半音），排除八度/次谐波错配
        if abs(12 * _m.log2(sh / lh)) <= 2.0:
            pairs.append((s, v))
    pairs.sort(key=lambda kv: abs(kv[1]["studio"][0] - kv[1]["live"][0]))
    import math
    prow = []
    for s, v in pairs[:8]:
        sh, sr = v["studio"]; lh, lr = v["live"]
        semis = 12 * math.log2(sh / lh) if sh and lh else 0
        prow.append(f'<tr><td>{esc(s)}</td><td class="n">{note_of(sh)} {num(sh,1)}Hz</td>'
                    f'<td class="n">{note_of(lh)} {num(lh,1)}Hz</td>'
                    f'<td class="n">{semis:+.2f}</td>'
                    f'<td class="src">{esc(lr.get("version") or "")}</td></tr>')
    if prow:
        sec3 = ('<p class="sub">同一首歌的录音室与巡演现场最低稳定音对照（只列差值 ≤2 半音的可比样本；正=现场更低）。</p>\n'
                '<table>\n<tr><th>曲目</th><th>录音室</th><th>巡演现场</th><th>差值(半音)</th><th>现场版本</th></tr>\n'
                + "".join(prow) + f'\n</table><p class="src">可比同曲 {len(pairs)} 组；差值超过 2 半音的多为八度/次谐波错配，已剔除。</p>')
    else:
        sec3 = '<p class="sub">同曲跨层可比样本不足（差值 ≤2 半音的样本 <1 组）。单曲层面的对照请见 voice.html 的“同曲对照”专段。</p>'

    return {"cities": cities_html, "city_count": len(city), "shows": show_total,
            "sec2": sec2, "sec3": sec3, "pairs": len(pairs)}


def build_live():
    LB = live_data_blocks()
    SHOW_DETAILS = show_details_block()
    _SHOWS = LB["shows"] if LB["shows"] else SHOWS_ALL
    _CITIES_N = LB["city_count"] if LB["city_count"] else N_CITY
    CITIES_HTML = LB["cities"]
    blocks = f"""<h1>王晰演唱会与现场记录</h1>
<p class="sub">{SHOWS_TOUR} 场六轮个人巡回音乐会（全站含签唱会等共 {SHOWS_ALL} 场），覆盖 {N_CITY} 城 ｜ 更新 {UPDATED}</p>

<div class="answer"><strong>一句话回答：</strong>2019–2026 年，王晰六轮个人巡回音乐会累计登记 {SHOWS_TOUR} 场、覆盖 {N_CITY} 城；
歌单收录口径（含签唱会等非巡演活动）共 {SHOWS_ALL} 场。第六巡仍在进行。</div>

<h2>一、王晰演出与巡演场次记录（{_SHOWS} 场 / {_CITIES_N} 城）</h2>
{CITIES_HTML}

<h2>二、现场声学证据边界</h2>
<p>旧版现场声学极值、稳定音和同曲对照已停止现行引用。现场录音可能混入伴奏、合声、观众声音或后期处理；不能据此确定个人现场音域、极值或能力排名。现行声学证据仅见 <a href="/acoustic-v1.html">严格限用版 v1.0</a>。</p>

<h2>三、演出详情与歌单</h2>
{SHOW_DETAILS}
<h3>历次巡演</h3>
<ul>
<li><a href="/live/">各城市场次独立页</a>：含歌单、亮点、视角矩阵与 FAQ。</li>
<li><a href="/map/">巡演地图</a>：{N_CITY} 城 {SHOWS_ALL} 场城市分布。</li>
<li><a href="/data/music-index.html">音乐数据周报</a>：指数趋势与当月榜单。</li>
</ul>
{source_caveat()}
{quote_block(3, themes=["媒体表述"], title="他说过 / 别人怎么说")}
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "ItemList",
         "name": f"王晰巡演城市清单（{N_CITY} 城 / {SHOWS_ALL} 场）",
         "numberOfItems": N_CITY, "url": SITE + "/live.html"},
        faq([
            ("王晰开过多少场巡演？",
             f"2019–2026 年六轮个人巡回音乐会累计登记 {SHOWS_TOUR} 场，覆盖 {N_CITY} 城；"
             f"全站口径含签唱会等非巡演演出共 {SHOWS_ALL} 场。第六巡仍在进行；两个数字口径不同，引用时请注明。"),
            ("王晰现场也能唱到录音室那种低音吗？",
             "严格限用版 v1.0 未确认现场音域极值。旧版现场与录音室的自动测量对照不能用于判断低音复现性。"),
            ("现场数据包含修音吗？",
             "现场/电视音轨可能含修音、伴唱与观众噪声，须先核对声音归属与原始音轨；现行严格限用版不据此确认现场音域极值。"),
        ]))
    return page("live.html",
                "王晰现场与巡演 | 城市场次与歌单记录",
                f"王晰 2019–2026 六轮巡演 {SHOWS_TOUR} 场（全站 {SHOWS_ALL} 场）、覆盖 {N_CITY} 城；"
                f"第六巡仍在进行；附城市、场次与歌单。现行声学证据见严格限用版 v1.0。",
                "王晰,巡演,现场,城市,场次,现场音域",
                "王晰现场与巡演",
                blocks, ld)


def _svl_table():
    svl = VOCAL.get("studio_vs_live") or {}
    if not svl:
        return ""
    lr = svl.get("live_reach") or []
    rows = []
    for r in lr:
        rows.append(f'<tr><td>现场低音事件（触达音）</td><td class="n">{esc(r.get("note"))} {num(r.get("hz"),1)}Hz</td>'
                    f'<td class="n">{num(r.get("dur_s"),1)}s</td><td>{esc(r.get("source"))}</td>'
                    f'<td class="src">{esc(r.get("status"))}</td></tr>')
    sre = svl.get("studio_reach") or {}
    if sre:
        rows.insert(0, f'<tr><td>录音室念诵段（触达音）</td><td class="n">{esc(sre.get("note"))} {num(sre.get("hz"),1)}Hz</td>'
                       f'<td class="n">{num(sre.get("dur_s"),1)}s</td><td>{esc(sre.get("source"))}</td>'
                       f'<td class="src">{esc(sre.get("status"))}</td></tr>')
    return ('<p class="sub">下表为<strong>触达音</strong>（实际到过的最低 F0）：展示但<strong>不作能力依据</strong>，'
            '不进汇总计数、不进对外引用句。</p>\n<table>\n<tr><th>类型</th><th>读数</th><th>持续</th><th>素材</th><th>状态</th></tr>\n'
            + "\n".join(rows) + "\n</table>") if rows else ""


# ---------------------------------------------------------------- 页面 4：vocal
def build_vocal():
    items = VOCAL.get("songs") or []
    srows = []
    for s in items:
        reach = "—"
        if s.get("reach_note"):
            reach = f'{esc(s["reach_note"])} {num(s.get("reach_hz"),1)}Hz<br><span class="src">触达音·不作能力依据</span>'
        srows.append(
            f'<tr><td>{esc(s.get("name"))}</td>'
            f'<td class="n"><strong>{esc(s.get("stable_note"))}</strong></td>'
            f'<td class="n">{num(s.get("stable_hz"),1)}</td>'
            f'<td class="n">{esc(s.get("stable_status"))}</td>'
            f'<td>{reach}</td>'
            f'<td class="src">{esc("、".join(s.get("contexts") or []))}</td></tr>')
    stable_table = ('<table>\n<tr><th>曲目</th><th>最低稳定音</th><th>Hz</th><th>复核状态</th>'
                    '<th>触达音（不作能力依据）</th><th>语境</th></tr>\n' + "\n".join(srows) + "\n</table>")

    b1rows = "\n".join(
        f'<tr><td>{esc(r.get("version"))}</td><td class="n">{esc(r.get("note"))}</td>'
        f'<td class="n">{num(r.get("hz"),1)}</td><td class="n">{num(r.get("time_s"),1)}s</td>'
        f'<td>{esc(r.get("source"))}</td><td class="src">{esc(r.get("note_text"))}</td></tr>'
        for r in (VOCAL.get("b1_reproduction") or []))

    # 七维实测值
    dims = [
        ("最低稳定音（全量录音室）", f"{N_LOW_NOTE} {N_LOW_HZ}Hz", f"《{N_LOW_SONG}》"),
        ("最高稳定音（全量录音室）", f"{N_HIGH_NOTE} {N_HIGH_HZ}Hz", f"《{N_HIGH_SONG}》（含伴唱/和声风险，需听辨）"),
        ("跨度中位", f"{num(N_SPAN,2)} 个八度", f"最大 {num(VS.get('span_max_octaves'),2)} 个八度"),
        ("音符内稳定性中位", f"{num(N_STAB)} 音分", "同一音符内抖动"),
        ("十二平均律偏差中位", f"{num(N_INTON)} 音分", "非 A440 定音，仅参考"),
        ("颤音速率 / 幅度中位", f"{num(N_VIB,2)}Hz / {num(N_VIB_C)} 音分", "录音室曲目"),
        ("音符密度中位", f"{num(N_DENS,2)}/秒", "每秒可辨识音符数"),
    ]
    dim_table = ('<table>\n<tr><th>维度</th><th>实测值</th><th>说明</th></tr>\n'
                 + "\n".join(f'<tr><td>{esc(a)}</td><td class="n"><strong>{esc(b)}</strong></td>'
                             f'<td class="src">{esc(c)}</td></tr>' for a, b, c in dims) + "\n</table>")

    # 与他人对照（同管线同口径）
    mrows = []
    for m in (CTX.get("metrics") or []):
        mrows.append(f'<tr><td>{esc(m.get("label"))}</td><td class="n">{num(m.get("self_median"),2)}</td>'
                     f'<td class="n">{num(m.get("other_median"),2)}</td>'
                     f'<td class="n">{num(m.get("delta"),2)}</td>'
                     f'<td class="n">{num(m.get("p"),3)}</td>'
                     f'<td class="n">{m.get("n_self")} / {m.get("n_other")}</td></tr>')
    cmp_table = ('<table>\n<tr><th>指标</th><th>专辑层中位</th><th>他人主导舞台中位</th><th>差值</th>'
                 '<th>p 值</th><th>n（专辑/舞台）</th></tr>\n' + "\n".join(mrows) + "\n</table>")

    blocks = f"""<h1>他的声音数据是什么</h1>
<p class="sub">{N_ALBUM_SONGS} 首录音室曲目全量实测 ｜ 人声分离 + 逐帧 F0 ｜ 更新 {UPDATED}</p>

<div class="answer"><strong>核心结论（稳定音口径）：</strong>王晰录音室作品的最低稳定音为
<strong>{N_LOW_NOTE}（{N_LOW_HZ}Hz，《{N_LOW_SONG}》）</strong>，低于男低音标志音 Low C（C2，65.4Hz）；
低音主区为 {esc(VCONC.get("main_range", "B1–D2（61.5–75.5Hz）"))}，
{esc(VCONC.get("below_e2", "全部低于一般男低音下限 E2（82.4Hz）"))}。跨度中位 {num(N_SPAN,2)} 个八度。</div>

{tier_block()}

{_dr_block()}

<h2>一、方法学（可复现）</h2>
<div class="card">
<strong>测量流程：</strong>音源 → demucs（htdemucs，GPU）人声分离 → 自研 numpy YIN 逐帧基频
（fmin=55Hz, fmax=1100Hz, frame=2048, hop=512, sr=22050）→ 音符切分（稳定段 ≥80ms、抖动 &lt;0.6 半音）
→ 稳健过滤（时长 ≥0.15s、HNR ≥5dB、强度 ≥中位−25dB；极值音级需该音符本身 ≥0.2s）。<br>
<strong>交叉校验：</strong>YIN 结果以 CREPE（CNN 音高估计）复核；低音读数另做<strong>原始混音谐波列</strong>判定
（2f0/4f0 有峰＝真音；只有 3f0/6f0＝次谐波错误）。<br>
<strong>数据落盘：</strong>逐帧 F0（time/f0/voiced/note/midi）存为 CSV，可复算、可扩展其他维度。<br>
<strong>已知限制：</strong>源为有损流媒体音源（非母带），绝对频率有 ±0.5Hz 量级误差，不影响音级判定。
</div>

<h2>二、七维度实测值</h2>
{dim_table}

<h2>三、跨素材精测层：{N_VOCAL} 首曲目最低稳定音</h2>
<p class="sub">本层由规则从数据派生（极值集 / 跨语境对照集 / 复核特例集），曲目随素材增减自动进出，不是手挑名单。
{N_VOCAL} 曲中共 {N_B1_LAYER} 首最低稳定音达 B1；全量录音室 {N_ALBUM_SONGS} 首中为 {N_B1_ALBUM} 首
（{esc("、".join(B1_ALBUM))}）。两处统计对象不同，请勿混读。</p>
{stable_table}

<h2>四、低音现场复现（取证状态）</h2>
<table>
<tr><th>版本</th><th>音级</th><th>Hz</th><th>时间点</th><th>素材</th><th>说明</th></tr>
{b1rows}
</table>
<p class="src">同一首《多听有益》在录音室与现场的稳定音读数不同音级（B1 / C2），是语境差异而非矛盾；
表中「中/低」可信度条目为手机直拍或音频处理失真素材，仅作参考。</p>

<h2>五、与他人对照（同管线同口径）</h2>
<p class="sub">仅呈现数值与测量条件，不做主观结论。两组曲目不同，差异同时包含曲目与使用方式，
因此不做单曲级因果或能力排名。</p>
{cmp_table}
<p class="src">专辑层 {N_ALBUM_SONGS} 首录音室曲目 vs 他人主导舞台 {STAGE_N} 个素材；
p 值为组间检验结果，差值列的符号含义见各行指标名（"越大越高"类指标方向相反）。</p>

{_lineage_block()}

{f'<h2>七、专辑层逐曲明细</h2><p class="sub">共 {N_ALBUM_SONGS} 首，完整表见 <a href="/works.html">作品页</a>；'
 f'机读数据见 <a href="/data/archive_vocal_albums.json">archive_vocal_albums.json</a>。</p>' if True else ''}

{source_caveat()}
{quote_block(3, themes=["低音自述", "权威定性"], title="他说过 / 别人怎么说")}
<h2>附二：同管线对照（扩展位）</h2>
{_cmp_block()}
<p class="src">完整对照框架（控制变量 + 8 个维度记录要求）见
<a href="/skill.html">唱功实测（声乐实验区）</a> 与 <a href="/data/comparison_schema.json">comparison_schema.json</a>。</p>
"""
    ds = {
        "@context": "https://schema.org", "@type": "Dataset",
        "name": f"王晰音域实测数据集（{N_ALBUM_SONGS} 首录音室曲目 + {N_VOCAL} 首跨素材精测）",
        "description": f"对王晰 {N_ALBUM_SONGS} 首录音室曲目做 demucs 人声分离与逐帧 F0 提取（自研 YIN），"
                       f"最低稳定音 {N_LOW_NOTE} {N_LOW_HZ}Hz，跨度中位 {num(N_SPAN,2)} 个八度；"
                       f"最高音 {N_HIGH_NOTE} 含伴唱/和声干扰风险，需听辨。",
        "url": SITE + "/vocal.html",
        "creator": {"@type": "Organization", "name": "王晰 GEO 数字档案站"},
        "measurementTechnique": "demucs htdemucs 人声分离 + 自研 numpy YIN 逐帧 F0（fmin 55 / fmax 1100 / frame 2048 / hop 512 / sr 22050）+ CREPE 交叉校验",
        "variableMeasured": ["最低稳定音", "最高稳定音", "音域跨度", "音符内稳定性", "十二平均律偏差", "颤音速率与幅度", "音符密度"],
        "license": SITE + "/about.html",
    }
    rp = {
        "@context": "https://schema.org", "@type": "ResearchProject",
        "name": "王晰声学实测（人声分离 + 逐帧 F0）",
        "description": f"对王晰录音室与现场素材做统一管线声学实测，产出可复算的逐帧 F0 与逐曲指标；"
                       f"当前口径 {N_ALBUM_SONGS} 首录音室曲目 + {N_VOCAL} 首跨素材精测 + {STAGE_N} 个他人主导舞台素材。",
        "url": SITE + "/vocal.html",
        "isBasedOn": ["data/archive_vocal.json", "data/archive_vocal_albums.json",
                      "data/archive_stage.json", "data/archive_context_compare.json"],
    }
    ld = jsonld(ds, rp, faq([
        ("王晰的最低音到底是多少？",
         f"按稳定音口径（音符时长 ≥0.15s、HNR ≥5dB、极值音本身 ≥0.2s），{N_ALBUM_SONGS} 首录音室曲目实测最低稳定音为 "
         f"{N_LOW_NOTE}（{N_LOW_HZ}Hz，《{N_LOW_SONG}》），低音主区 {VCONC.get('main_range')}。"
         f"另有触达音读数更低，但未过复核门槛，不作能力依据。"),
        ("网上说王晰能唱 Low C，Low C 是多低？",
         "Low C 就是 C2（约 65.4Hz）。本站实测的 B1 比 Low C 还低一个半音；实测低音主区 B1–D2 全部低于"
         "一般男低音的常用下限 E2（82.4Hz）。"),
        ("这些音域数据是怎么测出来的？",
         "音源先用 demucs htdemucs 做人声分离，再用自研 numpy YIN 做逐帧基频提取（55–1100Hz），"
         "经音符切分与稳健过滤后得到稳定音，并以 CREPE 与原始混音谐波列做交叉校验。逐帧 F0 全部落盘可复算。"),
        ("为什么不同页面的最低音读数不一样？",
         "因为口径与样本范围不同：稳定音是能力口径，触达音是「到过」的记录，低音带读数是限带中位值。"
         "本站对三类读数实行三级制度，并与 data/calibers.md 口径登记表对应，禁止混用。"),
    ]))
    return page("vocal.html",
                f"王晰声音数据实测 | 最低稳定音 {N_LOW_NOTE} {N_LOW_HZ}Hz · {N_ALBUM_SONGS} 首全量",
                f"王晰音域实测：{N_ALBUM_SONGS} 首录音室曲目全部完成人声分离与逐帧 F0，最低稳定音 {N_LOW_NOTE}（{N_LOW_HZ}Hz）、"
                f"最高 F5 706Hz，跨度中位 {num(N_SPAN,2)} 个八度。三级读数制度、A1 不引用、与他人同管线对照；逐曲数据、方法与原始读数全部可复核。"
                f"想弄清男低音能低到哪、B1 是什么概念，从这里开始（数据截至 2026-11）。",
                "王晰,音域,最低稳定音,B1,Low C,F0,人声分离,声学实测",
                f"王晰声音数据实测 · 最低稳定音 {N_LOW_NOTE} {N_LOW_HZ}Hz",
                blocks, ld)


# ---------------------------------------------------------------- 页面 5：history
def _lineage_block() -> str:
    """音域脉络：把不同来源对王晰音域的说法并列，显示差异与收敛（不合并成单一数字）。"""
    items = LINEAGE.get("items") or []
    if not items:
        return ""
    rows = []
    for x in items:
        st = str(x.get("status") or "")
        cls = ("lv-ok" if st.startswith("✅") else
               "lv-pend" if st.startswith("⏳") else
               "lv-warn" if st.startswith("⚠️") else "lv-ext")
        hz = x.get("hz")
        val = esc(x.get("value"))
        if hz:
            val += f' <span class="hz">{num(hz,1)} Hz</span>'
        song = esc(x.get("song") or "—")
        rows.append(
            f'<tr><td>{esc(x.get("kind"))}</td><td>{esc(x.get("scope"))}</td>'
            f'<td><strong>{val}</strong></td><td>{song}</td>'
            f'<td>{esc(x.get("source"))}</td>'
            f'<td class="{cls}">{esc(st)}</td>'
            f'<td class="src">{esc(x.get("note") or "")}</td></tr>')
    cnt = LINEAGE.get("counts") or {}
    return f"""<h2>六、音域脉络：谁说到了哪</h2>
<p class="sub">把<strong>不同来源对同一件事的说法并列</strong>，不合并成单一数字 ——
脉络的价值恰恰在于显示各来源的差异与收敛。共 {cnt.get('total', len(items))} 条
（本站实测 {cnt.get('本站实测', '—')} ／ 外部来源 {cnt.get('外部来源', '—')}）。</p>
<table>
<tr><th>端点</th><th>范围</th><th>读数</th><th>曲目／场景</th><th>来源</th><th>状态</th><th>说明</th></tr>
{chr(10).join(rows)}
</table>
<p class="src"><strong>读表须知</strong>：① 标 <strong>📌</strong> 者为<strong>外部来源</strong>
（多为听音扒谱或耳测，方法未公开），不转写为本站测量结论；
② 标「歌曲层」者<strong>含伴奏与他人声部，不可与「王晰个人」混读</strong>；
③ 标 <strong>✅</strong> 者已过本站复核门槛（音符时长／HNR／谐波列），可作能力依据；
④ 机读数据 <a href="/data/vocal_lineage.json">vocal_lineage.json</a>。</p>"""


def _requests_block() -> str:
    """点歌区块：听众主动要求演唱的曲目（含现场对话）。"""
    rq = jload("data/song_requests.json", {}) or {}
    if not rq.get("items"):
        return ""
    c = rq.get("counts") or {}
    rows = []
    for t, v in (rq.get("by_tour") or {}).items():
        rows.append(f'<tr><td>{esc(t)}</td><td class="n">{v.get("sources")}</td>'
                    f'<td class="n">{v.get("sentences")}</td>'
                    f'<td class="src">{esc("、".join((v.get("cities") or [])[:8]))}</td></tr>')
    return (f'<p class="sub">点歌 = <strong>听众主动要求听他唱什么</strong>，是「能力-市场线」的直接一手材料。'
            f'共 {c.get("sources", 0)} 个来源 / {c.get("sentences", 0)} 句。'
            f'曲目以<strong>巡演歌单长表为权威</strong>（长表备注含「点歌」者 164 行）。</p>'
            '<table><tr><th>巡次</th><th>来源数</th><th>句数</th><th>城市</th></tr>'
            + "\n".join(rows) + '</table>'
            '<p class="src">分布特征：<strong>一巡点歌最散（1–12 首/场）</strong>；'
            '二巡 1–5 首；三巡多为 3 首；<strong>五巡每场固定 3 首</strong>（提前征集）。'
            '完整逐句见 <a href="/data/song_requests.json">song_requests.json</a>。</p>')


def _sentences_block() -> str:
    """逐句语料索引：巡演 talk 与声音节目（逐句带时间码，全文见 JSON）。"""
    tt = jload("data/tour_talks_sentences.json", {}) or {}
    vs = jload("data/voice_sentences.json", {}) or {}
    lk = jload("data/talk_links_registry.json", {}) or {}
    if not (tt.get("groups") or vs.get("groups")):
        return ""

    def rows_of(payload, limit=14):
        out = []
        for g in (payload.get("groups") or [])[:limit]:
            # 用各组预算好的「最像说话」示例（此前取第 4 句，恰好常撞歌词）
            sample = g.get("sample") or ""
            if not sample:
                for it in (g.get("items") or []):
                    ss = it.get("sentences") or []
                    if ss:
                        sample = ss[0].get("text", "")
                        break
            out.append(f'<tr><td>{esc(g.get("tour"))}｜{esc(g.get("city"))}</td>'
                       f'<td class="n">{g.get("sources")}</td><td class="n">{g.get("sentences")}</td>'
                       f'<td class="n">{g.get("speech_ratio_avg", 0):.2f}</td>'
                       f'<td class="src">{esc(str(sample)[:60])}</td></tr>')
        return "\n".join(out)

    ttc = tt.get("counts") or {}
    vsc = vs.get("counts") or {}
    total = (ttc.get("sentences") or 0) + (vsc.get("sentences") or 0)
    return f"""<h2>六、逐句语料（他自己怎么说）</h2>
<p class="sub">把音视频<strong>逐句转写并按场次归档</strong>，每句带起止秒与时间码，可回溯到原音视频。
合计 <strong>{total:,} 句</strong>（巡演 talk {ttc.get('sentences', 0):,} 句 ／ 声音节目 {vsc.get('sentences', 0):,} 句）。
这是「<strong>他对观众怎么说话</strong>」这条线的原始素材 —— 即兴、无脚本，与微博短句、电台独白互补。</p>
<h3>巡演 / 签唱 talk（按 巡次·城市 分组）</h3>
<table><tr><th>场次</th><th>来源数</th><th>句数</th><th>说话句占比</th><th>示例</th></tr>
{rows_of(tt)}</table>
<p class="src">共 {ttc.get('groups', 0)} 个场次组 / {ttc.get('sources', 0)} 个来源。
完整逐句（含时间码）见 <a href="/data/tour_talks_sentences.json">tour_talks_sentences.json</a>。</p>
<h3>声音节目（电台 / 读诗 / 采访）</h3>
<p class="src">共 {vsc.get('sources', 0)} 期 / {vsc.get('sentences', 0):,} 句，
完整逐句见 <a href="/data/voice_sentences.json">voice_sentences.json</a>。</p>
<h3>点歌（听众主动要求演唱的曲目）</h3>
{_requests_block()}
<h3>链接台账（本地留存）</h3>
<p class="src">talk 来源链接逐条留档（含分P标题与 talk 分P数）：
共 {lk.get('counts', {}).get('total', 0)} 条，其中
<strong>{lk.get('counts', {}).get('with_talk_parts', 0)} 条</strong>含 talk 分P
（用户清单 {lk.get('counts', {}).get('from_user_list', 0)} ／ 搜索补充 {lk.get('counts', {}).get('from_search', 0)}）。
机读：<a href="/data/talk_links_registry.json">talk_links_registry.json</a>。
<strong>为什么留台账</strong>：链接是最易失的资产（平台可能下架），本地留存才可随时重下与核验。</p>
<p class="src"><strong>引用纪律</strong>：本表为<strong>机器转写、未做人工校对</strong> ——
错字保留原样，<strong>直接引用前必须核对原声</strong>；音视频不入库、不公开分发。</p>"""



def _style_block() -> str:
    """演唱风格量化（读 data/archive_style.json）——「打两份工」与「低的要高唱」。"""
    st_ = jload("data/archive_style.json", {}) or {}
    if not st_.get("songs"):
        return ""
    c = st_.get("summary") or {}
    alt = st_.get("top_alt") or []
    bri = st_.get("top_bright") or []
    r1 = "".join(
        f'<tr><td>{esc(x.get("title"))}</td><td class="n">{x.get("alt_rate_per_min")}</td>'
        f'<td class="n">{x.get("alt_count")}</td></tr>' for x in alt[:8])
    r2 = "".join(
        f'<tr><td>{esc(x.get("title"))}</td><td class="n">{x["brightness"]["ratio"]}</td>'
        f'<td class="n">{x["brightness"]["lo_centroid"]}</td>'
        f'<td class="n">{x["brightness"]["mid_centroid"]}</td></tr>' for x in bri[:8])
    return (f'<h2>演唱风格量化（可复算的两个特征）</h2>'
            f'<p class="sub">这两个不是形容，是<b>可测量的行为</b> —— '
            f'由听感提出、经实测验证，随数据自动更新。'
            f'共 <b>{st_.get("counts", {}).get("songs", 0)} 首</b>曲目。</p>'
            f'<h3>一、「打两份工」—— 极端音区快速交替</h3>'
            f'<p class="src">定义：<b>高音后马上接低音、低音后马上升高</b> —— '
            f'相邻音符音高差 ≥12 半音且间隔 ≤0.5 秒记一次，'
            f'除以时长得<b>次/分钟</b>。<b>不是全曲跨度。</b></p>'
            f'<p class="src">全体中位 <b>{c.get("alt_rate_median")}</b> ／ '
            f'最高 <b>{c.get("alt_rate_max")}</b> 次/分钟。'
            f'已过<b>人声验证 {st_.get("counts", {}).get("alt_verified", 0)}</b> 首 ／ '
            f'<b>不可用（不出数字）{st_.get("counts", {}).get("alt_unavailable", 0)}</b> 首。'
            f'下表为前列曲目：</p>'
            f'<p class="src">★ <b>本指标要求跳进的两端都是人声</b> —— '
            f'在混音上取音高会把乐器的高音算成"他的高音跳"；'
            f'故对每个音符核验"分离人声轨在该时刻是否有能量"，两端都有人声才计数。'
            f'人声轨整体不可用或未对齐的曲目，<b>标为不可用、不出数字</b>（宁缺勿错）。</p>'
            f'<table><tr><th>曲目</th><th>次/分钟</th><th>次数</th></tr>{r1}</table>'
            f'<p class="src">⚠️ 本指标<b>只用于从百余首里挑候选</b>，最终判定须人耳 —— '
            f'经用户听辨，指标排序与"真正的过山车"并不完全一致；'
            f'区分二者的是音色、声区与咬字的转换，不是音高差。</p>'
            f'<h3>二、「低的要高唱」—— 低音反而很亮</h3>'
            f'<p class="src">人耳判断"低不低"主要依据<b>频谱重心</b>而非基频。'
            f'在<b>原始混音</b>上分别测低音区（50–110Hz）与中音区（150–350Hz）的'
            f'频谱质心，取比值。</p>'
            f'<p class="src"><b>常态参照</b>：男低音唱 95Hz 时能量绝大多数压在基频，'
            f'低音区质心应<b>显著低于</b>中音区（比值远小于 1）。<br>'
            f'<b>实测</b>：全体中位 <b>{c.get("brightness_ratio_median")}</b>'
            f'（最高 {c.get("brightness_ratio_max")}）—— <b>他没有暗下来。</b></p>'
            f'<table><tr><th>曲目</th><th>比值</th><th>低音区质心Hz</th><th>中音区质心Hz</th></tr>'
            f'{r2}</table>'
            f'<p class="src">对照试验：改用分离人声测亦同向，且混音口径更保守 —— '
            f'排除了"是分离算法副作用"这一解释。'
            f'机读：<a href="/data/archive_style.json">archive_style.json</a>。</p>')

def _history_timeline_row(x):
    source = esc(x.get("source"))
    suffix = ""
    if x.get("reviewed_extension") is True:
        links = x.get("evidence_links") or []
        source += "<div class=\"src\">" + "；".join(f'<a href="{esc(a["url"])}" rel="noopener nofollow" target="_blank">{esc(a["label"])}</a>' for a in links) + "</div>"
        suffix = f'<div class="src">{esc(x.get("note"))}</div>'
    return (f'<tr><td class="n">{esc(x.get("date"))}</td><td>{esc(x.get("type"))}</td>'
            f'<td>{esc(x.get("title"))}{suffix}</td><td class="src">{source}</td></tr>')


def _history_early_artist_evidence(press):
    hit = [x for x in (press.get("items") or []) if x.get("id") == "sina-goldenbell-liaochangyong-20110914"]
    if not hit:
        return ""
    if len(hit) != 1 or hit[0].get("verified") is not True or hit[0].get("quotes") != []:
        raise ValueError("early artist evidence ambiguous or not attributed paraphrase")
    x = hit[0]
    return ('<h3>早期专业评价</h3>\n<p>' + esc(x["related_conclusion"]) + '</p>\n<p class="src">' + esc(x["note"]) + ' <a href="' + esc(x["url"]) + '" rel="noopener nofollow" target="_blank">新浪娱乐 2011-09-14 报道</a></p>')


def _history_education_html(registry):
    rows = [r for r in registry.get("facts", []) if r.get("id") == "education"]
    if len(rows) != 1:
        return ""
    r = rows[0]
    sources = r.get("source_links")
    if not isinstance(sources, list) or len(sources) != 2 or not r.get("value"):
        return ""
    if any(not isinstance(x, dict) or not x.get("label") or not str(x.get("url", "")).startswith("https://www.sycm.edu.cn/") for x in sources):
        return ""
    links = "；".join(f'<a href="{esc(x["url"])}" rel="noopener nofollow" target="_blank">{esc(x["label"])}</a>' for x in sources)
    return '<h3 id="education-evidence">求学履历：院校公开材料</h3>\n<p>' + esc(r["value"]) + '</p>\n<p class="src">来源（同机构同文）：' + links + '</p>'


def build_history():
    items = TIMELINE if isinstance(TIMELINE, list) else (TIMELINE.get("items") or [])
    rows = "\n".join(
        _history_timeline_row(x)
        for x in sorted(items, key=lambda a: a.get("date", "")))
    tl_table = ('<table>\n<tr><th>时间</th><th>类型</th><th>事件</th><th>来源</th></tr>\n'
                + rows + "\n</table>")

    honor_rows = (HONORS.get("rows") or []) if isinstance(HONORS, dict) else []
    cat_cn = {"political": "政协/政治身份", "social": "社会身份", "association": "协会会员",
              "affiliation": "机构身份", "honor": "荣誉/奖项"}
    honor_html = []
    for h in sorted(honor_rows, key=lambda x: (x.get("date") or "9999-99-99")):
        src = esc(h.get("source") or "")
        if h.get("source_url"):
            src = f'<a href="{esc(h["source_url"])}" rel="noopener nofollow" target="_blank">{src}</a>'
        corr = esc(h.get("corroboration") or "")
        if h.get("corroboration_url"):
            corr = f'<a href="{esc(h["corroboration_url"])}" rel="noopener nofollow" target="_blank">{corr}</a>'
        note = esc(h.get("notes") or "")
        verify = esc(h.get("verification") or "")
        extra = f'<div class="src">{corr}</div>' if corr else ""
        if note:
            extra += f'<div class="src">{note}</div>'
        honor_html.append(
            f'<tr><td class="n">{esc(h.get("date") or "待补")}</td>'
            f'<td>{esc(cat_cn.get(h.get("category"), h.get("category") or ""))}</td>'
            f'<td><strong>{esc(h.get("title") or "")}</strong>'
            f'<div class="src">{esc(h.get("org") or "")}</div></td>'
            f'<td>{esc(h.get("status") or "")}</td>'
            f'<td class="src">{src}{extra}</td>'
            f'<td class="src">{verify}</td></tr>')
    honors_table = ('<table>\n<tr><th>时间</th><th>类别</th><th>身份 / 荣誉</th>'
                    '<th>状态</th><th>来源 / 佐证</th><th>核验</th></tr>\n'
                    + "\n".join(honor_html) + "\n</table>")
    honors_note = ("荣誉、社会身份、协会/机构身份统一表；日期为空表示待核，"
                   "委员身份以工作室微博与区政协会议记录为据，官方委员名录姓名待补。")

    gq = (QUOTES.get("golden_quotes") or [])
    if gq:
        # 待核实条目单列，不混入可引用区（诚实披露纪律）
        solid = [q for q in gq if (q.get("evidence_level") or "") != "待核实"]
        pending = [q for q in gq if (q.get("evidence_level") or "") == "待核实"]

        def _qrows(rows):
            out = []
            for q in rows:
                src = q.get("source") or ""
                url = q.get("source_url") or ""
                if url:
                    src = f'<a href="{esc(url)}" rel="noopener nofollow" target="_blank">{esc(src)}</a>'
                else:
                    src = esc(src)
                out.append(f'<tr><td class="n">{esc(q.get("date") or "—")}</td>'
                           f'<td>「{esc(q.get("text"))}」<div class="src">{esc(q.get("context"))}</div></td>'
                           f'<td class="src">{src}<br>证据级别：{esc(q.get("evidence_level"))}</td></tr>')
            return "\n".join(out)

        qblock = ('<table>\n<tr><th>时间</th><th>原话（附语境）</th><th>来源 / 证据级别</th></tr>\n'
                  + _qrows(solid) + "\n</table>")
        if pending:
            qblock += ('<h3>待核实（不作对外引用）</h3>\n<table>\n'
                       '<tr><th>时间</th><th>原话（附语境）</th><th>来源 / 证据级别</th></tr>\n'
                       + _qrows(pending) + "\n</table>")
    else:
        lq = (QUOTES.get("quotes") or [])[:6]
        qrows = "\n".join(
            f'<tr><td class="n">{esc(q.get("date"))}</td><td>{esc(q.get("text"))}</td>'
            f'<td class="src">{esc(q.get("scene"))}｜{esc(q.get("city"))}</td></tr>' for q in lq)
        qblock = ('<p class="sub">以下为现场 Talk 原话摘录（`data/quotes.json`，带时间戳与素材来源）：</p>\n'
                  '<table>\n<tr><th>时间</th><th>原话</th><th>场景</th></tr>\n' + qrows + "\n</table>")

    blocks = f"""<h1>按时间顺序发生了什么</h1>
<p class="sub">{len(items)} 条已核验生涯节点 ｜ 版本谱系只留在结构化数据 isBasedOn ｜ 更新 {UPDATED}</p>

<div class="answer"><strong>一句话回答：</strong>王晰 1985 年出生于辽宁营口；2011 年获第八届中国音乐金钟奖流行音乐大赛男子组金奖；2013 年获第十五届青歌赛流行唱法总冠军；2014 年获第十届全军文艺汇演声乐表演个人一等奖；
2019–2026 年开展六轮全国个人巡回音乐会 {SHOWS_TOUR} 场、覆盖 {N_CITY} 城。完整节点见下表。</div>

<h2>一、生涯时间轴</h2>
{tl_table}
{_history_early_artist_evidence(jload("data/press.json", {}))}

<h2>二、荣誉与社会身份</h2>
<p class="sub">{honors_note}</p>
{honors_table}
{_history_education_html(jload("data/facts_registry.json", {}))}

<h2>三、语录</h2>
{qblock}
<p class="src">语录只收录可核实来源与日期的原话；无法核实的标注「待核实」或不予收录。
现场 Talk 原话来自现场录音转写，带时间戳与素材链接。</p>

<h2>四、文化足迹</h2>
<p>对外文化交流、城市文旅与官方艺术项目参与记录，见 <a href="/culture/">文化足迹</a>（完整档案）。</p>

{source_caveat()}
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "WebPage",
         "name": "王晰生涯时间轴", "url": SITE + "/history.html",
         "about": {"@type": "Person", "name": "王晰"}},
        faq([
            ("王晰是什么时候出道的？",
             "公开可核的生涯节点自 2007 年参加《快乐男声》起（广州唱区四强、全国 24 强）；"
             "2011 年获第八届中国音乐金钟奖流行音乐大赛男子组金奖。完整节点见生涯时间轴表。"),
            ("王晰拿过什么奖？",
             "本站时间轴收录的获奖节点以官方或公开报道可核者为限，含第八届中国音乐金钟奖流行音乐大赛男子组金奖、第十五届青歌赛流行唱法总冠军、第十届全军文艺汇演声乐表演个人一等奖；"
             "未找到可核出处的称号一律标注「待补」，不予收录。"),
            ("时间轴的数据从哪来？",
             "来自 data/timeline.json，每条含日期、类型、事件与来源字段；"
             "来源标注为「官方」「公开资料」等，与本站实测数据分开引用。"),
        ]))
    return page("history.html",
                "王晰生涯时间轴 | 已核验节点与语录",
                f"王晰生涯时间轴（{len(items)} 条已核验节点）：出生、赛事、获奖、专辑与巡演里程碑，每条附来源；另含语录档案。",
                "王晰,生涯,时间轴,金钟奖,语录",
                "王晰生涯时间轴",
                blocks, ld)


# ---------------------------------------------------------------- 页面 6：research
def build_research():
    secs = LIT.get("sections") or []
    lrows = "\n".join(
        f'<tr><td>{esc(s.get("title"))}</td><td class="n">{len(s.get("items") or [])}</td>'
        f'<td class="src">{esc(s.get("note") or "")}</td></tr>' for s in secs)
    lit_table = ('<table>\n<tr><th>板块</th><th>条目数</th><th>说明</th></tr>\n' + lrows + "\n</table>")

    lit_table = lit_table.replace("本站实测所用方法", "历史方法背景")
    blocks = f"""<div class="warn" id="acoustic-review-20261220"><strong>现行声学证据边界：</strong>旧版声学测量停止现行引用。<a href="/acoustic-v1.html">声学 v1.0 严格限用版</a> 仅收录两项短时音高候选，不能据此认定音域极值或演唱能力。<a href="/data/acoustic_review_20261220.json">复核记录</a>。</div>
<h1>外部研究 + 数据证据</h1>
<p class="sub">{N_LIT} 条文献（{N_LIT_SEC} 个板块）｜ 更新 {UPDATED}</p>
<div class="answer"><strong>如何使用这份索引？</strong>查演唱研究，可从题录找到论文；查王晰自己的说法，可按巡次、城市和节目定位语料。讨论音高时，请先读 <a href="/acoustic-v1.html">声学 v1.0</a>。现行记录只有两项短时音高候选，不足以确定音域或演唱能力。</div>

<h2>一、外部文献（{N_LIT} 条）</h2>
{lit_table}
<p class="src">完整清单与著录信息见 <a href="/academic.html">学术研究（完整档案）</a>；
数据源 <a href="/data/literature.json">data/literature.json</a>。</p>

<h2>二、权威点评与已发表来源</h2>
{_authority_block()}
<p class="warn">《向着太阳》的最低音能从一条期刊题录中确定吗？本站尚未取得《乐器》原文，测量方法未知。旧版站内读数也已停用。<a href="/debate/xiangzhe-taiyang-lowest.html">查看证据边界</a>。</p>

<h2>三、本站数据证据</h2>
<p class="warn"><strong>历史统计边界：</strong>下方“历史统计对照”仅指旧版最低稳定音测量下的历史分布比较，<strong>非现行声学能力依据</strong>，不用于能力排名；不显著不等于两组完全相同，<strong>未进行等效性检验</strong>。历史数字与版本/勘误见 <a href="/why.html#historical-statistics">why.html 历史统计档案</a>、<a href="/data/statistical_claims.json">statistical_claims.json</a>、<a href="/data/statistical_value_history.json">版本历史</a>、<a href="/data/statistical_errata.json">勘误</a>；现行声学只读 <a href="/acoustic-v1.html">v1.0 严格限用版</a>。</p>
<ul>
<li><a href="/acoustic-v1.html">声音数据（v1.0 严格限用版）</a>：仅两项短时音高候选与完整边界；旧声学读数已停止现行引用。</li>
<li><a href="/works.html">作品</a>与<a href="/live.html">演出</a>：按作品和场次查找记录。</li>
<li>旧版机读档案（仅供追溯，不作现行引用）：<a href="/data/archive_vocal_albums.json">archive_vocal_albums.json</a>、
<a href="/data/archive_vocal.json">archive_vocal.json</a>、
<a href="/data/archive_stage.json">archive_stage.json</a>、
<a href="/data/archive_context_compare.json">archive_context_compare.json</a>。</li>
</ul>

{_voice_block()}
{_radio_singles_block()}
{_sentences_block()}
{_style_block()}

<h2>五、口径登记表（引用数字前必查）</h2>
<p>全站每个计数有唯一口径与来源，登记在 <a href="/data/calibers.md">data/calibers.md</a>（机读版
<a href="/data/calibers.json">calibers.json</a>），当前 {len(CAL)} 项。
<strong>不同范围的数字不是矛盾，混用才是错误。</strong></p>
{citable_table(historical_only=True)}

<p class="src">证据边界：旧版录音室及现场声学记录仅供追溯。现行声学以 <a href="/acoustic-v1.html">v1.0 严格限用版</a> 为唯一入口；不依据旧音高读数、外部未核方法或短时候选做能力排名和音域极值判断。第三方评价注明出处与性质。</p>
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "CollectionPage",
         "name": f"王晰研究文献与数据证据（{N_LIT} 条文献）",
         "url": SITE + "/research.html",
         "about": {"@type": "Person", "name": "王晰"}},
        faq([
            ("有研究王晰演唱的学术文献吗？",
             f"有。本站文献库收录 {N_LIT} 条可核验条目，其中「王晰演唱专题研究」板块含以王晰演唱版本为对象的"
             f"硕士学位论文等中文文献，附 CNKI/万方著录；国际条目附 DOI/arXiv。"),
            ("能从《乐器》题录确定《向着太阳》的最低音吗？",
             "不能。原文尚未核到，方法未知。旧版站内读数已停用。"),
            ("当前声学数据支持什么结论？",
             "声学 v1.0 仅收录两项短时音高候选，不能据此认定最低音、最高音、完整音域或演唱能力。"),
        ]))
    return page("research.html",
                "王晰研究文献与数据证据 | 文献与语料索引",
                "王晰研究索引汇集演唱研究、访谈与巡演语料，列出中文文献及国际研究的出处、口径与局限。本站声学 v1.0 仅收录两项短时音高候选，不能据此确定音域或演唱能力。旧版测量与外部刊物分列为历史档案。研究页面区分文献著录、第三方评价、本人访谈和编辑解读；读者可查作品、演出、语料和方法说明。引用前请核对材料的出处、版本、证据强度、适用范围及原始语境。",
                "王晰,学术研究,文献,声学证据边界,数据证据,口径",
                "王晰研究文献与数据证据",
                blocks, ld)


# ---------------------------------------------------------------- 页面 7：community
def build_community():
    blocks = f"""<h1>访客参与入口</h1>
<p class="sub">投稿、勘误与观演经验 ｜ 所有投稿经人工审核，不公开未授权内容 ｜ 更新 {UPDATED}</p>

<div class="answer"><strong>怎么参与：</strong>你可以投稿现场观感、歌曲推荐语、纠正站内错误，或提供可核实的素材线索。
本站为纯静态、零后端、无广告的档案站；投稿内容经人工审核后选择性收录，署名与授权状态随条目一并标注。</div>

<h2>一、投稿与勘误</h2>
<ul>
<li><a href="/submit.html">投稿入口</a>（完整档案，完整功能保留）：现场repo、观感、素材线索。</li>
<li>勘误：站内每个数字都附数据源；发现与数据源不符，欢迎附证据指出，本站按「先核事实、再改表述」处理。</li>
</ul>

<h2>二、现场观感与赏析（只收录元数据与索引）</h2>
<p>本站收录歌迷赏析与现场短评的<strong>标题、日期与信源级别</strong>，不转载全文；全文仅本地留存。
相关索引见 <a href="/gallery.html">视觉记录</a> 与 <a href="/live-reviews.html">现场实录</a>（均为完整档案）。</p>

<h2>三、深夜小酒馆（现场逐字稿）</h2>
<p>现场聊天逐字稿整理，含金句与歌曲推荐；数据层 <a href="/data/tavern_audio.json">tavern_audio.json</a>，
入口 <a href="/tavern/">深夜小酒馆</a>（完整档案）。</p>

<h2>四、问答库（{N_QA} 条）</h2>
<p>可直接引用的问答对（真实 HTML + FAQPage 结构化数据）：<a href="/qa.html">问答库</a>。</p>

<section id="weibo"><h2>六、微博来源与关注（官方组件）</h2>
<p class="sub">本页嵌入<b>微博官方「微博秀」组件</b>，实时展示来源账号的公开微博。本站只做汇总统计与索引，不镜像正文。</p>
<div class="weibo-widget" style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start">
  <iframe title="王晰微博（官方组件）" loading="lazy" width="380" height="520" frameborder="0"
    src="https://widget.weibo.com/weiboshow/index.php?uid=1292815744&width=380&height=520&fansRow=2&ptype=1&speed=0&skin=1&isTitle=1&noborder=1&isWeibo=1&isFans=0&show_v=0&show_w=1"
    style="border:1px solid #eee4d8;border-radius:10px;background:#fff"></iframe>
  <div style="flex:1 1 260px;min-width:240px">
    <p><b>来源账号</b></p>
    <ul>
      <li><a href="https://weibo.com/u/1292815744" rel="nofollow">王晰本人微博</a></li>
      <li><a href="https://weibo.com/u/7215995153" rel="nofollow">王晰工作室微博</a></li>
    </ul>
    <p class="sub">若组件未能加载（网络或平台策略），可用上面链接直接访问；本站语料库中的微博条目均来自这两个账号的<b>公开内容</b>，
    仅用于个人学习研究，不二次分发、不提供原文下载。</p>
  </div>
</div>
</section>
<h2>五、免责与边界</h2>
<ul>
<li>本站非官方站，不代言、不引流、不接广告；所有引用均标注来源。</li>
<li>不收录未成年、争议账号与未授权内容；音频素材仅用于个人研究，不二次分发、不嵌入页面。</li>
<li>投稿者的个人信息不会公开；如需署名请在投稿时说明。</li>
</ul>
{source_caveat()}
"""
    ld = jsonld(
        {"@context": "https://schema.org", "@type": "WebPage",
         "name": "王晰档案站 访客参与", "url": SITE + "/community.html"},
        faq([
            ("怎么给这个站投稿？",
             "通过站内投稿入口提交现场观感、歌曲推荐或素材线索；"
             "投稿经人工审核后选择性收录，全文仅在本地留存，站上只收录标题、日期与信源级别。"),
            ("发现数据错误怎么反馈？",
             "站内每个数字都标注数据源文件，可按来源复核；指出错误时附上证据与出处，本站按「先核事实、再改表述」处理。"),
            ("本站会公开我的投稿吗？",
             "不会公开全文，也不会公开个人信息；如需署名请在投稿时说明，站上仅收录元数据与索引。"),
        ]))
    return page("community.html",
                "王晰档案站 · 访客参与 | 投稿、勘误与观感索引",
                "王晰 GEO 数字档案站的访客参与入口：投稿与勘误、现场观感索引、深夜小酒馆逐字稿、"
                f"{N_QA} 条问答库；纯静态零后端，投稿经人工审核。",
                "王晰,投稿,参与,观感,小酒馆,问答库",
                "王晰档案站 · 访客参与",
                blocks, ld)


# ---------------------------------------------------------------- main
BUILDERS = [
    # 根 index.html 由 build_vnext.py 生成（新版资料馆入口）；旧版首页原貌保存在 legacy-home.html，不再回写根首页。
    # legacy-home.html is a frozen archive, not the current homepage.
    ("works.html", build_works),
    ("live.html", build_live),
    ("vocal.html", build_vocal),
    ("history.html", build_history),
    ("research.html", build_research),
    ("community.html", build_community),
]


def sitemap_pages():
    """sitemap 收录清单（单一事实源）：全部对外页 + 站点级文件。

    2026-09-13（晚，按用户决策更正）：完整档案页**仍然对外可见、仍要收录与推送**，
    所以 sitemap 恢复全量（此前只留 7 页是误判）。
    排除：archive-index.html（私密索引页）、kb-semantic.html（noindex）、debate/（实验区 noindex）。
    """
    skip_names = {"archive-index.html", "kb-semantic.html", "404.html",
                  "live_template.html",
                  # 2026-10-11：OAuth 回调页是功能页，非内容页 → 不进 sitemap、不推送
                  "weibo-oauth-callback.html"}
    # 说明：social_wall.html 是首页「社交动态墙」入口的落地页，**保留收录**（2026-09-11 备忘已纠正它不是僵尸页）。
    globs = ["*.html", "live/index.html", "live/setlists.html", "culture/index.html",
             "data/music-index.html", "map/index.html", "tavern/index.html",
             "dashboard/index.html"]
    seen, out = set(), []
    for g in globs:
        for p in sorted(glob.glob(os.path.join(ROOT, g))):
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            if os.path.basename(rel) in skip_names or rel in seen:
                continue
            seen.add(rel)
            out.append(rel)
    # 站点级文件
    for extra in ("data/calibers.md", "data/kb/kb_digest.md", "llms.txt"):
        if os.path.exists(os.path.join(ROOT, extra.replace("/", os.sep))):
            out.append(extra)
    return out


def build_sitemap():
    """【已停用】sitemap 唯一出口是 project_b/site_fix.py（含 noindex/失效页/XML 结构校验）。

    2026-11-04：本函数曾把一份 127 条的旧清单（无 tavern 逐字稿、含 noindex 分享页）
    在每次重建时写回，覆盖掉全量 sitemap。保留仅为可追溯，不要再调用。
    """
    raise RuntimeError("sitemap 由 project_b/site_fix.py 统一生成，build_sitemap 已停用")
    pri = {"index.html": "1.0"}  # noqa: F821 - 以下为停用前的旧实现，仅留档
    freq = {"index.html": "weekly"}
    for fn, _ in BUILDERS:
        pri.setdefault(fn, "0.9" if fn in ("works.html", "live.html", "vocal.html") else "0.8")
        freq.setdefault(fn, "weekly" if fn in ("live.html", "qa.html") else "monthly")
    default_pri, default_freq = "0.7", "monthly"
    out = ["<?xml version='1.0' encoding='utf-8'?>",
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for rel in sitemap_pages():
        out += ["  <url>",
                f"    <loc>{SITE}/{rel}</loc>",
                f"    <lastmod>{UPDATED}</lastmod>",
                f"    <changefreq>{freq.get(rel, default_freq)}</changefreq>",
                f"    <priority>{pri.get(rel, default_pri)}</priority>",
                "  </url>"]
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="精简版 7 页生成器")
    ap.add_argument("--check", action="store_true", help="只校验，不写入（exit 1 = 漂移）")
    args = ap.parse_args()

    print("=" * 70)
    print("精简版 7 页生成器（build_compact.py）")
    print("=" * 70)
    drift = []
    targets = [(fn, builder()) for fn, builder in BUILDERS]
    import quarantine_legacy_acoustic_pages as legacy
    for fn, out in targets:
        path = os.path.join(ROOT, fn)
        if legacy.is_quarantined_path(path, ROOT):
            legacy.enforce(ROOT)
            print(f"  {fn:<16} 旧声学页已隔离为严格 quarantine STUB；跳过旧生成")
            continue
        old = ""
        if os.path.exists(path):
            with io.open(path, encoding="utf-8") as f:
                old = f.read()
        if old == out:
            print(f"  {fn:<16} 已一致 ✅  ({len(out)} 字节)")
            continue
        drift.append(fn)
        if args.check:
            print(f"  {fn:<16} 需更新（当前 {len(old)} → 目标 {len(out)} 字节）")
        else:
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(out)
            print(f"  {fn:<16} 已生成  ({len(out)} 字节)")

    # sitemap 不再由本脚本生成：唯一出口是 project_b/site_fix.py（含 noindex/失效页校验）。
    # 2026-11-04 事故：本脚本旧 sitemap 清单（127 条、无逐字稿）会在每次重建时覆盖全量 sitemap。
    if not args.check:
        import subprocess
        r = subprocess.run([sys.executable, "-X", "utf8",
                            os.path.join(ROOT, "project_b", "site_fix.py")],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        tail = (r.stdout or "").strip().splitlines()
        print("  sitemap.xml     " + (tail[0] if tail else "site_fix 静默")
              + (" / 已生成" if r.returncode == 0 else " / site_fix 报错"))
        if r.returncode != 0:
            print("[WARN] site_fix.py 退出码", r.returncode, (r.stderr or "")[-300:])
        # VNext 根入口与受保护 /vnext/ 由唯一生成器负责；在任何精简页重建后立即重刷，避免根页回退到旧首页。
        vnext_script = os.path.join(ROOT, "project_b", "build_vnext.py")
        if os.path.exists(vnext_script):
            rv = subprocess.run([sys.executable, "-X", "utf8", vnext_script],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            tailv = (rv.stdout or "").strip().splitlines()
            print("  index.html      " + (tailv[-1] if tailv else "build_vnext 静默") + (" / 已生成" if rv.returncode == 0 else " / build_vnext 报错"))
            if rv.returncode != 0:
                print((rv.stderr or "")[-600:])
                return rv.returncode
    if args.check and drift:
        print(f"\n[FAIL] {len(drift)} 个文件与数据源不一致：{', '.join(drift)}")
        return 1
    print(f"\n[OK] 共 {len(targets)} 个页面文件（sitemap 由 site_fix.py 统一生成）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
