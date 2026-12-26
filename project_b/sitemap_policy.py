#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收录资格与 canonical 单一策略（2026-12-24 indexing fix）。

sitemap / lastmod / IndexNow / 审计共用同一判定：
  - HTML 页面必须存在、无 meta robots noindex、无 meta refresh 软跳转、
    有且仅有一条 canonical，且 canonical 归一化后等于页面自身 URL；
  - URL 编码差异（中文 percent-encoded vs raw）与目录 index 别名（/x/ vs /x/index.html）归一化后等价；
  - noindex / 软跳转 / canonical 反指旧页都不进入 sitemap、不进入 IndexNow 目标；
  - 旧根路径跳转页保持可访问（不会被本模块删除或改写），只修复 stories/ 与 share/ 真实页的 canonical/URL 字段。
"""
from __future__ import annotations

import html as _html
import posixpath
import re
import urllib.parse
from pathlib import Path

SITE = "https://wx409.github.io/"
HOST = "wx409.github.io"
SITE_NO_SLASH = SITE.rstrip("/")
ALLOWED_NON_HTML = frozenset({"data/calibers.md", "data/kb/kb_digest.md", "llms.txt"})
INTERNAL_PREFIXES = ("project_b/", "tools/", "temp/", "docs/", ".git/", "analysis/", ".github/")
BOT_META_NAMES = frozenset({"robots", "googlebot", "bingbot", "googlebot-news", "bingbot-news", "adsbot-google", "msnbot"})

_TAG_RE = re.compile(r"<(meta|link)\b[^>]*>", re.I)
_ATTR_RE = re.compile(r'([\w-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', re.I)
_URL_BLOCK_RE = re.compile(r"[ \t]*<url>.*?</url>\r?\n?", re.S)
_LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def _attrs(tag: str) -> dict:
    out = {}
    for m in _ATTR_RE.finditer(tag):
        out[m.group(1).lower()] = _html.unescape(m.group(2) or m.group(3) or m.group(4) or "")
    return out


def head(t: str) -> str:
    i = t.find("</head>")
    return t[:i] if i > 0 else t[:5000]


def robots_noindex(t: str) -> bool:
    for m in _TAG_RE.finditer(head(t)):
        if m.group(1).lower() != "meta":
            continue
        a = _attrs(m.group(0))
        name = a.get("name", "").lower().strip()
        if name in BOT_META_NAMES or name.endswith("bot"):
            content = a.get("content", "").lower()
            if "noindex" in content or "none" in content:
                return True
    return False


def refresh_target(t: str):
    """返回 (是否有 refresh, 解析后的站内相对目标或 None)。"""
    found = False
    target = None
    for m in _TAG_RE.finditer(head(t)):
        if m.group(1).lower() != "meta":
            continue
        a = _attrs(m.group(0))
        if a.get("http-equiv", "").lower() == "refresh":
            found = True
            mm = re.search(r"url\s*=\s*['\"]?([^'\";\s>]+)", a.get("content", ""), re.I)
            if mm:
                target = mm.group(1)
            break
    return found, target


def canonical_hrefs(t: str) -> list[str]:
    out = []
    for m in _TAG_RE.finditer(head(t)):
        if m.group(1).lower() != "link":
            continue
        a = _attrs(m.group(0))
        rels = (a.get("rel") or "").lower().split()
        if "canonical" in rels and a.get("href"):
            out.append(a["href"].strip())
    return out


def url_identity(path_or_url: str) -> str:
    """归一化路径身份：解码、去首斜杠、目录/ index.html 等价；不跨站。"""
    p = urllib.parse.urlsplit(path_or_url).path if "://" in path_or_url else path_or_url
    p = urllib.parse.unquote(p or "")
    p = p.replace("\\", "/")
    is_dir = p.endswith("/")
    p = posixpath.normpath("/" + p.lstrip("/"))
    p = p.lstrip("/")
    if p in ("", "."):
        p = "index.html"
    elif is_dir or p.endswith("/"):
        p = p.rstrip("/") + "/index.html"
    return p


def _strict_site_url(url: str):
    """严格站点 URL：仅 https://wx409.github.io，禁止 query/fragment/端口/userinfo/反斜杠/编码斜杠。"""
    try:
        sp = urllib.parse.urlsplit((url or "").strip())
        _ = sp.port  # 非法端口会抛 ValueError
    except Exception:
        return None
    if sp.scheme != "https" or sp.netloc != HOST:
        return None
    if sp.query or sp.fragment or sp.username or sp.password or sp.port is not None:
        return None
    if not sp.path.startswith("/") or "\\" in sp.path:
        return None
    low = sp.path.lower()
    if "%2f" in low or "%5c" in low or "%2e" in low:
        return None
    return sp


def loc_to_rel(loc: str):
    """站点 URL → 仓库相对 POSIX 路径；外域/非法返回 None。"""
    sp = urllib.parse.urlsplit((loc or "").strip())
    if sp.scheme not in ("http", "https") or sp.netloc.lower() != HOST:
        return None
    p = urllib.parse.unquote(sp.path or "/")
    if p.startswith("/"):
        p = p[1:]
    if p == "" or p.endswith("/"):
        p += "index.html"
    p = posixpath.normpath(p)
    if p.startswith("../") or p == "..":
        return None
    return p


def html_page_status(root: Path, rel: str) -> dict:
    root = Path(root)
    rel = rel.replace("\\", "/").lstrip("/")
    if any(rel == p.rstrip("/") or rel.startswith(p) for p in INTERNAL_PREFIXES) or rel.lower() == "sitemap.xml":
        return {"eligible": False, "reason": "内部路径/sitemap 自身不收录: " + rel, "canonical": None}
    p = root / rel
    if not p.is_file():
        return {"eligible": False, "reason": "文件不存在", "canonical": None}
    try:
        t = p.read_text(encoding="utf-8", errors="ignore")
    except OSError as e:
        return {"eligible": False, "reason": "无法读取: %s" % e, "canonical": None}
    if robots_noindex(t):
        return {"eligible": False, "reason": "noindex", "canonical": None}
    has_refresh, refresh_to = refresh_target(t)
    if has_refresh:
        return {"eligible": False, "reason": "meta refresh 软跳转", "canonical": None}
    cans = canonical_hrefs(t)
    if not cans:
        return {"eligible": False, "reason": "缺少 canonical", "canonical": None}
    if len(cans) != 1:
        return {"eligible": False, "reason": "重复/多条 canonical（%d 条）" % len(cans), "canonical": None}
    href = cans[0]
    sp = _strict_site_url(href)
    if sp is None:
        return {"eligible": False, "reason": "canonical 不在严格站点白名单（https/无 query/fragment）: " + href, "canonical": None}
    absolute = urllib.parse.urlunsplit(("https", HOST, sp.path, "", ""))
    if url_identity(sp.path) != url_identity(rel):
        return {"eligible": False, "reason": "canonical 非自指: " + absolute, "canonical": absolute}
    return {"eligible": True, "reason": "ok", "canonical": absolute}


def sitemap_entry_status(root: Path, loc: str) -> dict:
    """sitemap 条目资格：严格 https 站点 URL；HTML 可索引自指 canonical；非 HTML 仅明确三文本白名单。"""
    sp = _strict_site_url(loc)
    if sp is None:
        return {"eligible": False, "reason": "非严格 https://wx409.github.io/（或含 query/fragment/端口/外部/内部编码）", "rel": None, "canonical": None}
    rel = loc_to_rel(loc)
    if not rel:
        return {"eligible": False, "reason": "非法路径", "rel": None, "canonical": None}
    if any(rel == p.rstrip("/") or rel.startswith(p) for p in INTERNAL_PREFIXES):
        return {"eligible": False, "reason": "内部路径不收录: " + rel, "rel": rel, "canonical": None}
    if rel.lower() == "sitemap.xml":
        return {"eligible": False, "reason": "sitemap 自身不列入", "rel": rel, "canonical": None}
    p = Path(root) / rel
    if not p.is_file():
        return {"eligible": False, "reason": "文件不存在", "rel": rel, "canonical": None}
    if p.suffix.lower() == ".html":
        st = html_page_status(root, rel)
        return {**st, "rel": rel}
    if rel in ALLOWED_NON_HTML:
        return {"eligible": True, "reason": "站点级白名单文本", "rel": rel, "canonical": None}
    return {"eligible": False, "reason": "非 HTML 不在三文本白名单: " + rel, "rel": rel, "canonical": None}


def clean_sitemap_xml(xml_text: str, root: Path):
    """按最终页面实际 robots/redirect/canonical 过滤 sitemap；返回 (新 XML, 删除记录列表)。保留原排版与 lastmod。"""
    removed = []
    seen = set()
    def repl(m):
        blk = m.group(0)
        mm = _LOC_RE.search(blk)
        if not mm:
            return blk
        loc = mm.group(1).strip()
        st = sitemap_entry_status(root, loc)
        if st["eligible"]:
            ident = url_identity(st.get("rel") or loc)
            if ident in seen:
                removed.append({"loc": loc, "rel": st.get("rel"), "reason": "归一化重复"})
                return ""
            seen.add(ident)
            canonical = st.get("canonical")
            if canonical:
                path = urllib.parse.urlsplit(canonical).path
                path = urllib.parse.quote(urllib.parse.unquote(path), safe="/-._~")
                url = urllib.parse.urlunsplit(("https", HOST, path, "", ""))
                return blk[:mm.start(1)] + url + blk[mm.end(1):]
            return blk
        removed.append({"loc": loc, "rel": st.get("rel"), "reason": st.get("reason")})
        return ""
    out = _URL_BLOCK_RE.sub(repl, xml_text)
    if out != xml_text:
        import xml.etree.ElementTree as ET
        ET.fromstring(out)  # 过滤后必须仍是合法 XML
    return out, removed


def _allowed_canonical_set(root: Path, allowed_urls=None) -> set:
    if allowed_urls is not None:
        return {u for u in allowed_urls if _strict_site_url(u) is not None}
    sm = Path(root) / "sitemap.xml"
    if not sm.is_file():
        return set()
    return set(sitemap_eligible_html_urls(root, sm.read_text(encoding="utf-8", errors="ignore")))


def indexnow_filter_urls(root: Path, urls: list[str], allowed_urls=None) -> list[str]:
    """把候选 URL 过滤为最终合格 canonical 白名单交集（严格 https 无 query/fragment/仅可索引 HTML）。"""
    allowed = _allowed_canonical_set(root, allowed_urls)
    out = set()
    for u in urls:
        if _strict_site_url(u) is None:
            continue
        rel = loc_to_rel(u)
        if not rel:
            continue
        st = html_page_status(root, rel)
        if st["eligible"] and st.get("canonical") in allowed:
            out.add(st["canonical"])
    return sorted(out)


def indexnow_changed_urls(root: Path, changed_files: list[str], allowed_urls=None) -> list[str]:
    """只把实际变更文件中可索引、自指 canonical 的 HTML 转 canonical URL，且必须属于最终 sitemap canonical 白名单。"""
    allowed = _allowed_canonical_set(root, allowed_urls)
    out = set()
    for f in changed_files:
        rel = (f or "").strip().strip('"').replace("\\", "/").lstrip("./")
        if not rel.endswith(".html"):
            continue
        if rel.startswith(("project_b/", "docs/", "tools/", "temp/")):
            continue
        st = html_page_status(root, rel)
        if st["eligible"] and st.get("canonical") in allowed:
            out.add(st["canonical"])
    return sorted(out)


def legacy_redirect_to(root: Path, old_rel: str):
    """若 old_rel 是 meta-refresh 旧跳转页，返回目标站内相对路径（规范化为 rel），否则 None。"""
    p = Path(root) / old_rel
    if not p.is_file() or p.suffix.lower() != ".html":
        return None
    t = p.read_text(encoding="utf-8", errors="ignore")
    has_ref, target = refresh_target(t)
    if not has_ref:
        return None
    if not target:
        return None
    absolute = urllib.parse.urljoin(SITE + old_rel, target)
    sp = urllib.parse.urlsplit(absolute)
    if sp.scheme not in ("http", "https") or sp.netloc.lower() != HOST:
        return None
    pth = urllib.parse.unquote(sp.path or "/").lstrip("/")
    if pth == "" or pth.endswith("/"):
        pth += "index.html"
    return posixpath.normpath(pth)


def repair_archive_canonical(root: Path, rel: str, html: str) -> str:
    """stories/ share/ 真实页若 canonical/og:url/JSON-LD url 仍指根旧跳转，则改回自身；不改根跳转页。"""
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel.startswith(("stories/", "share/")):
        return html
    old_rel = rel.split("/", 1)[1]
    target = legacy_redirect_to(root, old_rel)
    if target != rel:
        return html
    old_url = SITE + old_rel
    new_url = SITE + rel
    if old_url not in html:
        return html
    return html.replace(old_url, new_url)


def sitemap_eligible_html_urls(root: Path, xml_text: str) -> list[str]:
    """从 sitemap XML 取可索引自指 canonical HTML 的 canonical URL 列表（索引/测试用）。"""
    out = []
    for loc in _LOC_RE.findall(xml_text or ""):
        st = sitemap_entry_status(root, loc.strip())
        if st["eligible"] and st.get("canonical"):
            out.append(st["canonical"])
    return sorted(set(out))
