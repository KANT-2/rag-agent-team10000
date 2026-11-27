"""파이프라인(검색+생성)과 평가 실행기 사이의 약속.

검색·생성 담당자는 아래 형태의 함수 하나를 만들면 평가 실행기에 연결된다.

    from brag.tracing import Trace, RetryableError, RetrievalError, GenerationError

    def answer(question: dict, trace: Trace) -> dict:
        trace.query_used = "리라이트한 질문 (안 했으면 생략)"
        trace.retrieval = {...}            # docs/data_contract.md 3절의 candidates 형식
        trace.add_call("모델이름", input_tokens=1200, output_tokens=180)   # 생성 API를 부를 때마다
        return {
            "status": "answered",          # 또는 "no_evidence" (근거가 없어 거부)
            "answer": "답변 문장",
            "citations": [{"chunk_id": "...", "document_id": "...", "page_pdf": 41,
                           "page_label": "35", "section": "...", "title": "...", "source_url": "..."}],
        }

오류는 예외로 알린다.
- 네트워크 오류·HTTP 5xx  → RetryableError   (실행기가 시간이 남아 있으면 1회 재시도)
- 임베딩 요청 한도 초과(429) → RateLimitedError (RetryableError 의 하위 클래스. 실행기는 답 전체를 다시 하지 않는다)
- 검색 단계에서 실패       → RetrievalError
- 생성 단계에서 실패       → GenerationError
- 그 밖의 예외             → 실행기가 status "pipeline_error"로 기록 (원인 확인 필요)

trace 에 기록한 호출·토큰은 오류나 시간 초과가 나도 그때까지의 값이 로그에 남는다.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


class RetryableError(Exception):
    """네트워크 오류 또는 HTTP 5xx. 발제문 기준으로 1회만 재시도한다.

    stage 는 "retrieval" 또는 "generation". 재시도 후에도 실패하면 "<stage>_error" 상태가 된다.
    공식 경로의 질의 임베딩은 요청 한도 초과(429)를 아래 RateLimitedError(이 예외의 하위 클래스)로 올린다(2026-11-27,
    openai_models.OpenAIEmbedder). 생성 호출의 429 는 GenerationError 그대로다.
    """

    def __init__(self, message: str = "", stage: str = "generation"):
        super().__init__(message)
        self.stage = stage


class RateLimitedError(RetryableError):
    """질의 임베딩의 요청 한도 초과(HTTP 429, 2026-11-27).

    검색 안에서는 RetryableError 와 같게 다룬다(질의 임베딩 한 번 다시 부르기, 그래도 실패하면 키워드 검색으로 이어 감).
    평가 실행기(runner.run_one)는 이 예외로는 답 전체를 다시 하지 않는다. 발제문 조건(네트워크·5xx 오류만 1회 재시도)을
    429 로 넓히지 않기 위해서다. 상태는 "<stage>_error" 이고, 429 만 있었던 질문의 attempts 는 1 이다(429 를 RetrievalError 로
    올리던 때와 같다).
    """


class RetrievalError(Exception):
    """검색 단계 실패 (색인 없음, 검색기 예외 등)."""


class GenerationError(Exception):
    """생성 단계 실패 (API 4xx, 응답 형식 오류 등)."""


class DeadlineExceeded(TimeoutError):
    """질문의 시간 예산을 사용했다."""


@dataclass
class Trace:
    """질문 1개를 처리하는 동안의 기록. 파이프라인이 채우고 실행기가 읽는다."""

    calls: list[dict] = field(default_factory=list)
    failed_calls: list[dict] = field(default_factory=list)   # usage 를 받지 못한 호출(사유 기록용)
    embedding_calls: list[dict] = field(default_factory=list)  # 질의 임베딩 호출(과금). 공식 usage 합계에는 넣지 않고 로그에만 남김
    retrieval: dict | None = None
    query_used: str | None = None
    cache_hit: bool = False
    deadline: float | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def call_timeout(self, limit: float) -> float:
        """개별 호출 상한과 질문 전체의 남은 시간 중 작은 값을 돌려준다."""
        if self.deadline is None:
            return limit
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise DeadlineExceeded("질문 처리 시간 초과")
        return min(limit, remaining)

    def add_call(self, model: str, input_tokens: int, output_tokens: int,
                 cost_usd: float | None = None, measured: bool = True, purpose: str = "generation",
                 request_id: str | None = None, response_id: str | None = None) -> None:
        """과금되는 모델 호출 1회를 기록한다.

        measured=False 는 API가 토큰 수를 주지 않아 추정한 값이라는 뜻이다.
        cost_usd 를 생략하면 configs/eval.yaml 의 단가로 계산한다.
        request_id 는 공급자 HTTP 요청 ID(OpenAI x-request-id), response_id 는 응답 객체 ID다.
        RAG League 공지(11/25)에 따라 호출 시각과 함께 보관한다.
        """
        with self._lock:
            self.calls.append({
                "model": model, "purpose": purpose,
                "input_tokens": int(input_tokens), "output_tokens": int(output_tokens),
                "cost_usd": cost_usd, "measured": bool(measured),
                "request_id": request_id, "response_id": response_id,
                "called_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })

    def add_embedding_call(self, model: str, input_tokens: int | None, total_tokens: int | None,
                           request_id: str | None = None, reason: str | None = None) -> None:
        """질의 임베딩 호출 1회. 공식 Agent API usage 는 생성 모델(gpt-6-luna) 호출만 합산하므로 여기 따로 둔다.
        reason 이 있으면 usage 를 받지 못한 실패 호출이다(토큰 None)."""
        with self._lock:
            self.embedding_calls.append({
                "model": model, "input_tokens": input_tokens, "total_tokens": total_tokens,
                "request_id": request_id, "reason": reason,
                "called_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })

    def add_failed_call(self, model: str, reason: str, request_id: str | None = None) -> None:
        """usage 를 받지 못한 호출(오류·시간 초과 등)을 사유와 함께 남긴다. 토큰 합계에는 넣지 않는다.
        RAG League 공지(11/25): usage 를 받지 못한 호출은 0으로 보지 말고 누락 사유를 기록한다."""
        with self._lock:
            self.failed_calls.append({
                "model": model, "reason": reason, "request_id": request_id,
                "called_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "calls": [dict(c) for c in self.calls],
                "failed_calls": [dict(c) for c in self.failed_calls],
                "embedding_calls": [dict(c) for c in self.embedding_calls],
                "retrieval": self.retrieval,
                "query_used": self.query_used,
                "cache_hit": self.cache_hit,
            }
