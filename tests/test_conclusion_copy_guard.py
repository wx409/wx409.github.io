# -*- coding: utf-8 -*-
"""Regression: conclusion_copy generator must share ONE current-use allowlist for both
the website JSON and the private biography/social MD; the website JSON bytes must stay
unchanged; withdrawn acoustic extremes in input data must never be regenerated."""
from __future__ import annotations
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "project_b" / "build_conclusion_copy.py"
SITE_JSON = ROOT / "data" / "share" / "conclusion_copy.json"
EXPECTED_GUARD_SHA256 = "53193721cd8ec5e9c2d21c3b29b34ed75b3eaffe0b019dbfcc7e5d954fce1ae8"
ACOUSTIC_TITLES = (
    "低音是整本曲库的基线",
    "一口气的长度",
    "颤音的跨年稳定性",
    "隔一晚再唱",
    "低音是主体不是点缀",
)


def _prepare_site(tmp: Path) -> tuple[Path, Path]:
    site = tmp / "site"
    (site / "project_b").mkdir(parents=True)
    (site / "data" / "share").mkdir(parents=True)
    (site / "data" / "derived").mkdir(parents=True)
    raw = tmp / "private_raw"
    raw.mkdir()
    baseline_json = json.loads(SITE_JSON.read_text(encoding="utf-8"))
    frozen = baseline_json["generated_at"]
    src = SRC.read_text(encoding="utf-8")
    old_raw = 'RAW = Path(r"E:\\wx\\论文素材_王晰作传\\原始材料")'
    if old_raw not in src:
        raise AssertionError("RAW constant not found in build_conclusion_copy.py")
    src = src.replace(old_raw, f'RAW = Path(r"{raw}")')
    old_date = "from datetime import date"
    if old_date not in src:
        raise AssertionError("date import not found in build_conclusion_copy.py")
    fake_date = (
        "from datetime import date as _real_date\n"
        "class date(_real_date):\n"
        f"    @classmethod\n    def today(cls):\n        return cls.fromisoformat({frozen!r})"
    )
    src = src.replace(old_date, fake_date, 1)
    script = site / "project_b" / "build_conclusion_copy.py"
    script.write_text(src, encoding="utf-8")
    shutil.copy2(ROOT / "project_b" / "vibrato_release.py", site / "project_b" / "vibrato_release.py")
    for name in (
        "archive_vocal_albums.json",
        "archive_long_notes.json",
        "archive_cross_night.json",
        "text_profile.json",
    ):
        shutil.copy2(ROOT / "data" / name, site / "data" / name)
    vib = ROOT / "data" / "derived" / "vibrato_spread.json"
    if vib.exists():
        shutil.copy2(vib, site / "data" / "derived" / "vibrato_spread.json")
    return site, raw


def _run(site: Path) -> tuple[subprocess.CompletedProcess, Path, Path]:
    script = site / "project_b" / "build_conclusion_copy.py"
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(script)],
        cwd=str(site),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc, site / "data" / "share" / "conclusion_copy.json", site.parent / "private_raw" / "结论成品_v1.md"


class ConclusionCopyGuardTests(unittest.TestCase):
    def test_guard_source_hash_is_dot_reviewed_fix(self):
        self.assertEqual(hashlib.sha256(SRC.read_bytes()).hexdigest(), EXPECTED_GUARD_SHA256)

    def test_json_bytes_unchanged_and_private_md_same_allowlist(self):
        with tempfile.TemporaryDirectory(prefix="conclusion_guard_") as td:
            site, _ = _prepare_site(Path(td))
            proc, out_json, out_md = _run(site)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            # Exact website JSON bytes stay identical to the committed public copy.
            self.assertEqual(out_json.read_bytes(), SITE_JSON.read_bytes())
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual([c["key"] for c in data["conclusions"]], ["language"])
            self.assertEqual(
                set(data["facts"]),
                {"short_pct", "q_pct", "fp_pct", "n_docs", "n_sent", "early_short", "recent_short", "early_n", "recent_n"},
            )
            md = out_md.read_text(encoding="utf-8")
            headings = re.findall(r"^##\s+\d+\.\s+(.+)$", md, flags=re.M)
            self.assertEqual(headings, ["他说话的样子（句法层）"])
            self.assertIn("与网站 JSON 使用同一许可清单", md)
            self.assertIn("本文件不生成声学宣传文案", md)
            for title in ACOUSTIC_TITLES:
                self.assertNotIn(title, md)
            for forbidden in ("最低稳定音", "一口气的长度", "Low C", "Hz", "B1"):
                self.assertNotIn(forbidden, md)

    def test_withdrawn_acoustic_extremes_in_input_cannot_leak_to_either_output(self):
        with tempfile.TemporaryDirectory(prefix="conclusion_guard_sentinel_") as td:
            site, _ = _prepare_site(Path(td))
            # Inject sentinel extreme values into the withdrawn acoustic inputs.
            va_path = site / "data" / "archive_vocal_albums.json"
            va = json.loads(va_path.read_text(encoding="utf-8"))
            va.setdefault("summary", {})["lowest"] = {
                "note": "B0", "hz": 30.87, "song": "旧声学极值哨兵"
            }
            va.setdefault("songs", []).append(
                {"title": "旧声学极值哨兵", "album": "哨兵专辑", "low_hz": 30.87, "vibrato_hz": 1.23}
            )
            va_path.write_text(json.dumps(va, ensure_ascii=False), encoding="utf-8")
            ln_path = site / "data" / "archive_long_notes.json"
            ln = json.loads(ln_path.read_text(encoding="utf-8"))
            ln["top"] = [
                {"dur_s": 9999.0, "note": "B0", "song": "旧极值长声哨兵"},
                {"dur_s": 8888.0, "note": "B0", "song": "旧极值长声哨兵2"},
            ]
            ln_path.write_text(json.dumps(ln, ensure_ascii=False), encoding="utf-8")
            cn_path = site / "data" / "archive_cross_night.json"
            cn = json.loads(cn_path.read_text(encoding="utf-8"))
            cn.setdefault("versions", {}).setdefault("v3_sep_vs_sep_8s", {})["rows"] = [
                {"song": "旧极值跨夜哨兵", "metrics_1009": {"vibrato_hz_median": 9.99},
                 "metrics_1010": {"vibrato_hz_median": 8.88}}
            ]
            cn_path.write_text(json.dumps(cn, ensure_ascii=False), encoding="utf-8")
            proc, out_json, out_md = _run(site)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(out_json.read_bytes(), SITE_JSON.read_bytes())
            md = out_md.read_text(encoding="utf-8")
            for sentinel in ("旧声学极值哨兵", "旧极值长声哨兵", "旧极值跨夜哨兵", "30.87", "9999", "B0", "8.88"):
                self.assertNotIn(sentinel, md)
                self.assertNotIn(sentinel, out_json.read_text(encoding="utf-8"))
            self.assertEqual(re.findall(r"^##\s+\d+\.\s+(.+)$", md, flags=re.M), ["他说话的样子（句法层）"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
