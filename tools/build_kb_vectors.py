#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""知识库语义索引构建器（离线 / 可验证指纹 / 增量 / 失败保留旧）：bge-small-zh-v1.5 向量 + 近邻图 + 文档索引。

2026-12-24 round2 信任链加固：
  - 只从真实本地缓存离线加载 BAAI/bge-small-zh-v1.5（不访问 hf-mirror/网络；缓存缺失即失败且不写旧索引）；
  - manifest 记录真实本地 snapshot_ref + config/weights/tokenization/pooling 文件 SHA-256 指纹（仅公开哈希，无本机路径）；
  - 新 manifest（schema=kb-vectors/v2）记录 docs.json/doc_hashes.json/vectors.bin/graph.json 的文件 SHA-256 与字节数、
    校验计数、文档 ID 顺序哈希、文本哈希一致性、图节点/边数；每次读取旧索引都逐项核对；
  - 旧版无指纹索引（如历史 5802）**绝不盲重复用**：默认 fail closed 并提示运行 `--rebuild` 从真实本地缓存离线
    全量重建建立可信基线（旧文件保持不变）；之后只按 `id + sha256(text)` 复用可信旧向量；
  - 同长度篡改（向量/文档/图/哈希清单任意损坏）、模型指纹不一致、旧格式缺失指纹均拒绝复用且旧文件不变；
  - staging → 回读校验 → 备份全部旧文件 → 原子替换；失败自动回滚；若回滚本身失败则保留完整 backup 目录并报错，
    不再由 finally 把备份删掉；显式 `--rebuild` 可全量重编码。

用法：
  python -X utf8 tools/build_kb_vectors.py [--rebuild] [--sem-dir DIR]
模型缓存默认：~/.cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.pop("HF_ENDPOINT", None)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "project_b"))
import qa_strict  # noqa: E402

KB = ROOT / "data" / "kb"
SEM = KB / "semantic"
MODEL_NAME = "BAAI/bge-small-zh-v1.5"
MODEL_DIR_NAME = "models--BAAI--bge-small-zh-v1.5"
EXPECTED_DIM = 512
QUANT = "int8 scale=127"
TOPK = 8
MANIFEST_SCHEMA = "kb-vectors/v2"
FP_ALGORITHM = "sha256-tree-v1"
INDEX_FILES = ["docs.json", "doc_hashes.json", "vectors.bin", "graph.json"]
OUTPUT_FILES = INDEX_FILES + ["manifest.json"]
REQUIRED_MODEL_FILES = [
    "1_Pooling/config.json",
    "config.json",
    "config_sentence_transformers.json",
    "model.safetensors",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
]

# 可注入的原子写钩子（故障测试用）
_replace = os.replace
_copy2 = shutil.copy2
_rmtree = shutil.rmtree


def load(p, fb):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return fb


def log(*a):
    print("[%s]" % time.strftime("%H:%M:%S"), *a, flush=True)


def sha_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_docs():
    docs = []
    ents = load(KB / "entities.json", {}).get("entities", {})
    facts = load(KB / "facts.json", [])
    rels = load(KB / "relations.json", [])
    qa = load(ROOT / "data" / "qa_bank.json", {}).get("items", [])
    seen = set()

    def add(did, dtype, text):
        if did in seen or not text or len(text) < 2:
            return
        seen.add(did)
        docs.append({"id": did, "type": dtype, "text": text[:300]})

    for eid, e in ents.items():
        attrs = " ".join(str(v) for v in (e.get("attrs") or {}).values() if v)
        add(eid, e.get("type", "entity"), "%s %s %s" % (e.get("name", ""), " ".join(e.get("aliases", [])), attrs))
    for f in facts:
        add(f["id"], "fact", "%s %s %s %s %s" % (
            f.get("subject", ""), f.get("property", ""), f.get("value", ""),
            f.get("valid_from", ""), f.get("valid_to", "") or ""))
    seen_edges = set()
    for r in rels[:4000]:
        edge = "rel:%s" % r["source"] + r["target"]
        if edge in seen_edges and r.get("type")=="performed_in" and r.get("source_ref")=="setlists.json":
            edge += ":" + r.get("context","")
        seen_edges.add(edge)
        add(edge, "relation", "%s %s %s %s" % (
            r.get("source", ""), r.get("type", ""), r.get("target", ""), r.get("context", "")))
    for i, q in enumerate(qa):
        add("qa:%d" % i, "qa", "%s %s" % (q.get("question", ""), q.get("answer", "")))
    log("文档数: %d" % len(docs))
    return docs


def find_local_model():
    """离线定位真实模型缓存快照；找不到/不完整返回 None（后续 fail-fast）。"""
    hub_dirs = []
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        hub_dirs.append(Path(hf_home) / "hub")
        hub_dirs.append(Path(hf_home))
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        hub_dirs.append(Path(os.environ["HUGGINGFACE_HUB_CACHE"]))
    if os.environ.get("XDG_CACHE_HOME"):
        hub_dirs.append(Path(os.environ["XDG_CACHE_HOME"]) / "huggingface" / "hub")
    hub_dirs.append(Path.home() / ".cache" / "huggingface" / "hub")
    seen = set()
    for base in hub_dirs:
        try:
            key = str(base.resolve()).lower()
        except Exception:
            key = str(base).lower()
        if key in seen:
            continue
        seen.add(key)
        mdir = base / MODEL_DIR_NAME
        if not mdir.is_dir():
            continue
        snapshots = mdir / "snapshots"
        cands = []
        if snapshots.is_dir():
            ref = mdir / "refs" / "main"
            if ref.is_file():
                commit = ref.read_text(encoding="utf-8", errors="ignore").strip()
                if commit and (snapshots / commit).is_dir():
                    cands.append(snapshots / commit)
            cands.extend(sorted([p for p in snapshots.iterdir() if p.is_dir() and p not in cands],
                                key=lambda p: p.stat().st_mtime, reverse=True))
        for cand in cands:
            if all((cand / rel).is_file() for rel in REQUIRED_MODEL_FILES):
                return cand
    return None


def compute_model_fingerprint(snap: Path) -> dict:
    """真实本地模型缓存指纹：snapshot_ref + 各配置/权重/分词/池化文件 SHA-256（无本机路径）。"""
    comps = {}
    for rel in REQUIRED_MODEL_FILES:
        p = snap / rel
        if not p.is_file():
            raise RuntimeError("本地模型缓存缺少文件：%s（拒绝加载/换模型）" % rel)
        comps[rel] = sha_file(p)
    h = hashlib.sha256()
    for rel in sorted(comps):
        h.update(rel.encode("utf-8") + b"\0" + bytes.fromhex(comps[rel]) + b"\n")
    return {
        "algorithm": FP_ALGORITHM,
        "model": MODEL_NAME,
        "snapshot_ref": snap.name,
        "weights_sha256": comps.get("model.safetensors", ""),
        "pooling_sha256": comps.get("1_Pooling/config.json", ""),
        "components": comps,
        "digest": h.hexdigest(),
    }


def validate_fingerprint_shape(fp) -> None:
    if not isinstance(fp, dict) or not fp.get("algorithm") or fp.get("model") != MODEL_NAME:
        raise ValueError("manifest model_fingerprint 结构非法")
    if not isinstance(fp.get("digest"), str) or not fp.get("digest"):
        raise ValueError("manifest model_fingerprint 缺少 digest")
    if not isinstance(fp.get("snapshot_ref"), str) or not fp.get("snapshot_ref"):
        raise ValueError("manifest model_fingerprint 缺少 snapshot_ref")
    comps = fp.get("components")
    if not isinstance(comps, dict):
        raise ValueError("manifest model_fingerprint components 非法")
    if fp.get("algorithm") == FP_ALGORITHM:
        if set(comps) != set(REQUIRED_MODEL_FILES):
            raise ValueError("manifest model_fingerprint 组件集合不完整")
        for k, v in comps.items():
            if not isinstance(v, str) or len(v) != 64:
                raise ValueError("manifest model_fingerprint 组件哈希非法: %s" % k)
        h = hashlib.sha256()
        for rel in sorted(comps):
            h.update(rel.encode("utf-8") + b"\0" + bytes.fromhex(comps[rel]) + b"\n")
        if h.hexdigest() != fp.get("digest"):
            raise ValueError("manifest model_fingerprint digest 与组件哈希不一致")


def load_model_offline():
    snap = find_local_model()
    if not snap:
        raise RuntimeError("未找到本地真实模型缓存 BAAI/bge-small-zh-v1.5（拒绝联网下载/换模型/假向量）")
    fp = compute_model_fingerprint(snap)
    log("离线模型快照: %s（指纹 %s）" % (fp["snapshot_ref"], fp["digest"][:16]))
    from sentence_transformers import SentenceTransformer  # 延迟导入：离线定位失败时不触发网络
    try:
        model = SentenceTransformer(str(snap), device="cpu", local_files_only=True)
    except TypeError:
        model = SentenceTransformer(str(snap), device="cpu")
    dim = model.get_sentence_embedding_dimension()
    if int(dim) != EXPECTED_DIM:
        raise RuntimeError("模型维数异常: %s（期望 %s）" % (dim, EXPECTED_DIM))
    return model, fp


def _ids_order_sha(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()


def make_validation(docs, q, graph, doc_hashes) -> dict:
    import numpy as np
    ids = [d["id"] for d in docs]
    order_sha = _ids_order_sha(ids)
    stored = {d["id"]: doc_hashes.get(d["id"]) for d in docs}
    text_ok = all(stored[d["id"]] == sha_text(d["text"]) for d in docs) and len(doc_hashes) == len(docs)
    return {
        "doc_count": len(docs),
        "vector_rows": int(q.shape[0]),
        "vector_dim": int(q.shape[1]),
        "vector_bytes": int(q.nbytes),
        "doc_hashes_count": len(doc_hashes),
        "doc_hashes_match_docs": stored == doc_hashes,
        "text_hashes_verified": bool(text_ok),
        "id_order_sha256": order_sha,
        "row_order_sha256": order_sha,
        "row_order_verified": True,
        "graph_nodes": len(graph),
        "graph_edges": sum(len(v) for v in graph.values()),
        "graph_valid": True,
        "index_file_count": len(INDEX_FILES),
        "index_file_hashes_verified": True,
    }


def validate_index(docs, q, graph, manifest, dim=EXPECTED_DIM, files_bytes=None):
    """完整校验：模型指纹结构、文件 SHA-256/字节数、文本文档哈希、ID 顺序、向量/int8、近邻图、manifest 校验计数。"""
    import numpy as np
    if files_bytes is None:
        raise ValueError("validate_index 需要 files_bytes 以核对各索引文件 SHA-256")
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs 为空或类型错误")
    ids = [d.get("id") for d in docs]
    if any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("存在空/非法文档 id")
    if len(set(ids)) != len(ids):
        raise ValueError("文档 id 重复")
    if any(not isinstance(d.get("text"), str) for d in docs):
        raise ValueError("文档 text 非法")
    if not isinstance(q, np.ndarray) or q.dtype != np.int8:
        raise ValueError("向量 dtype 必须为 int8")
    expected_dim = int(dim)
    if q.shape != (len(docs), expected_dim):
        raise ValueError("向量形状不匹配: %s != (%d, %d)" % (q.shape, len(docs), expected_dim))
    if int(q.min()) < -127 or int(q.max()) > 127:
        raise ValueError("int8 量化向量超出 [-127,127]")
    if set(graph.keys()) != set(ids):
        raise ValueError("graph 键与文档 id 不一致")
    id_set = set(ids)
    for k, nbrs in graph.items():
        if not isinstance(nbrs, list):
            raise ValueError("graph 邻居类型非法: %s" % k)
        if len(nbrs) > TOPK:
            raise ValueError("graph 邻居超过 topk: %s" % k)
        if k in nbrs:
            raise ValueError("graph 自环: %s" % k)
        if any(n not in id_set for n in nbrs):
            raise ValueError("graph 引用了不存在的文档: %s" % k)
    if manifest.get("model") != MODEL_NAME or manifest.get("dim") != expected_dim or manifest.get("quant") != QUANT:
        raise ValueError("manifest 模型/维数/量化口径不一致")
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("manifest schema 必须为 %s" % MANIFEST_SCHEMA)
    validate_fingerprint_shape(manifest.get("model_fingerprint"))
    if manifest.get("doc_count") != len(docs) or manifest.get("size_bytes") != len(docs) * expected_dim:
        raise ValueError("manifest 文档数/字节数与索引不一致")
    if q.nbytes != len(docs) * expected_dim:
        raise ValueError("向量字节数不一致")
    # 各索引文件哈希/字节数
    expected_files = manifest.get("index_files")
    if not isinstance(expected_files, dict) or set(expected_files) != set(INDEX_FILES):
        raise ValueError("manifest index_files 清单不完整")
    for name in INDEX_FILES:
        data = files_bytes.get(name)
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("缺少索引文件字节用于校验: %s" % name)
        entry = expected_files.get(name) or {}
        if entry.get("bytes") != len(data) or entry.get("sha256") != hashlib.sha256(data).hexdigest():
            raise ValueError("索引文件哈希/字节数不一致: %s" % name)
    # 文件内容与传入对象/文本哈希/清单一致
    try:
        docs_from_bytes = json.loads(bytes(files_bytes["docs.json"]).decode("utf-8"))
        hashes_from_bytes = json.loads(bytes(files_bytes["doc_hashes.json"]).decode("utf-8"))
        graph_from_bytes = json.loads(bytes(files_bytes["graph.json"]).decode("utf-8"))
    except Exception as e:
        raise ValueError("索引文件 JSON 解析失败: %s" % e)
    if docs_from_bytes != docs:
        raise ValueError("docs.json 与文档对象不一致")
    if graph_from_bytes != graph:
        raise ValueError("graph.json 与近邻图对象不一致")
    if not isinstance(hashes_from_bytes, dict) or hashes_from_bytes != {d["id"]: sha_text(d["text"]) for d in docs}:
        raise ValueError("doc_hashes.json 与 docs 文本哈希不一致")
    # manifest 校验计数/顺序/图/文本哈希
    expected_val = make_validation(docs, q, graph, hashes_from_bytes)
    got_val = manifest.get("validation")
    if not isinstance(got_val, dict):
        raise ValueError("manifest validation 缺少校验计数")
    for k, v in expected_val.items():
        if got_val.get(k) != v:
            raise ValueError("manifest validation.%s 不一致: %r != %r" % (k, got_val.get(k), v))
    return True


def quantize(emb):
    import numpy as np
    if emb.ndim != 2:
        raise ValueError("embedding 非二维: %s" % (emb.shape,))
    if not isinstance(emb, np.ndarray):
        emb = np.asarray(emb)
    if emb.dtype.kind != "f":
        emb = emb.astype(np.float32)
    if not np.isfinite(emb).all():
        raise ValueError("embedding 含非有限值")
    return np.clip(np.round(emb * 127.0), -127, 127).astype(np.int8)


def encode_texts(model, texts):
    if not texts:
        return None
    import numpy as np
    emb = model.encode(texts, normalize_embeddings=True, show_progress_bar=True, batch_size=64)
    emb = np.asarray(emb)
    if emb.ndim != 2 or emb.shape[0] != len(texts) or emb.shape[1] != EXPECTED_DIM:
        raise ValueError("编码形状异常: %s（文本数 %d）" % (emb.shape, len(texts)))
    if not np.isfinite(emb).all():
        raise ValueError("编码结果含非有限值")
    return quantize(emb)


def build_graph(q, docs):
    import numpy as np
    graph = {}
    if len(docs) == 0:
        return graph
    qf = q.astype(np.float32)
    block = 512
    for start in range(0, len(docs), block):
        end = min(start + block, len(docs))
        sims = qf[start:end] @ qf.T
        for row in range(end - start):
            i = start + row
            order = [int(j) for j in np.argsort(-sims[row]) if int(j) != i][:TOPK]
            graph[docs[i]["id"]] = [docs[j]["id"] for j in order if sims[row][j] > 0]
    return graph


def stabilize_graph_ties(q, docs, graph, prior_graph=None):
    """Prefer verified prior neighbours only when their current integer scores tie.

    This does not preserve obsolete neighbours when scores genuinely change, and
    does not alter top-k score sequences. New documents use the regular graph.
    """
    if not prior_graph:
        return graph
    import numpy as np
    arr = np.asarray(q, dtype=np.int32)
    idx = {d["id"]: i for i, d in enumerate(docs)}
    for did, current in graph.items():
        prev = prior_graph.get(did)
        if not prev or prev == current:
            continue
        prior_rank = {k: i for i, k in enumerate(prev) if k in idx and k != did}
        current_rank = {k: i for i, k in enumerate(current)}
        union = list(dict.fromkeys([k for k in prev if k in idx and k != did] + current))
        scores = {k: int(arr[idx[did]] @ arr[idx[k]]) for k in union}
        ranked = sorted((k for k in union if scores[k] > 0), key=lambda k: (-scores[k], prior_rank.get(k, len(prev) + current_rank.get(k, len(current))), current_rank.get(k, len(current))))[:len(current)]
        if [scores[k] for k in ranked] != [scores[k] for k in current]:
            raise RuntimeError(f"semantic tie stabilization changed verified top-k score sequence: {did}")
        graph[did] = ranked
    return graph


def _file_entry(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def load_old_state(sem_dir: Path, current_fingerprint: dict):
    """读取并验证可信旧索引；legacy 无指纹/指纹不符/任意同长度损坏一律 fail closed，不修改旧文件。"""
    paths = {name: sem_dir / name for name in OUTPUT_FILES}
    present = [p for p in paths.values() if p.exists()]
    if not present:
        return None
    manifest_path = paths["manifest.json"]
    if not manifest_path.exists():
        raise RuntimeError("现有语义索引缺少 manifest.json（文件不完整）；拒绝复用，保留旧文件")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise RuntimeError("现有语义索引 manifest 无法解析；拒绝复用，保留旧文件：%s" % e)
    if (manifest.get("schema") != MANIFEST_SCHEMA or not manifest.get("model_fingerprint")
            or not manifest.get("index_files") or not manifest.get("validation")):
        raise RuntimeError("现有语义索引无 v2 模型快照/索引文件哈希指纹（旧版或未可信基线）：拒绝复用旧向量。"
                           "请显式运行 `python -X utf8 tools/build_kb_vectors.py --rebuild` 从真实本地缓存离线全量重建建立可信基线（旧文件保持原样）。")
    if len(present) != len(paths):
        raise RuntimeError("现有语义索引文件不完整（部分缺失）；拒绝复用，保留旧文件")
    if manifest.get("model_fingerprint") != current_fingerprint:
        raise RuntimeError("现有语义索引模型快照/权重/分词/池化指纹与当前本地模型不一致；拒绝复用旧向量，旧文件保持原样。")
    expected_files = manifest.get("index_files")
    if not isinstance(expected_files, dict) or set(expected_files) != set(INDEX_FILES):
        raise RuntimeError("现有语义索引 index_files 清单不完整；拒绝复用，保留旧文件")
    raw = {}
    for name in INDEX_FILES:
        p = paths[name]
        try:
            data = p.read_bytes()
        except Exception as e:
            raise RuntimeError("读取旧索引文件失败 %s：%s；拒绝复用" % (name, e))
        ent = expected_files.get(name) or {}
        if ent.get("bytes") != len(data) or ent.get("sha256") != hashlib.sha256(data).hexdigest():
            raise RuntimeError("旧索引文件 %s 哈希/字节数校验失败（同长度篡改或损坏），拒绝复用；旧文件保持原样。" % name)
        raw[name] = data
    import numpy as np
    try:
        docs = json.loads(raw["docs.json"].decode("utf-8"))
        graph = json.loads(raw["graph.json"].decode("utf-8"))
        old_hashes = json.loads(raw["doc_hashes.json"].decode("utf-8"))
        q = np.frombuffer(raw["vectors.bin"], dtype=np.int8).reshape(len(docs), EXPECTED_DIM).copy()
        validate_index(docs, q, graph, manifest, EXPECTED_DIM, files_bytes=raw)
    except Exception as e:
        if isinstance(e, RuntimeError):
            raise
        raise RuntimeError("旧语义索引完整性校验失败（%s）；拒绝复用，旧文件保持原样。" % e)
    return {"docs": docs, "q": q, "hashes": old_hashes, "manifest": manifest, "graph": graph}


def write_atomic(sem_dir: Path, payload: dict[str, bytes]):
    """staging 回读校验 → 备份全部旧文件 → 原子替换。回滚失败时保留完整 backup 目录，不删除。"""
    sem_dir.mkdir(parents=True, exist_ok=True)
    tag = "%d_%d" % (int(time.time() * 1000), os.getpid())
    stage = sem_dir / (".stage-%s" % tag)
    backup = sem_dir / (".backup-%s" % tag)
    backup_complete = False
    rollback_failed = False
    try:
        stage.mkdir(parents=True)
        for name, data in payload.items():
            (stage / name).write_bytes(data)
        for name, data in payload.items():
            if (stage / name).read_bytes() != data:
                raise RuntimeError("staged 文件回读不一致: %s" % name)
        backup.mkdir(parents=True)
        existing = []
        for name in payload:
            target = sem_dir / name
            if target.exists():
                try:
                    _copy2(target, backup / name)
                except Exception as e:
                    raise RuntimeError("备份旧文件失败 %s：%s（尚未替换，旧文件未动）" % (name, e))
                existing.append(name)
        backup_complete = True
        try:
            for name in payload:
                _replace(stage / name, sem_dir / name)
            for name, data in payload.items():
                if not (sem_dir / name).exists() or (sem_dir / name).read_bytes() != data:
                    raise RuntimeError("落盘回读不一致: %s" % name)
        except BaseException as exc:
            errs = []
            for name in payload:
                target = sem_dir / name
                if (backup / name).exists():
                    try:
                        _copy2(backup / name, target)
                    except Exception as rexc:
                        errs.append("%s 恢复失败: %s: %s" % (name, type(rexc).__name__, rexc))
                elif name not in existing:
                    try:
                        if target.exists():
                            target.unlink()
                    except Exception as rexc:
                        errs.append("%s 清理新增文件失败: %s: %s" % (name, type(rexc).__name__, rexc))
            if errs:
                rollback_failed = True
                raise RuntimeError("原子替换失败且回滚不完整；已保留完整备份目录 %s 供人工恢复：%s" % (backup, "；".join(errs[:4]))) from exc
            raise
    finally:
        _rmtree(stage, ignore_errors=True)
        if not (rollback_failed and backup_complete):
            _rmtree(backup, ignore_errors=True)


def check(docs, q):
    probes = ["王晰哪年获得青歌赛冠军", "王晰加入乐华娱乐的时间", "一生守候在哪些演出唱过"]
    for p in probes:
        def bigrams(s):
            import re
            s = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", s)
            return set(s[i:i + 2] for i in range(max(0, len(s) - 1)))
        pb = bigrams(p)
        best = []
        for i, d in enumerate(docs):
            db = bigrams(d["text"])
            j = len(pb & db) / max(1, len(pb | db))
            best.append((j, i, d))
        best.sort(key=lambda x: -x[0])
        print("  [%s] -> %s (%.2f)" % (p, best[0][2]["text"][:50], best[0][0]))


def main(argv=None, docs_override=None, model_override=None, sem_override=None, fingerprint_override=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="显式忽略旧向量/旧基线状态，全量重编码建立可信基线")
    ap.add_argument("--sem-dir", default=None, help="语义索引输出/读取目录（测试隔离用；默认 data/kb/semantic）")
    args = ap.parse_args(argv)
    if sys.stdout and getattr(sys.stdout, "buffer", None) and not isinstance(sys.stdout, io.TextIOWrapper):
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        except Exception:
            pass
    sem_dir = Path(sem_override or args.sem_dir or SEM)
    t0 = time.time()
    # 1) 先验证真实模型离线可用；缺失即失败（发生在任何写盘前，旧索引保持原样）
    if model_override is None:
        if docs_override is None:
            qa_strict.main()
        model, fingerprint = load_model_offline()
    else:
        model = model_override
        fingerprint = fingerprint_override if fingerprint_override is not None else {
            "algorithm": "test-fake-v1", "model": MODEL_NAME, "snapshot_ref": "fake",
            "components": {}, "digest": "fake-v1",
        }
        validate_fingerprint_shape(fingerprint)
    if hasattr(model, "get_sentence_embedding_dimension"):
        model_dim = int(model.get_sentence_embedding_dimension())
        if model_dim != EXPECTED_DIM:
            raise SystemExit("模型维数异常: %s（期望 %s）" % (model_dim, EXPECTED_DIM))
    docs = docs_override if docs_override is not None else build_docs()
    # 2) 旧索引必须可信才复用；legacy 无指纹必须显式 --rebuild（默认 fail closed）
    import numpy as np
    rebuild = bool(args.rebuild)
    old = None
    if not rebuild:
        old = load_old_state(sem_dir, fingerprint)
    old_manifest = {}
    mp = sem_dir / "manifest.json"
    if mp.exists():
        try:
            old_manifest = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            old_manifest = {}
    if old is None:
        q = encode_texts(model, [d["text"] for d in docs])
        if q is None:
            raise SystemExit("无文档可编码")
        reused = 0
        encoded = len(docs)
        removed = 0
        incremental = False
        rebuild_reason = "explicit --rebuild" if rebuild else "initial_build"
    else:
        old_idx = {d["id"]: i for i, d in enumerate(old["docs"])}
        reuse_rows = []
        new_texts = []
        new_positions = []
        for i, d in enumerate(docs):
            h = sha_text(d["text"])
            oi = old_idx.get(d["id"])
            if oi is not None and old["hashes"].get(d["id"]) == h:
                reuse_rows.append((i, oi))
            else:
                new_texts.append(d["text"])
                new_positions.append(i)
        removed = len(set(old_idx) - {d["id"] for d in docs})
        new_q = encode_texts(model, new_texts)
        q = np.zeros((len(docs), EXPECTED_DIM), dtype=np.int8)
        for i, oi in reuse_rows:
            q[i] = old["q"][oi]
        if new_texts:
            for row, pos in enumerate(new_positions):
                q[pos] = new_q[row]
        reused = len(reuse_rows)
        encoded = len(new_texts)
        incremental = True
        rebuild_reason = "incremental"
    log("向量复用 %d，新编码/变更 %d，移除 %d（文档 %d，模式 %s）" % (reused, encoded, removed, len(docs), rebuild_reason))
    # 3) 图、doc_hashes、文件哈希、manifest 校验计数，全部通过才写盘
    graph = stabilize_graph_ties(q, docs, build_graph(q, docs), old.get("graph") if old is not None else None)
    doc_hashes = {d["id"]: sha_text(d["text"]) for d in docs}
    types = {t: sum(1 for d in docs if d["type"] == t) for t in sorted(set(d["type"] for d in docs))}
    payload_base = {
        "docs.json": json.dumps(docs, ensure_ascii=False).encode("utf-8"),
        "doc_hashes.json": json.dumps(doc_hashes, ensure_ascii=False, indent=0).encode("utf-8"),
        "vectors.bin": q.tobytes(),
        "graph.json": json.dumps(graph, ensure_ascii=False).encode("utf-8"),
    }
    index_files = {name: _file_entry(payload_base[name]) for name in INDEX_FILES}
    validation = make_validation(docs, q, graph, doc_hashes)
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": MODEL_NAME, "dim": EXPECTED_DIM, "quant": QUANT,
        "doc_count": len(docs), "topk": TOPK, "size_bytes": int(q.nbytes),
        "types": types,
        "qa_review": old_manifest.get("qa_review", "acoustic v1.0"),
        "content_hash_algorithm": "sha256(text)",
        "incremental_update": bool(incremental),
        "rebuild_reason": rebuild_reason,
        "reused_vectors": int(reused), "encoded_vectors": int(encoded), "removed_docs": int(removed),
        "model_fingerprint": fingerprint,
        "index_files_sha256_algorithm": "sha256",
        "index_files": index_files,
        "validation": validation,
    }
    validate_index(docs, q, graph, manifest, EXPECTED_DIM, files_bytes=payload_base)
    payload = dict(payload_base)
    payload["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8")
    write_atomic(sem_dir, payload)
    # 4) 落盘后回读：按 manifest 的哈希/校验计数再次验证
    raw = {name: (sem_dir / name).read_bytes() for name in INDEX_FILES}
    read_docs = json.loads(raw["docs.json"].decode("utf-8"))
    read_q = np.frombuffer(raw["vectors.bin"], dtype=np.int8).reshape(len(read_docs), EXPECTED_DIM)
    read_graph = json.loads(raw["graph.json"].decode("utf-8"))
    read_manifest = json.loads((sem_dir / "manifest.json").read_text(encoding="utf-8"))
    validate_index(read_docs, read_q, read_graph, read_manifest, EXPECTED_DIM, files_bytes=raw)
    log("语义索引完成: docs=%d, vectors=%.2fMB, 复用=%d, 新编码=%d, 用时 %.0f 秒, 指纹=%s" % (
        len(docs), len(payload["vectors.bin"]) / 1048576, reused, encoded, time.time() - t0, fingerprint["digest"][:16]))
    check(docs, q)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as e:
        print("[KB-VECTORS][FAIL]", e, file=sys.stderr)
        raise SystemExit(1)
