
"""RAG League Team Agent API v2 서버.

실행:
    python -m uvicorn app.team_agent_api:app --host 0.0.0.0 --port 8001
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env", override=False)

from brag.official_pipeline import (  # noqa: E402
    CONFIG,
    OFFICIAL_DOCUMENT_IDS,
    answer,
    warmup,
)
from brag.request_budget import request_budget  # noqa: E402
from brag.tracing import Trace  # noqa: E402

GENERATION_MODEL = CONFIG["generation"]["model"]
EMBEDDING_MODEL = CONFIG["embedding"]["model"]
REQUEST_TIMEOUT_S = float(CONFIG["server"]["request_timeout_s"])
MAX_RESPONSE_BYTES = int(CONFIG["server"]["max_response_bytes"])


class InvokeRequest(BaseModel):
    question: str = Field(min_length=1)
    request_id: str = Field(min_length=1)


class Evidence(BaseModel):
    # 설명서 2종·빠른 설정 가이드 2종(공지 #714·#720) + 제품 브로슈어 2종(공지 #735, retrieval.include_brochure_documents).
    # official_pipeline.OFFICIAL_DOCUMENT_IDS 와 같은 목록이어야 한다(tests/test_brochure_pipeline.py 가 확인).
    document_id: Literal["MAN-INKJET-CVT830", "MAN-LASER-CVL2508", "QSG-INKJET-CVT830", "QSG-LASER-CVL2480",
                         "BRO-INKJET-T830", "BRO-LASER-L2805"]
    pdf_page: int | None = Field(default=None, ge=1)
    title: str | None = None
    section: str | None = None
    url: str | None = None


class Usage(BaseModel):
    model: Literal["gpt-6-luna"]
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    embedding_model: Literal["text-embedding-3-small"]
    cache_hit: bool


class InvokeResponse(BaseModel):
    answer: str = Field(min_length=1)
    evidence: list[Evidence]
    abstained: bool
    retrieved_chunk_ids: list[str]
    usage: Usage


@asynccontextmanager
async def lifespan(_: FastAPI):
    if os.environ.get("BRAG_SKIP_OFFICIAL_WARMUP") not in {"1", "true", "True"}:
        await asyncio.to_thread(warmup)
    yield


app = FastAPI(title="Brother RAG Team Agent", version="2", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    # Portal 규격: health에서는 LLM을 호출하지 않는다.
    return {"status": "ok"}


def _official_chunk_id(chunk_id: str) -> str:
    """내부 청크 ID를 공식 평가용 청크 ID로 변환한다.

    예시:
        laser_ko:p0622:007
        → MAN-LASER-CVL2508#p622#07

        inkjet_ko:p0413:001
        → MAN-INKJET-CVT830#p413#01

        inkjet_qsg_ko:p0003:002   (빠른 설정 가이드, 공지 #714)
        → QSG-INKJET-CVT830#p3#02

        inkjet_bro_ko:p0007:025   (제품 브로슈어, 공지 #735, include_brochure_documents 를 켰을 때)
        → BRO-INKJET-T830#p7#25

    PDF 파싱, 청킹, 검색 결과의 원본 ID는 변경하지 않는다.
    """
    parts = chunk_id.split(":")

    if len(parts) != 3:
        raise ValueError(f"잘못된 청크 ID 형식: {chunk_id}")

    document_alias, page, sequence = parts

    if document_alias not in OFFICIAL_DOCUMENT_IDS:
        raise ValueError(f"알 수 없는 문서 ID: {document_alias}")

    if not page.startswith("p") or not page[1:].isdigit():
        raise ValueError(f"잘못된 페이지 형식: {page}")

    if not sequence.isdigit():
        raise ValueError(f"잘못된 청크 순번: {sequence}")

    official_document_id = OFFICIAL_DOCUMENT_IDS[document_alias]
    pdf_page = int(page[1:])
    chunk_number = int(sequence)

    return f"{official_document_id}#p{pdf_page}#{chunk_number:02d}"


def _build_response(result: dict, trace: Trace) -> InvokeResponse:
    snapshot = trace.snapshot()
    calls = snapshot["calls"]

    if any(call["model"] != GENERATION_MODEL for call in calls):
        raise ValueError("공식 생성 모델이 아닌 호출이 기록되었습니다")

    if any(not call["measured"] for call in calls):
        raise ValueError("추정 토큰은 공식 응답에 사용할 수 없습니다")

    input_tokens = sum(call["input_tokens"] for call in calls)
    output_tokens = sum(call["output_tokens"] for call in calls)
    cache_hit = bool(snapshot["cache_hit"])

    if cache_hit and calls:
        raise ValueError("cache_hit=true 인 응답에는 LLM 호출이 없어야 합니다")

    if not cache_hit and not calls:
        raise ValueError("cache_hit=false 인 정상 응답에는 실제 LLM usage가 필요합니다")

    # 검색 결과를 Trace에서 가져온다.
    retrieval = snapshot["retrieval"] or {}

    # Hit@5 수정:
    # 내부 청크 ID를 공식 문서 ID가 포함된 형식으로 변환한다.
    # 검색 순위와 검색 결과 자체는 변경하지 않는다.
    chunk_ids = [
        _official_chunk_id(item["chunk_id"])
        for item in retrieval.get("final_ranking", [])
    ][:20]

    answer_text = (result.get("answer") or "").strip()
    abstained = result.get("status") == "no_evidence" or not answer_text
    evidence = {}
    if answer_text:
        for item in result.get("citations", []):
            citation = Evidence.model_validate(item)
            location = citation.pdf_page if citation.pdf_page is not None else citation.section
            evidence.setdefault((citation.document_id, location), citation)
            if len(evidence) == 5:
                break
    response = InvokeResponse(
        answer=answer_text or "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
        evidence=list(evidence.values()),
        abstained=abstained,
        retrieved_chunk_ids=chunk_ids,
        usage=Usage(
            model=GENERATION_MODEL,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            embedding_model=EMBEDDING_MODEL,
            cache_hit=cache_hit,
        ),
    )

    payload = json.dumps(
        response.model_dump(),
        ensure_ascii=False,
    ).encode("utf-8")

    if len(payload) > MAX_RESPONSE_BYTES:
        raise ValueError("응답이 64KB 제한을 초과했습니다")

    return response


USAGE_LOG = ROOT / "logs" / "usage_calls.jsonl"
_USAGE_LOG_LOCK = threading.Lock()
LOGGER = logging.getLogger("brag.team_agent_api")


def _warn_vector_fallback(request_id: str, trace: Trace) -> None:
    """질의 임베딩이 실패해 키워드 검색만으로 근거를 찾은 요청(검색 기록의 vector_fallback)을 서버 로그에 경고 한 줄로 알린다
    (2026-11-27). 응답은 정상(HTTP 200)이라 이 줄이 없으면 벡터 채널 없이 답한 것을 알 수 없다. 남기는 것은 요청 ID, 실패한
    임베딩 호출 수, 사유(docs/data_contract.md 6절의 reason 형식)뿐이다. 질문·답변·오류 본문·키는 남기지 않는다.
    임베딩이 성공한 요청은 아무것도 남기지 않는다."""
    snapshot = trace.snapshot()
    retrieval = snapshot["retrieval"]
    if not (isinstance(retrieval, dict) and retrieval.get("vector_fallback")):
        return
    reasons = [call["reason"] for call in snapshot.get("embedding_calls", []) if call.get("reason")]
    LOGGER.warning("vector_fallback request_id=%r failed_embedding_calls=%d reasons=%s",
                   request_id, len(reasons), sorted(set(reasons)))


def _log_usage(request_id: str, trace: Trace) -> None:
    """RAG League 공지(11/25): 호출별 공급자 요청 ID·호출 시각·사용량을 팀이 보관한다.
    범위: 생성 호출(공식 usage 합계 대상), usage 를 받지 못한 생성 호출, 질의 임베딩 호출(합계 대상 아님).
    형식은 docs/data_contract.md 6절. 질문·답변·근거 원문과 키는 남기지 않는다. 기록 실패가 응답을 막지는 않는다."""
    snapshot = trace.snapshot()
    lines = []
    for index, call in enumerate(snapshot["calls"], 1):
        lines.append(json.dumps({
            "request_id": request_id, "call_index": index, "kind": "generation", "usage_received": True,
            "provider_request_id": call.get("request_id"), "provider_response_id": call.get("response_id"),
            "internal_call_id": f"{request_id}#{index}" if not call.get("request_id") else None,
            "called_at": call.get("called_at"), "model": call["model"], "purpose": call.get("purpose"),
            "input_tokens": call["input_tokens"], "output_tokens": call["output_tokens"],
            "total_tokens": call["input_tokens"] + call["output_tokens"],
        }, ensure_ascii=False))
    for index, call in enumerate(snapshot.get("failed_calls", []), 1):
        lines.append(json.dumps({
            "request_id": request_id, "failed_index": index, "kind": "generation", "usage_received": False,
            "provider_request_id": call.get("request_id"),
            "internal_call_id": f"{request_id}#failed{index}",
            "called_at": call.get("called_at"), "model": call["model"], "reason": call.get("reason"),
        }, ensure_ascii=False))
    for index, call in enumerate(snapshot.get("embedding_calls", []), 1):
        lines.append(json.dumps({
            "request_id": request_id, "embedding_index": index, "kind": "embedding",
            "usage_received": call.get("reason") is None,
            "provider_request_id": call.get("request_id"),
            "internal_call_id": f"{request_id}#emb{index}" if not call.get("request_id") else None,
            "called_at": call.get("called_at"), "model": call["model"],
            "input_tokens": call.get("input_tokens"), "total_tokens": call.get("total_tokens"),
            "reason": call.get("reason"),
        }, ensure_ascii=False))
    if not lines:
        return
    try:
        # 동시 요청(async + 스레드)의 기록이 한 줄 안에서 섞이지 않게 잠금 안에서 요청 단위로 한 번에 쓴다.
        with _USAGE_LOG_LOCK:
            USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
            with USAGE_LOG.open("a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
    except OSError:
        pass


@app.post("/agent/invoke", response_model=InvokeResponse)
async def invoke(request: InvokeRequest) -> InvokeResponse:
    trace = Trace(deadline=time.monotonic() + REQUEST_TIMEOUT_S)

    def run_and_log():
        # 사용량 로그는 작업 스레드가 실제로 끝날 때 쓴다. 요청이 시간 초과(504)로 먼저 끝나도
        # 스레드가 그 뒤에 한 과금 호출까지 남기기 위해서다(2026-11-25 양성용 리뷰).
        try:
            return answer(
                {
                    "question": request.question,
                    "question_id": request.request_id,
                },
                trace,
            )
        finally:
            _log_usage(request.request_id, trace)
            _warn_vector_fallback(request.request_id, trace)

    try:
        with request_budget(REQUEST_TIMEOUT_S):
            result = await asyncio.wait_for(
                asyncio.to_thread(run_and_log),
                timeout=REQUEST_TIMEOUT_S,
            )

        return _build_response(result, trace)

    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="agent request timed out",
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        # 비밀·원문·내부 경로를 외부 응답에 노출하지 않는다.
        raise HTTPException(
            status_code=500,
            detail="agent request failed",
        ) from exc

