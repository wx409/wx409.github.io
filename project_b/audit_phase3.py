# -*- coding: utf-8 -*-
"""第三阶段 3A 残留自动审计：禁止旧声学现行表述、未核占位符、现场复现分类回流公开页。"""
from pathlib import Path
import re, sys
ROOT=Path(__file__).resolve().parent.parent
files=["index.html","works.html","why.html","llms.txt","listen-gesong.html"]
banned={"低音主区待重算":"why旧推论","整体低于男低音参考音 E2":"why旧推论","单曲跨度中位待重算":"why占位","最大跨度待重算":"why占位","音符内稳定性中位 | 7 音分":"llms旧聚合","现场复现":"旧分类","二之二、正式单曲":"works旧表","83 首已测":"works旧表","待重算Hz":"残缺占位","61.5Hz（B1）":"works旧逐曲表","最高稳定音为 F5":"旧极值现行表述"}
bad=[]
for f in files:
 t=(ROOT/f).read_text(encoding="utf-8",errors="ignore") if (ROOT/f).exists() else ""
 for k,why in banned.items():
  if k in t: bad.append(f"{f}: {why} -> {k}")
# llms 不允许出现“待重算”占位（已改为统一指向 v1.0）
if "待重算" in (ROOT/"llms.txt").read_text(encoding="utf-8",errors="ignore"): bad.append("llms.txt: 仍有待重算占位")
# why 66场口径必须成对且含其他2
w=(ROOT/"why.html").read_text(encoding="utf-8",errors="ignore")
if "全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场</b>" in w or "全站 66 场 = 六轮巡演 59 场 + 签唱会 5 场，" in w or "全站 66 场 = 巡演 59 + 签唱会 5。" in w: bad.append("why.html: 66场口径缺其他2场")
# G001链接大小写与未复听声明
g=(ROOT/"listen-gesong.html").read_text(encoding="utf-8",errors="ignore")
if "7XLm" not in g: bad.append("listen-gesong.html: 缺少正确央视链接7XLm")
if "非独立复听结论" not in g: bad.append("listen-gesong.html: 缺非独立复听声明")

# G001-G003 跨页统计一致性（GPT-6.3 2026-12-22 P0-3）
_pub=(ROOT/"data/listen_public.json").read_text(encoding="utf-8")
_gi=(ROOT/"index.html").read_text(encoding="utf-8"); _gl=(ROOT/"listen.html").read_text(encoding="utf-8"); _gg=(ROOT/"listen-gesong.html").read_text(encoding="utf-8")
if "已发布 10 条编辑线索" not in _gi or "listen.html" not in _gi: bad.append("index.html: 三条线索统计/入口不一致")
if "已发布 10 条编辑线索" not in _gl or "listen-g004.html" not in _gl or "listen-g010.html" not in _gl: bad.append("listen.html: 三条线索统计/入口不一致")
if "已发布 10 条编辑线索" not in _gg: bad.append("listen-gesong.html: 详情页统计仍非3条")
if '"published_editorial_guides": 10' not in _pub: bad.append("listen_public.json: 统计非3条")
if "search" in _gl and "playback_verified" not in _pub: bad.append("listen_public.json: 缺 playBack/source 验证分离字段")
# G003 不得预设“轻轻收住”听感
_c3=(ROOT/"listen-come-to-me.html").read_text(encoding="utf-8")
if "轻轻收住" in _c3: bad.append("listen-come-to-me.html: 仍预设轻轻收住听感")
# 搜索链接不能单独通过音源核验
import re as _re
for _f in ("listen-shi-ni.html","listen-come-to-me.html"):
 _t=(ROOT/_f).read_text(encoding="utf-8")
 if "播放已核" in _t or "播放已验证" in _t: bad.append(f"{_f}: 不得把搜索页说成已核播放")


# G004-G010 必须保持 metadata_only，不得标已核全文/摘录
import json as _j
_pd=_j.loads(_pub)
for _it in _pd.get("items",[]):
 if _it.get("id","").startswith(("G004","G005","G006","G007","G008","G009","G010")):
  if _it.get("source_scope")!="metadata_only" or _it.get("fulltext_verified") or _it.get("excerpt_verified") or _it.get("authorization_status") in ("已授权","已获授权"):
   bad.append(f"{_it.get('id')}: 元数据线索越权标注")

print(("FAIL "+str(len(bad))) if bad else "OK 第三阶段3A/G001自动审计通过")
for x in bad: print(" -",x)
sys.exit(1 if bad else 0)
