"""Final sitemap ownership transfer after VNext and sitemap policy audits."""
from pathlib import Path
import hashlib,json,os,tempfile
from xml.etree import ElementTree as ET
from build_sitemap_text import build
from sitemap_policy import sitemap_entry_status
def seal(root):
 p=root/'data/vnext_build_manifest.json';raw=p.read_bytes();doc=json.loads(raw)
 if doc.get('ok') is not True or doc['mode']!='production':raise ValueError('not a successful production rendering')
 rows={r['path']:r for r in doc['files']}
 if len(rows)!=len(doc['files']) or 'sitemap.xml' not in rows or not {'index.html','vnext/career.html','vnext/data/vnext_data.js','llms.txt'}<=set(rows):raise ValueError('incomplete manifest')
 for name,r in rows.items():
  file=(root/name).resolve()
  if not file.is_relative_to(root):raise ValueError(name)
  b=file.read_bytes()
  if name!='sitemap.xml' and (len(b)!=r['bytes'] or hashlib.sha256(b).hexdigest()!=r['sha256']):raise ValueError('unexpected change '+name)
 xml=(root/'sitemap.xml').read_bytes()
 urls=[e.text for e in ET.fromstring(xml).findall('{*}url/{*}loc')]
 if not urls or len(set(urls))!=len(urls) or any(not sitemap_entry_status(root,u)['eligible'] for u in urls):raise ValueError('policy')
 if build(root,xml.decode('utf8'))!=(root/'sitemap.txt').read_text('utf8'):raise ValueError('sitemap.txt drift')
 rows['sitemap.xml'].update(bytes=len(xml),sha256=hashlib.sha256(xml).hexdigest())
 if json.loads(raw)==doc:return
 with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
  f.write((json.dumps(doc,ensure_ascii=False,indent=2)+'\n').encode());tmp=Path(f.name)
 if p.read_bytes()!=raw or (root/'sitemap.xml').read_bytes()!=xml:raise ValueError('concurrent writer')
 os.replace(tmp,p)
if __name__=='__main__':seal(Path(__file__).resolve().parents[1])
