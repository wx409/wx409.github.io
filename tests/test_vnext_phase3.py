# -*- coding: utf-8 -*-
"""Phase-3 VNext production builder regression tests (run from the clean worktree root).

Covers:
  A. historical baseline regression (commit 9d831417c, separate output dir)
  B. current production build idempotence + non-empty outputs + public scan
  C. simulated new performance (fixture overlay + copied authoritative workbooks): counts, catalog/search,
     setlists/exhibition, root/page text all update dynamically
  D. failure safety: bad fixture keeps previous valid artifacts untouched and writes an explicit error file
  E. public-output scan across generated files (handled by audit_vnext_public.py on the built site root)
"""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHASE = ROOT.parent
OUT_BASE = PHASE / "test_outputs"
TOUR_XLSX = Path(os.environ.get("WX409_TOUR_XLSX", r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"))
ACT_XLSX = Path(os.environ.get("WX409_ACTIVITY_XLSX", r"E:\wx\index_records\王晰演出活动.xlsx"))
BUILDER = ROOT / "project_b" / "build_vnext.py"
BASE_COMMIT = "9d831417cbeed0598269634c45472724bc817bec"
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_hash(d: Path) -> dict:
    return {p.relative_to(d).as_posix(): sha_file(p) for p in sorted(d.rglob("*")) if p.is_file()}


def run_builder(*args):
    env = dict(os.environ); env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run([sys.executable, "-X", "utf8", str(BUILDER), *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)


def load_manifest(out: Path):
    return json.loads((out / "data" / "vnext_build_manifest.json").read_text("utf-8"))


def main():
    if OUT_BASE.exists():
        shutil.rmtree(OUT_BASE)
    OUT_BASE.mkdir(parents=True)

    # ---------- A. baseline regression ----------
    base_out = OUT_BASE / "baseline_9d8"
    r = run_builder("--mode", "baseline", "--commit", BASE_COMMIT, "--output-root", str(base_out))
    chk("A baseline builder exit 0", r.returncode == 0, r.stderr[-300:])
    m = load_manifest(base_out)
    chk("A baseline counts 66/59/5/2/22", m["counts"] == {"shows_all": 66, "tour": 59, "signing": 5, "other": 2, "cities": 22, "songs": 707, "timeline": 59}, m["counts"])
    chk("A baseline status 五巡已收官 · 六巡进行中", m["status"] == "五巡已收官 · 六巡进行中", m["status"])
    chk("A baseline tour split", m["tour_split"] == {"一巡": 17, "二巡": 11, "三巡": 12, "四巡": 9, "五巡": 8, "六巡": 2, "签唱会": 5, "其他": 2}, m["tour_split"])
    chk("A baseline 9 vnext pages + root", len(list((base_out / "vnext").glob("*.html"))) == 9 and (base_out / "index.html").exists())
    chk("A baseline root has dynamic summary", "59 场" in (base_out / "index.html").read_text("utf-8") and "五巡已收官 · 六巡进行中" in (base_out / "index.html").read_text("utf-8"))
    chk("A baseline no #schedule in career", 'id="schedule"' not in (base_out / "vnext" / "career.html").read_text("utf-8") and "延期，不是一场已演出的夜晚" not in (base_out / "vnext" / "career.html").read_text("utf-8"))

    # ---------- B. production current: idempotence + scan ----------
    prod_out = OUT_BASE / "prod_current"
    r1 = run_builder("--output-root", str(prod_out))
    chk("B production builder exit 0", r1.returncode == 0, r1.stderr[-300:])
    h1 = tree_hash(prod_out)
    r2 = run_builder("--output-root", str(prod_out))
    h2 = tree_hash(prod_out)
    chk("B production builder idempotent (byte-identical on rerun)", r2.returncode == 0 and h1 == h2, f"files={len(h1)}")
    chk("B production non-empty outputs (23 files incl. 4 topic pages + search data)", len(h1) == 23 and all((prod_out / k).stat().st_size > 0 for k in h1), len(h1))
    m = load_manifest(prod_out)
    chk("B production counts match current public data", m["counts"]["shows_all"] == 66 and m["counts"]["tour"] == 59 and m["counts"]["cities"] == 22, m["counts"])
    sys.path.insert(0, str(ROOT / "project_b"))
    import vnext_public
    scan = vnext_public.scan_product(prod_out)
    chk("B temp output public scan clean (no machine path/private handle/embed)", scan["ok"] and scan["files_scanned"] >= 15, f"scanned={scan['files_scanned']} problems={scan['problems'][:2]}")

    # ---------- C. simulated new performance ----------
    fix = OUT_BASE / "fixture_new_show"
    fix_data = fix / "data"
    (fix_data / "vnext").mkdir(parents=True)
    shutil.copy2(ROOT / "data" / "vnext" / "public_relations.json", fix_data / "vnext" / "public_relations.json")
    sl = json.loads((ROOT / "data" / "setlists.json").read_text("utf-8"))
    new_date, new_city = "2026-10-17", "苏州"
    new_songs = [
        {"order": 1, "title": "让她降落", "note": "模拟新实演·开场"},
        {"order": 2, "title": "眼泪成诗", "note": "模拟新实演·测试曲目"},
        {"order": 3, "title": "我的太阳", "note": "模拟新实演·末首"},
    ]
    sl["setlists"][new_date] = {"city": new_city, "tour": "六巡", "theme": "回", "venue": "苏州文化艺术中心", "songs": new_songs}
    sl["show_count"] = len(sl["setlists"])
    sl["generated_at"] = "2026-10-19 09:00"
    (fix_data / "setlists.json").write_text(json.dumps(sl, ensure_ascii=False, indent=1), encoding="utf-8")
    # calibers updated in fixture (as build_calibers would in the real chain)
    cal = json.loads((ROOT / "data" / "calibers.json").read_text("utf-8"))
    for c in cal.get("calibers", []):
        if c.get("id") == "shows_tour": c["value"] = 60
        if c.get("id") == "setlist_shows": c["value"] = 67
        if c.get("id") == "cities": c["value"] = 23
    (fix_data / "calibers.json").write_text(json.dumps(cal, ensure_ascii=False, indent=1), encoding="utf-8")
    # cities overlay adds Suzhou
    cities = json.loads((ROOT / "data" / "cities.json").read_text("utf-8"))
    cities["cities"][new_city] = {"coord": [31.30, 120.58], "shows": [{"date": new_date, "scene": new_city, "note": "模拟新实演", "tour": "六巡", "theme": "回", "venue": "苏州文化艺术中心", "cancelled": False}]}
    cities["show_count"] = 67; cities["city_count"] = 23
    (fix_data / "cities.json").write_text(json.dumps(cities, ensure_ascii=False, indent=1), encoding="utf-8")
    # live_repos overlay: new show has one verified text post (no video/official inflation); keep root file for others
    repos_doc = json.loads((ROOT / "data" / "live_repos.json").read_text("utf-8"))
    repos_doc["repos"][new_date] = [{"title": "苏州首演 repo（测试夹具，非真实数据）", "platform": "豆瓣", "url": "https://www.douban.com/group/topic/000000000/", "level": "verified"}]
    (fix_data / "live_repos.json").write_text(json.dumps(repos_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    # copied authoritative xlsx with the simulated row appended to the tour long table (source E file untouched)
    from openpyxl import load_workbook
    tour_copy = fix / "tour_long_test_copy.xlsx"
    wb = load_workbook(TOUR_XLSX)
    ws = wb["合并长表"]
    for i, s in enumerate(new_songs, 1):
        ws.append(["六巡·王晰回个人巡回音乐会（测试夹具）", new_date, new_city, i, s["title"], "模拟新实演", s["title"], "六巡", ""])
    wb.save(tour_copy); wb.close()
    act_copy = fix / "activity_test_copy.xlsx"
    shutil.copy2(ACT_XLSX, act_copy)

    fix_out = OUT_BASE / "fixture_built"
    r = run_builder("--mode", "production", "--fixture-dir", str(fix), "--output-root", str(fix_out), "--tour-xlsx", str(tour_copy), "--activity-xlsx", str(act_copy))
    chk("C fixture builder exit 0", r.returncode == 0, r.stderr[-300:])
    m = load_manifest(fix_out)
    chk("C counts update 67/60/5/2, cities 23", m["counts"]["shows_all"] == 67 and m["counts"]["tour"] == 60 and m["counts"]["signing"] == 5 and m["counts"]["other"] == 2 and m["counts"]["cities"] == 23, m["counts"])
    chk("C six-tour split 3 and status still ongoing", m["tour_split"]["六巡"] == 3 and m["status"] == "五巡已收官 · 六巡进行中", f"{m['tour_split']} / {m['status']}")
    root_txt = (fix_out / "index.html").read_text("utf-8")
    career_txt = (fix_out / "vnext" / "career.html").read_text("utf-8")
    oldurl_txt = (fix_out / "vnext" / "old-url-map.html").read_text("utf-8")
    chk("C root page text updates (67/60/23/new date)", all(s in root_txt for s in ["67 场", "60 场", "23 城", new_date]))
    chk("C career page text updates (67/60/23)", all(s in career_txt for s in ["67 场", "60 场", "23 城"]), career_txt[career_txt.find("口径严格分开"):career_txt.find("口径严格分开") + 150])
    chk("C old-url-map search summary updates (67 场歌单)", "67 场歌单" in oldurl_txt)
    h_fix = tree_hash(fix_out)
    r_again = run_builder("--mode", "production", "--fixture-dir", str(fix), "--output-root", str(fix_out), "--tour-xlsx", str(tour_copy), "--activity-xlsx", str(act_copy))
    chk("C fixture build idempotent", r_again.returncode == 0 and tree_hash(fix_out) == h_fix)

    # browser check of the fixture output: JS exhibition/search reflect new show
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="msedge", headless=True)
            pg = b.new_context(viewport={"width": 1280, "height": 850}, locale="zh-CN").new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto((fix_out / "vnext" / "career.html").as_uri(), wait_until="load"); pg.wait_for_timeout(500)
            six = pg.locator("#tour-六巡 .tour-stop").count()
            body = pg.locator("#tourGroups").inner_text()
            pg.locator("#tour-六巡 details").last.locator("summary").click(); pg.wait_for_timeout(120)
            last_songs = pg.locator('#tour-六巡 .tour-stop').last.inner_text()
            pg.goto((fix_out / "vnext" / "search.html").as_uri(), wait_until="load"); pg.wait_for_timeout(450)
            pg.fill("#searchInput", "苏州"); pg.wait_for_timeout(250)
            res1 = pg.locator("#searchResults").inner_text()
            pg.fill("#searchInput", "眼泪成诗"); pg.wait_for_timeout(250)
            res2 = pg.locator("#searchResults .result-item").count()
            b.close()
        chk("C browser career: 六巡 3 stops incl new 苏州 show with setlist", six == 3 and "2026-10-17" in body and new_city in body and "眼泪成诗" in last_songs, f"six={six} songs={last_songs[:80]}")
        chk("C browser search: 苏州 / 眼泪成诗 hit new show", new_date in res1 and new_city in res1 and res2 >= 1, f"res2={res2}")
        chk("C browser no page errors", not errs, errs[:2])
    except Exception as e:
        chk("C browser fixture check", False, f"{type(e).__name__}: {e}")

    # ---------- D. failure safety: previous valid output preserved, explicit error, non-empty check ----------
    before = tree_hash(fix_out)
    # D1: bad xlsx copy (missing simulated row) -> authoritative validation must fail
    bad_tour = fix / "tour_long_missing_row.xlsx"
    shutil.copy2(TOUR_XLSX, bad_tour)
    r = run_builder("--mode", "production", "--fixture-dir", str(fix), "--output-root", str(fix_out), "--tour-xlsx", str(bad_tour), "--activity-xlsx", str(act_copy))
    after = tree_hash(fix_out)
    # error file is added under temp/; product files must be byte-identical
    product_before = {k: v for k, v in before.items() if not k.startswith("temp/")}
    product_after = {k: v for k, v in after.items() if not k.startswith("temp/")}
    err_json = fix_out / "temp" / "vnext_build_error.json"
    chk("D1 bad authoritative table → non-zero exit", r.returncode != 0, r.returncode)
    chk("D1 previous valid product untouched", product_before == product_after, f"{len(product_before)} files")
    chk("D1 explicit error file written", err_json.exists() and "authoritative tour table" in err_json.read_text("utf-8"), err_json.read_text("utf-8")[:160] if err_json.exists() else "missing")
    # D2: empty setlists -> non-empty validation fails, previous still intact
    empty_fix = OUT_BASE / "fixture_empty"
    (empty_fix / "data" / "vnext").mkdir(parents=True)
    shutil.copy2(ROOT / "data" / "vnext" / "public_relations.json", empty_fix / "data" / "vnext" / "public_relations.json")
    (empty_fix / "data" / "setlists.json").write_text(json.dumps({"generated_at": "2026-10-19 09:00", "show_count": 0, "setlists": {}}, ensure_ascii=False), encoding="utf-8")
    r = run_builder("--mode", "production", "--fixture-dir", str(empty_fix), "--output-root", str(fix_out), "--tour-xlsx", str(tour_copy), "--activity-xlsx", str(act_copy))
    chk("D2 empty setlists → non-zero exit + previous untouched", r.returncode != 0 and {k: v for k, v in tree_hash(fix_out).items() if not k.startswith("temp/")} == product_before, r.returncode)

    ok = all(c["ok"] for c in CHECKS)
    report = {"ok": ok, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}
    (OUT_BASE / "test_vnext_phase3_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 70); print("phase3 builder tests:", report["summary"], "overall=" + ("PASS" if ok else "FAIL")); print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
