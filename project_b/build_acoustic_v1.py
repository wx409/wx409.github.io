# -*- coding: utf-8 -*-
"""从唯一权威源 data/acoustic_usable_v1.json 生成声学数据可用版 v1.0（严格限用版）公开页。"""
from pathlib import Path
import json, html
ROOT = Path(__file__).resolve().parent.parent
d = json.loads((ROOT / "data" / "acoustic_usable_v1.json").read_text(encoding="utf-8"))
e = html.escape
parts = []
for c in d["allowed_claims"]:
    parts.append(f'<article class="claim"><span class="grade">{e(c.get("grade",""))}</span><h2>{e(c["song"])} · {e(c["note"])}</h2><p>{e(c["safe_text"])}</p></article>')
retract = "".join(f'<tr><td>{e(x["item"])}</td><td>{e(x["status"])}</td><td>{e(x["reason"])}</td></tr>' for x in d["retracted_or_frozen"])
pending = "".join(f'<li>{e(x["song"])} · {x["hz"]}Hz · {e(x["status"])}（{e(x["reason"])}）</li>' for x in d.get("pending_candidates", []))
forbidden = "".join(f'<li>“{e(x)}”</li>' for x in d.get("forbidden_phrases", []))
page = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>王晰声学数据可用版 v1.0（严格限用版）</title><meta name="description" content="王晰声学数据可用版 v1.0（严格限用版）：仅收录两项短时音高候选事件及证据边界，不构成完整音域测定。"><style>body{{font-family:system-ui,"Microsoft YaHei",sans-serif;max-width:920px;margin:0 auto;padding:24px;line-height:1.8;color:#1f2937;background:#fafafa}}h1{{font-size:28px}}h2{{font-size:19px;margin:8px 0}}.sub{{color:#6b7280}}.claim{{background:#fff;border:1px solid #e5e7eb;border-left:4px solid #9a6b00;padding:14px 18px;margin:14px 0;border-radius:6px}}.grade{{font-weight:700;color:#9a6b00}}table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{border:1px solid #e5e7eb;padding:6px 8px;text-align:left;vertical-align:top}}code{{background:#eef2f7;padding:1px 5px;border-radius:3px}}.note{{background:#fff8e6;border:1px solid #e6cf98;padding:10px 14px;border-radius:6px}}</style></head><body>
<p><a href="/index.html">← 返回王晰数字档案</a></p>
<h1>王晰声学数据可用版 v1.0 <small>严格限用版</small></h1>
<p class="sub">2026 年 12 月 20 日复核 · 有限范围可用 · 状态：{e(d["status"])}</p>
<p class="note">{e(d["positioning"])}{e(d["citation_qualifiers"]["scope"])}{e(d["citation_qualifiers"]["certification"])}</p>
<h2>一、当前允许引用的两项候选记录</h2>
{''.join(parts)}
<h2>二、已撤回、被取代或冻结的历史数据</h2>
<table><thead><tr><th>历史数据</th><th>v1.0 处理</th><th>原因</th></tr></thead><tbody>{retract}</tbody></table>
<h2>三、待核候选（不进入已确认音域统计）</h2><ul>{pending}</ul>
<h2>四、方法边界与已知局限</h2><ul><li>检测：torchcrepe（model=full, decoder=viterbi）；低音 fmin=45/fmax=400，高音 fmax=1100；人声分离音轨。</li><li>periodicity 是模型输出，不等同于基频正确概率；分离音轨可能有源分离伪影。</li><li>检出频率不等于确认属于演唱者；触达候选不等于稳定音；QQ 无损与 MV 重复检出不必然等于两次独立演唱。</li><li>本版本不提供完整音域、最低/最高稳定音或现场音域极值，不发布全曲库聚合指标。</li><li>已知局限：尚未完成逐音符谐波结构与声源归属复核，因此本版本仅作有限范围内的个案候选记录，不构成专业机构认证。</li></ul>
<h2>五、禁止使用于正式小传/社媒的表述</h2><ul>{forbidden}</ul>
<h2>六、发布门槛</h2><p>{e(d["release_gate"])}</p>
<p class="sub">本页仅从 <code>data/acoustic_usable_v1.json</code> 生成。旧版本表格仅作内部历史记录，不代表现行确认结论。</p>
</body></html>'''
(ROOT / "acoustic-v1.html").write_text(page, encoding="utf-8")
print("wrote acoustic-v1.html", len(page))
