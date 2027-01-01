"""姓名热词监测，人工核验后方可引用。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(r"D:\wx409.github.io")
STATE = ROOT / "temp" / "trend_watch_state.json"
OUT = ROOT / "data" / "trend_alerts.json"
LOG = ROOT / "temp" / "trend_watch.log"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
WB = Path(r"E:\wx\index_records\wb.txt")
DY = Path(r"E:\wx\index_records\douyin_cookie_raw.txt")


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_json(url, cookie="", referer=""):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer, "Cookie": cookie})
    return json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "replace"))


def parse_rows(j, path, field):
    # Conservative rejection signals only. Success still requires the exact list.
    node = j
    for key in path:
        if not isinstance(node, dict):
            raise ValueError("invalid envelope")
        for flag in ("ok", "success", "is_login", "logged_in"):
            if flag in node and node[flag] not in (1,"1",True):
                raise ValueError("unconfirmed response")
        for flag in ("code","status_code","error_code","errno"):
            if flag in node and str(node[flag]) != "0":
                raise ValueError("unknown code")
        if any(node.get(k) for k in ("error","errors","error_msg","need_login","login_url","captcha")):
            raise ValueError("error response")
        node = node[key]
    if not isinstance(node,list) or any(not isinstance(x,dict) or
            not isinstance(x.get(field),str) or not x[field].strip() for x in node):
        raise ValueError("invalid topic list")
    return node


def fetch_weibo():
    ck = WB.read_text(encoding="utf-8", errors="ignore").strip() if WB.exists() else ""
    j = get_json("https://weibo.com/ajax/side/hotSearch", ck, "https://weibo.com/")
    out = []
    for i, x in enumerate(parse_rows(j, ("data","realtime"), "word")[:50]):
        w = x.get("word") or ""
        if w:
            out.append({"source": "微博", "word": w, "rank": i + 1,
                        "url": "https://s.weibo.com/weibo?q=%s" % __import__("urllib.parse", fromlist=["quote"]).quote(w)})
    return out


def fetch_douyin():
    ck = DY.read_text(encoding="utf-8", errors="ignore").strip() if DY.exists() else ""
    j = get_json("https://www.douyin.com/aweme/v1/web/hot/search/list/", ck, "https://www.douyin.com/")
    out = []
    for x in parse_rows(j, ("data","word_list"), "word")[:50]:
        w = x["word"]
        if "position" in x and not re.fullmatch("[0-9]+",str(x["position"])):
            raise ValueError("invalid position")
        if w:
            out.append({"source": "抖音", "word": w, "rank": int(x.get("position") or 0),
                        "url": "https://www.douyin.com/search/%s" % __import__("urllib.parse", fromlist=["quote"]).quote(w)})
    return out


def fetch_bili():
    j = get_json("https://api.bilibili.com/x/web-interface/search/square?limit=30")
    out = []
    for i, x in enumerate(parse_rows(j, ("data","trending","list"), "keyword")):
        w = x.get("keyword") or ""
        if w:
            out.append({"source": "B站", "word": w, "rank": i + 1,
                        "url": "https://search.bilibili.com/all?keyword=%s" % __import__("urllib.parse", fromlist=["quote"]).quote(w)})
    return out


DRAFTS = Path(r"E:\wx\私有工具\trend_drafts")

import os, uuid, html, hashlib
from urllib.parse import urlsplit

NEWS = ROOT / "data" / "vnext" / "news_archive.json"
CARDS = {'20261018-bjd': (('沉响与长歌',), '135df56ffdb0ca216f594eeae39effa0f875d9d83ac40d3ba5b1a9e8797dafef', '音乐会如何兼顾艺术表达和可看性？'), '20261123-suzhou-rb': (('草原之夜', '苏州'), 'b91fc654bce873f9f3edfeabdd6546df4d9928765d871cbab6c31f1621489b08', '从苏州站看，歌舞剧怎样用音乐讲故事？'), '20260405-jsw': (('草原之夜', '采风'), '1d1d419f1df25967c41edaaa63219f4a1c050e3c83251cf61b79c69a6283e601', '创作团队为什么要走进可克达拉？'), '20261116-cctv-cmg': (('媒体之夜', '李佳薇'), '0f74e392fc0a570072999692f5401e913619398a4c075d7df26e1b5473d7a997', '两位歌者怎样把亚太多地的歌曲串在一起？')}
HOST = {"微博":"s.weibo.com","抖音":"www.douyin.com","B站":"search.bilibili.com"}


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=1)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def evidence():
    try:
        doc = json.loads(NEWS.read_text(encoding="utf-8-sig"))
        if doc["schema"] != "wx.news.archive.v1" or not isinstance(doc["items"], list):
            return {}
        approved = {}
        for key, (_, pin, _) in CARDS.items():
            rows = [r for r in doc["items"] if isinstance(r, dict) and r.get("id")==key]
            if len(rows)!=1 or digest(json.dumps(rows[0], sort_keys=True, ensure_ascii=False)) != pin:
                continue
            x = rows[0]
            by = "·"+x["author"] if x["author"] else ""
            approved[key] = (f"{x['publisher']}{by}（{x['published_date']}，{x['stance']}）"
                             f"{x['summary']} {x['url']}")
        return approved
    except (ValueError, TypeError, KeyError, OSError):
        return {}


def safe_url(src, u):
    if not isinstance(u, str) or re.search(r"""[\s\x00-\x1f\x7f\\<>"']""", u):
        return ""
    try:
        p = urlsplit(u)
        if p.scheme == "https" and p.netloc == HOST.get(src):
            return u
    except ValueError:
        pass
    return ""


def match(topics):
    found = {}
    facts = evidence()
    for t in topics:
        src, w, rank = t["source"], t["word"].strip(), t["rank"]
        if src not in HOST or "王晰" not in w or re.search(r"[\x00-\x1f\x7f]", w):
            continue
        if type(rank) is not int or rank < 0:
            continue
        key = (src, w)
        if key in found and (not rank or 0 < found[key]["rank"] <= rank):
            continue
        linked = [k for k,(terms,_,_) in CARDS.items()
                  if k in facts and all(term in w for term in terms)]
        found[key] = dict(source=src, word=w, rank=rank, url=safe_url(src,t.get("url")),
                          bridges=["+".join(CARDS[k][0]) for k in linked], songs=[],
                          facts=[facts[k] for k in linked])
    return list(found.values())


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex)
    try:
        with tmp.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_drafts(hits):
    # One reusable review card per verified source, independent of volatile rank/title.
    questions = {"+".join(tokens):q for tokens,_,q in CARDS.values()}
    for bridge, fact in sorted({pair for h in hits for pair in zip(h["bridges"],h["facts"],strict=True)}):
        body = (f"# 待人工核对｜{bridge}\n\n{questions[bridge]}\n\n"
                + fact + "\n\n仅供背景核对，热词本身不能证明演出或新事件。\n")
        path = DRAFTS / ("review_" + digest(body) + ".md")
        if not path.exists():
            atomic(path, body)
        elif path.read_text(encoding="utf-8") != body:
            raise ValueError("existing review card differs")


def record(hits):
    import notify
    lines = []
    for h in hits[:5]:
        esc = html.escape
        u = safe_url(h["source"], h["url"])
        link = f'<a href="{esc(u)}">查看热词</a>' if u else ""
        facts = esc("；".join(h["facts"]) or "暂无已核背景")
        lines.append(f"<p>{esc(h['source'])} · {h['rank'] or '排名未知'} "
                     f"{esc(h['word'])}<br>{facts} {link}</p>")
    return notify.record(f"热点雷达：含王晰姓名的词条 {len(hits)} 条，关联待核",
                         "".join(lines), category="热点雷达", source="trend_watch")


def dispatch(dry, now):
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state.get("cooldown_until") and now < datetime.fromisoformat(state["cooldown_until"]):
        print("冷却中")
        return 0
    state.pop("cooldown_until", None)
    topics, errors, quality = [], [], {}
    for name, fn in zip(HOST, (fetch_weibo, fetch_douyin, fetch_bili)):
        try:
            batch = fn()
            if not isinstance(batch, list):
                raise ValueError()
            quality[name] = "rows" if batch else "explicit_empty"
            topics.extend(batch)
        except Exception:
            quality[name] = "failed_or_unknown"
            errors.append(name)
    state["source_quality"] = quality
    state["attempted_at"] = now.isoformat(timespec="seconds")
    state["fail"] = len(errors)
    if errors:
        (print if dry else log)("来源失败 " + "、".join(errors))
    if len(errors) == 3:
        if not dry:
            state["cooldown_until"] = (now + timedelta(minutes=30)).isoformat(" ",timespec="seconds")
            atomic(STATE, dump(state))
            log("三源失败，冷却30分钟，保留上次快照")
        return 0

    last = state.setdefault("last", {})
    before = last.copy()
    hits = []
    stamp = now.isoformat(timespec="seconds")
    matched = match(topics)
    for h in matched:
        key = h["source"] + "|" + h["word"]
        prev = last.get(key) or {}
        rank = h["rank"]
        fresh = not prev or now - datetime.fromisoformat(prev["seen"]) >= timedelta(hours=6)
        better = rank and prev.get("rank") and prev["rank"] - rank >= 5
        if fresh or better or (h["facts"] and not prev.get("backed")):
            if len(hits) < 20:
                hits.append(h)
                last[key] = dict(rank=rank, seen=stamp, backed=bool(h["facts"]))
    if dry:
        print(f"模拟命中 {len(hits)}")
        return 0
    write_drafts(hits)
    state["ran_at"] = stamp
    snapshot = dict(generated_at=now.strftime("%Y-%m-%d %H:%M"), hits=hits,
                    source_quality=quality, partial=bool(errors),
                    scope="observed_lists_only", name_count=len(matched),
                    result="background_for_review" if any(h["facts"] for h in matched)
                           else "no_verified_result")
    atomic(OUT, dump(snapshot))
    atomic(STATE, dump(state))
    if hits:
        try:
            ok = record(hits)
        except Exception:
            ok = False
        if not ok:
            state["last"] = before
            atomic(STATE, dump(state))
            log("通知未确认，恢复去重基准，重试前注意可能重复")
            return 1
    log(f"失败源 {len(errors)}，扫描 {len(topics)}，新增姓名词条 {len(hits)}，有背景 {sum(bool(h['facts']) for h in hits)}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args(argv)
    try:
        return dispatch(args.dry, datetime.now())
    except Exception as exc:
        print("热点雷达失败，核对快照、状态与通知提交位置", type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
