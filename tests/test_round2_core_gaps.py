#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round2 三个实际代码缺口闭环回归（相对 b7e0579c7；只在隔离工作树/临时目录运行）。"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"
BASE_CANDIDATE_PARENT = "c6e7da25383cb4295f70d45c3ecdcf25ed91db83"
sys.path.insert(0, str(PB))


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def all_file_hashes(d: Path) -> dict:
    return {p.name: sha_file(p) for p in d.iterdir() if p.is_file()}


class BoundaryScopeTests(unittest.TestCase):
    def test_shared_helper_blocks_cross_sentence_comma_html_and_attributes(self):
        from boundary_language import unqualified_capability_hits
        forbidden = ["最高稳定音 F5", "最低稳定音 B1"]
        # 否定在跨句/逗号/HTML/属性中的唯一“不/未/非/无”不能豁免
        bad = [
            "不主张排名。已确认最高稳定音 F5",
            "不主张排名，已确认最高稳定音 F5",
            "不主张排名<span>已确认最高稳定音 F5</span>",
            "不主张排名<br>已确认最高稳定音 F5",
            "<div title='不'>已确认最高稳定音 F5</div>",
            "未确认别的。最高稳定音 F5",
            "并非结论。最高稳定音为 F5",
            "不反对<br>最高稳定音 F5",
            "无论怎样。最高稳定音 F5",
            "不论如何已确认最高稳定音 F5",
            "未主张但已确认最高稳定音 F5",
        ]
        for s in bad:
            self.assertTrue(unqualified_capability_hits(s, forbidden), s)
        # 紧邻、同子句、明确否定修饰允许
        good = [
            "不列为已确认最高音或最高稳定音",
            "不据此认定为已确认的最低演唱音",
            "未确认最高稳定音 F5",
            "不确认最高稳定音 F5",
            "并非最高稳定音 F5",
            "<p>不列为已确认最高音或最高稳定音。</p>",
        ]
        for s in good:
            self.assertEqual(unqualified_capability_hits(s, forbidden), [], s)

    def test_both_audit_wrappers_share_boundary_scope(self):
        import audit_statistical_claims as ast
        import audit_consistency as cons
        forbidden = ["最高稳定音 F5"]
        for s in ["不主张排名。已确认最高稳定音 F5", "不主张排名<span>已确认最高稳定音 F5</span>"]:
            self.assertTrue(ast.unqualified_capability_hits(s, forbidden), s)
            self.assertTrue(cons.unqualified_acoustic_hits(s, forbidden), s)
        self.assertEqual(ast.unqualified_capability_hits("未确认最高稳定音 F5", forbidden), [])
        self.assertEqual(cons.unqualified_acoustic_hits("未确认最高稳定音 F5", forbidden), [])


class StatisticalRound2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_r2_stat_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for rel in [
            "project_b/audit_statistical_claims.py", "project_b/boundary_language.py",
            "why.html", "index.html", "research.html", "vnext/index.html", "vnext/research.html", "llms.txt",
            "data/statistical_claims.json", "data/statistical_value_history.json", "data/statistical_errata.json",
            "data/archive_context_compare.json", "data/calibers.json", "data/acoustic_usable_v1.json",
        ]:
            dst = self.tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dst)

    def run_audit(self, root=None):
        root = root or self.tmp
        return subprocess.run([sys.executable, "-X", "utf8", str(root / "project_b" / "audit_statistical_claims.py")],
                              cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)

    def test_baseline_ok(self):
        r = self.run_audit()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_negation_scope_integration_fails_positive_claims_after_negated_sentence_html(self):
        for extra in ["<p>不主张排名。已确认最高稳定音 F5</p>", "<p>不主张排名<span>已确认最高稳定音 F5</span></p>"]:
            f = Path(tempfile.mkdtemp(prefix="wx409_r2_badneg_")); self.addCleanup(shutil.rmtree, f, True)
            shutil.copytree(self.tmp, f, dirs_exist_ok=True)
            p = f / "why.html"
            p.write_text(p.read_text("utf-8").replace("</main>", extra + "</main>"), "utf-8")
            r = self.run_audit(f)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("未限定声学能力", r.stdout)

    def test_p_values_must_be_paired_inside_history_section(self):
        f = Path(tempfile.mkdtemp(prefix="wx409_r2_pout_")); self.addCleanup(shutil.rmtree, f, True)
        shutil.copytree(self.tmp, f, dirs_exist_ok=True)
        p = f / "why.html"; t = p.read_text("utf-8")
        t = t.replace("p_all=0.8461、p_solo=0.8898", "（数值见档案说明）")
        t = t.replace("</main>", "<p>p_all=0.8461、p_solo=0.8898</p></main>")
        p.write_text(t, "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("历史统计区块未在同一说明中成对精确显示", r.stdout)

    def test_p_values_swapped_labels_fail(self):
        f = Path(tempfile.mkdtemp(prefix="wx409_r2_pswap_")); self.addCleanup(shutil.rmtree, f, True)
        shutil.copytree(self.tmp, f, dirs_exist_ok=True)
        p = f / "why.html"
        p.write_text(p.read_text("utf-8").replace("p_all=0.8461、p_solo=0.8898", "p_all=0.8898、p_solo=0.8461"), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("p_all 与主记录失配", r.stdout)
        self.assertIn("p_solo 与主记录失配", r.stdout)

    def test_p_values_conflicting_extra_declaration_fails(self):
        f = Path(tempfile.mkdtemp(prefix="wx409_r2_pconf_")); self.addCleanup(shutil.rmtree, f, True)
        shutil.copytree(self.tmp, f, dirs_exist_ok=True)
        p = f / "why.html"
        p.write_text(p.read_text("utf-8").replace("</main>", "<p>补充：p_all=0.8461、p_solo=0.8898；另 p_all=0.8462。</p></main>"), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("p_all 与主记录失配", r.stdout)

    def test_research_swapped_labels_fail(self):
        f = Path(tempfile.mkdtemp(prefix="wx409_r2_prswap_")); self.addCleanup(shutil.rmtree, f, True)
        shutil.copytree(self.tmp, f, dirs_exist_ok=True)
        p = f / "research.html"; t = p.read_text("utf-8")
        t = t.replace("p_all=0.8461、p_solo=0.8898", "p_all=0.8898、p_solo=0.8461")
        p.write_text(t, "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("research.html p_all 与主记录失配", r.stdout)


class ConsistencyRound2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_r2_cons_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for rel in [
            "project_b/audit_consistency.py", "project_b/audit_injections.py", "project_b/boundary_language.py",
            "stage.html", "vocal.html", "voice.html", "llms.txt", "legacy-home.html", "why.html", "acoustic-v1.html",
            "data/archive_stage_tour.json", "data/archive_stage.json", "data/archive_vocal_albums.json",
            "data/vocal_lineage.json", "data/acoustic_usable_v1.json",
        ]:
            src = ROOT / rel
            if src.exists():
                dst = self.tmp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)

    def run_consistency(self):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.tmp / "project_b" / "audit_consistency.py")],
                              cwd=str(self.tmp), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40)

    def test_strict_llms_baseline_ok(self):
        r = self.run_consistency()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_cross_sentence_negation_does_not_exempt_llms_claim(self):
        p = self.tmp / "llms.txt"
        p.write_text(p.read_text("utf-8") + "\n- 不主张排名。已确认最高稳定音 F5\n", "utf-8")
        r = self.run_consistency()
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("未把旧读数/未限定声学能力写成结论", r.stdout)

    def test_negated_forbidden_phrase_is_allowed_but_positive_not(self):
        p = self.tmp / "llms.txt"
        base = p.read_text("utf-8")
        p.write_text(base + "\n- 未确认最高稳定音 F5，仅作边界说明。\n", "utf-8")
        r = self.run_consistency()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        p.write_text(base + "\n- 不主张排名<span>已确认最高稳定音 F5</span>\n", "utf-8")
        r2 = self.run_consistency()
        self.assertNotEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("未把旧读数/未限定声学能力写成结论", r2.stdout)


class RegistryExposureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cur = json.loads((PB / "pipeline_registry.json").read_text("utf-8"))
        raw = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASE_CANDIDATE_PARENT}:project_b/pipeline_registry.json"])
        cls.base = json.loads(raw.decode("utf-8"))
        cls.base_by = {t.get("script"): t for t in cls.base["tasks"]}
        cls.cur_by = {t.get("script"): t for t in cls.cur["tasks"]}

    def test_absolute_paths_and_schedule_commands_not_expanded(self):
        txt = (PB / "pipeline_registry.json").read_text("utf-8")
        # 公开仓库的登记表零本机驱动盘/UNC/用户目录路径，零任务命令/参数/凭据
        machine = re.compile(r"(?i)(?<![A-Za-z0-9+/])[A-Za-z]:[\\/]+[^\s\"']*|\\\\[A-Za-z0-9_.-]+\\[^\s\"']*|/(?:Users|home)/[^\s\"']*")
        self.assertEqual(machine.findall(txt), [])
        self.assertTrue(all("cmd" not in (t.get("schedule") or {}) for t in self.cur["tasks"]))
        # 历史原有登记条目（脚本/菜单/计划任务名）保留，不删本地运营入口
        self.assertEqual(len(self.base["tasks"]), 356)
        self.assertEqual(len(self.cur["tasks"]), 382)
        self.assertTrue(set(self.base_by) <= set(self.cur_by))
        base_menus = {t.get("menu") for t in self.base["tasks"] if t.get("menu")}
        cur_menus = {t.get("menu") for t in self.cur["tasks"] if t.get("menu")}
        self.assertTrue(base_menus <= cur_menus)
        base_sched = {(t.get("schedule") or {}).get("name") for t in self.base["tasks"] if t.get("schedule")}
        cur_sched = {(t.get("schedule") or {}).get("name") for t in self.cur["tasks"] if t.get("schedule")}
        self.assertTrue(base_sched <= cur_sched)
        self.assertEqual(len(cur_sched), 61)
        # 路径只保留仓库相对形式；外部/私有映射与本地临时脚本不写路径
        rel_paths = [t["path"] for t in self.cur["tasks"] if t.get("path")]
        self.assertEqual(len(rel_paths), 281)
        for p in rel_paths:
            self.assertFalse(re.match(r"(?i)^[A-Z]:|^\\\\|^/", p), p)
            self.assertTrue((ROOT / p).is_file(), p)
        self.assertEqual({t["script"] for t in self.cur["tasks"] if t.get("local_only")}, {"verify_prediction.py"})

    def test_new_entries_use_relative_repo_paths_and_no_cmd_arguments(self):
        added = [t for k, t in self.cur_by.items() if k not in self.base_by]
        self.assertEqual(len(added), 26)
        abs_re = re.compile(r"(?i)^[A-Z]:[\\/]")
        new_paths = [t["path"] for t in added if t.get("path")]
        self.assertEqual(len(new_paths), 18)
        for p in new_paths:
            self.assertFalse(abs_re.match(p), p)
            self.assertTrue(p.startswith("project_b/"), p)
            self.assertTrue((ROOT / p).is_file(), p)
        expected_new_tasks = {
            "wx409_audio_gap_fill", "wx409_bili_collect_evening", "wx409_catalog_index_scan",
            "wx409_encyclopedia_monthly", "wx409_index_snapshot_catchup", "wx409_index_watch",
            "wx409_indexnow_daily", "wx409_listener_analyze", "wx409_listener_evening",
            "wx409_platform_catalog_monthly", "wx409_platform_metrics_daily", "wx409_qq_index_snapshot",
            "wx409_setlists_refresh", "wx409_voice_refresh", "wx409_xhs_daily",
        }
        base_task_names = {(t.get("schedule") or {}).get("name") for t in self.base["tasks"] if t.get("schedule")}
        cur_task_names = {(t.get("schedule") or {}).get("name") for t in self.cur["tasks"] if t.get("schedule")}
        self.assertEqual(cur_task_names - base_task_names, expected_new_tasks)
        allowed_sched_keys = {"name", "script", "next", "type", "start"}
        sensitive = re.compile(r"(?i)(?:password|passwd|secret|token|api[_-]?key|cookie|authorization|bearer|sk-[a-z0-9]{8,}|ghp_[a-z0-9]{8,}|xsec_token|--[a-z]|[A-Z]:[\\/]|/Users/|\\\\[A-Za-z0-9_.-]+\\)")
        for t in added:
            self.assertIsNone(sensitive.search(json.dumps(t, ensure_ascii=False)), t.get("script"))
            sch = t.get("schedule") or {}
            if sch:
                self.assertIn(sch.get("name"), expected_new_tasks)
                self.assertLessEqual(set(sch), allowed_sched_keys, sch)
                self.assertNotIn("cmd", sch)
        policy = self.cur.get("path_policy") or ""
        self.assertIn("相对路径", policy)
        self.assertIn("不写入公开登记表", policy)
        self.assertIsNone(re.search(r"[A-Z]:[\\/]", policy))

    def test_bili_alias_does_not_add_new_command_paths(self):
        for script, actual in (("bili_daily_ingest.py", "bili_merge_ingest.py"), ("bili_official_daily.py", "bili_collect.py")):
            old = self.base_by[script]["schedule"]
            new = self.cur_by[script]["schedule"]
            self.assertIn("cmd", old)
            self.assertNotIn("cmd", new)  # 旧命令不再公开；只保留安全别名
            self.assertEqual(new["actual_script"], actual)
            self.assertEqual(set(new["aliases"]), {script, actual})

    def test_local_task_view_resolves_relative_paths_at_runtime(self):
        import build_pipeline_views as bpv
        ps1 = bpv.gen_ps1(self.cur)
        self.assertIn("$repoRoot = Split-Path -Parent $PSScriptRoot", ps1)
        self.assertIn("Join-Path $repoRoot 'project_b/daily_platform_metrics.py'", ps1)
        self.assertIn("Join-Path $repoRoot 'project_b/xhs_daily.py'", ps1)
        self.assertNotIn("-Argument '-X utf8 \"\"'", ps1)  # 外部/私有任务由本地解析器补全，不生成空路径

    def test_audit_pipeline_still_exact_counts(self):
        r = subprocess.run([sys.executable, "-X", "utf8", str(PB / "audit_pipeline.py")], cwd=str(ROOT),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # 2026-12-25 final P0: retired old E-drive generate_voice_page.py step removed from deploy_all/registry.
        self.assertIn("deploy_all 步骤 139 个｜登记表 in_deploy 139 个", r.stdout)
        self.assertIn("bat 菜单 271 项｜分派 271 项", r.stdout)
        self.assertIn("计划任务 61 个｜登记表登记 61 个", r.stdout)


class KBVectorRound2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("bkv_r2_test", str(ROOT / "tools/build_kb_vectors.py"))
        cls.bkv = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.bkv)
        cls.bkv.qa_strict.main = lambda: 0

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_r2_kb_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    @staticmethod
    def fp(version="v1"):
        return {"algorithm": "test-fake-v1", "model": "BAAI/bge-small-zh-v1.5", "snapshot_ref": "fake",
                "components": {}, "digest": "fake-" + version}

    @staticmethod
    def fake_model(calls):
        class FakeModel:
            def get_sentence_embedding_dimension(self): return 512
            def encode(self, texts, **kw):
                import numpy as np
                calls.append(list(texts))
                out = []
                for t in texts:
                    h = hashlib.sha256(t.encode("utf-8")).digest()
                    out.append([(h[i % len(h)] / 255.0 - 0.5) + (i % 7) / 100.0 for i in range(512)])
                return np.asarray(out, dtype=np.float32)
        return FakeModel()

    def build(self, tmp, docs, fp, calls=None):
        calls = calls if calls is not None else []
        return self.bkv.main(["--sem-dir", str(tmp)], docs_override=docs, model_override=self.fake_model(calls), fingerprint_override=fp)

    def test_manifest_records_fingerprint_file_hashes_and_validation(self):
        docs = [{"id": "a", "type": "t", "text": "文档A"}, {"id": "b", "type": "t", "text": "文档B"}]
        self.assertEqual(self.build(self.tmp, docs, self.fp("v1")), 0)
        man = json.loads((self.tmp / "manifest.json").read_text("utf-8"))
        self.assertEqual(man["schema"], "kb-vectors/v2")
        self.assertEqual(man["model_fingerprint"], self.fp("v1"))
        self.assertEqual(set(man["index_files"]), {"docs.json", "doc_hashes.json", "vectors.bin", "graph.json"})
        for name, ent in man["index_files"].items():
            self.assertEqual(ent["sha256"], sha_file(self.tmp / name))
            self.assertEqual(ent["bytes"], (self.tmp / name).stat().st_size)
        val = man["validation"]
        self.assertEqual((val["doc_count"], val["vector_rows"], val["vector_dim"], val["vector_bytes"]), (2, 2, 512, 1024))
        self.assertEqual(val["doc_hashes_count"], 2)
        self.assertTrue(val["doc_hashes_match_docs"] and val["text_hashes_verified"] and val["row_order_verified"] and val["graph_valid"] and val["index_file_hashes_verified"])
        self.assertEqual(val["id_order_sha256"], val["row_order_sha256"])
        self.assertEqual(val["graph_nodes"], 2)
        self.assertEqual(len(val["id_order_sha256"]), 64)
        man_text = (self.tmp / "manifest.json").read_text("utf-8")
        self.assertNotIn(str(self.tmp), man_text)
        self.assertNotRegex(man_text, r"(?i)[A-Za-z]:[\\/]|/Users/|/home/")
        self.assertIsNotNone(self.bkv.load_old_state(self.tmp, self.fp("v1")))
        # 明文 docs/doc_hashes/graph 的内容哈希验证通过
        self.assertEqual(json.loads((self.tmp / "doc_hashes.json").read_text("utf-8")), {"a": sha_file_text("文档A"), "b": sha_file_text("文档B")})

    def test_same_length_tamper_of_any_index_file_fails_closed_and_preserves_old(self):
        docs = [{"id": "a", "type": "t", "text": "文档A"}, {"id": "b", "type": "t", "text": "文档B"}]
        self.build(self.tmp, docs, self.fp("v1"))
        base_bytes = {n: (self.tmp / n).read_bytes() for n in ["docs.json", "doc_hashes.json", "vectors.bin", "graph.json", "manifest.json"]}
        muts = {
            "vectors.bin": lambda b: bytes([b[0] ^ 0x01]) + b[1:],
            "docs.json": lambda b: b.replace("文档A".encode("utf-8"), "文档X".encode("utf-8"), 1),
            "graph.json": lambda b: b.replace(b'"a"', b'"z"', 1),
            "doc_hashes.json": lambda b: (b.replace(b"a", b"b", 1) if b[:1] == b"a" else b"0" + b[1:]),
        }
        for name, mut in muts.items():
            f = Path(tempfile.mkdtemp(prefix="wx409_r2_tamper_")); self.addCleanup(shutil.rmtree, f, True)
            for n, b in base_bytes.items(): (f / n).write_bytes(b)
            mb = mut((f / name).read_bytes())
            self.assertEqual(len(mb), len((f / name).read_bytes()), name)  # 保持同长度
            (f / name).write_bytes(mb)
            before = all_file_hashes(f)
            calls = []
            with self.assertRaises(RuntimeError, msg=name):
                self.build(f, docs, self.fp("v1"), calls)
            self.assertEqual(calls, [], name)  # 未进入编码
            self.assertEqual(all_file_hashes(f), before, name)  # 旧文件（含被篡改文件）不变，绝不覆盖

    def test_model_fingerprint_mismatch_same_dim_fails_closed(self):
        docs = [{"id": "a", "type": "t", "text": "文档A"}]
        self.build(self.tmp, docs, self.fp("v1"))
        before = all_file_hashes(self.tmp)
        calls = []
        with self.assertRaises(RuntimeError) as cm:
            self.build(self.tmp, docs, self.fp("v2"), calls)
        self.assertIn("指纹", str(cm.exception))
        self.assertEqual(calls, [])
        self.assertEqual(all_file_hashes(self.tmp), before)

    def test_legacy_index_without_fingerprint_refuses_reuse_then_rebuild_baseline_then_incremental(self):
        docs = [{"id": "a", "type": "t", "text": "文档A"}, {"id": "b", "type": "t", "text": "文档B"}]
        self.build(self.tmp, docs, self.fp("v1"))
        # 构造旧式（无 fingerprint/schema/index_files/validation，且无 doc_hashes.json）索引
        man = json.loads((self.tmp / "manifest.json").read_text("utf-8"))
        legacy = {k: man[k] for k in ("generated_at", "model", "dim", "quant", "doc_count", "topk", "size_bytes", "types", "qa_review")}
        (self.tmp / "manifest.json").write_text(json.dumps(legacy, ensure_ascii=False, indent=1), "utf-8")
        (self.tmp / "doc_hashes.json").unlink()
        before = all_file_hashes(self.tmp)
        calls = []
        with self.assertRaises(RuntimeError) as cm:
            self.build(self.tmp, docs, self.fp("v1"), calls)
        self.assertIn("--rebuild", str(cm.exception))
        self.assertIn("旧版", str(cm.exception))
        self.assertEqual(calls, [])
        self.assertEqual(all_file_hashes(self.tmp), before)  # 旧文件不变
        # 显式 --rebuild 全量重建建立可信基线
        calls = []
        self.assertEqual(self.bkv.main(["--sem-dir", str(self.tmp), "--rebuild"], docs_override=docs,
                                       model_override=self.fake_model(calls), fingerprint_override=self.fp("v1")), 0)
        self.assertEqual(calls, [["文档A", "文档B"]])
        man2 = json.loads((self.tmp / "manifest.json").read_text("utf-8"))
        self.assertEqual(man2["schema"], "kb-vectors/v2")
        self.assertEqual((man2["encoded_vectors"], man2["reused_vectors"], man2["rebuild_reason"]), (2, 0, "explicit --rebuild"))
        self.assertTrue((self.tmp / "doc_hashes.json").is_file())
        # 之后增量零编码，再改 1 条只编码 1 条
        calls = []
        self.build(self.tmp, docs, self.fp("v1"), calls)
        self.assertEqual(calls, [])
        docs2 = [docs[0], {"id": "b", "type": "t", "text": "文档B-改"}]
        calls = []
        self.build(self.tmp, docs2, self.fp("v1"), calls)
        self.assertEqual(calls, [["文档B-改"]])
        man3 = json.loads((self.tmp / "manifest.json").read_text("utf-8"))
        self.assertEqual((man3["reused_vectors"], man3["encoded_vectors"], man3["removed_docs"]), (1, 1, 0))
        self.bkv.validate_index(json.loads((self.tmp / "docs.json").read_text("utf-8")),
                                __import__("numpy").frombuffer((self.tmp / "vectors.bin").read_bytes(), dtype=__import__("numpy").int8).reshape(2, 512),
                                json.loads((self.tmp / "graph.json").read_text("utf-8")), man3,
                                files_bytes={n: (self.tmp / n).read_bytes() for n in ["docs.json", "doc_hashes.json", "vectors.bin", "graph.json"]})

    def test_write_atomic_rollback_success_removes_backup(self):
        for name, old in (("a.txt", b"oldA"), ("b.txt", b"oldB")):
            (self.tmp / name).write_bytes(old)
        orig_replace, orig_copy, orig_rm = self.bkv._replace, self.bkv._copy2, self.bkv._rmtree
        calls = {"n": 0}
        def bad_replace(src, dst):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("injected replace failure")
            return orig_replace(src, dst)
        self.bkv._replace, self.bkv._copy2 = bad_replace, orig_copy
        try:
            with self.assertRaises(OSError):
                self.bkv.write_atomic(self.tmp, {"a.txt": b"newA", "b.txt": b"newB"})
            self.assertEqual((self.tmp / "a.txt").read_bytes(), b"oldA")
            self.assertEqual((self.tmp / "b.txt").read_bytes(), b"oldB")
            self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith((".backup-", ".stage-"))], [])
        finally:
            self.bkv._replace, self.bkv._copy2 = orig_replace, orig_copy

    def test_write_atomic_rollback_failure_keeps_complete_backup(self):
        for name, old in (("a.txt", b"oldA"), ("b.txt", b"oldB")):
            (self.tmp / name).write_bytes(old)
        orig_replace, orig_copy, orig_rm = self.bkv._replace, self.bkv._copy2, self.bkv._rmtree
        calls = {"n": 0}
        def bad_replace(src, dst):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("injected replace failure")
            return orig_replace(src, dst)
        def bad_restore_copy(src, dst):
            if ".backup-" in str(src):
                raise OSError("injected restore failure")
            return orig_copy(src, dst)
        self.bkv._replace, self.bkv._copy2 = bad_replace, bad_restore_copy
        try:
            with self.assertRaises(RuntimeError) as cm:
                self.bkv.write_atomic(self.tmp, {"a.txt": b"newA", "b.txt": b"newB"})
            self.assertIn("保留完整备份", str(cm.exception))
            backups = [p for p in self.tmp.iterdir() if p.is_dir() and p.name.startswith(".backup-")]
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / "a.txt").read_bytes(), b"oldA")
            self.assertEqual((backups[0] / "b.txt").read_bytes(), b"oldB")
            self.assertEqual([p.name for p in self.tmp.iterdir() if p.is_dir() and p.name.startswith(".stage-")], [])
        finally:
            self.bkv._replace, self.bkv._copy2 = orig_replace, orig_copy

    def test_real_cache_fingerprint_shape_without_machine_path(self):
        snap = self.bkv.find_local_model()
        if not snap:
            self.skipTest("本机无真实模型缓存")
        fp = self.bkv.compute_model_fingerprint(snap)
        self.bkv.validate_fingerprint_shape(fp)
        self.assertEqual(fp["algorithm"], "sha256-tree-v1")
        self.assertEqual(len(fp["digest"]), 64)
        self.assertEqual(len(fp["weights_sha256"]), 64)
        self.assertEqual(len(fp["pooling_sha256"]), 64)
        for rel in ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "1_Pooling/config.json"]:
            self.assertIn(rel, fp["components"])
        txt = json.dumps(fp, ensure_ascii=False)
        self.assertNotIn(str(snap), txt)
        self.assertNotIn(str(Path.home()), txt)
        self.assertNotRegex(txt, r"(?i)[A-Za-z]:[\\/]|/Users/|/home/")


def sha_file_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


if __name__ == "__main__":
    unittest.main(verbosity=2)
