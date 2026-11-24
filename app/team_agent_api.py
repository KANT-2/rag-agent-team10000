
"""RAG League Team Agent API v2 서버.

실행:
    python -m uvicorn app.team_agent_api:app --host 0.0.0.0 --port 8001
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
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

    # 답 문장이 비어 기본 안내 문구를 쓰는 경우는 거부로 표시하고, 그 거부 문구에는 인용을 붙이지 않는다
    # (generate.parse_output 의 empty_answer 정책과 같음. 명시적 no_evidence 의 부정 근거 인용은 그대로 둔다)
    empty_answer = not (result.get("answer") or "").strip()
    response = InvokeResponse(
        answer=(
            "제공된 설명서에서 해당 정보를 확인할 수 없습니다."
            if empty_answer else result["answer"]
        ),
        evidence=[] if empty_answer else [
            Evidence.model_validate(item)
            for item in result.get("citations", [])[:5]
        ],
        abstained=result.get("status") == "no_evidence" or empty_answer,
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


@app.post("/agent/invoke", response_model=InvokeResponse)
async def invoke(request: InvokeRequest) -> InvokeResponse:
    trace = Trace()

    try:
        with request_budget(REQUEST_TIMEOUT_S):
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    answer,
                    {
                        "question": request.question,
                        "question_id": request.request_id,
                    },
                    trace,
                ),
                timeout=REQUEST_TIMEOUT_S,
            )

        return _build_response(result, trace)

    except asyncio.TimeoutError as exc:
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
