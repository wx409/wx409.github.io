# -*- coding: utf-8 -*-
"""Regenerate independent snapshot page from verified snapshot and actual run status."""
import json,datetime
from build_snapshot_from_official import ROOT,PATHS,render,atomic
def main():
    data=ROOT/PATHS[0]; state=ROOT/PATHS[2]
    rows=json.loads(data.read_text("utf8")) if data.exists() else []
    status=json.loads(state.read_text("utf8")) if state.exists() else dict(status="incomplete",processed_at="待核")
    atomic(ROOT/PATHS[3],render(rows,status))
    print("QQ terminal snapshot page generated",len(rows))
    return 0
if __name__=="__main__":raise SystemExit(main())
