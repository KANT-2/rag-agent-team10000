"""질의 임베딩 한 번 다시 부르기(embedding.query_retries, 2026-11-27) 테스트. 실제 API를 부르지 않는다.

6차 실제 API(565037a)에서 질문 하나의 질의 임베딩이 APIConnectionError 로 실패해 그 질문이 벡터 없이(키워드 검색만으로)
답했다. 그래서 연결 오류·시간 초과·5xx 일 때 한 번 더 부른다. 공식 1차 제출 2회차(2026-11-27, 서버 a4f1a66)에서는
30문항 모두 질의 임베딩이 HTTP 429(요청 한도 초과)로 거절돼 HTTP 500 이 됐다. 그래서 429 도 5xx 처럼 한 번 더 부르고,
그래도 실패하면 키워드 검색으로 이어 간다. 실제 OpenAIEmbedder 에 가짜 클라이언트를 넣어 retrieve() 를 돌리고 확인한다.

1. 첫 호출이 성공하면 호출 1번, 기록 1줄, 쉬지 않음, 검색 기록에 vector_retries 없음.
2. 연결 오류 한 번 뒤 성공하면 호출 2번, 두 시도 모두 기록, 벡터 순위를 씀(vector_fallback 아님).
3. 두 번 다 실패하면 지금처럼 키워드 검색으로 이어 감(vector_fallback), 두 시도 모두 기록.
4. 400·401·403·404·422 는 다시 부르지 않고 키워드 검색으로 넘어가지도 않는다(RetrievalError 그대로). 5xx·시간 초과는
   다시 부른다. 다시 부른 호출이 API 오류가 아닌 예외로 실패해도 키워드 검색으로 이어 간다(첫 호출의 그런 예외는 그 전처럼
   그대로 올라간다).
5. 남은 질문 시간이 query_timeout_s 의 두 배보다 적으면 다시 부르지 않는다.
6. query_retries 0 이면 그 전과 같다. 설정 값 검사.
7. 질의 임베딩 캐시를 켜도 같은 규칙이고, 실패한 시도는 캐시에 남지 않는다.
8. 공식 API 사용량 로그에 시도마다 한 줄씩 남는다.
9. 429(2026-11-27): 한 번 뒤 성공하면 벡터를 쓰고, 두 번 다 429 면 키워드 검색으로 이어 가며(vector_fallback), query_retries 0
   이면 한 번만 부르고 키워드 검색으로 간다. 시간 조건·캐시·사용량 로그 규칙은 5xx 와 같다.
10. 기록 사유: 429 이고 SDK 예외에 짧은 코드가 있으면 "HTTP 429 (rate_limit_exceeded)". 코드가 없거나 형식이 다르면
    (긴 글·빈칸·키처럼 보이는 글) "HTTP 429" 만 남긴다. 오류 메시지 본문은 기록·로그·예외 글 어디에도 남지 않는다.
11. 생성 호출의 429 는 그대로 GenerationError(다시 부르지 않음)이고 기록 사유만 같은 꼴이다.
12. 브로슈어 꼬리 병합: 설명서 벡터 검색이 429 로 키워드 검색에 넘어간 뒤 브로슈어 검색은 임베딩을 다시 부르지 않는다
    (질문당 호출 수: query_retries 1 이면 2번, 0 이면 1번). 공식 API 는 그 질문에 HTTP 200 을 준다.
13. 평가 실행기(brag.runner)는 임베딩 429(RateLimitedError)로는 답 전체를 다시 하지 않는다(attempts 1, 429 를 RetrievalError 로
    올리던 때와 같다). 연결 오류·시간 초과·5xx 가 섞였으면 그 전처럼 한 번 다시 한다.
14. 공식 API 는 키워드 검색만으로 답한 요청(vector_fallback)을 서버 로그에 경고 한 줄로 알린다. 임베딩이 성공하면 남기지 않는다.
15. 다시 부른 호출이 예상 밖 예외로 실패하면 올라가는 오류 글에 그 예외의 글을 옮겨 적지 않고 종류 이름만 적는다
    (평가 기록 error.message 에 응답 본문·키가 남지 않게). 임베더가 상태 코드만 넣어 만든 글은 그대로 남는다.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BRAG_SKIP_OFFICIAL_WARMUP", "1")

import numpy as np  # noqa: E402

from brag import official_pipeline as op  # noqa: E402
from brag import openai_models as om  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.openai_models import OpenAIEmbedder, OpenAIResponseGenerator  # noqa: E402
from brag.retrieval import VectorRetriever  # noqa: E402
from brag.tracing import GenerationError, RateLimitedError, RetrievalError, RetryableError, Trace  # noqa: E402
from test_brochure_pipeline import FakeOpenAI  # noqa: E402
from test_brochure_tail import Q_T830, TAIL, Box  # noqa: E402


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


NO_CODE = object()
SECRET = "sk-fake-SECRETKEY0123456789"   # 가짜 오류 본문에 넣는 키처럼 보이는 글. 기록·로그·예외 글에 나오면 안 된다


class FakeStatus(Exception):
    """SDK 의 APIStatusError 흉내. code 를 주면 exc.code(본문의 짧은 기계 코드)가 생긴다. 오류 메시지와 body 에는 키·조직 ID
    처럼 보이는 글을 넣어 둔다(기록에 새지 않는지 확인용)."""

    def __init__(self, status_code, code=NO_CODE):
        super().__init__(f"HTTP {status_code} - Incorrect API key provided: {SECRET} (organization org-SECRETORG)")
        self.status_code = status_code
        self.request_id = f"req_status_{status_code}"
        self.body = {"message": f"key {SECRET}", "code": None if code is NO_CODE else code}
        if code is not NO_CODE:
            self.code = code


RATE_LIMIT = "rate_limit_exceeded"
REASON_429 = "HTTP 429 (rate_limit_exceeded)"
# 코드로 받아들이면 안 되는 값: 긴 글, 빈칸, 대문자, 키·조직 ID 처럼 보이는 글, 줄바꿈, 문자열이 아닌 값
HOSTILE_CODES = ("x" * 41, "rate limit exceeded", "Rate_Limit_Exceeded", SECRET, "org-SECRETORG", "sk-abc123",
                 "rate_limit_exceeded\n", "rate_limit_exceeded (see https://example.invalid)", "한도_초과", "", None,
                 429, b"rate_limit_exceeded", ["rate_limit_exceeded"])


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatus)

CHUNKS = [
    {"chunk_id": "laser_ko:p0100:001", "document_id": "laser_ko", "page_pdf": 100, "chunk_type": "text",
     "text": "제어판에서 절전 기능을 설정합니다."},
    {"chunk_id": "laser_ko:p0200:001", "document_id": "laser_ko", "page_pdf": 200, "chunk_type": "text",
     "text": "토너 카트리지를 교체합니다."},
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}
QUESTION = "MFC-L2805DW에서 절전 기능을 설정하는 방법은?"


class FakeClient:
    """embeddings.create 를 흉내 낸다. errors 의 예외를 차례로 던지고, 다 쓰면 정상 응답(벡터 = 둘째 청크 쪽)을 준다.
    always 를 주면 errors 를 다 쓴 뒤에도 그 예외를 계속 던진다(임베딩 API 가 내내 거절하는 상황). vector 는 정상 응답의 벡터."""

    def __init__(self, errors=(), *, always=None, vector=(0.0, 1.0)):
        self.errors = list(errors)
        self.always = always
        self.vector = list(vector)
        self.requests = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        if self.errors:
            raise self.errors.pop(0)
        if self.always is not None:
            raise self.always
        data = [SimpleNamespace(index=i, embedding=list(self.vector)) for i, _ in enumerate(request["input"])]
        response = SimpleNamespace(data=data, usage=SimpleNamespace(prompt_tokens=9, total_tokens=9))
        response._request_id = f"req_ok_{len(self.requests)}"
        return response


def vector_index(client) -> VectorRetriever:
    """조각 벡터는 미리 정한 값(첫 청크 [1,0], 둘째 청크 [0,1])으로 만들고, 질의 인코더만 가짜 클라이언트의 OpenAIEmbedder."""
    vector = VectorRetriever(CHUNKS, lambda texts: np.array([[1.0, 0.0], [0.0, 1.0]], dtype="float32")[:len(texts)])
    vector.encode = OpenAIEmbedder("text-embedding-3-small", client=client, sdk=SDK)
    return vector


class Run:
    """op.retrieve 를 가짜 검색 색인으로 돌린다. 시계(time.monotonic)는 now 에 고정, time.sleep 은 기록만 한다."""

    def __init__(self, errors=(), *, now=100.0, budget=55.0, embedding=None, retrieval=None, always=None):
        self.client = FakeClient(errors, always=always)
        self.vector = vector_index(self.client)
        self.bm25 = Mock()
        self.bm25.search.return_value = [{"chunk_id": "laser_ko:p0100:001", "rank": 1, "score": 1.0}]
        self.sleep = Mock()
        self.now, self.budget = now, budget
        self.patches = [
            patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)),
            patch.object(op, "_bm25", return_value=self.bm25),
            patch.object(op, "_vector", return_value=self.vector),
            patch.object(op, "_spec_label_weight", return_value=0),
            patch.object(op, "_use_brochures", return_value=False),
            patch.object(time, "monotonic", return_value=now),
            patch.object(time, "sleep", self.sleep),
            patch.dict(op.CONFIG["embedding"], embedding or {}),
            # 질의 임베딩 캐시는 시험이 켤 때만 쓴다(공식 설정이 2026-11-27 켬으로 바뀜. 꺼 두지 않으면 실제 캐시 파일을 읽는다).
            patch.dict(op.CONFIG["retrieval"], {"query_embedding_cache": False, **(retrieval or {})}),
        ]

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()

    def retrieve(self):
        self.trace = Trace(deadline=self.now + self.budget if self.budget is not None else None)
        self.ranking = op.retrieve(QUESTION, detect_models(QUESTION), self.trace)
        return self.ranking

    @property
    def vector_original(self):
        return self.trace.retrieval["candidates"]["vector_original"]


class FirstCallSucceeds(unittest.TestCase):
    def test_exactly_one_call_and_nothing_else_changes(self):
        with Run() as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 1)
        self.assertEqual(len(run.trace.embedding_calls), 1)
        self.assertIsNone(run.trace.embedding_calls[0]["reason"])
        run.sleep.assert_not_called()
        self.assertFalse(run.trace.retrieval["vector_fallback"])
        self.assertNotIn("vector_retries", run.trace.retrieval)
        self.assertEqual(run.vector_original[0]["chunk_id"], "laser_ko:p0200:001")   # 질의 벡터 [0,1] → 둘째 청크
        request = run.client.requests[0]
        self.assertEqual({k: request[k] for k in ("model", "encoding_format")},
                         {"model": "text-embedding-3-small", "encoding_format": "float"})
        self.assertEqual(request["timeout"], 12)

    def test_first_call_arguments_equal_switch_off(self):
        """첫 호출이 성공하면 다시 부르기를 켜도 끈 것과 요청·순위·기록 모양이 같다."""
        results = {}
        for retries in (0, 1):
            with Run(embedding={"query_retries": retries}) as run:
                ranking = run.retrieve()
            calls = [{k: v for k, v in c.items() if k != "called_at"} for c in run.trace.embedding_calls]
            retrieval = {k: v for k, v in run.trace.retrieval.items()}
            results[retries] = (run.client.requests, ranking, calls, retrieval)
        self.assertEqual(results[0], results[1])


class ConnectionErrorThenSuccess(unittest.TestCase):
    def test_retries_once_uses_vectors_and_logs_both_attempts(self):
        with Run([FakeConnection("connection reset")]) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        self.assertEqual(run.client.requests[0], run.client.requests[1])     # 같은 질의·같은 시간 한도로 다시 부름
        run.sleep.assert_called_once_with(0.5)
        calls = run.trace.embedding_calls
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["reason"], "연결·시간 초과: FakeConnection")
        self.assertIsNone(calls[0]["total_tokens"])
        self.assertIsNone(calls[1]["reason"])
        self.assertEqual((calls[1]["total_tokens"], calls[1]["request_id"]), (9, "req_ok_2"))
        self.assertFalse(run.trace.retrieval["vector_fallback"])
        self.assertEqual(run.trace.retrieval["vector_retries"], 1)
        self.assertEqual(run.vector_original[0]["chunk_id"], "laser_ko:p0200:001")
        self.assertIn("laser_ko:p0200:001", [item["chunk_id"] for item in run.ranking])
        self.assertEqual(run.trace.calls, [])                                # 생성 usage 합계에는 넣지 않는다

    def test_retry_gives_same_ranking_as_first_call_success(self):
        with Run() as ok:
            ok.retrieve()
        with Run([FakeConnection("reset")]) as retried:
            retried.retrieve()
        self.assertEqual(ok.ranking, retried.ranking)
        self.assertEqual(ok.trace.retrieval["candidates"], retried.trace.retrieval["candidates"])

    def test_timeout_and_5xx_are_retried(self):
        for error in (FakeTimeout("slow"), FakeStatus(500), FakeStatus(503)):
            with self.subTest(error=error), Run([error]) as run:
                run.retrieve()
                self.assertEqual(len(run.client.requests), 2)
                self.assertEqual(len(run.trace.embedding_calls), 2)
                self.assertFalse(run.trace.retrieval["vector_fallback"])


class BothAttemptsFail(unittest.TestCase):
    def test_existing_keyword_fallback_after_second_failure(self):
        with Run([FakeConnection("reset"), FakeConnection("reset again")]) as run:
            ranking = run.retrieve()
        self.assertEqual(len(run.client.requests), 2)                        # 한 번만 다시 부른다
        run.sleep.assert_called_once_with(0.5)
        self.assertEqual([c["reason"] for c in run.trace.embedding_calls], ["연결·시간 초과: FakeConnection"] * 2)
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertEqual(run.trace.retrieval["vector_retries"], 1)
        self.assertEqual(run.vector_original, [])
        self.assertEqual([item["chunk_id"] for item in ranking], ["laser_ko:p0100:001"])

    def test_same_fallback_ranking_as_before(self):
        with Run([FakeConnection("a"), FakeConnection("b")]) as new:
            new.retrieve()
        with Run([FakeConnection("a")], embedding={"query_retries": 0}) as old:
            old.retrieve()
        self.assertEqual(new.ranking, old.ranking)
        self.assertEqual(new.trace.retrieval["candidates"], old.trace.retrieval["candidates"])
        self.assertEqual(len(old.client.requests), 1)

    def test_fallback_without_keyword_hits_still_raises(self):
        with Run([FakeConnection("a"), FakeConnection("b")]) as run:
            run.bm25.search.return_value = []
            with self.assertRaises(op.RetryableError):
                run.retrieve()
        self.assertEqual(len(run.client.requests), 2)


class ClientErrorsAreNotRetried(unittest.TestCase):
    def test_auth_and_bad_request_raise_without_retry_or_fallback(self):
        """429 를 뺀 4xx(잘못된 요청·잘못된 키·권한 없음)는 다시 부르지 않고 키워드 검색으로 넘어가지도 않는다(크게 실패).
        코드가 있어도 사유에 붙이지 않는다(붙이는 것은 429 뿐)."""
        for retries in (1, 0):
            for status, code in ((400, NO_CODE), (401, "invalid_api_key"), (403, NO_CODE), (404, "model_not_found"),
                                 (422, NO_CODE)):
                with self.subTest(retries=retries, status=status), \
                        Run([FakeStatus(status, code)], embedding={"query_retries": retries}) as run:
                    with self.assertRaises(RetrievalError) as raised:
                        run.retrieve()
                    self.assertNotIsInstance(raised.exception, RetryableError)
                    self.assertEqual(str(raised.exception), f"OpenAI 임베딩 API 오류 {status}")
                    self.assertEqual(len(run.client.requests), 1)
                    run.sleep.assert_not_called()
                    self.assertEqual([c["reason"] for c in run.trace.embedding_calls], [f"HTTP {status}"])
                    self.assertIsNone(run.trace.retrieval)             # 키워드 검색 결과를 만들지 않았다
                    run.bm25.search.assert_not_called()

    def test_client_error_on_the_retry_keeps_the_keyword_fallback(self):
        """첫 호출이 연결 오류, 다시 부른 호출이 429·401 이면 다시 부르지 않았을 때처럼 키워드 검색으로 이어 간다."""
        for status in (429, 401):
            with self.subTest(status=status), Run([FakeConnection("reset"), FakeStatus(status)]) as run:
                ranking = run.retrieve()
                self.assertEqual(len(run.client.requests), 2)
                self.assertEqual([c["reason"] for c in run.trace.embedding_calls],
                                 ["연결·시간 초과: FakeConnection", f"HTTP {status}"])
                self.assertTrue(run.trace.retrieval["vector_fallback"])
                self.assertEqual([item["chunk_id"] for item in ranking], ["laser_ko:p0100:001"])

    def test_unexpected_error_on_the_retry_keeps_the_keyword_fallback(self):
        """첫 호출이 연결 오류, 다시 부른 호출이 API 오류가 아닌 예외(깨진 응답 본문을 읽다 난 오류 등)여도 다시 부르지
        않았을 때처럼 키워드 검색으로 이어 간다(2026-11-27 리뷰)."""
        for error in (RuntimeError("bad body"), AttributeError("'str' object has no attribute 'data'"),
                      ValueError("Expecting value")):
            with self.subTest(error=type(error).__name__), Run([FakeConnection("reset"), error]) as run:
                ranking = run.retrieve()
                self.assertEqual(len(run.client.requests), 2)
                self.assertTrue(run.trace.retrieval["vector_fallback"])
                self.assertEqual(run.trace.retrieval["vector_retries"], 1)
                self.assertEqual([item["chunk_id"] for item in ranking], ["laser_ko:p0100:001"])

    def test_unexpected_error_on_the_first_call_still_raises(self):
        """첫 호출의 예상 밖 오류는 그 전처럼 그대로 올라간다(다시 부르지 않음)."""
        with Run([RuntimeError("bad body")]) as run:
            with self.assertRaises(RuntimeError):
                run.retrieve()
        self.assertEqual(len(run.client.requests), 1)
        run.sleep.assert_not_called()


class RetryFailureTextStaysOutOfTheRecord(unittest.TestCase):
    """다시 부른 호출이 예상 밖 예외로 실패하고 키워드 검색 결과도 없으면 오류가 평가 기록까지 올라간다. 그 오류 글에는
    예외의 글(응답 본문·키가 들어 있을 수 있다)을 옮겨 적지 않고 종류 이름만 적는다(2026-11-27 PR #69 리뷰)."""

    UNEXPECTED = (RuntimeError, AttributeError, ValueError)

    def raised(self, first, second):
        with Run([first, second]) as run:
            run.bm25.search.return_value = []
            with self.assertRaises(RetryableError) as caught:
                run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        return caught.exception, run

    def test_unexpected_error_after_429_gives_only_its_type_name(self):
        for kind in self.UNEXPECTED:
            with self.subTest(kind=kind.__name__):
                error, _ = self.raised(FakeStatus(429, RATE_LIMIT), kind(f"raw payload: {SECRET}"))
                self.assertIsInstance(error, RateLimitedError)
                self.assertEqual(str(error), f"OpenAI 임베딩 요청 한도 초과 429 (다시 부른 호출: {kind.__name__})")

    def test_unexpected_error_after_connection_error_or_5xx_gives_only_its_type_name(self):
        firsts = ((FakeConnection("reset"), "OpenAI 임베딩 연결 오류: reset"), (FakeStatus(503), "OpenAI 임베딩 서버 오류 503"))
        for first, text in firsts:
            with self.subTest(first=text):
                error, _ = self.raised(first, RuntimeError(f"raw payload: {SECRET}"))
                self.assertNotIsInstance(error, RateLimitedError)
                self.assertEqual(str(error), f"{text} (다시 부른 호출: RuntimeError)")

    def test_status_only_errors_of_the_embedder_keep_their_text(self):
        """OpenAIEmbedder 가 상태 코드만 넣어 만든 글은 그대로 남는다(가짜 SDK 오류의 글에는 키처럼 보이는 글이 들어 있다)."""
        cases = ((FakeConnection("reset"), FakeStatus(401), RetryableError,
                  "OpenAI 임베딩 연결 오류: reset (다시 부른 호출: OpenAI 임베딩 API 오류 401)"),
                 (FakeConnection("reset"), FakeStatus(429, RATE_LIMIT), RetryableError,
                  "OpenAI 임베딩 연결 오류: reset (다시 부른 호출: OpenAI 임베딩 요청 한도 초과 429)"),
                 (FakeStatus(429, RATE_LIMIT), FakeStatus(401), RateLimitedError,
                  "OpenAI 임베딩 요청 한도 초과 429 (다시 부른 호출: OpenAI 임베딩 API 오류 401)"))
        for first, second, kind, text in cases:
            with self.subTest(text=text):
                error, _ = self.raised(first, second)
                self.assertIs(type(error), kind)
                self.assertEqual(str(error), text)
                self.assertNotIn("SECRET", str(error))

    def test_label_takes_text_only_from_status_only_messages(self):
        label = op._retry_failure_label
        self.assertEqual(label(RetrievalError("OpenAI 임베딩 API 오류 401")), "OpenAI 임베딩 API 오류 401")
        self.assertEqual(label(RateLimitedError("OpenAI 임베딩 요청 한도 초과 429", stage="retrieval")),
                         "OpenAI 임베딩 요청 한도 초과 429")
        # 같은 종류의 오류라도 상태 코드만 든 글이 아니면 종류 이름만 쓴다
        self.assertEqual(label(RetrievalError(f"OpenAI 임베딩 API 오류 401 {SECRET}")), "RetrievalError")
        self.assertEqual(label(RetrievalError(f"색인을 읽지 못함: {SECRET}")), "RetrievalError")
        self.assertEqual(label(RetryableError(f"OpenAI 임베딩 연결 오류: {SECRET}", stage="retrieval")), "RetryableError")
        # 우리 오류가 아니면 글이 상태 코드 꼴이어도 종류 이름만 쓴다
        self.assertEqual(label(RuntimeError("OpenAI 임베딩 API 오류 401")), "RuntimeError")
        self.assertEqual(label(KeyError(SECRET)), "KeyError")

    def test_evaluation_record_has_no_text_of_the_unexpected_error(self):
        """429 → 예상 밖 예외 → 키워드 검색 결과 없음: 평가 실행기의 기록 어디에도 예외의 글이 없다."""
        from brag.runner import run_one

        def fn(q, trace):
            op.retrieve(q["question"], detect_models(q["question"]), trace)
            return {"status": "answered", "answer": "답", "citations": []}

        for first, kind, text in ((FakeStatus(429, RATE_LIMIT), "RateLimitedError", "OpenAI 임베딩 요청 한도 초과 429"),
                                  (FakeStatus(503), "RetryableError", "OpenAI 임베딩 서버 오류 503")):
            with self.subTest(first=text):
                # 5xx 는 답 전체를 한 번 다시 하므로(임베딩 호출 4번) 둘째 답 시도에도 같은 두 오류를 준다
                errors = [first, RuntimeError(f"raw payload: {SECRET}"), first, RuntimeError(f"raw payload: {SECRET}")]
                with Run(errors) as run:
                    run.bm25.search.return_value = []
                    record, _ = run_one(fn, {"question_id": "q", "question": QUESTION}, timeout_s=55)
                self.assertEqual(record["status"], "retrieval_error")
                self.assertEqual(record["error"], {"type": kind, "message": f"{text} (다시 부른 호출: RuntimeError)"})
                dumped = json.dumps(record, ensure_ascii=False, default=str)
                self.assertNotIn("SECRET", dumped)
                self.assertNotIn("raw payload", dumped)


class TimeBudget(unittest.TestCase):
    def test_no_retry_when_less_than_two_query_timeouts_left(self):
        # 남은 24.4초 - 쉬는 0.5초 < 2 × 12초 → 다시 부르지 않고 그 전처럼 키워드 검색으로 이어 간다
        with Run([FakeConnection("reset")], budget=24.4) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 1)
        run.sleep.assert_not_called()
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertNotIn("vector_retries", run.trace.retrieval)

    def test_retry_when_enough_time_left_and_timeout_recomputed(self):
        with Run([FakeConnection("reset")], budget=24.5) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        self.assertEqual([r["timeout"] for r in run.client.requests], [12, 12])

    def test_no_deadline_retries_without_timeout_argument(self):
        with Run([FakeConnection("reset")], budget=None) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        self.assertEqual([r.get("timeout") for r in run.client.requests], [None, None])   # 그 전처럼 클라이언트 기본 한도


class SwitchAndValidation(unittest.TestCase):
    def test_zero_retries_is_previous_behaviour(self):
        with Run([FakeConnection("reset")], embedding={"query_retries": 0}) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 1)
        run.sleep.assert_not_called()
        self.assertTrue(run.trace.retrieval["vector_fallback"])

    def test_missing_keys_mean_no_retry(self):
        cfg = {k: v for k, v in op.CONFIG["embedding"].items() if not k.startswith("query_retr")}
        with patch.dict(op.CONFIG, embedding=cfg):
            self.assertEqual(op._query_retry_settings(), (0, 0.0))

    def test_repository_default_is_one_retry_after_half_a_second(self):
        import yaml
        cfg = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))["embedding"]
        self.assertEqual((cfg["query_retries"], cfg["query_retry_delay_s"]), (1, 0.5))

    def test_invalid_values_are_rejected(self):
        for key, value in (("query_retries", 2), ("query_retries", True), ("query_retries", "1"),
                           ("query_retries", -1), ("query_retry_delay_s", 1.5), ("query_retry_delay_s", True),
                           ("query_retry_delay_s", "0.5"), ("query_retry_delay_s", -0.1)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                op._validate_embedding_config({key: value})
        op._validate_embedding_config({"query_retries": 0, "query_retry_delay_s": 0})
        op._validate_embedding_config({"query_retries": 1, "query_retry_delay_s": 1})


class WithQueryEmbeddingCache(unittest.TestCase):
    def test_retry_goes_through_cache_and_failed_attempt_is_not_stored(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(op, "ROOT", Path(tmp)):
            with Run([FakeConnection("reset")], retrieval={"query_embedding_cache": True}) as run:
                run.retrieve()
            self.assertEqual(len(run.client.requests), 2)
            self.assertFalse(run.trace.retrieval["vector_fallback"])
            with Run(retrieval={"query_embedding_cache": True}) as again:   # 저장된 정상 벡터를 쓴다(호출 0)
                again.retrieve()
            self.assertEqual(again.client.requests, [])
            self.assertEqual(again.vector_original, run.vector_original)


class UsageLogRows(unittest.TestCase):
    def test_each_attempt_is_its_own_usage_row(self):
        import app.team_agent_api as api

        with Run([FakeConnection("reset")]) as run:
            run.retrieve()
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "usage_calls.jsonl"
            with patch.object(api, "USAGE_LOG", log):
                api._log_usage("q-1", run.trace)
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["kind"], r["embedding_index"], r["usage_received"]) for r in rows],
                         [("embedding", 1, False), ("embedding", 2, True)])
        self.assertEqual(rows[0]["internal_call_id"], "q-1#emb1")
        self.assertEqual(rows[1]["provider_request_id"], "req_ok_2")


def usage_rows(request_id: str, trace: Trace) -> list[dict]:
    """app.team_agent_api._log_usage 가 logs/usage_calls.jsonl 에 쓰는 줄(임시 파일에 쓰고 읽는다)."""
    import app.team_agent_api as api

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "usage_calls.jsonl"
        with patch.object(api, "USAGE_LOG", log):
            api._log_usage(request_id, trace)
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


class RateLimit429(unittest.TestCase):
    """질의 임베딩의 HTTP 429(요청 한도 초과)는 5xx 처럼 다룬다(2026-11-27 공식 1차 제출 2회차 뒤)."""

    def test_429_then_success_retries_once_uses_vectors_and_logs_both_attempts(self):
        with Run([FakeStatus(429, RATE_LIMIT)]) as run:
            run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        self.assertEqual(run.client.requests[0], run.client.requests[1])     # 같은 질의·같은 시간 한도로 다시 부름
        run.sleep.assert_called_once_with(0.5)
        calls = run.trace.embedding_calls
        self.assertEqual([c["reason"] for c in calls], [REASON_429, None])
        self.assertEqual((calls[0]["total_tokens"], calls[0]["request_id"]), (None, "req_status_429"))
        self.assertEqual((calls[1]["total_tokens"], calls[1]["request_id"]), (9, "req_ok_2"))
        self.assertFalse(run.trace.retrieval["vector_fallback"])
        self.assertEqual(run.trace.retrieval["vector_retries"], 1)
        self.assertEqual(run.vector_original[0]["chunk_id"], "laser_ko:p0200:001")
        self.assertEqual(run.trace.calls, [])                                # 생성 usage 합계에는 넣지 않는다
        with Run() as ok:                                                    # 첫 호출이 성공한 검색과 같은 결과
            ok.retrieve()
        self.assertEqual(run.ranking, ok.ranking)
        self.assertEqual(run.trace.retrieval["candidates"], ok.trace.retrieval["candidates"])

    def test_429_twice_falls_back_to_keyword_search_and_logs_both_attempts(self):
        with Run([FakeStatus(429, RATE_LIMIT), FakeStatus(429, RATE_LIMIT)]) as run:
            ranking = run.retrieve()
        self.assertEqual(len(run.client.requests), 2)                        # 한 번만 다시 부른다
        run.sleep.assert_called_once_with(0.5)
        self.assertEqual([c["reason"] for c in run.trace.embedding_calls], [REASON_429] * 2)
        self.assertEqual([c["request_id"] for c in run.trace.embedding_calls], ["req_status_429"] * 2)
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertEqual(run.trace.retrieval["vector_retries"], 1)
        self.assertEqual(run.vector_original, [])
        self.assertEqual([item["chunk_id"] for item in ranking], ["laser_ko:p0100:001"])   # 근거 목록은 그대로 나온다
        self.assertEqual(run.trace.retrieval["final_context_ids"], ["laser_ko:p0100:001"])
        with Run([FakeConnection("a"), FakeConnection("b")]) as connection:  # 연결 오류의 키워드 검색과 같은 결과
            connection.retrieve()
        self.assertEqual(ranking, connection.ranking)
        self.assertEqual(run.trace.retrieval["candidates"], connection.trace.retrieval["candidates"])

    def test_every_call_429_makes_exactly_two_calls(self):
        with Run(always=FakeStatus(429, RATE_LIMIT)) as run:
            ranking = run.retrieve()
        self.assertEqual(len(run.client.requests), 2)
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertTrue(ranking)

    def test_zero_retries_goes_straight_to_keyword_search_with_one_call(self):
        with Run(always=FakeStatus(429, RATE_LIMIT), embedding={"query_retries": 0}) as run:
            ranking = run.retrieve()
        self.assertEqual(len(run.client.requests), 1)
        run.sleep.assert_not_called()
        self.assertEqual([c["reason"] for c in run.trace.embedding_calls], [REASON_429])
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertNotIn("vector_retries", run.trace.retrieval)
        self.assertEqual([item["chunk_id"] for item in ranking], ["laser_ko:p0100:001"])

    def test_quota_429_is_handled_the_same_and_named_in_the_reason(self):
        with Run(always=FakeStatus(429, "insufficient_quota")) as run:
            ranking = run.retrieve()
        self.assertEqual([c["reason"] for c in run.trace.embedding_calls], ["HTTP 429 (insufficient_quota)"] * 2)
        self.assertTrue(run.trace.retrieval["vector_fallback"])
        self.assertTrue(ranking)

    def test_same_time_budget_rule_as_other_retryable_errors(self):
        # 남은 24.4초 - 쉬는 0.5초 < 2 × 12초 → 다시 부르지 않고 키워드 검색으로 이어 간다
        with Run(always=FakeStatus(429, RATE_LIMIT), budget=24.4) as short:
            short.retrieve()
        self.assertEqual(len(short.client.requests), 1)
        short.sleep.assert_not_called()
        self.assertTrue(short.trace.retrieval["vector_fallback"])
        self.assertNotIn("vector_retries", short.trace.retrieval)
        with Run([FakeStatus(429, RATE_LIMIT)], budget=24.5) as enough:
            enough.retrieve()
        self.assertEqual([r["timeout"] for r in enough.client.requests], [12, 12])
        self.assertFalse(enough.trace.retrieval["vector_fallback"])

    def test_without_keyword_hits_the_failure_is_raised_and_the_error_body_is_not_in_it(self):
        with Run(always=FakeStatus(429, RATE_LIMIT)) as run:
            run.bm25.search.return_value = []
            with self.assertRaises(RetryableError) as raised:
                run.retrieve()
        self.assertEqual(raised.exception.stage, "retrieval")
        self.assertEqual(str(raised.exception), "OpenAI 임베딩 요청 한도 초과 429")
        self.assertNotIn("SECRET", str(raised.exception))
        self.assertEqual(len(run.client.requests), 2)
        self.assertTrue(run.trace.retrieval["vector_fallback"])              # 검색 기록에도 실패가 남는다

    def test_failed_attempts_are_not_stored_in_the_query_embedding_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(op, "ROOT", Path(tmp)):
            with Run(always=FakeStatus(429, RATE_LIMIT), retrieval={"query_embedding_cache": True}) as failed:
                failed.retrieve()
            self.assertEqual(len(failed.client.requests), 2)
            self.assertTrue(failed.trace.retrieval["vector_fallback"])
            with Run(retrieval={"query_embedding_cache": True}) as again:    # 저장된 것이 없어 한 번 부른다
                again.retrieve()
            self.assertEqual(len(again.client.requests), 1)
            self.assertFalse(again.trace.retrieval["vector_fallback"])

    def test_evaluation_runner_does_not_redo_the_whole_answer_for_429(self):
        """평가 실행기(brag.runner)는 연결 오류·시간 초과·5xx(RetryableError)일 때만 답 전체를 한 번 다시 한다(발제문 조건).
        429 가 키워드 검색으로 넘어가면 오류가 올라오지 않고, 키워드 검색 결과도 없어 오류가 올라와도 답 전체를 다시 하지
        않는다(attempts 1, 임베딩 호출 2번. 429 를 RetrievalError 로 올리던 ab1ee56 과 같은 상태·시도 수)."""
        from brag.runner import run_one

        question = {"question_id": "q-429", "question": QUESTION}

        def fn(q, trace):
            op.retrieve(q["question"], detect_models(q["question"]), trace)
            return {"status": "answered", "answer": "답", "citations": []}

        with Run(always=FakeStatus(429, RATE_LIMIT)) as run:
            answered, _ = run_one(fn, question, timeout_s=55)
            self.assertEqual((answered["status"], answered["attempts"]), ("answered", 1))
            self.assertEqual(len(run.client.requests), 2)
            run.bm25.search.return_value = []
            failed, _ = run_one(fn, question, timeout_s=55)
        self.assertEqual((failed["status"], failed["attempts"]), ("retrieval_error", 1))
        self.assertEqual(failed["error"], {"type": "RateLimitedError", "message": "OpenAI 임베딩 요청 한도 초과 429"})
        self.assertEqual([c["reason"] for c in failed["embedding_calls"]], [REASON_429] * 2)   # 답 시도 1번 × 2번
        self.assertEqual(len(run.client.requests), 2 + 2)

    def test_each_429_attempt_is_its_own_usage_row(self):
        with Run([FakeStatus(429, RATE_LIMIT)]) as run:
            run.retrieve()
        rows = usage_rows("q-429", run.trace)
        self.assertEqual([(r["kind"], r["embedding_index"], r["usage_received"], r["reason"]) for r in rows],
                         [("embedding", 1, False, REASON_429), ("embedding", 2, True, None)])
        self.assertEqual([r["provider_request_id"] for r in rows], ["req_status_429", "req_ok_2"])


class RunnerWholeAnswerRetry(unittest.TestCase):
    """평가 실행기의 답 전체 재시도(발제문: 네트워크·5xx 오류만 1회)는 임베딩 429 로 넓어지지 않는다. 키워드 검색 결과도 없어
    검색 오류가 실행기까지 올라온 경우만 본다(키워드 결과가 있으면 오류가 올라오지 않는다)."""

    def run_one(self, errors, always, **embedding):
        from brag.runner import run_one

        def fn(q, trace):
            op.retrieve(q["question"], detect_models(q["question"]), trace)
            return {"status": "answered", "answer": "답", "citations": []}

        with Run(errors, always=always, embedding=embedding) as run:
            run.bm25.search.return_value = []
            record, _ = run_one(fn, {"question_id": "q", "question": QUESTION}, timeout_s=55)
        return record, len(run.client.requests)

    def test_only_network_and_5xx_errors_redo_the_whole_answer(self):
        r429, r503 = FakeStatus(429, RATE_LIMIT), FakeStatus(503)
        cases = [
            # (이름, 차례로 나는 오류, 그 뒤 내내 나는 오류, query_retries, 기대 attempts, 기대 임베딩 호출 수, 기대 오류 종류)
            ("429 뒤 429", [], r429, 1, 1, 2, "RateLimitedError"),
            ("429, 다시 부르지 않음", [], r429, 0, 1, 1, "RateLimitedError"),
            ("429 뒤 401", [r429], FakeStatus(401), 1, 1, 2, "RateLimitedError"),
            ("429 뒤 깨진 응답", [r429], RuntimeError("bad body"), 1, 1, 2, "RateLimitedError"),
            ("429 뒤 503", [r429], r503, 1, 2, 4, "RetryableError"),                   # 5xx 가 있었다 → 한 번 다시
            ("연결 오류 뒤 429", [FakeConnection("reset")], r429, 1, 2, 4, "RateLimitedError"),   # 둘째 답 시도는 429 뿐
            ("503 뒤 503", [], r503, 1, 2, 4, "RetryableError"),                       # 그 전과 같다
            ("연결 오류, 다시 부르지 않음", [], FakeConnection("reset"), 0, 2, 2, "RetryableError"),
        ]
        for name, errors, always, retries, attempts, calls, error_type in cases:
            with self.subTest(name):
                record, requests = self.run_one(errors, always, query_retries=retries)
                self.assertEqual(record["status"], "retrieval_error")
                self.assertEqual((record["attempts"], requests), (attempts, calls))
                self.assertEqual(record["error"]["type"], error_type)
                # 실패한 시도는 모두 남는다. API 오류가 아닌 예외(깨진 응답)는 그 전부터 호출 기록을 만들지 않는다
                rows = calls - 1 if isinstance(always, RuntimeError) else calls
                self.assertEqual(len(record["embedding_calls"]), rows)
                self.assertNotIn("SECRET", json.dumps(record, ensure_ascii=False))

    def test_runner_rule_by_exception_type(self):
        """실행기 규칙만 따로: RateLimitedError 는 다시 하지 않고 stage 로 상태를 정한다. RetryableError 는 그 전처럼 한 번 다시."""
        from brag.runner import run_one

        for error, attempts in ((RateLimitedError("한도", stage="retrieval"), 1), (RetryableError("연결", stage="retrieval"), 2)):
            with self.subTest(type(error).__name__):
                def fn(q, trace, error=error):
                    raise error

                record, _ = run_one(fn, {"question_id": "q", "question": "질문"}, timeout_s=5)
                self.assertEqual((record["status"], record["attempts"]), ("retrieval_error", attempts))

    def test_embedder_raises_the_subclass_only_for_429(self):
        """Trace 없이 부르는 경로(질문 처리 중 조각 색인을 만드는 경우 등)도 429 는 RateLimitedError 라 실행기가 다시 하지 않는다.
        RateLimitedError 는 RetryableError(stage retrieval)이기도 해서 검색 안의 다시 부르기·키워드 검색 대체는 그대로다."""
        for status, limited in ((429, True), (500, False), (503, False)):
            embedder = OpenAIEmbedder("text-embedding-3-small", client=FakeClient(always=FakeStatus(status)), sdk=SDK)
            with self.subTest(status=status), self.assertRaises(RetryableError) as raised:
                embedder(["질의"])
            self.assertEqual(raised.exception.stage, "retrieval")
            self.assertEqual(isinstance(raised.exception, RateLimitedError), limited)
            self.assertNotIsInstance(raised.exception, RetrievalError)


class VectorFallbackWarning(unittest.TestCase):
    """공식 API(app.team_agent_api): 응답만 보면 키워드 검색만으로 답한 것을 알 수 없어 서버 로그에 경고 한 줄을 남긴다."""

    LOGGER = "brag.team_agent_api"

    def test_fallback_is_warned_once_with_request_id_count_and_reasons_only(self):
        import app.team_agent_api as api

        with Run(always=FakeStatus(429, RATE_LIMIT)) as run:
            run.retrieve()
        with self.assertLogs(self.LOGGER, level="WARNING") as logs:
            api._warn_vector_fallback("q-1", run.trace)
        self.assertEqual(logs.output, [f"WARNING:{self.LOGGER}:vector_fallback request_id='q-1' "
                                       f"failed_embedding_calls=2 reasons=['{REASON_429}']"])
        self.assertNotIn("SECRET", logs.output[0])
        self.assertNotIn(QUESTION, logs.output[0])

    def test_connection_error_fallback_is_warned_too(self):
        import app.team_agent_api as api

        with Run([FakeConnection("a"), FakeConnection("b")]) as run:
            run.retrieve()
        with self.assertLogs(self.LOGGER, level="WARNING") as logs:
            api._warn_vector_fallback("q-2", run.trace)
        self.assertIn("failed_embedding_calls=2 reasons=['연결·시간 초과: FakeConnection']", logs.output[0])

    def test_nothing_is_logged_when_the_embedding_succeeds(self):
        """첫 호출 성공, 다시 불러 성공, 검색 전(검색 기록 없음) 모두 경고가 없다."""
        import app.team_agent_api as api

        with Run() as first, Run([FakeStatus(429, RATE_LIMIT)]) as retried:
            first.retrieve()
            retried.retrieve()
        for trace in (first.trace, retried.trace, Trace()):
            with self.assertNoLogs(self.LOGGER, level="WARNING"):
                api._warn_vector_fallback("q-3", trace)


class ReasonSuffix(unittest.TestCase):
    """429 의 기록 사유: 짧은 기계 코드(소문자·숫자·밑줄 1~40자)만 괄호로 붙인다. 본문·헤더는 남기지 않는다."""

    def embedding_reason(self, status, code=NO_CODE) -> str:
        trace = Trace()
        embedder = OpenAIEmbedder("text-embedding-3-small", client=FakeClient([FakeStatus(status, code)]), sdk=SDK)
        with self.assertRaises((RetryableError, RetrievalError)):
            embedder(["질문"], trace=trace)
        self.assertEqual(len(trace.embedding_calls), 1)
        return trace.embedding_calls[0]["reason"]

    def test_valid_code_is_added_in_round_brackets(self):
        for code in ("rate_limit_exceeded", "insufficient_quota", "a", "x" * 40, "tokens_per_min_2"):
            with self.subTest(code=code):
                self.assertEqual(self.embedding_reason(429, code), f"HTTP 429 ({code})")

    def test_missing_code_gives_the_plain_reason(self):
        self.assertEqual(self.embedding_reason(429), "HTTP 429")             # exc.code 속성이 없음
        self.assertEqual(self.embedding_reason(429, None), "HTTP 429")       # SDK 가 code 를 None 으로 둠

    def test_hostile_code_is_dropped(self):
        for code in HOSTILE_CODES:
            with self.subTest(code=code):
                self.assertEqual(self.embedding_reason(429, code), "HTTP 429")
                self.assertEqual(om.http_error_reason(FakeStatus(429, code)), "HTTP 429")

    def test_other_statuses_never_get_a_suffix(self):
        for status in (400, 401, 403, 404, 500, 503):
            with self.subTest(status=status):
                self.assertEqual(self.embedding_reason(status, "invalid_api_key"), f"HTTP {status}")

    def test_error_body_never_reaches_the_trace_or_the_usage_log(self):
        with Run([FakeStatus(429, SECRET), FakeStatus(429, RATE_LIMIT)]) as run:
            run.retrieve()
        self.assertEqual([c["reason"] for c in run.trace.embedding_calls], ["HTTP 429", REASON_429])
        dumped = json.dumps([run.trace.snapshot()["embedding_calls"], usage_rows("q-secret", run.trace)],
                            ensure_ascii=False)
        self.assertNotIn("SECRET", dumped)
        self.assertNotIn("Incorrect API key", dumped)


class Generation429(unittest.TestCase):
    """생성 호출의 429 는 바꾸지 않는다: GenerationError, 다시 부르지 않음. 기록 사유만 임베딩과 같은 꼴이다."""

    def generate(self, error):
        requests = []

        def create(**request):
            requests.append(request)
            raise error

        trace = Trace()
        client = SimpleNamespace(responses=SimpleNamespace(create=create))
        generator = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK)
        with self.assertRaises(Exception) as raised:
            generator.generate("몇 매?", [], [], trace)
        return raised.exception, trace, requests

    def test_429_is_still_a_generation_error_without_retry(self):
        error, trace, requests = self.generate(FakeStatus(429, RATE_LIMIT))
        self.assertIs(type(error), GenerationError)
        self.assertEqual(str(error), "OpenAI 생성 API 오류 429")
        self.assertEqual(len(requests), 1)
        self.assertEqual([(c["reason"], c["request_id"]) for c in trace.failed_calls],
                         [(REASON_429, "req_status_429")])
        self.assertEqual(trace.calls, [])
        rows = usage_rows("q-gen", trace)
        self.assertEqual([(r["kind"], r["usage_received"], r["reason"]) for r in rows],
                         [("generation", False, REASON_429)])
        self.assertNotIn("SECRET", json.dumps(rows, ensure_ascii=False))

    def test_429_reason_suffix_only_for_a_valid_code(self):
        self.assertEqual(self.generate(FakeStatus(429))[1].failed_calls[0]["reason"], "HTTP 429")
        self.assertEqual(self.generate(FakeStatus(429, "insufficient_quota"))[1].failed_calls[0]["reason"],
                         "HTTP 429 (insufficient_quota)")
        for code in HOSTILE_CODES:
            with self.subTest(code=code):
                error, trace, _ = self.generate(FakeStatus(429, code))
                self.assertIs(type(error), GenerationError)
                self.assertEqual(trace.failed_calls[0]["reason"], "HTTP 429")

    def test_other_statuses_are_unchanged(self):
        error, trace, requests = self.generate(FakeStatus(503, "server_error"))
        self.assertIs(type(error), RetryableError)
        self.assertEqual((error.stage, trace.failed_calls[0]["reason"], len(requests)), ("generation", "HTTP 503", 1))
        error, trace, requests = self.generate(FakeStatus(400, "invalid_request_error"))
        self.assertIs(type(error), GenerationError)
        self.assertEqual((trace.failed_calls[0]["reason"], len(requests)), ("HTTP 400", 1))


class FailingOpenAI(FakeOpenAI):
    """생성 호출(responses.create)이 언제나 error 를 내는 가짜 openai 모듈."""

    APIStatusError = FakeStatus

    def __init__(self, error):
        super().__init__()
        self.error = error

    def _create(self, **request):
        self.requests.append(request)
        raise self.error


class Generation429EndToEnd(unittest.TestCase):
    """생성 호출의 429 는 지금도 그대로다(2026-11-27 팀 결정: 생성 다시 부르기는 평가 실행기의 일). 질문이 생성 오류로 끝난다."""

    def test_official_api_answers_http_500_and_logs_the_reason(self):
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        fake = FailingOpenAI(FakeStatus(429, RATE_LIMIT))
        with Box(True, search=TAIL), tempfile.TemporaryDirectory() as logs:
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            log = Path(logs) / "usage_calls.jsonl"
            with patch.object(op, "_generator", return_value=generator), patch.object(api, "USAGE_LOG", log), \
                    patch.dict(os.environ, {"BRAG_SKIP_OFFICIAL_WARMUP": "1"}):
                with TestClient(api.app) as http:
                    response = http.post("/agent/invoke", json={"question": Q_T830, "request_id": "gen-429"})
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "agent request failed"})
        self.assertEqual(len(fake.requests), 1)                              # 생성은 다시 부르지 않는다
        self.assertEqual([(r["kind"], r["usage_received"], r["reason"], r["provider_request_id"]) for r in rows],
                         [("generation", False, REASON_429, "req_status_429")])
        self.assertNotIn("SECRET", json.dumps(rows, ensure_ascii=False) + response.text)

    def test_evaluation_runner_records_generation_error_without_retry(self):
        from brag.runner import run_one

        fake = FailingOpenAI(FakeStatus(429, RATE_LIMIT))
        with Box(True, search=TAIL):
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator):
                record, _ = run_one(op.answer, {"question_id": "gen-429", "question": Q_T830}, timeout_s=55)
        self.assertEqual((record["status"], record["attempts"]), ("generation_error", 1))
        self.assertEqual(record["error"], {"type": "GenerationError", "message": "OpenAI 생성 API 오류 429"})
        self.assertEqual([c["reason"] for c in record["failed_calls"]], [REASON_429])
        self.assertEqual(len(fake.requests), 1)


# 브로슈어 꼬리 병합 시험의 가짜 조각 벡터(test_brochure_pipeline.Encoder)와 같은 9차원: '인쇄'·'속도' 낱말 쪽
TAIL_QUERY_VECTOR = (0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.05)


class BrochureTailAfter429(unittest.TestCase):
    """꼬리 병합(search.merge: tail): 설명서 벡터 검색이 429 로 키워드 검색에 넘어간 뒤 브로슈어 검색은 임베딩을 다시
    부르지 않고(키워드 채널만), 오류를 내지도 실패를 감추지도 않는다."""

    @contextmanager
    def tail(self, client, **embedding):
        """test_brochure_tail.Box(임시 조각 파일, 꼬리 병합 켬)에서 질의 임베딩만 실제 OpenAIEmbedder + 가짜 클라이언트로 바꾼다."""
        with Box(True, search=TAIL), patch.dict(op.CONFIG["embedding"], embedding):
            op._vector()                 # 조각 벡터는 Box 의 가짜 임베딩으로 먼저 만들어 둔다
            op._vector_brochures()
            embedder = OpenAIEmbedder("text-embedding-3-small", client=client, sdk=SDK)
            with patch.object(op._vector(), "encode", embedder), \
                    patch.object(op._vector_brochures(), "encode", embedder):
                yield

    def retrieve(self, client, **embedding):
        with self.tail(client, **embedding), patch.object(time, "sleep") as sleep:
            trace = Trace()
            ranking = op.retrieve(Q_T830, detect_models(Q_T830), trace)
        return ranking, trace, sleep

    def check_keyword_tail(self, ranking, trace):
        r = trace.retrieval
        self.assertTrue(r["vector_fallback"])                                # 실패를 감추지 않는다
        self.assertEqual(r["brochure_merge"], "tail")
        self.assertTrue(r["brochure_tail_ids"])                              # 브로슈어는 키워드 채널로 찾았다
        self.assertEqual(r["brochure_tail_candidates"]["vector_original"], [])
        self.assertTrue(r["brochure_tail_candidates"]["bm25_original"])
        self.assertEqual(r["candidates"]["vector_original"], [])
        self.assertTrue(r["candidates"]["bm25_original"])
        self.assertEqual([item["chunk_id"] for item in ranking][-len(r["brochure_tail_ids"]):], r["brochure_tail_ids"])
        self.assertTrue([item for item in ranking if not item.get("brochure_tail")])   # 설명서 근거도 그대로 있다

    def test_every_call_429_with_one_retry_is_two_calls_per_question(self):
        client = FakeClient(always=FakeStatus(429, RATE_LIMIT))
        ranking, trace, sleep = self.retrieve(client, query_retries=1)
        self.assertEqual(len(client.requests), 2)                            # 설명서 검색의 2번뿐, 브로슈어 검색은 0번
        sleep.assert_called_once_with(0.5)
        self.assertEqual([c["reason"] for c in trace.embedding_calls], [REASON_429] * 2)
        self.assertEqual(trace.retrieval["vector_retries"], 1)
        self.check_keyword_tail(ranking, trace)

    def test_every_call_429_without_retry_is_one_call_per_question(self):
        client = FakeClient(always=FakeStatus(429, RATE_LIMIT))
        ranking, trace, sleep = self.retrieve(client, query_retries=0)
        self.assertEqual(len(client.requests), 1)
        sleep.assert_not_called()
        self.assertEqual([c["reason"] for c in trace.embedding_calls], [REASON_429])
        self.assertNotIn("vector_retries", trace.retrieval)
        self.check_keyword_tail(ranking, trace)

    def test_429_then_success_shares_the_retried_vectors_with_the_brochure_search(self):
        client = FakeClient([FakeStatus(429, RATE_LIMIT)], vector=TAIL_QUERY_VECTOR)
        ranking, trace, _ = self.retrieve(client, query_retries=1)
        self.assertEqual(len(client.requests), 2)                            # 실패 1 + 성공 1, 브로슈어 검색은 그 벡터를 쓴다
        r = trace.retrieval
        self.assertFalse(r["vector_fallback"])
        self.assertEqual(r["vector_retries"], 1)
        self.assertTrue(r["candidates"]["vector_original"])
        self.assertTrue(r["brochure_tail_candidates"]["vector_original"])
        self.assertTrue(ranking)

    def manual_keyword_search_finds_nothing(self):
        """설명서 키워드 검색이 0개를 돌려주게 한다(브로슈어 꼬리 검색은 제 색인을 따로 쓰므로 그대로다)."""
        empty = Mock()
        empty.search.return_value = []
        return patch.object(op, "_bm25", return_value=empty), patch.object(op, "_spec_label_weight", return_value=0)

    def test_brochure_keyword_hits_alone_are_returned_when_the_manual_keyword_search_is_empty(self):
        """리뷰 반영(PR #69): 임베딩이 내내 실패하고 설명서 키워드 결과가 0개여도, 꼬리 병합이 키워드로 찾은 브로슈어 근거가
        있으면 오류로 끝내지 않고 그 근거를 돌려준다. 그 전에는 설명서 목록만 보고 오류를 올렸다(429 면 RateLimitedError)."""
        for status, code in ((429, RATE_LIMIT), (503, NO_CODE)):
            with self.subTest(status=status):
                client = FakeClient(always=FakeStatus(status, code))
                bm25, spec = self.manual_keyword_search_finds_nothing()
                with bm25, spec:
                    ranking, trace, _ = self.retrieve(client, query_retries=1)
                self.assertEqual(len(client.requests), 2)                    # 설명서 검색의 2번뿐
                r = trace.retrieval
                self.assertTrue(r["vector_fallback"])                        # 실패를 감추지 않는다
                self.assertEqual(r["candidates"]["bm25_original"], [])       # 설명서 쪽은 키워드로도 못 찾았다
                self.assertTrue(r["brochure_tail_ids"])
                self.assertEqual([item["chunk_id"] for item in ranking], r["brochure_tail_ids"])
                self.assertTrue(all(item.get("brochure_tail") for item in ranking))
                self.assertEqual(r["final_context_ids"], r["brochure_tail_ids"])

    def test_brochure_keyword_hits_alone_reach_the_generator(self):
        """위 상황에서 답변까지 간다: 생성 호출 1번, 인용은 브로슈어 조각뿐."""
        client = FakeClient(always=FakeStatus(429, RATE_LIMIT))
        fake = FakeOpenAI()
        bm25, spec = self.manual_keyword_search_finds_nothing()
        with self.tail(client, query_retries=1, query_retry_delay_s=0), bm25, spec:
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            trace = Trace()
            with patch.object(op, "_generator", return_value=generator):
                result = op.answer({"question": Q_T830, "question_id": "q"}, trace)
        self.assertEqual(result["status"], "answered")
        self.assertEqual(len(fake.requests), 1)
        self.assertTrue(result["citations"])
        tail_ids = set(trace.retrieval["brochure_tail_ids"])
        self.assertTrue(tail_ids)
        documents = {c["document_id"] for c in result["citations"]}
        self.assertEqual(len(documents), 1)                                  # 브로슈어 한 문서의 조각만 인용한다
        self.assertTrue(tail_ids & {c["chunk_id"] for c in result["citations"]})

    def test_nothing_found_anywhere_still_raises_the_embedding_error(self):
        """설명서 키워드 결과도 브로슈어 꼬리 결과도 없으면 그 전처럼 임베딩 오류로 끝난다(429 면 RateLimitedError)."""
        client = FakeClient(always=FakeStatus(429, RATE_LIMIT))
        bm25, spec = self.manual_keyword_search_finds_nothing()
        with bm25, spec, patch.object(op, "_brochure_tail", return_value=([], {})):
            with self.assertRaises(RateLimitedError):
                self.retrieve(client, query_retries=1)
        self.assertEqual(len(client.requests), 2)

    def test_official_api_answers_http_200_when_every_embedding_call_is_429(self):
        """공식 1차 제출 2회차의 상황(질의 임베딩이 내내 429)을 API 로 흉내 낸다. 그때는 HTTP 500 이었다."""
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        client = FakeClient(always=FakeStatus(429, RATE_LIMIT))
        fake = FakeOpenAI()
        with self.tail(client, query_retries=1, query_retry_delay_s=0), tempfile.TemporaryDirectory() as logs:
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            log = Path(logs) / "usage_calls.jsonl"
            with patch.object(op, "_generator", return_value=generator), patch.object(api, "USAGE_LOG", log), \
                    patch.dict(os.environ, {"BRAG_SKIP_OFFICIAL_WARMUP": "1"}):
                with TestClient(api.app) as http, self.assertLogs("brag.team_agent_api", level="WARNING") as warned:
                    response = http.post("/agent/invoke", json={"question": Q_T830, "request_id": "rate-limit-1"})
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(response.status_code, 200, response.text)
        # 응답에는 표시가 없으므로 서버 로그의 경고 한 줄로 알린다(요청 ID·실패 수·사유뿐, 질문·오류 본문 없음)
        self.assertEqual(warned.output, ["WARNING:brag.team_agent_api:vector_fallback request_id='rate-limit-1' "
                                         f"failed_embedding_calls=2 reasons=['{REASON_429}']"])
        body = response.json()
        self.assertTrue(body["answer"])
        self.assertTrue(body["retrieved_chunk_ids"])
        self.assertEqual(len(client.requests), 2)
        self.assertTrue(fake.requests)                                       # 생성 호출까지 갔다
        embedding = [r for r in rows if r["kind"] == "embedding"]
        self.assertEqual([(r["embedding_index"], r["usage_received"], r["reason"]) for r in embedding],
                         [(1, False, REASON_429), (2, False, REASON_429)])
        self.assertTrue([r for r in rows if r["kind"] == "generation" and r["usage_received"]])
        self.assertNotIn("SECRET", json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
