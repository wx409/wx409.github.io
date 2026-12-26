# -*- coding: utf-8 -*-
"""Regenerate independent snapshot page from verified snapshot and actual run status."""
import json,datetime
from build_snapshot_from_official import ROOT,PATHS,render,atomic
def main():
    data=ROOT/PATHS[0]; state=ROOT/PATHS[2]
    rows=json.loads(data.read_text("utf8")) if data.exists() else []
    status=json.loads(state.read_text("utf8")) if state.exists() else dict(status="incomplete",processed_at="待核")
    if (ROOT/PATHS[3]).read_bytes().replace(b"\r\n",b"\n") != render(rows,status).replace(b"\r\n",b"\n"):
        raise SystemExit("page differs: repair through verified terminal publisher only")
    print("QQ terminal snapshot page verified",len(rows))
    return 0
if __name__=="__main__":raise SystemExit(main())
