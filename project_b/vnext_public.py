# -*- coding: utf-8 -*-
"""Public-output guard for the VNext museum (shared by build_vnext.py and audit_vnext_public.py).

Only reviewed public fields, generic source names/dates and public URLs are allowed in the published
VNext product. Machine paths, private archive/account handles, unauthorized images and embeds are rejected.
"""
from __future__ import annotations
import re
from pathlib import Path

ALLOWED_AT_HANDLES = {
    "王晰",  # public artist handle only; generated copy strips other @mentions
    # JSON-LD keywords
    "context", "graph", "type", "id", "value", "language", "list",
    # CSS at-rules
    "media", "supports", "keyframes", "import", "font-face", "charset", "namespace", "page",
}
MACHINE_PATH_PATTERNS = [
    (r"[A-Za-z]:\\", "Windows drive path with backslash"),
    (r"[A-Za-z]:/(?!/)", "Windows drive path with slash"),
    (r"\\\\[A-Za-z0-9_.-]+\\", "UNC path"),
    (r"(?:^|[\s\"'<(])/(?:Users|home|mnt|private|var/folders)/", "POSIX user/home path"),
    (r"%TEMP%|%APPDATA%|%USERPROFILE%", "Windows environment path"),
    (r"file://", "local file URL"),
]
PRIVATE_TOKENS = [
    "私有工具", "私有\\", "私有/", "weibo_archive", "weibo_merged", "xhs_archive", "weibo_proxy",
    "comments.db", "radio_cookie", "radio_proxy.py", "qqmusic.txt", "secrets.bat", "cookie.json",
    "weixin_cookie", "bilibili_cookies", "xiaohongshu_cookie", "wb.txt", "douyin_cookie", "qqmusic_cookie",
    "E:\\wx", "D:\\wx409", "C:\\Users", ".dsh/secrets", "\\_work\\", "/_work/",
]
AT_RE = re.compile(r"@([A-Za-z0-9_\-\u4e00-\u9fff]{2,})")
EMBED_PATTERNS = [
    (r"<img\b", "img element"), (r"<picture\b", "picture element"), (r"<audio\b", "audio element"),
    (r"<video\b", "video element"), (r"<iframe\b", "iframe element"), (r"data:image/", "embedded image data URI"),
    (r"data:audio/", "embedded audio data URI"), (r"data:video/", "embedded video data URI"),
]
PRODUCT_SUFFIXES = {".html", ".js", ".css", ".json", ".txt", ".xml", ".md"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".mp3", ".wav", ".flac", ".m4a", ".mp4", ".mov", ".mkv", ".ogg", ".opus", ".pdf"}


def scan_text(text: str, *, forbidden_embeds: bool = True) -> list[str]:
    problems: list[str] = []
    for pat, label in MACHINE_PATH_PATTERNS:
        m = re.search(pat, text)
        if m:
            # Ignore normal https:// URLs when checking the slash drive pattern (already excluded by lookahead)
            problems.append(f"{label}: {m.group(0)[:60]!r}")
    for tok in PRIVATE_TOKENS:
        if tok in text:
            problems.append(f"private token: {tok}")
    for m in AT_RE.finditer(text):
        handle = m.group(1)
        if handle not in ALLOWED_AT_HANDLES:
            # allow e-mails in generic contact text? none expected in public VNext product
            problems.append(f"non-allowlisted @handle: @{handle}")
    if forbidden_embeds:
        for pat, label in EMBED_PATTERNS:
            if re.search(pat, text, re.I):
                problems.append(f"forbidden embed: {label}")
    return problems


def collect_vnext_product(root: Path) -> list[Path]:
    """Files that make up the public VNext product in a built site root."""
    root = Path(root)
    out = [root / "index.html"]
    vdir = root / "vnext"
    if vdir.exists():
        out += sorted(p for p in vdir.rglob("*") if p.is_file())
    for rel in ("data/vnext_build_manifest.json", "data/vnext/music_topics.json", "data/vnext/news_archive.json", "sitemap.xml", "llms.txt", "robots.txt"):
        p = root / rel
        if p.exists():
            out.append(p)
    return [p for p in out if p.exists()]


def scan_product(root: Path) -> dict:
    """Return {ok, files_scanned, binaries, problems:[{path,problem}]} for the public VNext product."""
    root = Path(root)
    problems = []
    files = collect_vnext_product(root)
    binaries = []
    scanned = 0
    for p in files:
        rel = p.relative_to(root).as_posix()
        if p.suffix.lower() in BINARY_SUFFIXES:
            binaries.append(rel)
            problems.append({"path": rel, "problem": "binary image/audio/video/pdf is not allowed in VNext public product"})
            continue
        if p.suffix.lower() not in PRODUCT_SUFFIXES:
            print("[vnext-public] note: checking unexpected text suffix:", rel)
        try:
            text = p.read_text(encoding="utf-8")
        except Exception as e:
            problems.append({"path": rel, "problem": f"not valid UTF-8 text: {e}"})
            continue
        scanned += 1
        # manifest is a machine-readable index; embed patterns do not apply
        forbid = not rel.endswith("vnext_build_manifest.json")
        for pr in scan_text(text, forbidden_embeds=forbid):
            problems.append({"path": rel, "problem": pr})
    return {"ok": not problems, "files_scanned": scanned, "binary_files": binaries, "problems": problems, "checked_globs": ["index.html", "vnext/**", "data/vnext_build_manifest.json", "data/vnext/music_topics.json", "data/vnext/news_archive.json", "sitemap.xml", "llms.txt", "robots.txt"]}


if __name__ == "__main__":
    import argparse, json, sys
    ap = argparse.ArgumentParser(description="Scan a built site root for the VNext public product")
    ap.add_argument("root")
    args = ap.parse_args()
    r = scan_product(Path(args.root).resolve())
    print(json.dumps(r, ensure_ascii=False, indent=1))
    raise SystemExit(0 if r["ok"] else 1)
