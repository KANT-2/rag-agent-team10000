"""색인·메타데이터와 독립 검색 단계를 검증한다. 운영 파일·최종 확인 질문은 변경하지 않는다."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from unittest.mock import patch

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from brag.incremental_index import atomic_json, build_shard, cache_path, file_hash  # noqa: E402
from brag.metrics import gold_pages  # noqa: E402
from brag.models import detect_models, documents_for, strip_models  # noqa: E402
from brag.query_embedding_cache import QueryEmbeddingCache  # noqa: E402
from brag.retrieval import BM25Retriever, VectorRetriever, load_chunks, rrf_fuse  # noqa: E402
from brag.tracing import Trace  # noqa: E402


def read_yaml(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


SNAPSHOT_HELP = ("보호 스냅샷이 없습니다: {path}\n"
                 "비교 전에 기존 파일(소스·설정·원본 PDF·기존 색인)의 SHA-256 목록을 먼저 만드세요(API 호출 없음):\n"
                 "  .\\.venv\\Scripts\\python.exe -B scripts/validate_retrieval.py --write-protected-snapshot\n"
                 "자세한 절차는 docs/incremental_index.md 의 '다른 PC에서 재현하기'를 보세요.")


class MissingProtectedSnapshot(FileNotFoundError):
    """보호 스냅샷이 없을 때. 준비 명령을 안내한다."""


def protected_files(config):
    """보호 대상 파일(설정 protected_files.include 의 glob, exclude 는 뺀다). 경로는 ROOT 기준 '/' 표기."""
    rules = config.get("protected_files") or {}
    excluded = set(rules.get("exclude") or [])
    found = set()
    for pattern in rules.get("include") or []:
        for path in ROOT.glob(pattern):
            rel = path.relative_to(ROOT).as_posix()
            if path.is_file() and rel not in excluded:
                found.add(rel)
    return sorted(found)


def write_protected_snapshot(config, force=False):
    """보호 대상 파일의 SHA-256 목록을 protected_snapshot 경로에 쓴다. 이미 있으면 force 일 때만 덮어쓴다."""
    target = ROOT / config["protected_snapshot"]
    if target.exists() and not force:
        raise FileExistsError(f"보호 스냅샷이 이미 있습니다: {config['protected_snapshot']} "
                              "(지금 상태로 다시 만들려면 --force 를 함께 쓰세요)")
    files = protected_files(config)
    if not files:
        raise ValueError("보호 대상 파일이 하나도 없습니다. configs/retrieval_validation.yaml 의 protected_files 를 확인하세요.")
    snapshot = {rel: file_hash(ROOT / rel) for rel in files}
    atomic_json(target, snapshot)
    return {"path": config["protected_snapshot"], "count": len(snapshot),
            "groups": dict(Counter(rel.split("/")[0] for rel in snapshot))}


def load_protected_snapshot(config):
    path = ROOT / config["protected_snapshot"]
    if not path.is_file():
        raise MissingProtectedSnapshot(SNAPSHOT_HELP.format(path=config["protected_snapshot"]))
    # 예전 Windows 스냅샷은 '\\' 경로라 다른 OS 에서도 읽히도록 '/' 로 맞춘다.
    return {rel.replace("\\", "/"): digest
            for rel, digest in json.loads(path.read_text(encoding="utf-8")).items()}


def failed_check(exc):
    """검사 중 예외를 실패 결과로 남긴다(보고서에 기록하고 0 아닌 코드로 끝내기 위해). 메시지에 비밀값은 없다."""
    return {"status": "error", "error_type": type(exc).__name__, "message": str(exc)[:500],
            "cause_type": type(exc.__cause__).__name__ if exc.__cause__ else None}


def audit(config):
    index = read_yaml(config["index_config"])
    documents = {d["document_id"]: d for p in config["sources"] for d in read_yaml(p)["documents"]}
    errors, rows, duplicates, contents = [], [], defaultdict(list), defaultdict(list)
    for spec in index["shards"]:
        path = ROOT / spec["chunks"]
        chunks = load_chunks(path)
        rows += chunks
        for c in chunks:
            cid = c["chunk_id"]
            duplicates[cid].append(spec["name"])
            contents[(c["document_id"], c["page_pdf"], hashlib.sha256(c["text"].encode()).hexdigest())].append(cid)
            doc = documents.get(c["document_id"])
            if doc is None:
                errors.append({"chunk_id": cid, "reason": "unknown_document"})
                continue
            required = ("document_type", "source_url", "title", "version", "collected_at", "page_pdf",
                        "page_pdf_end", "applicable_models", "chunker_version")
            bad = [key for key in required if key not in c]
            if bad:
                errors.append({"chunk_id": cid, "reason": "missing_fields", "fields": bad})
            if (c.get("document_type") != doc["document_type"] or c.get("source_url") != doc["source_url"]
                    or (c.get("official_document_id") and c["official_document_id"] != doc["official_document_id"])):
                errors.append({"chunk_id": cid, "reason": "source_metadata_mismatch"})
            if not set(c.get("applicable_models", [])) <= set(doc["target_models"]):
                errors.append({"chunk_id": cid, "reason": "wrong_model"})
            start, end = c["page_pdf"], c.get("page_pdf_end", c["page_pdf"])
            if not (1 <= start <= end <= doc["expected_pages"]) or not cid.startswith(f"{doc['document_id']}:p{start:04d}:"):
                errors.append({"chunk_id": cid, "reason": "page_or_id_mismatch"})
            for models in (c.get("cells") or {}).keys():
                # cells may be col1/col2 or model-name columns; only explicit model keys are checked.
                if re.fullmatch(r"(?:DCP|MFC|HL)-[A-Z0-9]+", models) and models not in doc["target_models"]:
                    errors.append({"chunk_id": cid, "reason": "wrong_model_cell"})
    by_id = {c["chunk_id"]: c for c in rows}
    for c in rows:
        for cid in c.get("footnote_chunk_ids", []):
            if cid not in by_id or by_id[cid]["document_id"] != c["document_id"]:
                errors.append({"chunk_id": c["chunk_id"], "reason": "invalid_footnote_link", "note_id": cid})
    duplicate_ids = {cid: shards for cid, shards in duplicates.items() if len(shards) > 1}
    protected = load_protected_snapshot(config)
    changed =[p for p, digest in protected.items() if not (ROOT / p).is_file() or file_hash(ROOT / p) != digest]
    shards = [build_shard(ROOT / s["chunks"], ROOT / index["cache_dir"], index["embedding"], check_only=True)
              for s in index["shards"]]
    return {"status": "pass" if not errors and not duplicate_ids and not changed and all(s["status"] == "reused" for s in shards) else "fail",
            "count": len(rows), "documents": dict(Counter(c["document_id"] for c in rows)), "shards": shards,
            "metadata_errors": errors, "duplicate_ids": duplicate_ids,
            "same_page_equal_text_groups": [ids for ids in contents.values() if len(ids) > 1],
            "empty_model_scope": dict(Counter(c["document_id"] for c in rows if not c["applicable_models"])),
            "unexplained_empty_scope": [c["chunk_id"] for c in rows if not c["applicable_models"] and not c.get("excluded_reason")],
            "protected_count": len(protected), "protected_changed": changed,
            "notes": ["동일 ID 중복과 같은 쪽의 같은 본문을 구분한다. 후자는 반복 표 머리글 등을 포함하므로 삭제하지 않는다.",
                      "모델 부분집합 검사는 원문의 개별 기능 지원 여부 전체를 보증하지 않는다."]}


def pages(hits, by_id):
    return {(by_id[h["chunk_id"]]["document_id"], p) for h in hits
            for p in range(by_id[h["chunk_id"]]["page_pdf"],
                           by_id[h["chunk_id"]].get("page_pdf_end", by_id[h["chunk_id"]]["page_pdf"]) + 1)}


def measure(question, ranking, by_id, k):
    """쪽 일치 지표는 대리 지표. 필수 사실 그룹은 별도 청크 정답표가 있을 때만 계산한다."""
    gold = gold_pages(question)
    top = ranking[:k]
    first = next((i for i, h in enumerate(top, 1) if pages([h], by_id) & gold), None)
    groups = question.get("required_evidence_groups") or []
    ids = {h["chunk_id"] for h in top}
    covered = sum(bool(ids.intersection(g["chunk_ids"])) for g in groups)
    return {"has_gold": bool(gold), "hit_at_k": bool(first) if gold else None,
            "mrr_at_k": 1 / first if first else (0 if gold else None),
            "page_recall_at_k_proxy": len(pages(top, by_id) & gold) / len(gold) if gold else None,
            "page_precision_at_k_proxy": sum(bool(pages([h], by_id) & gold) for h in top) / k if gold else None,
            "required_groups_found": covered if groups else None,
            "required_groups_total": len(groups) if groups else None,
            "required_evidence_recall_at_k": covered / len(groups) if groups else None,
            "all_required_evidence_at_k": covered == len(groups) if groups else None}


def verify_development(config):
    """새 개발 질문만 PDF와 대조한다. 보호된 최종 확인 세트는 읽지 않는다."""
    import pymupdf
    path = ROOT / config["extra_questions"]
    questions = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    checks_path = ROOT / config["extra_checks"]
    checks = json.loads(checks_path.read_text(encoding="utf-8"))
    docs = {d["document_id"]: d for p in config["sources"] for d in read_yaml(p)["documents"]}
    index = read_yaml(config["index_config"])
    known_ids = {c["chunk_id"] for shard in index["shards"] for c in load_chunks(ROOT / shard["chunks"])}
    def norm(text):
        return re.sub(r"[\s,]", "", text).replace("×", "x").lower()
    errors, tested, pages_read = [], 0, {}
    for q in questions:
        cid_set = {cid for g in q.get("required_evidence_groups", []) for cid in g["chunk_ids"]}
        specified = checks.get(q["question_id"], [])
        if cid_set != {c["chunk_id"] for c in specified}:
            errors.append({"question_id": q["question_id"], "reason": "missing_source_checks"})
        if not cid_set <= known_ids:
            errors.append({"question_id": q["question_id"], "reason": "unknown_required_chunk"})
        if detect_models(q["question"])["targets"] != q["target_models"]:
            errors.append({"question_id": q["question_id"], "reason": "model_detection_mismatch"})
        for check in specified:
            doc, pg, _ = check["chunk_id"].split(":")
            page = int(pg[1:])
            if (doc, page) not in pages_read:
                with pymupdf.open(ROOT / docs[doc]["local_path"]) as pdf:
                    pages_read[doc, page] = norm(pdf[page - 1].get_text())
            if not check["terms"] or any(norm(t) not in pages_read[doc, page] for t in check["terms"]):
                errors.append({"question_id": q["question_id"], "chunk_id": check["chunk_id"], "reason": "pdf_terms_missing"})
            if (doc, page) not in gold_pages(q):
                errors.append({"question_id": q["question_id"], "reason": "gold_page_mismatch"})
            tested += 1
    return {"status": "pass" if not errors else "fail", "question_count": len(questions),
            "source_checks": tested, "pdf_pages_read": len(pages_read), "errors": errors,
            "questions_sha256": file_hash(path), "checks_sha256": file_hash(checks_path),
            "notes": ["문자열 검사는 행·모델 의미 검증을 대신하지 않는다. 브로슈어 표의 모델 열·병합 칸은 페이지 그림으로 별도 대조.",
                      "새 30개는 개발용이며 일부 기존 사실을 다시 사용한다. 독립 최종 평가로 해석하지 않는다."]}


def available_vectors(queries, config, index):
    """읽기 전용으로 기존 질의 저장본을 읽는다. 없는 질의는 호출하지 않고 별도 보고한다."""
    emb = index["embedding"]
    out = {}
    for name in (config["query_cache"], index["regression"]["query_cache"]):
        path = ROOT / name
        if not path.exists():
            continue
        cache = QueryEmbeddingCache(path, emb["model"], emb["dimensions"], emb["normalization"])
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            for query in queries:
                if query not in out:
                    vector = cache._read(db, cache._key(query))
                    if vector is not None:
                        out[query] = vector
    return out


def query_variants(question, op):
    text = question["question"]
    cfg = op.CONFIG["retrieval"]
    rewritten = strip_models(text) if cfg["strip_models"] and detect_models(text)["targets"] else None
    rewritten = rewritten if rewritten and rewritten != text else None
    expanded = op.expand_query(rewritten or text) if cfg.get("query_expansion_weight", 0) > 0 else None
    return list(dict.fromkeys(q for q in (text, rewritten, expanded) if q))


def official_context(question, detected, op):
    """기존 검색→근거 선택을 실행하고, 생성기 자리에서는 전달된 근거만 기록한다."""
    trace = Trace()
    ranking = op.retrieve(question, detected, trace)
    by_id = op._chunks()[1]
    contexts = op._contexts(ranking, by_id, detected["targets"])
    if len(detected["targets"]) == 1 and op.CONFIG["generation"].get("context_profile") == "budget":
        contexts = op._exclude_competing_spec_rows(question, detected["targets"][0], contexts, by_id)
    class Recorder:
        def generate(self, text, selected, models, current_trace):
            self.selected = selected
            return {"used_evidence": [], "status": "not_generated"}
    recorder = Recorder()
    with patch.object(op, "_generator", return_value=recorder):
        result = op._generate_grounded(question, contexts, detected["targets"], trace)
    sent = result.get("sent_contexts") or dict(enumerate(recorder.selected, 1))
    context_ids = list(dict.fromkeys(cid for number, context in sent.items()
                                    for cid in op._sent_context_ids(number, context)["chunk_ids"]))
    return ranking, context_ids


@contextmanager
def brochure_mode(op, enabled):
    """동일 프로세스의 전후 비교에서 문서 설정에 의존하는 저장 상태를 분리한다."""
    dependent = ("_brochure_chunks", "_chunks", "_page_index", "_bm25_all",
                 "_spec_bm25_all", "_question_bm25", "_brochure_drop_ids")
    def clear():
        for name in dependent:
            getattr(op, name).cache_clear()
    clear()
    try:
        with patch.dict(op.CONFIG["retrieval"], include_brochure_documents=enabled):
            yield
    finally:
        clear()


@contextmanager
def cached_vector_indexes(op, base, expanded, brochures):
    """공식 경로의 벡터 색인 로더를 저장 벡터만 쓰는 색인으로 바꾼다. 브로슈어 꼬리 병합(search.merge: tail)이 쓰는
    _vector_brochures 도 바꿔야 실제 임베딩 클라이언트(_embedder)를 만들지 않는다(키 없이도 비교가 끝까지 돈다)."""
    with ExitStack() as stack:
        stack.enter_context(patch.object(op, "_vector", return_value=base))
        stack.enter_context(patch.object(op, "_vector_all", return_value=expanded))
        if hasattr(op, "_vector_brochures"):
            stack.enter_context(patch.object(op, "_vector_brochures", return_value=brochures))
        yield


def compare(config, allow_embedding=False):
    from brag import official_pipeline as op
    from brag.brochures import brochures_for
    index = read_yaml(config["index_config"])
    questions, question_files = [], []
    specs = index["regression"]["questions"] + [{"path": config["extra_questions"], "group": "additional30"}]
    for spec in specs:
        path = ROOT / spec["path"]
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        questions += [(q, spec["group"]) for q in records]
        question_files.append(dict(spec, sha256=file_hash(path), count=len(records)))
    if len({q["question_id"] for q, _ in questions}) != len(questions):
        raise ValueError("개발 질문 ID 중복")
    variants = {q["question_id"]: query_variants(q, op) for q, _ in questions}
    queries = list(dict.fromkeys(t for values in variants.values() for t in values))
    vectors = available_vectors(queries, config, index)
    trace, embedding_error = Trace(), None
    missing = [q for q in queries if q not in vectors]
    if allow_embedding and missing:
        from dotenv import load_dotenv
        from brag.openai_models import OpenAIEmbedder
        load_dotenv(ROOT / ".env", override=False, encoding="utf-8")
        emb = index["embedding"]
        provider = OpenAIEmbedder(emb["model"], batch_size=emb["batch_size"], timeout_s=emb["timeout_s"])
        cache = QueryEmbeddingCache(ROOT / config["query_cache"], emb["model"], emb["dimensions"], emb["normalization"])
        try:
            cache.encode(missing, provider, trace=trace, timeout=emb["timeout_s"])
        except Exception as exc:
            embedding_error = {"type": type(exc).__name__, "cause": type(exc.__cause__).__name__ if exc.__cause__ else None}
        vectors.update(available_vectors(queries, config, index))
    def encode(texts, **kwargs):
        return np.stack([vectors[t] for t in texts])
    cfg = op.CONFIG["retrieval"]
    k, per_k = config["hit_k"], config["candidates_k"]
    rows = []
    with patch.dict(cfg, include_companion_documents=True, include_brochure_documents=True):
        parts = []
        for spec, loader in zip(index["shards"], (op._main_chunks, op._companion_chunks, op._brochure_chunks)):
            path = ROOT / spec["chunks"]
            parts.append(VectorRetriever(loader(), encode, cache_path(ROOT / index["cache_dir"], index["embedding"]["model"], file_hash(path))))
        base, expanded = VectorRetriever.merged(parts[:2]), VectorRetriever.merged(parts)
        by_id = {c["chunk_id"]: c for c in expanded.chunks}
        bm25_base = BM25Retriever(base.chunks, cfg["bm25_k1"], cfg["bm25_b"], **op._bm25_kwargs(base.chunks))
        bm25_all = BM25Retriever(expanded.chunks, cfg["bm25_k1"], cfg["bm25_b"], **op._bm25_kwargs(expanded.chunks))
        base_docs = sorted({c["document_id"] for c in base.chunks})
        def clean(items, drop):
            kept = [dict(h) for h in items if h["chunk_id"] not in drop][:per_k]
            for rank, item in enumerate(kept, 1):
                item["rank"] = rank
            return kept
        with cached_vector_indexes(op, base, expanded, parts[2]):
            for q, group in questions:
                detected = detect_models(q["question"])
                documents = op.search_document_filter(documents_for(detected["targets"]), True) or base_docs
                extra = brochures_for(detected["targets"], q["question"])
                wanted = set(detected["targets"])
                drop = {c["chunk_id"] for c in parts[2].chunks if wanted and wanted.isdisjoint(c["applicable_models"])}
                for side in ("before", "after"):
                    use_extra = side == "after" and bool(extra)
                    retriever = expanded if use_extra else base
                    bm25 = bm25_all if use_extra else bm25_base
                    filt = list(dict.fromkeys(documents + extra)) if use_extra else documents
                    excluded = drop if use_extra else set()
                    fetch = per_k + len(excluded)
                    stages = {}
                    started = time.perf_counter()
                    b_hits = clean(bm25.search(q["question"], k=fetch, doc_ids=filt), excluded)
                    stages["bm25"] = (b_hits, (time.perf_counter() - started) * 1000)
                    if q["question"] in vectors:
                        started = time.perf_counter()
                        v_hits = clean(retriever._rank(vectors[q["question"]], fetch, filt), excluded)
                        stages["vector"] = (v_hits, (time.perf_counter() - started) * 1000)
                        started = time.perf_counter()
                        fused = rrf_fuse({"vector": v_hits, "bm25": b_hits}, k=cfg["rrf_k"], top_n=per_k)
                        stages["hybrid_rrf"] = (fused, (time.perf_counter() - started) * 1000 + stages["bm25"][1] + stages["vector"][1])
                    # 실제 공식 근거 선택까지 실행한다. 필요한 원/변환 질의 벡터가 모두 있을 때만 실행.
                    context_ids = None
                    if all(t in vectors for t in variants[q["question_id"]]):
                        started = time.perf_counter()
                        with brochure_mode(op, side == "after"):
                            ranking, context_ids = official_context(q["question"], detected, op)
                        prohibited = drop if side == "after" else {c["chunk_id"] for c in parts[2].chunks}
                        if prohibited.intersection(context_ids) or any(h["chunk_id"] in prohibited for h in ranking):
                            raise ValueError("공식 경로 결과에 검색 범위 밖 브로슈어 청크가 있습니다.")
                        stages["official_context"] = (ranking, (time.perf_counter() - started) * 1000)
                    for stage, (hits, elapsed) in stages.items():
                        row = {"question_id": q["question_id"], "group": group, "type": q["type"], "side": side,
                               "stage": stage, "ranking": hits, "search_ms": elapsed, **measure(q, hits, by_id, k)}
                        if stage == "official_context":
                            row["context_chunk_ids"] = context_ids
                            row["context_evidence"] = measure(q, [{"chunk_id": cid} for cid in context_ids], by_id, max(1, len(context_ids)))
                        rows.append(row)
    summaries = []
    for group, side, stage in sorted({(r["group"], r["side"], r["stage"]) for r in rows}):
        selected = [r for r in rows if (r["group"], r["side"], r["stage"]) == (group, side, stage)]
        labeled = [r for r in selected if r["has_gold"]]
        entry = {"group": group, "side": side, "stage": stage, "executed": len(selected), "labeled": len(labeled),
                 "hit_count": sum(r["hit_at_k"] for r in labeled),
                 "p95_search_ms": float(np.percentile([r["search_ms"] for r in selected], 95))}
        for metric in ("mrr_at_k", "page_recall_at_k_proxy", "page_precision_at_k_proxy", "required_evidence_recall_at_k", "all_required_evidence_at_k"):
            values = [r[metric] for r in selected if r[metric] is not None]
            entry[metric] = float(np.mean(values)) if values else None
        if stage == "official_context":
            for metric in ("required_evidence_recall_at_k", "all_required_evidence_at_k"):
                values = [r["context_evidence"][metric] for r in selected if r["context_evidence"][metric] is not None]
                entry["context_" + metric] = float(np.mean(values)) if values else None
        summaries.append(entry)
    lookup = {(r["question_id"], r["side"], r["stage"]): r for r in rows}
    regressions = [{"question_id": r["question_id"], "stage": r["stage"]} for r in rows
                   if r["side"] == "after" and r["group"] == "existing" and r["has_gold"] and not r["hit_at_k"]
                   and lookup.get((r["question_id"], "before", r["stage"]), {}).get("hit_at_k")]
    return {"status": "complete" if len(vectors) == len(queries) else "partial_missing_query_vectors",
            "question_files": question_files, "question_count": len(questions), "summaries": summaries,
            "effective_retrieval_settings": dict(cfg),
            "missing_query_vectors": len(queries) - len(vectors), "query_variants_total": len(queries),
            "embedding_calls": trace.embedding_calls, "embedding_error": embedding_error,
            "per_question": rows, "existing_hit_regressions": regressions,
            "reranker": {"status": "not_executed", "reason": "공식 경로는 신경망 재정렬기를 호출하지 않음. 별도 BGE 재정렬 경로는 필수 패키지 미설치. 임의 설치·다운로드하지 않음."},
            "notes": ["페이지 정밀도·재현율은 쪽 일치 대리 지표이며 청크 사실 정밀도가 아님.",
                      "필수 그룹은 새 개발 질문에만 있으며, 지정 청크를 동등한 다른 근거로 대체한 경우 과소평가할 수 있음.",
                      "근거 없음 문항은 검색 적중률 분모에서 제외. 생성·거부 정확도는 미측정.",
                      "hybrid_rrf는 원 질문 Vector/BM25의 단순 결합. official_context는 기존 검색·근거 조립·budget 선택 후 생성기 자리에 기록기만 연결. 답변 경로의 직답 조회·거부·생성 정확도는 측정하지 않음.",
                      "지연은 메모리 검색 기준이며 API·서버 응답 시간과 다름. 공식 근거 선택 지연은 최초 보조 색인 준비를 포함할 수 있음."]}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/retrieval_validation.yaml")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--allow-embedding", action="store_true", help="없는 질의 벡터만 공식 모델로 생성")
    parser.add_argument("--write-protected-snapshot", action="store_true",
                        help="보호 대상 파일의 SHA-256 목록만 만들고 끝낸다(API 호출 없음)")
    parser.add_argument("--force", action="store_true", help="--write-protected-snapshot 에서 기존 스냅샷을 덮어쓴다")
    args = parser.parse_args()
    config = read_yaml(args.config)
    if args.write_protected_snapshot:
        try:
            print(json.dumps(write_protected_snapshot(config, args.force), ensure_ascii=False))
        except (FileExistsError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "config_sha256": file_hash(ROOT / args.config)}
    # 검사 중 예외(스냅샷 누락, 색인 ID·행렬 불일치, 저장본 짝 누락 등)도 실패 보고서로 남긴다.
    # 예외로 바로 끝나면 이전의 성공 latest.json 이 그대로 남아 통과로 오인할 수 있다.
    try:
        report["audit"] = audit(config)
    except Exception as exc:  # noqa: BLE001
        report["audit"] = failed_check(exc)
        if isinstance(exc, MissingProtectedSnapshot):
            print(exc, file=sys.stderr)
    report["config_hashes"] = {p.relative_to(ROOT).as_posix(): file_hash(p) for p in sorted((ROOT / "configs").glob("*.yaml"))}
    report["code_hashes"] = {name: file_hash(ROOT / name) for name in (
        "scripts/validate_retrieval.py", "src/brag/retrieval.py", "src/brag/official_pipeline.py",
        "src/brag/context_builder.py", "src/brag/brochures.py", "src/brag/models.py", "src/brag/textproc.py")}
    try:
        report["development_verification"] = verify_development(config)
    except Exception as exc:  # noqa: BLE001
        report["development_verification"] = failed_check(exc)
    if not args.audit_only and report["audit"]["status"] == "pass" and report["development_verification"]["status"] == "pass":
        try:
            report["comparison"] = compare(config, args.allow_embedding)
        except Exception as exc:
            report["comparison"] = {"status": "error", "error_type": type(exc).__name__,
                                    "cause_type": type(exc.__cause__).__name__ if exc.__cause__ else None}
    directory = ROOT / config["output_dir"]
    path = directory / ("audit_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".json")
    atomic_json(path, report)
    atomic_json(directory / ("latest_audit.json" if args.audit_only else "latest.json"), report)
    print(json.dumps({"report": path.relative_to(ROOT).as_posix(), "audit_status": report["audit"]["status"],
                      "comparison_status": report.get("comparison", {}).get("status"),
                      "summaries": report.get("comparison", {}).get("summaries")}, ensure_ascii=False))
    if report["audit"]["status"] != "pass" or report["development_verification"]["status"] != "pass":
        return 1
    return 2 if report.get("comparison", {}).get("status", "complete") != "complete" else 0


if __name__ == "__main__":
    raise SystemExit(main())
