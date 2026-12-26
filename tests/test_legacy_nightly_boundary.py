# -*- coding: utf-8 -*-
from __future__ import annotations
import ast
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"project_b"))
import legacy_nightly_boundary as b
import build_nightly_report as n

class LegacyNightlyBoundaryTests(unittest.TestCase):
    def test_stage_additive_and_idempotent(self):
        old={"schema":1,"policy":{"capability":"historical"},
             "summary":{"lowest":{"note":"A#1","hz":57.8},"n_claimable":1},
             "rows":[{"claimable":True,"low_hz":57.8}],
             "by_song":[{"song":"example","versions":[{"low_hz":57.8}]}],
             "by_tour":[{"lowest_hz":57.8}],"live_vs_studio":[{"studio_reach":{"hz":57.8}}],
             "live_vs_studio_pairs":[{"live_hz":57.8}],"live_vs_studio_pair_stats":{"included":1},
             "album_tour_sync":[{"tour":"example","shows":1}]}
        new=b.mark_stage(old)
        self.assertTrue(b.verify_stage(new))
        self.assertEqual(new,b.mark_stage(new))
        self.assertTrue(old["rows"][0]["claimable"])
        self.assertEqual(new["rows"][0]["low_hz"],old["rows"][0]["low_hz"])
        self.assertEqual(new["summary"]["lowest"]["hz"],57.8)
        # The downstream old-archive exclusion updater replaces these dictionaries.
        # It must add the same boundary back to both newly-created records.
        replaced=copy.deepcopy(new)
        replaced["summary"]["lowest"]={"hz":61.7}
        replaced["summary"]["lowest_excluded"]={"hz":57.8}
        with self.assertRaises(ValueError): b.verify_stage(replaced)
        corrected=b.mark_stage(replaced)
        self.assertTrue(b.verify_stage(corrected))
        self.assertFalse(corrected["summary"]["lowest_excluded"]["claimable_current"])
        for writer_name in ("apply_sub_b1_marks.py","fix_stage_derived.py","apply_source_of_record.py"):
            writer=ast.parse((ROOT/"project_b"/writer_name).read_text("utf-8"))
            calls=[x.func.id for x in ast.walk(writer) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name)]
            self.assertIn("mark_stage",calls,writer_name)
            self.assertIn("verify_stage",calls,writer_name)
        self.assertFalse(new["rows"][0]["claimable_current"])
        self.assertEqual(new["album_tour_sync"],old["album_tour_sync"])
        bad=copy.deepcopy(new); del bad["by_song"][0]["versions"][0]["current_source"]
        with self.assertRaises(ValueError): b.verify_stage(bad)

    def test_nightly_new_and_old_labels_keep_private_raw_only(self):
        raw="[2026-12-25 23:33:10] =====\n候选 4 条｜本次处理 2 条\n[run] · 例曲｜BV123abc｜\n现场层：素材 1135 条｜最低稳定音 B1 61.5Hz（旧）\n[2026-12-26 12:01:10] =====\n候选 3 条｜本次处理 1 条\n现场层：素材 1159 条｜历史旧管线读数（非现行） A#1 57.8Hz（例）"
        r=n.parse_runs(raw)
        self.assertEqual(len(r),2)
        self.assertEqual(r[0]["lowest"],"B1 61.5Hz")
        self.assertEqual(r[1]["lowest"],"A#1 57.8Hz")
        pub=n.public_payload(r,"2026-12-26 16:00")
        self.assertTrue(b.verify_nightly(pub))
        self.assertEqual(pub,b.mark_nightly(pub))
        self.assertEqual(pub["runs"][0]["materials"],1159)
        self.assertIsNone(pub["runs"][0]["lowest"])
        self.assertNotIn("57.8",json.dumps(pub))
        self.assertNotIn("61.5",json.dumps(pub))
        self.assertIn("57.8",n.private_markdown(r))
        self.assertIn("非现行",n.private_markdown(r))
        bad=copy.deepcopy(pub); bad["runs"][0]["lowest"]="A#1 57.8Hz"
        with self.assertRaises(ValueError): b.verify_nightly(bad)

    def test_nightly_isolated_generator_does_not_modify_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); raw=p/"log.txt"; md=p/"private.md"; pub=p/"public.json"
            raw.write_text("[2026-12-26 12:01:10] =====\n现场层：素材 1159 条｜历史旧管线读数（非现行） A#1 57.8Hz（例）",encoding="utf-8")
            before=raw.read_bytes()
            n.main(log_path=raw,out_path=md,pub_path=pub)
            self.assertEqual(before,raw.read_bytes())
            self.assertTrue(b.verify_nightly(json.loads(pub.read_text("utf-8"))))
            self.assertIn("57.8",md.read_text("utf-8"))
            self.assertNotIn("57.8",pub.read_text("utf-8"))

    def test_actual_candidate_wip_artifacts(self):
        stage=json.loads((ROOT/"data/archive_stage_tour.json").read_text("utf-8"))
        night=json.loads((ROOT/"data/vocal_nightly_history.json").read_text("utf-8"))
        self.assertTrue(b.verify_stage(stage))
        self.assertTrue(b.verify_nightly(night))
        self.assertEqual(len(stage["rows"]),stage["summary"]["n_materials"])
        self.assertEqual(len(night["runs"]),30)

if __name__=="__main__": unittest.main(verbosity=2)
