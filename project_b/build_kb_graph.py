# -*- coding: utf-8 -*-
"""王晰知识库构建器：统一 实体/事实/关系 三层数据（第一性原理，幂等可复用）

输入（只读，均来自站点数据层）：
  data/timeline.json  data/setlists.json  data/cities.json  data/albums.json
  data/songs_meta.json  entity_index.json  data/live_repos.json  data/quotes.json
  data/tour/*.json  tavern/tavern_transcripts.json
输出：
  data/kb/entities.json / facts.json / relations.json / kb_digest.md / manifest.json
用法：
  python project_b/build_kb_graph.py           # 全量重建（幂等）+ 问答库扩充
  python project_b/build_kb_graph.py --no-qa   # 跳过 qa_bank 扩充
  python project_b/build_kb_graph.py --force   # 允许写入「比现有更少」的结果（危险）
设计：docs/知识库设计_第一性原理.md

守卫（2026-12-13）：写入前比较现有 entities/facts/relations 与拟写入值；
任一拟写入值小于现有值且未加 --force，拒绝写入并退出码 1。
"""
import argparse, io, json, re, sys
from datetime import datetime
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from song_names import canon  # noqa: E402
from kb_setlist_owned_relations import reconcile as reconcile_setlist_owned, context as setlist_context

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "kb"
CITY_PY = {"重庆": "chongqing", "北京": "beijing", "上海": "shanghai", "广州": "guangzhou",
           "深圳": "shenzhen", "南京": "nanjing", "杭州": "hangzhou", "武汉": "wuhan",
           "长沙": "changsha", "成都": "chengdu", "南昌": "nanchang", "三亚": "sanya",
           "郑州": "zhengzhou", "昆明": "kunming", "南宁": "nanning", "延边": "yanbian",
           "澳门": "macao", "苏州": "suzhou", "乌鲁木齐": "wulumuqi", "伊宁": "yining",
           "舟山": "zhoushan", "庐山": "lushan", "莫斯科": "moscow", "河南": "henan"}
ALIASES = {"person:wangxi": ["王晰Elvis", "低音炮", "Low C", "晰哥", "王晰老师", "王晰"],
           "person:studio": ["晰息相关Elvis", "王晰工作室"]}

# 来源登记表（2026-09-13 第八阶段）：facts.json 每条事实的 source 字段在此登记
# 对应的公开 URL 与来源类型，使单条事实可被外部读者/爬虫直接追溯。
SITE = "https://wx409.github.io"
SOURCE_REGISTRY = {
    "timeline.json": (SITE + "/history.html", "站内数据·生涯时间轴"),
    "songs_meta.json": (SITE + "/works.html", "站内数据·作品元数据"),
    "live_repos.json": (SITE + "/live.html", "站内数据·现场repo"),
    "albums.json": (SITE + "/data/albums.json", "站内数据·专辑发行核验"),
    "quotes.json": (SITE + "/history.html", "站内数据·语录档案"),
    "analyze_audience_comments": (SITE + "/live-reviews.html", "站内数据·观众评论分析"),
}


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return fb


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[写] %s" % name)


def show_id(date, city):
    return "show:%s-%s" % (date, CITY_PY.get(city, city))


class KB:
    def __init__(self):
        self.entities, self.facts, self.relations = {}, [], []
        self.fact_n = 0
        self.stable_fact_ids = set()

    def ent(self, eid, etype, name, attrs=None):
        if eid not in self.entities:
            self.entities[eid] = {"type": etype, "name": name,
                                  "aliases": ALIASES.get(eid, []), "attrs": attrs or {}}
        return eid

    def fact(self, subject, prop, value, valid_from="", valid_to="", source="", conf=0.7, batch="", fid=None):
        # 2026-09-13 瘦身 2.0 第八阶段：每条原子事实补 source_url + source_type，
        # 使 facts.json 单条即可追溯（此前只有 source 文件名，外部读者无法定位）。
        # 2026-10-13：新增 batch —— 批次/样本量标注（口径冲突时唯一能分清"哪份是真的"的字段）。
        s_url, s_type = SOURCE_REGISTRY.get(source, ("", "站内数据"))
        if fid:
            self.stable_fact_ids.add(fid)
            m = re.match(r"^f(\d+)$", str(fid))
            if m:
                self.fact_n = max(self.fact_n, int(m.group(1)))
            else:
                self.fact_n += 1
            rec_id = fid
        else:
            self.fact_n += 1
            rec_id = "f%04d" % self.fact_n
        self.facts.append({"id": rec_id, "subject": subject, "property": prop,
                           "value": value, "valid_from": valid_from, "valid_to": valid_to,
                           "source": source, "batch": batch, "source_url": s_url, "source_type": s_type,
                           "confidence": round(conf, 2)})

    def rel(self, src, rtype, tgt, context="", ref=""):
        self.relations.append({"source": src, "type": rtype, "target": tgt,
                               "context": context, "source_ref": ref})


class KBMergeError(RuntimeError):
    pass


def _fact_sem_key(f):
    return (str(f.get("subject", "")), str(f.get("property", "")), str(f.get("value", "")),
            str(f.get("valid_from", "")), str(f.get("valid_to", "")), str(f.get("source", "")),
            str(f.get("batch", "")))


def _rel_key(r):
    return (str(r.get("source", "")), str(r.get("type", "")), str(r.get("target", "")),
            str(r.get("context", "")), str(r.get("source_ref", "")))


def _protect_manifest():
    p = DATA / "career_errata_batch2_kb_protect.json"
    return load(p, {}) or {}


def merge_with_existing(existing_doc, existing_facts, existing_rels, fresh_kb, protect=None, reconcile_source=False):
    """受控增量合并：fresh base 只更新/补充，绝不删除既有实体/事实/关系或墓碑。

    - 保护名单（CAREER 已核实体/事实/墓碑及其稳定 ID）由 fresh base 跳过，原样保留。
    - 未保护记录：按稳定 ID（timeline 显式 kb_*）、语义键匹配更新；匹配不到才新增。
    - 合并后执行不变量校验：旧 ID/关系键/墓碑全部仍在，否则抛 KBMergeError（fail-closed）。
    """
    import copy
    protect = _protect_manifest() if protect is None else protect
    canon_path = DATA / "career_errata_batch2_kb_canonical.json"
    canon_doc = load(canon_path, {}) or {}
    canon_e = canon_doc.get("entities") or {}
    canon_f = canon_doc.get("facts") or {}
    protected_e = set(protect.get("protected_entity_ids") or [])
    protected_f = set(protect.get("protected_fact_ids") or [])
    tomb_e = set(protect.get("tombstone_entity_ids") or [])
    tomb_f = set(protect.get("tombstone_fact_ids") or [])
    exist_e = (existing_doc or {}).get("entities") or {}
    if not isinstance(exist_e, dict) or not isinstance(existing_facts, list) or not isinstance(existing_rels, list):
        raise KBMergeError("existing KB layers malformed")
    # 受控迁移（仅用于生产基线尚未执行 CAREER-002 的首次重放）：
    # 只有当既有 ID 仍是 manifest 明确登记的原始重复活动行（类型/名称/属性/值逐项相等）时，
    # 才允许将其原地改为墓碑（ID 不变、旧关系保留）。任何缺失/已被改写/其他类型一律 fail-closed。
    mig_e = protect.get("tombstone_entity_migrations") or {}
    mig_f = protect.get("tombstone_fact_migrations") or {}
    migrate_e, migrate_f = set(), set()
    for eid in sorted(tomb_e):
        rec = exist_e.get(eid)
        if isinstance(rec, dict) and rec.get("type") == "merged_duplicate":
            continue
        tmpl = mig_e.get(eid)
        if not tmpl or not isinstance(rec, dict) or rec.get("type") != tmpl.get("original_type") or rec.get("name") != tmpl.get("original_name"):
            raise KBMergeError(f"protected tombstone entity missing/altered: {eid}")
        migrate_e.add(eid)
    # 墓碑必须已在既有 KB 中（若已丢，拒绝用 fresh base 假装修复）。
    exist_f_by_id = {f.get("id"): f for f in existing_facts if isinstance(f, dict) and f.get("id")}
    for fid in sorted(tomb_f):
        rec = exist_f_by_id.get(fid)
        if isinstance(rec, dict) and rec.get("property") == "merged_duplicate":
            continue
        tmpl = mig_f.get(fid)
        if (not tmpl or not isinstance(rec, dict) or rec.get("subject") != "person:wangxi"
                or rec.get("property") != tmpl.get("original_property") or rec.get("value") != tmpl.get("original_value")):
            raise KBMergeError(f"protected tombstone fact missing/altered: {fid}")
        migrate_f.add(fid)
    for eid in sorted(protected_e - tomb_e):
        if eid not in exist_e:
            raise KBMergeError(f"protected entity missing from existing KB: {eid}")
    for fid in sorted(protected_f - tomb_f):
        if fid not in exist_f_by_id:
            raise KBMergeError(f"protected fact missing from existing KB: {fid}")

    # ---------- entities ----------
    merged_e = copy.deepcopy(exist_e)
    for eid, frec in fresh_kb.entities.items():
        frec = copy.deepcopy(frec)
        if eid in merged_e:
            ex = merged_e[eid]
            if eid in tomb_e or (isinstance(ex, dict) and ex.get("src") == "voice_corpus.json"):
                continue
            if eid in protected_e:
                # CAREER 受保护实体：fresh canonical（已由 timeline overrides 规范）覆盖已核文案/日期，
                # 同时保留既有额外 attrs/顶层扩展字段，不丢任何历史元数据。
                attrs = dict(ex.get("attrs") or {})
                attrs.update(frec.get("attrs") or {})
            else:
                attrs = dict(frec.get("attrs") or {})
                attrs.update(ex.get("attrs") or {})          # 既有已核属性优先，fresh 只补新键
            aliases = list(dict.fromkeys((ex.get("aliases") or []) + (frec.get("aliases") or [])))
            extra = {k: v for k, v in ex.items() if k not in ("type", "name", "aliases", "attrs")}
            new = dict(frec)
            new.update(extra)
            new["type"] = frec.get("type", ex.get("type"))
            new["name"] = frec.get("name", ex.get("name"))
            new["aliases"] = aliases
            new["attrs"] = attrs
            merged_e[eid] = new
        else:
            # fresh 独有记录：若不是既有 voice 记录，则作为新事实加入（不覆盖、不删除任何旧记录）。
            merged_e[eid] = frec
    # 保护名单内非墓碑实体：以显式已核 canonical overlay 为准（fresh 只提供基础结构），
    # 同时合并既有额外 attrs/顶层扩展字段；overlay 缺失时 fail-closed。
    for eid in sorted(protected_e - tomb_e):
        if eid not in canon_e or not isinstance(canon_e[eid], dict):
            raise KBMergeError(f"protected canonical entity overlay missing: {eid}")
        ex = exist_e.get(eid)
        if not isinstance(ex, dict):
            raise KBMergeError(f"protected entity missing from existing KB: {eid}")
        rec = copy.deepcopy(canon_e[eid])
        attrs = dict(ex.get("attrs") or {}); attrs.update(rec.get("attrs") or {})
        merged_e[eid] = dict(rec)
        merged_e[eid]["attrs"] = attrs
    for eid in sorted(migrate_e):
        tmpl = mig_e[eid]
        ex = exist_e[eid]
        merged_e[eid] = {
            "type": "merged_duplicate",
            "name": "原始重复记录已并入 %s（%s）" % (tmpl["merged_into"], tmpl["label"]),
            "aliases": [],
            "attrs": {"date": (ex.get("attrs") or {}).get("date") or tmpl.get("date", ""),
                      "merged_into": tmpl["merged_into"], "original_name": tmpl["original_name"],
                      "original_type": tmpl["original_type"], "status": "duplicate_merged"},
        }

    # ---------- facts ----------
    merged_f = copy.deepcopy(existing_facts)
    by_id = {f.get("id"): i for i, f in enumerate(merged_f) if isinstance(f, dict) and f.get("id")}
    sem_idx = {}
    for i, f in enumerate(merged_f):
        if isinstance(f, dict):
            sem_idx.setdefault(_fact_sem_key(f), []).append(i)
    matched = set()
    next_num = 1
    for k in by_id:
        m = re.match(r"^f(\d+)$", str(k))
        if m:
            next_num = max(next_num, int(m.group(1)) + 1)
    existing_ids = set(by_id)
    for frec in fresh_kb.facts:
        fid = frec.get("id")
        idx = None
        # 1) explicit stable ID (timeline kb_fact_id only; auto-numbered fresh IDs are NOT identities)
        if fid and fid in getattr(fresh_kb, "stable_fact_ids", set()) and fid in by_id and by_id[fid] not in matched:
            idx = by_id[fid]
        # 2) semantic match (protects comments/other records even if source inputs absent in isolated tree)
        if idx is None:
            for cand in sem_idx.get(_fact_sem_key(frec), []):
                if cand not in matched:
                    idx = cand
                    break
        if idx is not None:
            matched.add(idx)
            ex = merged_f[idx]
            if ex.get("id") in tomb_f:
                continue
            new = copy.deepcopy(frec)
            new["id"] = ex["id"]                   # keep existing stable ID
            for k in ("source_url", "source_type", "batch"):
                if not new.get(k) and ex.get(k):
                    new[k] = ex[k]
            merged_f[idx] = new
            continue
        # genuinely new fact
        new = copy.deepcopy(frec)
        if fid and fid in getattr(fresh_kb, "stable_fact_ids", set()) and fid not in existing_ids:
            new["id"] = fid
        else:
            while ("f%04d" % next_num) in existing_ids:
                next_num += 1
            new["id"] = "f%04d" % next_num
            next_num += 1
        existing_ids.add(new["id"])
        merged_f.append(new)
        matched.add(len(merged_f) - 1)
    for fid in sorted(migrate_f):
        tmpl = mig_f[fid]
        rec = by_id[fid]
        old = merged_f[rec]
        merged_f[rec] = {
            "id": fid, "subject": "person:wangxi", "property": "merged_duplicate",
            "value": "原始重复记录已并入 %s（%s，%s；不作为独立事实引用）" % (tmpl["merged_into_fact"], tmpl["merged_into_event"], tmpl["label"]),
            "valid_from": old.get("valid_from", tmpl.get("date", "")), "valid_to": old.get("valid_to", ""),
            "source": old.get("source", "timeline.json"), "batch": old.get("batch", ""),
            "source_url": old.get("source_url", ""), "source_type": old.get("source_type", ""), "confidence": 0.0,
        }
    for fid in sorted(protected_f - tomb_f):
        if fid not in canon_f or not isinstance(canon_f[fid], dict):
            raise KBMergeError(f"protected canonical fact overlay missing: {fid}")
        rec = by_id.get(fid)
        if rec is None:
            raise KBMergeError(f"protected fact missing from existing KB: {fid}")
        merged_f[rec] = copy.deepcopy(canon_f[fid])

    # ---------- relations ----------
    # Explicit reviewed source-owned withdrawals only; preserve all alternate provenance.
    if reconcile_source:
        existing_rels = reconcile_setlist_owned(existing_rels, fresh_kb.relations)
    merged_r = copy.deepcopy(existing_rels)
    seen_r = {_rel_key(r) for r in merged_r if isinstance(r, dict)}
    for r in fresh_kb.relations:
        k = _rel_key(r)
        if k not in seen_r:
            merged_r.append(copy.deepcopy(r))
            seen_r.add(k)
    for eid in sorted(migrate_e):
        tmpl = mig_e[eid]
        rr = {"source": eid, "type": "merged_into", "target": tmpl["merged_into"],
              "context": "原始重复记录保留；不作为独立场次", "source_ref": "timeline.json"}
        if _rel_key(rr) not in seen_r:
            merged_r.append(rr)
            seen_r.add(_rel_key(rr))

    # ---------- preservation invariants (fail-closed) ----------
    missing_e = [k for k in exist_e if k not in merged_e]
    missing_f = [k for k in exist_f_by_id if k not in {f.get("id") for f in merged_f}]
    old_r_keys = {_rel_key(r) for r in existing_rels if isinstance(r, dict)}
    missing_r = [k for k in old_r_keys if k not in seen_r]
    if missing_e or missing_f or missing_r:
        raise KBMergeError("merge would lose existing records: entities=%d facts=%d relations=%d"
                           % (len(missing_e), len(missing_f), len(missing_r)))
    for eid in tomb_e:
        if merged_e.get(eid, {}).get("type") != "merged_duplicate":
            raise KBMergeError("tombstone entity lost: %s" % eid)
    fm = {f.get("id"): f for f in merged_f if isinstance(f, dict)}
    for fid in tomb_f:
        if fm.get(fid, {}).get("property") != "merged_duplicate":
            raise KBMergeError("tombstone fact lost: %s" % fid)
    for rk in protect.get("protected_relation_keys") or []:
        if not any(isinstance(r, dict) and (r.get("source"), r.get("type"), r.get("target")) == tuple(rk)[:3]
                   for r in merged_r):
            raise KBMergeError("protected relation lost: %s" % (rk,))
    new_kb = KB()
    new_kb.entities, new_kb.facts, new_kb.relations = merged_e, merged_f, merged_r
    return new_kb


def build(force: bool = False):
    # 不替换/关闭 sys.stdout 包装器（同进程多次 build 会触发 I/O operation on closed file）。
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    OUT.mkdir(parents=True, exist_ok=True)
    kb = KB()

    # ---- 王晰本体 ----
    kb.ent("person:wangxi", "person", "王晰")
    kb.ent("person:studio", "person", "王晰Elvis-晰息相关")
    kb.fact("person:wangxi", "birth", "1985-04-09 出生于辽宁省营口市", "1985-04-09", "", "timeline.json", 0.95)

    # ---- 0) qa_factoids.json：由「问答短答」迁入的结构化事实（2026-09-14）----
    # 迁移理由：常识性短答（出生地/奖项/何时加入某团/专辑有哪些）不需要问答形式，
    # AI 直接取结构化事实更可靠。注入后，expand_qa 会把这些问句从自动生成集中移除。
    factoid_qs = []
    for fo in (load(DATA / "qa_factoids.json", {}) or {}).get("factoids", []):
        kb.facts.append({
            "id": "f%04d" % (kb.fact_n + 1), "subject": fo["subject"], "property": fo["property"],
            "value": fo["value"], "valid_from": fo.get("valid_from", ""),
            "valid_to": fo.get("valid_to", ""), "source": fo.get("source_file", ""),
            "source_url": fo.get("source_url", ""), "source_type": fo.get("source_type", ""),
            "confidence": fo.get("confidence", 0.9),
        })
        kb.fact_n += 1
        if fo.get("replaces_question"):
            factoid_qs.append(fo["replaces_question"])
    if factoid_qs:
        print("[facts] 由问答迁入结构化事实 %d 条" % len(factoid_qs))

    # ---- 1) timeline.json → 生涯事实 + event 实体 ----
    tl = load(DATA / "timeline.json", [])
    # CAREER-001..005 持久覆盖：即使 raw timeline 含旧重复行/旧表述，也在内存中规范为已核年表（不改 timeline 文件）。
    try:
        from career_errata_persistence import apply_timeline_overrides
        tl = apply_timeline_overrides(tl, ROOT)
    except Exception as _e:
        print("[FAIL-CLOSED] timeline 规范失败: %s" % _e)
        raise SystemExit(2)
    for i, e in enumerate(tl):
        # 稳定 ID：timeline 显式携带 kb_event_id / kb_fact_id（去重合并后不得按 enumerate 重排）。
        eid = e.get("kb_event_id") or ("event:t%03d" % i)
        kb.ent(eid, "event", e.get("title", ""), {"date": e.get("date"), "type": e.get("type")})
        conf = 0.95 if e.get("source") in ("公开资料", "官方") or e.get("stage") else 0.8
        kb.fact("person:wangxi", "career_%s" % e.get("type", "event"), e.get("title", ""),
                e.get("date", ""), "", "timeline.json", conf, fid=e.get("kb_fact_id"))
        if e.get("reviewed_extension") is True:
            # Preserve all subsequent numeric fact IDs; the extension fact ID is explicitly named.
            kb.facts[-1].update(source_url=e["source_url"], source_type="本人回忆及公开媒体证据", evidence_links=e["evidence_links"], evidence_note=e.get("note", ""))
            kb.fact_n -= 1
        kb.rel("person:wangxi", "has_event", eid, e.get("type", ""), "timeline.json")
        # The separately sourced 2014 award keeps a stable fact ID (do not shift existing facts).
        if e.get("title") == "获第十届全军文艺汇演声乐表演个人一等奖" and e.get("date") == "2014":
            kb.facts[-1].update(id="honor:junwenhui_10", source_url="https://www.dfyanyi.com/dfyyjt/ejyy/202608/6da4f91ae64145ceb1b81735ba7b741e.shtml", source_type="公开机构履历及项目资料", confidence=0.95)
            kb.fact_n -= 1

    # ---- 2) setlists.json → show 实体 + song→show 关系 ----
    sl = load(DATA / "setlists.json", {}) .get("setlists", {})
    for date, s in sl.items():
        city = s.get("city") or s.get("scene", "")
        sid = show_id(date, city)
        kb.ent(sid, "show", "%s %s %s" % (date, city, s.get("theme", "")),
               {"venue": s.get("venue"), "tour": s.get("tour"), "theme": s.get("theme")})
        if s.get("venue"):
            kb.ent("venue:%s" % s["venue"], "venue", s["venue"])
            kb.rel(sid, "held_at", "venue:%s" % s["venue"], date, "setlists.json")
        if city:
            kb.ent("city:%s" % city, "city", city)
            kb.rel(sid, "in_city", "city:%s" % city, date, "setlists.json")
        if s.get("tour"):
            kb.ent("tour:%s" % s["tour"], "tour", s["tour"])
            kb.rel(sid, "part_of", "tour:%s" % s["tour"], s.get("theme", ""), "setlists.json")
        for song in s.get("songs", []):
            t = song.get("title", "")
            if not t:
                continue
            kb.ent("song:%s" % canon(t), "song", t)
            if "2024-09-16" in sid and t=="月亮代表我的心" and "中场铁铁大合唱" in str(song.get("note")):
                kb.rel("song:%s" % canon(t), "audience_chorus", sid, "中场观众合唱", "setlists.json")
                continue
            owned = {"source": "song:%s" % canon(t), "type": "performed_in", "target": sid, "source_ref": "setlists.json"}
            kb.rel(owned["source"], owned["type"], sid, setlist_context(owned, song.get("order", "?")), owned["source_ref"])

    # ---- 3) cities.json → 22城 show 事实（补 tour_num/live_url） ----
    cs = load(DATA / "cities.json", {}).get("cities", {})
    for city, c in cs.items():
        kb.ent("city:%s" % city, "city", city, {"coord": c.get("coord")})
        for sh in c.get("shows", []):
            sid = show_id(sh.get("date", ""), city)
            kb.ent(sid, "show", "%s %s %s" % (sh.get("date"), city, sh.get("theme", "")),
                   {"venue": sh.get("venue"), "tour": sh.get("tour"), "tour_num": sh.get("tour_num"),
                    "theme": sh.get("theme"), "cancelled": sh.get("cancelled")})
            if sh.get("venue"):
                kb.ent("venue:%s" % sh["venue"], "venue", sh["venue"])
                kb.rel(sid, "held_at", "venue:%s" % sh["venue"], sh.get("date"), "cities.json")
            if sh.get("tour"):
                kb.ent("tour:%s" % sh["tour"], "tour", sh["tour"])
                kb.rel(sid, "part_of", "tour:%s" % sh["tour"], sh.get("theme", ""), "cities.json")
            if sh.get("cancelled"):
                kb.fact("person:wangxi", "show_cancelled", "%s %s 取消" % (sh["date"], city),
                        sh.get("date"), "", "cities.json", 0.9)

    # ---- 4) albums.json → 专辑实体 ----
    for a in load(DATA / "albums.json", {}).get("albums", []):
        name = a.get("name") or a.get("title") or ""
        if not name:
            continue
        kb.ent("album:%s" % name, "album", name)
        kb.fact("person:wangxi", "released_album", name, a.get("release") or a.get("date") or "",
                "", "albums.json", 0.9)
        kb.rel("person:wangxi", "released", "album:%s" % name, "", "albums.json")

    # ---- 5) songs_meta.json → 歌曲实体 + 统计事实 ----
    for name, m in load(DATA / "songs_meta.json", {}).get("songs", {}).items():
        kb.ent("song:%s" % canon(name), "song", name, {"album": m.get("album")})
        if m.get("show_count"):
            kb.fact("song:%s" % canon(name), ("setlist_count" if name=="月亮代表我的心" else "performed_count"), m["show_count"], "", "", "songs_meta.json", 0.8)
        if m.get("cities"):
            kb.fact("song:%s" % canon(name), ("setlist_cities" if name=="月亮代表我的心" else "performed_cities"), "、".join(m["cities"]), "", "", "songs_meta.json", 0.8)
        if m.get("album"):
            kb.rel("song:%s" % canon(name), "belongs_to_album", "album:%s" % m["album"], "", "songs_meta.json")

    # ---- 6) live_repos.json → 媒体/报道实体 + 关系 ----
    repos = load(DATA / "live_repos.json", {}).get("repos", {})
    for date, lst in repos.items():
        for i, r in enumerate(lst):
            mid = "media:%s-%02d" % (date, i)
            conf = {"official": 0.95, "verified": 0.9, "single": 0.7}.get(r.get("level"), 0.7)
            kb.ent(mid, "media", r.get("title", ""), {"platform": r.get("platform"), "level": r.get("level")})
            kb.fact("person:wangxi", "media_coverage", r.get("title", ""), date, "",
                    "live_repos.json", conf)
            sid = show_id(date, "广州" if "广州" in (r.get("platform") or "") else "".join(
                [c for c in "北京上海广州深圳南京杭州武汉长沙成都南昌三亚郑州昆明南宁延边澳门苏州乌鲁木齐伊宁舟山庐山莫斯科" if c in (r.get("title") or "")]))
            if sid in kb.entities:
                kb.rel(mid, "covers", sid, r.get("platform", ""), "live_repos.json")

    # ---- 7) quotes.json + tour/*.json → 金句实体 + 关系 ----
    for q in load(DATA / "quotes.json", {}).get("quotes", []):
        date = q.get("date", "")
        city = q.get("city", "")
        qid = "quote:%s-%s" % (date, q.get("source_transcript_id", "?"))
        kb.ent(qid, "quote", q.get("text", "")[:40], {"scene": q.get("scene"), "verified": q.get("verified")})
        if q.get("verified"):
            kb.fact("person:wangxi", "quoted", q.get("text", ""), date, "", "quotes.json", 0.9)
        sid = show_id(date, city)
        if sid in kb.entities:
            kb.rel(qid, "said_at", sid, q.get("scene", ""), "quotes.json")
        elif city:
            kb.ent(sid, "show", "%s %s" % (date, city))
            kb.rel(qid, "said_at", sid, q.get("scene", ""), "quotes.json")

    # ---- 8) tavern_transcripts.json → 小酒馆期次 ----
    tt = load(ROOT / "tavern" / "tavern_transcripts.json", {})
    for k, ep in (tt.get("episodes") or {}).items():
        eid = "tavern:%s" % k
        kb.ent(eid, "tavern", ep.get("theme") or ep.get("category") or k,
               {"part": ep.get("part"), "episode_num": ep.get("episode_num")})
        kb.rel("person:wangxi", "hosts", eid, ep.get("category", ""), "tavern_transcripts.json")

    # ---- 9) 观众评论分析维度（analyze_audience_comments.py 产出，论文/分析/档案维度）----
    # 2026-10-13 修口径冲突：本目录同时存在**多个批次**（收紧后的正式批 / preblacklist / v1 / 旧批次未收紧），
    # 原实现按 glob 顺序全收 → 同一场次得到互相矛盾的 fact（如 10-09 同时有 29 与 35 两组维度）。
    # 现规则：① 只收「正式批」= `<日期>_<城市>.json`；② 按 (日期,城市) 去重；③ 在 value 里**显式标注批次与样本量**。
    import glob as _glob
    an_dir = ROOT / "temp" / "audience_analysis"
    _SUPERSEDED = ("_preblacklist", "_v1", "_旧批次", "_filter_report")
    n_an = 0
    seen_show = set()
    for ap in sorted(_glob.glob(str(an_dir / "*.json"))):
        _stem = Path(ap).stem
        if any(_s in _stem for _s in _SUPERSEDED):
            continue
        try:
            an = json.loads(Path(ap).read_text(encoding="utf-8"))
        except Exception:
            continue
        date, city = an.get("date", ""), an.get("city", "")
        if not date:
            continue
        if (date, city) in seen_show:          # 同一场次只取一个正式批
            continue
        seen_show.add((date, city))
        sid = show_id(date, city)
        kb.ent(sid, "show", "%s %s" % (date, city))
        st = an.get("stats") or {}
        total = st.get("total") or 0
        _batch = "〔批次 %s｜n=%s｜收紧口径〕" % (Path(ap).name, total)
        if total:
            kb.fact(sid, "audience_comments_total", total, date, "", "analyze_audience_comments", 0.8,
                    batch=_batch)
        dims = st.get("dimensions") or {}
        if dims:
            kb.fact(sid, "audience_dim_top", "、".join("%s(%d)" % (k, v) for k, v in sorted(dims.items(), key=lambda x: -x[1])[:3]),
                    date, "", "analyze_audience_comments", 0.8, batch=_batch)
            kb.fact(sid, "audience_dim_dist", "；".join("%s %d" % (k, v) for k, v in sorted(dims.items(), key=lambda x: -x[1])) + _batch,
                    date, "", "analyze_audience_comments", 0.8, batch=_batch)
        song_top = st.get("song_top") or []
        if song_top:
            kb.fact(sid, "audience_song_top", "、".join("%s(%d次)" % (s[0], s[1]) for s in song_top[:5]),
                    date, "", "analyze_audience_comments", 0.8, batch=_batch)
        pf = st.get("platforms") or {}
        if pf:
            kb.fact(sid, "audience_platforms", "；".join("%s %d" % (k, v) for k, v in pf.items()),
                    date, "", "analyze_audience_comments", 0.8, batch=_batch)
        n_an += 1
    if n_an:
        print("[评论维度] %d 个场次分析结果入 KB（只取正式批，value 内含批次与样本量）" % n_an)

    # ---- 组织归属（从 timeline 事件推导 valid_from/valid_to） ----
    org_rules = [("海政文工团", "2011", "2018"), ("乐华娱乐", "2019-04-09", "2024"),
                 ("中国东方演艺集团", "2025", "")]
    for org, vf, vt in org_rules:
        kb.ent("org:%s" % org, "org", org)
        kb.fact("person:wangxi", "member_of", org, vf, vt, "timeline.json", 0.95)
        kb.rel("person:wangxi", "belongs_to", "org:%s" % org, "%s→%s" % (vf, vt or "至今"), "timeline.json")

    # ---- 受控增量合并 + fail-closed 守卫（替代旧「全量覆盖 + 10% 容差」）----
    # fresh base 可能天然缺少后注入层（voice_corpus / 观众评论维度 / 墓碑）或随时间线去重变化；
    # 因此绝不整层覆盖，而是以既有 KB 为基线增量合并：旧 ID/关系键/墓碑全部保留，
    # 若合并会导致任何既有记录丢失，立即中止且不写盘（--force 也不能绕过保护不变量）。
    out_doc = load(OUT / "entities.json", {}) or {}
    out_facts = load(OUT / "facts.json", []) or []
    out_rels = load(OUT / "relations.json", []) or []
    old_manifest = load(OUT / "manifest.json", {}) or {}
    try:
        merged = merge_with_existing(out_doc, out_facts, out_rels, kb, reconcile_source=True)
    except KBMergeError as _e:
        print("[GUARD-FAIL-CLOSED] 受控增量合并拒绝写入：%s" % _e)
        raise SystemExit(1)
    if out_facts:
        print("[KB-MERGE] fresh base %d/%d/%d + existing %d/%d/%d -> merged %d/%d/%d" % (
            len(kb.entities), len(kb.facts), len(kb.relations),
            len(out_doc.get("entities") or {}), len(out_facts), len(out_rels),
            len(merged.entities), len(merged.facts), len(merged.relations)))
    kb = merged

    save("entities.json", {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                           "entity_count": len(kb.entities), "entities": kb.entities})
    save("facts.json", kb.facts)
    save("relations.json", kb.relations)
    srcs = list(dict.fromkeys(list(old_manifest.get("sources") or []) + [
        "timeline.json", "setlists.json", "cities.json", "albums.json",
        "songs_meta.json", "entity_index.json", "live_repos.json",
        "quotes.json", "tour/*.json", "tavern_transcripts.json"]))
    save("manifest.json", {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                           "facts": len(kb.facts), "relations": len(kb.relations),
                           "entities_by_type": {t: sum(1 for e in kb.entities.values() if e["type"] == t)
                                                for t in sorted(set(e["type"] for e in kb.entities.values()))},
                           "sources": srcs})
    build_digest(kb)
    print("[KB] 实体 %d / 事实 %d / 关系 %d" % (len(kb.entities), len(kb.facts), len(kb.relations)))
    return kb


def build_digest(kb):
    """面向 LLM/GEO 的纯文本摘要：生涯事实按时间排序 + 关键统计"""
    L = ["# 王晰知识库摘要（自动生成）", "",
         "> 华语流行男低音歌手王晰（1985-04-09，辽宁营口）· 数字档案 · 生成 %s" % datetime.now().strftime("%Y-%m-%d"), "",
         "## 生涯里程碑（按时间）"]
    events = sorted([f for f in kb.facts if f["subject"] == "person:wangxi" and f["property"].startswith("career_")],
                    key=lambda f: f["valid_from"])
    for f in events:
        L.append("- %s：%s" % (f["valid_from"] or "?", f["value"]))
    L += ["", "## 机构归属时间线"]
    for f in kb.facts:
        if f["property"] == "member_of":
            L.append("- %s（%s→%s）" % (f["value"], f["valid_from"], f["valid_to"] or "至今"))
    songs = [e for e in kb.entities.values() if e["type"] == "song"]
    shows = [e for e in kb.entities.values() if e["type"] == "show"]
    albums = [e for e in kb.entities.values() if e["type"] == "album"]
    taverns = [e for e in kb.entities.values() if e["type"] == "tavern"]
    L += ["", "## 体量", "- 歌曲 %d 首；专辑 %d 张；演出场次 %d 场；小酒馆 %d 期" %
          (len(songs), len(albums), len(shows), len(taverns))]
    vq = [f for f in kb.facts if f["property"] == "quoted"]
    if vq:
        L += ["", "## 已核实金句精选"]
        for f in vq[:12]:
            L.append("- %s（%s）" % (f["value"], f["valid_from"]))
    L += ["", "## 数据资产", "- 平台指数日频 143.5万行；微博语料 1522+1059 条；巡演歌单单一事实源"]
    (OUT / "kb_digest.md").write_text("\n".join(L), encoding="utf-8")
    print("[写] kb_digest.md（%d 行）" % len(L))


def expand_qa(kb):
    """从事实层规则生成问答（零 LLM），并入 qa_bank.json（幂等，按 question 去重）"""
    qa = load(DATA / "qa_bank.json", {"items": []})
    # 幂等自愈：清除上一轮自动生成条目后重建（人工条目保留）
    items = [i for i in qa.get("items", []) if i.get("category") != "知识库自动生成"]
    # 2026-09-14：人工条目答案里若残留 markdown 星号，在 HTML 里会原样显示
    # （如「王晰**未开过个人演唱会**」）——统一在此净化，避免逐条手改。
    for _it in items:
        if isinstance(_it.get("answer"), str) and "**" in _it["answer"]:
            _it["answer"] = _it["answer"].replace("**", "")
    seen = {i.get("question") for i in items}
    new = []
    facts = kb.facts
    born = next((f for f in facts if f["property"] == "birth"), None)
    if born:
        new.append(("王晰出生于哪里？", "%s（%s）" % (born["value"], born["source"])))
    for f in facts:
        if f["property"] == "career_award":
            new.append(("王晰获得过哪些奖项？", f["value"]))
        if f["property"] == "member_of":
            new.append(("王晰何时加入%s？" % f["value"],
                        "%s（%s→%s，%s）" % (f["value"], f["valid_from"], f["valid_to"] or "至今", f["source"])))
    albums = sorted({f["value"] for f in facts if f["property"] == "released_album"})
    if albums:
        new.append(("王晰的专辑有哪些？", "；".join(albums)))
    # 2026-09-14（方案 A 全做）：不再生成 289 条「某歌在哪些演出唱过」问答。
    # 理由（第一性原理）：场次列表天然是**表**（行=歌，列=日期/城市/巡次），
    # 套上「问+答」不增加信息，只增加模板风险，且 78/289 答案不足 20 字。
    # 原数据一条不丢，改由 data/songs_shows_index.json + /songs-shows.html 承载
    # （生成器 project_b/build_songs_shows.py，数据源同为 data/setlists.json）。
    rel = kb.relations
    ents = kb.entities
    _ = (rel, ents)   # 保留引用，供后续其他规则使用
    shows_by_tour = {}
    for e in kb.entities.values():
        if e["type"] == "show" and e["attrs"].get("tour"):
            shows_by_tour.setdefault(e["attrs"]["tour"], []).append(e["name"])
    # 2026-09-14：只对真正的巡次（一巡…六巡）生成「有哪些场次」问答。
    # 「签唱会」「其他」不是巡次，硬套「X王晰巡演有哪些场次？」模板会产生
    # 「签唱会王晰巡演有哪些场次？」这类错误问题；它们的场次改由
    # songs_shows（歌曲×场次索引表）与 tour 分组表承载。
    for tour, lst in sorted(shows_by_tour.items()):
        if not re.match(r"^(一巡|二巡|三巡|四巡|五巡|六巡)$", str(tour)):
            continue
        new.append(("%s王晰巡演有哪些场次？" % tour, "；".join(sorted(lst))))
    added = 0
    # 已被 data/qa_factoids.json 迁为结构化事实的问句，不再作为「问答」生成
    migrated = {fo.get("replaces_question") for fo in
                (load(DATA / "qa_factoids.json", {}) or {}).get("factoids", [])
                if fo.get("replaces_question")}
    for q, a in new:
        if q in seen or q in migrated:
            continue
        # 答案里残留的 markdown 星号在 HTML 里会原样显示（如「王晰**未开过个人演唱会**」）
        a = str(a).replace("**", "")
        items.append({"question": q, "answer": a,
                      "category": "知识库自动生成", "source": "data/kb/facts.json",
                      "generated_at": datetime.now().strftime("%Y-%m-%d")})
        seen.add(q)
        added += 1
    qa["items"] = items
    qa["meta"]["count"] = len(items)
    from qa_strict import apply
    apply(qa, load(DATA / "qa_spec.json", {"items":[]}))
    (DATA / "qa_bank.json").write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[QA] 新增 %d 条（累计 %d 条）-> data/qa_bank.json" % (added, len(items)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-qa", action="store_true")
    ap.add_argument("--force", action="store_true", help="允许写入比现有更少的 KB（危险）")
    a = ap.parse_args()
    kb = build(force=a.force)
    if not a.no_qa:
        expand_qa(kb)
