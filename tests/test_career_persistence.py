# -*- coding: utf-8 -*-
"""A: CAREER-001..005 persistence — activity/timeline overlay, controlled KB merge."""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
sys.path.insert(0, str(PB))
import build_kb_graph as bg
import career_errata_persistence as cp


def J(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class CareerPersistenceTests(unittest.TestCase):
    def test_activity_overlay_idempotent_and_fail_closed(self):
        ov = J("data/career_errata_batch2_overrides.json")
        # 从候选副本重建出的当前 activity_master 必须与覆盖行完全一致
        cur = J("data/activity_master.json")
        for key, t in ov["targets"].items():
            m = t["match"]; row = t["row"]; d = m.get("date_prefix") or m.get("date")
            hit = [x for x in cur["rows"] if (str(x.get("date", "")).startswith(d) or str(x.get("raw_date", "")).startswith(d))
                   and any(k in str(x.get("title", "")) + " " + str(x.get("raw_title", "")) for k in m.get("title_any", []))]
            self.assertEqual(len(hit), 1, key)
            self.assertEqual(hit[0], row, key)
        # 合成 E 原始行 -> 覆盖后等于核定行；重复调用幂等
        synthetic = [
            {"date": "2016-07-28", "title": "音乐剧《迈腾先生》（首触音乐剧/百老汇）", "city": "—", "note": "来源=百度百科", "songs": ["迈腾先生"], "source": "百科版", "status": "已核对（百科）"},
            {"date": "2024-06-01", "title": "音乐剧《光影少年》饰演幻影（首演）", "city": "北京", "note": "来源=百度百科；事件库匹配(3)", "songs": ["镜中的自己"], "source": "百科版", "status": "已核对（百科）"},
            {"date": "2026-11-20", "title": "草原之夜——来自可克达拉的歌谣", "city": "苏州", "note": "旧备注", "songs": [], "source": "百科版", "status": "旧"},
            {"date": "2026-11-21", "title": "草原之夜——来自可克达拉的歌谣", "city": "苏州", "note": "旧备注", "songs": [], "source": "百科版", "status": "旧"},
            {"date": "2027-02-27", "title": "有故事的歌音乐会", "city": "上海", "note": "旧含预售猜测", "songs": [], "source": "百科版", "status": "旧"},
        ]
        n = cp.apply_activity_overrides(synthetic)
        self.assertEqual(n, 5)
        again = copy.deepcopy(synthetic)
        self.assertEqual(cp.apply_activity_overrides(again), 5)
        self.assertEqual(again, synthetic)
        self.assertEqual(next(x for x in synthetic if x["raw_date"] == "2024-06-07")["date"], "2024-06")
        self.assertEqual(next(x for x in synthetic if x["raw_date"] == "2016-07-28")["songs"], [])
        # 缺目标行/多行歧义 -> fail-closed
        with self.assertRaises(cp.ErrataPersistenceError):
            cp.apply_activity_overrides(synthetic[:2])
        with self.assertRaises(cp.ErrataPersistenceError):
            cp.apply_activity_overrides(synthetic + [copy.deepcopy(synthetic[0])])

    def test_timeline_stable_ids_and_repair_from_drifted_fixture(self):
        tl = J("data/timeline.json")
        self.assertGreaterEqual(len(tl), 58)
        core, extensions = tl[:58], tl[58:]
        old = [int(e["kb_event_id"].split("t")[-1]) for e in core]
        self.assertEqual(len(old), len(set(old)))
        self.assertEqual(old[48], 48); self.assertEqual(old[49], 50); self.assertEqual(old[50], 52); self.assertEqual(old[-1], 59)
        self.assertEqual([int(e["kb_fact_id"][1:]) for e in core], [8 + x for x in old])
        for e in tl:
            self.assertNotIn(e["kb_event_id"], ("event:t049", "event:t051"))
            self.assertNotIn(e["kb_fact_id"], ("f0057", "f0059"))
        # 构造旧形态 fixture：两条苏州重复行 + 旧 2016/2024 文案 + 无 kb id -> 规范后必须等于当前 canonical
        drifted = []
        for e in core:
            e2 = {k: v for k, v in e.items() if k not in ("kb_event_id", "kb_fact_id")}
            if e2["date"] == "2026-11-20":
                dup = copy.deepcopy(e2); dup["title"] = "歌舞剧《草原之夜》苏州站（王晰饰垦荒者）"
                drifted += [e2, dup]
            elif e2["date"] == "2026-11-21":
                dup = copy.deepcopy(e2); dup["title"] = "歌舞剧《草原之夜》苏州站第二场（王晰饰垦荒者）"
                drifted += [e2, dup]
            elif e2.get("verification_status") == "pending_original":
                e2["title"] = "首触音乐剧：音乐剧《M先生》饰演一角（百老汇触电）"; e2["date"] = "2016-07-28"; drifted.append(e2)
            elif e2.get("verification_status") == "cast_confirmed_personal_dates_pending":
                e2["title"] = "音乐剧《光影少年》饰演「幻影」（首次挑战音乐剧，唱段《镜中的自己》）"; e2["date"] = "2024-06-07"; drifted.append(e2)
            else:
                drifted.append(e2)
        self.assertEqual(len(drifted), 60)
        drifted += copy.deepcopy(extensions)
        repaired = cp.apply_timeline_overrides(drifted)
        self.assertEqual(repaired, tl)
        if extensions:
            extra = copy.deepcopy(extensions[0]); extra.pop("kb_event_id")
            with self.assertRaises(cp.ErrataPersistenceError): cp.apply_timeline_overrides(core + [extra])
            with self.assertRaises(cp.ErrataPersistenceError): cp.apply_timeline_overrides(tl + [extensions[0]])
            bad = copy.deepcopy(extensions[0]); bad["evidence_links"] = []
            with self.assertRaises(cp.ErrataPersistenceError): cp.apply_timeline_overrides(core + [bad])
        # 缺失 CAREER 条目 -> fail-closed
        with self.assertRaises(cp.ErrataPersistenceError):
            cp.apply_timeline_overrides([e for e in drifted if "光影少年" not in e.get("title", "")])

    def test_controlled_merge_real_build_preserves_every_existing_id_and_tombstone(self):
        kb = ROOT / "data/kb"
        old_e_doc = J("data/kb/entities.json"); old_f = J("data/kb/facts.json"); old_r = J("data/kb/relations.json")
        old_e = old_e_doc["entities"]
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            for n in ("entities.json", "facts.json", "relations.json", "manifest.json", "kb_digest.md"):
                shutil.copy(kb / n, t / n)
            saved_out = bg.OUT
            try:
                bg.OUT = t
                fresh = bg.build(force=True)   # real fresh base + controlled merge, write only temp
            finally:
                bg.OUT = saved_out
            new_e = json.loads((t / "entities.json").read_text(encoding="utf-8"))["entities"]
            new_f = json.loads((t / "facts.json").read_text(encoding="utf-8"))
            new_r = json.loads((t / "relations.json").read_text(encoding="utf-8"))
            rk = lambda x: (x.get("source"), x.get("type"), x.get("target"), str(x.get("context")), str(x.get("source_ref")))
            self.assertEqual(set(old_e) - set(new_e), set())
            self.assertEqual({x["id"] for x in old_f} - {x["id"] for x in new_f}, set())
            self.assertEqual({rk(x) for x in old_r} - {rk(x) for x in new_r}, set())
            self.assertGreaterEqual(len(new_e), len(old_e)); self.assertGreaterEqual(len(new_f), len(old_f)); self.assertGreaterEqual(len(new_r), len(old_r))
            self.assertGreaterEqual(len(new_e), 1706); self.assertGreaterEqual(len(new_f), 1742); self.assertGreaterEqual(len(new_r), 2375)
            for eid in ("event:t049", "event:t051"):
                self.assertEqual(new_e[eid]["type"], "merged_duplicate")
            nf = {x["id"]: x for x in new_f}
            for fid in ("f0057", "f0059"):
                self.assertEqual(nf[fid]["property"], "merged_duplicate")
            for fid in ("f0018", "f0020", "f0036", "f0056", "f0058", "f0065"):
                self.assertEqual(nf[fid], {x["id"]: x for x in old_f}[fid])
            for eid in ("event:t010", "event:t012", "event:t028", "event:t048", "event:t050", "event:t057"):
                self.assertEqual(new_e[eid], old_e[eid])
            # 旧非目标文档/事实未被替换：comments 记录仍在且内容不变
            oldf = {x["id"]: x for x in old_f}
            for fid in ("f1176", "f1177", "f1211", "f1742"):
                self.assertEqual(nf[fid], oldf[fid])
            # 旧 voice 实体仍在
            self.assertIn("voice_episode", {v.get("type") for k, v in new_e.items() if k in old_e})
            # 二次 build 幂等（temp 中现有 = merged，fresh 再合并不增不减）
            before_ids = (set(new_e), {x["id"] for x in new_f}, {rk(x) for x in new_r})
            bg.OUT = t
            try:
                bg.build(force=True)
            finally:
                bg.OUT = saved_out
            e2 = json.loads((t / "entities.json").read_text(encoding="utf-8"))["entities"]
            f2 = json.loads((t / "facts.json").read_text(encoding="utf-8")); r2 = json.loads((t / "relations.json").read_text(encoding="utf-8"))
            self.assertEqual((set(e2), {x["id"] for x in f2}, {rk(x) for x in r2}), before_ids)

    def test_merge_fail_closed_on_tombstone_loss_or_bad_existing(self):
        old_e_doc = J("data/kb/entities.json"); old_e = old_e_doc["entities"]; old_f = J("data/kb/facts.json"); old_r = J("data/kb/relations.json")
        fresh = bg.KB()
        # 人为破坏墓碑 -> 拒绝（不得用 fresh base 悄悄补齐/丢弃）
        e_bad = copy.deepcopy(old_e_doc); del e_bad["entities"]["event:t049"]
        with self.assertRaises(bg.KBMergeError):
            bg.merge_with_existing(e_bad, old_f, old_r, fresh)
        e_bad2 = copy.deepcopy(old_e_doc); e_bad2["entities"]["event:t051"]["type"] = "event"
        with self.assertRaises(bg.KBMergeError):
            bg.merge_with_existing(e_bad2, old_f, old_r, fresh)
        f_bad = [x for x in old_f if x["id"] != "f0059"]
        with self.assertRaises(bg.KBMergeError):
            bg.merge_with_existing(old_e_doc, f_bad, old_r, fresh)
        # fresh 为空时安全保留全部既有记录（不会缩水）
        m = bg.merge_with_existing(old_e_doc, old_f, old_r, fresh)
        self.assertEqual(len(m.entities), len(old_e)); self.assertEqual(len(m.facts), len(old_f)); self.assertEqual(len(m.relations), len(old_r))
        # 若既有保护实体缺失也 fail-closed
        e_bad3 = copy.deepcopy(old_e_doc); del e_bad3["entities"]["event:t057"]
        with self.assertRaises(bg.KBMergeError):
            bg.merge_with_existing(e_bad3, old_f, old_r, fresh)
        # 不得硬锁计数：源码不写死 1706/1742/2375/5803 作为通过条件
        src = (PB / "build_kb_graph.py").read_text(encoding="utf-8")
        for lit in ("1706", "1742", "2375", "5803"):
            self.assertNotIn(lit, src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
