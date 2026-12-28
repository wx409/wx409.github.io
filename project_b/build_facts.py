# -*- coding: utf-8 -*-
"""事实登记表生成器（与 calibers.json 并列的第二张"字典"）。

为什么需要它：同一类事实错误已经犯过多次——
  · 专辑发行年份（v2 指令、综合评估报告两次写错/被质疑）
  · 求学履历（区分院校已证事实与年份、专业及学位待核线索）
  · 赛事/机构归属细节
本表把这类**反复出错的事实字段**登记为机读字典：正确值 + 出处 + 核实日期 + **已知错误写法**，
配套 `check_facts_preflight.py` 在文稿/报告/指令生成前强制过一遍。

数据来源优先级（自动派生部分）：
  1. `data/albums.json` 的 release
  2. 站点搜索索引/大屏里各曲 release（取该专辑最早与最晚）
人工核实部分（curated）来源见每条 source。

用法：python -X utf8 project_b/build_facts.py
输出：data/facts_registry.json、data/facts_registry.md
"""
from __future__ import annotations

import argparse
import io
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALBUMS = ROOT / "data" / "albums.json"
SEARCH_IDX = ROOT / "data" / "site_search_index.json"
DASH = ROOT / "dashboard" / "dashboard_data.json"
OUT_JSON = ROOT / "data" / "facts_registry.json"
OUT_MD = ROOT / "data" / "facts_registry.md"

# ── 人工核实的事实（每条必须带 source 与 checked 日期）────────────────
CURATED = [
    {
        "id": "education", "label": "求学履历",
        "value": "沈阳音乐学院继续教育学院在公开简介及2024年成人教育招生简章中将王晰列为优秀毕业生。具体入学/毕业年份、专业、学位及辽宁艺术职业学院就读履历仍待核；旧媒体及百科所述2004年入学、2014年毕业及学位仅作待核线索。",
        "source": "沈阳音乐学院继续教育学院简介：https://www.sycm.edu.cn/dis_Info_dw.aspx?DWid=79&Mid=547&Sid=738&Vid=-1；2024年成人教育招生简章：https://www.sycm.edu.cn/display_son.aspx?DWid=79&Nid=27357&Vid=-1。两页同机构同文，不计为独立双源。",
        "checked": "2026-12-29",
        "wrong": [],
        "source_links": [{"label": "沈阳音乐学院继续教育学院简介", "url": "https://www.sycm.edu.cn/dis_Info_dw.aspx?DWid=79&Mid=547&Sid=738&Vid=-1"}, {"label": "2024年成人教育招生简章", "url": "https://www.sycm.edu.cn/display_son.aspx?DWid=79&Nid=27357&Vid=-1"}],
    },
    {
        "id": "institution_line", "label": "机构归属时间线",
        "value": "海政文工团（2011→2018-09 撤编）→ 乐华娱乐（2019-04-09→2024）→ 中国东方演艺集团（2025→今）",
        "source": "kb_digest.md 里程碑（含 2018-09 国防部撤编、2019-04-09 生日官宣签约）",
        "checked": "2026-09-10",
        "wrong": ["写「2018 年仍在海政文工团在职演出」而不注明撤编",
                  "把乐华签约定在 2018 年"],
    },
    {
        "id": "awards", "label": "赛事与奖项",
        "value": "2011 第八届中国音乐金钟奖流行音乐大赛男子组金奖；2013 第十五届 CCTV 青年歌手电视大奖赛流行唱法总冠军；2014 第十届全军文艺汇演声乐表演个人一等奖；2016-02-19《我是歌手》第四季第六期：演唱《Besame Mucho》获当期第一、踢馆成功（节目播出日，非录制日）",
        "source": "2011、2013 · https://www.cflac.org.cn/wywzt/yy/yysh/yyjzj/201110/t20111028_15407.htm · https://www.cntv.cn/qgs/ · https://www.cflac.org.cn/wywzt/2013/15qinggesai/meiti/201306/t20130605_195648.html · https://ent.people.com.cn/n1/2018/1212/c1012-30462452.html。2014 · https://www.dfyanyi.com/dfyyjt/ejyy/202608/6da4f91ae64145ceb1b81735ba7b741e.shtml · https://m.thepaper.cn/newsDetail_forward_16513532 · https://www.showstart.com/event/311426。2016 · 新华网 2016-02-20（《我是歌手》逆袭的低音炮） · https://news.sina.com.cn/o/2016-02-20/doc-ifxprupc9511187.shtml · https://www.mgtv.com/b/290525/3105415.html · https://ent.sina.com.cn/music/zy/2016-02-19/doc-ifxprucu3019926.shtml?from=wap",
        "checked": "2026-12-24",
        "wrong": ["把《我是歌手》第四季第六期当期第一/踢馆成功写成「补位夺冠」或「歌王/总冠军」；把播出日期写成录制日期；把评论「打破高音必胜论」当比赛事实",
                  "把金钟奖写成「金奖第一名（终身）」等加码说法"],
    },
    {
        "id": "interval_semitone_rule", "label": "音程换算（自测纪律）",
        "value": "F#2(midi 42) → B1(midi 35) = 7 个半音；B1(约 61.7Hz) 比 Low C(C2 65.4Hz) 低 1 个半音",
        "source": "本项目实测（numeral 由 midi 差值计算，禁用「感觉像五个半音」类估计）",
        "checked": "2026-09-10",
        "wrong": ["F#2 到 B1 说成五个半音", "B1 比 Low C 说成低两个半音"],
    },
    {
        "id": "index_cutoff", "label": "指数数据截止日",
        "value": "本年度（2026）指数数据截至 2026-09-08；年度值：2023=1011.5 / 2024=881.1 / 2025=861.5 / 2026=685.6",
        "source": "data/archive_baseline.json（compute_baseline_v1.py 追踪池日均口径）",
        "checked": "2026-09-10",
        "wrong": ["引用年度指数时不注明截止日期", "沿用 1013/880/862/686 旧值（千分位缺陷版）"],
    },
    {
        "id": "moscow_2025", "label": "2025 莫斯科相关",
        "value": "2025-09-16 格涅辛音乐学院交流，9月17日报道。2025-09-20 代表中国参加国际视界音乐大赛，328分、第9名。",
        "source": "格涅辛音乐学院2025年报第115、124页、中新网、赛事主办方 · https://gnesin-academy.ru/upload/iblock/37e/0dsdie7u0fnu5f2op46ageempi50c263/Samoobsledovanie_2025.pdf#page=115 · https://www.chinanews.com.cn/cul/2025/09-17/10484052.shtml · https://intervision.world/en/participants-en/china-en/",
        "checked": "2026-12-24",
        "wrong": ["将报道日期写成当地活动日", "把个人排名当作官方名次"],
    },
    {
        "id": "medal_2013", "label": "2013 随海军赴俄联演",
        "value": "2013 年随中国海军赴俄罗斯参加中俄海上联演，荣立个人三等功",
        "source": "kb_digest.md 里程碑（履历条目）；论文初稿沿用",
        "checked": "2026-09-10",
        "wrong": ["写成「二等功」或「集体三等功」"],
    },
]


def album_dates() -> list[dict]:
    """专辑发行：albums.json 的 release + 索引里各曲 release 的最早/最晚。"""
    out = []
    alb = json.load(io.open(ALBUMS, encoding="utf-8"))
    rel_map: dict[str, str] = {}
    try:
        idx = json.load(io.open(SEARCH_IDX, encoding="utf-8"))

        def walk(o):
            if isinstance(o, dict):
                if o.get("name") and o.get("release"):
                    yield o
                for v in o.values():
                    yield from walk(v)
            elif isinstance(o, list):
                for v in o:
                    yield from walk(v)

        for r in walk(idx):
            nm = str(r.get("name")).split("\n")[0].strip()
            if re.match(r"^\d{4}-\d{2}", str(r.get("release") or "")):
                rel_map.setdefault(nm, r["release"][:10])
    except Exception:
        pass
    for a in alb.get("albums", []):
        titles = [s.get("title") for s in (a.get("songs") or [])]
        dates = sorted(d for d in (rel_map.get(t) for t in titles) if d)
        out.append({
            "key": a["name"],
            "value": (a.get("release") or "待补"),
            "earliest_track": dates[0] if dates else None,
            "latest_track": dates[-1] if dates else None,
            "tracks": len(titles),
            "source": "data/albums.json（release）+ data/site_search_index.json（逐曲 release）",
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="事实登记表生成器")
    ap.add_argument("--check", action="store_true", help="只读校验：与既有登记表比对差异")
    args = ap.parse_args()

    albums = album_dates()
    facts = CURATED + [{
        "id": "album_release", "label": "专辑发行年（逐张）",
        "value": "；".join(f'《{a["key"]}》{a["value"]}'
                          + (f'（首曲 {a["earliest_track"]}）' if a.get("earliest_track") else "")
                          for a in albums),
        "source": "data/albums.json + data/site_search_index.json（自动派生）",
        "checked": datetime.now().strftime("%Y-%m-%d"),
        # 已知错误写法：2026-09-10 一次报告/指令核对中出现的错位（把三张专辑相互错配）
        "wrong": ["《X自选集》2021", "《不说》2022", "《回望》2024",
                  "回望是 2024 年唯一发行"],
        "items": albums,
    }]

    payload = {
        "schema": 1,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": ("反复出错的事实字段登记表（与 calibers.json 并列）。生成文稿/报告/指令前"
                 "先跑 project_b/check_facts_preflight.py。每条含 value/source/checked/wrong。"),
        "facts": facts,
        "acoustic_review_20261220": {"status": "legacy_derived_not_current", "note": "含旧 YIN/旧口径字段的派生数据；声学现行口径只读 data/acoustic_usable_v1.json 与 acoustic-v1.html"},
    }
    if args.check and OUT_JSON.exists():
        old = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        old_map = {f["id"]: f.get("value") for f in old.get("facts", [])}
        new_map = {f["id"]: f.get("value") for f in facts}
        diff = [k for k in set(old_map) | set(new_map) if old_map.get(k) != new_map.get(k)]
        print(f"比对：{len(facts)} 条事实，{len(diff)} 条有变化")
        for k in diff:
            print(f"  - {k}: {str(old_map.get(k))[:60]} → {str(new_map.get(k))[:60]}")
        return 0

    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# 事实登记表（反复出错的事实字段 · 数字字典第二张）", "",
          f"> 生成：{payload['generated_at']}｜与 `data/calibers.json`（口径字典）并列",
          "> 用法：写文稿/报告/指令前跑 `python -X utf8 project_b/check_facts_preflight.py <文件…>`", ""]
    for f in facts:
        md += [f"## {f['label']}（`{f['id']}`）", "", f"- **正确值**：{f['value']}",
               f"- **出处**：{f['source']}", f"- **核实日期**：{f['checked']}"]
        if f.get("wrong"):
            md.append("- **已知错误写法**：" + "；".join(f["wrong"]))
        if f.get("items"):
            md += ["", "| 专辑 | release | 首曲发行 | 尾曲发行 | 曲数 |", "|---|---|---|---|---|"]
            for a in f["items"]:
                md.append(f"| {a['key']} | {a['value']} | {a.get('earliest_track') or '—'} | "
                          f"{a.get('latest_track') or '—'} | {a['tracks']} |")
        md.append("")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[OK] {OUT_JSON}｜{OUT_MD}｜事实 {len(facts)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
