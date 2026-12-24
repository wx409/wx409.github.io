# -*- coding: utf-8 -*-
"""Career milestone ordering regression: 金钟奖 (2011, year precision) before 青歌赛 (2013)."""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def main():
    pr = json.loads((ROOT / "data/vnext/public_relations.json").read_text("utf-8"))
    tl = json.loads((ROOT / "data/timeline.json").read_text("utf-8"))
    node = next((n for n in pr["nodes"] if n["id"] == "milestone:jinzhong"), None)
    rel = next((r for r in pr["relations"] if r["id"] == "person:jinzhong"), None)
    src = next((s for s in pr["sources"] if s["id"] == "time-jinzhong"), None)
    chk("milestone:jinzhong node exists", bool(node) and node.get("title") == "金钟奖" and node.get("date") == "2011" and node.get("date_precision") == "year", node)
    chk("jinzhong summary comes from timeline award record (year precision, no extrapolation)", bool(node) and node.get("public_summary") == "王晰获第八届中国音乐金钟奖流行音乐大赛男子组金奖。" and node.get("award_ceremony_date") == "2011-09-10" and node.get("evidence_level") == "award_report", node.get("public_summary") if node else "")
    chk("jinzhong source pointer /3 matches timeline award entry", bool(src) and src.get("pointer") == "/3" and tl[3]["date"] == "2011" and tl[3]["type"] == "award" and "金钟奖" in tl[3]["title"] and "金奖" in tl[3]["title"], src)
    chk("person:jinzhong relation links person to milestone with same source", bool(rel) and rel.get("from") == "person:wangxi" and rel.get("to") == "milestone:jinzhong" and rel.get("type") == "has_milestone" and rel.get("source_ids") == node.get("source_ids") == ["time-jinzhong", "award11", "both-awards"])
    tpl = (ROOT / "project_b/vnext_templates/career.html").read_text("utf-8")
    chk("career template fallback has 金钟奖 before 青歌赛", tpl.find("<h3>金钟奖</h3>") != -1 and tpl.find("<h3>青歌赛</h3>") != -1 and tpl.find("<h3>金钟奖</h3>") < tpl.find("<h3>青歌赛</h3>"), "")
    # avoid adding the commentary sentence the user asked not to write
    for relpath in ["project_b/vnext_templates/career.html", "vnext/career.html", "data/vnext/public_relations.json"]:
        txt = (ROOT / relpath).read_text("utf-8")
        chk(f"no added commentary sentence in {relpath}", "最重要的转折点" not in txt and "职业生涯最重要" not in txt)
    # browser runtime ordering (milestones rendered from PR nodes by vnext.js)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="msedge", headless=True)
            pg = b.new_page(viewport={"width": 1280, "height": 900})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto((ROOT / "vnext" / "career.html").as_uri(), wait_until="load"); pg.wait_for_timeout(500)
            items = pg.locator("#milestoneList .tl-item").all_inner_texts()
            titles = pg.locator("#milestoneList .tl-item h3").all_inner_texts()
            dates = pg.locator("#milestoneList .tl-date").all_inner_texts()
            b.close()
        chk("browser renders 金钟奖 immediately before 青歌赛", "金钟奖" in titles and "青歌赛" in titles and titles.index("金钟奖") + 1 == titles.index("青歌赛"), f"titles={titles}")
        chk("browser shows 2011 year for 金钟奖 and 2013 for 青歌赛, no month/day extrapolation", any(d.startswith("2011") and "年" in d for d in dates) and any(d.startswith("2013") and "年" in d for d in dates), f"dates={dates}")
        chk("browser no page errors", not errs, errs[:2])
    except Exception as e:
        chk("browser milestone runtime check", False, f"{type(e).__name__}: {e}")
    ok = all(c["ok"] for c in CHECKS)
    outdir = ROOT.parent / "release_checks"; outdir.mkdir(exist_ok=True)
    (outdir / "test_career_milestones_report.json").write_text(json.dumps({"ok": ok, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 68); print("career milestones:", f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "overall=" + ("PASS" if ok else "FAIL")); print("=" * 68)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
