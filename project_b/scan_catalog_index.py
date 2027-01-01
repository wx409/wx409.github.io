"""R306 known MID scan. Install only after separate approval."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
DATA = ROOT / "data"
URL = "https://y.qq.com/m/client/music_index/index.html"
UA_M = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
UA_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def search_catalog(pages: int = 12, per: int = 50) -> dict[str, str]:
    import urllib.parse
    import urllib.request
    out: dict[str, str] = {}
    for pn in range(1, pages + 1):
        data = {"comm": {"ct": 24, "cv": 0, "format": "json"},
                "req_0": {"module": "music.search.SearchCgiService",
                          "method": "DoSearchForQQMusicMobile",
                          "param": {"query": "王晰", "num_per_page": per, "page_num": pn}}}
        u = "https://u.y.qq.com/cgi-bin/musicu.fcg?data=" + urllib.parse.quote(json.dumps(data))
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                u, headers={"User-Agent": UA_PC, "Referer": "https://y.qq.com/"}), timeout=25)
            j = json.loads(r.read().decode("utf-8", "ignore"))
            lst = ((((j.get("req_0") or {}).get("data") or {}).get("body") or {}).get("song") or {}).get("list") or []
        except Exception as e:
            print(f"  搜索第 {pn} 页失败: {str(e)[:60]}")
            break
        if not lst:
            break
        for s in lst:
            singers = " ".join((x.get("singer") or [{}])[0].get("name", "") if False else "" for x in [])
            names = " ".join((x.get("name") or "") for x in (s.get("singer") or []))
            if "王晰" not in names:
                continue
            mid = s.get("mid") or ""
            name = re.sub(r"<[^>]+>", "", str(s.get("name") or ""))
            if mid:
                out.setdefault(mid, name)
        time.sleep(0.6)
        print(f"  搜索第 {pn} 页 → 累计 {len(out)} 首")
    return out


def parse_index(page) -> dict | None:
    txt = page.inner_text("body")
    if "暂不支持音乐指数" in txt:
        return None
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    def after(label):
        for i, l in enumerate(lines):
            if l == label and i > 0:
                v = lines[i - 1].replace(",", "")
                try:
                    return float(v)
                except Exception:
                    return math.nan
        return None
    idx = after("音乐指数")
    if idx is None:
        return None
    rank=after("全站排名")
    return {"index":idx,"rank":rank if observation(rank) in ("positive","zero") else None, "yesterday_index":after("昨日指数")}


import math
from collections import Counter
from urllib.parse import urlsplit, parse_qs

def observation(v, error=False):
    if error:
        return 'read_error'
    if v is None:
        return 'missing'
    if type(v) not in (float, int) or (type(v) is float and not math.isfinite(v)) or v < 0:
        return 'invalid'
    return 'positive' if v > 0 else 'zero'

def reference(links=(), error=None):
    ids = set()
    n = bad = 0
    for link in links:
        n += 1
        try:
            vals = parse_qs(urlsplit(str(link)).query, keep_blank_values=True).get('mid', [])
        except ValueError:
            vals = []
        if len(vals) != 1 or not re.fullmatch('[a-zA-Z0-9]{14}', vals[0]):
            bad += 1
        else:
            ids.add(vals[0])
    return ids, dict(reference_rows=n if not error else None, unparsed=bad if not error else None,
        duplicates=n-bad-len(ids) if not error else None, reference_error=error,
        reference_parse_complete=bool(ids) and not error and not bad)

def quality(ref, results, catalog, day, start, end, errors=()):
    ids, meta = ref
    eligible = ids.intersection(results)
    dates = sorted({str(x.get('checked') or '') for x in results.values()})
    states = {m:v.get('observation_state') or observation(v.get('index')) for m,v in results.items()}
    hits = sum(states[m]=='positive' for m in eligible)
    complete = meta['reference_parse_complete'] and eligible == ids
    scope = bool(catalog) and not errors and set(results)==set(catalog)
    try:
        same = bool(day and datetime.fromisoformat(day).date().isoformat()==day
                    and start[:10]==end[:10]==day and start<=end and dates==[day])
    except (TypeError,ValueError):
        same = False
    comparable = complete and same
    valid = comparable and hits*10 >= 9*len(ids)
    reasons = []
    if not meta['reference_parse_complete']: reasons.append('reference_invalid')
    if eligible != ids: reasons.append('partial_reference')
    if not same: reasons.append('cross_date_or_unknown')
    if comparable and not valid: reasons.append('insufficient_hits')
    if not scope: reasons.append('partial_or_uncertain_catalog')
    counts = dict(Counter(states.values()))
    clean = not any(counts.get(k) for k in ('read_error','invalid'))
    if not clean: reasons.append('observation_errors')
    return dict(**meta, official=len(ids) if not meta['reference_error'] else None, hit=hits if ids else None,
        eligible=len(eligible), reference_complete=complete, comparable=comparable, valid=valid,
        catalog_complete=scope, catalog_expected=len(catalog), scanned=len(results),
        coverage_usable=valid and scope and clean, source_errors=list(errors),
        observations=counts, reason=','.join(reasons) or 'passed', official_date=day,
        started=start, finished=end, checked_dates=dates)

def snapshot(raw):
    try:
        rows = json.loads(raw)
        if not isinstance(rows,list) or not rows or not all(
            isinstance(r,dict) and isinstance(r.get('mid'),str)
            and re.fullmatch('[A-Za-z0-9]{14}',r['mid']) for r in rows):
            return None
        return {r['mid'] for r in rows}
    except (ValueError,TypeError):
        return None

def classify(results, snap, known, q):
    hits = [{'mid':m,**v} for m,v in results.items()
            if observation(v.get('index'), v.get('observation_state')=='read_error')=='positive']
    outside = [v for v in hits if v['mid'] not in snap] if snap else []
    q['outside_snapshot_valid'] = bool(snap)
    q['outside_known_valid'] = bool(snap and known and not q['source_errors'])
    unknown = [v for v in outside if v['mid'] not in known] if q['outside_known_valid'] else []
    return hits,outside,unknown

def report(p, visible):
    q=p['self_check']
    lines=[f"# 已知 MID 指数扫描 · {p['generated_at']}",'',
        f"合并库存 {p['catalog_size']}，本轮尝试 {q['scanned']}，本轮汇集 {q['catalog_expected']}。",
        f"参考非空行 {q['reference_rows']}，去重 MID {q['official']}，重复 {q['duplicates']}，无法解析 {q['unparsed']}，读取错误 {q['reference_error']}。",
        f"参考覆盖完整 {q['reference_complete']}，参考可比 {q['comparable']}，命中 {q['hit']}/{q['official']}，自检通过 {q['valid']}。",
        f"本轮范围完整 {q['catalog_complete']}，范围质检可用 {q['coverage_usable']}，原因 {q['reason']}。",
        f"参考日 {q['official_date']}，检查日 {q['checked_dates']}，输入异常 {q['source_errors']}。",
        f"观测分类 {q['observations']}（positive 有限正值，zero 零，missing 未读出，invalid 异常，read_error 读取失败）。",
        "只涉及本轮已汇集 MID。未观测到不能判定没有指数，不推断名单外为零，不影响官方终批。"]
    lines.append("合并源范围与公开显示范围不同。范围完整仅指尝试遍历本轮汇集的键，不证明全部读数有效。")
    if "cross_date_or_unknown" in q["reason"]:
        lines.append("跨日或日期不匹配、未知，参考不可比较。")
    if not q['coverage_usable']: lines.append('**本轮范围质检未通过或不可比较。**')
    if not q['outside_snapshot_valid']: lines.append('快照不可比较，快照外与名单外均未知。')
    else:
        lines.append('快照外可见正值观测（待核，不代表新增）')
        for v in visible:
            lines.append(f"- {v.get('name','')} {v['mid']} 指数 {v.get('index')} 排名 {v.get('rank')}")
        if not visible: lines.append('无可展示记录。')
        if not q['outside_known_valid']: lines.append('名单外未知。')
    return '\n\n'.join(lines).replace('None','未知')

def main() -> int:
    sys.path.insert(0,str(ROOT / "project_b"))
    from operational_raw import raw_path, raw_and_project
    OUT_JSON=raw_path("catalog_scan",ROOT)
    OUT_MD=DATA/"catalog_index_scan.md"
    errors=[]
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max", type=int, default=400, help="本轮最多扫描多少首（月度分批）")
    ap.add_argument("--timeout", type=int, default=6000)
    args = ap.parse_args()
    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print("1) 汇总已知 MID（songs_meta + raw L: uid + 快照）")
    catalog: dict[str, str] = {}
    try:
        meta = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8"))["songs"]
        for v in meta.values():
            m = re.sub(r"^L:", "", (v.get("mid") or "").strip())
            if m:
                catalog.setdefault(m, v.get("name") or "")
    except Exception:
        errors.append('songs_meta')
    try:
        sys.path.insert(0, str(ROOT / "project_b"))
        import index_source as IX
        df = IX.load()
        df = df[df["uid"].astype(str).str.startswith("L:")]
        for _, r in df.iterrows():
            m = str(r["uid"])[2:].strip()
            if m:
                catalog.setdefault(m, str(r["song_name"]))
    except Exception as e:
        errors.append('raw')
        print("   raw 读取失败:", str(e)[:60])
    snap=None
    try:
        raw_snap=(DATA / "qq_index_live.json").read_text(encoding="utf-8")
        snap=snapshot(raw_snap)
        if snap is None:
            errors.append("invalid_snapshot")
        for x in json.loads(raw_snap):
            if isinstance(x,dict) and isinstance(x.get("mid"),str) and x["mid"].strip():
                catalog.setdefault(x["mid"], x.get("song") or "")
    except Exception:
        errors.append('snapshot_catalog')
    print(f"   已知 mid {len(catalog)} 个")

    # 保持既有名单比较口径，仅 songs_meta
    known = set()
    try:
        meta = json.loads((DATA / "songs_meta.json").read_text(encoding="utf-8"))["songs"]
        for v in meta.values():
            m = re.sub(r"^L:", "", (v.get("mid") or "").strip())
            if m:
                known.add(m)
    except Exception:
        errors.append('known_meta')

    from playwright.sync_api import sync_playwright
    results = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA_M, viewport={"width": 390, "height": 844}, locale="zh-CN")
        page = ctx.new_page()
        prev = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        if not isinstance(prev.get("rows"), dict):
            raise ValueError("Private catalog scan source requires review")
        last_mid = (prev.get("cursor") or "")
        keys = sorted(catalog)
        if last_mid and last_mid in keys:
            i0 = keys.index(last_mid) + 1
            keys = keys[i0:] + keys[:i0]
        if args.limit:
            keys = keys[: args.limit]
        keys = keys[: args.max]
        items = [(m, catalog[m]) for m in keys]
        print(f"   本轮扫描 {len(items)} 个（游标 {last_mid or '起点'}）")
        for i, (mid, name) in enumerate(items, 1):
            failed=False
            try:
                page.goto(f"{URL}?mid={mid}&type={mid}", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(args.timeout)
                rec = parse_index(page)
            except Exception:
                rec = None
                failed=True
            state=observation((rec or {}).get("index"),failed)
            results[mid]={"name":name,"has_index":state=="positive","observation_state":state,
                      "index":rec["index"] if state in ("positive","zero") else None,
                      "rank":(rec or {}).get("rank"),"checked":datetime.now().strftime("%Y-%m-%d")}
            if i % 20 == 0:
                print(f"   已查 {i}/{len(items)}")
        b.close()

    ref=reference(error="missing_reference")
    official_date = None
    try:
        XLSX_DIR = Path(r"E:\wx\指数数据库\增补数据库2025.2.22-")
        import re as _re
        files = sorted([p for p in XLSX_DIR.glob("*.xlsx") if _re.match(r"^\d{4}\.\d{2}\.\d{2}\.xlsx$", p.name)])
        if files:
            official_date = files[-1].stem.replace(".", "-")
            import pandas as _pd
            _df = _pd.read_excel(files[-1])
            ref=reference(_df.loc[_df["音乐指数"].notna(),"链接"].tolist())
    except Exception as e:
        ref=reference(error=type(e).__name__)
    finished=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    q=quality(ref,results,catalog,official_date,started,finished,errors)
    q["nonstandard_source_keys"]=sum(not re.fullmatch("[A-Za-z0-9]{14}",m) for m in catalog)
    q["outside_known_scope"]="songs_meta"
    hits,outside,new_unknown=classify(results,snap,known,q)
    print("本轮质量",q)
    merged = {}
    if prev is not None and isinstance(prev, dict):
        merged.update(prev.get("rows") or {})
    merged.update(results)
    payload = {
        "generated_at": finished[:16],
        "cursor": (items[-1][0] if items else ""),
        "rows": merged,
        "self_check": q,
        "catalog_size": len(merged),
        "with_index": len(hits),
        "outside_snapshot": outside,
        "outside_known_list": new_unknown,
    }
    raw_and_project("catalog_scan", json.dumps(payload, ensure_ascii=False, indent=1).encode("utf8"), ROOT)
    display = json.loads((DATA / "catalog_index_scan.json").read_text("utf8"))
    visible_outside = display["outside_snapshot"]

    OUT_MD.write_text(report(payload,visible_outside),encoding="utf8")
    print("检查",len(results),"正值",len(hits),"快照外",len(outside) if q['outside_snapshot_valid'] else '未知',
          "名单外",len(new_unknown) if q['outside_known_valid'] else '未知')
    return 0

if __name__=="__main__":
    if Path(__file__).resolve() != ROOT / "project_b" / "scan_catalog_index.py":
        raise SystemExit("Review copy. Run test_r306.py only.")
    raise SystemExit(main())
