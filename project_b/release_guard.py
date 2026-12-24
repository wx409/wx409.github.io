from pathlib import Path
import json, re
import quarantine_legacy_acoustic_pages as legacy
import qa_strict

ROOT = Path(__file__).resolve().parents[1]

def policy():
    data = qa_strict.load('data/acoustic_usable_v1.json')
    if data['version'] != '1.0' or [x['id'] for x in data['allowed_claims']] != ['V1-TOUCH-B1-DUOTING','V1-CAND-HIGH-F5']:
        raise ValueError('Unexpected policy')
    return data['positioning']

def retired_claims():
    return {"schema":"citable-claims/v2","status":"withdrawn","claims":[],
            "current_source":qa_strict.SOURCE,"caliber":policy()}

def clean_alerts():
    from redact_local_paths import strip_shares, walk
    p=ROOT/'data/notifications.json'
    data=walk(json.loads(strip_shares(p.read_text(encoding='utf8'))))
    for item in data['items']:
        if re.search(r'最低.{0,70}B1|B1.{0,40}最低|最高.{0,22}F5|4 首.{0,12}Low C',item['content']):
            item.update(title='旧声学通知已撤回',content=policy(),url='/acoustic-v1.html')
    p.write_bytes(json.dumps(data,ensure_ascii=False,indent=1).encode())

def main():
    clean_alerts()
    statement = policy()
    legacy.main()
    for name in ('works','songs','research','community'):
        p = ROOT / (name+'.html')
        old = p.read_text(encoding='utf8')
        s = re.sub(r'按稳定音口径，录音室曲目最低为《静止了的夜晚》B1[^"]*',statement,old)
        s = re.sub(r'王晰歌曲库：[^"]*最低稳定音 B1[^"]*','王晰歌曲库涵盖作品、专辑与现场记录，可按歌名、专辑或城市查找。',s)
        s = re.sub(r'(?m)^<li><a href="/vocal.html">声音数据</a>：最低稳定音 B1.*?</li>$','<li><a href="/acoustic-v1.html">声音数据的使用范围</a></li>',s)
        s = re.sub(r'(?m)^<h2>演唱风格量化（可复算的两个特征）</h2>.*$','',s)
        s = re.sub(r'(?m)^<tr><th>(最低稳定音|实测规模|跨度中位|音符内稳定性中位|颤音速率中位|音符密度中位|现场复现)</th>.*?</tr>\n','',s)
        s = re.sub(r'(?m)^<div style=.+?🧰 <b>素材与引用</b>：14 张专题卡.*?</div>\n','',s)
        if re.search(r'B1|低音下限|最高 F5',s):
            raise ValueError(name)
        if s != old:
            p.write_bytes(s.encode())
    qa_strict.save("data/citable_claims.json",retired_claims())
    verify()

def verify():
    policy()
    for name in legacy.PAGES:
        p = ROOT/name
        if (p.exists() or name=='vocal.html') and p.read_text(encoding='utf8') != legacy.STUB.format():
            raise ValueError(name)
    if qa_strict.load("data/citable_claims.json")!=retired_claims():
        raise ValueError("Legacy claims restored")
    for p in [ROOT/"history.html",*(ROOT/"tavern/ep").glob("*.html")]:
        text=p.read_text(encoding="utf8")
        if "录音室 72 首逐帧 F0（最低稳定音 B1" in text or "与本站全量实测方向一致" in text:
            raise ValueError(p.name)
    bank = qa_strict.load('data/qa_bank.json')
    spec = qa_strict.load('data/qa_spec.json')
    qa_strict.apply(bank,spec)
    if bank != qa_strict.load('data/qa_bank.json'):
        raise ValueError('QA regeneration required')
    for name in ('index.html','vnext/index.html','qa.html','llms.txt'):
        s = (ROOT/name).read_text(encoding='utf8')
        if re.search(r'(?<!旧版 YIN 管线的录音室)最低稳定音.{0,6}B1|4 首录音室曲目的最低稳定音|xsec_token=|[DE]:\\wx',s,re.I):
            raise ValueError(name)
        if name.endswith('index.html') and '这里收录他的作品、舞台足迹，以及不同人听见他的方式。' not in s:
            raise ValueError(name)

if __name__ == '__main__':
    main()
