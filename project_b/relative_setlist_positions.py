'''Place only unknown-order records within verified relative anchors, never renumber.'''
import json
import warnings
from pathlib import Path

def rules(root):
    p=Path(root)/'data'/'relative_setlist_positions.json'
    return json.loads(p.read_text(encoding='utf8'))['positions'] if p.exists() else []

def place(rows,date,scene,positions,*,title='title',order='order'):
    rows=list(rows)
    def value(row):
        try: return float(row[order])
        except (TypeError,ValueError): return float('nan')
    for rule in positions:
        if (date,scene)!=(rule['date'],rule['scene']): continue
        ids=[[i for i,r in enumerate(rows) if r[title]==rule[key]] for key in ('title','after','before')]
        valid=all(len(x)==1 for x in ids)
        if valid:
            target,left,right=(x[0] for x in ids)
            unknown=value(rows[target])==0 or str(rows[target][order])=='待核'
            valid=unknown and len({target,left,right})==3 and left<right and 0<value(rows[left])<value(rows[right])
        if not valid:
            warnings.warn(f'relative order unresolved: {date}/{scene}/{rule["title"]}; records preserved')
            continue
        row=rows.pop(target)
        right=next(i for i,r in enumerate(rows) if r[title]==rule['before'])
        rows.insert(right,row)
    return rows
