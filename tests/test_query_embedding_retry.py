"""질의 임베딩 한 번 다시 부르기(embedding.query_retries, 2026-11-27) 테스트. 실제 API를 부르지 않는다.

6차 실제 API(565037a)에서 질문 하나의 질의 임베딩이 APIConnectionError 로 실패해 그 질문이 벡터 없이(키워드 검색만으로)
답했다. 지금은 연결 오류·시간 초과·5xx 일 때만 한 번 더 부른다. 실제 OpenAIEmbedder 에 가짜 클라이언트를 넣어
retrieve() 를 돌리고 확인한다.

1. 첫 호출이 성공하면 호출 1번, 기록 1줄, 쉬지 않음, 검색 기록에 vector_retries 없음.
2. 연결 오류 한 번 뒤 성공하면 호출 2번, 두 시도 모두 기록, 벡터 순위를 씀(vector_fallback 아님).
3. 두 번 다 실패하면 지금처럼 키워드 검색으로 이어 감(vector_fallback), 두 시도 모두 기록.
4. 401·403·400·429 는 다시 부르지 않는다(RetrievalError 그대로). 5xx·시간 초과는 다시 부른다. 다시 부른 호출이 API 오류가
   아닌 예외로 실패해도 키워드 검색으로 이어 간다(첫 호출의 그런 예외는 그 전처럼 그대로 올라간다).
5. 남은 질문 시간이 query_timeout_s 의 두 배보다 적으면 다시 부르지 않는다.
6. query_retries 0 이면 그 전과 같다. 설정 값 검사.
7. 질의 임베딩 캐시를 켜도 같은 규칙이고, 실패한 시도는 캐시에 남지 않는다.
8. 공식 API 사용량 로그에 시도마다 한 줄씩 남는다.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("BRAG_SKIP_OFFICIAL_WARMUP", "1")

import numpy as np  # noqa: E402

from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.openai_models import OpenAIEmbedder  # noqa: E402
from brag.retrieval import VectorRetriever  # noqa: E402
from brag.tracing import RetrievalError, Trace  # noqa: E402


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


class FakeStatus(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        self.request_id = f"req_status_{status_code}"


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
    """embeddings.create 를 흉내 낸다. errors 의 예외를 차례로 던지고, 다 쓰면 정상 응답(벡터 = 둘째 청크 쪽)을 준다."""

    def __init__(self, errors=()):
        self.errors = list(errors)
        self.requests = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        if self.errors:
            raise self.errors.pop(0)
        data = [SimpleNamespace(index=i, embedding=[0.0, 1.0]) for i, _ in enumerate(request["input"])]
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

    def __init__(self, errors=(), *, now=100.0, budget=55.0, embedding=None, retrieval=None):
        self.client = FakeClient(errors)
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
    def test_auth_quota_and_bad_request_raise_without_retry(self):
        for status in (400, 401, 403, 404, 429):
            with self.subTest(status=status), Run([FakeStatus(status)]) as run:
                with self.assertRaises(RetrievalError):
                    run.retrieve()
                self.assertEqual(len(run.client.requests), 1)
                run.sleep.assert_not_called()
                self.assertEqual([c["reason"] for c in run.trace.embedding_calls], [f"HTTP {status}"])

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


if __name__ == "__main__":
    unittest.main()
