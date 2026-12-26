# -*- coding: utf-8 -*-
"""歌迷赏析索引生成器 —— 从本地原文目录派生 data/fan_essays.json（站点只放元数据）。

著作权纪律（重要）：
  · 全文为作者本人作品：**只本地留存**（源目录 + _转换_markdown），**不进公开仓库、不转载**；
  · 本脚本只产出元数据索引（篇名/篇幅/撰写时间/发表与授权状态/曲名解析），不含正文；
  · 发表状态与授权状态默认「待核 / 待确认」，作者确认后人工更新 registry 里的覆盖字段。

输入：
  <源目录>\\_转换_markdown\\_index.json     由 tools\\fan_essays_convert.py 生成的本地索引
输出：
  data/fan_essays.json（公开，仅元数据）

用法：
  python -X utf8 project_b/build_fan_essays.py                 # 生成/刷新
  python -X utf8 project_b/build_fan_essays.py --check         # 只报告是否需要更新
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "project_b"))
from song_resolver import resolve as resolve_song  # noqa: E402  复用共享解析器（三级名称库 + 别名表）
LOCAL_INDEX = Path(r"E:\wx\论文素材_王晰作传\歌迷文章（含已发表）\_转换_markdown\_index.json")
OUT = DATA / "fan_essays.json"
# 人工确认字段（作者/发表/授权）：按曲名覆盖默认值
# 2026-09-11 用户确认：以下三篇已在**期刊《乐器》**刊出，并在**国家乐器信息中心微信平台**推送。
# 其中两篇的正式著录已存在于 data/literature.json（作者/期号/页码），此处复用，并在页面上与文献索引互链。
PUBLISHED: dict[str, dict] = {
    "向着太阳": {
        "published": "已发表（期刊《乐器》2021 第03期，69-71）",
        "authors": "王玥童、宋子翾",
        "platform": "国家乐器信息中心微信平台",
        "journal_title": "浅谈王晰&Vitas《向着太阳》歌曲合作中的差异化音色美学",
    },
    "如果云知道+云一定知道": {
        "published": "已发表（期刊《乐器》2021 第04期，72-73）",
        "authors": "王童",
        "platform": "国家乐器信息中心微信平台",
        "journal_title": "浅谈王晰《如果云知道》+《云一定知道》的改编艺术",
    },
    "茕茕": {
        "published": "已发表（据维护者记录；《乐器》2021 年第 3、4 期同批，期号与页码待核）",
        "authors": "待补（公开著录未见署名，待核）",
        "platform": "国家乐器信息中心微信平台",
        "journal_title": "浅谈王晰《茕茕》的演唱处理与情感表达",
    },
}
OVERRIDES: dict[str, dict] = {}
# 未发表稿件的默认署名（2026-09-11 用户指定）：歌迷赏析系列署笔名「静观」
DEFAULT_AUTHOR = "静观"
DEFAULT_PUBLISHED = "待核（发表状态待确认；如已在别处刊出请告知）"


def build() -> dict:
    if not LOCAL_INDEX.exists():
        raise SystemExit(f"本地索引不存在：{LOCAL_INDEX}（先跑 tools/fan_essays_convert.py）")
    idx = json.loads(LOCAL_INDEX.read_text(encoding="utf-8"))["items"]
    items, by_source = [], {}
    for i, it in enumerate(sorted(idx, key=lambda x: int(re.match(r"(\d+)", x["file"]).group(1))
                                 if re.match(r"(\d+)", x["file"]) else 99), 1):
        raw_song = re.sub(r"[《》]", "", str(it["song"] or "")).strip()
        r = resolve_song(raw_song)
        parts_info = None
        # 作品与组曲的归属仅依据歌曲索引，不再读取已撤回的旧声学数值。
        from song_resolver import medley_parts, album_tracks, split_titles
        mp = medley_parts(raw_song)
        if mp:
            parts_info = {"kind": "medley", "parts": [{"song": t} for t in mp]}
            r = {"canonical": raw_song, "source": "medley", "kind": "song",
                 "matched": "组曲展开", "norm": r.get("norm")}
        else:
            tracks = album_tracks(raw_song) if "专辑" in raw_song else []
            if tracks:
                parts_info = {"kind": "album", "album": re.sub(r"^专辑", "", raw_song),
                              "tracks": [{"song": t} for t in tracks]}
                r = {"canonical": raw_song, "source": "album", "kind": "album",
                     "matched": "整张专辑", "norm": r.get("norm")}
        if r.get("source") == "none" and not parts_info:
            # 合写名称保持原名；分曲识别单独列出，不能将一首命中当作整组命中。
            parts = split_titles(raw_song)
            if len(parts)>1:
                parts_info = {"kind": "combined_title", "status": "needs_review",
                              "parts": [{"song": t} for t in parts]}
        by_source[r["source"]] = by_source.get(r["source"], 0) + 1
        o = OVERRIDES.get(raw_song, {})
        pub = PUBLISHED.get(raw_song, {})
        items.append({
            "no": i,
            "song": raw_song,
            "title": re.sub(r"\s+", " ", it.get("title") or "").strip()[:90] or f"《{raw_song}》赏析",
            "chars": it.get("chars"), "written": it.get("mtime", ""),
            "author": o.get("author") or it.get("author_hint") or pub.get("authors") or DEFAULT_AUTHOR,
            "published": o.get("published") or pub.get("published") or DEFAULT_PUBLISHED,
            "platform": o.get("platform") or pub.get("platform") or "",
            "journal_title": pub.get("journal_title") or "",
            "rights": o.get("rights") or ("已公开发表（著作权归作者与刊物）；本站仍不转载全文"
                                          if pub else "待确认（本站未转载全文）"),
            "resolved": {"canonical": r.get("canonical"), "source": r.get("source"),
                         "kind": r.get("kind"), "matched": r.get("matched", "精确")},
            "parts": parts_info,
            "acoustic": None,
        })
    return {
        "schema": 2,
        "acoustic_status": "legacy_withdrawn",
        "current_acoustic_source": "data/acoustic_usable_v1.json",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": "歌迷赏析（民间评论）索引。全文为作者著作权内容，本站不转载；发表与授权状态待作者确认。"
                "署名规则（2026-09-11）：已在《乐器》刊出的三篇按公开著录写作者（王童／王玥童、宋子翾／第三篇公开著录未见署名，标待补），"
                "其余稿件署笔名「静观」。"
                "曲名解析复用仓库既有归一化与别名表，按「巡演歌单 → 演出活动表 → 全量曲库」三级查找；"
                "旧版声学互证已撤回；本索引仅登记作品归属与文章元数据，不以旧数证明演唱能力。",
        "source": "歌迷投稿（本地文件记录日期 2024-07，不等同首发日期；全文本地留存，未进公开仓库）",
        "rights": {"policy": "全文不转载、不提供下载；如作者授权，可另设摘要或全文页",
                   "status": "待确认", "contact": "如为作者本人，欢迎通过站点投稿页联系授权与署名"},
        "counts": {"total": len(items),
                   "with_acoustic": 0,
                   "total_chars": sum(x["chars"] or 0 for x in items),
                   "resolved_by": by_source},
        "items": items,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    doc = build()
    new = json.dumps(doc, ensure_ascii=False, indent=1)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    comparable = lambda value: {k:v for k,v in value.items() if k != "generated_at"}
    same = comparable(json.loads(old)) == comparable(doc) if old else False
    if a.check:
        print(f"[检查] {'已最新' if same else '需要更新'}｜{doc['counts']}")
        return 0 if same else 1
    if not same:
        OUT.write_text(new, encoding="utf-8")
    print(f"[OK] {OUT.name}｜{doc['counts']['total']} 篇 / {doc['counts']['total_chars']} 字"
          f"｜声学旧互证已撤回")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
