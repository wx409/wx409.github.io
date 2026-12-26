import ast,json,re,unittest
from pathlib import Path
import pandas as pd
src=next(Path(__file__).parent.glob("QQ音乐大屏*源码.py")).read_text("utf8")
module=ast.parse(src)
module.body=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in ("_excluded_mids","_without_mids")]
exec(compile(module,"fixture","exec"))
class TestMid(unittest.TestCase):
    mid="000kdlZr43YO4z"
    def test_exact(self):
        m=self.mid
        f=pd.DataFrame({"uid":["L:"+m,"L:"+m.upper(),"N:"+m,"M:"+m],"name":["同名"]*4})
        self.assertEqual(list(_without_mids(f,{m}).index),[1,2,3])
        self.assertEqual(list(_without_mids(f,{m},historical=True).index),[0,1])
        self.assertEqual(len(f),4)
    def test_rules(self):
        self.assertEqual(_excluded_mids([{"uid":"L:other"},{"mid":self.mid}]*2),{self.mid})
        with self.assertRaises(ValueError):_excluded_mids([{"mid":"*"}])
    def test_before_stats(self):
        s=src.split("def rebuild_dashboard():")[1]
        self.assertLess(s.index("_without_mids(df_all"),s.index("analyze_recent_anomaly(df_all)"))
        self.assertIn("archive_frame.to_excel(raw_excel",s)
        self.assertIn("track_mids.difference_update(excluded_mids)",src)
if __name__=="__main__":unittest.main()
