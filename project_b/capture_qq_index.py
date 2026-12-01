"""capture_qq_index.py —— mitmproxy 插件：抓 QQ 音乐 App 的「音乐指数」接口

用法：
  mitmdump -s capture_qq_index.py -p 8089
输出：
  D:\\wx409.github.io\\temp\\qqapp_capture\\requests.log        每行一条请求
  D:\\wx409.github.io\\temp\\qqapp_capture\\json\\*.json         所有 JSON 响应体
  D:\\wx409.github.io\\temp\\qqapp_capture\\index_hits.jsonl    疑似含指数的响应
"""
import json
import re
import time
from pathlib import Path

from mitmproxy import http

OUT = Path(r"D:\wx409.github.io\temp\qqapp_capture")
(OUT / "json").mkdir(parents=True, exist_ok=True)
LOG = OUT / "requests.log"
HITS = OUT / "index_hits.jsonl"
IDX_RE = re.compile(r'"(current_?index|index[A-Za-z]*|zhishu|jumpIndex)"\s*:', re.I)


def _write(path: Path, text: str):
    with path.open("a", encoding="utf-8") as f:
        f.write(text + "\n")


def request(flow: http.HTTPFlow) -> None:
    try:
        if "musics.fcg" in flow.request.pretty_url or "musicu.fcg" in flow.request.pretty_url:
            body = flow.request.get_text(strict=False) or ""
            with (OUT / "req_bodies.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"url": flow.request.pretty_url[:300], "body": body[:4000]},
                                   ensure_ascii=False) + "\n")
    except Exception:
        pass
    try:
        _write(LOG, f"{time.strftime('%H:%M:%S')} {flow.request.method} {flow.request.pretty_url[:300]}")
    except Exception:
        pass


def response(flow: http.HTTPFlow) -> None:
    try:
        host = flow.request.pretty_host
        if host.endswith("qq.com") and flow.request.path.split("?")[0] in ("/connectiontest", "/cgi-bin/musics.fcg", "/cgi-bin/musicu.fcg"):
            _write(OUT / "resp.log", f"{time.strftime('%H:%M:%S')} {flow.response.status_code} "
                                    f"{len(flow.response.content or b'')}B {flow.request.pretty_url[:160]}")
    except Exception:
        pass
    try:
        ct = flow.response.headers.get("content-type", "")
        body = flow.response.get_text(strict=False) or ""
        if "json" not in ct.lower() and not body.strip().startswith(("{", "[")):
            return
        if len(body) > 2_000_000:
            return
        name = re.sub(r"[^A-Za-z0-9]+", "_", flow.request.pretty_url.split("//")[-1])[:80]
        fn = OUT / "json" / f"{int(time.time()*1000)}_{name}.json"
        fn.write_text(body, encoding="utf-8")
        if IDX_RE.search(body):
            rec = {"url": flow.request.pretty_url[:300], "file": fn.name, "len": len(body),
                   "snippet": body[:500]}
            _write(HITS, json.dumps(rec, ensure_ascii=False))
    except Exception:
        pass
