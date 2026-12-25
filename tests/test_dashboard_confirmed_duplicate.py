# -*- coding: utf-8 -*-
"""The 2025-05-01 signing session is one event even when both source tables list it."""
import ast
import logging
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "project_b/QQ音乐大屏生成器_GEO优化版_源码.py"
KEY = ("2025-05-01", "上海")
EVENT = ("2025-05-01", "王晰《不说》上海签唱会·上海")
CANON = {"tour": "《不说》签唱会", "songs": {"在路上","雷美替胺","无尽的夜里","明白","鹅毛信","祝我们随遇而安"}}

class ConfirmedDuplicate(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SRC.read_text(encoding="utf-8-sig"))
        selected = {"load_performance_events","norm_name","_clean_city"}
        ns = {"pd":pd,"os":os,"re":re,"logger":logging.getLogger("test")}
        exec(compile(ast.Module(body=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name in selected],type_ignores=[]),str(SRC),"exec"),ns)
        self.read = ns["load_performance_events"]
        self.df = pd.DataFrame([
            {"演出名称":"王晰《不说》上海签唱会","时间":"2025-05-01","地点":"上海","演唱曲目":None},
            {"演出名称":"其他音乐会","时间":"2025-05-01","地点":"上海","演唱曲目":"在路上"},
            {"演出名称":"王晰《不说》上海签唱会","时间":"2025-05-02","地点":"上海","演唱曲目":"在路上"},
        ])
    def read_rows(self, canonical):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"events.xlsx"; f.touch()
            with patch.object(pd,"read_excel",return_value=self.df):
                return self.read(str(f),canonical)
    def test_exact_confirmed_match_only(self):
        base=self.read_rows({})
        clean=self.read_rows({KEY:CANON})
        self.assertEqual(set(base)-set(clean),{EVENT})
        self.assertEqual({k:v for k,v in base.items() if k!=EVENT},clean)
    def test_no_canonical_or_wrong_songs_preserves_event(self):
        self.assertIn(EVENT,self.read_rows({}))
        self.assertIn(EVENT,self.read_rows({KEY:{"tour":"其他","songs":{"在路上"}}}))
    def test_both_real_merge_entry_points_supply_setlists(self):
        tree=ast.parse(SRC.read_text(encoding="utf-8-sig"))
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="load_performance_events"]
        self.assertEqual(len(calls),2)
        self.assertTrue(all(len(n.args)==2 and isinstance(n.args[1],ast.Name) and n.args[1].id=="setlists" for n in calls))
if __name__=="__main__":
    unittest.main(verbosity=2)

