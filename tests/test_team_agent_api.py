"""RAG League API v2 계약 테스트. 실제 모델 API를 호출하지 않는다."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["BRAG_SKIP_OFFICIAL_WARMUP"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app.team_agent_api import app  # noqa: E402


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

    def test_empty_answer_is_sent_as_abstained(self):
        # 코드·보안 점검: '확인할 수 없다' 기본 문구 + 근거 0개 + abstained=false 가 함께 나가면 안 된다
        def empty_answered(question, trace):
            trace.retrieval = {"final_ranking": [{"chunk_id": "laser_ko:p0622:001", "rank": 1}]}
            trace.add_call("gpt-6-luna", 30, 5)
            # 빈 답에 인용이 붙어 와도 기본 거부 문구에는 인용을 붙이지 않는다 (PR #19 리뷰 3번)
            return {"status": "answered", "answer": "  ", "citations": [{"document_id": "MAN-LASER-CVL2508", "pdf_page": 622}]}

        with patch("app.team_agent_api.answer", side_effect=empty_answered):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "빈 답", "request_id": "r-3"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["abstained"])
        self.assertTrue(body["answer"])
        self.assertEqual(body["evidence"], [])

    def test_abstention_drops_citations_at_api_boundary(self):
        def inconsistent_answer(question, trace):
            result = fake_answer(question, trace)
            return {**result, "status": "no_evidence", "answer": "  "}

        with patch("app.team_agent_api.answer", side_effect=inconsistent_answer):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "질문", "request_id": "r-4"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["abstained"])
        self.assertEqual(response.json()["evidence"], [])
        self.assertTrue(response.json()["answer"].strip())

    def test_nonempty_abstention_preserves_its_citation(self):
        def cited_abstention(question, trace):
            result = fake_abstention(question, trace)
            result["citations"] = [{"document_id": "MAN-LASER-CVL2508", "pdf_page": 622}]
            return result

        with patch("app.team_agent_api.answer", side_effect=cited_abstention):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "질문", "request_id": "r-7"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["abstained"])
        self.assertEqual([item["pdf_page"] for item in response.json()["evidence"]], [622])

    def test_evidence_preserves_distinct_pages(self):
        def duplicate_citations(question, trace):
            result = fake_answer(question, trace)
            first = result["citations"][0]
            result["citations"] = [first] * 5 + [{**first, "pdf_page": 623}]
            return result

        with patch("app.team_agent_api.answer", side_effect=duplicate_citations):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "질문", "request_id": "r-5"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["pdf_page"] for item in response.json()["evidence"]], [622, 623])

    def test_deadline_exhaustion_returns_504(self):
        def exhausted(question, trace):
            trace.deadline = 0
            trace.call_timeout(45)

        with patch("app.team_agent_api.answer", side_effect=exhausted):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "질문", "request_id": "r-6"})
        self.assertEqual(response.status_code, 504)


    def test_request_deadline_returns_504(self):
        with patch(
            "app.team_agent_api.answer",
            side_effect=TimeoutError("Deadline exceeded"),
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/agent/invoke",
                    json={"question": "test", "request_id": "timeout-1"},
                )
        self.assertEqual(response.status_code, 504)


if __name__ == "__main__":
    unittest.main()
