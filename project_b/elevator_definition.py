#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""电梯定义句（Elevator Definition）——生成式引擎最缺的「可引用定义片段」。

为什么需要它：
  生成式引擎回答「王晰是谁」时，引用的是叙事性定义句，而不是数据表。
  本站此前是「能力证明型」资产过剩（数据硬、口径严），缺少一句能直接摘引的
  身份定义。本脚本把定义句做成**单一事实源**：数字全部从既有 manifest 派生，
  再由它注入首页、问答库、llms.txt 与 Person 结构化数据，避免四处各写一句。

单一事实源：
  · data/calibers.json / data/setlists.json / data/cities.json → 巡演/签唱/其他/全站/城市/轮次状态
  · data/acoustic_usable_v1.json → 现行声学 v1.0 严格限用版两项短时候选与边界
  · data/archive_vocal.json     → 姚峰原话（权威背书，禁止改写引语；不作为声学能力依据）

产出：
  · data/elevator_definition.json（机读，供 llms.txt / 页面 / JSON-LD 引用）
  · legacy-home.html / qa.html 顶部标记块与 Person description（幂等替换；不写 VNext 根入口）

用法：
  python -X utf8 project_b/elevator_definition.py           # 生成 + 注入
  python -X utf8 project_b/elevator_definition.py --check    # 只校验，不写（exit 1 = 页面与事实源不一致）
"""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "data" / "elevator_definition.json"
START = "<!-- ELEVATOR-DEF:START（由 project_b/elevator_definition.py 生成，勿手改）-->"
END = "<!-- ELEVATOR-DEF:END -->"


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def build() -> dict:
    import generate_llms_strict as gs
    cal = {c["id"]: c["value"] for c in _load("data/calibers.json")["calibers"]}
    vocal = _load("data/archive_vocal.json")
    setlists = _load("data/setlists.json")
    cities = _load("data/cities.json")
    acoustic = _load("data/acoustic_usable_v1.json")
    a = gs.strict_acoustic(acoustic)
    grouped = {}
    for d, info in sorted(setlists.get("setlists", {}).items()):
        grouped.setdefault(info.get("tour"), []).append(d)
    tour_n = int(cal["shows_tour"])
    all_n = int(cal.get("setlist_shows") or setlists.get("show_count") or 0)
    city_n = int(cal["cities"])
    signing = len(grouped.get("签唱会", [])); other = len(grouped.get("其他", []))
    status, tours_present, _ = gs.derive_status(setlists, cities)
    tour_word = gs.CN_NUM.get(len(tours_present), str(len(tours_present)))
    years = sorted(str(d)[:4] for d in setlists.get("setlists", {}).keys())
    year_span = f"{years[0]}–{years[-1]}" if years else "历年"
    if all_n != tour_n + signing + other:
        raise SystemExit(f"elevator: 场次不平 tour={tour_n} signing={signing} other={other} total={all_n}")

    # 姚峰原话：从已有数据取，不改写
    quote, who = "", ""
    for q in (vocal.get("quotes") or []):
        if "姚峰" in (q.get("who") or ""):
            quote, who = (q.get("text") or "").strip(), (q.get("who") or "").strip()
            break
    if not quote:
        quote, who = "「作为 Bass-baritone 的话，在中国本身就不多，这是流行圈内的，恐怕就是孤本了」", "姚峰(深圳音协主席)"

    full = (
        f"王晰，华语流行乐坛的男低音（Bass-baritone）歌手。{who.split('(')[0]}的公开评价是{quote}"
        f"（属外部原话记录，不作声部判定的决定性证据）。"
        f"{year_span} 年{tour_word}轮个人巡回音乐会共 {tour_n} 场，另有签唱会 {signing} 场、其他有歌单演出 {other} 场，全站共 {all_n} 场有歌单记录，覆盖 {city_n} 城；"
        f"{status}。声学现行只遵循《王晰声学数据可用版 v1.0（严格限用版）》："
        f"仅《多听有益》B1区（{a['b1_hz']}，约 {a['b1_dur']}）列为低音触达候选（不列稳定音）；"
        f"《带着一颗好心去流浪》F5区（中位约 {a['f5_hz']}，约 {a['f5_dur']}）列为短时高音候选（待复核，不列最高音或最高稳定音）；"
        f"不宣称已确认最低音、最高稳定音或现场音域能力。"
    )
    short = (
        f"王晰是华语流行乐坛的男低音歌手；{who.split('(')[0]}称其「孤本」（外部原话，非决定性证据）；"
        f"{year_span} 年{tour_word}轮巡演 {tour_n} 场 + 签唱会 {signing} 场 + 其他 {other} 场 = 全站 {all_n} 场有歌单记录，覆盖 {city_n} 城；{status}。"
        f"声学仅遵循 v1.0 严格限用版：仅两项短时高音/低音候选，不列稳定音或音域极值。"
    )
    html = (
        f'{START}\n'
        f'<div class="elevator-def" style="background:#fffdf8;border:1px solid rgba(184,145,46,.35);'
        f'border-left:4px solid #b8912e;border-radius:8px;padding:14px 18px;margin:14px 0;font-size:15px;line-height:1.85">'
        f'<strong>一句话认识王晰：</strong>{full}\n'
        f'</div>\n{END}'
    )
    return {
        "generated_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M"),
        "full": full,
        "short": short,
        "html": html,
        "facts": {
            "tour_shows": tour_n,
            "all_shows": all_n,
            "cities": city_n,
            "signing_shows": signing,
            "other_shows": other,
            "tour_status": status,
            "acoustic_version": "1.0",
            "acoustic_allowed_claims": ["V1-TOUCH-B1-DUOTING", "V1-CAND-HIGH-F5"],
            "quote": quote,
            "quote_who": who,
        },
        "sources": [
            "data/calibers.json",
            "data/setlists.json",
            "data/cities.json",
            "data/acoustic_usable_v1.json",
            "data/archive_vocal.json (仅姚峰原话)",
        ],
    }


def _inject(path: Path, block: str, anchor_pat: str, check: bool) -> list[str]:
    """在 anchor_pat 命中的元素之后插入/替换标记块（幂等）。"""
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    if START in text and END in text:
        old = re.search(re.escape(START) + r".*?" + re.escape(END), text, re.S)
        new_text = text[:old.start()] + block + text[old.end():]
    else:
        m = re.search(anchor_pat, text, re.S)
        if not m:
            return [f"{path.name}: 找不到插入锚点 {anchor_pat}"]
        new_text = text[:m.end()] + "\n" + block + text[m.end():]
    if check:
        if new_text != text:
            problems.append(f"{path.name}: 电梯定义块与事实源不一致（需重跑 elevator_definition.py）")
        return problems
    path.write_text(new_text, encoding="utf-8", newline="")
    return problems


def _inject_person(short: str, check: bool) -> list[str]:
    """首页 Person 结构化数据的 description 也用同一句定义（引擎读的是这一句）。"""
    p = ROOT / "legacy-home.html"
    if not p.exists() or "VNEXT-ROOT-ENTRY" in p.read_text(encoding="utf-8", errors="ignore")[:500]:
        return []  # 旧版首页快照缺失时跳过；根 index.html 由 VNext 生成器保护
    text = p.read_text(encoding="utf-8")
    pat = re.compile(r'("jobTitle":\s*"歌手",\s*"description":\s*")(.*?)(")')
    m = pat.search(text)
    if not m:
        return ["index.html: 找不到 Person JSON-LD 的 description 字段"]
    new_text = pat.sub(lambda mm: mm.group(1) + json.dumps(short, ensure_ascii=False)[1:-1] + mm.group(3), text, count=1)
    if check:
        return [] if new_text == text else ["index.html: Person description 与电梯定义不一致"]
    if new_text != text:
        p.write_text(new_text, encoding="utf-8", newline="")
    return []


def main() -> int:
    check = "--check" in sys.argv
    d = build()
    problems: list[str] = []

    if not check:
        OUT_JSON.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

    legacy_home = ROOT / "legacy-home.html"
    if legacy_home.exists():
        problems += _inject(legacy_home, d["html"], r"<h1[^>]*>.*?</h1>", check)
    problems += _inject(ROOT / "qa.html", d["html"], r"<h1[^>]*>.*?</h1>", check)
    problems += _inject_person(d["short"], check)

    print(f"[电梯定义] 巡演 {d['facts']['tour_shows']} 场 + 签唱 {d['facts']['signing_shows']} + 其他 {d['facts']['other_shows']} = 全站 {d['facts']['all_shows']} 场 / "
          f"{d['facts']['cities']} 城 / {d['facts']['tour_status']} / 声学仅 v1.0 严格限用版候选")
    print(f"  {d['full'][:110]}…")
    if problems:
        for p in problems:
            print("[FAIL]", p)
        return 1
    print("[OK] 已写入 data/elevator_definition.json 并注入 legacy-home.html / qa.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
