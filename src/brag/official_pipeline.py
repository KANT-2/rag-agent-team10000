"""RAG League 공식 평가용 파이프라인.

기존 BGE/Claude 실험 경로를 바꾸지 않고, 공식 모델인 gpt-6-luna와
text-embedding-3-small만 사용하는 별도 진입점을 제공한다.
"""
from __future__ import annotations

import hashlib
import os
import time
from functools import lru_cache
from pathlib import Path

import yaml

from .models import detect_models, documents_for, strip_models
from .openai_models import OpenAIEmbedder, OpenAIResponseGenerator
from .retrieval import BM25Retriever, VectorRetriever, load_chunks, rrf_fuse
from .tracing import RetrievalError, Trace

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))
# 실험용: 생성 모델에 넘길 근거 수(context_k)만 바꿔 비교한다. 값은 run_meta 의 설정과 해시에 그대로 남는다.
# (2026-11-23 코드·보안 점검: 검색 상위 5개 중 4개만 전달해 5위 정답 근거가 빠지는 문제의 4개/5개 비교)
if os.environ.get("BRAG_OFFICIAL_CONTEXT_K"):
    _k = int(os.environ["BRAG_OFFICIAL_CONTEXT_K"])
    if not 1 <= _k <= CONFIG["retrieval"]["final_k"]:
        raise ValueError(f"BRAG_OFFICIAL_CONTEXT_K 는 1~final_k({CONFIG['retrieval']['final_k']}) 이어야 합니다: {_k}")
    CONFIG["retrieval"]["context_k"] = _k
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
OFFICIAL_DOCUMENT_IDS = {
    "inkjet_ko": "MAN-INKJET-CVT830",
    "laser_ko": "MAN-LASER-CVL2508",
}


@lru_cache(maxsize=1)
def _chunks():
    chunks = load_chunks(CHUNKS_PATH)
    return chunks, {chunk["chunk_id"]: chunk for chunk in chunks}


@lru_cache(maxsize=1)
def _bm25():
    cfg = CONFIG["retrieval"]
    return BM25Retriever(_chunks()[0], cfg["bm25_k1"], cfg["bm25_b"])


def _spec_label_text(chunk: dict) -> str:
    """사양 표의 긴 값·모델 목록 대신 절과 행 제목만 검색할 텍스트로 만든다."""
    lines = (chunk.get("text") or "").splitlines()
    heading = lines[0] if lines else ""
    row_label = lines[1].split("|", 1)[0] if len(lines) > 1 else heading
    section = " ".join(chunk.get("section_path") or [])
    return f"{section} {heading} {row_label}".strip()


def _is_spec_question(question: str) -> bool:
    folded = question.casefold()
    return any(term.casefold() in folded for term in CONFIG["retrieval"]["spec_intent_terms"])


@lru_cache(maxsize=1)
def _spec_bm25():
    cfg = CONFIG["retrieval"]
    markers = cfg["spec_section_markers"]
    chunks = []
    for chunk in _chunks()[0]:
        section = " ".join(chunk.get("section_path") or [])
        if any(marker in section for marker in markers):
            chunks.append({**chunk, "text": _spec_label_text(chunk)})
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"])


@lru_cache(maxsize=1)
def _embedder():
    cfg = CONFIG["embedding"]
    return OpenAIEmbedder(cfg["model"], batch_size=cfg["batch_size"])


def _vector_cache_path() -> Path:
    cfg = CONFIG["embedding"]
    digest = hashlib.sha256(CHUNKS_PATH.read_bytes()).hexdigest()[:16]
    model = cfg["model"].replace("/", "_")
    return ROOT / cfg["cache_dir"] / f"openai_{model}_{digest}.npy"


@lru_cache(maxsize=1)
def _vector():
    return VectorRetriever(_chunks()[0], _embedder(), _vector_cache_path())


@lru_cache(maxsize=1)
def _generator():
    cfg = CONFIG["generation"]
    return OpenAIResponseGenerator(
        cfg["model"],
        reasoning_effort=cfg["reasoning_effort"],
        max_output_tokens=cfg["max_output_tokens"],
        timeout_s=cfg["timeout_s"],
    )


def warmup() -> dict:
    """서버가 요청을 받기 전에 청크·BM25·공식 벡터 색인을 준비한다."""
    times: dict[str, float | bool | int] = {}
    start = time.perf_counter()
    _chunks()
    times["chunks_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    _bm25()
    times["bm25_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    _spec_bm25()
    times["spec_bm25_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    vector = _vector()
    times["vector_ms"] = round((time.perf_counter() - start) * 1000)
    times["vector_from_cache"] = vector.from_cache
    times["vector_count"] = int(vector.matrix.shape[0])
    _generator()
    return times


def _citation(chunk: dict) -> dict:
    return {
        "chunk_id": chunk["chunk_id"],
        "document_id": OFFICIAL_DOCUMENT_IDS[chunk["document_id"]],
        "pdf_page": int(chunk["page_pdf"]),
        "title": chunk.get("title") or None,
        "section": " > ".join(chunk.get("section_path") or []) or None,
        "url": chunk.get("source_url") or None,
    }


def retrieve(question: str, found: dict, trace: Trace) -> list[dict]:
    cfg = CONFIG["retrieval"]
    try:
        _, by_id = _chunks()
        bm25 = _bm25()
        vector = _vector()
    except FileNotFoundError as exc:
        raise RetrievalError(str(exc)) from exc

    documents = documents_for(found["targets"]) if cfg["route_by_document"] else []
    rewritten = strip_models(question) if cfg["strip_models"] and found["targets"] else None
    if rewritten == question or not rewritten:
        rewritten = None
    queries = {"original": question}
    if rewritten:
        queries["rewrite"] = rewritten

    rankings: dict[str, list[dict]] = {}
    for suffix, query in queries.items():
        rankings[f"bm25_{suffix}"] = bm25.search(query, k=cfg["per_retriever_k"], doc_ids=documents)
        rankings[f"vector_{suffix}"] = vector.search(query, k=cfg["per_retriever_k"], doc_ids=documents)
    spec_intent = _is_spec_question(question)
    if spec_intent:
        rankings["bm25_spec_labels"] = _spec_bm25().search(
            rewritten or question, k=cfg["per_retriever_k"], doc_ids=documents
        )
    weights = {"bm25_spec_labels": cfg["spec_label_weight"]} if spec_intent else None
    fused = rrf_fuse(rankings, k=cfg["rrf_k"], weights=weights)
    final = fused[:cfg["final_k"]]
    for rank, item in enumerate(final, 1):
        item["rank"] = rank
        chunk = by_id[item["chunk_id"]]
        item["page_pdf"] = chunk["page_pdf"]
        item["page_pdf_end"] = chunk.get("page_pdf_end", chunk["page_pdf"])

    trace.retrieval = {
        "retriever": "official_hybrid_openai+route" if documents else "official_hybrid_openai",
        "detected_models": found,
        "documents": documents,
        "query_rewrite": {"original": question, "rewritten": rewritten} if rewritten else None,
        "spec_intent": spec_intent,
        "candidates": rankings | {"fused": fused},
        "final_ranking": final,
        "final_context_ids": [item["chunk_id"] for item in final],
    }
    return final


def answer(question: dict, trace: Trace) -> dict:
    text = question["question"]
    found = detect_models(text)
    if found["out_of_scope"] and not found["targets"]:
        generated = _generator().generate(text, [], [], trace)
        return {
            "status": "no_evidence",
            "answer": generated["answer"] or "요청한 제품은 이번 평가 대상 10개 모델에 포함되지 않습니다.",
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    final = retrieve(text, found, trace)
    if not final:
        generated = _generator().generate(text, [], found["targets"], trace)
        return {
            "status": "no_evidence",
            "answer": generated["answer"] or "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    _, by_id = _chunks()
    contexts = [by_id[item["chunk_id"]] for item in final[:CONFIG["retrieval"]["context_k"]]]
    generated = _generator().generate(text, contexts, found["targets"], trace)
    citations = [_citation(contexts[index - 1]) for index in generated["used_evidence"]]
    return {
        "status": generated["status"],
        "answer": generated["answer"],
        "citations": citations,
        # answer_issues: generate.parse_output 이 상태·인용을 정리한 이유 (빈 답, 잘못된 근거 번호, 인용 없는 답 등)
        "meta": {"generator_model": generated["served_model"], "answer_issues": generated.get("issues", []),
                 "context_k": len(contexts)},
    }
