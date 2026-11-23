"""RAG League API v2 계약 테스트. 실제 모델 API를 호출하지 않는다."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["BRAG_SKIP_OFFICIAL_WARMUP"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app import team_agent_api as api  # noqa: E402
from app.team_agent_api import app  # noqa: E402
from brag.official_pipeline import DeadlineExceeded  # noqa: E402
from brag.tracing import RetryableError  # noqa: E402


def fake_answer(question, trace):
    trace.retrieval = {
        "final_ranking": [
            {"chunk_id": "laser_ko:p0622:001", "rank": 1},
            {"chunk_id": "laser_ko:p0621:003", "rank": 2},
        ]
    }
    trace.add_call("gpt-6-luna", 1234, 256)
    return {
        "status": "answered",
        "answer": "피크 소비 전력은 약 920 W입니다.",
        "citations": [{
            "document_id": "MAN-LASER-CVL2508",
            "pdf_page": 622,
            "title": "소비 전력",
            "section": None,
            "url": None,
        }],
    }


def fake_abstention(question, trace):
    trace.retrieval = {"final_ranking": []}
    trace.add_call("gpt-6-luna", 40, 12)
    return {
        "status": "no_evidence",
        "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
        "citations": [],
    }


class TeamAgentContract(unittest.TestCase):
    def test_health(self):
        with TestClient(app) as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_invoke_v2_contract(self):
        with patch("app.team_agent_api.answer", side_effect=fake_answer):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "MFC-L2805DW 전력?", "request_id": "r-1"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["evidence"][0]["document_id"], "MAN-LASER-CVL2508")
        self.assertFalse(body["abstained"])
        self.assertEqual(body["retrieved_chunk_ids"][0], "MAN-LASER-CVL2508#p622#01")
        self.assertEqual(body["usage"], {
            "model": "gpt-6-luna",
            "input_tokens": 1234,
            "output_tokens": 256,
            "total_tokens": 1490,
            "embedding_model": "text-embedding-3-small",
            "cache_hit": False,
        })

    def test_invalid_request_is_422(self):
        with TestClient(app) as client:
            response = client.post("/agent/invoke", json={"question": "", "request_id": "r-1"})
        self.assertEqual(response.status_code, 422)

    def test_abstention_still_has_actual_usage(self):
        with patch("app.team_agent_api.answer", side_effect=fake_abstention):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "근거 없는 질문", "request_id": "r-2"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["abstained"])
        self.assertEqual(body["evidence"], [])
        self.assertEqual(body["usage"]["total_tokens"], 52)


class TeamAgentDeadlineAndRetry(unittest.TestCase):
    """요청 마감과 1회 재시도. 실제 모델 API를 호출하지 않는다."""

    def _post(self):
        with TestClient(app) as client:
            return client.post("/agent/invoke", json={"question": "MFC-L2805DW 전력?", "request_id": "r-9"})

    def test_answer_gets_a_deadline_inside_the_request_timeout(self):
        seen = []

        def capture(question, trace):
            seen.append(trace.seconds_left())
            return fake_answer(question, trace)

        with patch("app.team_agent_api.answer", side_effect=capture):
            response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(seen[0], api.REQUEST_TIMEOUT_S - api.DEADLINE_MARGIN_S)
        self.assertGreater(seen[0], api.REQUEST_TIMEOUT_S - api.DEADLINE_MARGIN_S - 5)

    def test_retryable_error_is_retried_once(self):
        calls = []

        def flaky(question, trace):
            calls.append(1)
            if len(calls) == 1:
                raise RetryableError("OpenAI 생성 서버 오류 503", stage="generation")
            return fake_answer(question, trace)

        with patch("app.team_agent_api.answer", side_effect=flaky):
            response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(calls), 2)

    def test_no_retry_when_too_little_time_is_left(self):
        calls = []

        def always_fail(question, trace):
            calls.append(1)
            raise RetryableError("연결 오류", stage="generation")

        with patch("app.team_agent_api.answer", side_effect=always_fail), \
                patch.object(api, "MIN_RETRY_BUDGET_S", 10_000):
            response = self._post()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(calls), 1)

    def test_second_failure_is_not_retried_again(self):
        calls = []

        def always_fail(question, trace):
            calls.append(1)
            raise RetryableError("연결 오류", stage="generation")

        with patch("app.team_agent_api.answer", side_effect=always_fail):
            response = self._post()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(calls), 2)

    def test_deadline_exceeded_is_504(self):
        with patch("app.team_agent_api.answer", side_effect=DeadlineExceeded("마감")):
            response = self._post()
        self.assertEqual(response.status_code, 504)


if __name__ == "__main__":
    unittest.main()
