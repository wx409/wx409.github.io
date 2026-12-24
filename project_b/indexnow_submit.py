#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IndexNow 批量提交（Bing / Yandex / Seznam / Naver）。

与 deploy_all.py 里逐条 GET 的老实现相比，本脚本走官方推荐的 **POST 批量接口**：
    POST https://api.indexnow.org/indexnow
    {"host": "...", "key": "...", "keyLocation": "https://.../<key>.txt", "urlList": [...]}

默认只提交 **本次实际变更、最终可索引且 canonical 自指的 HTML canonical URL**；不提交旧跳转/noindex/XML/md，也不提交 sitemap 全量。
`--all` 只在首次接入或站点结构大修时使用；每日全量重提会稀释 Bing 抓取预算。

用法（工作目录 = D:\\wx409.github.io）：
    python -X utf8 project_b\\indexnow_submit.py --dry-run   # 只看会提交哪些
    python -X utf8 project_b\\indexnow_submit.py             # 真提交（变更页+枢纽）
    python -X utf8 project_b\\indexnow_submit.py --all       # 全量（慎用）
    python -X utf8 project_b\\indexnow_submit.py --only tavern/ep
    python -X utf8 project_b\\indexnow_submit.py --file urls.txt

退出码：0 = 全部 URL 被接收；1 = 有 URL 未提交（网络/HTTP 异常）。
注意：IndexNow **只覆盖 Bing/Yandex/Seznam/Naver，不覆盖 Google**。
Google 没有公开的 sitemap 提交接口（2023 年已下线 ping 端点），只能走 Search Console。
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sitemap_policy  # noqa: E402
SITEMAP = ROOT / "sitemap.xml"
KEY_FILE = ROOT / "e3f1a2b4c5d6e7f8a9b0c1d2e3f4a5b6.txt"
HOST = "wx409.github.io"
SITE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_PER_REQUEST = 10000  # 协议上限
MAX_PER_RUN = 40         # 每次最多提交：把预算留给真正更新的页
STATE = ROOT / "temp" / "indexnow_state.json"   # url -> 内容 sha1（已提交状态）


def sitemap_urls() -> list[str]:
    xml = SITEMAP.read_text(encoding="utf-8")
    return sitemap_policy.sitemap_eligible_html_urls(ROOT, xml)


def _git_raw(args: list[str]):
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(ROOT), capture_output=True)


def _git_text(args: list[str]) -> str:
    r = _git_raw(args)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[:200] or "git 失败")
    return r.stdout.decode("utf-8", "replace").strip()


def working_tree_clean() -> bool:
    """standalone 只允许在发布后干净工作树运行；未提交/已修改文件不上报为线上变更。"""
    try:
        r = _git_raw(["status", "--porcelain", "-z", "--untracked-files=all"])
        return r.returncode == 0 and not r.stdout.strip(b"\0\r\n ")
    except Exception:
        return False


def head_is_published() -> bool:
    try:
        return _git_text(["rev-parse", "HEAD"]) == _git_text(["rev-parse", "origin/main"])
    except Exception:
        return False


def changed_urls() -> list[str]:
    """只取已发布提交的实际变更 ∩ 最终合法 canonical sitemap；未推送 commit/dirty 工作树一律不提交。"""
    if not head_is_published():
        print("[IndexNow] 当前 HEAD 未与 origin/main 同步（未确认发布），standalone 不提交、不盲发")
        return []
    if not working_tree_clean():
        print("[IndexNow] 工作区有未发布的 dirty 改动，standalone 不提交未上线内容")
        return []
    try:
        r = _git_raw(["diff", "--name-only", "-z", "HEAD~1", "HEAD"])
        if r.returncode != 0:
            print("[IndexNow] git diff 非零，不提交、不退回全量")
            return []
        files = [x.decode("utf-8", "replace") for x in r.stdout.split(b"\0") if x]
        allowed = sitemap_urls()
        return sitemap_policy.indexnow_changed_urls(ROOT, files, allowed_urls=allowed)
    except Exception as e:
        print(f"[IndexNow] 变更集计算失败，不提交、不退回全量: {str(e)[:100]}")
        return []


def _url_to_file(u: str) -> Path | None:
    """把站点 URL 映射到本地文件，用于内容哈希。"""
    from urllib.parse import unquote
    path = unquote(u.split(HOST, 1)[-1]).split("?")[0].split("#")[0]
    if path in ("", "/"):
        path = "/index.html"
    f = ROOT / path.lstrip("/")
    if f.is_dir():
        f = f / "index.html"
    return f if f.exists() else None


def _file_hash(f: Path) -> str:
    import hashlib
    return hashlib.sha256(f.read_bytes()).hexdigest()[:16]


def filter_unsubmitted(urls: list[str]) -> tuple[list[str], int]:
    """只保留内容自上次提交后发生变化的 URL；返回 (待提交, 跳过数)。"""
    try:
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except Exception:
        state = {}
    keep, skipped = [], 0
    for u in urls:
        f = _url_to_file(u)
        if not f:
            skipped += 1     # 非站点可索引 HTML 或已不存在：不提交
            continue
        h = _file_hash(f)
        if state.get(u) == h:
            skipped += 1
            continue
        keep.append(u)
    return keep, skipped


def save_state(urls: list[str]) -> None:
    try:
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except Exception:
        state = {}
    for u in urls:
        f = _url_to_file(u)
        if f:
            state[u] = _file_hash(f)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    import tempfile, os
    fd, tmp = tempfile.mkstemp(prefix=".indexnow_state_", dir=str(STATE.parent))
    tmp_p = Path(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(json.dumps(state, ensure_ascii=False, indent=1))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_p, STATE)
    finally:
        try:
            if tmp_p.exists():
                tmp_p.unlink()
        except OSError:
            pass


def _enc(u: str) -> str:
    """把含中文的 URL 转成 ASCII 安全的百分号编码（保留协议与分隔符）。"""
    from urllib.parse import quote
    return quote(u, safe=":/?#[]@!$&'()*+,;=%")


def post_batch(urls: list[str], key: str, key_location: str, retries: int = 3) -> tuple[bool, str]:
    body = json.dumps({
        "host": HOST,
        "key": key,
        "keyLocation": key_location,
        "urlList": [_enc(u) for u in urls],
    }).encode("utf-8")
    last = ""
    for attempt in range(retries):
        req = urllib.request.Request(
            ENDPOINT, data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                code = resp.status
                if code in (200, 202):
                    return True, f"HTTP {code}"
                last = f"HTTP {code}"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                pass
            last = f"HTTP {e.code} {detail}"
            if e.code in (400, 403, 422):  # 参数/密钥问题，重试无意义
                return False, last
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 + attempt * 3 + random.random() * 2)
    return False, last


def main() -> int:
    ap = argparse.ArgumentParser(description="IndexNow 批量提交（默认变更页 + 枢纽页）")
    ap.add_argument("--dry-run", action="store_true", help="只打印目标，不提交")
    ap.add_argument("--all", action="store_true", help="提交 sitemap 全量（慎用）")
    ap.add_argument("--only", default="", help="只提交 URL 含该子串的条目，如 tavern/ep")
    ap.add_argument("--file", default="", help="改用指定 URL 清单（每行一个）")
    args = ap.parse_args()

    if args.file:
        urls = [ln.strip() for ln in Path(args.file).read_text(encoding="utf-8").splitlines() if ln.strip()]
        source = args.file
    elif args.all:
        urls = sitemap_urls()
        source = "sitemap.xml（--all）"
    else:
        urls = changed_urls()
        source = "本次实际变更的可索引 canonical 页"
    # 所有入口（包括 --file）都只保留严格站点、可索引自指 canonical 且属于最终 sitemap 的 HTML URL
    urls = sitemap_policy.indexnow_filter_urls(ROOT, urls, allowed_urls=sitemap_urls())
    if args.only:
        urls = [u for u in urls if args.only in u]
    if not urls:
        print("[IndexNow] 没有实际变更的可索引 canonical URL，无需提交")
        return 0

    if not KEY_FILE.exists():
        print(f"[IndexNow] key 文件缺失：{KEY_FILE.name}")
        return 1
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    key_location = f"{SITE}/{KEY_FILE.name}"

    print(f"[IndexNow] 目标 {len(urls)} 条（来源：{source}"
          f"{'，过滤 ' + args.only if args.only else ''}）")
    if not args.all and not args.file:
        urls, skipped = filter_unsubmitted(urls)
        print(f"[IndexNow] 去重：跳过未变化 {skipped} 条，剩 {len(urls)} 条")
        if len(urls) > MAX_PER_RUN:
            print(f"[IndexNow] 限量：本次只提交前 {MAX_PER_RUN} 条（其余留待下次）")
            urls = urls[:MAX_PER_RUN]
    if args.dry_run:
        for u in urls[:10]:
            print("   ", u)
        if len(urls) > 10:
            print(f"    … 其余 {len(urls) - 10} 条")
        print("[IndexNow] dry-run，未提交")
        return 0
    if not head_is_published() or not working_tree_clean():
        print("[IndexNow] 未确认发布版本已推送或工作区 dirty：standalone 拒绝提交，未发送网络请求")
        return 0

    failed: list[str] = []
    for i in range(0, len(urls), MAX_PER_REQUEST):
        chunk = urls[i:i + MAX_PER_REQUEST]
        ok, msg = post_batch(chunk, key, key_location)
        print(f"[IndexNow] 批次 {i // MAX_PER_REQUEST + 1}：{len(chunk)} 条 -> {'已接收' if ok else '失败'}（{msg}）")
        if not ok:
            failed.extend(chunk)

    ok_urls = [u for u in urls if u not in failed]
    if ok_urls:
        save_state(ok_urls)
        print(f"[IndexNow] 完成：成功 {len(ok_urls)}/{len(urls)}（仅成功项已记录内容哈希，下次未变不再重提）")
    else:
        print(f"[IndexNow] 完成：成功 0/{len(urls)}（未记录成功状态，下次保留重试）")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
