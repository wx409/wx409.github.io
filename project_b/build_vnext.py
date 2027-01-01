#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the VNext museum from the latest verified public data and the authoritative event tables.

Default (production) mode reads the CURRENT working-tree public data of this checkout (the same data that the
existing deploy chain has just refreshed), validates it read-only against the two authoritative workbooks, and
renders:
  - the protected new museum under /vnext/ (templates in project_b/vnext_templates/)
  - the real root entry index.html (new museum front door; old full pages stay at their existing URLs)
  - sitemap.xml / robots.txt additions and the generated llms.txt section
  - data/vnext_build_manifest.json (hashes of the last valid output)

Historical regression mode: --mode baseline --commit 9d831417c... --output-root <dir> reads the old committed data only
for tests; it is never allowed to overwrite production outputs.

Failure safety: everything is rendered and validated in memory first; files are only replaced atomically after all
checks pass. On failure the previous valid outputs stay untouched and temp/vnext_build_error.json is written.

No machine paths, private archives/accounts, unauthorized images or audio are emitted into public output.
"""
from __future__ import annotations
import argparse, datetime, hashlib, html, io, json, os, re, shutil, subprocess, sys, tempfile, time
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import vnext_public  # noqa: E402
import sitemap_policy  # noqa: E402
import vnext_topics  # noqa: E402
import vnext_news  # noqa: E402
import career_static  # noqa: E402

TEMPLATES = HERE / "vnext_templates"
PAGES = ["index.html", "works.html", "work-g007.html", "career.html", "people.html", "research.html", "search.html", "old-url-map.html", "archive-index.html"]
BASELINE_COMMIT_DEFAULT = "9d831417cbeed0598269634c45472724bc817bec"
KNOWN_TOUR_ORDER = ["一巡", "二巡", "三巡", "四巡", "五巡", "六巡"]
TOUR_TITLES = {
    "一巡": "一巡 · 「Cherish珍晰」", "二巡": "二巡 · 歌颂（2020—2021）", "三巡": "三巡 · 「图景」",
    "四巡": "四巡 · 「肆益」", "五巡": "五巡 · 「吾」", "六巡": "六巡 · 「回」", "签唱会": "签唱会", "其他": "其他有歌单演出",
}
PUBLIC_DATA_FILES = [
    "data/setlists.json", "data/extra_setlists.json", "data/live_repos.json", "data/cities.json", "data/calibers.json",
    "data/songs_meta.json", "data/timeline.json", "data/quotes.json", "data/press.json", "data/albums.json",
    "data/listen_public.json", "data/vnext/public_relations.json", "live/manifest.json",
]


class BuildError(Exception):
    pass


class Checks:
    def __init__(self):
        self.items = []

    def add(self, name, cond, detail=""):
        self.items.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
        if not cond:
            raise BuildError(f"{name}: {detail}")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Source:
    """Read public data either from the current working tree (production), a test fixture, or a pinned git commit."""

    def __init__(self, root: Path, mode: str, commit: str | None, fixture_dir: Path | None):
        self.root, self.mode, self.commit, self.fixture_dir = root, mode, commit, fixture_dir
        self._cache = {}

    def raw(self, rel: str) -> bytes:
        if rel in self._cache:
            return self._cache[rel]
        if self.mode == "baseline":
            b = None
            # A git-archive test copy has no history; read the pinned historical snapshot read-only from the
            # original object store as a fallback. No working-tree files of that repository are touched.
            for repo in (self.root, Path(r"D:\wx409.github.io")):
                try:
                    b = subprocess.check_output(["git", "-C", str(repo), "show", f"{self.commit}:{rel}"], stderr=subprocess.DEVNULL)
                    break
                except Exception:
                    continue
            if b is None:
                if rel == "data/vnext/public_relations.json":
                    b = (self.root / rel).read_bytes()
                else:
                    raise BuildError(f"baseline commit {self.commit[:9]} 缺少 {rel}")
        elif self.fixture_dir and (self.fixture_dir / rel).exists():
            b = (self.fixture_dir / rel).read_bytes()
        else:
            p = self.root / rel
            if not p.exists():
                raise BuildError(f"缺少公开数据文件 {rel}")
            b = p.read_bytes()
        if not b or not b.strip():
            raise BuildError(f"公开数据文件为空: {rel}")
        self._cache[rel] = b
        return b

    def json(self, rel: str):
        try:
            return json.loads(self.raw(rel).decode("utf-8"))
        except BuildError:
            raise
        except Exception as e:
            raise BuildError(f"JSON 解析失败 {rel}: {e}")

    def text(self, rel: str) -> str:
        return self.raw(rel).decode("utf-8")


def normalize_tour_group(raw: str) -> str:
    raw = str(raw or "")
    for k in KNOWN_TOUR_ORDER:
        if k in raw:
            return k
    if "签唱" in raw:
        return "签唱会"
    return "其他"


def normalize_city(raw: str) -> str:
    """Authoritative workbook city cells carry parenthetical notes such as 北京（收官）; compare the base city."""
    s = re.sub(r"[（(].*?[）)]", "", str(raw or "")).strip()
    s = re.split(r"(?:收官|首场|加场|首站|返场|跨年|生日|元旦|二场|纪念|特典|金沙湖)", s)[0].strip()
    return s


def group_kind_order(key: str):
    if key in KNOWN_TOUR_ORDER:
        return ("tour", KNOWN_TOUR_ORDER.index(key) + 1)
    if "签唱" in key:
        return ("signing", 70)
    if key == "其他":
        return ("other", 80)
    return ("tour", 60)


def read_xlsx_tour(path: Path):
    try:
        from openpyxl import load_workbook
    except Exception as e:
        raise BuildError(f"无法导入 openpyxl 读取权威表: {e}")
    if not path.exists():
        raise BuildError(f"权威巡演歌单长表不存在: {path.name}")
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb["合并长表"]
        rows = list(ws.iter_rows(min_row=2, values_only=True))
        wb.close()
    except BuildError:
        raise
    except Exception as e:
        raise BuildError(f"读取巡演歌单长表失败({path.name}): {e}")
    shows = defaultdict(set)
    for r in rows:
        if not r or len(r) < 3:
            continue
        d = str(r[1] or "").strip()[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", d):
            continue
        city = normalize_city(r[2])
        shows[normalize_tour_group(r[0])].add((d, city))
    return {k: sorted(v) for k, v in shows.items()}


def read_xlsx_activity(path: Path):
    try:
        from openpyxl import load_workbook
    except Exception as e:
        raise BuildError(f"无法导入 openpyxl 读取活动表: {e}")
    if not path.exists():
        raise BuildError(f"权威演出活动表不存在: {path.name}")
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = list(ws.iter_rows(min_row=2, values_only=True))
        wb.close()
    except Exception as e:
        raise BuildError(f"读取演出活动表失败({path.name}): {e}")
    dated = []
    for r in rows:
        if not r or len(r) < 3:
            continue
        val = r[2]
        if isinstance(val, (datetime.datetime, datetime.date)):
            dated.append((val.date() if isinstance(val, datetime.datetime) else val, str(r[1] or ""), str(r[3] or "")))
        else:
            m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(val or ""))
            if m:
                try:
                    dated.append((datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))), str(r[1] or ""), str(r[3] or "")))
                except ValueError:
                    pass
    return rows, dated


def public_platform(raw: str, url: str) -> str:
    raw = str(raw or "").strip()
    if "王晰Elvis" in raw or "晰息相关" in raw:
        return "王晰工作室微博（官方）"
    if raw.startswith("哔哩哔哩"):
        return "哔哩哔哩专栏（观众文本）" if ("专栏" in raw or "/opus/" in url) else "哔哩哔哩（公开视频）"
    if raw.startswith("豆瓣"):
        return "豆瓣（观众文本）" if "日记" not in raw else "豆瓣日记（观众文本）"
    if "CANALI" in raw:
        return "CANALI 官方微博" if "微博" in raw else "CANALI 官方小红书"
    if raw.startswith("百家号（王晰）"):
        return "百家号（王晰）"
    if raw.startswith("微博"):
        return "微博（公开记录）"
    if raw in ("微博", "小红书", "贴吧", "新浪", "PICO社区"):
        return raw
    base = re.split(r"[（(]", raw)[0].strip()
    return base or "公开来源"


def clean_text(s: str, limit: int = 120) -> str:
    s = re.sub(r"@[A-Za-z0-9_\-\u4e00-\u9fff]{2,}", "", str(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def sanitize_public_string(s: str) -> str:
    """Remove private/fan handles and operator account names from public payload text."""
    s = str(s)
    s = s.replace("小红书@跟随歌声探索中国", "主办方公开渠道").replace("@跟随歌声探索中国", "主办方公开渠道")
    s = s.replace("微博@王晰个人巡回音乐会", "主办方微博").replace("@王晰个人巡回音乐会", "王晰个人巡回音乐会")
    s = s.replace("@王晰Elvis-晰息相关", "王晰工作室").replace("@王晰", "王晰")
    # Any remaining @mention is rendered as plain text (no account handle syntax) in the public payload.
    s = re.sub(r"@([A-Za-z0-9_\-\u4e00-\u9fff]{2,})", r"\1", s)
    return s


def sanitize_obj(o):
    if isinstance(o, str):
        return sanitize_public_string(o)
    if isinstance(o, list):
        return [sanitize_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: sanitize_obj(v) for k, v in o.items()}
    return o


def main() -> int:
    ap = argparse.ArgumentParser(description="VNext museum production builder")
    ap.add_argument("--mode", choices=["production", "baseline"], default="production")
    ap.add_argument("--commit", default=BASELINE_COMMIT_DEFAULT, help="baseline regression commit (baseline mode only)")
    ap.add_argument("--output-root", default=None, help="output site root (default: this checkout; required for baseline/fixture)")
    ap.add_argument("--fixture-dir", default=None, help="test overlay directory for simulated data (never writes production root)")
    ap.add_argument("--tour-xlsx", default=os.environ.get("WX409_TOUR_XLSX", r"E:\wx\index_records\历次巡演歌单\王晰巡演歌单长表_单一事实源.xlsx"))
    ap.add_argument("--activity-xlsx", default=os.environ.get("WX409_ACTIVITY_XLSX", r"E:\wx\index_records\王晰演出活动.xlsx"))
    args = ap.parse_args()
    mode = args.mode
    fixture_dir = Path(args.fixture_dir).resolve() if args.fixture_dir else None
    out_root = Path(args.output_root).resolve() if args.output_root else (ROOT if mode == "production" and not fixture_dir else None)
    if fixture_dir and out_root is None:
        raise SystemExit("fixture mode requires --output-root <separate test dir>")
    if out_root is None:
        raise SystemExit("baseline mode requires --output-root <separate test dir>")
    if (fixture_dir or mode == "baseline") and out_root == ROOT.resolve():
        raise SystemExit("refusing to write baseline/fixture output over the production checkout; choose --output-root")
    return build(mode, args.commit if mode == "baseline" else None, out_root, fixture_dir, Path(args.tour_xlsx), Path(args.activity_xlsx))


def build(mode: str, commit: str | None, out_root: Path, fixture_dir: Path | None, tour_xlsx: Path, activity_xlsx: Path) -> int:
    checks = Checks()
    src = Source(ROOT, mode, commit, fixture_dir)
    try:
        out = _build_payload(src, checks, mode, commit, fixture_dir, tour_xlsx, activity_xlsx, out_root)
        _write_atomic(out_root, out)
        err = out_root / "temp" / "vnext_build_error.json"
        if err.exists():
            err.unlink()
    except BuildError as e:
        try:
            (out_root / "temp").mkdir(parents=True, exist_ok=True)
            (out_root / "temp" / "vnext_build_error.json").write_text(json.dumps({
                "ok": False, "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "mode": mode, "error": str(e), "note": "previous valid VNext outputs were left untouched or restored byte-for-byte from the pre-commit backup"
            }, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        print(f"[VNEXT][FAIL] {e}", file=sys.stderr)
        print("[VNEXT][FAIL] 已保留上一有效产物；请修复数据/权威表后重跑 project_b/build_vnext.py", file=sys.stderr)
        return 2
    except Exception as e:
        try:
            (out_root / "temp").mkdir(parents=True, exist_ok=True)
            (out_root / "temp" / "vnext_build_error.json").write_text(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}", "generated_at": datetime.datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        print(f"[VNEXT][FAIL] unexpected {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    return 0


def resolve_activity_pr_sources(pr, activity, *, historical_baseline=False):
    """Validate the reviewed semantic event identity, not just a mutable row offset."""
    rows = activity.get("rows")
    if not isinstance(rows, list):
        raise BuildError("PR activity rows missing")
    resolved = []
    for item in pr.get("sources", []):
        if item.get("data_url") != "https://wx409.github.io/data/activity_master.json":
            continue
        selector = item.get("row_selector")
        if not isinstance(selector, dict) or set(selector) != {"date", "title", "city"} or not all(isinstance(v, str) and v.strip() for v in selector.values()):
            raise BuildError(f"PR activity source lacks complete reviewed selector: {item.get('id')}")
        matches = [i for i, row in enumerate(rows) if all(row.get(k) == v for k, v in selector.items())]
        if len(matches) != 1:
            raise BuildError(f"PR activity selector must resolve uniquely: {item.get('id')} ({len(matches)})")
        pointer = f"/rows/{matches[0]}"
        if item.get("pointer") != pointer:
            if not historical_baseline:
                raise BuildError(f"PR activity pointer no longer matches reviewed identity: {item.get('id')}; expected {pointer}")
            item["pointer"] = pointer
        resolved.append(item.get("id"))
    return resolved


def resolve_timeline_pr_sources(pr, timeline, *, historical_baseline=False):
    """Current timeline references must resolve by reviewed stable ID AND exact event identity."""
    if not isinstance(timeline, list):
        raise BuildError("PR timeline rows malformed")
    historic_without_ids = historical_baseline and not any(row.get("kb_event_id") for row in timeline)
    resolved = []
    for item in pr.get("sources", []):
        if item.get("data_url") != "https://wx409.github.io/data/timeline.json":
            continue
        sel = item.get("timeline_selector")
        if not isinstance(sel, dict) or not {"kb_event_id", "date", "title"} <= set(sel) or set(sel) - {"kb_event_id", "date", "title", "historical_title"} or not all(isinstance(v, str) and v.strip() for v in sel.values()):
            raise BuildError(f"PR timeline source lacks complete reviewed identity: {item.get('id')}")
        if historic_without_ids:
            matches = [i for i, row in enumerate(timeline) if row.get("date") == sel["date"] and row.get("title") == sel.get("historical_title", sel["title"])]
            if not matches and item.get("id") == "time-junwenhui" and sel["kb_event_id"] == "event:t059" and sel["date"] == "2014":
                # This award was not yet registered in the pinned historical fixture. Never point to an unrelated row.
                item["pointer"] = None
                item["pointer_status"] = "unavailable_in_pinned_historical_timeline"
                resolved.append(item.get("id"))
                continue
        else:
            ids = [i for i, row in enumerate(timeline) if row.get("kb_event_id") == sel["kb_event_id"]]
            if len(ids) != 1:
                raise BuildError(f"PR timeline stable ID missing or duplicate: {item.get('id')} ({len(ids)})")
            matches = [i for i in ids if all(timeline[i].get(k) == sel[k] for k in ("date", "title"))]
        if len(matches) != 1:
            raise BuildError(f"PR timeline identity must resolve uniquely: {item.get('id')} ({len(matches)})")
        pointer = f"/{matches[0]}"
        if item.get("pointer") != pointer:
            if not historical_baseline:
                raise BuildError(f"PR timeline pointer no longer matches reviewed identity: {item.get('id')}; expected {pointer}")
            item["pointer"] = pointer
        resolved.append(item.get("id"))
    return resolved


def _build_payload(src: Source, c: Checks, mode: str, commit: str | None, fixture_dir: Path | None, tour_xlsx: Path, activity_xlsx: Path, out_root: Path) -> dict:
    # ---------------- reviewed public music topics (optional in historical baseline, required in production) ----------------
    topics_public = None
    topics_raw = None
    topics_stats = None
    try:
        topics_raw = src.raw(vnext_topics.PUBLIC_TOPICS_REL)
    except BuildError:
        if mode == "production":
            raise
    if topics_raw is not None:
        try:
            topics_public = json.loads(topics_raw.decode("utf-8"))
            topics_stats = vnext_topics.validate_public_topics(topics_public)
        except Exception as e:
            raise BuildError(f"公开专题数据校验失败: {e}")
        c.add("公开专题数据符合已批准专题/段数/来源/节目契约", topics_stats == vnext_topics.approved_stats(), topics_stats)
    # ---------------- reviewed public news archive ----------------
    # Production is enabled by this source version; historical pinned baseline may predate the archive.
    news_doc = news_raw = news_rows = None
    try:
        news_raw = src.raw(vnext_news.PUBLIC_REL)
    except BuildError:
        if mode == "production":
            raise
    if news_raw is not None:
        try:
            news_doc = json.loads(news_raw.decode("utf-8"))
            news_rows = vnext_news.validate(news_doc)
            if not news_rows:
                raise BuildError("empty public news archive")
            problems = vnext_public.scan_text(news_raw.decode("utf-8"))
            if problems:
                raise BuildError(f"public news source scan failed: {problems[:3]}")
        except Exception as e:
            raise BuildError(f"公开新闻档案校验失败: {e}") from e
    c.add("reviewed public news archive required in production", mode != "production" or bool(news_rows), len(news_rows or []))
    # ---------------- public relation snapshot ----------------
    pr_raw = src.raw("data/vnext/public_relations.json").replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    pr = src.json("data/vnext/public_relations.json")
    before_pr = json.dumps(pr, ensure_ascii=False, separators=(",", ":"))
    resolved_activity_ids = resolve_activity_pr_sources(pr, src.json("data/activity_master.json"), historical_baseline=(mode == "baseline"))
    c.add("PR activity citation identities reviewed and unique", len(resolved_activity_ids) == len(set(resolved_activity_ids)), resolved_activity_ids)
    resolved_timeline_ids = resolve_timeline_pr_sources(pr, src.json("data/timeline.json"), historical_baseline=(mode == "baseline"))
    c.add("PR timeline citation identities reviewed and unique", len(resolved_timeline_ids) == len(set(resolved_timeline_ids)), resolved_timeline_ids)
    if json.dumps(pr, ensure_ascii=False, separators=(",", ":")) != before_pr:
        pr_raw = (json.dumps(pr, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    c.add("PR schema 1.0.0", pr.get("schema_version") == "1.0.0", pr.get("schema_version"))
    policy = pr.get("policy") or {}
    c.add("PR acoustic v1.0 / no acoustic claims", str(policy.get("acoustic_version")) == "1.0" and policy.get("acoustic_claims") == [], policy.get("acoustic_claims"))
    c.add("PR no evidence inheritance / transitive links", policy.get("inherit_evidence") is False and policy.get("transitive_links") is False)
    nodes, rels, sources = pr.get("nodes") or [], pr.get("relations") or [], pr.get("sources") or []
    nids, rids, sids = [n.get("id") for n in nodes], [r.get("id") for r in rels], [s.get("id") for s in sources]
    c.add("PR non-empty nodes/relations/sources", len(nodes) > 0 and len(rels) > 0 and len(sources) > 0, f"{len(nodes)}/{len(rels)}/{len(sources)}")
    c.add("PR IDs unique", len(nids) == len(set(nids)) and len(rids) == len(set(rids)) and len(sids) == len(set(sids)))
    nset, sset = set(nids), set(sids)
    for n in nodes:
        c.add(f"PR node sources exist {n.get('id')}", all(s in sset for s in n.get("source_ids", [])))
    for r in rels:
        c.add(f"PR relation endpoints/sources exist {r.get('id')}", r.get("from") in nset and r.get("to") in nset and all(s in sset for s in r.get("source_ids", [])))
    g7 = next((n for n in nodes if n.get("id") == "G007"), None)
    c.add("PR G007 node present L1", bool(g7) and g7.get("evidence_level") == "L1" and g7.get("independent_reviews") == 0)
    for f in ("playback_verified", "version_verified", "show_verified", "timing_verified", "listened", "excerpt_verified", "fulltext_verified", "acoustic_claim", "bio_claim", "allow_event_inference"):
        c.add(f"G007 {f} false", g7.get(f) is False)
    c.add("G007 segments empty/playback null", g7.get("segments") == [] and g7.get("playback_url") is None)
    self_rels = [r for r in rels if r.get("from") == "G007"]
    c.add("G007 only topic_only relation", bool(self_rels) and all(r.get("type") == "topic_only" for r in self_rels), [r.get("type") for r in self_rels])

    # ---------------- latest public data + authoritative cross-check ----------------
    sl_doc = src.json("data/setlists.json")
    sl = sl_doc.get("setlists")
    c.add("setlists is non-empty dict", isinstance(sl, dict) and len(sl) > 0, type(sl).__name__)
    c.add("setlists show_count matches entries", int(sl_doc.get("show_count") or 0) == len(sl), f"{sl_doc.get('show_count')} vs {len(sl)}")
    extra_doc = src.json("data/extra_setlists.json")
    extra = extra_doc.get("shows") or {}
    cities_doc = src.json("data/cities.json")
    c.add("cities data non-empty", bool(cities_doc.get("cities")), len(cities_doc.get("cities") or {}))
    live_doc = src.json("data/live_repos.json")
    repos = live_doc.get("repos") or {}
    cal_doc = src.json("data/calibers.json")
    cal = {x.get("id"): x.get("value") for x in (cal_doc.get("calibers") or []) if isinstance(x, dict)}
    songs_meta = src.json("data/songs_meta.json")
    timeline = src.json("data/timeline.json")
    quotes_doc = src.json("data/quotes.json")
    press_doc = src.json("data/press.json")
    albums_doc = src.json("data/albums.json")
    listen_doc = src.json("data/listen_public.json")

    # authoritative activity / tour workbooks: production always validates; baseline only if explicitly useful
    act_rows, act_dated = read_xlsx_activity(activity_xlsx)
    c.add("activity workbook non-empty", len(act_rows) > 0 and len(act_dated) > 0, f"rows={len(act_rows)} dated={len(act_dated)}")
    if mode == "production":
        x_tour = read_xlsx_tour(tour_xlsx)
        # combine long table (authoritative for tour/signing/other-with-setlist) + extra_setlists (non-long-table record)
        x_sets = {k: set(v) for k, v in x_tour.items()}
        for d, s in extra.items():
            k = normalize_tour_group(s.get("tour"))
            x_sets.setdefault(k, set()).add((d, normalize_city(s.get("city"))))
        sl_by_group = defaultdict(set)
        for d, s in sl.items():
            sl_by_group[normalize_tour_group(s.get("tour"))].add((d, normalize_city(s.get("city"))))
        c.add("authoritative tour table (long table + extra) equals setlists per scope", {k: sorted(v) for k, v in x_sets.items()} == {k: sorted(v) for k, v in sl_by_group.items()}, f"xlsx={ {k: len(v) for k, v in x_sets.items()} } setlists={ {k: len(v) for k, v in sl_by_group.items()} }")
        # activity table must cover all non-tour "其他" records (tour shows live in the dedicated long table)
        act_dates = {d.isoformat() for d, _, _ in act_dated}
        other_dates = sorted(d for d, s in sl.items() if normalize_tour_group(s.get("tour")) == "其他")
        missing_act = [d for d in other_dates if d not in act_dates]
        c.add("activity workbook covers non-tour 其他 records", not missing_act, f"missing={missing_act}")
        latest_year = max(int(d[:4]) for d in sl)
        max_act_year = max(d.year for d, _, _ in act_dated)
        c.add("activity workbook is current enough", max_act_year >= latest_year - 1, f"activity_max_year={max_act_year} latest_show_year={latest_year}")

    # ---------------- derive groups dynamically ----------------
    city_notes = {}
    for cname, cv in (cities_doc.get("cities") or {}).items():
        for s in cv.get("shows", []):
            if s.get("note"):
                city_notes[(s.get("date"), s.get("tour"), s.get("city", cname))] = s["note"]
    raw_groups = defaultdict(list)
    for d, s in sl.items():
        if not s.get("city"):
            raise BuildError(f"场次 {d} 缺城市")
        if not s.get("songs"):
            raise BuildError(f"场次 {d} 歌单为空")
        raw_groups[normalize_tour_group(s.get("tour"))].append((d, s))
    if not raw_groups:
        raise BuildError("setlists 无任何分组")
    group_keys = sorted(raw_groups, key=lambda k: group_kind_order(k)[1])
    tour_keys = [k for k in group_keys if group_kind_order(k)[0] == "tour"]
    c.add("at least one tour group", len(tour_keys) > 0)
    max_tour_key = tour_keys[-1]

    special_links = {
        "2026-08-23": [
            {"platform": "新浪新闻镜像（王晰工作室官方微博）", "title": "王晰广州个人巡回音乐会现场（2026-08-24 11:02，演出后图文）", "url": "https://sina.cn/news/detail/5335394237288068.html", "level": "official_external"},
            {"platform": "新浪新闻镜像（王晰工作室官方微博）", "title": "王晰个人巡回音乐会宣传（2026-08-23 22:33，复古列车宣传图文）", "url": "https://sina.cn/news/detail/5335205535818475.html", "level": "official_external"},
        ],
        "2026-06-13": [
            {"platform": "CANALI 官方（小红书）", "title": "六巡「回」重庆首站 · 造型一：棕褐色枪驳领西装（CANALI 2026 春夏系列）", "url": "http://xhslink.com/o/5jdqgVZMd18", "level": "official_external"},
            {"platform": "CANALI 官方（小红书）", "title": "六巡「回」重庆首站 · 造型二：丹宁蓝仿牛仔西装（CANALI 2026 春夏系列）", "url": "http://xhslink.com/o/hEZvYDIdF2", "level": "official_external"},
            {"platform": "旧站视觉记录（文字与公开外链索引）", "title": "六巡「回」重庆首站舞台与造型文字记录", "url": "https://wx409.github.io/gallery.html#chongqing-20260613", "level": "archive_index"},
        ],
    }

    def pick_links(date: str):
        bucket = sorted(repos.get(date, []), key=lambda x: {"official": 0, "verified": 1, "single": 2}.get(x.get("level"), 9))
        bad_title = re.compile(r"待举办|票务页|活动页|行政许可|票务信息|开票")
        bad_url = re.compile(r"(yanchupiaowu\.com|douban\.com/event/)")
        out_links, seen = [], set()
        official_n = 0
        # prefer textual verified records before public videos when both exist
        def vkey(x):
            u = str(x.get("url") or "")
            return 1 if ("bilibili.com/video" in u or "/tv/show/" in u) else 0
        for x in sorted(bucket, key=lambda x: (0 if x.get("level") == "official" else 1, vkey(x))):
            lvl, url, title, plat = x.get("level"), str(x.get("url") or "").strip(), str(x.get("title") or ""), x.get("platform")
            if not url.startswith(("http://", "https://")) or lvl not in ("official", "verified"):
                continue
            if bad_title.search(title) or bad_url.search(url) or url in seen:
                continue
            if lvl == "verified" and official_n >= 2:
                continue
            seen.add(url)
            out_links.append({"platform": public_platform(plat, url), "title": clean_text(title, 110), "url": url, "level": lvl})
            if lvl == "official":
                official_n += 1
            if len(out_links) >= 2:
                break
        return out_links

    groups = []
    for key in group_keys:
        shows_raw = sorted(raw_groups[key], key=lambda x: x[0])
        kind, _ = group_kind_order(key)
        cities_set, shows = set(), []
        for d, s in shows_raw:
            city = s.get("city") or ""
            cities_set.add(city)
            songs = [{"order": x.get("order") if isinstance(x, dict) else None, "title": (x.get("title") if isinstance(x, dict) else str(x)), "note": ((x.get("note") or "") if isinstance(x, dict) else "")} for x in s.get("songs", [])]
            links = special_links.get(d, []) + pick_links(d)
            uniq, seen = [], set()
            for l in links:
                if l["url"] not in seen:
                    seen.add(l["url"]); uniq.append(l)
            # 登记首末条不是已核实的实际开场或结束；零序号和已标明的顺序冲突不作首曲推断。
            first = songs[0] if songs else {}
            first_pending = bool(first and (first.get("order") in (0, None)
                or any("全场序号待复核" in x.get("note","") or "原开场标注待复核" in x.get("note","") for x in songs)))
            shows.append({
                "id": f"{key}|{d}|{city}", "date": d, "city": city, "venue": s.get("venue") or "待补", "theme": s.get("theme") or "",
                "type": kind, "song_count": len(songs), "first_listed": first.get("title", ""), "last_listed": songs[-1]["title"] if songs else "", "first_listed_status": "首曲待核" if first_pending else "歌单首条",
                "note": city_notes.get((d, key, city), ""), "songs": songs, "events": s.get("events", []), "links": uniq[:5],
            })
        last_note = shows[-1]["note"] or ""
        closing_words = ("收官", "终章", "闭幕")
        if kind == "tour":
            if key != max_tour_key or any(w in last_note for w in closing_words):
                status = "已收官"
                status_note = f"据公开排期：最后一站 {shows[-1]['date']} {shows[-1]['city']}。"
            else:
                status = "进行中"
                status_note = f"据公开排期与最新已登记场次：仍进行中；最新已登记 {shows[-1]['date']} {shows[-1]['city']}。不猜测下一站。"
        else:
            status = "非巡演"
            status_note = "不属于六轮个人巡演；单列，不计入巡演口径。"
        theme = next((x.get("theme") for _, x in shows_raw if x.get("theme")), "") or key
        title = TOUR_TITLES.get(key, key)
        groups.append({
            "key": key, "type": kind, "title": title, "theme": theme, "date_start": shows[0]["date"], "date_end": shows[-1]["date"],
            "count": len(shows), "city_count": len(cities_set), "cities": sorted(cities_set), "status": status, "status_note": status_note, "shows": shows,
        })

    # dynamic summary values (never hardcoded totals)
    tour_groups = [g for g in groups if g["type"] == "tour"]
    signing_groups = [g for g in groups if g["type"] == "signing"]
    other_groups = [g for g in groups if g["type"] == "other"]
    n_tour = sum(g["count"] for g in tour_groups); n_signing = sum(g["count"] for g in signing_groups); n_other = sum(g["count"] for g in other_groups); n_all = n_tour + n_signing + n_other
    c.add("counts add up (tour + signing + other = all)", n_all == sum(g["count"] for g in groups) == len(sl), f"{n_tour}+{n_signing}+{n_other}={n_all} vs {len(sl)}")
    c.add("all groups non-empty", all(g["count"] > 0 for g in groups))
    all_cities = sorted({s["city"] for g in groups for s in g["shows"]})
    c.add("city count positive", len(all_cities) > 0, len(all_cities))
    if mode == "production":
        c.add("calibers.shows_tour equals computed tour count", cal.get("shows_tour") == n_tour, f"calibers={cal.get('shows_tour')} computed={n_tour}")
        c.add("calibers.setlist_shows equals computed all count", cal.get("setlist_shows") == n_all, f"calibers={cal.get('setlist_shows')} computed={n_all}")
        c.add("calibers.cities equals computed city count", cal.get("cities") == len(all_cities), f"calibers={cal.get('cities')} computed={len(all_cities)}")

    cur = tour_groups[-1]
    prev = tour_groups[-2] if len(tour_groups) >= 2 else None
    if cur["status"] == "进行中":
        status_predicate = (f"{prev['key']}已收官 · {cur['key']}进行中" if prev else f"{cur['key']}进行中")
        status_detail = (f"{prev['key']}已收官，{cur['key']} {cur['date_end'][:4]} 年仍进行中" if prev else f"{cur['key']} {cur['date_end'][:4]} 年仍进行中")
        status_sentence = f"{cur['date_end'][:4]} 年，{cur['key']}「{cur['theme']}」仍在进行"
    else:
        status_predicate = f"{cur['key']}已收官"
        status_detail = f"{cur['key']}已收官"
        status_sentence = f"{cur['date_end'][:4]} 年，{cur['key']}「{cur['theme']}」已收官"
    summary_long = f"{len(tour_groups)}轮个人巡演 {n_tour} 场 + 签唱会 {n_signing} 场 + 其他有歌单演出 {n_other} 场 = {n_all} 场"
    summary_formula = f"{n_tour} 巡演 + {n_signing} 签唱 + {n_other} 其他 = {n_all} 场有歌单记录"
    tour_split = " · ".join(f"{g['key']} {g['count']}" for g in tour_groups)

    other_stages = [
        {"date": "2026-10-09", "kind": "other_stage", "title": "《沉响与长歌》北京首场（王晰 × 傲日其愣）· 天桥艺术中心", "note": "中国东方演艺集团演出，不属于六轮个人巡演；不计入巡演或有歌单记录口径。", "platform": "中国东方演艺集团官方微博（VIP）", "url": "https://weibo.com/2/detail/5352828600059520", "verified_at": "2026-12-23", "title_online": "《沉响与长歌》演唱会天桥艺术中心收官 10.9日演出照分享（10-11 13:40）", "permission": "仅外链官方原帖；未获转载许可，不搬运演出照。"},
        {"date": "2026-10-10", "kind": "other_stage", "title": "《沉响与长歌》北京第二场（王晰 × 傲日其愣）· 天桥艺术中心", "note": "中国东方演艺集团演出，不属于六轮个人巡演；不计入巡演或有歌单记录口径。", "platform": "中国东方演艺集团官方微博（VIP）", "url": "https://weibo.com/2/detail/5352870657397543", "verified_at": "2026-12-23", "title_online": "《沉响与长歌》天桥艺术中心演唱会收官演出分享（10-11 16:27，第二波 · 10.10）", "permission": "仅外链官方原帖；未获转载许可，不搬运演出照。"},
        {"date": "2026-11-16", "kind": "other_stage", "title": "CMG媒体之夜 · 深圳（王晰 × 李佳薇 亚太歌曲串烧）", "note": "媒体合作舞台，不属于六轮个人巡演；不计入巡演或有歌单记录口径。据央视新闻报道，演唱包含《莫斯科郊外的晚上》的串烧；不写成独唱全曲。", "platform": "央视新闻（公开报道索引）", "url": "", "verified_at": "", "title_online": "", "permission": "外链待补；仅保留公开报道线索，不搬运图片。"},
    ]

    # ---------------- release facts for museum name story ----------------
    albums = albums_doc.get("albums") or []
    story, release_rows = [], []
    releases = json.loads((ROOT/"data/vnext/track_dates.json").read_text(encoding="utf-8"))
    for title in sorted(releases,key=lambda k: releases[k]["date"]):
        hit = None
        for a in albums:
            for s in (a.get("songs") or []):
                if isinstance(s, dict) and s.get("title") == title and s.get("mid") == releases[title]["mid"]:
                    hit = (a, s)
        c.add(f"album release entry {title}", hit is not None)
        a, s = hit
        cr = s.get("credits") or {}
        rd = releases[title]["date"]
        c.add(f"release date {title}", bool(re.match(r"^\d{4}-\d{2}-\d{2}$", rd)), rd)
        item = {"title": title, "album": a.get("name"), "kind": a.get("kind") or "专辑", "release_date": rd, "lyricist": cr.get("lyricist") or "", "composer": cr.get("composer") or "", "arranger": cr.get("arranger") or "", "producer": cr.get("producer") or "", "release_source": releases[title]["source"], "release_verified_at": "2026-12-24"}
        story.append(item)
        credits = " · ".join(x for x in [f"作词 {item['lyricist']}" if item["lyricist"] else "", f"作曲 {item['composer']}" if item["composer"] else "", f"编曲 {item['arranger']}" if item["arranger"] else "", f"制作 {item['producer']}" if item["producer"] else ""] if x)
        kind_word = "EP" if item["kind"] == "ep" else "专辑"
        release_rows.append(f'<div class="release-row"><h3>《{html.escape(title)}》</h3><a class="rr-date" href="{html.escape(releases[title]["source"])}">{html.escape(rd)}</a><div class="rr-album">收录于{kind_word}《{html.escape(str(item["album"]))}》</div><div class="rr-credits">{html.escape(credits)}</div></div>')
    opening = "2021 年 12 月 23 日，王晰发布《微光之名》时，回头提起了一个多月前的《哑光》。在那段文字里，他把两首歌与成为光的愿望联系在一起。"
    naming = "我们借这两首歌，为资料馆取名「低处的微光」。「低处」让人想起王晰的男低音，「微光」来自他的歌。再念一遍《重游往昔》，「往昔」听起来又像是他的名字。"
    archive_url = "https://mbd.baidu.com/newspage/data/dtlandingsuper?nid=dt_5024402715584317484"
    archive_note = "2021 年 12 月 23 日发布文字，百家号存档署名「歌手王晰」，与本人微博书所载相合。原网页暂无法核验。"
    name_story = {
        "title": "低处的微光｜王晰人物资料馆",
        "editorial_note": naming, "opening": opening, "archive_url": archive_url, "archive_note": archive_note,
        "songs": story,
        "source": "发行日取酷狗单曲资料，署名按专辑曲目 ID 核对。",
    }

    # ---------------- catalog for complete search ----------------
    songs = []
    for key, v in (songs_meta.get("songs") or {}).items():
        live = v.get("live") or []
        songs.append({"name": v.get("name") or key, "album": v.get("album") or "", "release": v.get("release") or "", "show_count": v.get("show_count") or 0, "attr": v.get("attr") or "", "live": [[x.get("date"), x.get("city"), x.get("venue") or ""] for x in live[:30]]})
    c.add("songs catalog non-empty", len(songs) > 0, len(songs))
    c.add("timeline non-empty", isinstance(timeline, list) and len(timeline) > 0, len(timeline) if isinstance(timeline, list) else "bad")
    c.add("listen guides non-empty", bool(listen_doc.get("items")), len(listen_doc.get("items") or []))
    golden_quotes = quotes_doc.get("golden_quotes") or []
    c.add("golden quotes non-empty", len(golden_quotes) > 0, len(golden_quotes))
    prof_quotes = [{k: item.get(k) for k in ("id", "text", "source", "context", "theme", "evidence_level", "related_page")} for item in golden_quotes if item.get("id") in ("gq-yaofeng-guben", "gq-liaochangyong-gaoshan")]
    press_items = press_doc.get("items") or []
    c.add("press items non-empty", len(press_items) > 0)
    listen_items = listen_doc.get("items") or []
    audience_quote = {"text": "【王晰｜低音预警】花儿为什么这样红。好震撼的低音！", "platform": "小红书", "who": "匿名观众 · 观众 A", "date": "2026-08-23", "badge": "单源"}
    data_updated = sl_doc.get("generated_at") or max(sl)
    data_date = (re.match(r"(\d{4}-\d{2}-\d{2})", str(data_updated)) or [None, max(sl)])[1]
    n_songs, n_timeline = len(songs), len(timeline)
    root_description = f"低处的微光｜王晰人物资料馆新版入口：{status_predicate}，{summary_long}，覆盖 {len(all_cities)} 城；含开馆语、听赏线索、G007 作品样板、一至六巡展陈与公开档案检索。旧版完整首页与全部旧 URL 保持可用。"
    search_summary = f"{n_songs} 首作品目录、{n_all} 场歌单、{n_timeline} 条年表与来源"

    payload = sanitize_obj({
        "meta": {"museum_name": "低处的微光｜王晰人物资料馆", "mode": mode, "baseline_commit": commit, "data_updated": data_updated, "pr_schema": pr.get("schema_version"), "pr_snapshot": pr.get("snapshot_commit"), "pr_sha256": sha(pr_raw), "counts": {"shows_all": n_all, "tour": n_tour, "signing": n_signing, "other": n_other, "cities": len(all_cities), "songs": n_songs, "timeline": n_timeline}},
        "pr": pr,
        "listen": {"stats": listen_doc.get("stats"), "note": listen_doc.get("note"), "items": listen_items},
        "quotes": prof_quotes, "goldenQuotes": golden_quotes, "press": press_items[0], "allPress": press_items, "audienceQuote": audience_quote, "nameStory": name_story,
        "tours": {
            "generated_at": data_updated,
            "summary": {"shows_all": n_all, "tour": n_tour, "signing": n_signing, "other": n_other, "cities": len(all_cities), "tour_split": {g["key"]: g["count"] for g in tour_groups}},
            "groups": groups, "otherStages": other_stages,
            "sources": {"setlists": "公开站 data/setlists.json（当前构建工作区）", "long_table": "巡演歌单长表（权威表只读核对：日期、城市、场次）", "activity": "王晰演出活动表（权威表只读核对；活动行数 " + str(len(act_rows)) + "）", "live_repos": "公开站 data/live_repos.json（公开 repo 索引）", "calibers": "公开站 data/calibers.json（口径交叉核对）", "gallery": "旧站视觉记录（文字与公开外链索引）"},
        },
        "otherStages": other_stages,
        "catalog": {"songs": songs, "timeline": timeline, "quotes": golden_quotes, "press": press_items, "guides": listen_items},
        "onlineVerification": [
            {"url": "https://sina.cn/news/detail/5335394237288068.html", "title": "王晰广州个人巡回音乐会现场", "author": "王晰工作室官方微博（新浪认证）", "published": "2026-08-24 11:02", "http_status": 200, "matched": "六巡「回」广州站（2026-08-23）· 演出后官方图文", "permission": "仅外链官方原帖或镜像；未获转载许可，不搬运图片。"},
            {"url": "https://sina.cn/news/detail/5335205535818475.html", "title": "王晰个人巡回音乐会宣传", "author": "王晰工作室官方微博（新浪认证）", "published": "2026-08-23 22:33", "http_status": 200, "matched": "六巡「回」广州站（2026-08-23）· 当日宣传图文", "permission": "仅外链官方原帖或镜像；未获转载许可，不搬运图片。"},
            {"url": "https://weibo.com/2/detail/5352828600059520", "title": "《沉响与长歌》演唱会天桥艺术中心收官 10.9日演出照分享", "author": "中国东方演艺集团（微博 VIP）", "published": "10-11 13:40", "http_status": 200, "matched": "《沉响与长歌》北京 2026-10-09 · 其他演出（非六巡）", "permission": "仅外链官方原帖；未获转载许可，不搬运演出照。"},
            {"url": "https://weibo.com/2/detail/5352870657397543", "title": "《沉响与长歌》天桥艺术中心演唱会收官演出分享", "author": "中国东方演艺集团（微博 VIP）", "published": "10-11 16:27", "http_status": 200, "matched": "《沉响与长歌》北京 2026-10-10 · 其他演出（非六巡）", "permission": "仅外链官方原帖；未获转载许可，不搬运演出照。"},
        ],
    })

    # ---------------- template tokens ----------------
    toks = {
        "MUSEUM_OPENING": html.escape(opening), "MUSEUM_NAMING": html.escape(naming),
        "MUSEUM_ARCHIVE": html.escape(archive_note), "MUSEUM_ARCHIVE_URL": html.escape(archive_url),
        "MUSEUM_NAME": "低处的微光｜王晰人物资料馆", "DATA_UPDATED": data_updated, "N_ALL": n_all, "N_TOUR": n_tour, "N_SIGNING": n_signing, "N_OTHER": n_other, "N_CITIES": len(all_cities),
        "N_SONGS": n_songs, "N_TIMELINE": n_timeline, "TOUR_SPLIT": tour_split, "STATUS_PREDICATE": status_predicate, "STATUS_DETAIL": status_detail, "STATUS_SENTENCE": status_sentence,
        "SUMMARY_LONG": summary_long, "SUMMARY_FORMULA": summary_formula, "SEARCH_SUMMARY": search_summary, "ROOT_DESCRIPTION": root_description,
        "RELEASES_HTML": "".join(release_rows), "TOUR_OVERVIEW_HTML": "",
        "NEWS_ROOT_CARD_HTML": '<a class="root-entry-card" href="vnext/news.html"><small>新闻与采访</small><b>公开来源 · 时间档案</b><span>按发表日期倒序，支持年份、类型与主题标签筛选。</span></a>' if news_rows else "",
        "NEWS_HOME_LINK_HTML": '<a class="btn btn-line" href="news.html">新闻与采访档案 <span class="arr">→</span></a>' if news_rows else "",
        "NEWS_PEOPLE_LINK_HTML": '<p><a href="news.html">全部公开新闻与采访（按发表日倒序） →</a></p>' if news_rows else "",
        "NEWS_SEARCH_LINK_HTML": '<section class="section" aria-label="新闻与采访专题检索"><div class="wrap"><h2>新闻与采访档案</h2><p>新闻、采访及机构发布独立索引，可按关键词、发表年份、来源类型与标签筛选。</p><a href="news.html">进入新闻与采访档案 →</a></div></section>' if news_rows else "",
        "NEWS_LLMS_LINES": f"- 新闻与采访档案（已读公开来源，按发表日期倒序；来源归属与评价边界分列）：{vnext_news.CANONICAL}" if news_rows else "",
        "NEWS_SITEMAP_URLS": [vnext_news.CANONICAL] if news_rows else [],
        "TOPICS_NAV_HTML": '<a href="topics/index.html">音乐专题</a>' if topics_public else "",
        "TOPICS_MOBILE_HTML": '<a href="topics/index.html"><small>06</small>音乐专题</a>' if topics_public else "",
        "TOPICS_FOOT_HTML": '<a href="topics/index.html">音乐专题</a>' if topics_public else "",
        "TOPICS_HOME_HTML": vnext_topics.homepage_section(topics_public, prefix="topics/") if topics_public else "",
        "TOPICS_ROOT_NAV_HTML": '<a href="vnext/topics/index.html">音乐专题</a>' if topics_public else "",
        "TOPICS_ROOT_CARDS_HTML": vnext_topics.root_cards(topics_public) if topics_public else "",
        "TOPICS_SEARCH_HTML": vnext_topics.search_static_section(topics_public) if topics_public else "",
        "TOPICS_LLMS_LINES": "\n".join(vnext_topics.llms_lines(topics_public)) if topics_public else "",
        "TOPIC_SITEMAP_URLS": ([vnext_topics.TOPICS_BASE + "index.html"] + [vnext_topics.topic_url(t["id"]) for t in topics_public["topics"]]) if topics_public else [],
    }
    ov = []
    for g in groups:
        badge = g["status"]
        ov.append(f'<a class="root-tour-card" href="vnext/career.html#tours"><div class="rt-top"><span>{html.escape(g["key"])} · {html.escape(g["status"])}</span><span class="rt-count">{g["count"]} 场</span></div><h3>{html.escape(g["title"])}</h3><p>{html.escape(g["date_start"])} → {html.escape(g["date_end"])} · {g["city_count"]} 城 · {html.escape(g["status_note"])}</p></a>')
    toks["TOUR_OVERVIEW_HTML"] = "".join(ov)
    manifest = src.json("live/manifest.json")
    static_summary, static_nav, static_tours = career_static.render_tours(payload["tours"], manifest)
    toks.update(TOUR_STATIC_SUMMARY=static_summary, TOUR_STATIC_NAV=static_nav, TOUR_STATIC_GROUPS=static_tours)

    PAGE_JSONLD = {
        "index.html": ("WebPage", "低处的微光｜王晰人物资料馆"),
        "works.html": ("CollectionPage", "作品与声音｜低处的微光｜王晰人物资料馆"),
        "work-g007.html": ("WebPage", "G007《花儿为什么这样红》作品样板｜低处的微光｜王晰人物资料馆"),
        "career.html": ("CollectionPage", "舞台与岁月｜低处的微光｜王晰人物资料馆"),
        "people.html": ("WebPage", "众人眼中的王晰｜低处的微光｜王晰人物资料馆"),
        "research.html": ("WebPage", "研究室｜低处的微光｜王晰人物资料馆"),
        "search.html": ("WebPage", "档案检索｜低处的微光｜王晰人物资料馆"),
        "old-url-map.html": ("WebPage", "新旧 URL 对照｜低处的微光｜王晰人物资料馆"),
        "archive-index.html": ("CollectionPage", "新版资料馆索引｜低处的微光｜王晰人物资料馆"),
    }

    def render_template(path: Path, tokens: dict) -> str:
        t = path.read_text(encoding="utf-8")
        for k, v in tokens.items():
            t = t.replace("{{" + k + "}}", str(v))
        left = re.findall(r"\{\{[A-Z0-9_]+\}\}", t)
        if left:
            raise BuildError(f"模板 {path.name} 有未替换占位符: {sorted(set(left))[:5]}")
        return t

    def inject_jsonld(t: str, url: str, page_type: str, name: str, desc: str) -> str:
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": page_type, "@id": url + "#webpage", "url": url, "name": name, "description": desc, "inLanguage": "zh-CN", "isPartOf": {"@id": "https://wx409.github.io/#website"}, "about": {"@id": "https://wx409.github.io/#person"}},
            {"@type": "WebSite", "@id": "https://wx409.github.io/#website", "url": "https://wx409.github.io/", "name": "低处的微光｜王晰人物资料馆", "inLanguage": "zh-CN"},
            {"@type": "Person", "@id": "https://wx409.github.io/#person", "url": "https://wx409.github.io/", "name": "王晰", "jobTitle": "华语流行男低音歌手"},
        ]}
        block = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>\n"
        return t.replace("</head>", block + "</head>", 1)

    out = {}
    # VNext pages
    for name in PAGES:
        tpl_path = TEMPLATES / name
        if not tpl_path.exists():
            raise BuildError(f"缺少模板 {name}")
        t = render_template(tpl_path, toks)
        canon = f"https://wx409.github.io/vnext/{name}"
        if 'rel="canonical"' not in t:
            t = t.replace("</head>", f'<link rel="canonical" href="{canon}">\n</head>', 1)
        ptype, pname = PAGE_JSONLD[name]
        t = inject_jsonld(t, canon, ptype, pname, pname)
        out[f"vnext/{name}"] = t.encode("utf-8")
    # Reviewed static music topics (generated from the single public JSON; never from private case records)
    if topics_public:
        topic_outputs = vnext_topics.render_outputs(topics_public)
        try:
            vnext_topics.validate_rendered_outputs(topic_outputs, topics_public)
        except Exception as e:
            raise BuildError(f"公开专题页面校验失败: {e}")
        out.update(topic_outputs)
    if news_rows:
        out.update(vnext_news.render_outputs(news_doc))
    # Root entry
    root_html = render_template(TEMPLATES / "root_index.html", toks)
    root_ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": "https://wx409.github.io/#website", "url": "https://wx409.github.io/", "name": "低处的微光｜王晰人物资料馆", "description": root_description, "inLanguage": "zh-CN", "publisher": {"@id": "https://wx409.github.io/#person"}},
        {"@type": "Person", "@id": "https://wx409.github.io/#person", "url": "https://wx409.github.io/", "name": "王晰", "jobTitle": "华语流行男低音歌手", "description": "华语流行男低音歌手王晰的人物资料馆数字档案。"},
        {"@type": "CollectionPage", "@id": "https://wx409.github.io/#webpage", "url": "https://wx409.github.io/", "name": "低处的微光｜王晰人物资料馆", "description": root_description, "inLanguage": "zh-CN", "isPartOf": {"@id": "https://wx409.github.io/#website"}, "about": {"@id": "https://wx409.github.io/#person"}},
    ]}
    root_html = root_html.replace("</head>", '<script type="application/ld+json">' + json.dumps(root_ld, ensure_ascii=False, separators=(",", ":")) + "</script>\n</head>", 1)
    out["index.html"] = root_html.encode("utf-8")
    # assets / data
    # Normalize text newlines to LF so output hashes/outputs are identical on LF (archive) and CRLF (Windows checkout) trees.
    out["vnext/assets/vnext.css"] = (TEMPLATES / "assets/vnext.css").read_text(encoding="utf-8").encode("utf-8")
    out["vnext/assets/vnext.js"] = (TEMPLATES / "assets/vnext.js").read_text(encoding="utf-8").encode("utf-8")
    js = "/* generated by project_b/build_vnext.py — do not hand-edit */\nwindow.VNEXT = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    out["vnext/data/vnext_data.js"] = js.encode("utf-8")
    if topics_public:
        # Separate small search payload: keeps existing VNEXT data byte-stable and the single public topics source traceable.
        out["vnext/data/topics_search.js"] = (
            "/* generated by project_b/build_vnext.py from data/vnext/music_topics.json — do not hand-edit */\n"
            "window.VNEXT_TOPICS = " + json.dumps(topics_public, ensure_ascii=False, separators=(",", ":")) + ";\n"
        ).encode("utf-8")
    out["vnext/data/public_relations.json"] = pr_raw

    # sitemap / robots / llms
    sitemap = _updated_sitemap(out_root, toks, data_date)
    out["sitemap.xml"] = sitemap
    out["robots.txt"] = _updated_robots(out_root)
    out["llms.txt"] = _updated_llms(out_root, toks)
    # manifest (relative paths only)
    files_meta = []
    for rel, b in list(out.items()):
        files_meta.append({"path": rel, "bytes": len(b), "sha256": sha(b)})
    legacy = out_root / "legacy-home.html"
    if legacy.exists():
        files_meta.append({"path": "legacy-home.html", "bytes": legacy.stat().st_size, "sha256": sha(legacy.read_bytes())})
    manifest = {
        "schema": "vnext-build-manifest/1", "ok": True, "mode": mode, "data_updated": data_updated,
        "counts": payload["meta"]["counts"], "tour_split": {g["key"]: g["count"] for g in groups}, "status": status_predicate,
        "files": files_meta,
        "topics": ({"data_path": vnext_topics.PUBLIC_TOPICS_REL, "data_sha256": sha(topics_raw.replace(b"\r\n", b"\n")),
                    "stats": topics_stats, "pages": ["vnext/topics/index.html"] + [f'vnext/topics/{t["id"]}.html' for t in topics_public["topics"]]}
                   if topics_public else None),
        "news": ({"data_path": vnext_news.PUBLIC_REL, "data_sha256": sha(news_raw.replace(b"\r\n", b"\n")), "items": len(news_rows), "pages": [vnext_news.OUT_REL]} if news_rows else None),
        "note": "仅列相对路径；公开包不含机器路径、私有账号、未授权图片或音视频。失败时本文件与所有产物保持上一有效版本。",
    }
    out["data/vnext_build_manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode("utf-8")

    # ---------------- in-memory validation before ANY write ----------------
    c.add("root entry non-empty with markers", len(out["index.html"]) > 3000 and b"VNEXT-ROOT-ENTRY:START" in out["index.html"] and b"VNEXT-ROOT-ENTRY:END" in out["index.html"], len(out["index.html"]))
    c.add("root entry contains dynamic summary/status", summary_long.encode() in out["index.html"] and status_predicate.encode() in out["index.html"], status_predicate)
    for rel, b in out.items():
        c.add(f"non-empty output {rel}", len(b) > 0, len(b))
        if rel.endswith((".html", ".js", ".css", ".json", ".xml", ".txt")):
            try:
                txt = b.decode("utf-8")
            except Exception as e:
                raise BuildError(f"{rel} 不是有效 UTF-8: {e}")
            forbid = not rel.endswith("vnext_build_manifest.json")
            probs = vnext_public.scan_text(txt, forbidden_embeds=forbid)
            if probs:
                raise BuildError(f"公开产物扫描失败 {rel}: {probs[:3]}")
    # public_relations copy also separately scanned
    pr_probs = vnext_public.scan_text(pr_raw.decode("utf-8"))
    c.add("public_relations snapshot passes public scan", not pr_probs, str(pr_probs[:3]))
    # keep summary for caller / tests via env-less manifest; store checks in memory file only after success? no extra writes
    return out


def _updated_sitemap(out_root: Path, toks: dict, data_date: str) -> bytes:
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    path = out_root / "sitemap.xml"
    if path.exists():
        try:
            tree = ET.parse(path); root = tree.getroot()
        except Exception as e:
            raise BuildError(f"现有 sitemap.xml 无法解析，拒绝覆盖: {e}")
    else:
        root = ET.Element(f"{{{ns}}}urlset")
    if root.tag != f"{{{ns}}}urlset":
        raise BuildError("现有 sitemap.xml 根元素不是 urlset")
    def loc_of(u):
        el = u.find(f"{{{ns}}}loc")
        return el.text.strip() if el is not None and el.text else ""
    old_lastmod = {}
    for u in list(root):
        loc = loc_of(u)
        if not loc:
            continue
        lm = u.find(f"{{{ns}}}lastmod")
        if lm is not None and lm.text and lm.text.strip():
            old_lastmod[loc] = lm.text.strip()
    for u in list(root):
        loc = loc_of(u)
        rel = loc.replace("https://wx409.github.io/", "").lstrip("/")
        if not loc.startswith("https://wx409.github.io/"):
            root.remove(u)
            continue
        if loc in ("https://wx409.github.io/", "https://wx409.github.io/index.html") or rel.startswith("vnext/") or rel == "legacy-home.html":
            root.remove(u)
            continue
        # 只保留最终页面真实可索引、自指 canonical、非软跳转的条目（noindex 旧声学跳转页不提交）
        if not sitemap_policy.sitemap_entry_status(out_root, loc)["eligible"]:
            root.remove(u)
    def add(loc, pri, freq):
        u = ET.SubElement(root, f"{{{ns}}}url")
        ET.SubElement(u, f"{{{ns}}}loc").text = loc
        # 保留既有真实 lastmod（后续 update_sitemap_lastmod 按最终 git/工作区再校正），不用数据快照日覆盖
        ET.SubElement(u, f"{{{ns}}}lastmod").text = old_lastmod.get(loc) or datetime.date.today().isoformat()
        ET.SubElement(u, f"{{{ns}}}changefreq").text = freq
        ET.SubElement(u, f"{{{ns}}}priority").text = pri
    add("https://wx409.github.io/", "1.0", "weekly")
    for name in PAGES:
        add(f"https://wx409.github.io/vnext/{name}", "0.9" if name in ("index.html", "career.html") else "0.8", "weekly" if name in ("index.html", "career.html", "search.html") else "monthly")
    for loc in toks.get("TOPIC_SITEMAP_URLS", []):
        add(loc, "0.8", "weekly" if loc.endswith("/index.html") else "monthly")
    for loc in toks.get("NEWS_SITEMAP_URLS", []):
        add(loc, "0.8", "weekly")
    if (out_root / "legacy-home.html").exists():
        add("https://wx409.github.io/legacy-home.html", "0.6", "monthly")
    try:
        ET.indent(root, space="  ")
    except Exception:
        pass
    b = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
    try:
        ET.fromstring(b)
    except Exception as e:
        raise BuildError(f"生成的 sitemap.xml 解析失败: {e}")
    return b


def _updated_robots(out_root: Path) -> bytes:
    path = out_root / "robots.txt"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else ["# 欢迎所有搜索引擎与 AI 信息聚合器", "User-agent: *", "Allow: /"]
    lines = [l for l in lines if l.strip() != "Disallow: /vnext/"]
    if not any(l.strip() == "Allow: /vnext/" for l in lines):
        idx = next((i for i, l in enumerate(lines) if l.strip() == "Allow: /"), len(lines) - 1)
        lines.insert(idx + 1, "Allow: /vnext/")
    if not any(l.strip().lower().startswith("sitemap:") for l in lines):
        lines += ["", "Sitemap: https://wx409.github.io/sitemap.xml"]
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _updated_llms(out_root: Path, toks: dict) -> bytes:
    path = out_root / "llms.txt"
    old = path.read_text(encoding="utf-8") if path.exists() else "# 王晰 GEO 资料站\n"
    start, end = "<!-- VNEXT-LLMS:START -->", "<!-- VNEXT-LLMS:END -->"
    section = "\n".join([
        start,
        "## 新版资料馆：低处的微光｜王晰人物资料馆",
        "",
        f"- 根首页（新版入口）：https://wx409.github.io/",
        "- 新版资料馆入口：https://wx409.github.io/vnext/index.html",
        *([toks["TOPICS_LLMS_LINES"]] if toks.get("TOPICS_LLMS_LINES") else []),
        *([toks["NEWS_LLMS_LINES"]] if toks.get("NEWS_LLMS_LINES") else []),
        "- 作品与声音：https://wx409.github.io/vnext/works.html",
        "- 舞台与岁月 / 一至六巡展陈：https://wx409.github.io/vnext/career.html",
        "- G007 作品样板：https://wx409.github.io/vnext/work-g007.html",
        "- 众人眼中的王晰：https://wx409.github.io/vnext/people.html",
        "- 研究室：https://wx409.github.io/vnext/research.html",
        "- 档案检索：https://wx409.github.io/vnext/search.html",
        "- 新旧 URL 对照：https://wx409.github.io/vnext/old-url-map.html",
        "- 完整档案索引（旧版全部页面总入口）：https://wx409.github.io/archive-index.html",
        "- 旧版首页：https://wx409.github.io/legacy-home.html",
        "",
        f"新版公开数据（构建时动态计算，数据更新 {toks['DATA_UPDATED']}）：{toks['SUMMARY_LONG']}，覆盖 {toks['N_CITIES']} 城；{toks['STATUS_PREDICATE']}。",
        f"巡次拆分：{toks['TOUR_SPLIT']}。签唱会与其他有歌单演出单列，不计入巡演口径。",
        f"检索索引：{toks['SEARCH_SUMMARY']}。",
        "边界：新版不使用未获公开许可的照片，不内嵌音视频；G007 为 L1 编辑选题，独立复听 0，播放/版本/场次待核；现行声学只读 https://wx409.github.io/acoustic-v1.html 。旧版完整页面与全部旧 URL 保留在原地址，新版不覆盖。",
        end,
    ])
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if pat.search(old):
        new = pat.sub(lambda m: section, old, count=1)
    else:
        new = old.rstrip() + "\n\n" + section + "\n"
    return (new.rstrip() + "\n").encode("utf-8")


def _write_atomic(out_root: Path, out: dict) -> None:
    out_root.mkdir(parents=True, exist_ok=True)
    temp_dir = out_root / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    lock = temp_dir / "vnext_write.lock"
    # Cross-process build mutex: only one builder may stage/replace a given output root at a time.
    deadline = time.monotonic() + float(os.environ.get("WX409_VNEXT_LOCK_TIMEOUT", "10"))
    lock_fd = None
    owns_lock = False
    try:
        while True:
            try:
                lock_fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                owns_lock = True
                os.write(lock_fd, f"pid={os.getpid()} at={datetime.datetime.now().isoformat(timespec='seconds')}\n".encode("utf-8"))
                break
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise BuildError(f"另一个 build_vnext 正在写入（锁 {lock.name} 未释放），本次放弃")
                time.sleep(0.05)
            except Exception as e:
                raise BuildError(f"无法获取构建写锁 {lock.name}: {e}")
        staged = []
        backup_dir = None
        backup_map = {}
        replaced = []
        keep_backup = False
        try:
            # 1) stage all temp files and verify bytes before touching any live output
            for rel, b in out.items():
                p = out_root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(p.name + ".vnext.tmp")
                tmp.write_bytes(b)
                if tmp.stat().st_size != len(b) or tmp.read_bytes() != b:
                    raise BuildError(f"staged output verification failed: {rel}")
                staged.append((rel, tmp, p))
            # 2) full pre-commit backup of every existing target (byte-verified) before any os.replace
            backup_dir = Path(tempfile.mkdtemp(prefix="vnext_rollback_", dir=str(temp_dir)))
            for idx, (rel, tmp, p) in enumerate(staged, 1):
                if p.exists():
                    if not p.is_file():
                        raise BuildError(f"existing output target is not a regular file: {rel}")
                    bkp = backup_dir / f"b{idx:04d}.bak"
                    shutil.copy2(p, bkp)
                    if bkp.read_bytes() != p.read_bytes():
                        raise BuildError(f"pre-commit backup verification failed: {rel}")
                    backup_map[idx] = bkp
                else:
                    backup_map[idx] = None
            # 3) sequential os.replace with rollback on any mid-commit failure (including injected test failure)
            fail_on = int(os.environ.get("WX409_VNEXT_TEST_FAIL_REPLACE", "0") or 0)
            commit_idx = 0
            try:
                for idx, (rel, tmp, p) in enumerate(staged, 1):
                    commit_idx = idx
                    if fail_on and idx == fail_on:
                        raise OSError(f"injected replace failure at #{idx}: {rel}")
                    os.replace(str(tmp), str(p))
                    replaced.append((idx, p))
            except Exception as commit_err:
                rollback_errors = []
                for idx, p in reversed(replaced):
                    bkp = backup_map.get(idx)
                    rb_tmp = p.with_name(p.name + ".vnext.rollback.tmp")
                    try:
                        if bkp is not None:
                            rb_tmp.write_bytes(bkp.read_bytes())
                            os.replace(str(rb_tmp), str(p))
                            if p.read_bytes() != bkp.read_bytes():
                                raise OSError("restored bytes differ from backup")
                        else:
                            if p.exists():
                                p.unlink()
                    except Exception as re_err:
                        rollback_errors.append(f"{p.name}: {re_err}")
                    finally:
                        try:
                            if rb_tmp.exists():
                                rb_tmp.unlink()
                        except Exception:
                            pass
                if rollback_errors:
                    # keep backup_dir for manual recovery if rollback itself failed
                    keep_backup = True
                    raise BuildError(f"写入中途失败且回滚不完整: {commit_err}; rollback_errors={rollback_errors[:3]}; 备份保留在 {backup_dir}") from commit_err
                raise BuildError(f"写入第 {commit_idx} 个产物失败；已从备份逐字节回滚 {len(replaced)} 个已替换产物，上一有效版本保持: {commit_err}") from commit_err
            except BaseException:
                # KeyboardInterrupt/SystemExit mid-commit also goes through rollback above only for Exception; handle explicitly
                rollback_errors = []
                for idx, p in reversed(replaced):
                    bkp = backup_map.get(idx)
                    rb_tmp = p.with_name(p.name + ".vnext.rollback.tmp")
                    try:
                        if bkp is not None:
                            rb_tmp.write_bytes(bkp.read_bytes())
                            os.replace(str(rb_tmp), str(p))
                        elif p.exists():
                            p.unlink()
                    except Exception as re_err:
                        rollback_errors.append(f"{p.name}: {re_err}")
                    finally:
                        try:
                            if rb_tmp.exists(): rb_tmp.unlink()
                        except Exception:
                            pass
                if rollback_errors:
                    keep_backup = True
                    raise BuildError(f"写入被中断且回滚不完整: {rollback_errors[:3]}; 备份保留在 {backup_dir}")
                raise
        finally:
            # remove any staged/rollback temp files; keep backup only on incomplete-rollback error path
            for rel, tmp, p in staged:
                for candidate in (tmp, p.with_name(p.name + ".vnext.rollback.tmp")):
                    try:
                        if candidate.exists():
                            candidate.unlink()
                    except Exception:
                        pass
            if backup_dir is not None and backup_dir.exists() and not keep_backup:
                shutil.rmtree(backup_dir, ignore_errors=True)
    finally:
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except Exception:
                pass
        if owns_lock:
            try:
                if lock.exists():
                    lock.unlink()
            except Exception:
                pass
    print(f"[VNEXT][OK] mode={os.environ.get('VNEXT_MODE','production')} files={len(out)} root={out_root.name}")


if __name__ == "__main__":
    raise SystemExit(main())
