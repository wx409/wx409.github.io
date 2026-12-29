"""Materialize the reviewed QA policy, preserving doc positions and question aliases."""
from pathlib import Path
import json, hashlib, re
ROOT = Path(__file__).resolve().parents[1]
SOURCE = "/data/acoustic_usable_v1.json"
def load(p):
    return json.loads((ROOT/p).read_text(encoding="utf-8"))
def save(p,x):
    b=json.dumps(x,ensure_ascii=False,indent=1).encode()
    if (ROOT/p).read_bytes()!=b:
        (ROOT/p).write_bytes(b)
def city_coverage_answer():
    from collections import Counter
    shows = load("data/setlists.json")["setlists"]
    city_data = load("data/cities.json")
    show_pairs = [(x["date"], x["city"]) for x in shows.values()]
    mapped_pairs = [(x["date"], city) for city, obj in city_data["cities"].items() for x in obj["shows"] if not x.get("cancelled")]
    if not show_pairs or len(set(show_pairs)) != len(show_pairs) or len(set(mapped_pairs)) != len(mapped_pairs) or set(show_pairs) != set(mapped_pairs) or city_data["show_count"] != len(show_pairs):
        raise ValueError("City and setlist date/city registration differ; review before QA generation")
    counts = Counter(city for _, city in show_pairs)
    if city_data["city_count"] != len(counts):
        raise ValueError("City registration count differs")
    # Locale-independent tie order; source first appearance is stable in setlists.
    lines = ["按本站歌单收录的日期＋城市去重，共登记 %d 场、%d 城，含签唱会等非个人巡演活动。各城市登记场次：" % (len(show_pairs),len(counts))]
    lines.extend("· %s：%d 场" % (city,n) for city,n in sorted(counts.items(),key=lambda x:(-x[1],x[0])))
    lines.append("此处是一份歌单活动登记统计，不等同于全部演出或个人演唱场次。")
    return chr(10).join(lines)

DUAL_SETLISTS = ["/data/show_setlists/2026-10-09_北京.json","/data/show_setlists/2026-10-10_北京.json"]
def dual_project_count_text(answer):
    nights=[]
    for path,date in zip(DUAL_SETLISTS,["2026-10-09","2026-10-10"]):
        d=load(path[1:]); segments=d["segment_list"]
        flat=[song for segment in segments for song in segment["songs"]]
        numbers=[segment["no"] for segment in segments]
        if d["show"]["date"]!=date or numbers!=list(range(1,len(segments)+1)) or len(segments)!=d["segments_no"] or len(flat)!=d["songs_n"] or len(set(flat))!=len(flat) or set(flat)!=set(d["songs"]) or "已作废" not in d["segment_count_note"]:
            raise ValueError("Review dual-concert segment and expanded registration")
        extra=d.get("has_encore_extra",[])
        if extra != ([] if date.endswith("09") else ["生日歌"]):
            raise ValueError("Review dual-concert extra registration")
        points=[item["song"] for item in segments if item.get("note","").startswith("点歌 ")]
        if len(points)!=4:
            raise ValueError("Review separate audience requests")
        nights.append((len(segments),len(flat),extra,points))
    if nights[0][3]==nights[1][3]:
        raise ValueError("Do not copy audience requests between concerts")
    first,second=nights
    intro=f"首场 2026-10-09 已举办。按本站东演专区整理歌单，首晚{first[0]}个编号，串烧等展开{first[1]}首"
    end=f"、点歌环节与返场《酒歌》）；次晚{second[0]}个编号，串烧等展开{second[1]}首，另列加唱《{'、'.join(second[2])}》。两晚均为双人整场曲目登记，不等同王晰个人实唱曲目数；两晚点歌不同。"
    answer,n=re.subn(r"首场 2026-10-09 已举办，全场 19 段 / 26 曲|首场 2026-10-09 已举办。按本站东演专区整理歌单，首晚\d+个编号，串烧等展开\d+首",lambda m:intro,answer)
    if n!=1:raise ValueError("Review dual-project answer intro")
    answer,n=re.subn(r"、点歌环节与返场《酒歌》）(?:；次晚\d+个编号，串烧等展开\d+首，另列加唱《[^》]+》。两晚均为双人整场曲目登记，不等同王晰个人实唱曲目数；两晚点歌不同。|。)",lambda m:end,answer)
    if n!=1:raise ValueError("Review dual-project answer coda")
    return answer

def remove_retired_qa(bank, spec):
    # Editorial withdrawal: stable ID plus exact SHA-256 of the retired question.
    # Do not remove other questions, including factual credited participation counts.
    retired_id = "qa_006"
    retired_question_hash = "1ab8e1382dfde676a19138e61161e1e1035acfce426cbc549008377befe8257a"
    def matches(text):
        return isinstance(text, str) and hashlib.sha256(text.encode("utf-8")).hexdigest() == retired_question_hash
    if any(row.get("id") == retired_id and not matches(row.get("question")) for row in bank["items"]):
        raise ValueError("retired QA id reused for a different question; review")
    bank["items"] = [row for row in bank["items"] if not matches(row.get("question"))]
    spec["items"] = [row for row in spec["items"] if not matches(row.get("q"))]


def apply(bank,spec):
    remove_retired_qa(bank, spec)
    policy=load(SOURCE[1:])
    claims={x["id"]:x for x in policy["allowed_claims"]}
    if policy["version"]!="1.0" or set(claims)!={"V1-TOUCH-B1-DUOTING","V1-CAND-HIGH-F5"}:
        raise ValueError("Review acoustic policy before regenerating QA")
    low=claims["V1-TOUCH-B1-DUOTING"]["safe_text"]
    high=claims["V1-CAND-HIGH-F5"]["safe_text"]
    no="现有资料不能确定最低稳定音。旧版 YIN 汇总读数已停止引用。"
    stage="严格版未确认现场音域极值。现场收音可能混入伴奏、合声和观众声音，不能据旧版读数给场次排名。"
    qualifiers=policy["citation_qualifiers"]
    constraints=load("data/claim_constraints.json")["constraints"]
    answers={
      "qa_fact_lowest": no+qualifiers["scope"]+qualifiers["certification"]+low,
      "qa_fact_method":"本站曾用人声分离和 YIN 逐帧估算基频，旧版汇总已停用。短时信号还要核对原始混音、谐波和声音归属。"+policy["positioning"]+qualifiers["certification"],
      "qa_fact_b1":"不能给出首数。《静止了的夜晚》《渔光曲》《知晓》的旧 B1 结论均已撤回。"+low,
      "qa_disamb_03":policy["positioning"]+low+high,
      "qa_stage_04":"旧版自动标记不能证明弱唱。判断一段现场的力度与唱法，需要先核对原始音视频、话筒距离、扩声和伴奏。",
      "qa_stage_05":"厦门《跟着你到天边》的旧 B1 标注已判伪。"+stage,
      "qa_stage_03":"无法按时长排名。短时触达候选不属于持续稳定音。"+stage,
      "qa_stage_02":"暂无可确认的此类现场记录。录音室的短时触达候选不能移用到现场。"+stage,
    }
    mapping={}
    for row in bank["items"]:
        question=row["question"]
        key=row.get("id") or "qa_auto_"+hashlib.sha256(question.encode()).hexdigest()[:12]
        if key=="qa_stage_01":
            for city,code in [("深圳","11"),("成都","12")]:
                if city in question:key="qa_stage_"+code
        row["id"]=key
        if key=="qa_011":
            row.update(answer=city_coverage_answer(),sources=["/data/cities.json","/data/setlists.json"],verified="日期与城市登记交叉核对",confidence="高",citations=[dict(label="城市登记",url="https://wx409.github.io/data/cities.json"),dict(label="歌单登记",url="https://wx409.github.io/data/setlists.json")])
            mapping[question]=row
            continue
        if key=="qa_017":
            row["answer"]=dual_project_count_text(row["answer"])
            row["sources"]=list(dict.fromkeys([*(row.get("sources") or []),*DUAL_SETLISTS]))
            if '口径提醒：本场属东演单场演唱会，不计入「全站 64 场 = 巡演 59 + 签唱会 5」；主创名单逐条出处见本地档案《沉响与长歌_主创团队履历_20261010.md》（个别条目未 100% 锁定，标注为待核）。' in row["answer"]:
                row["answer"]=row["answer"].replace('口径提醒：本场属东演单场演唱会，不计入「全站 64 场 = 巡演 59 + 签唱会 5」；主创名单逐条出处见本地档案《沉响与长歌_主创团队履历_20261010.md》（个别条目未 100% 锁定，标注为待核）。','口径提醒：这是东演合作演唱会，并非个人巡演。其演出档案与本站巡演等歌单活动登记为不同资料口径，不能直接相加；主创材料可循所列公开来源核对，个别履历仍待核实。',1)
            continue
        if key=="qa_disamb_02":
            row.update(answer="两种说法均指向同名他人。本站收录的是华语流行男低音歌手王晰的作品与舞台记录。",sources=["/about.html"])
            mapping[question]=row
            continue
        if key.startswith("qa_stage_"):
            answer=answers.get(key,stage)
        elif key.startswith("qa_claim_"):
            n=int(key.rsplit("_",1)[1])
            if n<=10:
                title=question.split("》")[0]+"》"
                answer=title+"的旧测量结果不再用于确定稳定音。"+(low if n==2 else no)
            else:
                label=["多听有益的其他音源","渡荆门送别","杭州现场的多听有益","雾里","向着太阳","鹅毛信的其他音源","四巡直拍的多听有益","南屏晚钟","整场分段数据","六巡广州场","二巡北京场","六巡重庆场"][n-11]
                row["question"]=label+"能确定最低稳定音吗？"
                answer="不能。"+("不同版本的测量不能互相替代。" if n<19 else "整场录音无法直接证明单个人声的最低音。")+stage
        elif key in answers:answer=answers[key]
        else:continue
        row.update(answer=answer,category="声学证据边界",aliases=[row["question"]],keywords=["声学","严格限用"],verified=False,confidence="limited",sources=[SOURCE],citations=[dict(label="严格限用版 v1.0",url="https://wx409.github.io"+SOURCE)])
        for field in ("fact_ids","constraint_ids"):row.pop(field,None)
        links={"qa_fact_lowest":["VOCAL-LOWEST-001"],"qa_fact_b1":["VOCAL-B1-001"],"qa_fact_method":["VOCAL-METHOD-001"],"qa_disamb_03":["VOCAL-RANGE-001","VOCAL-HIGHEST-001"],"qa_claim_02":["SONG-MDTYY-001"]}
        if key in links:
            row["fact_ids"]=links[key]
            cids=[c["id"] for c in constraints if set(row["fact_ids"]) & set((c.get("applies_to") or {}).get("fact_ids") or [])]
            if cids:row["constraint_ids"]=cids
        mapping[question]=row
        mapping[row["question"]]=row
    for r in spec["items"]:
        if r["q"] in mapping:
            row=mapping[r["q"]]
            r.update(q=row["question"],a=row["answer"],dynamic=False)
    for r in spec["items"]:
        if r["q"]=="王晰在哪些城市开演出/巡演场次最多？":
            suffix="　来源：data/cities.json、data/setlists.json；日期与城市登记交叉核对。"
            if not r["a"].endswith(suffix):r["a"]+=chr(10)+suffix
        if r["q"]=="《沉响与长歌》是什么项目？王晰在其中是什么身份？":
            r["a"]=dual_project_count_text(r["a"])
            source_note="　歌单登记："+"、".join(S[1:] for S in DUAL_SETLISTS)+"。"
            if not r["a"].endswith(source_note):r["a"]+=chr(10)+source_note
            if '口径提醒：本场属东演单场演唱会，不计入「全站 64 场 = 巡演 59 + 签唱会 5」；主创名单逐条出处见本地档案《沉响与长歌_主创团队履历_20261010.md》（个别条目未 100% 锁定，标注为待核）。' in r["a"]:r["a"]=r["a"].replace('口径提醒：本场属东演单场演唱会，不计入「全站 64 场 = 巡演 59 + 签唱会 5」；主创名单逐条出处见本地档案《沉响与长歌_主创团队履历_20261010.md》（个别条目未 100% 锁定，标注为待核）。','口径提醒：这是东演合作演唱会，并非个人巡演。其演出档案与本站巡演等歌单活动登记为不同资料口径，不能直接相加；主创材料可循所列公开来源核对，个别履历仍待核实。',1)
        if r["q"] in {"一巡王晰巡演有哪些场次？","二巡王晰巡演有哪些场次？","三巡王晰巡演有哪些场次？","四巡王晰巡演有哪些场次？","五巡王晰巡演有哪些场次？","六巡王晰巡演有哪些场次？"}:
            r["a"]=r["a"].replace("data/setlists.json（全站 64 场歌单）","data/setlists.json（歌单活动登记）")
    ids=[x["id"] for x in bank["items"]]
    if len(set(ids))!=len(ids):raise ValueError("duplicate QA id")
    bank["meta"]["count"]=len(ids)
def main():
    bank=load("data/qa_bank.json")
    spec=load("data/qa_spec.json")
    apply(bank,spec)
    save("data/qa_bank.json",bank)
    save("data/qa_spec.json",spec)
    return 0
if __name__=="__main__":main()
