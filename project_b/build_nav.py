#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导航单一事实源：把全站根页面的顶部导航 + 底部全站索引统一成一份，幂等可重跑。

为什么需要它（第一性原理）：
  导航在 20+ 个生成器里各写一份 → 必然漂移（2026-09-08 总检：qa.html/story.html/jazz.html
  成孤儿页，voice.html/notifications.html 多数页缺失）。导航是**派生数据**，不是内容，
  必须由单一事实源生成，禁止手写多份。

机制：
  1. 顶部导航：用 <!-- NAV_START -->…<!-- NAV_END --> 标记包裹；已标记则替换，
     未标记但存在 <div class="nav">…</div> 则整块替换，都没有则在 <body> 后插入。
  2. 底部索引：用 <!-- FOOTER_NAV_START -->…<!-- FOOTER_NAV_END --> 标记包裹，
     自动列出仓库根目录全部页面（保证零孤儿页 + 爬虫可达）。
  3. 幂等：重复运行结果一致；--check 只报告不写入（可用于 CI/部署前置检查）。

用法：
  python project_b/build_nav.py            # 写入
  python project_b/build_nav.py --check    # 只检查是否需要更新（退出码 1 = 有漂移）
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import sitemap_policy  # noqa: E402
import quarantine_legacy_acoustic_pages as legacy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LEGACY_QUARANTINE = set(legacy.PAGES)

NAV_START = "<!-- NAV_START -->"
NAV_END = "<!-- NAV_END -->"
FOOT_START = "<!-- FOOTER_NAV_START -->"
FOOT_END = "<!-- FOOTER_NAV_END -->"

# 顶部导航（顺序即优先级）；href 一律用站点根绝对路径，根页/子页通用
#
# 2026-09-13 瘦身 2.0 第三阶段：主导航**只保留精简版 7 页**（每页只回答一个问题）。
# 旧页（discography/songs/live-reviews/stage/voice/skill/timeline/culture/academic/
# gallery/submit/search 等）不再进主导航，但文件一律原地保留、内容不删，
# 由私密索引页 archive-index.html 统一挂入口（该页不进导航、不进 sitemap、不提交 IndexNow）。
NAV_ITEMS = [
    ("/index.html", "🏠 首页", ""),
    ("/works.html", "🎵 作品", ""),
    ("/live.html", "🎤 现场", ""),
    ("/acoustic-v1.html", "🎼 声学 v1.0", "color:#a8323d;"),
    ("/history.html", "📅 生涯", ""),
    ("/research.html", "📚 研究", ""),
    ("/community.html", "💬 参与", ""),
]

# 底部全站索引分组（(分组名, [路径])）；路径必须存在才会输出
#
# 2026-09-13（晚，据用户决策更正）：顶部主导航只放精简版 7 页；**底部全站索引恢复全量**，
# 让「完整档案」页仍有站内直连入口（人点得到、爬虫也走得到）。
FOOTER_GROUPS = [
    ("主入口", ["index.html", "vnext/index.html", "legacy-home.html", "works.html", "live.html", "acoustic-v1.html",
                "history.html", "research.html", "community.html"]),
    ("核心内容", ["live-reviews.html", "discography.html", "songs.html", "works-registry.html", "dongyan.html", "timeline.html",
                  "data-timeline.html", "story.html", "story-hui-guangzhou-2026.html",
                  "why.html", "today.html", "notifications.html"]),
    ("数据", ["dashboard/", "dashboard/index-snapshot.html", "map/", "live/", "live/setlists.html", "data/music-index.html",
              "data/calibers.md", "data/kb/kb_digest.md",
              # 检索意图视图（2026-10-11 新增；只加视图，不动已有 URL）
              "index-by-song.html", "index-by-event.html", "index-by-question.html"]),
    ("场次故事", ["stories.html"]),
    ("来源与引用", ["press.html", "share/"]),
    ("声学·内容", ["growth.html", "topic-vibrato.html", "live-materials.html", "academic.html", "qa.html",
                    "jazz.html", "gallery.html", "city-guides.html", "culture/index.html",
                    # 演唱实测说明（2026-10-14 新增；文章版 + 可转发短句版。不进主导航）
                    "singing.html", "singing-social.html",
                    "tavern/"]),
    ("关于与工具", ["about.html", "policy.html", "submit.html", "search.html", "archive-index.html", "使用说明-四件套.html",
                    # 2026-10-14：素材与引用**不进顶部主导航**（不稀释主站），
                    # 但必须在底部全站索引入口（可达性修复：此前只在 community 强链，用户找不到）
                    "share/",
                    # 2026-10-14：洞察层（结论＋成稿文案＋出处）同样不进主导航、进底部索引
                    "insight.html",
                    "feed.xml", "sitemap.xml", "llms.txt"]),
]

# 顶部/底部导航不处理的页面：
#   - 404/kb-semantic/social_wall：无完整骨架或无导航需求
#   - archive-index.html：完整档案索引页（仍是私密页，不进主导航）
SKIP = {"404.html", "kb-semantic.html", "social_wall.html", "archive-index.html",
        # 2026-10-11：素材与引用与竖屏分享卡**不进主导航**（用户拍板；仅从 community 强链）
        "share/index.html",
        # 2026-10-13：竖屏分享卡改为**按目录派生**——新增卡片自动纳入 SKIP，
        # 避免新卡漏网后被注入顶部导航条（与其余竖屏卡样式不一致）
        *{p.name for p in (ROOT / "share").glob("share-*.html")},
        "weibo-oauth-callback.html"}

# 「完整档案」页清单（2026-09-13 瘦身 2.0）。**已更正 2026-09-13 晚**：
#   旧页不是"退场"，而是「不占主导航位、但仍对外可见」——
#   它们继续被索引（index, follow）、继续进 sitemap、继续提交 IndexNow，
#   并由底部全站索提供直连入口。放在这里是为了让 robots 成为**幂等派生结果**：
#   否则 map/dashboard/tavern 等由各自生成器重写的页面会丢掉这个设定。
ARCHIVE_PAGES = {
    "discography.html", "songs.html", "live-reviews.html", "live/setlists.html",
    "stage.html", "map/index.html", "city-guides.html", "voice.html", "skill.html",
    "timeline.html", "data-timeline.html", "story.html", "jazz.html", "works-registry.html",
    "dongyan.html",
    "culture/index.html", "academic.html", "dashboard/index.html",
    "acoustic-report.html",
    "voices.html",
    "tavern/index.html", "gallery.html", "submit.html", "search.html",
    "stories/story-hui-guangzhou-2026.html",
    "topic-vibrato.html",
    "index-by-song.html", "index-by-event.html", "index-by-question.html",
    "versions.html",
}
ROBOTS_INDEX = '<meta name="robots" content="index, follow">'

# 底部索引的显示名（未列出的用文件名）
LABELS = {
    "index.html": "首页（新版入口）", "vnext/index.html": "新版资料馆", "legacy-home.html": "旧版首页",
    "使用说明-四件套.html": "使用说明（四件套）",
    "works.html": "作品", "live.html": "现场",
    "growth.html": "同曲跨年成长线", "vocal.html": "声音数据", "history.html": "生涯", "research.html": "研究",
    "community.html": "参与", "voices.html": "听众之声",
    "policy.html": "引用与数据政策",
    "qa.html": "问答库", "notifications.html": "自动通知", "about.html": "关于本站",
    "search.html": "🔎 查询与问答", "acoustic-v1.html": "声学 v1.0 严格限用版", "dashboard/": "数据大屏", "map/": "巡演地图",
    "live/": "演出详情目录", "live.html#即将开演": "🎫 已开票：沉响与长歌（10/9-10/10）", "data/music-index.html": "音乐数据周报",
    "data/kb/kb_digest.md": "知识库摘要", "data/calibers.md": "口径登记表（数字字典）",
    "feed.xml": "RSS 订阅", "sitemap.xml": "站点地图", "llms.txt": "AI 摘要（llms.txt）",
    "robots.txt": "robots.txt", "404.html": "404 页",
    "index-by-song.html": "按歌索引", "index-by-event.html": "按事件索引",
    "index-by-question.html": "按问题索引",
    "versions.html": "🔀 同曲跨场矩阵",
    # 完整档案页显示名（底部索引直连用）
    "live-reviews.html": "现场实录", "discography.html": "作品百科",
    "dongyan.html": "东演合作专区",
    "songs.html": "歌曲库", "works-registry.html": "🧭 作品版本入口", "timeline.html": "生涯时间轴",
    "data-timeline.html": "数据时间线", "story.html": "数据故事",
    "voice.html": "音域实测", "skill.html": "唱功实测",
    "stage.html": "现场音域实测", "academic.html": "学术研究",
    "jazz.html": "爵士专题", "gallery.html": "视觉记录",
    "city-guides.html": "城市攻略", "submit.html": "投稿",
    "culture/index.html": "文化足迹", "tavern/": "深夜小酒馆",
    "story-hui-guangzhou-2026.html": "六巡广州站数据复盘",
    "archive-index.html": "🔒 完整档案索引",    "topic-vibrato.html": "🎻 颤音指纹专题",
}

# 处理范围（相对仓库根）：根页面 + 有统一导航的内容子目录；dashboard/map 为应用页（自带布局）不处理
PAGE_GLOBS = ["*.html", "culture/*.html", "data/*.html", "live/*.html", "tavern/*.html",
              "stories/*.html", "share/*.html", "listen/*.html"]


def target_pages() -> list[Path]:
    """需要统一导航的页面清单（供本脚本与 audit_nav.py 共用，避免两处口径漂移）。"""
    out: list[Path] = []
    for g in PAGE_GLOBS:
        for p in sorted(ROOT.glob(g)):
            # 根 index.html 是受保护的 VNext 新馆入口（自己的品牌导航，不注入旧导航）；子目录的 index.html 照常处理。
            if p.name in SKIP or (p.parent == ROOT and p.name == "index.html") or ".bak" in p.name or p.name.endswith(".utf8"):
                continue
            # Google Search Console 的站点验证文件用 .html 结尾，但内容是纯文本
            # （google-site-verification: ...），不是网页；不注入导航/页脚。
            if p.parent == ROOT and p.name.startswith("google"):
                try:
                    if "google-site-verification" in p.read_text(encoding="utf-8", errors="ignore")[:200]:
                        continue
                except OSError:
                    pass
            # 旧 URL 的 meta-refresh 跳转页：保持最小骨架（noindex + canonical），
            # 不注入导航/底部索引，也不被 robots 守卫改成 index,follow
            try:
                head = p.read_text(encoding="utf-8", errors="ignore")[:1500]
            except OSError:
                continue
            if 'http-equiv="refresh"' in head:
                continue
            out.append(p)
    return out


def render_nav() -> str:
    lines = [NAV_START, '<style id="nav-a11y-style">.nav a{display:inline-flex;align-items:center;min-height:24px;padding:1px 2px;box-sizing:border-box}</style>', '<div class="nav">']
    for href, label, style in NAV_ITEMS:
        st = f' style="{style}"' if style else ""
        lines.append(f'    <a href="{href}"{st}>{label}</a>')
    lines.append("</div>")
    lines.append(NAV_END)
    return "\n".join(lines)


def render_footer() -> str:
    parts = [FOOT_START,
             '<footer class="site-index" style="margin:40px auto;max-width:1100px;padding:18px 22px;'
             'border-top:1px solid #e5e5e5;font-size:13px;color:#666;line-height:2;">',
             # 2026-11-04：整块收进 <details>——DOM 仍在（爬虫照读），真人不必滚三屏。
             '<details class="site-index-fold">'
             '<summary style="cursor:pointer;color:#333;font-weight:700;font-size:13px;">'
             '🧭 全站索引 <span style="color:#5f5f5f;font-size:12px;font-weight:400;">'
             '（点开；由 project_b/build_nav.py 自动生成，每个页面都有入口、爬虫可抓取）</span></summary>',
             '<div style="margin-top:6px;">']
    for name, items in FOOTER_GROUPS:
        links = []
        for it in items:
            p = ROOT / it.rstrip("/")
            if not p.exists():
                continue
            label = LABELS.get(it, it.rstrip("/").split("/")[-1] or it)
            href = "/" + it
            links.append(f'<a href="{href}" style="color:#c41e3a;text-decoration:none;">{label}</a>')
        if links:
            parts.append(f'<div style="margin-top:6px;"><b>{name}：</b>' + " · ".join(links) + "</div>")
    parts.append("</div></details>")
    parts.append("</footer>")
    parts.append(FOOT_END)
    return "\n".join(parts)


_HEAD_RE = re.compile(r"<head[^>]*>", re.I)
_ROBOTS_RE = re.compile(r'<meta[^>]+name=["\']robots["\'][^>]*>', re.I)


def apply_legacy_noindex(rel: str, html: str) -> str:
    """「完整档案」页 robots 派生：ARCHIVE_PAGES 里的页面强制 `index, follow`。

    为什么放在导航生成器里：map/dashboard/tavern 等页面的 robots 标签由各自生成器写出，
    手改会被下一次 deploy 覆盖；而本脚本在 deploy 末尾运行且幂等，
    因此「完整档案页仍然对外可见、可被索引」这件事只有一个事实源（ARCHIVE_PAGES）。

    2026-09-13 晚更正：这些页面**不占主导航位，但仍要被抓取与收录**（进 sitemap、提交 IndexNow），
    所以 robots 是 index,follow —— 不是 noindex。
    """
    # P0 严格限用：已隔离旧声学页（voice/vocal/stage/skill/acoustic-report 等）永远不得被改成 index,follow。
    if rel in LEGACY_QUARANTINE or rel not in ARCHIVE_PAGES:
        return html
    m = _HEAD_RE.search(html)
    if not m:
        return html
    old = _ROBOTS_RE.search(html)
    if old:
        if old.group(0) == ROBOTS_INDEX:
            return html
        return html[:old.start()] + ROBOTS_INDEX + html[old.end():]
    return html[:m.end()] + "\n" + ROBOTS_INDEX + html[m.end():]


def update_page(path: Path, html: str) -> tuple[str, bool]:
    nav = render_nav()
    foot = render_footer()
    orig = html

    # 已迁入 stories/ share/ 的真实页：若 canonical/og:url/JSON-LD 仍反指旧根跳转，改回自指；旧根跳转页本身不改
    html = sitemap_policy.repair_archive_canonical(ROOT, path.relative_to(ROOT).as_posix(), html)

    if NAV_START in html and NAV_END in html:
        html = re.sub(re.escape(NAV_START) + r".*?" + re.escape(NAV_END), lambda m: nav, html, flags=re.S)
    else:
        m = re.search(r'<div class="nav">.*?</div>', html, re.S)
        if m:
            html = html[:m.start()] + nav + html[m.end():]
        elif "<body" in html:
            # 插到 <body ...> 之后
            b = re.search(r"<body[^>]*>", html)
            html = html[:b.end()] + "\n" + nav + "\n" + html[b.end():]

    if FOOT_START in html and FOOT_END in html:
        html = re.sub(re.escape(FOOT_START) + r".*?" + re.escape(FOOT_END), lambda m: foot, html, flags=re.S)
    elif "</body>" in html:
        html = html.replace("</body>", foot + "\n</body>", 1)

    html = apply_legacy_noindex(path.relative_to(ROOT).as_posix(), html)

    return html, html != orig


def main() -> None:
    ap = argparse.ArgumentParser(description="导航单一事实源生成器")
    ap.add_argument("--check", action="store_true", help="只检查是否有漂移，不写入")
    args = ap.parse_args()

    changed = []
    pages = target_pages()
    for p in pages:
        html = p.read_text(encoding="utf-8", errors="ignore")
        new, ch = update_page(p, html)
        if ch:
            changed.append(p.relative_to(ROOT).as_posix())
            if not args.check:
                p.write_text(new, encoding="utf-8")

    # 应用页（自带布局、不进统一导航）也要有 robots 守卫：
    # dashboard/index.html 由外部大屏生成器重写 robots，手改会被覆盖；
    # 统一在这里落成 index, follow（完整档案页仍然对外可见、可被收录）。
    guarded = []
    for rel in sorted(ARCHIVE_PAGES):
        if rel.startswith("dashboard/"):
            continue
        if rel in LEGACY_QUARANTINE:
            continue  # 已隔离旧声学页必须保持 quarantine STUB（noindex + 跳转），robots 守卫不得覆盖
        if any(p.relative_to(ROOT).as_posix() == rel for p in pages):
            continue                      # 已在上面按 NAV 流程处理
        p = ROOT / rel
        if not p.exists():
            continue
        html = p.read_text(encoding="utf-8", errors="ignore")
        if 'http-equiv="refresh"' in html[:1500] or "http-equiv='refresh'" in html[:1500]:
            continue  # 旧跳转页/隔离页保持 noindex + refresh，守卫不得把它改成 index,follow
        new = apply_legacy_noindex(rel, html)
        if new != html:
            guarded.append(rel)
            if not args.check:
                p.write_text(new, encoding="utf-8")

    print("=" * 68)
    print("导航单一事实源（build_nav.py）")
    print("=" * 68)
    print(f"扫描页面：{len(pages)}")
    if changed:
        print(f"{'需更新' if args.check else '已更新'} {len(changed)} 个页面：")
        for c in changed:
            print("  -", c)
    else:
        print("全部已一致 ✅")
    if guarded:
        print(f"{'待更新' if args.check else '已补'} index,follow 守卫 {len(guarded)} 个应用页：" + ", ".join(guarded))
    if args.check and (changed or guarded):
        sys.exit(1)


if __name__ == "__main__":
    main()
