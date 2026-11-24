"""RAG League 공식 평가용 파이프라인.

기존 BGE/Claude 실험 경로를 바꾸지 않고, 공식 모델인 gpt-6-luna와
text-embedding-3-small만 사용하는 별도 진입점을 제공한다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from functools import lru_cache, partial
from pathlib import Path

import yaml

from .context_builder import PageIndex, build_page_contexts, diversify_pages, page_hits, page_of
from .procedure_links import find_procedure_link
from .models import detect_models, documents_for, strip_models
from .openai_models import OpenAIEmbedder, OpenAIResponseGenerator
from .retrieval import BM25Retriever, VectorRetriever, load_chunks, rrf_fuse
from .textproc import hangul_words, query_tokens, tokenize
from .tracing import RetrievalError, Trace

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))
# 실험용: 파일을 고치지 않고 검색 설정을 바꾼다. 예) BRAG_OFFICIAL_RETRIEVAL='{"context_mode": "chunk"}'
# 바뀐 값은 CONFIG 에 들어가므로 run_eval.py 가 남기는 설정 해시(run_meta.json)에도 반영된다.
RETRIEVAL_OVERRIDE = json.loads(os.environ.get("BRAG_OFFICIAL_RETRIEVAL") or "{}")
if not isinstance(RETRIEVAL_OVERRIDE, dict):
    raise ValueError("BRAG_OFFICIAL_RETRIEVAL 은 JSON 객체여야 합니다.")
if set(RETRIEVAL_OVERRIDE) - set(CONFIG["retrieval"]):  # 오타 난 키가 조용히 무시되지 않게
    raise ValueError(f"BRAG_OFFICIAL_RETRIEVAL 에 없는 retrieval 키: {sorted(set(RETRIEVAL_OVERRIDE) - set(CONFIG['retrieval']))}")
CONFIG["retrieval"].update(RETRIEVAL_OVERRIDE)


def _validate_retrieval_config(cfg: dict) -> None:
    """운영 경로에서 타입 혼동과 무효 범위를 조기에 차단한다."""
    positive_ints = {
        "per_retriever_k", "rrf_k", "final_k", "context_k", "context_page_chars",
        "context_hits_per_page", "context_hit_depth",
    }
    for key in positive_ints:
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"retrieval.{key} 는 1 이상의 정수여야 합니다: {value!r}")
    value = cfg["max_chunks_per_page"]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"retrieval.max_chunks_per_page 는 0 이상의 정수여야 합니다: {value!r}")
    if cfg["context_k"] > cfg["final_k"]:
        raise ValueError(
            f"retrieval.context_k 는 final_k({cfg['final_k']}) 이하여야 합니다: {cfg['context_k']}"
        )
    if cfg["context_mode"] not in {"page", "chunk"}:
        raise ValueError(f"retrieval.context_mode 는 page 또는 chunk 여야 합니다: {cfg['context_mode']!r}")

    for key in {
        "context_carry_scope_notes", "route_by_document", "strip_models", "bm25_query_normalize",
        "spec_rows_only", "link_error_procedures",
    }:
        if not isinstance(cfg[key], bool):
            raise ValueError(f"retrieval.{key} 는 boolean 이어야 합니다: {cfg[key]!r}")
    for key in {"bm25_k1", "spec_label_weight", "spec_label_default_weight", "spec_label_procedure_weight"}:
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"retrieval.{key} 는 0 이상의 숫자여야 합니다: {value!r}")
    value = cfg["bm25_b"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError(f"retrieval.bm25_b 는 0~1 숫자여야 합니다: {value!r}")
    for key in {"spec_section_markers", "spec_procedure_patterns", "spec_intent_terms"}:
        value = cfg[key]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"retrieval.{key} 는 문자열 배열이어야 합니다: {value!r}")


_validate_retrieval_config(CONFIG["retrieval"])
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
def _page_index() -> PageIndex:
    """(문서, 쪽) → 그 쪽 청크(읽는 순서). 생성 근거를 쪽 단위로 넓힐 때 쓴다."""
    return PageIndex(_chunks()[0])


def _bm25_kwargs() -> dict:
    """bm25_query_normalize 가 켜져 있으면 질문 쪽만 질문 틀·조사·어미 bigram을 뺀 토큰으로 찾는다(색인은 그대로)."""
    if not CONFIG["retrieval"].get("bm25_query_normalize", False):
        return {}
    vocab = hangul_words(c["text"] for c in _chunks()[0])
    return {"query_tokenizer": partial(query_tokens, vocab=vocab)}


@lru_cache(maxsize=1)
def _bm25():
    cfg = CONFIG["retrieval"]
    return BM25Retriever(_chunks()[0], cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs())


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


def _clean_row_label(label: str) -> str:
    """'소비 전력 (평균)' -> '소비 전력', '컬러/흑백: 해상도' -> '해상도', '인쇄 속도 1 2' -> '인쇄 속도'."""
    label = re.sub(r"\([^)]*\)", " ", label)
    if ":" in label:
        label = label.split(":", 1)[1]
    label = re.sub(r"[0-9.,*•]+", " ", label)
    return re.sub(r"\s+", " ", label).strip()


@lru_cache(maxsize=1)
def _spec_row_label_patterns() -> tuple[re.Pattern, ...]:
    """사양 표 행 제목(청크에서 직접 모음)을 띄어쓰기와 무관하게 찾는 정규식.

    절차 신호를 볼 때 이 부분을 가린다. 예: 행 제목 '인쇄 방법'의 '방법'은 절차 질문 신호가 아니다.
    청크 파일이 없으면(테스트 환경 등) 가리지 않는다.
    """
    try:
        chunks = _chunks()[0]
    except FileNotFoundError:
        return ()
    markers = CONFIG["retrieval"]["spec_section_markers"]
    labels = set()
    for chunk in chunks:
        lines = (chunk.get("text") or "").splitlines()
        if chunk.get("chunk_type") != "table_row" or len(lines) < 2:
            continue
        if not any(marker in " ".join(chunk.get("section_path") or []) for marker in markers):
            continue
        label = re.sub(r"\s", "", _clean_row_label(lines[1].split("|", 1)[0]))
        if len(label) >= 3 and re.search(r"[가-힣]{2}", label):
            labels.add(label)
    return tuple(re.compile(r"\s*".join(map(re.escape, label))) for label in sorted(labels, key=len, reverse=True))


def _is_procedure_question(question: str) -> bool:
    """방법·조치·메시지 대처처럼 절차를 묻는 질문인가 (configs/official.yaml 의 spec_procedure_patterns)."""
    text = question or ""
    for pattern in _spec_row_label_patterns():
        text = pattern.sub(" ", text)
    return any(re.search(p, text) for p in CONFIG["retrieval"]["spec_procedure_patterns"])


def _spec_label_weight(question: str) -> float:
    """사양 행 제목 BM25 신호의 RRF 가중치.

    사양 용어가 있으면 spec_label_weight. 그 밖에는 절차 질문(방법·조치·메시지 대처)이면
    spec_label_procedure_weight(기본 0 = 끔), 아니면 spec_label_default_weight.
    """
    cfg = CONFIG["retrieval"]
    if _is_spec_question(question):
        return float(cfg["spec_label_weight"])
    if cfg.get("spec_procedure_patterns") and _is_procedure_question(question):
        return float(cfg.get("spec_label_procedure_weight", 0.0))
    return float(cfg.get("spec_label_default_weight", 0.0))


@lru_cache(maxsize=1)
def _spec_bm25():
    cfg = CONFIG["retrieval"]
    markers = cfg["spec_section_markers"]
    rows_only = bool(cfg.get("spec_rows_only", False))
    chunks = []
    for chunk in _chunks()[0]:
        section = " ".join(chunk.get("section_path") or [])
        if rows_only and chunk.get("chunk_type") != "table_row":
            continue  # 주석·안내 문장은 행 제목이 없어 첫 줄 전체가 '제목'이 되므로 제외
        if any(marker in section for marker in markers):
            chunks.append({**chunk, "text": _spec_label_text(chunk)})
    return BM25Retriever(chunks, cfg["bm25_k1"], cfg["bm25_b"], **_bm25_kwargs())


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
    times: dict[str, float | bool | int | dict] = {}
    if RETRIEVAL_OVERRIDE:
        times["retrieval_override"] = RETRIEVAL_OVERRIDE  # 운영 서버에서는 비어 있어야 한다
        logging.getLogger(__name__).warning("BRAG_OFFICIAL_RETRIEVAL 로 검색 설정을 덮어썼습니다(실험용): %s", RETRIEVAL_OVERRIDE)
    start = time.perf_counter()
    _chunks()
    times["chunks_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    _bm25()
    times["bm25_ms"] = round((time.perf_counter() - start) * 1000)
    start = time.perf_counter()
    _spec_bm25()
    times["spec_bm25_ms"] = round((time.perf_counter() - start) * 1000)
    _page_index()
    _spec_row_label_patterns()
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


def _citations_for_context(context: dict, by_id: dict[str, dict]) -> list[dict]:
    """쪽 묶음이 실제로 사용한 직접 hit·이어지는 범위 안내를 원본 위치로 인용한다."""
    chunk_ids = context.get("citation_chunk_ids") or [context["chunk_id"]]
    citations = []
    for chunk_id in dict.fromkeys(chunk_ids):
        source = by_id.get(chunk_id)
        if source is None and chunk_id == context["chunk_id"]:
            source = context
        if source is not None:
            citations.append(_citation(source))
    return citations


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
    # 두 질의의 임베딩은 API 한 번에 만든다(질의마다 부르면 OpenAI 왕복이 2번이라 응답 시간이 늘어난다).
    vector_hits = vector.search_many(list(queries.values()), k=cfg["per_retriever_k"], doc_ids=documents)
    for (suffix, query), hits in zip(queries.items(), vector_hits):
        rankings[f"bm25_{suffix}"] = bm25.search(query, k=cfg["per_retriever_k"], doc_ids=documents)
        rankings[f"vector_{suffix}"] = hits
    spec_intent = _is_spec_question(question)
    spec_weight = _spec_label_weight(question)
    if spec_weight > 0:
        rankings["bm25_spec_labels"] = _spec_bm25().search(
            rewritten or question, k=cfg["per_retriever_k"], doc_ids=documents
        )
    weights = {"bm25_spec_labels": spec_weight} if spec_weight > 0 else None
    fused = rrf_fuse(rankings, k=cfg["rrf_k"], weights=weights)
    # Hit@5 는 쪽 단위다. 같은 쪽 청크가 상위 5개를 독차지하지 않게 쪽마다 max_chunks_per_page 개만
    # 앞에 두고 나머지는 순서를 지킨 채 뒤로 미룬다. 각 쪽의 첫 청크 순서는 그대로라 쪽 단위 적중은 줄지 않는다.
    ranked = diversify_pages(fused, by_id, cfg.get("max_chunks_per_page", 0))
    hits = page_hits(fused, by_id, cfg.get("context_hit_depth", 50))
    final = [dict(item) for item in ranked[:cfg["final_k"]]]
    for rank, item in enumerate(final, 1):
        item["rank_before"] = item["rank"]
        item["rank"] = rank
        chunk = by_id[item["chunk_id"]]
        item["page_pdf"] = chunk["page_pdf"]
        item["page_pdf_end"] = chunk.get("page_pdf_end", chunk["page_pdf"])
        # 같은 쪽에서 함께 걸린 청크(원래 RRF 순위 순). 생성 근거를 쪽 단위로 넓힐 때 중심으로 쓴다.
        item["page_hits"] = hits.get(page_of(chunk), [item["chunk_id"]])


    procedure_link = None

    if cfg.get("link_error_procedures", False):
        procedure_link = find_procedure_link(
            question, found["targets"], final,
            fused, by_id, _page_index(),
        )

    if procedure_link:
        linked = dict(procedure_link["candidate"])
        chunk = by_id[linked["chunk_id"]]
        linked["rank_before"] = linked["rank"]
        linked["rank"] = final[-1]["rank"]
        linked["page_pdf"] = chunk["page_pdf"]
        linked["page_pdf_end"] = chunk.get(
            "page_pdf_end", chunk["page_pdf"]
        )
        linked["page_hits"] = list(dict.fromkeys(
            procedure_link["procedure_ids"]
            + hits.get(page_of(chunk), [])
        ))
        final[-1] = linked

    trace.retrieval = {
        "retriever": "official_hybrid_openai+route" if documents else "official_hybrid_openai",
        "detected_models": found,
        "documents": documents,
        "query_rewrite": {"original": question, "rewritten": rewritten} if rewritten else None,
        "spec_intent": spec_intent,
        "spec_label_weight": spec_weight,
        "max_chunks_per_page": cfg.get("max_chunks_per_page", 0),
        "candidates": rankings | {"fused": fused},
        "procedure_link": procedure_link,
        "final_ranking": final,
        "final_context_ids": [item["chunk_id"] for item in final],
    }
    return final


def _contexts(final: list[dict], by_id: dict) -> list[dict]:
    """생성 모델에 줄 근거. context_mode=page 이면 final 의 쪽마다 근거 1개(같은 쪽 행·안내문·각주를
    context_page_chars 글자까지), chunk 이면 예전처럼 청크 그대로. page 묶음의 인용은 직접 hit와
    앞쪽에서 가져온 범위 안내의 원본 청크 위치를 보존한다."""
    cfg = CONFIG["retrieval"]
    selected = final[:cfg["context_k"]]
    if cfg.get("context_mode", "chunk") == "page":
        return build_page_contexts(
            selected, by_id, _page_index(),
            page_chars=cfg.get("context_page_chars", 800),
            max_hits_per_page=cfg.get("context_hits_per_page", 3),
            carry_scope_notes=cfg.get("context_carry_scope_notes", True),
        )
    return [by_id[item["chunk_id"]] for item in selected]


def answer(question: dict, trace: Trace) -> dict:
    text = question["question"]
    found = detect_models(text)
    # 대상 10개 모델이 하나도 없고, 범위 밖 모델(표지에만 있음) 또는 두 PDF 어디에도 없는 모델명만 있으면
    # 다른 모델의 근거로 답하지 않도록 검색 없이 거부한다. 모델명이 아예 없는 질문은 두 PDF 전체를 검색한다.
    if not found["targets"] and (found["out_of_scope"] or found["unknown"]):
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
    contexts = _contexts(final, by_id)
    if trace.retrieval is not None:
        trace.retrieval["final_context_ids"] = [c["chunk_id"] for c in contexts]
        trace.retrieval["context_chunk_ids"] = [c.get("context_chunk_ids", [c["chunk_id"]]) for c in contexts]
        trace.retrieval["citation_chunk_ids"] = [c.get("citation_chunk_ids", [c["chunk_id"]]) for c in contexts]
    generated = _generator().generate(text, contexts, found["targets"], trace)
    citations = []
    for index in generated["used_evidence"]:
        citations.extend(_citations_for_context(contexts[index - 1], by_id))
    citations = list({citation["chunk_id"]: citation for citation in citations}.values())
    return {
        "status": generated["status"],
        "answer": generated["answer"],
        "citations": citations,
        # answer_issues: generate.parse_output 이 상태·인용을 정리한 이유 (빈 답, 잘못된 근거 번호, 인용 없는 답 등)
        "meta": {"generator_model": generated["served_model"], "answer_issues": generated.get("issues", []),
                 "context_k": len(contexts)},
    }
