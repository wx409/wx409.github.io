import unittest,tempfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'project_b'))
import build_sitemap_text as b
class TextSitemapTests(unittest.TestCase):
 def make(self,root,name,canonical,extra=''):
  (root/name).write_text('<html><head><link rel="canonical" href="'+canonical+'">'+extra+'</head><body>document</body></html>',encoding='utf8')
 def xml(self,*urls):
  return '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+u+'</loc></url>' for u in urls)+'</urlset>'
 def test_self_canonical_sorted_utf8(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);self.make(r,'index.html','https://wx409.github.io/');self.make(r,'中文.html','https://wx409.github.io/中文.html')
   self.assertEqual(b.build(r,self.xml('https://wx409.github.io/%E4%B8%AD%E6%96%87.html','https://wx409.github.io/')),'https://wx409.github.io/\nhttps://wx409.github.io/%E4%B8%AD%E6%96%87.html\n')
 def test_noindex_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);self.make(r,'a.html','https://wx409.github.io/a.html','<meta name="robots" content="noindex,follow">')
   with self.assertRaises(ValueError):b.build(r,self.xml('https://wx409.github.io/a.html'))
 def test_foreign_and_malformed_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d)
   with self.assertRaises(ValueError):b.build(r,self.xml('https://example.com/a.html'))
   with self.assertRaises(Exception):b.build(r,'<bad>')
 def test_alias_duplicate_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);self.make(r,'index.html','https://wx409.github.io/')
   with self.assertRaises(ValueError):b.build(r,self.xml('https://wx409.github.io/','https://wx409.github.io/index.html'))
 def test_real_output_matches(self):
  data=b.build(ROOT,(ROOT/'sitemap.xml').read_text(encoding='utf8'))
  self.assertTrue('https://wx409.github.io/vnext/career.html' in data)
  self.assertEqual((ROOT/'sitemap.txt').read_text(encoding='utf8'),data)
  self.assertNotIn('/vocal.html',data)
if __name__=='__main__':unittest.main(verbosity=2)
