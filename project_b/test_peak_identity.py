"""Offline identity guard fixtures, never import the daemon or perform network/real source reads."""
import ast,json,tempfile,unittest,hashlib,os,re
from pathlib import Path
from datetime import datetime
import pandas as pd,numpy as np
from test_peak_slots import functions,SRC

class Identity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
        self.env=functions(SRC.read_text("utf8"))
        self.env["json"]=json
        mod=ast.parse(SRC.read_text("utf8"))
        mod.body=[n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name in {"load_peak_rulebook","load_peak_title_registry"}]
        exec(compile(mod,str(SRC),"exec"),self.env)
        self.empty={"schema":"wx409.monthly_peak_identity/1","historical_exclusions":[],"verified_aliases":{}}
        self.env["LINEAGE"]={}
        self.env["EXCEL_INPUT"]=str(self.root/"absent.xlsx")
        self.env["MERGE_CACHE_PATH"]=str(self.root/"cache.pkl")
        self.env["load_peak_rulebook"]=lambda:self.empty
    def raw(self,p,entries):
        f=pd.DataFrame([{"序号":i+1,"歌曲名称":title,"演唱者":"王晰","当前时间":"07:47","当前收听人数":v,"音乐指数":idx,"链接":"https://example.invalid/?mid="+mid,"状态":"成功"} for i,(mid,title,v,idx) in enumerate(entries)])
        f.to_excel(p,index=False)
        return p
    def frame(self,records):
        cols=["uid","data_date","_src_path","song_name","listeners","_seq","_peak_identity_grade","current_index"]
        f=pd.DataFrame(records,columns=cols);f["data_date"]=pd.to_datetime(f["data_date"]);return f
    def make_rule(self,p,row,mid,title,v,day,paths=None):
        return {"raw_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"row":row,"uid":"L:"+mid,"raw_name":title,"value":v,"date":day,"paths":[str(x) for x in (paths or [p])]}
    def exact_fixture(self):
        records=[];rules=[];files=[]
        for i in range(3):
            d="2026-12-%02d"%(i+1);p=self.root/(d.replace("-",".")+"_0805_quick.xlsx")
            entries=[("M%d"%(i*2+j),"Wrong%d"%(i*2+j),100+i*2+j,7) for j in range(2)]
            self.raw(p,entries);files.append(p);paths=[p]
            if i<2:
                m=self.root/("mirror"+str(i));m.mkdir();q=m/p.name;q.write_bytes(p.read_bytes());files.append(q);paths.append(q)
            for j,(mid,title,v,idx) in enumerate(entries):
                rule=self.make_rule(p,j+2,mid,title,v,d,paths);rules.append(rule)
                for path in paths:records.append(["L:"+mid,d,str(path),title,v,805,None,idx])
        q=self.root/"2026.12.04_0805_quick.xlsx";self.raw(q,[("M0","Correct0",9,11),("SAFE","Safe",15,19)])
        files.append(q);records.extend([["L:M0","2026-12-04",str(q),"Correct0",9,805,None,11],["L:SAFE","2026-12-04",str(q),"Safe",15,805,None,19]])
        return self.frame(records),files,{**self.empty,"historical_exclusions":rules}
    def view(self,f,files,rules=None,month=None):
        return self.env["build_monthly_peak_view"](f,[str(x) for x in files],rules or self.empty,month)
    def test_01_six_exact_keys_and_mirrors(self):
        f,files,rules=self.exact_fixture();before=f.copy(deep=True);hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        a=self.view(f,files,rules)
        self.assertEqual(a["excluded_rows"],10);self.assertEqual(a["peaks"],{"L:SAFE":{"value":15,"peak_at":"2026-12-04 08:05"},"L:M0":{"value":9,"peak_at":"2026-12-04 08:05"}})
        pd.testing.assert_frame_equal(before,f)
        self.assertEqual(hashes,{p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    def test_02_file_sha_drift(self):
        f,files,rules=self.exact_fixture();files[0].write_bytes(files[0].read_bytes()+b"drift")
        with self.assertRaisesRegex(ValueError,"SHA drift"):self.view(f,files,rules)
    def test_03_physical_row_or_mid_near_miss(self):
        f,files,rules=self.exact_fixture();rules["historical_exclusions"][0]["raw_name"]="Other"
        with self.assertRaisesRegex(ValueError,"row drift"):self.view(f,files,rules)
    def test_04_duplicate_and_missing_cache_rows(self):
        f,files,rules=self.exact_fixture()
        with self.assertRaisesRegex(ValueError,"not unique"):self.view(pd.concat([f,f.iloc[:1]],ignore_index=True),files,rules)
        with self.assertRaisesRegex(ValueError,"not unique"):self.view(f.iloc[1:],files,rules)
    def test_05_cold_cache_and_other_metrics_unchanged(self):
        p=self.root/"2026.12.01_0805_quick.xlsx"
        self.raw(p,[("M0","Wrong",99,11),("M1","Safe",20,21)])
        q=self.root/"2026.12.02_0805_quick.xlsx";self.raw(q,[("M0","Correct",9,12)])
        rule=self.make_rule(p,2,"M0","Wrong",99,"2026-12-01")
        baseline,base_reg=self.env["load_all_history"]([str(self.root)],use_cache=False)
        self.env["load_peak_rulebook"]=lambda:{**self.empty,"historical_exclusions":[rule]}
        cold,cold_reg=self.env["load_all_history"]([str(self.root)],use_cache=True)
        cached,cache_reg=self.env["load_all_history"]([str(self.root)],use_cache=True)
        pd.testing.assert_frame_equal(baseline,cold)
        pd.testing.assert_frame_equal(cold,cached)
        self.assertEqual(cold_reg["monthly_peak"],cache_reg["monthly_peak"])
        self.assertEqual(cold_reg["monthly_peak"]["peaks"]["L:M0"]["value"],9)
        self.assertEqual(base_reg["monthly_peak"]["peaks"]["L:M0"]["value"],99)
        a=self.env["compute_monthly"](cold,verified_peak=cold_reg["monthly_peak"])
        b=self.env["compute_monthly"](baseline,verified_peak=base_reg["monthly_peak"])
        self.assertEqual(a["new_songs"],b["new_songs"]);self.assertEqual(a["top_index"],b["top_index"])
        self.assertNotEqual(a["top_listeners"],b["top_listeners"])
        self.assertNotIn("_peak_identity_grade",cold)
    def test_06_controlled_multilingual_alias_and_unknown(self):
        p=self.root/"registry.xlsx";pd.DataFrame([[1,"夜 (Live)","王晰","https://example.invalid/?mid=A","夜"],[2,"夜","王晰","https://example.invalid/?mid=B","夜"]],columns=["序号","歌曲名称","演唱者","链接","歌曲名称.1"]).to_excel(p,index=False)
        rule={**self.empty,"verified_aliases":{"A":[{"title":"Night","evidence":"fixture reviewed translation"}]}}
        reg=self.env["load_peak_title_registry"](p,rule)
        def g(mid,title,v=7,status="成功"):
            row={"链接":"https://example.invalid/?mid="+mid,"歌曲名称":title,"当前收听人数":v,"状态":status};copy=dict(row)
            answer=self.env["grade_peak_sample"](row,reg);self.assertEqual(row,copy);return answer
        self.assertEqual(g("A","Ｎｉｇｈｔ"),"requested_mid_title_match")
        self.assertEqual(g("A","夜"),"requested_mid_title_match");self.assertEqual(g("A","夜 (Live)"),"requested_mid_title_match");self.assertEqual(g("B","夜 (Live)"),"title_conflict")
        self.assertEqual(g("B","Night"),"title_conflict");self.assertEqual(g("C","夜"),"identity_unknown")
        self.assertEqual(g("A","夜",None),"invalid_sample");self.assertEqual(g("A","夜",12,"失败"),"invalid_sample")
    def test_07_new_metadata_unknown_and_legacy_missing(self):
        f=self.frame([["L:LEGACY","2026-12-01","old","old",6,805,None,17],["L:MISS","2026-12-01","old","missing",None,805,None,18],["L:BAD","2026-12-01","new","bad",999,805,"title_conflict",19],["L:UNKNOWN","2026-12-01","new","u",888,805,"identity_unknown",20],["L:OK","2026-12-01","new","ok",9,825,"requested_mid_title_match",21]])
        before=f.copy(deep=True);a=self.view(f,[])
        self.assertEqual(set(a["peaks"]),{"L:LEGACY","L:OK"});pd.testing.assert_frame_equal(f,before)
        b=self.view(f.iloc[:2].drop(columns="_peak_identity_grade"),[])
        self.assertEqual(b["peaks"],{"L:LEGACY":{"value":6,"peak_at":"2026-12-01 08:05"}})
        self.assertNotIn("L:MISS",b["peaks"])
    def test_08_month_and_uid_tie(self):
        f=self.frame([["L:A","2026-11-30","a","same",999,805,None,1],["L:A","2026-12-01","a","same",12,805,None,2],["L:A","2026-12-02","a","same",9,1825,None,3],["L:B","2026-12-01","b","same",12,815,None,4]])
        a=self.view(f,[],month="2026-12")
        self.assertEqual(list(a["peaks"]),["L:A","L:B"]);self.assertEqual(a["peaks"]["L:A"]["value"],12)
        self.assertEqual(a["peaks"]["L:B"]["value"],12)
        f["display_name"]=f["uid"]
        m=self.env["compute_monthly"](f,"2026-12",verified_peak=a)
        self.assertEqual([x["song"] for x in m["top_listeners"]],["L:A","L:B"])
    def test_09_date_only_and_source_scope(self):
        f=self.frame([["L:D","2026-12-24","day","track",22,2400,None,2],["L:E","2026-12-24","quick","track2",21,805,None,3]])
        a=self.view(f,[])
        self.assertEqual(a["peaks"]["L:D"]["peak_at"],"2026-12-24 日档（时刻未记录）")
        self.assertNotIn("24:00",a["peaks"]["L:D"]["peak_at"])
        self.assertEqual(a["peaks"]["L:E"]["peak_at"],"2026-12-24 08:05")
    def test_10_rulebook_alias_requires_evidence_and_grade_ingestion(self):
        p=self.root/"rules.json";bad={**self.empty,"verified_aliases":{"M":[{"title":"翻译"}]}};p.write_text(json.dumps(bad),encoding="utf8")
        fn=next(n for n in ast.parse(SRC.read_text("utf8")).body if isinstance(n,ast.FunctionDef) and n.name=="load_peak_rulebook")
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(SRC),"exec"),self.env)
        with self.assertRaisesRegex(ValueError,"alias lacks"):self.env["load_peak_rulebook"](p)
        frame=pd.DataFrame([{"歌曲名称":"歌曲甲","链接":"https://example.invalid/?mid=M","当前收听人数":12,"音乐指数":9,"状态":"成功","峰值身份核验":"title_conflict"}])
        std=self.env["standardize_df"](frame,"2026.12.01_0805_peak_quick.xlsx")
        self.assertEqual(std["_peak_identity_grade"].iloc[0],"title_conflict");self.assertEqual(std["listeners"].iloc[0],12);self.assertEqual(std["current_index"].iloc[0],9)
if __name__=="__main__":unittest.main(verbosity=2)

