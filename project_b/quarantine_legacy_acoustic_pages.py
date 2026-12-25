# -*- coding: utf-8 -*-
"""v1.0 P0：将承载旧声学极值/详细表的旧页面降为跳转页，统一导向 acoustic-v1.html。
旧页面原文先备份到 temp/acoustic_legacy_pages_20261220/（本地产物，不进 git）。
幂等：每次自动部署后执行，防止旧生成器重新把旧数据推上公开页面。
"""
from pathlib import Path
import shutil
ROOT = Path(__file__).resolve().parent.parent
BACKUP = ROOT / "temp" / "acoustic_legacy_pages_20261220"
PAGES = [
    "vocal.html", "voice.html", "stage.html", "skill.html", "acoustic-report.html",
    "singing.html", "singing-social.html", "insight.html", "growth.html",
    "series-low-line.html", "series-vibrato.html", "topic-vibrato.html", "versions.html",
    "live-intonation.html", "live-long-phrase.html",
    "data/share/rendered/card_low_baseline.html","data/share/rendered/card_low_floor.html",
    "data/share/rendered/facts_section.html",
    "share/index.html", "ammo.html", "share/share-low_baseline.html",
    "share/share-low_floor.html", "share/share-vibrato_8y.html",
]
STUB = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>声学数据已迁移至《王晰声学数据可用版 v1.0（严格限用版）》</title>
<meta http-equiv="refresh" content="2;url=/acoustic-v1.html">
<link rel="canonical" href="https://wx409.github.io/acoustic-v1.html">
<meta name="robots" content="noindex,follow">
<style>body{{font-family:system-ui,"Microsoft YaHei",sans-serif;max-width:760px;margin:48px auto;padding:0 20px;line-height:1.8;color:#1f2937}}a{{color:#0b57d0}}</style></head><body>
<h1>本页旧版声学数据已停止公开</h1>
<p>为避免旧版 YIN 管线的极值与聚合指标被继续当作现行结论，本页原先展示的声学表格/极值已撤下，原文仅保留在内部历史归档。</p>
<p>现行唯一推荐口径：<a href="/acoustic-v1.html"><b>王晰声学数据可用版 v1.0（严格限用版）</b></a>。</p>
<p>v1.0 仅记录两项短时音高候选事件及完整证据边界，不构成完整音域测定。</p>
<p>页面将在 2 秒后自动跳转；若未跳转请点击上方链接。</p>
<script>setTimeout(function(){{location.replace('/acoustic-v1.html');}},1500);</script>
</body></html>'''


def is_quarantined_path(path, root=None) -> bool:
    """Return True when path resolves to a retired legacy acoustic page."""
    root = Path(root) if root is not None else ROOT
    try:
        rel = Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except Exception:
        rel = Path(path).as_posix().lstrip("./")
    return rel in PAGES


def enforce(root=None):
    """Restore every retired legacy acoustic page to the strict quarantine STUB.

    Original content is backed up under <root>/temp/acoustic_legacy_pages_20261220
    (never deleted); returns the list of restored relative paths.
    """
    root = Path(root) if root is not None else ROOT
    backup = root / "temp" / "acoustic_legacy_pages_20261220"
    backup.mkdir(parents=True, exist_ok=True)
    changed = []
    for name in PAGES:
        p = root / name
        if not p.exists():
            print("missing", name); continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if txt == STUB.format():
            continue
        b = backup / name
        b.parent.mkdir(parents=True, exist_ok=True)
        if not b.exists():
            shutil.copy2(p, b)
        p.write_text(STUB.format(), encoding="utf-8")
        print("quarantined", name)
        changed.append(name)
    return changed


def main():
    enforce(ROOT)
if __name__ == "__main__":
    main()
