#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 live 目录 manifest → 按日期倒序重建首页「最新演出动态」表格。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT / "project_b"))
from setlist_effect_revision_guard import mask_event, NOTE as SETLIST_PENDING_NOTE
TABLE_START = "<!-- LIVE_TABLE_START -->"
TABLE_END = "<!-- LIVE_TABLE_END -->"


def load_effects(dashboard_dir: Path) -> dict:
    """读取数据大屏 dashboard_data.json 的场次后歌曲级效应（按日期索引）。
    文件缺失/解析失败时返回空 dict（表格效应列显示 —，不阻塞更新）。"""
    path = dashboard_dir / "dashboard_data.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for e in data.get("tour_song_effects", []):
        d = e.get("date")
        if d:
            out[d] = e
    return out


def _fmt_pct(v) -> str:
    if v is None:
        return ""
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:.1f}%"


def build_effect_cell(effect: dict) -> str:
    """数据效应单元格：全站 / 歌单内（直接） / 歌单外（辐射带动）三段式，无数据留白"""
    if not effect:
        return "<td>—</td>"
    effect = mask_event(effect, ROOT)
    parts = [f"全站{_fmt_pct(effect.get('total_uplift'))}"]
    if effect.get("setlist_scope_status")=="pending_rebuild":
        return f'<td title="{SETLIST_PENDING_NOTE}">{parts[0]} ｜ {SETLIST_PENDING_NOTE}</td>'
    setlist = effect.get("setlist_uplift")
    radiance = effect.get("radiance_uplift")
    if setlist is not None:
        parts.append(f"歌单内{_fmt_pct(setlist)}")
    if radiance is not None:
        parts.append(f"辐射带动{_fmt_pct(radiance)}")
    tops = effect.get("top_songs") or []
    title = "；".join(
        f"{t['name']}{_fmt_pct(t.get('uplift'))}{'（歌单内）' if t.get('on_setlist') else '（辐射）'}"
        for t in tops
    )
    return f'<td title="带动歌曲：{title}">{" ｜ ".join(parts)}</td>' if title else f"<td>{' ｜ '.join(parts)}</td>"


def load_manifest(live_dir: Path) -> list[dict]:
    """合并 manifest.json 与 live/*.html 的 meta 扫描（按日期去重，补齐缺失场次并回写 manifest）"""
    entries: list[dict] = []
    seen: set[str] = set()
    manifest_path = live_dir / "manifest.json"

    if manifest_path.exists():
        try:
            for e in json.loads(manifest_path.read_text(encoding="utf-8")):
                d = e.get("date")
                if d and d not in seen:
                    seen.add(d)
                    entries.append(e)
        except Exception:
            pass

    for html_file in sorted(live_dir.glob("*.html")):
        text = html_file.read_text(encoding="utf-8")
        date = _meta(text, "live-date")
        if not date or date in seen:
            continue
        seen.add(date)
        entries.append(
            {
                "date": date,
                "date_display": date.replace("-", "."),
                "city": _meta(text, "live-city"),
                "venue": _meta(text, "live-venue"),
                "tour_display": _meta(text, "live-tour"),
                "status": _meta(text, "live-status"),
                "status_class": "highlight" if "首站" in _meta(text, "live-status") else "",
                "filename": html_file.name,
                "link": f"live/{html_file.name}",
                "link_text": "完整实录 →",
            }
        )
    entries.sort(key=lambda x: x["date"], reverse=True)
    try:
        manifest_path.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass
    return entries


def _meta(html: str, name: str) -> str:
    m = re.search(rf'<meta name="{re.escape(name)}" content="([^"]*)"', html)
    return m.group(1) if m else ""


def build_row(entry: dict, effect: dict | None = None) -> str:
    status_class = entry.get("status_class", "")
    status_td = (
        f'<td class="{status_class}">{entry["status"]}</td>'
        if status_class
        else f'<td>{entry["status"]}</td>'
    )
    return (
        f"<tr>"
        f"<td>{entry['date_display']}</td>"
        f"<td>{entry['city']}</td>"
        f"<td>{entry['venue']}</td>"
        f"<td>{entry['tour_display']}</td>"
        f"{status_td}"
        f"{build_effect_cell(effect)}"
        f'<td><a href="{entry["link"]}">{entry.get("link_text", "完整实录 →")}</a></td>'
        f"</tr>"
    )


def update_index(index_path: Path, entries: list[dict], effects: dict | None = None) -> bool:
    """返回 True 表示确实写入；False 表示因无锚点而优雅跳过。"""
    if not entries:
        print("[!] live 目录无演出记录，跳过")
        return

    effects = effects or {}
    rows = "\n        ".join(
        build_row(e, effects.get(e["date"])) for e in entries
    )
    table_block = (
        f"{TABLE_START}\n"
        f"    <table>\n"
        f"        <tr><th>日期</th><th>城市</th><th>场馆</th><th>巡演主题</th><th>状态</th><th>数据效应*</th><th>详情</th></tr>\n"
        f"        {rows}\n"
        f"    </table>\n"
        f"    {TABLE_END}"
    )

    content = index_path.read_text(encoding="utf-8")
    if TABLE_START in content and TABLE_END in content:
        before, rest = content.split(TABLE_START, 1)
        _, after = rest.split(TABLE_END, 1)
        index_path.write_text(before + table_block + after, encoding="utf-8")
        return True

    pattern = re.compile(
        r"(<h2>最新演出动态</h2>\s*<p>此板块实时更新.*?</p>\s*)<table>.*?</table>",
        re.S,
    )
    replacement = r"\1" + table_block
    new_content, count = pattern.subn(replacement, content, count=1)
    if count == 0:
        # 瘦身 2.0 后首页与私密索引页都不再承载「最新演出动态」表格
        # （该板块由 live.html 的「演出详情与歌单」承担）。
        # 这里**优雅跳过**而不是抛错 —— 否则 deploy_all 会因这一关键步骤中止整条流水线
        # （2026-09-14/15 实际发生过：连续两天发布失败）。
        print("[SKIP] %s 无「最新演出动态」表格锚点（瘦身 2.0 后该板块移至 live.html），跳过注入。"
              % index_path.name)
        return False
    index_path.write_text(new_content, encoding="utf-8")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="更新首页演出动态表格")
    parser.add_argument("--index", default="archive-index.html")  # 瘦身 2.0：动态表格随完整版首页迁至私密入口页
    parser.add_argument("--live-dir", default="./live/")
    args = parser.parse_args()

    index_path = Path(args.index)
    if not index_path.is_absolute():
        index_path = ROOT / index_path
    live_dir = Path(args.live_dir)
    if not live_dir.is_absolute():
        live_dir = ROOT / live_dir

    if not index_path.exists():
        print(f"[X] 首页不存在: {index_path}")
        sys.exit(1)
    if not live_dir.exists():
        print(f"[X] live 目录不存在: {live_dir}")
        sys.exit(1)

    entries = load_manifest(live_dir)
    effects = load_effects(ROOT / "dashboard")
    wrote = update_index(index_path, entries, effects)
    matched = len({e["date"] for e in entries} & set(effects.keys()))
    if wrote:
        print(f"[OK] 已更新 {len(entries)} 条演出记录 -> {index_path}（数据效应匹配 {matched} 场）")
    else:
        print(f"[SKIP] 未注入（{index_path.name} 无锚点）；演出数据仍在 live.html，未丢失。")


if __name__ == "__main__":
    main()
