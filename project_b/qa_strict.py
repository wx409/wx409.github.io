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
def apply(bank,spec):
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
