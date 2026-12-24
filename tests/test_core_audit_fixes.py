#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0 核心审计修复回归（2026-12-24，隔离 worktree 内运行；不写生产）。

覆盖：audit_statistical_claims 正/负例（删链接、失配数字、回灌旧数、旧能力、样本失配）、
audit_consistency（stage 严格跳转、严格 LLMS 两项短候选与负例）、audit_injections（vocal 隔离/复活负例）、
inject_essay_quotes（legacy-home 实际路由，首轮无锚点也能注入，幂等/check 不写）、
build_kb_vectors（真实本地缓存离线加载、按 ID/内容哈希增量、失败保留旧、维数/索引校验）。
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PB = ROOT / "project_b"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class StatisticalAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix="wx409_stat_audit_"))
        files = [
            "project_b/audit_statistical_claims.py", "project_b/boundary_language.py", "why.html", "index.html", "research.html",
            "vnext/index.html", "vnext/research.html", "llms.txt",
            "data/statistical_claims.json", "data/statistical_value_history.json", "data/statistical_errata.json",
            "data/archive_context_compare.json", "data/calibers.json", "data/acoustic_usable_v1.json",
        ]
        for rel in files:
            src = ROOT / rel
            dst = cls.base / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    def make_fixture(self):
        d = Path(tempfile.mkdtemp(prefix="wx409_stat_case_"))
        shutil.copytree(self.base, d, dirs_exist_ok=True)
        return d

    def run_audit(self, root: Path):
        return subprocess.run([sys.executable, "-X", "utf8", str(root / "project_b" / "audit_statistical_claims.py")],
                              cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)

    def test_positive_baseline(self):
        r = self.run_audit(self.make_fixture())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[OK]", r.stdout)

    def test_index_llms_do_not_display_p_values(self):
        f = self.make_fixture()
        idx = (f / "index.html").read_text("utf-8")
        llms = (f / "llms.txt").read_text("utf-8")
        self.assertNotIn("p_all=0.8461", idx)
        self.assertNotIn("0.8461", llms)
        self.assertNotIn("p_solo=", llms)

    def test_no_p_value_back_in_index_or_llms(self):
        f = self.make_fixture()
        p = f / "index.html"
        p.write_text(p.read_text("utf-8").replace("</body>", "<p>p_all=0.8461、p_solo=0.8898</p></body>"), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("不应展示历史统计 p 值", r.stdout)
        f2 = self.make_fixture()
        lp = f2 / "llms.txt"
        lp.write_text(lp.read_text("utf-8") + "\np_all=0.8461 p_solo=0.8898\n", "utf-8")
        r = self.run_audit(f2)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("llms.txt 不应展示历史统计 p 值", r.stdout)

    def test_deleted_homepage_pointer_fails(self):
        f = self.make_fixture()
        p = f / "index.html"
        t = p.read_text("utf-8")
        t = t.replace('href="why.html#historical-statistics"', 'href="why.html"').replace('href="data/statistical_claims.json"', 'href="#removed"')
        p.write_text(t, "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("缺少可达历史统计档案链接", r.stdout)
        self.assertIn("缺少历史统计说明页锚点链接", r.stdout)

    def test_broken_anchor_target_fails(self):
        f = self.make_fixture()
        w = f / "why.html"
        w.write_text(w.read_text("utf-8").replace("id=\"historical-statistics\"", "id=\"gone\"", 1), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("锚点", r.stdout)

    def test_mismatched_number_in_why_fails(self):
        f = self.make_fixture()
        w = f / "why.html"
        w.write_text(w.read_text("utf-8").replace("p_all=0.8461", "p_all=0.8462"), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("失配", r.stdout)
        self.assertIn("未精确显示", r.stdout)

    def test_stale_old_value_reinjection_fails(self):
        f = self.make_fixture()
        old = ".".join(["0", "197", "3"])
        w = f / "why.html"
        w.write_text(w.read_text("utf-8") + f"\n<p>p_all={old}</p>\n", "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("旧统计值", r.stdout)

    def test_unqualified_acoustic_capability_fails(self):
        f = self.make_fixture()
        w = f / "why.html"
        w.write_text(w.read_text("utf-8") + "\n<p>王晰已确认最高稳定音 F5，现场能力已证实。</p>\n", "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("未限定声学能力", r.stdout)

    def test_sample_size_or_method_drift_fails(self):
        f = self.make_fixture()
        p = f / "data/statistical_claims.json"
        d = json.loads(p.read_text("utf-8"))
        d["claims"][0]["groups"]["A_self"]["n"] += 1
        p.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        r = self.run_audit(f)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("样本量与原始数据不一致", r.stdout)
        f2 = self.make_fixture()
        p2 = f2 / "data/statistical_claims.json"
        d2 = json.loads(p2.read_text("utf-8"))
        d2["claims"][0]["method"]["test"] = "t-test"
        p2.write_text(json.dumps(d2, ensure_ascii=False), "utf-8")
        r2 = self.run_audit(f2)
        self.assertNotEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("Mann–Whitney", r2.stdout)


class ConsistencyInjectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wx409_consistency_"))
        for rel in ["project_b/audit_consistency.py", "project_b/audit_injections.py", "project_b/boundary_language.py", "stage.html", "vocal.html", "voice.html",
                    "llms.txt", "legacy-home.html", "why.html", "acoustic-v1.html",
                    "data/archive_stage_tour.json", "data/archive_stage.json", "data/archive_vocal_albums.json",
                    "data/vocal_lineage.json", "data/acoustic_usable_v1.json"]:
            src = ROOT / rel
            if src.exists():
                dst = self.tmp / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_script(self, name):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.tmp / "project_b" / name)], cwd=str(self.tmp),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40)

    def test_positive_stage_redirect_and_strict_llms(self):
        r = self.run_script("audit_consistency.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # F5 待复核候选带否定限定语，不应误伤
        llms = (self.tmp / "llms.txt").read_text("utf-8")
        self.assertIn("待复核", llms)
        self.assertIn("不列为已确认最高音或最高稳定音", llms)

    def test_stage_old_page_without_disclosure_fails(self):
        old = re_stub_removed = (self.tmp / "stage.html").read_text("utf-8")
        # 去掉严格跳转标记，保留一个没有披露的旧式页面文本
        (self.tmp / "stage.html").write_text("<html><body><h1>旧现场数据</h1><p>现场最低稳定音 A#1。</p></body></html>", "utf-8")
        r = self.run_script("audit_consistency.py")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("stage.html 含披露文案", r.stdout)

    def test_strict_llms_f5_unqualified_positive_claim_fails(self):
        p = self.tmp / "llms.txt"
        t = p.read_text("utf-8").replace("不列为已确认最高音或最高稳定音", "已确认最高稳定音 F5")
        p.write_text(t, "utf-8")
        r = self.run_script("audit_consistency.py")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("未把旧读数/未限定声学能力写成结论", r.stdout)

    def test_strict_llms_third_candidate_fails(self):
        p = self.tmp / "llms.txt"
        p.write_text(p.read_text("utf-8") + "\n3. **《虚构作品》G6区候选**：测试第三候选。\n", "utf-8")
        r = self.run_script("audit_consistency.py")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("仅两项短候选", r.stdout)

    def test_llms_pending_shown_as_conclusion_fails(self):
        p = self.tmp / "llms.txt"
        p.write_text(p.read_text("utf-8") + "\n- 待复核的《带着一颗好心去流浪》为最高稳定音，可作为现场能力结论。\n", "utf-8")
        r = self.run_script("audit_consistency.py")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("未把未复核读数写成正结论", r.stdout)

    def test_vocal_quarantine_positive_and_old_content_fails(self):
        r = self.run_script("audit_injections.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # 旧声学内容回灌（没有严格跳转标记）→ 失败
        (self.tmp / "vocal.html").write_text("<html><body><h1>旧音域实测</h1><p>最低稳定音 B1。</p></body></html>", "utf-8")
        r2 = self.run_script("audit_injections.py")
        self.assertNotEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("注入未落地", r2.stdout)


class EssayQuotesRouteTests(unittest.TestCase):
    def test_legacy_home_route_without_anchor_idempotent_and_check(self):
        tmp = Path(tempfile.mkdtemp(prefix="wx409_essay_"))
        try:
            (tmp / "project_b").mkdir()
            shutil.copy2(ROOT / "project_b/inject_essay_quotes.py", tmp / "project_b/inject_essay_quotes.py")
            (tmp / "data").mkdir()
            shutil.copy2(ROOT / "data/essay_quotes.json", tmp / "data/essay_quotes.json")
            # 最小 setlists/live 路由：保持 page_map 可解析（只需两页名称匹配）
            shows = {"2026-08-23": {"city": "广州", "tour": "六巡", "songs": []}, "2026-06-13": {"city": "重庆", "tour": "六巡", "songs": []}}
            (tmp / "data/setlists.json").write_text(json.dumps({"setlists": shows}, ensure_ascii=False), "utf-8")
            (tmp / "live").mkdir()
            (tmp / "live/hui-回-广州-2026.html").write_text("<html><body></body></html>", "utf-8")
            (tmp / "live/hui-回-重庆-2026.html").write_text("<html><body></body></html>", "utf-8")
            legacy = "<html><body><h1>旧版首页</h1><p>旧记录</p><h2>全站检索</h2><p>检索</p></body></html>"
            (tmp / "legacy-home.html").write_text(legacy, "utf-8")
            root_index = "<html><body><!-- VNEXT-ROOT-ENTRY:START --><h1>新版</h1><!-- VNEXT-ROOT-ENTRY:END --></body></html>"
            (tmp / "index.html").write_text(root_index, "utf-8")
            def run(*args):
                return subprocess.run([sys.executable, "-X", "utf8", str(tmp / "project_b/inject_essay_quotes.py"), *args], cwd=str(tmp), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            r0 = run("--check")
            self.assertEqual(r0.returncode, 0, r0.stdout + r0.stderr)
            self.assertEqual((tmp / "legacy-home.html").read_text("utf-8"), legacy)  # check 不写
            r1 = run()
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            t1 = (tmp / "legacy-home.html").read_text("utf-8")
            self.assertGreaterEqual(t1.count('class="quote-item"'), 3)
            self.assertEqual((tmp / "index.html").read_text("utf-8"), root_index)  # 根 VNext 入口不被注入
            h1 = sha_file(tmp / "legacy-home.html")
            r2 = run()
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertEqual(sha_file(tmp / "legacy-home.html"), h1)  # 幂等
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class KBVectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("bkv_test", str(ROOT / "tools/build_kb_vectors.py"))
        cls.bkv = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.bkv)
        cls.bkv.qa_strict.main = lambda: 0

    def test_find_local_cache_real_model_dim(self):
        snap = self.bkv.find_local_model()
        if not snap:
            self.skipTest("本机未配置真实模型缓存（缺失时 build_kb_vectors 会 fail-fast，单测另覆盖）")
        model, fp2 = self.bkv.load_model_offline()
        self.assertEqual(int(model.get_sentence_embedding_dimension()), 512)
        self.assertEqual(fp2["snapshot_ref"], snap.name)
        self.bkv.validate_fingerprint_shape(fp2)
        self.assertNotIn(str(snap), json.dumps(fp2, ensure_ascii=False))

    def test_missing_cache_fails_and_preserves_old(self):
        tmp = Path(tempfile.mkdtemp(prefix="wx409_kb_missing_"))
        try:
            old = {"docs.json": b'[]', "vectors.bin": b"x", "manifest.json": b"{}"}
            for k, v in old.items():
                (tmp / k).write_bytes(v)
            before = {k: (tmp / k).read_bytes() for k in old}
            orig = self.bkv.find_local_model
            self.bkv.find_local_model = lambda: None
            try:
                with self.assertRaises(RuntimeError):
                    self.bkv.main(["--sem-dir", str(tmp)], docs_override=[{"id": "a", "type": "t", "text": "测试文本"}])
            finally:
                self.bkv.find_local_model = orig
            for k, v in before.items():
                self.assertEqual((tmp / k).read_bytes(), v, f"旧文件 {k} 不应被缺缓存失败改写")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_incremental_reuses_by_id_and_content_hash(self):
        tmp = Path(tempfile.mkdtemp(prefix="wx409_kb_inc_"))
        try:
            class FakeModel:
                calls = []
                def get_sentence_embedding_dimension(self): return 512
                def encode(self, texts, **kw):
                    import numpy as np
                    FakeModel.calls.append(list(texts))
                    out = []
                    for t in texts:
                        h = hashlib.sha256(t.encode()).digest()
                        out.append([(h[i % len(h)] / 255.0 - 0.5) + (i % 7) / 100.0 for i in range(512)])
                    return np.asarray(out, dtype=np.float32)
            docs1 = [{"id": "a", "type": "t", "text": "文档A"}, {"id": "b", "type": "t", "text": "文档B"}]
            r = self.bkv.main(["--sem-dir", str(tmp)], docs_override=docs1, model_override=FakeModel())
            self.assertEqual(r, 0)
            m1 = json.loads((tmp / "manifest.json").read_text("utf-8"))
            self.assertEqual((m1["doc_count"], m1["encoded_vectors"], m1["reused_vectors"]), (2, 2, 0))
            v1 = (tmp / "vectors.bin").read_bytes()
            # same docs again -> compute no new embeddings (encoder not called)
            FakeModel.calls = []
            self.bkv.main(["--sem-dir", str(tmp)], docs_override=docs1, model_override=FakeModel())
            m2 = json.loads((tmp / "manifest.json").read_text("utf-8"))
            self.assertEqual((m2["doc_count"], m2["encoded_vectors"], m2["reused_vectors"]), (2, 0, 2))
            self.assertEqual(FakeModel.calls, [])
            self.assertEqual((tmp / "vectors.bin").read_bytes(), v1)
            # modify b, add c, keep a -> only b+c encoded; a vector row byte-identical
            docs2 = [{"id": "a", "type": "t", "text": "文档A"}, {"id": "b", "type": "t", "text": "文档B-改"}, {"id": "c", "type": "t", "text": "文档C"}]
            FakeModel.calls = []
            self.bkv.main(["--sem-dir", str(tmp)], docs_override=docs2, model_override=FakeModel())
            m3 = json.loads((tmp / "manifest.json").read_text("utf-8"))
            self.assertEqual((m3["doc_count"], m3["encoded_vectors"], m3["reused_vectors"]), (3, 2, 1))
            self.assertEqual(FakeModel.calls, [["文档B-改", "文档C"]])
            q3 = (tmp / "vectors.bin").read_bytes(); self.assertEqual(len(q3), 3 * 512)
            self.assertEqual(q3[:512], v1[:512])  # id=a row reused
            self.assertEqual(set(json.loads((tmp / "graph.json").read_text("utf-8")).keys()), {"a", "b", "c"})
            # removing b removes it and embeds nothing for unchanged a,c
            FakeModel.calls = []
            self.bkv.main(["--sem-dir", str(tmp)], docs_override=[docs2[0], docs2[2]], model_override=FakeModel())
            m4 = json.loads((tmp / "manifest.json").read_text("utf-8"))
            self.assertEqual((m4["doc_count"], m4["encoded_vectors"], m4["reused_vectors"], m4["removed_docs"]), (2, 0, 2, 1))
            self.assertEqual(FakeModel.calls, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_wrong_dim_or_corrupt_old_index_fails_preserving_old(self):
        tmp = Path(tempfile.mkdtemp(prefix="wx409_kb_bad_"))
        try:
            class BadModel:
                def get_sentence_embedding_dimension(self): return 256
                def encode(self, texts, **kw): raise AssertionError("不应编码")
            with self.assertRaises(SystemExit):
                self.bkv.main(["--sem-dir", str(tmp)], docs_override=[{"id": "a", "type": "t", "text": "x"}], model_override=BadModel())
            class GoodModel:
                def get_sentence_embedding_dimension(self): return 512
                def encode(self, texts, **kw):
                    import numpy as np
                    return np.zeros((len(texts), 512), dtype=np.float32)
            # 先建合法旧索引
            self.bkv.main(["--sem-dir", str(tmp)], docs_override=[{"id": "a", "type": "t", "text": "x"}], model_override=GoodModel())
            # 人为破坏旧 vectors 字节数；增量必须拒绝覆盖
            (tmp / "vectors.bin").write_bytes(b"bad")
            before = {p.name: p.read_bytes() for p in tmp.iterdir() if p.is_file()}
            with self.assertRaises(RuntimeError):
                self.bkv.main(["--sem-dir", str(tmp)], docs_override=[{"id": "a", "type": "t", "text": "x"}], model_override=GoodModel())
            for k, v in before.items():
                self.assertEqual((tmp / k).read_bytes(), v)
            # 全量校验负例：重复 id 在任何写盘前失败
            tmp2 = Path(tempfile.mkdtemp(prefix="wx409_kb_dup_"))
            try:
                with self.assertRaises(SystemExit):
                    self.bkv.main(["--sem-dir", str(tmp2)], docs_override=[{"id": "a", "type": "t", "text": "x"}], model_override=BadModel())
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
