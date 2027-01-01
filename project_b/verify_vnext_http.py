# -*- coding: utf-8 -*-
"""Serve the built worktree over real local HTTP and verify root / new museum / legacy full URLs / mobile+desktop.

Run after the sandbox rebuild (or a real deploy): python -X utf8 project_b/verify_vnext_http.py
Never pushes or modifies the site; HTTP is 127.0.0.1 on an ephemeral port.
"""
from __future__ import annotations
import argparse, functools, hashlib, http.server, io, json, re, socketserver, threading, time, urllib.request
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
if ROOT == Path(r"D:\wx409.github.io").resolve():
    raise SystemExit("Run HTTP verification in the clean worktree, not the original working repo.")
OUT = ROOT.parent / "http_verify"
SHOTS = ROOT.parent / "screenshots"
OUT.mkdir(parents=True, exist_ok=True); SHOTS.mkdir(parents=True, exist_ok=True)
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "VNext-Phase3-Verify/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def stitch(pw_page, path):
    from PIL import Image
    # hide fixed header during stitched capture to avoid repeated header bands
    pw_page.add_style_tag(content=".site-head,.root-head,.scroll-cue{visibility:hidden!important} html{scroll-behavior:auto!important}")
    meta = pw_page.evaluate("({h:innerHeight,total:document.documentElement.scrollHeight,dpr:devicePixelRatio})")
    vh, total, dpr = meta["h"], meta["total"], meta["dpr"]
    chunks, y = [], 0
    while y < total:
        pw_page.evaluate("(y)=>window.scrollTo({top:y,left:0,behavior:'instant'})", y); pw_page.wait_for_timeout(130)
        img = Image.open(io.BytesIO(pw_page.screenshot(full_page=False))).convert("RGB")
        ch = min(img.height, int(round(min(vh, total - y) * dpr)))
        chunks.append(img.crop((0, 0, img.width, ch))); y += vh
    out = Image.new("RGB", (chunks[0].width, sum(c.height for c in chunks))); yy = 0
    for c in chunks:
        out.paste(c, (0, yy)); yy += c.height
    out.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-screenshots", action="store_true")
    args = ap.parse_args()
    handler = functools.partial(Quiet, directory=str(ROOT))
    class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True
    httpd = Server(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print("serving", ROOT, "at", base)
    try:
        # ---------- raw HTTP status/body checks ----------
        routes = {"/": "低处的微光｜王晰人物资料馆", "/index.html": "低处的微光｜王晰人物资料馆", "/vnext/index.html": "低处的微光｜王晰人物资料馆",
                  "/vnext/works.html": "作品与声音", "/vnext/work-g007.html": "G007", "/vnext/career.html": "舞台与岁月", "/vnext/people.html": "众人眼中的王晰",
                  "/vnext/research.html": "研究室", "/vnext/search.html": "档案检索", "/vnext/old-url-map.html": "旧 URL", "/vnext/archive-index.html": "旧索引"}
        if (ROOT / "data/vnext/news_archive.json").is_file():
            routes["/vnext/news.html"] = "新闻与采访档案"
        news_enabled = "/vnext/news.html" in routes
        for path, needle in routes.items():
            st, hdr, body = get(base + path)
            txt = body.decode("utf-8", "replace")
            chk(f"HTTP 200 {path}", st == 200 and needle in txt and len(body) > 3000, f"{st} {len(body)}")
        if news_enabled:
            news_text = get(base + "/vnext/news.html")[2].decode("utf-8")
            chk("news canonical/static links without JS", 'rel="canonical" href="https://wx409.github.io/vnext/news.html"' in news_text and 'class="news-card"' in news_text and 'class="news-controls" id="news-controls" hidden' in news_text and "<video" not in news_text)
        # root is the new entry (not old)
        st, _, body = get(base + "/")
        root = body.decode("utf-8", "replace")
        chk("root is new VNext entry with canonical/JSON-LD/links", "VNEXT-ROOT-ENTRY:START" in root and 'rel="canonical" href="https://wx409.github.io/"' in root and "application/ld+json" in root and "vnext/index.html" in root and "archive-index.html" in root and "legacy-home.html" in root)
        chk("root uses no img/audio/video/iframe", not re.search(r"<(?:img|audio|video|iframe|picture)\b", root, re.I))
        chk("root no machine path/private token", not re.search(r"[A-Za-z]:\\|E:\\\\wx|D:\\\\wx|@跟随歌声探索中国", root))
        # legacy full pages and new files preserved
        legacy = ["/archive-index.html", "/legacy-home.html", "/works.html", "/live.html", "/history.html", "/research.html", "/community.html", "/songs.html",
                  "/songs-shows.html", "/live/setlists.html", "/live-reviews.html", "/stories.html", "/qa.html", "/press.html", "/dashboard/index.html",
                  "/map/index.html", "/stories/story-wuhan-20190615.html", "/stories/story-dalian-20190720.html", "/stories/story-guangzhou-20190804.html",
                  "/acoustic-v1.html", "/robots.txt", "/sitemap.xml", "/llms.txt", "/data/vnext_build_manifest.json"]
        sizes = {}
        for path in legacy:
            st, hdr, body = get(base + path)
            sizes[path] = len(body)
            chk(f"legacy/full URL HTTP 200 {path}", st == 200 and len(body) > 100, f"{st} {len(body)}")
        for path in ("/songs.html", "/songs-shows.html", "/live/setlists.html", "/live-reviews.html", "/stories.html", "/qa.html", "/archive-index.html"):
            chk(f"legacy full page not replaced by tiny redirect {path}", sizes[path] > 5000 and 'http-equiv="refresh"' not in get(base + path)[2].decode("utf-8", "replace")[:3000].lower(), sizes[path])
        # legacy stories feedback fixed
        for path, exp in [("/stories/story-wuhan-20190615.html", "观众文本反馈共 <b>2</b> 条"), ("/stories/story-dalian-20190720.html", "观众文本反馈共 <b>3</b> 条"), ("/stories/story-guangzhou-20190804.html", "观众文本反馈共 <b>1</b> 条")]:
            txt = get(base + path)[2].decode("utf-8", "replace")
            chk(f"stories feedback count {path} = {exp}", exp in txt and "公开视频与官方图文不计入独立观众评论" in txt, exp)
        # legacy community old-card cleanup and quarantine
        comm = get(base + "/community.html")[2].decode("utf-8", "replace")
        old_hits = {n: len(re.findall(r'href="(?:/)?' + re.escape(n) + r'"', comm)) for n in ("vocal.html", "voice.html", "stage.html", "skill.html", "acoustic-report.html")}
        chk("community.html has zero legacy acoustic card links", sum(old_hits.values()) == 0 and "acoustic-v1.html" in comm, old_hits)
        for n in ("voice.html", "stage.html", "skill.html", "vocal.html", "acoustic-report.html"):
            txt = get(base + "/" + n)[2].decode("utf-8", "replace")
            chk(f"legacy acoustic target quarantined {n}", "本页旧版声学数据已停止公开" in txt and "/acoustic-v1.html" in txt, len(txt))
        # sitemap/robots/llms
        sm = get(base + "/sitemap.xml")[2]
        try:
            ET.fromstring(sm); smok = True
        except Exception:
            smok = False
        smt = sm.decode("utf-8", "replace")
        locs = re.findall(r"<loc>(.*?)</loc>", smt)
        chk("sitemap valid + root + 9 vnext + legacy-home, no duplicates", smok and "https://wx409.github.io/" in locs and all(f"https://wx409.github.io/vnext/{n}" in locs for n in ["index.html", "works.html", "work-g007.html", "career.html", "people.html", "research.html", "search.html", "old-url-map.html", "archive-index.html"]) and "https://wx409.github.io/legacy-home.html" in locs and len(locs) == len(set(locs)), f"locs={len(locs)}")
        rb = get(base + "/robots.txt")[2].decode("utf-8", "replace")
        chk("robots allows /vnext and declares sitemap", "Allow: /vnext/" in rb and "Sitemap: https://wx409.github.io/sitemap.xml" in rb and "Disallow: /vnext/" not in rb)
        llms = get(base + "/llms.txt")[2].decode("utf-8", "replace")
        chk("llms has generated VNext section, no machine path", "<!-- VNEXT-LLMS:START -->" in llms and "https://wx409.github.io/vnext/career.html" in llms and "E:\\\\wx" not in llms and llms.count("<!-- VNEXT-LLMS:START -->") == 1)

        if news_enabled:
            chk("news sitemap/llms exactly once", locs.count("https://wx409.github.io/vnext/news.html") == 1 and llms.count("https://wx409.github.io/vnext/news.html") == 1)
            st_txt, _, text_sm = get(base + "/sitemap.txt")
            chk("news text sitemap exactly once", st_txt == 200 and text_sm.decode("utf-8").splitlines().count("https://wx409.github.io/vnext/news.html") == 1)
        # public product scan on built site root
        import sys
        sys.path.insert(0, str(ROOT / "project_b"))
        import vnext_public
        scan = vnext_public.scan_product(ROOT)
        chk("public product scan (root + vnext + manifest + sitemap/llms/robots) clean", scan["ok"], scan["problems"][:2])

        # ---------- browser: desktop + mobile via real HTTP ----------
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
            page = ctx.new_page(); errs = []; bad_resp = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
            page.on("response", lambda r: bad_resp.append((r.status, r.url)) if r.status >= 400 else None)
            page.goto(base + "/", wait_until="load"); page.wait_for_timeout(500)
            chk("browser desktop root title/canonical", page.title() == "低处的微光｜王晰人物资料馆" and page.locator('link[rel="canonical"]').get_attribute("href") == "https://wx409.github.io/")
            chk("browser desktop root links visible", page.locator('a[href="vnext/index.html"]').count() >= 1 and page.locator('a[href="archive-index.html"]').count() >= 1 and page.locator('a[href="legacy-home.html"]').count() >= 1)
            over = page.evaluate("({sw:document.documentElement.scrollWidth,iw:innerWidth})")
            chk("desktop root no horizontal overflow", over["sw"] <= over["iw"] + 1, over)
            if not args.no_screenshots:
                page.screenshot(path=str(SHOTS / "phase3-root-desktop-fold.png"), full_page=False)
                page.screenshot(path=str(SHOTS / "phase3-root-desktop-full.png"), full_page=True)
            # navigate root -> new museum
            page.locator('.hero-actions a[href="vnext/index.html"]').click(); page.wait_for_load_state("load"); page.wait_for_timeout(450)
            chk("root → new museum traversal", page.url.endswith("/vnext/index.html") and "重游往昔" in page.locator("#name-story").inner_text())
            if not args.no_screenshots:
                page.screenshot(path=str(SHOTS / "phase3-vnext-desktop-fold.png"), full_page=False)
            # new museum career & search
            page.goto(base + "/vnext/career.html", wait_until="load"); page.wait_for_timeout(550)
            chk("new museum career: 8 groups / 66 stops", page.locator("#tourGroups .tour-group").count() == 8 and page.locator("#tourGroups .tour-stop").count() == 66, f"{page.locator('#tourGroups .tour-group').count()}/{page.locator('#tourGroups .tour-stop').count()}")
            chk("new museum career: no #schedule / no CQ postponement narrative", page.locator("#schedule").count() == 0 and "延期，不是一场已演出的夜晚" not in page.locator("body").inner_text() and "2026-12-20" not in page.locator("#tourGroups").inner_text() and "让快乐闪耀" not in page.locator("body").inner_text())
            page.locator('[data-tour-filter="六巡"]').click(); page.wait_for_timeout(220)
            chk("new museum career filter 六巡 = 2 ongoing", page.locator("#tourGroups .tour-stop").count() == 2 and "进行中" in page.locator("#tourGroups").inner_text())
            page.locator('[data-tour-filter="all"]').click(); page.wait_for_timeout(200)
            if not args.no_screenshots:
                page.evaluate("()=>{document.documentElement.style.scrollBehavior='auto'; const el=document.getElementById('tours'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 70);}"); page.wait_for_timeout(250)
                page.screenshot(path=str(SHOTS / "phase3-vnext-career-tours.png"), full_page=False)
            page.goto(base + "/vnext/search.html", wait_until="load"); page.wait_for_timeout(500)
            st = page.locator("#searchStatus").inner_text()
            chk("new museum search full index (>800)", "共收录" in st and any(int(n) > 800 for n in re.findall(r"\d+", st)), st)
            page.fill("#searchInput", "重庆"); page.wait_for_timeout(220)
            chk("new museum search no VNext schedule item", page.locator('#searchResults a[href*="career.html#schedule"]').count() == 0)
            page.fill("#searchInput", "微光之名"); page.wait_for_timeout(220)
            chk("new museum search finds work", "微光之名" in page.locator("#searchResults").inner_text() and "找到" in page.locator("#searchStatus").inner_text())
            if news_enabled:
                page.locator('a[href="news.html"]').first.click(); page.wait_for_load_state("load")
                cards = page.locator(".news-card")
                visible_news = page.locator(".news-card:visible")
                clear = page.locator('#news-controls button[type="reset"]')
                n_news = cards.count()
                chk("desktop news static cards and initial filter state", page.url.endswith("/vnext/news.html") and n_news > 0 and visible_news.count() == n_news and clear.is_disabled() and page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), n_news)
                first_title = cards.first.locator("h3 a").inner_text().removesuffix(" ↗")
                page.locator("#news-query").fill(first_title)
                chk("desktop news keyword filter", visible_news.count() >= 1 and visible_news.count() <= n_news)
                year_value = cards.first.get_attribute("data-year")
                page.locator("#news-year").select_option(year_value)
                chk("desktop news keyword/year AND", visible_news.count() >= 1 and all(r.get_attribute("data-year")==year_value for r in visible_news.all()))
                page.locator("#news-query").fill("__no_news_match_98731__")
                chk("desktop news zero results", visible_news.count() == 0 and page.locator("#news-empty").is_visible())
                clear.click()
                page.wait_for_function('document.querySelector(\"#news-controls button[type=reset]\").disabled')
                chk("desktop news reset", visible_news.count() == n_news and clear.is_disabled())
                nj = browser.new_context(java_script_enabled=False)
                np = nj.new_page()
                np.goto(base + "/vnext/news.html", wait_until="load")
                chk("news no-JS fallback retains all source links", np.locator(".news-card:visible").count() == n_news and np.locator(".news-card h3 a").count() == n_news and not np.locator("#news-controls").is_visible())
                nj.close()
            # G007 constraints in new museum
            page.goto(base + "/vnext/work-g007.html", wait_until="load"); page.wait_for_timeout(400)
            gbody = page.locator("body").inner_text()
            chk("new museum G007 constraints intact", all(x in gbody for x in ["L1 选题参考", "独立复听 0", "播放待核", "版本待核", "场次待核", "不提供时间码"]) and page.locator("audio,video,iframe,img").count() == 0)
            # legacy stories via actual HTTP and new→old link
            page.goto(base + "/stories/story-wuhan-20190615.html", wait_until="load"); page.wait_for_timeout(300)
            chk("legacy story page HTTP renders fixed feedback", "观众文本反馈共 2 条" in page.locator("body").inner_text() and page.locator('a[href="../stories.html"]').count() >= 1)
            non_favicon = [x for x in bad_resp if not x[1].endswith("/favicon.ico")]
            chk("desktop browser no console/page errors or broken resources (ignoring browser default favicon.ico)", not errs and not non_favicon, f"errs={errs[:2]} bad={non_favicon[:3]} favicon={len(bad_resp)-len(non_favicon)}")

            # mobile
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="zh-CN")
            m = mctx.new_page(); merrs = []; mbad = []
            m.on("pageerror", lambda e: merrs.append(str(e)))
            m.on("console", lambda x: merrs.append(x.text) if x.type == "error" and "Failed to load resource" not in x.text else None)
            m.on("response", lambda r: mbad.append((r.status, r.url)) if r.status >= 400 else None)
            m.goto(base + "/", wait_until="load"); m.wait_for_timeout(500)
            mv = m.evaluate("({sw:document.documentElement.scrollWidth,iw:innerWidth})")
            chk("mobile root no horizontal overflow", mv["sw"] <= mv["iw"] + 1, mv)
            chk("mobile root has visible links to new museum & archive", m.locator('a[href="vnext/index.html"]').first.is_visible() and m.locator('a[href="archive-index.html"]').first.is_visible())
            if not args.no_screenshots:
                m.screenshot(path=str(SHOTS / "phase3-root-mobile-fold.png"), full_page=False)
                stitch(m, SHOTS / "phase3-root-mobile-full.png")
            m.goto(base + "/vnext/career.html", wait_until="load"); m.wait_for_timeout(550)
            chk("mobile new museum career 8 groups / 66 stops", m.locator("#tourGroups .tour-group").count() == 8 and m.locator("#tourGroups .tour-stop").count() == 66)
            mv2 = m.evaluate("({sw:document.documentElement.scrollWidth,iw:innerWidth})")
            chk("mobile career no horizontal overflow", mv2["sw"] <= mv2["iw"] + 1, mv2)
            m.screenshot(path=str(SHOTS / "phase3-vnext-career-mobile-fold.png"), full_page=False)
            m.goto(base + "/vnext/search.html", wait_until="load"); m.wait_for_timeout(450)
            m.fill("#searchInput", "苏州"); m.wait_for_timeout(200)
            # no fake Suzhou in real data; expect empty or generic status, not error
            chk("mobile search responsive/no overflow", m.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
            if news_enabled:
                m.goto(base + "/vnext/news.html", wait_until="load")
                chk("mobile news 390px responsive", m.evaluate("document.documentElement.scrollWidth<=innerWidth+1") and m.locator("#news-controls").is_visible() and m.locator(".news-card:visible").count() > 0)
                tag = m.locator('#news-controls input[type="checkbox"]').first
                tag_value = tag.get_attribute("value")
                tag.check()
                chk("mobile news tag filter", m.locator(".news-card:visible").count() > 0 and all(tag_value in card.locator(".news-tags li").all_text_contents() for card in m.locator(".news-card:visible").all()))
            mnon = [x for x in mbad if not x[1].endswith("/favicon.ico")]
            chk("mobile browser no console/page errors or broken resources (ignoring browser default favicon.ico)", not merrs and not mnon, f"errs={merrs[:2]} bad={mnon[:3]}")
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    ok = all(c["ok"] for c in CHECKS)
    report = {"ok": ok, "base_url": base, "served_root": str(ROOT), "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS, "legacy_sizes": sizes}
    (OUT / "http_verify_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 70); print("HTTP verify:", report["summary"], "overall=" + ("PASS" if ok else "FAIL")); print("=" * 70)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
