'use strict';
const $=id=>document.getElementById(id);
const local=document.body.hasAttribute('data-author');
const el=(tag,text,cls)=>{
  const node=document.createElement(tag);
  if(text!=null)node.textContent=text;
  if(cls)node.className=cls;
  return node;
};
function button(text,fn){const b=el('button',text); b.onclick=fn;return b}
function link(url,text){
  const a=el('a',text);a.target='_blank';a.rel='noopener noreferrer';
  if(/^https?:\/\//i.test(url))a.href=url;
  return a;
}
function choices(id,title,values){
  const n=$(id),prev=n.value;
  n.replaceChildren(new Option(title,''),...Array.from(new Set(values.filter(Boolean)),x=>new Option(x,x)));
  if([...n.options].some(x=>x.value===prev))n.value=prev;
}
const topics=[
 ['求学与比赛','师承|老师|音乐学院|青歌赛|金钟奖|快男|快乐男声','第一次登台之前，他跟谁学过什么？','核对学校、专业与年份。区分自述、校方记录和媒体转述。'],
 ['被看见的时刻','踢馆|我是歌手|声入人心|叶塞尼亚','节目播出后，哪些机会真的发生了变化？','先排前后的作品与邀约，再查同期采访。留意节目之前已有的积累。'],
 ['一首歌的选择','版权|选歌|选曲|想唱|我要你|不让唱','谁决定一首歌能不能上台？','把当晚说法、早年的曲目记录和正式节目单对读。回忆时间与事件时间分开记。'],
 ['巡演与城市','第一场|第一次巡演|收官|剧院|开票|延期','一场演出是怎么走到下一场的？','选择一座城市继续搜，留意改期、取消与重返同一场馆。排期不能证明到场。'],
 ['同曲不同现场','让她降落|敕勒歌|跟着你到天边|是你','同一首歌，在不同场合承担什么角色？','查首唱线索、点歌、正式演出与观众反馈。比较前先确认版本。'],
 ['别人怎样听他','低音炮|男低音|音色|听众|弹幕|入坑','别人给他的标签，和他对自己的描述重合吗？','分别收集本人说法、报道与不同听众的反应。高密度弹幕只代表那段样本。'],
 ['院团与合作','东方演艺|东演|长城长|草原之夜|沉响与长歌','进入院团前后，合作方式发生了什么变化？','把任职、合作、参演和媒体评价分开，找早期相似合作作对照。'],
 ['舞台之外','家乡|营口|小时候|父亲|母亲|长大以后','哪些记忆由他自己讲过？','核对是在讲自己、朗读别人的文字，还是在唱歌。涉及私人生活时先判断是否适合公开。']
];
let docs=[],matches=[],shown=0,topic=null,notes=new Map(),selected=new Set(),only=false,editing;
const year=d=>/^(19|20)\d\d/.test(d)?d.slice(0,4):'未注明';
function add(kind,id,title,body,ref,date='',url='',extra={}){
  const doc={kind,id:kind+'|'+id,title,body,ref,date:String(date||''),url,...extra};
  doc.search=[title,body,ref,doc.date,kind].join(' ').toLowerCase();
  docs.push(doc);
}
const loaders={
 press:d=>d.items.forEach(i=>add('媒体报道',i.id,i.title,i.quotes.join('\n'),i.media+' · '+(i.reporter||'署名待查')+' · 短摘，观点归原作者',i.date,i.url)),
 tour_quotes:d=>d.items.forEach(i=>add('现场引语',i.id,i.tour+' · '+i.city+' · '+i.source_title,[i.quote_primary,i.quote_secondary,i.context_note].filter(Boolean).join('\n'),[i.source_up,i.timecode,i.status].join(' · '),i.date,i.source_url)),
 timeline:d=>d.forEach(i=>add('生涯年表',i.date+'|'+i.title,i.title,i.stage||i.type,'年表线索 · '+(i.source||'出处待补'),i.date)),
 activity_master:d=>d.rows.forEach(i=>add('活动登记',i.date+'|'+i.title+'|'+i.city,i.title,[i.city,i.kind,...(i.songs||[]),i.note].filter(Boolean).join(' · '),[i.source,i.status,i.cancelled?'已取消或延期':'排期需核实'].join(' · '),i.date)),
 songs_meta:d=>Object.entries(d.songs).forEach(([key,i])=>{
   const dates=(i.live||[]).map(x=>[x.date,x.city,x.venue].join(' '));
   add('曲目档案',key,i.name,[i.album,i.attr,...dates].filter(Boolean).join('\n')||'场次待补','曲目索引 · 日期按发行字段，场次请核原单',i.release==='-'?'':i.release);
 }),
 danmaku_timeline:d=>d.videos.forEach(v=>v.peaks.forEach(p=>add('听众弹幕',v.bvid+'|'+p.t,v.title,p.samples.join('\n'),v.bvid+' · '+p.t+' 秒附近 · 匿名样例，非代表性调查','','https://www.bilibili.com/video/'+v.bvid+'/?t='+p.t))),
 tour_talks_sentences:d=>transcripts(d,'巡演转写'),
 voice_sentences:d=>transcripts(d,'声音节目')
};
function transcripts(d,kind){
  for(const g of d.groups)for(const i of g.items){
    const lines=i.sentences,src=i.source.split(/[\\/]/).pop();
    const part=i.part||Number(src.match(/(?:^|[\s_])p0*(\d+)\b/i)?.[1])||0;
    const url=i.bv?'https://www.bilibili.com/video/'+i.bv+'/'+(part?'?p='+part:''):'';
    const title=[i.tour,i.tour?i.city:'',i.part_title||src].filter(Boolean).join(' · ');
    const date=src.match(/(20\d{2})([01]\d)([0-3]\d)/);
    add(kind,src+'|'+part,title,lines.map(l=>l.text).join('\n'),src+' · 机器转写，标题归上传者，待核说话人和分段'+(date?' · 日期取自文件名':''),date?date.slice(1).join('-'):'',url,{lines});
  }
}
async function read(path){
  const res=await fetch(path,{cache:'no-store'});
  if(!res.ok)throw Error(path+' '+res.status);
  return res.json();
}
const warn=s=>$('errors').textContent+=s+'　';
let canSave=!local;
let versions=new Map(),progress,fresh=false;
function record(n){
  if(!versions.has(n.id))versions.set(n.id,[]);
  versions.get(n.id).push(n);
  notes.set(n.id,n);
}
async function track(){
  const encoder=new TextEncoder(),seen=new Set(progress.marks);
  for(let i=0;i<docs.length;i+=200){
    await Promise.all(docs.slice(i,i+200).map(async d=>{
      const data=[d.id,d.title,d.date,d.ref,d.url,d.body,d.lines?.map(l=>l.start_s)];
      const hash=await crypto.subtle.digest('SHA-256',encoder.encode(JSON.stringify(data)));
      d.mark=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
      d.unread=!seen.has(d.mark);
    }));
  }
  $('progress').hidden=false;
}
$('fresh').onclick=()=>{
  fresh=!fresh;$('fresh').setAttribute('aria-pressed',String(fresh));search();
};
$('seen').onclick=async()=>{
  const marks=new Set(matches.filter(d=>d.unread).map(d=>d.mark));
  if(!marks.size||!confirm('标记当前筛选内全部 '+marks.size+' 项为已读（含未展开页）？材料仍可在全部来源中查找。'))return;
  $('seen').disabled=$('refresh').disabled=true;
  try{
    const res=await fetch('seen',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({rev:progress.rev,marks:[...marks]})});
    if(!res.ok)throw Error();
    progress.rev=(await res.json()).rev;
    for(const d of docs)if(marks.has(d.mark))d.unread=false;
    search();
  }catch{warn('阅读进度未保存，请刷新来源后重试。')}
  finally{$('seen').disabled=$('refresh').disabled=false}
};
async function load(){
  $('progress').hidden=true;progress=null;
  $('refresh').disabled=true;$('errors').textContent='';$('count').textContent='读取中…';
  const files=Object.keys(loaders);
  const results=await Promise.allSettled([...files.map(f=>read('data/'+f+'.json')), ...local?[read('private')]:[]]);
  docs=[];
  results.forEach((r,j)=>{
    const key=files[j];
    try{
      if(r.status!=='fulfilled')throw r.reason;
      if(key)loaders[key](r.value);
      else{
        const data=r.value;
        for(const item of data.items)add(...item);
        versions=new Map();notes=new Map();data.notes.forEach(record);progress=data.progress;
        data.errors.forEach(warn);canSave=data.writable;
      }
    }catch(e){warn((key||'本机档案')+' 加载失败，请刷新。');if(!key)canSave=false}
  });
  if(progress){
    try{await track()}catch{warn('无法计算阅读进度。');progress=null}
  }
  if(!progress){fresh=false;$('fresh').setAttribute('aria-pressed','false')}
  choices('kind','全部来源',docs.map(d=>d.kind));
  choices('year','全部年份',docs.map(d=>year(d.date)).sort().reverse());
  $('refresh').disabled=false;search();renderBox();
}
function terms(){return $('query').value.toLowerCase().trim().split('|').map(s=>s.trim().split(/\s+/)).filter(a=>a[0])}
function findHit(doc,groups){
  const body=doc.body.toLowerCase();
  const offsets=groups.flat().map(t=>body.indexOf(t)).filter(i=>i>=0);
  return offsets.length?Math.min(...offsets):0;
}
function excerpt(doc,pos){
  let {title,kind,id,body,ref,url,date}=doc;
  if(doc.lines?.length){
    let k=body.slice(0,pos).split('\n').length-1;
    const line=doc.lines[k];
    body=doc.lines.slice(Math.max(0,k-1),k+2).map(l=>l.timecode+'　'+l.text).join('\n');
    ref+=' · '+line.timecode;id+='|'+line.start_s;
    if(url)url+=(url.includes('?')?'&':'?')+'t='+Math.floor(line.start_s);
  }else if(body.length>360){
    const start=Math.max(0,pos-90);
    body=(start?'…':'')+body.slice(start,start+360)+(start+360<body.length?'…':'');
    id+='|'+start;ref+=' · 摘录起点 '+start;
  }
  return {title,kind,id,body,ref,url,date};
}
function highlight(container,str){
  const words=terms().flat().slice(0,12).filter(x=>x.length<=100);
  if(!words.length){container.textContent=str;return}
  const re=new RegExp(words.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'gi');
  let last=0;
  for(const m of str.matchAll(re)){
    container.append(str.slice(last,m.index),el('mark',m[0]));last=m.index+m[0].length;
  }
  container.append(str.slice(last));
}
function search(){
  const groups=terms(),kind=$('kind').value,y=$('year').value;
  if(progress)$('newCount').textContent=progress.rev?'全库未读或有变化 · '+docs.filter(d=>d.unread).length+' 条':'首次使用，可将现有资料标为已读，以后只看增量。';
  matches=docs.filter(d=>(!fresh||d.unread)&&(!kind||d.kind===kind)&&(!y||year(d.date)===y)&&
    (!groups.length||groups.some(group=>group.every(t=>d.search.includes(t)))));
  if($('sort').selectedIndex){
    const order=$('sort').selectedIndex===1?1:-1;
    matches.sort((a,b)=>year(a.date)===year(b.date)?order*a.date.localeCompare(b.date):
      year(a.date)==='未注明'?1:year(b.date)==='未注明'?-1:order*a.date.localeCompare(b.date));
  }else{
    const rank=new Map();
    const bySource=new Map();
    for(const d of matches){
      const idx=bySource.get(d.kind)||0;rank.set(d,idx);bySource.set(d.kind,idx+1);
    }
    matches.sort((a,b)=>rank.get(a)-rank.get(b));
  }
  $('direction').replaceChildren();
  if(topic)$('direction').append(el('h2',topic[2]),el('p',topic[3]));
  [...$('topics').children].forEach((b,j)=>b.setAttribute('aria-pressed',String(topics[j]===topic)));
  $('count').textContent=matches.length?'找到 '+matches.length+' 条来源记录 · '+new Set(matches.map(m=>m.kind)).size+' 类 · 可能重复':'没有匹配项，试试缩短词或取消年份限制。';
  resetList();
}
function resetList(){shown=0;$('list').replaceChildren();more()}
function more(){
  for(const d of matches.slice(shown,shown+12)){
    const n=excerpt(d,findHit(d,terms()));
    $('list').append(card(n,d));shown++;
  }
  $('more').hidden=shown>=matches.length;
}
function readFull(d){
  const div=$('full');div.replaceChildren(el('h3',d.title),el('p',d.ref,'meta'));
  const pick=button('用选中文字查其他来源',()=>{
    const sel=window.getSelection(),s=sel.toString().trim();
    if(!s||!div.contains(sel.anchorNode)||!div.contains(sel.focusNode)||s.length>80)return alert('请在材料中选中一个短语');
    $('reader').close();lookup(s);
  });
  pick.onmousedown=e=>e.preventDefault();
  div.append(pick);
  if(d.lines){
    let pos=0;
    for(const l of d.lines){
      const at=pos,p=el('p'),b=button(l.timecode+' ＋',()=>edit(excerpt(d,at)));
      b.title='选取此处及相邻句';const t=el('span');highlight(t,l.text);
      p.append(b,' ',t);div.append(p);pos+=l.text.length+1;
    }
  }else{
    const p=el('p');highlight(p,d.body);div.append(p);
    if(d.body.length>360){
      const capture=button('选取划线文字',()=>{
      const sel=window.getSelection();
      if(!sel.rangeCount||!p.contains(sel.anchorNode)||!p.contains(sel.focusNode)||!sel.toString().trim())return alert('请先选中正文中的文字');
      const range=sel.getRangeAt(0),prefix=range.cloneRange();prefix.selectNodeContents(p);prefix.setEnd(range.startContainer,range.startOffset);
      const pos=prefix.toString().length,body=sel.toString();
      edit({...excerpt(d,0),id:d.id+'|'+pos+'-'+body.length,ref:d.ref+' · 起点 '+pos,body});
      });
      capture.onmousedown=e=>e.preventDefault();
      pick.after(capture);
    }
  }
  $('reader').showModal();$('reader').scrollTop=0;
  div.querySelector('mark')?.scrollIntoView({block:'center'});
}
function card(n,d){
  const a=el('article'),meta=el('div',null,'meta');
  meta.append(el('b',n.kind), '　'+(n.date||'日期待查')+(d?(d.unread&&progress?.rev?' · 未读或变动':''):'　'+n.status));
  const h=el('h3'),p=el('p',null,'body');
  if(d){highlight(h,n.title);highlight(p,n.body)}else{h.textContent=n.title;p.textContent=n.body}
  a.append(meta,h,p,el('div',n.ref||'出处待补','meta'));
  const actions=el('div',null,'actions');
  if(n.url)actions.append(link(n.url,'原始链接 ↗'));
  if(d){
    actions.append(button('读上下文',()=>readFull(d)));
    if(/^\d{4}-\d\d-\d\d/.test(n.date))actions.append(button('查同月',()=>lookup(n.date.slice(0,7))));
    if(n.kind==='曲目档案')actions.append(button('跨来源找歌名',()=>lookup(n.title)));
    actions.append(button(notes.has(n.id)?'已收 · 编辑':'＋ 收进选材夹',()=>edit(n)));
  }else{
    for(const [key,label] of [['tags','归档'],['idea','观察'],['gap','反证 / 待查'],['check','核对记录']]){
      if(n[key])a.append(el('p',label+'　'+n[key],'body'));
    }
    const b=button(selected.has(n.id)?'已勾选':'勾选对读',()=>{
      if(selected.has(n.id))selected.delete(n.id);else selected.add(n.id);renderBox();
    });
    b.setAttribute('aria-pressed',String(selected.has(n.id)));
    actions.append(b,button('编辑笔记',()=>edit(n)));
    const history=versions.get(n.id);
    if(local&&history?.length>1)actions.append(button('历次记录 · '+history.length,()=>{
      const div=$('full');div.replaceChildren();
      for(const v of [...history].reverse()){
        div.append(el('h3',v.title),el('p',v.rev+' · '+v.status,'meta'),
          el('p',[v.date,v.ref,v.url,v.body,v.tags,v.idea,v.gap,v.check].filter(Boolean).join('\n')));
      }
      $('reader').showModal();$('reader').scrollTop=0;
    }));
  }
  a.dataset.key=n.id;a.append(actions);return a;
}
function lookup(value,t=null){
  fresh=false;$('fresh').setAttribute('aria-pressed','false');
  topic=t;$('query').value=value;$('kind').value='';$('year').value='';search();
  $('query').scrollIntoView({block:'center'});
}
for(const t of topics)$('topics').append(button(t[0],()=>lookup(t[1],t)));
function edit(input){
  editing=notes.get(input.id)||{status:'待核',tags:topic?.[0]||'',...input};
  const form=$('note');form.reset();
  for(const c of form.elements)if(c.name)c.value=editing[c.name]||'';
  $('editTitle').textContent=notes.has(editing.id)?'编辑笔记':'摘录与批注';
  $('save').textContent=local?'保存到本机档案':'加入临时选材夹';
  $('validation').textContent=local?'本机保存，修改时保留前一版。':'仅保留在当前页面，离开前请下载。';
  $('editor').showModal();$('editor').scrollTop=0;
}
$('note').onsubmit=async e=>{
  e.preventDefault();const n={...editing,...Object.fromEntries(new FormData(e.target))};
  if(!n.title.trim()||(n.url&&!/^https?:\/\//i.test(n.url)))return $('validation').textContent='请填标题，链接限 HTTP 或 HTTPS。';
  if(n.status==='已核原件'&&(!(n.ref.trim()||n.url)||!n.check.trim()))return $('validation').textContent='请记录出处和核对过程。';
  $('save').disabled=true;
  try{
    if(local){
      if(!canSave)throw Error('档案未正常读取，请先备份并检查。');
      const r=await fetch('note',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(n)});
      if(!r.ok)throw Error('未保存，请检查本机服务、记录长度，或刷新来源后核对其他窗口的改动。');
      Object.assign(n,await r.json());
    }
    record(n);$('editor').close();renderBox();
    for(const a of $('list').children)if(a.dataset.key===n.id)a.querySelector('.actions button:last-child').textContent='已收 · 编辑';
  }catch(err){$('validation').textContent=err.message}
  finally{$('save').disabled=false}
};
function tags(n){return (n.tags||'').split(/[,，、]/).map(t=>t.trim()).filter(Boolean)}
function visible(){
  const s=$('find').value.trim().toLowerCase(),t=$('project').value,u=$('state').value;
  return [...notes.values()].filter(n=>(!only||selected.has(n.id))&&(!t||tags(n).includes(t))&&
    (!u||n.status===u)&&Object.values(n).join(' ').toLowerCase().includes(s))
    .sort((a,b)=>(a.date||'未知').localeCompare(b.date||'未知'));
}
function renderBox(){
  $('box').textContent='选材夹 · '+notes.size;
  const all=[...notes.values()];
  choices('project','全部问题',all.flatMap(tags));choices('state','全部状态',all.map(n=>n.status));
  const rows=visible();
  $('compare').textContent=(only?'显示全部':'仅看已勾选')+' · '+selected.size;
  $('stats').textContent='当前 '+rows.length+' 条 · 已核原件 '+rows.filter(n=>n.status==='已核原件').length+' 条 · 按材料日期排序。下载范围为当前列表。';
  $('saved').replaceChildren(...rows.map(n=>card(n)));
  if(!rows.length)$('saved').append(el('p',all.length?'调整筛选或勾选范围。':'在翻找素材页选一段材料，收进这里。'));
  $('export').disabled=!rows.length;
}
$('export').onclick=()=>{
  const content=visible().map(n=>['## '+n.title,n.kind+' · '+(n.date||'日期待查')+' · '+n.status,'归档　'+n.tags,'出处　'+n.ref,n.url,'摘录\n'+n.body,'观察\n'+n.idea,'反证与待查\n'+n.gap,'核对记录　'+n.check].join('\n\n')).join('\n\n---\n\n');
  const a=el('a');a.href=URL.createObjectURL(new Blob(['# 王晰 · 选材笔记\n\n'+content],{type:'text/markdown;charset=utf-8'}));
  a.download='王晰_选材笔记_'+new Date().toISOString().slice(0,10)+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
function tab(box){
  $('explore').hidden=box;$('collection').hidden=!box;
  $('box').setAttribute('aria-pressed',String(box));$('browse').setAttribute('aria-pressed',String(!box));
  if(box)renderBox();
}
$('browse').onclick=()=>tab(false);$('box').onclick=()=>tab(true);
$('close').onclick=()=>$('editor').close();$('back').onclick=()=>$('reader').close();
$('write').onclick=()=>edit({id:crypto.randomUUID(),kind:'手记'});
$('query').oninput=()=>{topic=null;search()};
for(const id of ['kind','year','sort'])$(id).onchange=search;
$('clear').onclick=()=>{$('sort').selectedIndex=0;lookup('')};
$('sample').onclick=()=>{
  for(let j=matches.length-1;j>0;j--){const k=Math.floor(Math.random()*(j+1));[matches[j],matches[k]]=[matches[k],matches[j]]}
  resetList();
};
$('more').onclick=more;$('refresh').onclick=load;
$('state').onchange=$('project').onchange=$('find').oninput=renderBox;
$('compare').onclick=()=>{only=!only;renderBox()};
$('storage').textContent=local?'笔记逐版写入本机档案。搁置的材料仍保留，可用状态筛选。':'临时选材只保留到关闭或重新加载页面。请及时下载。';
if(local){
  $('mode').textContent='本机研究室 · 私人档案';$('write').hidden=false;
  $('intro').textContent='对照公开档案、本机语料和草稿。保存摘录、疑问与反证，按章节导出小传素材。';
  document.querySelectorAll('.nav a').forEach(a=>{a.href='https://wx409.github.io'+a.pathname;a.target='_blank';a.rel='noreferrer'});
}else window.addEventListener('beforeunload',e=>{if(notes.size){e.preventDefault();e.returnValue=''}});
load();

