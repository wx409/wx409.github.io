# -*- coding: utf-8 -*-
"""Audit the published VNext product in a built site root.

Checks:
  - public-path / private-handle / embed scan via vnext_public.scan_product
  - root index is the generated new museum entry, canonical + JSON-LD valid
  - /vnext pages exist, have self canonicals + JSON-LD, internal links resolve, no img/audio/video/iframe
  - sitemap includes root + all vnext canonicals without duplicates; robots allows /vnext; llms has generated section
  - old full-feature pages remain at root; manifest counts agree with the built JS payload
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import vnext_public  # noqa: E402
import sitemap_policy  # noqa: E402
import vnext_topics  # noqa: E402
import vnext_news  # noqa: E402

PAGES = ["index.html", "works.html", "work-g007.html", "career.html", "people.html", "research.html", "search.html", "old-url-map.html", "archive-index.html"]
LEGACY_FULL = ["works.html", "live.html", "history.html", "research.html", "community.html", "songs.html", "songs-shows.html", "live/setlists.html", "live-reviews.html", "stories.html", "qa.html", "press.html", "archive-index.html", "dashboard/index.html", "map/index.html"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    problems = []
    locs = []
    def bad(msg):
        problems.append(msg)

    scan = vnext_public.scan_product(root)
    for p in scan["problems"]:
        bad(f"public scan: {p['path']}: {p['problem']}")

    # root entry
    idx_p = root / "index.html"
    if not idx_p.exists():
        bad("missing root index.html")
        idx = ""
    else:
        idx = idx_p.read_text("utf-8", errors="ignore")
        if "VNEXT-ROOT-ENTRY:START" not in idx or "VNEXT-ROOT-ENTRY:END" not in idx:
            bad("root index.html is not the generated VNext entry (old generator may have overwritten it)")
        if 'rel="canonical" href="https://wx409.github.io/"' not in idx:
            bad("root canonical missing or not https://wx409.github.io/")
        for need in ("vnext/index.html", "archive-index.html"):
            if need not in idx:
                bad(f"root entry missing link to {need}")
        if (root / "legacy-home.html").exists() and "legacy-home.html" not in idx:
            bad("root entry missing link to legacy-home.html")
        if "{{" in idx and re.search(r"\{\{[A-Z0-9_]+\}\}", idx):
            bad("unreplaced template tokens in root index")

    # vnext pages
    for name in PAGES:
        p = root / "vnext" / name
        if not p.exists():
            bad(f"missing vnext/{name}")
            continue
        t = p.read_text("utf-8", errors="ignore")
        if len(t) < 3000:
            bad(f"vnext/{name} unexpectedly small ({len(t)} bytes)")
        if re.search(r"\{\{[A-Z0-9_]+\}\}", t):
            bad(f"unreplaced template tokens in vnext/{name}")
        canon = f"https://wx409.github.io/vnext/{name}"
        if f'rel="canonical" href="{canon}"' not in t:
            bad(f"vnext/{name} canonical missing/wrong")
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S)
        if not blocks:
            bad(f"vnext/{name} has no JSON-LD")
        for b in blocks:
            try:
                json.loads(b)
            except Exception as e:
                bad(f"vnext/{name} invalid JSON-LD: {e}")
        if any(x in t for x in ("<img", "<audio", "<video", "<iframe", "<picture")):
            bad(f"vnext/{name} contains forbidden embed")
        if "低处的微光" not in t:
            bad(f"vnext/{name} missing museum name")

    # reviewed music topics (public projection only; static body, canonical, Article/Breadcrumb, sources)
    topics_p = root / vnext_topics.PUBLIC_TOPICS_REL
    topics_public = None
    if not topics_p.exists() and (root / "vnext/topics").exists() and any((root / "vnext/topics").glob("*.html")):
        bad("topic pages exist but public topics data is missing")
    if topics_p.exists():
        try:
            topics_data = json.loads(topics_p.read_text("utf-8"))
            topics_stats = vnext_topics.validate_public_topics(topics_data)
            topic_expected = ["vnext/topics/index.html"] + [f'vnext/topics/{t["id"]}.html' for t in topics_data["topics"]]
            topic_outputs = {}
            for rel in topic_expected:
                tp = root / rel
                if not tp.exists():
                    bad(f"missing topic page {rel}")
                    continue
                tb = tp.read_bytes()
                topic_outputs[rel] = tb
                text = tb.decode("utf-8", errors="ignore")
                if len(tb) < 3000:
                    bad(f"{rel} unexpectedly small ({len(tb)} bytes)")
                if re.search(r"\{\{[A-Z0-9_]+\}\}", text):
                    bad(f"unreplaced template tokens in {rel}")
                if any(x in text for x in ("<img", "<audio", "<video", "<iframe", "<picture")):
                    bad(f"{rel} contains forbidden embed")
                if "低处的微光" not in text:
                    bad(f"{rel} missing museum name")
            try:
                vnext_topics.validate_rendered_outputs(topic_outputs, topics_data)
            except vnext_topics.TopicDataError as e:
                bad(f"topic rendered validation failed: {e}")
            topics_public = topics_data
            # visible entries from root entry, VNext homepage and search page: all approved
            # topic pages (landing + every article, currently 4 pages) must be readable links.
            for rel, prefix in [("index.html", "vnext/topics/"), ("vnext/index.html", "topics/"), ("vnext/search.html", "topics/")]:
                ep = root / rel
                if not ep.exists():
                    continue
                text_ep = ep.read_text("utf-8", errors="ignore")
                for needle in [prefix + "index.html"] + [prefix + t["id"] + ".html" for t in topics_data["topics"]]:
                    if needle not in text_ep:
                        bad(f"{rel} missing visible music topics entry {needle}")
            for loc in [vnext_topics.TOPICS_BASE + "index.html"] + [vnext_topics.topic_url(t["id"]) for t in topics_data["topics"]]:
                sm_now = root / "sitemap.xml"
                locs_now = re.findall(r"<loc>(.*?)</loc>", sm_now.read_text("utf-8", errors="ignore")) if sm_now.exists() else []
                if loc not in locs_now:
                    bad(f"sitemap missing topic URL {loc}")
            ll_p = root / "llms.txt"
            if ll_p.exists():
                llt = ll_p.read_text("utf-8", errors="ignore")
                for loc in [vnext_topics.TOPICS_BASE + "index.html"] + [vnext_topics.topic_url(t["id"]) for t in topics_data["topics"]]:
                    if loc not in llt:
                        bad(f"llms.txt missing topic URL {loc}")
        except Exception as e:
            bad(f"public music topics validation failed: {e}")

    # Reviewed public news archive: data, exact rendered bytes, and visible discovery links.
    news_data = None
    news_raw = None
    news_rows = None
    news_page = root / vnext_news.OUT_REL
    news_seed = root / vnext_news.PUBLIC_REL
    if news_page.exists() != news_seed.exists():
        bad("public news archive page/seed mismatch")
    if news_seed.exists():
        try:
            news_raw = news_seed.read_bytes()
            news_data = json.loads(news_raw.decode("utf-8"))
            news_rows = vnext_news.validate(news_data)
            if not news_rows:
                bad("empty public news archive")
            expected_news = vnext_news.render_outputs(news_data)[vnext_news.OUT_REL]
            if not news_page.exists() or news_page.read_bytes().replace(b"\r\n", b"\n") != expected_news:
                bad("news archive HTML differs from reviewed seed")
            for rel, href in [("index.html", "vnext/news.html"), ("vnext/index.html", "news.html"), ("vnext/people.html", "news.html"), ("vnext/search.html", "news.html")]:
                entry = root / rel
                if not entry.exists() or f'href="{href}"' not in entry.read_text("utf-8"):
                    bad(f"{rel} missing visible news archive link")
            sm_now = root / "sitemap.xml"
            locs_now = re.findall(r"<loc>(.*?)</loc>", sm_now.read_text("utf-8")) if sm_now.exists() else []
            if locs_now.count(vnext_news.CANONICAL) != 1:
                bad("news canonical must occur once in sitemap.xml")
            ll_now = root / "llms.txt"
            if not ll_now.exists() or ll_now.read_text("utf-8").count(vnext_news.CANONICAL) != 1:
                bad("news canonical must occur once in llms.txt")
        except Exception as e:
            bad(f"public news archive validation failed: {e}")

    # sitemap / robots / llms
    sm_p = root / "sitemap.xml"
    if not sm_p.exists():
        bad("missing sitemap.xml")
    else:
        try:
            ET.fromstring(sm_p.read_bytes())
        except Exception as e:
            bad(f"invalid sitemap.xml: {e}")
        sm = sm_p.read_text("utf-8", errors="ignore")
        locs = re.findall(r"<loc>(.*?)</loc>", sm)
        if "https://wx409.github.io/" not in locs:
            bad("sitemap missing root URL")
        for name in PAGES:
            if f"https://wx409.github.io/vnext/{name}" not in locs:
                bad(f"sitemap missing vnext/{name}")
        if len(locs) != len(set(locs)):
            bad("sitemap contains duplicate <loc> entries")
        if not re.search(r"<loc>https://wx409\.github\.io/</loc>\s*<lastmod>\d{4}-\d{2}-\d{2}</lastmod>", sm):
            bad("sitemap root entry malformed")
        # 收录资格：每条 sitemap HTML 都必须可索引、非软跳转、canonical 自指；旧根跳转保留但不进地图
        for loc in locs:
            st = sitemap_policy.sitemap_entry_status(root, loc.strip())
            if not st["eligible"]:
                bad(f"sitemap 收录了不可索引/跳转/非自指 canonical URL: {loc} ({st['reason']})")
        for old in sorted(root.glob("story-*.html")):
            target = sitemap_policy.legacy_redirect_to(root, old.name)
            if target and target.startswith("stories/"):
                if not (root / target).is_file():
                    bad(f"旧根跳转 {old.name} 指向不存在的故事页 {target}")
                else:
                    st = sitemap_policy.html_page_status(root, target)
                    if not st["eligible"]:
                        bad(f"故事实页 {target} 非可索引自指 canonical: {st['reason']}")
    rb_p = root / "robots.txt"
    if not rb_p.exists():
        bad("missing robots.txt")
    else:
        rb = rb_p.read_text("utf-8", errors="ignore")
        if "Allow: /vnext/" not in rb:
            bad("robots.txt missing Allow: /vnext/")
        if "Sitemap: https://wx409.github.io/sitemap.xml" not in rb:
            bad("robots.txt missing sitemap declaration")
        if "Disallow: /vnext/" in rb:
            bad("robots.txt disallows /vnext/")
    llms_p = root / "llms.txt"
    if not llms_p.exists():
        bad("missing llms.txt")
    else:
        ll = llms_p.read_text("utf-8", errors="ignore")
        if "<!-- VNEXT-LLMS:START -->" not in ll or "https://wx409.github.io/vnext/index.html" not in ll:
            bad("llms.txt missing generated VNext section")
        if "<!-- VNEXT-LLMS:START -->" in ll and ll.count("<!-- VNEXT-LLMS:START -->") != 1:
            bad("llms.txt has duplicate VNext sections")

    # legacy full pages preserved
    for rel in LEGACY_FULL:
        p = root / rel
        if not p.exists():
            bad(f"legacy full page missing at root: {rel}")
    stories = list((root / "stories").glob("story-*.html")) if (root / "stories").exists() else []
    if (root / "stories.html").exists() and len(stories) < 55:
        bad(f"legacy stories unexpectedly reduced: {len(stories)}")
    # old community should not surface legacy acoustic cards after the nav patch
    cp = root / "community.html"
    if cp.exists():
        ct = cp.read_text("utf-8", errors="ignore")
        for n in ("vocal.html", "voice.html", "stage.html", "skill.html", "acoustic-report.html"):
            if re.search(r'href="(?:/)?' + re.escape(n) + r'"', ct):
                bad(f"community.html still links legacy acoustic page {n}")

    # manifest counts vs built payload
    man_p = root / "data" / "vnext_build_manifest.json"
    js_p = root / "vnext" / "data" / "vnext_data.js"
    if not man_p.exists():
        bad("missing data/vnext_build_manifest.json")
    elif not js_p.exists():
        bad("missing vnext/data/vnext_data.js")
    else:
        try:
            man = json.loads(man_p.read_text("utf-8"))
            m = re.search(r"window\.VNEXT\s*=\s*(\{.*\});\s*$", js_p.read_text("utf-8"), re.S)
            payload = json.loads(m.group(1))
            s = payload["tours"]["summary"]
            mc = man.get("counts", {})
            for k in ("shows_all", "tour", "signing", "other", "cities"):
                sk = "shows_all" if k == "shows_all" else ("tour" if k == "tour" else k)
                if mc.get(k) != s.get(k):
                    bad(f"manifest count {k}={mc.get(k)} != payload {s.get(k)}")
            if man.get("files") and not any(f["path"] == "index.html" for f in man["files"]):
                bad("manifest missing root index.html")
            if news_rows:
                expected_meta = {"data_path": vnext_news.PUBLIC_REL, "data_sha256": hashlib.sha256(news_raw.replace(b"\r\n", b"\n")).hexdigest(), "items": len(news_rows), "pages": [vnext_news.OUT_REL]}
                if man.get("news") != expected_meta:
                    bad("manifest news metadata mismatch")
                news_entries = [f for f in man.get("files", []) if f.get("path") == vnext_news.OUT_REL]
                nb = news_page.read_bytes().replace(b"\r\n", b"\n") if news_page.exists() else b""
                if news_entries != [{"path": vnext_news.OUT_REL, "bytes": len(nb), "sha256": hashlib.sha256(nb).hexdigest()}]:
                    bad("manifest news HTML hash/size mismatch")
            elif man.get("mode") == "production" or man.get("news"):
                bad("enabled news archive missing or invalid")
            if topics_public:
                mp = man.get("topics") or {}
                if mp.get("data_path") != vnext_topics.PUBLIC_TOPICS_REL or mp.get("stats") != topics_stats:
                    bad("manifest topics metadata missing/mismatched with public topics data")
                man_paths = {f["path"] for f in (man.get("files") or [])}
                for rel in (mp.get("pages") or []):
                    if rel not in man_paths:
                        bad(f"manifest files missing topic page {rel}")
                topic_js = root / "vnext" / "data" / "topics_search.js"
                if not topic_js.exists():
                    bad("vnext/data/topics_search.js missing public topics for search")
                else:
                    tm = re.search(r"window\.VNEXT_TOPICS\s*=\s*(\{.*\});\s*$", topic_js.read_text("utf-8"), re.S)
                    if not tm:
                        bad("topics_search.js cannot be parsed")
                    else:
                        tdata = json.loads(tm.group(1))
                        if tdata != topics_public:
                            bad("topics_search.js differs from data/vnext/music_topics.json")
                    if "data/topics_search.js" not in (root / "vnext" / "search.html").read_text("utf-8", errors="ignore"):
                        bad("search.html does not load data/topics_search.js")
                    if "vnext/data/topics_search.js" not in man_paths:
                        bad("manifest files missing vnext/data/topics_search.js")
        except Exception as e:
            bad(f"manifest/payload consistency check failed: {e}")

    print("=" * 66)
    print("VNext 公开产物审计")
    print(f"  files scanned: {scan['files_scanned']} | binary files: {len(scan['binary_files'])}")
    if problems:
        for p in problems:
            print("  [FAIL]", p)
        print(f"结论：{len(problems)} 项问题 ❌")
        return 1
    print("结论：公开产物审计 PASS ✅（无机器路径/私有账号/未授权图片/内嵌；canonical/sitemap/robots/llms/旧页保留均通过）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
