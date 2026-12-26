"""Independent-owner files are never CORE outputs."""
import json
from pathlib import Path

IMMUTABLE = tuple("dashboard/"+x for x in (
    "index.html","dashboard_data.json","dashboard_lite.json","dashboard_view.json",
    "dashboard_summary.json","llms.txt","search_engine.js","echarts.min.js",
    "analysis-v2.html","monthly.html","index-snapshot.html")) + (
    "data/qq_index_live.json","data/qq_index_live_history.jsonl",
    "data/qq_index_snapshot_status.json","tools/install_tasks.ps1")

def fingerprint(root):
    from hashlib import sha256
    result = {}
    for rel in IMMUTABLE:
        f = root/rel
        if f.is_symlink() or not f.resolve().is_relative_to(root.resolve()):
            raise SystemExit("unsafe target "+rel)
        result[rel] = sha256(f.read_bytes()).hexdigest() if f.exists() else None
    return result

def unchanged(root, original):
    now = fingerprint(root)
    drift = sorted(k for k in now if now[k] != original[k])
    if drift:
        raise SystemExit("owner changed during CORE; preserve and recheck: "+str(drift))

def write_content(path, data):
    if path.exists():
        prior = json.loads(path.read_text("utf8"))
        if prior == dict(data, generated_at=prior.get("generated_at")):
            return
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")

def legacy_expected(previous, blocks, banner):
    """Update only the three declared facts blocks and add the exact safety notice.

    All other archival page content must retain its HEAD bytes (LF-normalized).
    Any substantive correction outside these boundaries needs a reviewed commit.
    """
    from inject_index_facts import (M_TOUR_START, M_TOUR_END, M_NOTE_START,
        M_NOTE_END, M_LU_START, M_LU_END, inject)
    t = previous
    for key, start, end in (("tour", M_TOUR_START, M_TOUR_END),
                            ("note", M_NOTE_START, M_NOTE_END),
                            ("lu", M_LU_START, M_LU_END)):
        if t.count(start) != 1 or t.count(end) != 1 or t.index(start) >= t.index(end):
            raise SystemExit("legacy facts markers invalid: " + key)
        t, _ = inject(t, blocks[key], start, end, r"(?!)")
    if 'id="acoustic-review-20261220"' not in t:
        import re
        t, n = re.subn(r'(<body[^>]*>)', lambda m: m.group(1)+"\n"+banner, t, count=1, flags=re.S)
        if n != 1:
            raise SystemExit("legacy body missing")
    return t


def validate(root, changed):
    if "legacy-home.html" in changed:
        import subprocess
        from inject_index_facts import build
        from acoustic_review_sanitize import BANNER
        old = subprocess.check_output(["git", "-C", str(root), "show", "HEAD:legacy-home.html"]).decode("utf8").replace("\r\n", "\n")
        expected = legacy_expected(old, build(), BANNER)
        if (root/"legacy-home.html").read_text("utf8") != expected:
            raise SystemExit("legacy archive changed outside exact generated facts / safety notice")
    if "data/music-index.md" in changed:
        from build_music_index import build_md
        source = json.loads((root/"dashboard/dashboard_data.json").read_text("utf8"))
        if (root/"data/music-index.md").read_text("utf8") != build_md(source):
            raise SystemExit("music index mismatch")
    if "sitemap.txt" in changed:
        from build_sitemap_text import build
        if (root/"sitemap.txt").read_bytes().replace(b"\r\n",b"\n") != build(root,(root/"sitemap.xml").read_text("utf8")).encode():
            raise SystemExit("sitemap mismatch")
