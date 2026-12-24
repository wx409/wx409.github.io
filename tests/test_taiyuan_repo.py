from pathlib import Path
import io,sys,contextlib
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'project_b'))
import build_live_reviews as mod
class Capture:
    def write_text(self,page,**kwargs):
        self.page=page
def test_source_and_render():
    previous=mod.OUT
    try:
        mod.OUT=Capture()
        mod.build()
        one=mod.OUT.page
        mod.build()
        assert one==mod.OUT.page
        for s in [one,(root/'live-reviews.html').read_text(encoding='utf8')]:
            assert s.count('681795823')==1
            assert '681795823' in s.split('datetime="2019-12-28"')[1].split('</article>')[0]
    finally:mod.OUT=previous
if __name__=='__main__':test_source_and_render()
