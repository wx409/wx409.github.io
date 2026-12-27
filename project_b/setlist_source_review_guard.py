"""Fail closed if a reviewed withdrawn source row is reintroduced by old workbook flattening.
Only exact date / scene / raw or canonical title identities; no generic filtering or whole-work withdrawal. The historical evidence is private.
"""
import hashlib
import json
REVOKED = frozenset(['b6feaa03369bb917be7b25f30807b2a5a3b186ddbde532233a7846a0ecbcc9a4', '82602ef6b66df31af62675378a96c71556ad96aedc458d2e0aaaee271a96af7b'])

class SetlistSourceReviewError(RuntimeError):
    pass

def check(df):
    for _,r in df.iterrows():
        day=str(r.get("日期") or "")[:10]
        scene=str(r.get("场次") or "").strip()
        for field in ("曲目","数据层归一名"):
            title=str(r.get(field) or "").strip()
            key=hashlib.sha256(json.dumps([day,scene,title],ensure_ascii=False,separators=(",", ":")).encode("utf8")).hexdigest()
            if key in REVOKED:
                raise SetlistSourceReviewError("withdrawn songlist source row reintroduced; explicit source review required")
