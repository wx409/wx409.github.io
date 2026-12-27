"""Narrow reviewed source-owned relation withdrawals and pending relative-position contexts.
The private audit records the historical source evidence. Fingerprints prevent an old mirror from silently returning; they do not erase works or unrelated sources.
"""
import hashlib
import json
REVOKED = frozenset(['f5daf07e5a84f2b39bdbfe8242be3e47f8c5a0566cb5cf04e7de3c51959932ba', 'd5c87675156432bdcea5ba0402dae432394734c84196b654007b6fb6a9d2bf7c'])
PENDING = frozenset(['d5b30757059e374cf6ce385d6b87d28394cfaf61ec98bb4e8f2fcdfb149723c3', '7fde909d5d037f51e1af45977a749777d68840b5f880c62d4f9771c225c519f4'])
PENDING_CONTEXT = "点歌演唱片段，确切序号待核"

def identity(r):
    return hashlib.sha256(json.dumps([r.get(k, "") for k in ("source", "type", "target", "source_ref")],ensure_ascii=False,separators=(",", ":")).encode("utf8")).hexdigest()

def context(r, order):
    if identity(r) in PENDING and order in (0, None):
        return PENDING_CONTEXT
    return "第%s首" % order

def reconcile(existing, fresh):
    qualified = [r for r in fresh if isinstance(r,dict) and r.get("type")=="performed_in" and r.get("source_ref")=="setlists.json"]
    active = {identity(r): r for r in qualified}
    if any(sum(identity(r)==k for r in qualified)!=1 for k in PENDING):
        raise ValueError("reviewed pending relation must have one exact source occurrence")
    if any(k in active for k in REVOKED):
        raise ValueError("reviewed source-owned relation reintroduced; stop for explicit review")
    for k in PENDING:
        if k not in active or active[k].get("context") != PENDING_CONTEXT:
            raise ValueError("reviewed pending relation missing or order changed; stop for explicit review")
    return [r for r in existing if not isinstance(r,dict) or (identity(r) not in REVOKED and not (identity(r) in PENDING and r.get("context") != PENDING_CONTEXT))]
