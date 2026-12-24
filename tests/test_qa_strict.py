from pathlib import Path
import re,json
root=Path(__file__).resolve().parents[1]
def read(p):return (root/p).read_text(encoding='utf8')
def test_public_qa():
    bank=json.loads(read('data/qa_bank.json'))['items']
    assert len({r['id'] for r in bank})==len(bank)
    html=read('qa.html')
    faq=next(x for x in (json.loads(s) for s in re.findall(r'<script type="application/ld\+json">(.*?)</script>',html,re.S)) if x.get('@type')=='FAQPage')
    answers={x['name']:x['acceptedAnswer']['text'] for x in faq['mainEntity']}
    sem={x['id']:x['text'] for x in json.loads(read('data/kb/semantic/docs.json')) if x['type']=='qa'}
    for f in ['data/qa_bank.json','data/qa_spec.json','data/kb/semantic/docs.json','qa.html']:
        assert not re.search(r'A#1|61\.2Hz|61\.5Hz|706Hz|3\.52 个八度|claimable_soft',read(f)),f
    for i,x in enumerate(bank):
        if x.get('category')!='声学证据边界':continue
        assert x['confidence']=='limited' and not x['verified']
        assert answers[x['question']]==x['answer']
        assert sem['qa:'+str(i)]==(x['question']+' '+x['answer'])[:300]
        assert x['sources']==['/data/acoustic_usable_v1.json']
    assert '判伪' in next(x['answer'] for x in bank if x['id']=='qa_stage_05')
def test_strict_constraint_regeneration():
    import sys, copy
    sys.path.insert(0,str(root/'project_b'))
    import qa_strict
    bank=qa_strict.load('data/qa_bank.json')
    spec=qa_strict.load('data/qa_spec.json')
    constraints=qa_strict.load('data/claim_constraints.json')['constraints']
    for row in bank['items']:
        if row.get('id') in ('qa_fact_lowest','qa_fact_method'):
            row['constraint_ids']=['stale']
            row['answer']='stale'
    qa_strict.apply(bank,spec)
    for qid in ('qa_fact_lowest','qa_fact_method'):
        row=next(r for r in bank['items'] if r['id']==qid)
        applicable=[c for c in constraints if set(row['fact_ids']) & set(c['applies_to']['fact_ids'])]
        assert set(row['constraint_ids'])=={c['id'] for c in applicable}
        assert all(term in row['answer'] for c in applicable for term in c['required_concepts'])
        assert not row['verified'] and row['confidence']=='limited'
    b,s=copy.deepcopy(bank),copy.deepcopy(spec)
    qa_strict.apply(bank,spec)
    assert bank==b and spec==s
if __name__=='__main__':
    test_public_qa()
    test_strict_constraint_regeneration()
