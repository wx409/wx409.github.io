# -*- coding: utf-8 -*-
"""Reviewed public news archive for VNext. Pure renderer and candidate-only CLI."""
from __future__ import annotations
import argparse
from datetime import date
import hashlib
import html
import ipaddress
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, unquote, parse_qsl

SITE="https://wx409.github.io/"
CANONICAL=SITE+"vnext/news.html"
PUBLIC_REL="data/vnext/news_archive.json"
OUT_REL="vnext/news.html"
SCHEMA="wx.news.archive.v1"
TOP_KEYS={"schema","checked_at","items"}
ITEM_KEYS={"id","title","published_date","publisher","author","kind","tags","summary","url","source_family","verification","stance"}
KINDS={"新闻":"新闻报道","新闻报道":"新闻报道","news":"新闻报道","采访":"采访","本人采访":"采访","专访":"采访","interview":"采访","权威发布":"机构发布","机构发布":"机构发布","institutional":"机构发布","official":"机构发布","专业评价":"专业评价","professional":"专业评价","主创访谈":"主创访谈","creator":"主创访谈","发行介绍":"发行介绍","release":"发行介绍"}
VERIFIED={"已读公开正文","已读取正文","已核公开原文","公开原文已核","已核公开正文","原页正文已核","verified_public_text","read_original"}
TAG_ALIASES={
 "巡演现场":("巡演","演出","舞台","音乐会","音乐节","观众反馈"),
 "艺术理念":("艺术理念","演唱表达","爵士","听赏"),
 "声乐学习":("声乐学习","声乐","童声教育","教育"),
 "创作幕后":("创作幕后","音乐制作","录音","制作班底","声部"),
 "作品发行":("作品发行","专辑","新歌","版权"),
 "合作":("合作",), "文化交流":("文化交流","国际交流","古诗词","民歌","传承"),
 "奖项荣誉":("奖项","赛事"), "人文公益":("人文","公益"), "人物成长":("人物成长","职业发展","访谈"),
 "专业评价":("专业评价","发烧音响"), "节目与院团":("院团","综艺","歌舞剧","音乐剧"),
}
TAGS={alias:canonical for canonical,aliases in TAG_ALIASES.items() for alias in (canonical,*aliases)}
TRACKING={"utm_source","utm_medium","utm_campaign","utm_content","utm_term","spm","from","source","scene","luicode","lfid","launchid","fbclid","gclid"}
PRIVATE=re.compile(r"(?i)(?:[a-z]:[\\/]|\\\\[a-z0-9._-]+\\|(?:^|[\s\"'<(])/(?:users|home|mnt|private|var/folders)/|file://|(?:127\.0\.0\.1|localhost)|cookie|api[_-]?key|access[_-]?token|password|secret|weibo_archive|weibo_merged|xhs_archive|comments\.db|私有工具|原始转写|本地存档|本地路径|群聊截图|[<>]|[\x00-\x1f\x7f]|{{|}})")
PUBLIC_LIMIT=re.compile(r"(?:全球唯一|世界第一|全球第二|唯一男低音|最高稳定音|最低稳定音|61\.5\s*[Hh][Zz]|706\.0\s*[Hh][Zz]|最低音极限|音域排名|声学能力排名)")
ID_RE=re.compile(r"[a-z0-9][a-z0-9-]{2,79}")
FAMILY_RE=re.compile(r"[\w.-]{2,100}",re.UNICODE)
DATE_RE=re.compile(r"\d{4}-\d{2}-\d{2}")
class ArchiveError(ValueError): pass
def need(ok,msg):
    if not ok: raise ArchiveError(msg)
def e(s): return html.escape(str(s), quote=True)
def d(value):
    need(type(value) is str and DATE_RE.fullmatch(value),"bad date format")
    try: parsed=date.fromisoformat(value)
    except ValueError: raise ArchiveError("bad calendar date")
    need(parsed.isoformat()==value,"noncanonical date")
    return parsed
def safe_text(v,field,maxlen,optional=False):
    need(type(v) is str and v==v.strip() and len(v)<=maxlen and (optional or bool(v)),f"bad {field}")
    for check in (v,unquote(v)):
        need(not PRIVATE.search(check),f"private/unsafe {field}")
        need(not re.search(r"@[\w-]{2,}",check),f"private handle {field}")
    need(not PUBLIC_LIMIT.search(v),f"unreviewed capability claim {field}")
    return v
def safe_url(v):
    need(type(v) is str and 10<=len(v)<=1500 and v==v.strip(),"bad URL")
    u=urlsplit(v)
    need(u.scheme=="https" and u.hostname and not u.username and not u.password and u.port in (None,443),"HTTPS source required")
    host=u.hostname.lower()
    need(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}",host) is not None,"public host required")
    need(not host.endswith((".local",".internal",".test",".invalid",".localhost",".example")) and host!="wx409.github.io","not an external public source")
    try: ipaddress.ip_address(host)
    except ValueError: pass
    else: raise ArchiveError("IP literal forbidden")
    need(not u.fragment and not re.search(r"[\s\\<>\"']",v) and not PRIVATE.search(unquote(u.path+"?"+u.query)),"private/unsafe source URL")
    need(not re.search(r"\.(?:mp[34]|m4a|wav|flac|aac|ogg|opus|mkv|mov|webm|zip|rar|7z|exe)(?:$|/)",unquote(u.path),re.I),"media/download URL forbidden")
    q=parse_qsl(u.query,keep_blank_values=True)
    need(all(not re.search(r"(?:token|pass|auth|secret|cookie|sign|credential)",k,re.I) for k,_ in q),"sensitive source query")
    # conservative canonical comparison; preserve query on display, but remove pure referral keys for de-dup.
    qp=sorted((k,val) for k,val in q if k.lower() not in TRACKING)
    return (host,u.path.rstrip("/") or "/",tuple(qp))
def validate(doc):
    need(type(doc) is dict and set(doc)==TOP_KEYS,"exact top-level schema required")
    need(doc["schema"]==SCHEMA,"wrong schema")
    checked=d(doc["checked_at"])
    need(checked<=date.today(),"future verification date")
    raw=doc["items"]
    need(type(raw) is list and 0<len(raw)<=20000,"items required, max 20000")
    rows=[]; ids=set(); families=set(); urls=set()
    for r in raw:
        need(type(r) is dict and set(r)==ITEM_KEYS,"exact public item keys required")
        rid=r["id"]; fam=r["source_family"]
        need(type(rid) is str and ID_RE.fullmatch(rid) and rid not in ids,"bad or duplicate item ID")
        safe_text(fam,"source_family",100)
        need(FAMILY_RE.fullmatch(fam) and fam.casefold() not in families,"bad or duplicate source family")
        url_key=safe_url(r["url"])
        need(url_key not in urls,"duplicate canonical URL")
        dt=d(r["published_date"])
        need(dt<=checked,"published date later than review date")
        kind=r["kind"]
        need(type(kind) is str and kind in KINDS,"unknown source type")
        verify=r["verification"]
        need(type(verify) is str and verify in VERIFIED,"pending/unverified source not publishable")
        for k,lim,optional in (("title",180,False),("publisher",90,False),("author",90,True),("summary",120,False),("stance",90,False)):
            safe_text(r[k],k,lim,optional)
        tags=r["tags"]
        need(type(tags) is list and 1<=len(tags)<=8 and all(type(t) is str and t in TAGS for t in tags),"bad topic tag(s)")
        need(len(set(tags))==len(tags),"duplicate topic tag")
        ids.add(rid); families.add(fam.casefold()); urls.add(url_key)
        rows.append({**r,"kind":KINDS[kind],"tags":sorted({TAGS[t] for t in tags}),"verification":"已读公开正文"})
    return sorted(rows,key=lambda r:(-d(r["published_date"]).toordinal(),r["id"]))
CSS=r"""
body{background:#f2ede3;color:#15171c;font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;margin:0}
.news-wrap{width:min(1020px,calc(100% - 32px));margin-inline:auto}
.news-head{background:#0b1017;color:#faf6ee;padding:20px 0}
.news-brand{font-family:Georgia,"Songti SC",serif;font-size:22px;letter-spacing:.08em;text-decoration:none}
.news-nav{display:flex;gap:7px 16px;flex-wrap:wrap;margin-top:10px;font-size:14px}
.news-nav a,.news-brand{color:inherit}.news-nav [aria-current]{color:#e0c493}
.news-hero{padding:42px 0 22px;border-bottom:1px solid #d1c6b5}
.eyebrow{font-size:12px;color:#713626;letter-spacing:.13em;text-transform:uppercase}
.news-hero h1{margin:4px 0;font-family:Georgia,"Songti SC",serif;font-size:clamp(32px,6vw,60px);line-height:1.2}
.news-hero p{max-width:66ch}.news-meta{color:#5a5145;font-size:14px}
.news-controls{background:#faf6ee;border:1px solid #d1c6b5;border-radius:12px;padding:18px;margin:24px 0}
.news-filters{display:grid;grid-template-columns:2fr 1fr 1fr;gap:12px}
.news-controls label{display:block;font-weight:600}.news-controls input[type=search],.news-controls select{width:100%;padding:10px;border:1px solid #9c9180;border-radius:6px;font:inherit;color:#15171c;background:white;min-height:44px}
.news-controls fieldset{border:0;padding:0;margin:16px 0}.news-controls legend{font-weight:600}
.news-tag-controls{display:flex;flex-wrap:wrap;gap:7px}.news-tag-controls label{font-size:14px;background:#e9e1d3;padding:6px 9px;border-radius:6px;cursor:pointer}
.news-tag-controls input{accent-color:#7c291f}.news-controls button{font:inherit;background:#7c291f;color:white;border:0;padding:8px 16px;border-radius:6px;min-height:44px;cursor:pointer}
.news-controls button:disabled{opacity:.55;cursor:default}.news-status{margin-inline-start:12px}.news-year{margin:34px 0 14px;font-size:26px;font-family:Georgia,"Songti SC",serif;border-bottom:1px solid #d1c6b5}
.news-card{background:#faf6ee;border:1px solid #d1c6b5;border-radius:12px;padding:18px 22px;margin:10px 0;scroll-margin-top:16px;overflow-wrap:anywhere}
.news-card h3{font-size:clamp(17px,3vw,22px);line-height:1.5;margin:6px 0}
.news-card p{margin:5px 0}.news-card h3 a{color:#7c291f;text-underline-offset:4px}
.news-tags{display:flex;gap:5px;flex-wrap:wrap;list-style:none;padding:0;margin:12px 0 2px}
.news-tags li{background:#e9e1d3;color:#41372d;border-radius:5px;padding:3px 8px;font-size:13px}
.news-source{font-size:13px;color:#51483e}.news-role{color:#234c49;font-weight:600}
.news-foot{padding:26px 0;margin-top:38px;border-top:1px solid #d1c6b5;color:#51483e;font-size:14px}
.news-foot a{color:#7c291f}.news-skip{position:absolute;left:12px;top:-80px;background:#e0c493;color:#15171c;z-index:10;padding:8px 12px}
.news-skip:focus{top:8px} :focus-visible{outline:2px solid #7c291f;outline-offset:3px}
[hidden]{display:none!important} *{box-sizing:border-box}
@media(max-width:660px){.news-filters{grid-template-columns:1fr}.news-card{padding:15px}.news-hero{padding:28px 0 18px}.news-tag-controls label{min-height:40px}.news-nav{gap:10px 13px}}
"""
JS=r"""
(function(){
  "use strict";
  const form=document.getElementById("news-controls");
  const query=document.getElementById("news-query"), year=document.getElementById("news-year"), kind=document.getElementById("news-kind");
  const choices=Array.from(form.querySelectorAll('input[type=checkbox]'));
  const groups=Array.from(document.querySelectorAll(".news-group"));
  const cards=Array.from(document.querySelectorAll(".news-card"));
  const count=document.getElementById("news-count"), empty=document.getElementById("news-empty"), clear=form.querySelector('button[type="reset"]');
  const normalize=s=>String(s).normalize("NFKC").toLocaleLowerCase();
  function filter(){
    const terms=normalize(query.value).trim().split(/\s+/).filter(Boolean);
    const selected=choices.filter(x=>x.checked).map(x=>x.value);
    let n=0;
    cards.forEach(card=>{
      const tags=Array.from(card.querySelectorAll(".news-tags li")).map(x=>x.textContent);
      const text=normalize(card.textContent);
      const visible=(!year.value||year.value===card.dataset.year)&&(!kind.value||kind.value===card.dataset.kind)&&selected.every(t=>tags.includes(t))&&terms.every(t=>text.includes(t));
      card.hidden=!visible;
      if(visible)n++;
    });
    groups.forEach(g=>{g.hidden=!Array.from(g.querySelectorAll(".news-card")).some(card=>!card.hidden);});
    count.textContent="显示 "+n+" / "+cards.length+" 条";
    empty.hidden=n!==0;
    clear.disabled=!query.value.trim()&&!year.value&&!kind.value&&selected.length===0;
  }
  form.addEventListener("input",filter);
  form.addEventListener("change",filter);
  form.addEventListener("submit",function(ev){ev.preventDefault();filter();});
  form.addEventListener("reset",function(){setTimeout(filter,0);});
  form.hidden=false;
  filter();
}());
"""
def js_json(v):
    return json.dumps(v,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026").replace("\u2028","\\u2028").replace("\u2029","\\u2029")
def render(doc):
    rows=validate(doc)
    checked=doc["checked_at"]
    years=sorted({r["published_date"][:4] for r in rows},reverse=True)
    kinds=sorted({r["kind"] for r in rows}); tags=sorted(set(t for r in rows for t in r["tags"]))
    ld={"@context":"https://schema.org","@type":"CollectionPage","@id":CANONICAL+"#webpage","url":CANONICAL,"name":"新闻与采访档案｜低处的微光","description":"王晰的公开新闻、访谈及机构发布索引，倒序和主题筛选。","inLanguage":"zh-CN","dateModified":checked,"about":{"@id":SITE+"#person"},"mainEntity":{"@type":"ItemList","numberOfItems":len(rows),"itemListElement":[{"@type":"ListItem","position":i+1,"item":{"@type":"CreativeWork","name":r["title"],"url":r["url"],"datePublished":r["published_date"]}} for i,r in enumerate(rows)]}}
    options=lambda values: "".join(f'<option value="{e(x)}">{e(x)}</option>' for x in values)
    h=['<!doctype html>','<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">','<title>新闻与采访档案｜低处的微光｜王晰人物资料馆</title>','<meta name="description" content="王晰公开新闻、采访、机构发布与专业评价的索引；按发表日期倒序，支持主题、年份、来源类型和关键词筛选。">',f'<link rel="canonical" href="{CANONICAL}">','<meta name="theme-color" content="#0b1017">',f'<style>{CSS}</style>',f'<script type="application/ld+json">{js_json(ld)}</script></head><body>', '<a class="news-skip" href="#main">跳到正文</a>', '<header class="news-head"><div class="news-wrap"><a class="news-brand" href="index.html">低处的微光｜王晰人物资料馆</a><nav class="news-nav" aria-label="资料馆导航"><a href="index.html">初识王晰</a><a href="works.html">作品与声音</a><a href="career.html">舞台与岁月</a><a href="people.html">众人眼中的王晰</a><a href="news.html" aria-current="page">新闻与采访</a><a href="search.html">档案检索</a><a href="research.html">研究室</a></nav></div></header>', '<main id="main" class="news-wrap"><section class="news-hero"><p class="eyebrow">公开来源 · 时间索引</p><h1>新闻与采访档案</h1><p>从新闻和访谈里重新认识王晰。每条记录保留原文、媒体或发布机构和简短的编辑概述，按<strong>新闻发表日期</strong>自新至旧排列，不将发表日视为活动发生日。</p>', f'<p class="news-meta">现有 {len(rows)} 条已读公开来源｜本批整理核验：<time datetime="{e(checked)}">{e(checked)}</time>。来源类别和观点归属分开标注；机构或发行方发布不等同独立专业评价。只收录标题、源链接和编辑概述，不转载全文。未核内容不进入本页。</p></section>',
       '<form class="news-controls" id="news-controls" hidden aria-label="新闻档案筛选"><div class="news-filters"><label>关键词<input id="news-query" type="search" autocomplete="off" placeholder="例如：巡演 北京 创作"></label><label>发表年份<select id="news-year"><option value="">全部年份</option>'+options(years)+'</select></label><label>来源类型<select id="news-kind"><option value="">全部类型</option>'+options(kinds)+'</select></label></div>',
       '<fieldset><legend>主题标签（多选须同时包含）</legend><div class="news-tag-controls">'+''.join(f'<label><input type="checkbox" value="{e(t)}"> {e(t)}</label>' for t in tags)+'</div></fieldset><button type="reset">清除筛选</button><span class="news-status" role="status" aria-live="polite" id="news-count"></span></form>',
       '<noscript><p>本页无需启用 JavaScript 即可阅读完整倒序列表；筛选需启用 JavaScript。</p></noscript><p id="news-empty" hidden>没有匹配条目。请减少标签或清除筛选。</p>']
    for year in years:
        h.append(f'<section class="news-group" aria-labelledby="year-{year}"><h2 class="news-year" id="year-{year}">{year} 年</h2>')
        for r in (x for x in rows if x["published_date"].startswith(year)):
            pdate=e(r["published_date"]); auth=(" · "+e(r["author"])) if r["author"] else ""
            tags_html="".join(f'<li>{e(t)}</li>' for t in r["tags"])
            h.append(f'<article class="news-card" id="news-{e(r["id"])}" data-year="{year}" data-kind="{e(r["kind"])}"><p class="news-meta"><time datetime="{pdate}">{pdate}</time> · {e(r["publisher"])}{auth} · {e(r["kind"])}</p><h3><a href="{e(r["url"])}" target="_blank" rel="noopener noreferrer">{e(r["title"])} ↗</a></h3><p>{e(r["summary"])}</p><p class="news-source"><span class="news-role">{e(r["stance"])}</span> · 状态：{e(r["verification"])} · <a href="#news-{e(r["id"])}">条目定位</a></p><ul class="news-tags" aria-label="主题标签">{tags_html}</ul></article>')
        h.append("</section>")
    h.append('</main><footer class="news-foot"><div class="news-wrap">非官方歌迷维护 · 仅索引公开来源。<a href="../press.html">旧媒体报道页</a> 仍保留。<a href="../policy.html">引用与数据政策</a> · <a href="../submit.html">参与纠错</a> · <a href="index.html">返回资料馆</a></div></footer>')
    h.append("<script>"+JS+"</script></body></html>")
    return "\n".join(h).encode("utf-8")+b"\n"

def render_outputs(doc):
    return {OUT_REL:render(doc)}
def digest(b): return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path)
    p.add_argument("--check",action="store_true",help="validate and render in memory only")
    p.add_argument("--candidate-out",type=Path,help="exclusive new independent HTML output (never an existing file)")
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        selftest(); return
    need(a.input is not None,"--input required")
    need(bool(a.check)!=bool(a.candidate_out),"choose --check or --candidate-out")
    doc=json.loads(a.input.read_text(encoding="utf-8-sig"))
    page=render(doc)
    if a.candidate_out:
        q=a.candidate_out.resolve()
        # CLI is candidate-only, not a production build; prohibit known production path and exact generated names.
        need(not q.exists() and q.parent.is_dir() and q.name.startswith("news_archive_candidate_") and q.suffix==".html","exclusive candidate HTML path required")
        need(not any(x in str(q).replace("\\","/").lower() for x in ("/wx409.github.io/","/project_b/","/vnext/")),"production path forbidden")
        with q.open("xb") as f:f.write(page)
        need(q.read_bytes()==page,"candidate readback failed")
    print(json.dumps({"status":"PASS","items":len(validate(doc)),"sha256":digest(page),"bytes":len(page),"output":OUT_REL},ensure_ascii=False))
def selftest():
    from copy import deepcopy
    from html.parser import HTMLParser
    r={"id":"news-a","title":"虚构测试条目 & 文字","published_date":"2024-11-01","publisher":"测试机构","author":"","kind":"news","tags":["巡演","演出"],"summary":"测试概述","url":"https://news.example.com/path?a=1&b=2","source_family":"family-a","verification":"已读公开正文","stance":"媒体报道"}
    b={**r,"id":"news-b","published_date":"2025-01-03","url":"https://news.example.com/second","source_family":"family-b","kind":"interview","tags":["创作幕后"]}
    doc={"schema":SCHEMA,"checked_at":"2025-02-01","items":[r,b]}
    rendered=render(doc).decode()
    checks=0
    def check(cond):
        nonlocal checks
        need(cond,"test failed")
        checks+=1
    def reject(fn):
        try: fn()
        except (ArchiveError,ValueError): check(True);return
        raise AssertionError("unsafe fixture accepted")
    check(rendered.index('id="news-news-b"')<rendered.index('id="news-news-a"'))
    check('虚构测试条目 &amp; 文字' in rendered and 'a=1&amp;b=2' in rendered)
    check('2025 年' in rendered and '2024 年' in rendered and 'datetime="2025-01-03"' in rendered)
    check('发表日期' in rendered and '不将发表日视为活动发生日' in rendered)
    check('class="news-controls" id="news-controls" hidden' in rendered and rendered.count('class="news-card"')==2)
    check('selected.every' in rendered and 'terms.every' in rendered and 'aria-live="polite"' in rendered)
    check(f'<link rel="canonical" href="{CANONICAL}">' in rendered)
    check('href="../press.html"' in rendered and 'https://news.example.com/second' in rendered)
    check(render(doc)==render(doc))
    def bad(key,value):
        x=deepcopy(doc);x["items"][0][key]=value;return x
    reject(lambda:render(bad("published_date","2024-02-31")))
    reject(lambda:render(bad("published_date","2026-02-01")))
    reject(lambda:render(bad("url","javascript:alert(1)")))
    reject(lambda:render(bad("url","https://user:pass@news.example.com/a")))
    reject(lambda:render(bad("url","https://news.example.com/song.mp3")))
    reject(lambda:render(bad("url","https://news.example.com/a?access_token=123")))
    reject(lambda:render(bad("url","https://127.0.0.1/a")))
    reject(lambda:render(bad("url","https://wx409.github.io/press.html")))
    reject(lambda:render(bad("summary","D:\\wx\\private")))
    reject(lambda:render(bad("summary","<script>alert(1)</script>")))
    reject(lambda:render(bad("author","@somehandle")))
    reject(lambda:render(bad("summary","全球唯一男低音")))
    reject(lambda:render(bad("summary","长"*121)))
    reject(lambda:render(bad("verification","候选未核")))
    reject(lambda:render(bad("source_family","family-b")))
    reject(lambda:render(bad("id","news-b")))
    reject(lambda:render(bad("url","https://news.example.com/second?utm_source=x")))
    reject(lambda:render(bad("tags",["巡演","巡演"])))
    reject(lambda:render(bad("tags",["不受控标签"])))
    reject(lambda:render(bad("raw_transcript","private")))
    reject(lambda:render({**doc,"private_path":"a"}))
    class Parsed(HTMLParser):
        def __init__(self):super().__init__();self.ids=[];self.times=[];self.script_count=0
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if "id" in a:self.ids.append(a["id"])
            if tag=="time":self.times.append(a.get("datetime"))
            if tag=="script":self.script_count+=1
    parser=Parsed();parser.feed(rendered)
    check(len(parser.ids)==len(set(parser.ids)) and parser.times==["2025-02-01","2025-01-03","2024-11-01"])
    check(parser.script_count==2)
    check(len(TAG_ALIASES)==12 and "巡演现场" in rendered and "演出</li>" not in rendered)
    print(json.dumps({"status":"PASS","checks":checks,"bytes":len(rendered.encode()),"render_sha256":digest(rendered.encode())}))
if __name__=="__main__":
    try: main()
    except (ArchiveError,ValueError,OSError) as exc: print("HOLD:",str(exc),file=sys.stderr);raise SystemExit(2)
