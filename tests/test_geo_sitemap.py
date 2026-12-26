from urllib.parse import unquote
import sys,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'project_b'))
import sitemap_policy as policy,update_sitemap_lastmod as cli
BASE='https://wx409.github.io/'
class Map(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory()
  self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name)
 def make(self,path='live/',extra=''):
  f=self.root/path.rstrip('/')
  if path.endswith('/'):f=f/'index.html'
  f.parent.mkdir(exist_ok=True)
  f.write_text(f'<html><head><link rel="canonical" href="{BASE}{path}">{extra}</head></html>','utf8')
 def xml(self,*paths):
  return '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join(f'<url><loc>{BASE}{p}</loc><lastmod>2026-12-25</lastmod><priority>0.4</priority></url>' for p in paths)+'</urlset>'
 def test_alias(self):
  for src,dst in [('live/','live/index.html'),('live/index.html','live/'),('中.html','%E4%B8%AD.html')]:
   self.make('中.html' if src=='中.html' else dst)
   self.assertEqual(policy.clean_sitemap_xml(self.xml(src),self.root),(self.xml(dst),[]))
 def test_filter(self):
  self.make()
  self.make('bad.html','<meta name="robots" content="noindex">')
  self.make('go.html','<meta http-equiv="refresh" content="0;url=/">')
  x=self.xml('live/index.html','live/','bad.html','go.html','ext.html').replace(BASE+'ext.html','https://example.org/ext.html')
  y,rm=policy.clean_sitemap_xml(x,self.root)
  self.assertEqual((y,len(rm)),(self.xml('live/'),4))
 def test_cli(self):
  self.make()
  f=self.root/'sitemap.xml'
  x=self.xml('live/index.html')
  f.write_text(x,'utf8')
  with patch.object(cli,'ROOT',self.root),patch.object(cli,'SITEMAP',f),patch.object(cli,'build_date_map',return_value=({},set())):
   for flag,rc,expected in [('--check',1,x),('--dry',0,x),('',0,self.xml('live/')),('--check',0,self.xml('live/'))]:
    with patch.object(sys,'argv',['main',flag]):
     self.assertEqual(cli.main(),rc)
     self.assertEqual(f.read_text('utf8'),expected)
 def test_real(self):
  xml=(ROOT/'sitemap.xml').read_text('utf8')
  loc=[n.text for n in ET.fromstring(xml).findall('.//{*}loc')]
  self.assertEqual(len(loc),len(set(loc)))
  self.assertEqual(policy.clean_sitemap_xml(xml,ROOT),(xml,[]))
  for name in 'live culture map tavern dashboard'.split():self.assertIn(BASE+name+'/',loc)
  self.assertEqual(set(map(unquote,policy.sitemap_eligible_html_urls(ROOT,xml))),set(map(unquote,(ROOT/"sitemap.txt").read_text("utf8").splitlines())))
  print(len(loc),len((ROOT/'sitemap.txt').read_text('utf8').splitlines()))
if __name__=='__main__':unittest.main()
