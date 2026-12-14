#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把现有 talk / phrase / claim / show / occurrence 资产接入 phase0.db。

这是 Phase 0 的扩展层，不替换 base 8 张表：
  person / venue / show / occurrence / talk / phrase / claim

用法：
  python -X utf8 project_b/build_phase0_extensions.py
注意：build_song_registry.py 会删除并重建 phase0.db；
      重建 registry 后需要再跑本脚本。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
DB = ROOT / "temp" / "phase0" / "phase0.db"
OUT = ROOT / "temp" / "phase0" / "phase0_extensions_summary.json"


def load(name, default=None):
    p = DATA / name
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default if default is not None else {}


def sha(s: str, n: int = 10) -> str:
    return hashlib.sha1(str(s).encode("utf-8")).hexdigest()[:n]


def date_from_text(s: str) -> str:
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", str(s or ""))
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return ""


def main() -> int:
    if not DB.exists():
        raise SystemExit(f"phase0.db 不存在: {DB}")
    con = sqlite3.connect(DB)
    cur = con.cursor()
    for t in ("talk", "phrase", "claim", "occurrence", "show", "venue", "person"):
        cur.execute(f"DROP TABLE IF EXISTS {t}")
    cur.executescript(
        """
        CREATE TABLE person (
            person_id TEXT PRIMARY KEY, name TEXT, aliases_json TEXT, role TEXT, source TEXT
        );
        CREATE TABLE venue (
            venue_id TEXT PRIMARY KEY, name TEXT, city TEXT, source TEXT
        );
        CREATE TABLE show (
            show_id TEXT PRIMARY KEY, date TEXT, city TEXT, tour TEXT, theme TEXT,
            venue_id TEXT, venue TEXT, scene TEXT, source TEXT, n_songs INT
        );
        CREATE TABLE occurrence (
            occurrence_id TEXT PRIMARY KEY, show_id TEXT, date TEXT, city TEXT, tour TEXT,
            venue_id TEXT, work_id TEXT, work_ids_json TEXT, title TEXT, order_no INT,
            mode TEXT, role TEXT, segment TEXT, note TEXT, source TEXT
        );
        CREATE TABLE talk (
            talk_id TEXT PRIMARY KEY, speaker_id TEXT, speaker_name TEXT, speaker_status TEXT,
            text TEXT, source_type TEXT, source_ref TEXT, source_url TEXT, date TEXT,
            timecode TEXT, show_id TEXT, city TEXT, tour TEXT, program_id TEXT, episode TEXT,
            fidelity TEXT, review_status TEXT, raw_json TEXT
        );
        CREATE TABLE phrase (
            phrase_id TEXT PRIMARY KEY, text TEXT, type TEXT, source TEXT, curated INT,
            rights TEXT, mood TEXT, verified INT, quality TEXT, raw_json TEXT
        );
        CREATE TABLE claim (
            claim_id TEXT PRIMARY KEY, claim_text TEXT, claim_type TEXT, subject TEXT,
            metric TEXT, confidence TEXT, review_status TEXT, source TEXT,
            source_url TEXT, talk_ids_json TEXT, raw_json TEXT
        );
        CREATE INDEX idx_occurrence_work ON occurrence(work_id);
        CREATE INDEX idx_occurrence_show ON occurrence(show_id);
        CREATE INDEX idx_talk_source ON talk(source_type);
        CREATE INDEX idx_phrase_type ON phrase(type);
        CREATE INDEX idx_claim_subject ON claim(subject);
        """
    )

    # ---------- person ----------
    cur.execute(
        "INSERT OR REPLACE INTO person VALUES (?,?,?,?,?)",
        ("person:wangxi", "王晰",
         json.dumps(["王晰", "王晰Elvis", "低音炮", "Low C", "晰哥"], ensure_ascii=False),
         "singer", "data/kb/entities.json + 人物卡 bootstrap"),
    )

    # ---------- venue / show / occurrence ----------
    sl = load("setlists.json", {}).get("setlists", {})
    ss = load("songs_shows_index.json", {})
    ss_by_title = {s.get("title"): s for s in (ss.get("songs") or []) if isinstance(s, dict)}

    venue_ids = {}
    show_rows = []
    occ_rows = []
    for date in sorted(sl):
        r = sl[date]
        venue = str(r.get("venue") or "").strip()
        city = str(r.get("city") or "").strip()
        vid = None
        if venue and venue != "待补":
            vid = "venue:" + sha(venue + "|" + city)
            if vid not in venue_ids:
                venue_ids[vid] = (vid, venue, city, "data/setlists.json")
        show_id = f"show:{date}"
        show_rows.append((
            show_id, date, city, r.get("tour") or "", r.get("theme") or "",
            vid, venue, r.get("scene") or "", "data/setlists.json",
            len(r.get("songs") or []),
        ))
        for i, s in enumerate(r.get("songs") or []):
            title = str(s.get("title") or "").strip()
            info = ss_by_title.get(title) or {}
            wids = info.get("work_ids") or ([info.get("work_id")] if info.get("work_id") else [])
            note = str(s.get("note") or "")
            mode = "串烧" if ("+" in title or "＋" in title) else None
            segment = "点歌" if "点歌" in note else ("返场" if ("返场" in note or "encore" in note.lower()) else None)
            occ_rows.append((
                f"occ:{date}:{i:03d}", show_id, date, city, r.get("tour") or "",
                vid, info.get("work_id"), json.dumps(wids, ensure_ascii=False),
                title, s.get("order"), mode, None, segment, note, "data/setlists.json",
            ))
    cur.executemany("INSERT INTO venue VALUES (?,?,?,?)", list(venue_ids.values()))
    cur.executemany("INSERT INTO show VALUES (?,?,?,?,?,?,?,?,?,?)", show_rows)
    cur.executemany("INSERT INTO occurrence VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", occ_rows)

    # ---------- talk ----------
    talk_rows = []
    # 1) tour talk 逐句
    tt = load("tour_talks_sentences.json", {})
    for gi, g in enumerate(tt.get("groups") or []):
        for ii, item in enumerate(g.get("items") or []):
            source = str(item.get("source") or "")
            date = date_from_text(source)
            show_id = f"show:{date}" if date and date in sl else None
            for si, s in enumerate(item.get("sentences") or []):
                talk_rows.append((
                    f"talk:tour:{gi}:{ii}:{si}", None, "王晰/嘉宾（待分）", "unassigned",
                    s.get("text") or "", "tour_talk", item.get("bv") or source,
                    "", date, s.get("timecode") or "", show_id,
                    item.get("city") or g.get("city") or "", item.get("tour") or g.get("tour") or "",
                    None, item.get("part_title") or "", "transcript", "speaker_pending",
                    json.dumps({"source": source, "part": item.get("part"),
                                "part_title": item.get("part_title"),
                                "start_s": s.get("start_s"), "end_s": s.get("end_s")},
                               ensure_ascii=False),
                ))
    # 2) 小酒馆可引用金句
    tavern = load("tavern_citable.json", {})
    for i, it in enumerate(tavern.get("items") or []):
        talk_rows.append((
            f"talk:tavern:{i:04d}", "person:wangxi", "王晰", "source_labeled",
            it.get("quote") or "", "tavern_citable", it.get("episode") or "",
            it.get("url") or "", "", it.get("time") or "", None, "", "",
            "program:tavern", it.get("theme") or "", "quote", "source_labeled",
            json.dumps(it, ensure_ascii=False),
        ))
    # 3) 7 条逐字稿引语
    for i, it in enumerate(load("quotes.json", {}).get("quotes") or []):
        talk_rows.append((
            f"talk:quote:{i:03d}", "person:wangxi", "王晰", "unverified",
            it.get("text") or "", "quote", it.get("source_transcript_id") or "",
            it.get("source_url") or "", it.get("date") or "", it.get("ts") or "",
            f"show:{it.get('date')}" if it.get("date") else None,
            it.get("city") or "", "", None, "", "transcript", "unverified",
            json.dumps(it, ensure_ascii=False),
        ))
    cur.executemany("INSERT INTO talk VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", talk_rows)

    # ---------- phrase ----------
    pb = load("phrase_bank.json", {})
    phrase_rows = []
    for i, it in enumerate(pb.get("items") or []):
        phrase_rows.append((
            f"phrase:{i:04d}", it.get("text") or "", it.get("type") or "",
            it.get("source") or "", int(bool(it.get("curated"))), it.get("rights") or "",
            it.get("mood") or "", int(bool(it.get("verified"))), it.get("quality") or "",
            json.dumps(it, ensure_ascii=False),
        ))
    cur.executemany("INSERT INTO phrase VALUES (?,?,?,?,?,?,?,?,?,?)", phrase_rows)

    # ---------- claim ----------
    claim_rows = []
    for it in load("claims.json", {}).get("claims") or []:
        claim_rows.append((
            "claim:" + str(it.get("id") or sha(json.dumps(it, ensure_ascii=False))),
            it.get("claim") or "", it.get("claim_type") or "analytical", "",
            it.get("measurement") or "", "", "analytical", "data/claims.json", "",
            "", json.dumps(it, ensure_ascii=False),
        ))
    for it in load("citable_claims.json", {}).get("claims") or []:
        claim_rows.append((
            "citable:" + str(it.get("id") or sha(json.dumps(it, ensure_ascii=False))),
            it.get("sentence") or "", "measured", it.get("song") or "",
            it.get("metric") or "", "", "measured", "data/citable_claims.json", "",
            "", json.dumps(it, ensure_ascii=False),
        ))
    cur.executemany("INSERT INTO claim VALUES (?,?,?,?,?,?,?,?,?,?,?)", claim_rows)

    con.commit()
    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "tables": {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                   for t in ("person", "venue", "show", "occurrence", "talk", "phrase", "claim")},
        "base_tables": {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                        for t in ("source", "work", "version", "program", "tour_song",
                                  "variant_group", "measured", "metric_snapshot")},
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
