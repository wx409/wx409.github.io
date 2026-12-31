"""Offline: execute real main and Excel readers only, no daemon/browser/network setup."""
import ast,os,sys,queue,threading,time,pickle,logging,tempfile,re,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock
import pandas as pd
import numpy as np

SRC=next(Path(__file__).resolve().parent.glob("QQ音乐大屏*源码.py"))
def functions(src):
    module=ast.parse(src)
    names=set("is_peak_file get_output_filename main worker parse_date_from_filename clean_numeric clean_pct norm_name extract_mid detect_header_row match_song_col fuzzy_match_column guess_song_col_by_content standardize_df verified_batch_date apply_verified_batch_dates read_one_excel build_link_registry assign_uids load_all_history extract_listener_from_dirs compute_monthly peak_title_key grade_peak_sample build_monthly_peak_view verify_peak_original".split())
    module.body=[n for n in module.body if (isinstance(n,ast.FunctionDef) and n.name in names)
        or (isinstance(n,ast.Assign) and getattr(n.targets[0],"id","") in {"SCHEDULE","NONSONG_PATTERN","PEAK_ONLY_SLOTS","MORNING_PEAK_SLOTS","LATE_PEAK_SLOTS","PEAK_MARKER_SLOTS","PEAK_GRADE_HEADER","_VERIFIED_BATCH_DATE","MERGE_CACHE_VERSION"})]
    env=dict(globals(),random=Mock(uniform=lambda *args:0),LINEAGE={},logger=logging.getLogger("isolated"))
    exec(compile(module,str(SRC),"exec"),env)
    return env

class Peak(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.r=Path(t.name);self.q=self.r/"quick"
        self.e=functions(SRC.read_text("utf8"))
        self.rebuild=Mock()
        self.rows=[10,None,3]
        def scrape(tab,url,idx,debug_dir,mode):
            return {"序号":idx,"链接":url,"当前时间":"18:32","演唱者":"王晰","歌曲名称":"同名",
                    "当前收听人数":self.rows[idx-1],"状态":"成功" if idx<3 else "失败"}
        self.e.update(EXCEL_INPUT=str(self.r/"missing"),HAS_DRISSION=True,OUTPUT_DIR=t.name,
            DOWNLOAD_MAIN=t.name+"/dl",DB_INCREMENT=t.name+"/db",QUICK_DIR=str(self.q),
            MERGE_CACHE_PATH=t.name+"/cache",TAB_COUNT_QUICK=1,TAB_COUNT_FULL=1,init_browser=Mock,
            read_links=lambda _: [(i,"https://example.invalid/?mid=M%d"%i) for i in (1,2,3)],
            scrape_one=scrape,rebuild_dashboard=self.rebuild,load_peak_rulebook=lambda:{"historical_exclusions":[],"verified_aliases":{}},load_peak_title_registry=lambda *_:{"M1":{"同名"},"M2":{"同名"},"M3":{"同名"}})
    def collect(self,slot,mode="quick",scheduled=True):
        self.e["main"](mode,slot,datetime.strptime("2026-12-26 "+slot,"%Y-%m-%d %H:%M"),scheduled=scheduled)
    def test_ten(self):
        slots="11:49 11:59 12:18 13:09 18:05 18:15 18:25 18:39 18:45 18:55".split()
        self.assertEqual(set(slots)|{"08:05","08:15","08:25","19:21","20:30","21:00"},self.e["PEAK_ONLY_SLOTS"])
        for slot in slots:
            self.assertIn((slot,"quick"),self.e["SCHEDULE"])
            self.collect(slot)
            name="2026.12.26_"+slot.replace(":","")+"_quick.xlsx"
            self.assertTrue(self.e["is_peak_file"](name))
            self.assertTrue(self.e["is_peak_file"](name.replace(".xlsx","_1.xlsx")))
            self.assertEqual(list(pd.read_excel(self.q/name)),["序号","歌曲名称","演唱者","当前时间","当前收听人数","链接","状态","峰值身份核验"])
        self.rebuild.assert_not_called()
    def test_dawn_and_monthly_max(self):
        for slot,val in (("8:05",120),("8:15",100),("08:25",95),("13:09",60),("18:55",85),("20:30",90)):
            self.rows=[val,None,None if slot=="20:30" else 999];self.collect(slot)
        for slot in ("0805","0815","0825"):
            name="2026.12.26_"+slot+"_peak_quick.xlsx"
            self.assertTrue((self.q/name).is_file())
            self.assertTrue(self.e["is_peak_file"](name))
            self.assertTrue(self.e["is_peak_file"](name.replace(".xlsx","_1.xlsx")))
            self.assertFalse(self.e["is_peak_file"](name.replace("_peak","")))
        self.assertFalse(self.e["is_peak_file"]("2026.12.26_2000_peak_quick.xlsx"))
        self.assertEqual(self.rebuild.call_count,0)
        # Previous ordinary dawn archives and a manual run retain old names and scope.
        self.rows=[130,None,None];self.collect("8:05",scheduled=False)
        self.assertTrue((self.q/"2026.12.26_0805_quick.xlsx").is_file())
        self.assertEqual(self.rebuild.call_count,1)
        self.rows=[110,None,999]
        self.e["main"]("quick","8:05",datetime(2026,12,27,8,5),scheduled=True)
        self.rows=[900,None,999]
        self.e["main"]("quick","8:05",datetime(2026,11,27,8,5),scheduled=True)
        data,reg=self.e["load_all_history"]([str(self.q)])
        m=self.e["compute_monthly"](data,"2026-12",verified_peak=reg["monthly_peak"])
        self.assertEqual(m["top_listeners"][0]["peak"],130)
        self.assertEqual(m["top_listeners"][0]["peak_at"],"2026-12-26 08:05")
        self.assertEqual(m["top_index"],[])
        self.assertEqual(data.loc[data.uid=="L:M1","listeners_eve"].max(),900)
        self.assertEqual(self.e["extract_listener_from_dirs"]([str(self.q)],True).loc[lambda x:x.uid=="L:M1","peak_listeners"].max(),900)
    def test_cross_group(self):
        for slot,val in (("11:49",10),("13:09",56),("18:39",None),("18:55",31)):
            self.rows=[val,None,999];self.collect(slot)
        df=self.e["extract_listener_from_dirs"]([str(self.q)],False)
        self.assertEqual(dict(zip(df.uid,df.peak_listeners)),{"L:M1":56})
    def test_others(self):
        for slot in "18:06 18:35 21:30 23:58 00:10".split():
            self.collect(slot)
            self.assertFalse(self.e["is_peak_file"]("2026.12.26_"+slot.replace(":","")+"_quick.xlsx"))
        self.collect("18:05",scheduled=False)
        for slot in ("18:05","23:15","23:55"):self.collect(slot,"full")
        self.assertEqual(self.rebuild.call_count,9)
        self.assertTrue((self.r/"db/2026.12.26.xlsx").exists())
    def test_max(self):
        for slot,val in [("18:05",15),("18:15",33),("18:15",12),("18:25",None)]:
            self.rows=[val,None,9999];self.collect(slot)
        self.assertEqual(len(list(self.q.glob("*.xlsx"))),4)
        dirs=[str(self.q)]
        frame,_=self.e["load_all_history"](dirs)
        self.assertEqual(frame.loc[frame.uid=="L:M1","listeners_eve_src"].iloc[0],"1815")
        for cache in (True,False):
            df=self.e["extract_listener_from_dirs"](dirs,cache)
            self.assertEqual(dict(zip(df.uid,df.peak_listeners)),{"L:M1":33})
    def test_other_peak(self):
        self.rows=[57,0,None];self.collect("17:15")
        self.rows=[21,14,None];self.collect("18:05")
        df=self.e["extract_listener_from_dirs"]([str(self.q)],False)
        self.assertEqual(dict(zip(df.uid,df.peak_listeners)),{"L:M1":57,"L:M2":14})
    def test_next_day_and_duplicates(self):
        self.rows=[42,None,None];self.collect("18:05")
        self.rows=[15,None,None];self.collect("18:05")
        self.rows=[7,None,None]
        self.e["main"]("quick","18:25",datetime(2026,12,27,18,25),scheduled=True)
        frame,_=self.e["load_all_history"]([str(self.q)])
        self.assertEqual(frame.loc[frame.uid=="L:M1"].sort_values("data_date").listeners_eve.tolist(),[42,7])
        self.rebuild.assert_not_called()
    def test_delay(self):
        self.collect("18:05")
        f=self.q/"2026.12.26_1805_quick.xlsx"
        self.assertTrue(f.is_file())
        self.assertEqual(pd.read_excel(f)["当前时间"].iloc[0],"18:32")
        self.rebuild.assert_not_called()
    def test_late_peak_scope_and_final_merge(self):
        sentinel=self.r/"official_snapshot.json"
        sentinel.write_bytes(b"unchanged official snapshot")
        self.rows=[2,None,None]
        self.collect("19:21",scheduled=False)
        self.rebuild.assert_called_once()
        self.rebuild.reset_mock()
        for slot, value in (("19:21",31),("20:30",76),("21:00",45)):
            self.rows=[value,None,9999]
            self.collect(slot)
            name="2026.12.26_"+slot.replace(":","")+"_peak_quick.xlsx"
            self.assertTrue((self.q/name).exists())
            self.assertTrue(self.e["is_peak_file"](name))
            self.assertFalse(self.e["is_peak_file"](name.replace("_peak","")))
        self.rebuild.assert_not_called()
        self.assertEqual(sentinel.read_bytes(),b"unchanged official snapshot")
        self.rows=[10,None,None]
        self.collect("21:30")
        self.rebuild.assert_called_once()
        self.collect("23:15","full")
        self.collect("23:55","full")
        self.assertEqual(self.rebuild.call_count,3)
        self.assertTrue((self.r/"db/2026.12.26.xlsx").exists())
        self.assertTrue((self.r/"dl/2026.12.26.xlsx").exists())
        frame,reg=self.e["load_all_history"]([str(self.q),str(self.r/"db")])
        m=self.e["compute_monthly"](frame,"2026-12",verified_peak=reg["monthly_peak"])
        self.assertEqual(m["top_listeners"][0]["peak"],76)
        self.assertEqual(m["top_listeners"][0]["peak_at"],"2026-12-26 20:30")
        self.assertEqual(self.e["extract_listener_from_dirs"]([str(self.q),str(self.r/"db")],False).loc[lambda z:z.uid=="L:M1","peak_listeners"].max(),76)
        self.assertEqual(sentinel.read_bytes(),b"unchanged official snapshot")
    def test_worker_missing(self):
        self.e["worker"]=lambda *args:None
        self.collect("18:25")
        df=pd.read_excel(next(self.q.glob("*.xlsx")))
        self.assertEqual(len(df),3);self.assertTrue(df["状态"].str.startswith("失败").all())
    def test_failed_save(self):
        self.q.touch()
        with self.assertRaises(OSError):self.collect("18:15")
        self.rebuild.assert_not_called()
if __name__=="__main__":unittest.main(verbosity=2)
