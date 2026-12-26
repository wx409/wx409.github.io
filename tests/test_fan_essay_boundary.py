import json,re,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'project_b'))
import build_fan_essays as fan,build_academic as academic
class FanBoundary(unittest.TestCase):
 def test_public_metadata_without_legacy_numeric(self):
  doc=json.loads((ROOT/'data/fan_essays.json').read_text('utf8'))
  self.assertEqual(doc['counts']['total'],23);self.assertEqual(doc['counts']['total_chars'],75286);self.assertEqual(doc['counts']['with_acoustic'],0)
  self.assertEqual(doc['acoustic_status'],'legacy_withdrawn');self.assertTrue(all(x['acoustic'] is None for x in doc['items']))
  self.assertNotRegex(json.dumps(doc,ensure_ascii=False),r'"(?:low_hz|low_note)"|国家级核心期刊《乐器》')
  self.assertEqual(sum(doc['counts']['resolved_by'].values()),23)
 def test_renderer_never_revives_legacy_numeric(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);(r/'data').mkdir();(r/'data/fan_essays.json').write_text(json.dumps({'items':[{'no':1,'song':'测试曲','title':'测试','acoustic':{'low_note':'B1','low_hz':61.5},'resolved':{'source':'setlist'}}],'counts':{'total':1,'total_chars':2,'with_acoustic':1,'resolved_by':{'setlist':1}}}),encoding='utf8')
   with patch.object(academic,'ROOT',r): rendered=academic.render_fan_section()
   self.assertIn('旧版逐曲声学互证已撤回',rendered);self.assertNotIn('61.5',rendered);self.assertNotIn('B1',rendered);self.assertNotIn('最低稳定音',rendered)
 def test_public_academic_generated_boundary(self):
  s=(ROOT/'academic.html').read_text('utf8');self.assertIn('共 <strong>53 条</strong>',s);self.assertIn('旧版逐曲声学互证已撤回',s)
  self.assertNotIn('97.8',s);self.assertNotIn('国家级核心期刊《乐器》',s);self.assertNotIn('本站声学互证（最低稳定音）',s)
  self.assertEqual(academic.substantive_text(s),academic.substantive_text(academic.build(json.loads((ROOT/'data/literature.json').read_text('utf8')))))
 def test_generator_no_acoustic_measurement_read(self):
  fixture={'items':[{'file':'1_test','song':'测试曲','title':'试','chars':2,'mtime':'2024-07-01'}]}
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'index.json';p.write_text(json.dumps(fixture,ensure_ascii=False),encoding='utf8')
   with patch.object(fan,'LOCAL_INDEX',p),patch.object(fan,'resolve_song',return_value={'source':'setlist','canonical':'测试曲','kind':'song'}): doc=fan.build()
   self.assertEqual(doc['counts']['with_acoustic'],0);self.assertIsNone(doc['items'][0]['acoustic'])
   self.assertNotIn('acoustic_for(',Path(fan.__file__).read_text('utf8'))
if __name__=='__main__':unittest.main()
