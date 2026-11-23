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
import threading
import time
from collections import OrderedDict
from functools import lru_cache, partial, wraps
from pathlib import Path

import yaml

from .context_builder import PageIndex, build_page_contexts, diversify_pages, page_hits, page_of
from .models import detect_models, documents_for, strip_models
from .openai_models import OpenAIEmbedder, OpenAIResponseGenerator
from .response_guard import DEFAULT_NO_EVIDENCE, dedupe_citations, finalize
from .retrieval import BM25Retriever, VectorRetriever, load_chunks, rrf_fuse
from .textproc import hangul_words, query_tokens, tokenize
from .tracing import GenerationError, RetrievalError, RetryableError, Trace

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))
# 실험용: 파일을 고치지 않고 검색 설정을 바꾼다. 예) BRAG_OFFICIAL_RETRIEVAL='{"context_mode": "chunk"}'
# 바뀐 값은 CONFIG 에 들어가므로 run_eval.py 가 남기는 설정 해시(run_meta.json)에도 반영된다.
RETRIEVAL_OVERRIDE = json.loads(os.environ.get("BRAG_OFFICIAL_RETRIEVAL") or "{}")
if set(RETRIEVAL_OVERRIDE) - set(CONFIG["retrieval"]):  # 오타 난 키가 조용히 무시되지 않게
    raise ValueError(f"BRAG_OFFICIAL_RETRIEVAL 에 없는 retrieval 키: {sorted(set(RETRIEVAL_OVERRIDE) - set(CONFIG['retrieval']))}")
CONFIG["retrieval"].update(RETRIEVAL_OVERRIDE)
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
OFFICIAL_DOCUMENT_IDS = {
    "inkjet_ko": "MAN-INKJET-CVT830",
    "laser_ko": "MAN-LASER-CVL2508",
}
OUT_OF_SCOPE_MESSAGE = "요청한 제품은 이번 평가 대상 10개 모델에 포함되지 않습니다."

# 처음 만드는 객체(청크·색인·API 클라이언트)는 잠금 안에서 한 번만 만든다.
# functools.lru_cache 는 동시에 들어온 첫 호출들을 막지 않아서, 워밍업 없이 첫 요청이 몰리면
# 같은 색인을 여러 번(벡터 색인이 없으면 유료 임베딩까지 여러 번) 만든다.
_INIT_LOCK = threading.RLock()


def _singleton(fn):
    cached = lru_cache(maxsize=1)(fn)

    @wraps(fn)
    def get():
        with _INIT_LOCK:
            return cached()

    get.cache_clear = cached.cache_clear
    get.cache_info = cached.cache_info
    return get


class DeadlineExceeded(GenerationError):
    """요청 마감이 가까워 새 유료 호출을 시작하지 않았다(서버는 504로 응답)."""


@_singleton
def _chunks():
    chunks = load_chunks(CHUNKS_PATH)
    return chunks, {chunk["chunk_id"]: chunk for chunk in chunks}


@_singleton
def _page_index() -> PageIndex:
    """(문서, 쪽) → 그 쪽 청크(읽는 순서). 생성 근거를 쪽 단위로 넓힐 때 쓴다."""
    return PageIndex(_chunks()[0])


def _bm25_kwargs() -> dict:
    """bm25_query_normalize 가 켜져 있으면 질문 쪽만 질문 틀·조사·어미 bigram을 뺀 토큰으로 찾는다(색인은 그대로)."""
    if not CONFIG["retrieval"].get("bm25_query_normalize", False):
        return {}
    vocab = hangul_words(c["text"] for c in _chunks()[0])
    return {"query_tokenizer": partial(query_tokens, vocab=vocab)}


@_singleton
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


@_singleton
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


@_singleton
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


@_singleton
def _embedder():
    cfg = CONFIG["embedding"]
    return OpenAIEmbedder(cfg["model"], batch_size=cfg["batch_size"])


class QueryEmbeddingCache:
    """질문 임베딩 LRU 캐시. 캐시에 없는 질의만 모아 API 를 한 번 부른다.

    같은 질문의 재시도(서버 1회 재시도, 평가 실행기 재시도)와 같은 질의 문장은 다시 임베딩하지 않는다.
    """

    def __init__(self, embed, size: int = 512):
        self.embed, self.size = embed, int(size)
        self.api_calls = 0
        self._rows: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()

    def __call__(self, texts: list[str], timeout: float | None = None):
        import numpy as np

        found: dict[str, object] = {}
        with self._lock:
            for text in texts:
                if text in self._rows:
                    self._rows.move_to_end(text)
                    found[text] = self._rows[text]
        missing = list(dict.fromkeys(t for t in texts if t not in found))
        if missing:
            vectors = self.embed(missing) if timeout is None else self.embed(missing, timeout=timeout)
            with self._lock:
                self.api_calls += 1
                for text, vector in zip(missing, vectors):
                    found[text] = vector
                    if self.size > 0:
                        self._rows[text] = vector
                        self._rows.move_to_end(text)
                        while len(self._rows) > self.size:
                            self._rows.popitem(last=False)
        return np.stack([found[t] for t in texts])


@_singleton
def _query_encoder() -> QueryEmbeddingCache:
    return QueryEmbeddingCache(_embedder(), CONFIG["embedding"].get("query_cache_size", 512))


def _vector_cache_path() -> Path:
    cfg = CONFIG["embedding"]
    digest = hashlib.sha256(CHUNKS_PATH.read_bytes()).hexdigest()[:16]
    model = cfg["model"].replace("/", "_")
    return ROOT / cfg["cache_dir"] / f"openai_{model}_{digest}.npy"


_VECTOR: dict[str, VectorRetriever] = {}


def _vector(require_index: bool = False) -> VectorRetriever:
    """공식 벡터 검색기. require_index=True 이면 저장된 색인이 없을 때 만들지 않고 FileNotFoundError."""
    with _INIT_LOCK:
        if "retriever" not in _VECTOR:
            _VECTOR["retriever"] = VectorRetriever(
                _chunks()[0], _embedder(), _vector_cache_path(),
                require_cache=require_index, query_encode=_query_encoder(),
            )
        return _VECTOR["retriever"]


_vector.cache_clear = _VECTOR.clear


@_singleton
def _generator():
    cfg = CONFIG["generation"]
    return OpenAIResponseGenerator(
        cfg["model"],
        reasoning_effort=cfg["reasoning_effort"],
        max_output_tokens=cfg["max_output_tokens"],
        timeout_s=cfg["timeout_s"],
    )


def warmup(require_index: bool = False) -> dict:
    """서버가 요청을 받기 전에 청크·BM25·공식 벡터 색인을 준비한다.

    require_index=True(공식 서버에서 BRAG_REQUIRE_OFFICIAL_INDEX=1 일 때): 현재 청크에 맞는 벡터 색인이 없으면
    유료 임베딩으로 새로 만들지 않고 시작을 멈춘다. 기본 False 는 예전과 같다(없으면 새로 만든다).
    """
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
    vector = _vector(require_index=require_index)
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


def _vector_rankings(vector: VectorRetriever, queries: dict[str, str], documents: list[str],
                     trace: Trace) -> tuple[dict[str, list[dict]], str | None]:
    """원문·모델명 뺀 질의의 임베딩을 API 한 번으로 만들어 질의별 벡터 순위를 낸다(예전: 질의마다 1번씩 2번).

    호출 시간 제한은 embedding.query_timeout_s, 요청 마감(trace.deadline)이 있으면 그 안으로 줄인다.
    시간 초과·API 오류이면 fallback_to_bm25 일 때 ({}, 오류 문구)를 돌려준다 → 이번 질문은 BM25 신호만 쓴다.
    """
    emb_cfg = CONFIG["embedding"]
    timeout = float(emb_cfg.get("query_timeout_s", 45))
    left = trace.seconds_left()
    if left is not None:
        timeout = min(timeout, left - float(CONFIG["generation"].get("min_start_s", 2.0)))
        if timeout <= 0.1:
            return {}, "DeadlineExceeded: 임베딩을 시작할 시간이 남지 않음"
    try:
        hits = vector.search_many(list(queries.values()), k=CONFIG["retrieval"]["per_retriever_k"],
                                  doc_ids=documents, timeout=timeout)
    except (RetryableError, RetrievalError) as exc:
        if not emb_cfg.get("fallback_to_bm25", True):
            raise
        return {}, f"{type(exc).__name__}: {str(exc)[:200]}"
    return dict(zip(queries, hits)), None


def retrieve(question: str, found: dict, trace: Trace) -> list[dict]:
    """trace.deadline(공식 서버가 넣는 요청 마감)이 있으면 임베딩 호출 시간을 마감 안으로 줄인다."""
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
    # 원문·모델명 뺀 질의의 임베딩은 API 한 번으로 만든다(_vector_rankings). 순위 목록을 넣는 순서는 예전과 같다.
    vector_hits, vector_error = _vector_rankings(vector, queries, documents, trace)
    for suffix, query in queries.items():
        rankings[f"bm25_{suffix}"] = bm25.search(query, k=cfg["per_retriever_k"], doc_ids=documents)
        if suffix in vector_hits:
            rankings[f"vector_{suffix}"] = vector_hits[suffix]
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

    trace.retrieval = {
        "retriever": "official_hybrid_openai+route" if documents else "official_hybrid_openai",
        "detected_models": found,
        "documents": documents,
        "query_rewrite": {"original": question, "rewritten": rewritten} if rewritten else None,
        "spec_intent": spec_intent,
        "spec_label_weight": spec_weight,
        "vector_error": vector_error,
        "max_chunks_per_page": cfg.get("max_chunks_per_page", 0),
        "candidates": rankings | {"fused": fused},
        "final_ranking": final,
        "final_context_ids": [item["chunk_id"] for item in final],
    }
    return final


def _contexts(final: list[dict], by_id: dict) -> list[dict]:
    """생성 모델에 줄 근거. context_mode=page 이면 final 의 쪽마다 근거 1개(같은 쪽 행·안내문·각주를
    context_page_chars 글자까지), chunk 이면 예전처럼 청크 그대로. 인용은 어느 쪽이든 앵커 청크의 쪽이다."""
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


def _generate(text: str, contexts: list[dict], models: list[str], trace: Trace) -> dict:
    """trace.deadline 이 있으면 남은 시간이 min_start_s 보다 적을 때 호출하지 않고, 호출 시간 제한을 남은 시간으로 줄인다."""
    left = trace.seconds_left()
    if left is None:
        return _generator().generate(text, contexts, models, trace)
    gen_cfg = CONFIG["generation"]
    if left < float(gen_cfg.get("min_start_s", 2.0)):
        raise DeadlineExceeded(f"요청 마감까지 {left:.1f}초 남아 생성 호출을 시작하지 않았습니다")
    return _generator().generate(text, contexts, models, trace, timeout=min(float(gen_cfg["timeout_s"]), left))


def _abstain_text(generated: dict, default: str) -> str:
    """근거 없이 부른 생성 결과의 문장은 모델이 no_evidence 로 답했을 때만 쓴다.
    'answered'면 모델 자체 지식으로 쓴 답일 수 있으므로 기본 안내 문구를 쓴다(abstained=true 와 문장이 어긋나지 않게)."""
    if generated.get("status") == "no_evidence" and (generated.get("answer") or "").strip():
        return generated["answer"].strip()
    return default


def answer(question: dict, trace: Trace) -> dict:
    """trace.deadline 이 있으면(공식 서버) 그 마감 안에서만 외부 호출을 한다. 없으면(평가 실행기) 예전과 같다."""
    text = question["question"]
    found = detect_models(text)
    # 대상 10개 모델이 하나도 없고, 범위 밖 모델(표지에만 있음) 또는 두 PDF 어디에도 없는 모델명만 있으면
    # 다른 모델의 근거로 답하지 않도록 검색 없이 거부한다. 모델명이 아예 없는 질문은 두 PDF 전체를 검색한다.
    if not found["targets"] and (found["out_of_scope"] or found["unknown"]):
        generated = _generate(text, [], [], trace)
        return {
            "status": "no_evidence",
            "answer": _abstain_text(generated, OUT_OF_SCOPE_MESSAGE),
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    final = retrieve(text, found, trace)
    if not final:
        generated = _generate(text, [], found["targets"], trace)
        return {
            "status": "no_evidence",
            "answer": _abstain_text(generated, DEFAULT_NO_EVIDENCE),
            "citations": [],
            "meta": {"generator_model": generated["served_model"]},
        }

    _, by_id = _chunks()
    contexts = _contexts(final, by_id)
    if trace.retrieval is not None:
        trace.retrieval["final_context_ids"] = [c["chunk_id"] for c in contexts]
        trace.retrieval["context_chunk_ids"] = [c.get("context_chunk_ids", [c["chunk_id"]]) for c in contexts]
    generated = _generate(text, contexts, found["targets"], trace)
    # 거부에는 인용을 붙이지 않고, 인용 없는 답에는 답변 글을 가장 잘 뒷받침하는 근거를, 인용이 답변과 전혀 겹치지
    # 않으면 뒷받침하는 근거 1개를 덧붙인다(src/brag/response_guard.py). LLM 을 다시 부르지 않는다.
    result = finalize(generated, contexts, text, _bm25().idf,
                      augment=CONFIG["generation"].get("citation_augment", "unsupported"))
    citations = dedupe_citations([_citation(contexts[index - 1]) for index in result.used])
    return {
        "status": result.status,
        "answer": result.answer,
        "citations": citations,
        "meta": {"generator_model": generated["served_model"], "guard": result.reason},
    }
