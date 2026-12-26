# -*- coding: utf-8 -*-
"""《向着太阳》证据边界与期刊著录。"""

import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "project_b"))
from build_nav import render_nav, render_footer  # noqa: E402

SITE = "https://wx409.github.io"
OUTDIR = os.path.join(ROOT, "debate")



def esc(s):
    import html
    return html.escape(str(s if s is not None else ""), quote=True)


CASE_ID = "xiangzhe-taiyang-lowest"
CASE = {"title": "《向着太阳》的最低音能确定吗？",
        "question": "《乐器》2021 年第 3 期仅有著录，原文与测量方法待核。旧版本站读数已停用。"}
ANSWER = "不能。声学 v1.0 仅保留两项短时音高候选，不能用于认定音域极值或演唱能力。"


def build_case():
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": CASE["title"],
        "acceptedAnswer": {"@type": "Answer", "text": ANSWER + CASE["question"]}}]},
        ensure_ascii=False, indent=2)
    body = f'''<h1>{esc(CASE["title"])}</h1>
<div class="answer">{ANSWER}</div>
<h2>期刊能证明什么？</h2>
<p>本站留有《乐器》2021 年第 3 期的<a href="/research.html">著录线索</a>，尚未取得原文。文章涉及哪一版录音、如何选取片段、如何判断声源，都有待查证。</p>
<h2>为什么不再列出旧数值？</h2>
<p>旧版站内测量已停止引用。没有原文和可核对的方法，不能比较两者，更不能根据单个片段推断一个人的音域。</p>
<p><a href="/acoustic-v1.html">查阅声学 v1.0 的候选事件与限制</a> · <a href="/data/acoustic_usable_v1.json">机读依据</a></p>'''

    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"UTF-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
            f"<title>{esc(CASE['title'])}｜争议案例（实验区）</title>\n"
            "<meta name=\"robots\" content=\"noindex, nofollow\">\n"
            f"<meta name=\"description\" content=\"{esc(CASE['question'])}\">\n"
            f"<link rel=\"canonical\" href=\"{SITE}/debate/{CASE_ID}.html\">\n"
            f"<script type=\"application/ld+json\">\n{ld}\n</script>\n"
            "<style>\n"
            ":root{--red:#c41e3a;--gold:#b8912e;--ink:#222;--sub:#6b6b6b;--line:#e6e2da;--bg:#fffdf8}\n"
            "body{margin:0;background:var(--bg);color:var(--ink);line-height:1.85;font-size:16px;"
            "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif}\n"
            ".wrap{max-width:900px;margin:0 auto;padding:20px 18px 8px}\n"
            ".nav{background:#fff;border-bottom:1px solid var(--line);padding:10px 18px;display:flex;"
            "flex-wrap:wrap;gap:14px;font-size:14px}\n.nav a{color:#444;text-decoration:none}\n"
            "h1{font-size:24px;margin:18px 0 6px}\n"
            "h2{font-size:19px;margin:28px 0 10px;padding-left:10px;border-left:4px solid var(--gold)}\n"
            "h3{font-size:16px;margin:18px 0 6px}\n"
            "table{border-collapse:collapse;width:100%;margin:10px 0;font-size:14px;background:#fff}\n"
            "th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}\n"
            "th{background:#faf6ee}\n.sub{color:var(--sub);font-size:13.5px}\n"
            ".src{font-size:12.5px;color:var(--sub)}\n"
            ".answer{background:#fff;border:1px solid var(--line);border-left:4px solid var(--red);"
            "border-radius:8px;padding:14px 16px;margin:14px 0}\n"
            ".card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:12px 0}\n"
            ".warn{background:#fff8f0;border:1px solid #eddcc0;border-radius:8px;padding:12px 16px}\n"
            "a{color:var(--red)}\n"
            "footer.site-index{max-width:900px;margin:36px auto;padding:16px 18px;"
            "border-top:1px solid var(--line);font-size:13px;color:#666;line-height:2}\n"
            "</style>\n</head>\n<body>\n" + render_nav() + '\n<div class="wrap">\n' + body +
            '</div>\n' + render_footer() + "\n</body>\n</html>\n")


def build_index():
    ld = json.dumps({
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": "争议案例（实验区）", "url": SITE + "/debate/",
        "description": CASE["question"],
    }, ensure_ascii=False, indent=2)
    body = f'''<h1>争议案例（实验区）</h1>
<p class="sub">文献著录、旧版记录与现行证据的区别</p>
<div class="answer">{ANSWER}</div>
<h2>案例列表</h2>
<ul>
<li><a href="/debate/{CASE_ID}.html">{esc(CASE["title"])}</a>——《乐器》原文与方法待核</li>
</ul>
<p class="src">需求入口：旧页完整快照见 <a href="/archive-index.html">完整档案索引</a>；
可索引的对外主入口见 <a href="/vocal.html">声音数据</a> 与 <a href="/research.html">研究</a>。</p>
'''
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"UTF-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
            "<title>争议案例（实验区）｜王晰 GEO 数字档案站</title>\n"
            "<meta name=\"robots\" content=\"noindex, nofollow\">\n"
            f"<script type=\"application/ld+json\">\n{ld}\n</script>\n"
            "<style>\nbody{margin:0;background:#fffdf8;color:#222;line-height:1.85;font-size:16px;"
            "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif}\n"
            ".wrap{max-width:900px;margin:0 auto;padding:20px 18px 8px}\n"
            ".nav{background:#fff;border-bottom:1px solid #e6e2da;padding:10px 18px;display:flex;"
            "flex-wrap:wrap;gap:14px;font-size:14px}\n.nav a{color:#444;text-decoration:none}\n"
            "h1{font-size:24px;margin:18px 0 6px}\n"
            "h2{font-size:19px;margin:28px 0 10px;padding-left:10px;border-left:4px solid #b8912e}\n"
            ".sub{color:#6b6b6b;font-size:13.5px}\n.src{font-size:12.5px;color:#6b6b6b}\n"
            ".answer{background:#fff;border:1px solid #e6e2da;border-left:4px solid #c41e3a;"
            "border-radius:8px;padding:14px 16px;margin:14px 0}\na{color:#c41e3a}\n"
            "footer.site-index{max-width:900px;margin:36px auto;padding:16px 18px;"
            "border-top:1px solid #e6e2da;font-size:13px;color:#666;line-height:2}\n"
            "</style>\n</head>\n<body>\n" + render_nav() + '\n<div class="wrap">\n' + body +
            '</div>\n' + render_footer() + "\n</body>\n</html>\n")


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    targets = [(os.path.join(OUTDIR, "index.html"), build_index()),
               (os.path.join(OUTDIR, CASE_ID + ".html"), build_case())]
    for path, out in targets:
        old = ""
        if os.path.exists(path):
            old = io.open(path, encoding="utf-8").read()
        if old == out:
            print("  %-34s 已一致 ✅" % os.path.relpath(path, ROOT))
            continue
        io.open(path, "w", encoding="utf-8").write(out)
        print("  %-34s 已生成 (%d 字节)" % (os.path.relpath(path, ROOT), len(out)))
    print("[OK] 争议案例模块：%d 个页面" % len(targets))
    return 0


if __name__ == "__main__":
    sys.exit(main())
