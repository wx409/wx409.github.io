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
print(("FAIL "+str(len(bad))) if bad else "OK 第三阶段3A/G001自动审计通过")
for x in bad: print(" -",x)
sys.exit(1 if bad else 0)
