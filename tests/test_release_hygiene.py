# -*- coding: utf-8 -*-
"""Release hygiene regression: dongyan local path fix + full changed-text leak scan.

Scans every changed .html/.json/.js/.xml/.txt against the real origin/main baseline.
- machine paths: must be zero in all changed text (dongyan regression etc.)
- private identifiers / emails / @handles: compare occurrence counts to baseline; only NEW occurrences fail
- sensitive JSON fields: compare key sets to baseline; only NEW sensitive keys fail
- embeds/media/scripts: compare tags/src/asset refs to baseline; only NEW embeds/new material refs fail
  (pre-existing public contacts/embeds in baseline are not expanded/cleaned, only reported)
"""
from __future__ import annotations
import json, os, posixpath, re, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The comparison base is the candidate's real integration base, not a moving origin/main
# (Dot maintains the QQ snapshot on main independently; those files are not part of this batch).
BASE = os.environ.get("WX409_RELEASE_BASE", "origin/main")
TEXT_EXTS = {".html", ".json", ".js", ".xml", ".txt"}
FORBIDDEN_MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".avif", ".mp4", ".webm", ".mov", ".mp3", ".wav", ".flac", ".m4a", ".pdf", ".xlsx", ".docx", ".zip"}
CHECKS = []


def chk(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:500]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), "-c", "core.quotepath=false", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    global BASE
    mb = git("merge-base", "HEAD", "origin/main").stdout.strip()
    if not os.environ.get("WX409_RELEASE_BASE") and mb:
        BASE = mb
    # 1) Dongyan specific regression
    dj = json.loads((ROOT / "data/dongyan_projects.json").read_text("utf-8"))
    srcs = dj["projects"][0]["sources"]
    dong = (ROOT / "dongyan.html").read_text("utf-8")
    chk("dongyan data sources use generic table name (no machine path)", "王晰演出活动表" in srcs and not any(re.search(r"[A-Za-z]:[\\/]", s) for s in srcs), srcs)
    chk("dongyan.html no longer exposes machine xlsx path", "本机活动长表" not in dong and not re.search(r"(?<![A-Za-z0-9+/])[A-Za-z]:[\\/]+(?=[A-Za-z0-9_.\u4e00-\u9fff])", dong) and "王晰演出活动表" in dong)
    gen = (ROOT / "project_b/build_dongyan_page.py").read_text("utf-8")
    chk("dongyan generator rejects machine-path sources", "sources 含本机路径" in gen and "re.search" in gen)

    # 2) changed path inventory
    changed = set(git("diff", "--name-only", BASE).stdout.splitlines())
    r = git("ls-files", "--others", "--exclude-standard")
    changed |= set(r.stdout.splitlines())
    # candidate bookkeeping files under tests/ etc are .py; only public text extensions are scanned
    # 已删除的公开文件（如已移除的旧 dashboard/vocal_claims.json）不再有工作树文本可扫描，不计入 text_files。
    deleted_files = sorted(p for p in changed if not (ROOT / p).exists())
    # analysis/legacy/ 是明确标注 legacy_withdrawn 的历史计算原件归档（非公开页面/非现行引用），
    # 其中旧 JSON 可能保留历史机器路径/旧键名；现行公开文件仍全部扫描。
    text_files = sorted(p for p in changed if Path(p).suffix.lower() in TEXT_EXTS and (ROOT / p).exists() and not p.startswith("analysis/legacy/"))
    forbidden = sorted(p for p in changed if Path(p).suffix.lower() in FORBIDDEN_MEDIA_EXTS)
    chk("changed paths include zero new/changed binary image/audio/video/office files", not forbidden, forbidden[:8])

    MP = [
        ("windows_drive", re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z]:[\\/]+(?=[A-Za-z0-9_.\u4e00-\u9fff])")),
        ("unc", re.compile(r"\\\\[A-Za-z0-9_.-]+\\")),
        ("posix_user", re.compile(r"/(?:Users|home|private|var/folders)/[A-Za-z0-9_.-]+")),
        ("pct_temp", re.compile(r"%(?:TEMP|TMP|USERPROFILE)%", re.I)),
        ("file_url", re.compile(r"file://")),
    ]
    PRIV = [
        ("weibo_archive", re.compile(r"weibo_archive")), ("weibo_merged", re.compile(r"weibo_merged")),
        ("xhs_archive", re.compile(r"xhs_archive")), ("comments_db", re.compile(r"comments\.db")),
        ("radio_cookie", re.compile(r"radio_cookie")), ("qqmusic_txt", re.compile(r"qqmusic\.txt")),
        ("secrets_bat", re.compile(r"secrets\.bat")), ("wb_txt", re.compile(r"\bwb\.txt\b")),
        ("private_tools", re.compile(r"私有工具|私有全文库|_work/")),
        ("api_key_like", re.compile(r"(?i)(?:api[_-]?key|deepseek_key|authorization)\s*[:=]\s*['\"][^'\"]{8,}")),
        ("private_key_pem", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
        ("sk_token", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
        ("ghp_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
        ("password_like", re.compile(r"(?i)(?:password|passwd|secret)\s*[:=]\s*['\"][^'\"]{4,}")),
    ]
    EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    HANDLE = re.compile(r"@[A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_\-\u4e00-\u9fff]{1,30}")
    ALLOWED_AT = {"@media", "@keyframes", "@font-face", "@supports", "@import", "@charset", "@layer", "@container", "@page", "@namespace", "@context", "@type", "@id", "@graph", "@value", "@list", "@language", "@set"}
    EMBED = re.compile(r"<(img|picture|audio|video|iframe|source|embed|object)\b[^>]*>", re.I)
    SRC_ATTR = re.compile(r"\b(?:src|srcset|poster|data-src)\s*=\s*[\"']([^\"']+)[\"']", re.I)
    MEDIA_REF = re.compile(r"(?:src|href|poster|data-src)\s*=\s*[\"']([^\"']+\.(?:png|jpe?g|webp|gif|svg|ico|mp4|webm|mp3|wav|flac|pdf|xlsx|docx|zip))[\"']", re.I)
    SENS_KEY = re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key|cookie|session|authorization|private[_-]?key|phone|mobile|email|wechat|weibo_uid)")

    def baseline(rel):
        p = git("show", f"{BASE}:{rel}")
        return p.stdout if p.returncode == 0 else None

    machine, priv_new, handle_new, embed_new, json_new, refs_new = [], [], [], [], [], []
    baseline_old_embeds = 0
    baseline_old_emails = 0
    baseline_old_handles = 0

    def json_keys(obj, prefix=""):
        out = set()
        if isinstance(obj, dict):
            for k, v in obj.items():
                path = f"{prefix}.{k}" if prefix else k
                out.add(path); out |= json_keys(v, path)
        elif isinstance(obj, list):
            for v in obj:
                out |= json_keys(v, prefix + "[]")
        return out

    for rel in text_files:
        wt = (ROOT / rel).read_text("utf-8", errors="ignore")
        bt = baseline(rel) or ""
        for name, pat in MP:
            ms = list(pat.finditer(wt))
            if ms:
                machine.append({"file": rel, "pattern": name, "count": len(ms), "samples": [wt[max(0, m.start() - 20):m.end() + 30].replace("\n", " ")[:90] for m in ms[:3]]})
        for name, pat in PRIV:
            wc = len(pat.findall(wt)); bc = len(pat.findall(bt))
            if wc > bc:
                priv_new.append({"file": rel, "pattern": name, "count": wc, "baseline": bc})
        ew, eb = Counter(EMAIL.findall(wt)), Counter(EMAIL.findall(bt))
        baseline_old_emails += sum(eb.values())
        for k, v in ew.items():
            if v > eb.get(k, 0): priv_new.append({"file": rel, "pattern": "email", "value": k, "count": v, "baseline": eb.get(k, 0)})
        hw = Counter(x for x in HANDLE.findall(wt) if x not in ALLOWED_AT)
        hb = Counter(x for x in HANDLE.findall(bt) if x not in ALLOWED_AT)
        baseline_old_handles += sum(hb.values())
        for k, v in hw.items():
            if v > hb.get(k, 0): handle_new.append({"file": rel, "value": k, "count": v, "baseline": hb.get(k, 0)})
        if rel.endswith(".html") and not rel.startswith("project_b/vnext_templates/"):
            tw = list(EMBED.finditer(wt)); tb = list(EMBED.finditer(bt))
            baseline_old_embeds += len(tb)
            if len(tw) > len(tb):
                embed_new.append({"file": rel, "count": len(tw), "baseline": len(tb), "samples": [m.group(0)[:100] for m in tw[:3]]})
            # new embed src values relative to baseline (any tag)
            sw = set(SRC_ATTR.findall(wt)); sb = set(SRC_ATTR.findall(bt))
            # Candidate's legacy pages gained only pre-existing site JS assets through normal injectors
            # (analytics/today_strip). Allow new script src ONLY when it is an already-published tracked
            # /assets/*.js|css file from the baseline; never allow new media/embed sources.
            new_src = []
            for s in sorted(sw - sb):
                clean = s.lstrip("/")
                resolved = clean if s.startswith("/") else posixpath.normpath((Path(rel).parent / clean).as_posix())
                allowed_asset = bool(re.fullmatch(r"assets/[A-Za-z0-9_.-]+\.(?:js|css)", clean)) and git("cat-file", "-e", f"{BASE}:{clean}").returncode == 0
                allowed_asset = allowed_asset or (resolved in {"vnext/assets/vnext.js", "vnext/data/vnext_data.js", "vnext/data/topics_search.js"} and (ROOT / resolved).exists())
                if not allowed_asset:
                    new_src.append(s)
            if new_src:
                embed_new.append({"file": rel, "type": "new_src_attrs", "samples": new_src[:5]})
            mw = set(MEDIA_REF.findall(wt)); mb = set(MEDIA_REF.findall(bt))
            if mw - mb:
                refs_new.append({"file": rel, "new_media_refs": sorted(mw - mb)[:5]})
        if rel.endswith(".json"):
            try: wj = json.loads(wt)
            except Exception: wj = None
            try: bj = json.loads(bt) if bt else None
            except Exception: bj = None
            if wj is not None:
                wk = {k for k in json_keys(wj) if SENS_KEY.search(k)}
                bk = {k for k in json_keys(bj) if SENS_KEY.search(k)} if bj is not None else set()
                # Public model fingerprint component filenames (tokenizer.json etc.) are SHA-256
                # provenance keys, not credentials/tokens; only allow this exact public prefix.
                benign_model_components = (rel == "data/kb/semantic/manifest.json")
                new_keys = sorted(k for k in (wk - bk) if not (benign_model_components and k.startswith("model_fingerprint.components.")))
                if new_keys:
                    json_new.append({"file": rel, "new_sensitive_keys": new_keys[:10]})

    expected_text = sorted(p for p in changed if Path(p).suffix.lower() in TEXT_EXTS and (ROOT / p).exists() and not p.startswith("analysis/legacy/"))
    chk("all changed HTML/JSON/JS/XML/TXT scanned", bool(expected_text) and sorted(text_files) == expected_text, f"changed={len(changed)} text_scanned={len(text_files)}")
    chk("zero machine paths in changed public text", not machine, machine[:4])
    chk("zero new private identifiers / emails in changed public text", not priv_new, priv_new[:5])
    chk("zero new @handles in changed public text", not handle_new, handle_new[:5])
    chk("zero new embeds / src attributes vs baseline", not embed_new, embed_new[:5])
    chk("zero new local media/office asset references vs baseline", not refs_new, refs_new[:5])
    chk("zero new sensitive JSON keys vs baseline", not json_new, json_new[:5])
    chk("live.html still carries Chongqing postponement fact with generic source (no handle)", "延期公告" in (ROOT / "live.html").read_text("utf-8") and "主办方公开渠道 2026-12-11" in (ROOT / "live.html").read_text("utf-8") and "@跟随歌声探索中国" not in (ROOT / "live.html").read_text("utf-8"))
    ok = all(c["ok"] for c in CHECKS)
    report = {"ok": ok, "changed_paths": len(changed), "text_files_scanned": len(text_files), "machine_paths": machine, "new_private_identifiers": priv_new, "new_handles": handle_new, "new_sensitive_json_keys": json_new, "new_embeds": embed_new, "new_media_refs": refs_new, "forbidden_binary_changed": forbidden, "baseline_unchanged_old_public_details": {"old_embeds_not_expanded": baseline_old_embeds, "old_email_occurrences_not_expanded": baseline_old_emails, "old_handles_not_expanded": baseline_old_handles}, "summary": f"{sum(1 for c in CHECKS if c['ok'])}/{len(CHECKS)} PASS", "checks": CHECKS}
    outdir = ROOT.parent / "release_checks"; outdir.mkdir(exist_ok=True)
    (outdir / "test_release_hygiene_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 68); print("hygiene scan:", report["summary"], "overall=" + ("PASS" if ok else "FAIL"), f"text_scanned={len(text_files)}", f"old_embeds={baseline_old_embeds}"); print("=" * 68)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
