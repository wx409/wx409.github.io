# -*- coding: utf-8 -*-
"""Retire obsolete public acoustic writing projections without touching private manuscripts."""
from __future__ import annotations
import argparse,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'data/topic_deepdives.json'

def build():
    return {"schema":"topic-deepdives/withdrawn-v1","status":"legacy_withdrawn","current_source":"data/acoustic_usable_v1.json","boundary":"三个旧专题仅保留研究线索的名称，不公开旧读数或能力结论。历史研究原件保留，不能作为现行引用；现行声学只有两项短时音高候选。", "topics":[{"id":i,"title":title,"status":"legacy_derived_not_current","phenomenon":"待重新核验；旧结论停止现行使用。","method":"现行证据边界见 acoustic-v1.html。","numbers":{},"counter":"不能根据旧测量、聚合数据或短时候选推断音域极值或演唱能力。","quotes":[]} for i,title in [("range","音域研究线索（历史停用）"),("vibrato","颤音研究线索（历史停用）"),("owncover","自有与翻唱的音区选择研究线索（历史停用）")]]}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args()
    b=(json.dumps(build(),ensure_ascii=False,indent=1)+'\n').encode('utf8')
    if a.check: return int(not OUT.exists() or OUT.read_bytes().replace(b'\r\n',b'\n')!=b)
    OUT.write_bytes(b);print('Legacy acoustic topics withdrawn; private originals unchanged');return 0
if __name__=='__main__':raise SystemExit(main())
