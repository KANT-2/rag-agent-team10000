
"""RAG League Team Agent API v2 서버.

실행:
    python -m uvicorn app.team_agent_api:app --host 0.0.0.0 --port 8001
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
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
    DeadlineExceeded,
    answer,
    warmup,
)
from brag.tracing import RetryableError, Trace  # noqa: E402

GENERATION_MODEL = CONFIG["generation"]["model"]
EMBEDDING_MODEL = CONFIG["embedding"]["model"]
REQUEST_TIMEOUT_S = float(CONFIG["server"]["request_timeout_s"])
MAX_RESPONSE_BYTES = int(CONFIG["server"]["max_response_bytes"])
# 파이프라인 마감 = 요청 시작 + REQUEST_TIMEOUT_S - DEADLINE_MARGIN_S. 마감 뒤에는 새 유료 호출을 시작하지 않고,
# 이미 시작한 호출도 마감까지 남은 시간만큼만 기다린다(504 뒤에 뒤늦게 생성 호출이 나가지 않게).
DEADLINE_MARGIN_S = float(CONFIG["server"].get("deadline_margin_s", 3))
# 네트워크·5xx(RetryableError)는 마감까지 이만큼 이상 남았을 때만 1회 재시도한다(발제문: 최대 1회, 시간·비용 포함).
MIN_RETRY_BUDGET_S = float(CONFIG["server"].get("min_retry_budget_s", 10))
# 선택: BRAG_REQUIRE_OFFICIAL_INDEX=1 이면 저장된 공식 벡터 색인이 없을 때 새로 만들지 않고 서버 시작을 멈춘다.
# 기본(설정 안 함)은 예전과 같다: 색인이 없거나 청크와 맞지 않으면 시작할 때 새로 만든다(약 42초, 유료 임베딩).
REQUIRE_INDEX_ON_START = os.environ.get("BRAG_REQUIRE_OFFICIAL_INDEX") in {"1", "true", "True"}
# 응답의 model 이 날짜 붙은 스냅샷 이름(gpt-6-luna-2026-11-01 등)으로 와도 같은 공식 모델로 본다.
_SNAPSHOT_RE = re.compile(r"^-\d{4}-\d{2}-\d{2}$|^-\d{8}$")


def _is_official_model(served: str) -> bool:
    served = served or ""
    return served == GENERATION_MODEL or (
        served.startswith(GENERATION_MODEL) and bool(_SNAPSHOT_RE.match(served[len(GENERATION_MODEL):]))
    )


class InvokeRequest(BaseModel):
    question: str = Field(min_length=1)
    request_id: str = Field(min_length=1)


class Evidence(BaseModel):
    document_id: Literal["MAN-INKJET-CVT830", "MAN-LASER-CVL2508"]
    pdf_page: int | None = None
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
        await asyncio.to_thread(warmup, require_index=REQUIRE_INDEX_ON_START)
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

    if any(not _is_official_model(call["model"]) for call in calls):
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

    abstained = result.get("status") == "no_evidence"
    # 거부 응답에는 근거를 붙이지 않는다. 같은 (문서, 쪽) 근거는 한 번만, 최대 5개.
    evidence, seen = [], set()
    for item in [] if abstained else result.get("citations", []):
        key = (item.get("document_id"), item.get("pdf_page"))
        if key in seen:
            continue
        seen.add(key)
        evidence.append(Evidence.model_validate(item))
    response = InvokeResponse(
        answer=(
            result.get("answer")
            or "제공된 설명서에서 해당 정보를 확인할 수 없습니다."
        ),
        evidence=evidence[:5],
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


def _answer_until(question: dict, trace: Trace) -> dict:
    """trace.deadline 안에서 answer 를 실행한다. RetryableError 는 시간이 충분히 남았을 때만 1회 재시도한다.
    같은 trace 를 써서 두 시도의 실제 사용량이 모두 합산된다(질문 임베딩은 캐시되어 다시 부르지 않는다)."""
    try:
        return answer(question, trace)
    except RetryableError:
        left = trace.seconds_left()
        if left is not None and left < MIN_RETRY_BUDGET_S:
            raise
    return answer(question, trace)


@app.post("/agent/invoke", response_model=InvokeResponse)
async def invoke(request: InvokeRequest) -> InvokeResponse:
    trace = Trace(deadline=time.monotonic() + REQUEST_TIMEOUT_S - DEADLINE_MARGIN_S)

    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                _answer_until,
                {
                    "question": request.question,
                    "question_id": request.request_id,
                },
                trace,
            ),
            timeout=REQUEST_TIMEOUT_S,
        )

        return _build_response(result, trace)

    except (asyncio.TimeoutError, DeadlineExceeded) as exc:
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
