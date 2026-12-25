#!/usr/bin/env python3
"""Google text sitemap: derived from the final XML's eligible, self-canonical HTML.
One absolute URL per line, UTF-8, no BOM, no comments, no private/redirect pages.
No network, no submission; XML remains authoritative. --check is read-only.
"""
from __future__ import annotations
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote, unquote
from xml.etree import ElementTree as ET
import argparse, sys
import sitemap_policy as policy

ROOT=Path(__file__).resolve().parents[1]
NS="{http://www.sitemaps.org/schemas/sitemap/0.9}"
def build(root:Path,xml_text:str)->str:
    tree=ET.fromstring(xml_text)
    if tree.tag!=NS+"urlset":raise ValueError("expected sitemap urlset 0.9")
    seen=set(); urls=[]
    for node in tree.findall(NS+"url"):
        loc=(node.findtext(NS+"loc") or "").strip()
        st=policy.sitemap_entry_status(root,loc)
        if not st["eligible"]:
            raise ValueError(f"XML entry is invalid or noindex: {loc} ({st['reason']})")
        if not st.get("canonical"):continue  # existing approved text documents are excluded from HTML-only alternate
        url=st["canonical"];sp=urlsplit(url)
        path=quote(unquote(sp.path),safe="/-._~")
        canonical=urlunsplit(("https",policy.HOST,path,"",""))
        identity=policy.url_identity(path)
        if identity in seen:raise ValueError(f"duplicate canonical identity: {canonical}")
        seen.add(identity);urls.append(canonical)
    if not urls or len(urls)>50000:raise ValueError("text sitemap page count out of range")
    data="\n".join(sorted(urls))+"\n"
    if len(data.encode("utf-8"))>50*1024*1024:raise ValueError("text sitemap exceeds 50 MB")
    return data

def main()->int:
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=ROOT);p.add_argument("--check",action="store_true");a=p.parse_args()
    root=a.root.resolve();dst=root/"sitemap.txt";data=build(root,(root/"sitemap.xml").read_text(encoding="utf-8"));b=data.encode("utf-8")
    same=dst.is_file() and dst.read_bytes().replace(b"\r\n",b"\n")==b
    print(f"[text sitemap] {len(data.splitlines())} canonical HTML URLs, {len(b)} bytes, "+("current" if same else "needs update"))
    if a.check:return 0 if same else 1
    if not same:
        tmp=root/"sitemap.txt.new"
        if tmp.exists():raise FileExistsError(tmp)
        tmp.write_bytes(b);tmp.replace(dst)
    return 0
if __name__=="__main__":raise SystemExit(main())
