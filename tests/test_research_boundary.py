import json,re,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'project_b'))
import build_compact as compact,build_debate as debate,build_topic_deepdives as legacy,fix_meta_lengths as meta,inject_breadcrumbs as crumb,acoustic_review_sanitize as sanitize
class ResearchBoundary(unittest.TestCase):
    def test_research_renderer_and_public_html(self):
        s=compact.build_research(); self.assertEqual(sanitize.sanitize_text(s),s)
        s=s.replace('</head>',crumb.build_ld(crumb.TRAILS['research.html'])+'</head>',1)
        actual=(ROOT/'research.html').read_text(encoding='utf8'); self.assertIn("CONSTRAINT-STATS-INFERENCE-001",actual); self.assertIn("CONSTRAINT-CAUSALITY-001",actual); self.assertEqual(s,re.sub(r"\n<!-- CLAIM-CONSTRAINTS:START -->.*?<!-- CLAIM-CONSTRAINTS:END -->","",actual,flags=re.S))
        for token in ('97.8Hz','F5 706','72 首声学实测','触达即算','A#1 57.8','32 个素材历史记录'):self.assertNotIn(token,s)
        self.assertIn('两项短时音高候选',s);self.assertIn('他人主导组 n=33',s);self.assertIn('录音室组 n=243',s)
    def test_faq_and_meta_consistency(self):
        s=(ROOT/'research.html').read_text(encoding='utf8'); blocks=[json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>',s,re.S)]; faq=next(x for x in blocks if x.get('@type')=='FAQPage');self.assertEqual(len(faq['mainEntity']),3);self.assertNotIn('97.8',json.dumps(faq));self.assertIn('acoustic-v1.html',s)
        desc=re.search(r'<meta name="description" content="([^"]*)"',s)[1];self.assertEqual(desc,meta.CUSTOM['research.html']); self.assertIn(desc,s);self.assertGreaterEqual(len(desc),150)
    def test_debate_historical_boundary(self):
        for name,s in [('index.html',debate.build_index()),('xiangzhe-taiyang-lowest.html',debate.build_case())]:
            self.assertEqual(s,(ROOT/'debate'/name).read_text(encoding='utf8'));self.assertIn('noindex, nofollow',s);self.assertNotIn('97.8Hz',s);self.assertIn('acoustic-v1.html',s)
    def test_retired_topics_have_no_numbers_or_quotes(self):
        doc=legacy.build();self.assertEqual(doc,json.loads((ROOT/'data/topic_deepdives.json').read_bytes()));self.assertEqual(doc['status'],'legacy_withdrawn');self.assertEqual(set(t['id'] for t in doc['topics']),{'range','vibrato','owncover'});self.assertTrue(all(t['numbers']=={} and t['quotes']==[] for t in doc['topics']));self.assertNotIn('97.8',json.dumps(doc));self.assertEqual(legacy.OUT,ROOT/'data/topic_deepdives.json')
if __name__=='__main__':unittest.main()
