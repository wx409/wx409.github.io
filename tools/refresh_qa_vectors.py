"""Refresh only QA rows in an existing, already augmented semantic catalog."""
from pathlib import Path
import os,sys,json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'project_b'))
from qa_strict import ROOT,main,load
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
def refresh():
    main()
    from sentence_transformers import SentenceTransformer
    folder=ROOT/'data/kb/semantic'
    meta=load(folder/'manifest.json')
    docs=load(folder/'docs.json')
    qa=load('data/qa_bank.json')['items']
    indices={x['id']:i for i,x in enumerate(docs) if x['type']=='qa'}
    assert len(indices)==len(qa) and meta['doc_count']==len(docs) and meta['dim']==512
    assert meta['model']=='BAAI/bge-small-zh-v1.5'
    arr=np.fromfile(folder/'vectors.bin',dtype=np.int8).reshape(len(docs),512)
    positions=[]
    for n,row in enumerate(qa):
        pos=indices['qa:'+str(n)]
        docs[pos]['text']=(row['question']+' '+row['answer'])[:300]
        positions.append(pos)
    model=SentenceTransformer(meta['model'],device='cpu',local_files_only=True)
    emb=model.encode([docs[i]['text'] for i in positions],normalize_embeddings=True,batch_size=16)
    arr[positions]=np.clip(np.round(emb*127),-127,127).astype(np.int8)
    graph=load(folder/'graph.json')
    x=arr.astype(np.float32)
    sim=x@x.T
    np.fill_diagonal(sim,-1)
    for i,doc in enumerate(docs):
        best=np.argsort(-sim[i])[:meta['topk']]
        graph[doc['id']]=[docs[j]['id'] for j in best if sim[i,j]>0]
    meta['qa_review']='acoustic v1.0'
    for name,value in [('docs',docs),('graph',graph),('manifest',meta)]:
        (folder/(name+'.json')).write_bytes(json.dumps(value,ensure_ascii=False,indent=1 if name=='manifest' else None).encode())
    (folder/'vectors.bin').write_bytes(arr.tobytes())
if __name__=='__main__':refresh()
