# -*- coding: utf-8 -*-
"""Keep the two retired stage calibers historical, preserving raw snapshot values."""
import ast
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"project_b/build_calibers.py"
IDS=("stage_claimable","stage_lowest_hz")

def check_row(test,row):
    test.assertIn("历史",row["label"])
    test.assertNotIn("（现行）",row["label"])
    test.assertNotIn("可主张素材",row["label"])
    test.assertIn("非现行" if row["id"]=="stage_claimable" else "legacy_derived_not_current",row["scope"])
    test.assertIn("data/acoustic_usable_v1.json",row["scope"])
    test.assertIn("不代表现行声学证据" if row["id"]=="stage_claimable" else "不作现行稳定音",row["note"])

class LegacyCalibersBoundary(unittest.TestCase):
    def test_source_is_dynamic_not_fixed_value(self):
        nodes=[n for n in ast.walk(ast.parse(SOURCE.read_text("utf8")))
               if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="add"
               and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value in IDS]
        self.assertEqual(len(nodes),2)
        rows={}
        def add(cid,label,value,scope,source,note):
            rows[cid]={"id":cid,"label":label,"value":value,"scope":scope,"source":source,"note":note}
        scope={"add":add,"_cl":{"summary":{"n_claimable":940}},
               "lo":{"hz":57.8,"song":"fixture","city":"fixture","date":"2026-12-26","verify":"legacy"}}
        for node in nodes:
            eval(compile(ast.Expression(node),"<isolated_caliber_expression>","eval"),scope)
        self.assertEqual(rows["stage_claimable"]["value"],940)
        self.assertEqual(rows["stage_lowest_hz"]["value"],57.8)
        for row in rows.values(): check_row(self,row)
        self.assertIn("fixture",rows["stage_lowest_hz"]["note"])

    def test_current_snapshot_is_marked_in_json_and_md(self):
        j=json.loads((ROOT/"data/calibers.json").read_text("utf8"))
        md=(ROOT/"data/calibers.md").read_text("utf8")
        for cid in IDS:
            row=next(x for x in j["calibers"] if x["id"]==cid)
            check_row(self,row)
            line=next(x for x in md.splitlines() if x.startswith(f"| `{cid}` |"))
            self.assertIn(row["label"],line)
            self.assertIn(row["scope"],line)
            self.assertIn(f"**{row['value']}**",line)

if __name__=="__main__": unittest.main(verbosity=2)
