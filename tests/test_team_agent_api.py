"""RAG League API v2 계약 테스트. 실제 모델 API를 호출하지 않는다."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["BRAG_SKIP_OFFICIAL_WARMUP"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
import app.team_agent_api as _api  # noqa: E402
from app.team_agent_api import app  # noqa: E402

# 테스트가 운영 사용량 로그(logs/usage_calls.jsonl)에 가짜 기록을 남기지 않게 모듈 전체에서 임시 경로로 바꾼다.
# (2026-11-25 장충만 리뷰: 테스트 뒤 실제 로그에 citation-test 등 22행이 생김)
_TMP_LOG_DIR = None
_LOG_PATCH = None


def setUpModule():
    global _TMP_LOG_DIR, _LOG_PATCH
    import tempfile
    _TMP_LOG_DIR = tempfile.TemporaryDirectory()
    _LOG_PATCH = patch.object(_api, "USAGE_LOG", Path(_TMP_LOG_DIR.name) / "usage_calls.jsonl")
    _LOG_PATCH.start()


def tearDownModule():
    _LOG_PATCH.stop()
    _TMP_LOG_DIR.cleanup()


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

    def test_quick_setup_guide_uses_its_official_document_id(self):
        # 공지 #714: 빠른 설정 가이드 인용은 document_id = PDF 파일 이름(QSG-...)으로 낸다.
        def guide_answer(question, trace):
            result = fake_answer(question, trace)
            result["citations"] = [{**result["citations"][0], "document_id": "QSG-INKJET-CVT830", "pdf_page": 3}]
            trace.retrieval = {"final_ranking": [
                {"chunk_id": "inkjet_qsg_ko:p0003:002", "rank": 1}, {"chunk_id": "laser_qsg_ko:p0002:011", "rank": 2},
            ]}
            return result

        with patch("app.team_agent_api.answer", side_effect=guide_answer):
            with TestClient(app) as client:
                response = client.post("/agent/invoke", json={"question": "잉크 채우는 법", "request_id": "r-qsg"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["evidence"][0]["document_id"], "QSG-INKJET-CVT830")
        self.assertEqual(body["evidence"][0]["pdf_page"], 3)
        self.assertEqual(body["retrieved_chunk_ids"], ["QSG-INKJET-CVT830#p3#02", "QSG-LASER-CVL2480#p2#11"])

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



class CitationPriorityRegression(unittest.TestCase):
    """공식 파이프라인과 HTTP 인용 우선순위 회귀 테스트."""

    @staticmethod
    def chunk(document, page, number=1, text="테스트 근거"):
        return {
            "chunk_id": f"{document}:p{page:04d}:{number:03d}",
            "document_id": document,
            "page_pdf": page,
            "chunk_type": "text",
            "text": text,
            "section_path": ["테스트"],
        }

    def invoke(self, anchors, supplements, status="answered",
               answer_text="테스트 답변"):
        from brag import official_pipeline as op
        from unittest.mock import Mock

        chunks = []
        contexts = []

        for i, anchor in enumerate(anchors):
            members = [anchor, *supplements.get(i, [])]
            chunks.extend(members)
            ids = [c["chunk_id"] for c in members]
            contexts.append({
                **anchor,
                "context_chunk_ids": ids,
                "citation_chunk_ids": list(dict.fromkeys(ids)),
            })

        by_id = {c["chunk_id"]: c for c in chunks}
        captured = {}

        def retrieve(question, found, trace):
            final = [
                {"chunk_id": c["chunk_id"], "rank": i}
                for i, c in enumerate(anchors, 1)
            ]
            trace.retrieval = {"final_ranking": final}
            return final

        def generate(question, contexts, targets, trace):
            trace.add_call("gpt-6-luna", 100, 20)
            return {
                "status": status,
                "answer": answer_text,
                "used_evidence": list(range(1, len(contexts) + 1)),
                "served_model": "gpt-6-luna",
            }

        generator = Mock()
        generator.generate.side_effect = generate

        def run_pipeline(question, trace):
            result = op.answer(question, trace)
            captured["result"] = result
            captured["retrieval"] = trace.retrieval
            return result

        config = {
            **op.CONFIG["retrieval"],
            "structured_spec_context": False,
        }

        with (
            patch.dict(op.CONFIG, retrieval=config),
            patch.object(op, "retrieve", side_effect=retrieve),
            patch.object(op, "_chunks", return_value=(chunks, by_id)),
            patch.object(op, "_contexts", return_value=contexts),
            patch.object(op, "_generator", return_value=generator),
            patch("app.team_agent_api.answer", side_effect=run_pipeline),
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/agent/invoke",
                    json={
                        "question": "설정 방법은?",
                        "request_id": "citation-test",
                    },
                )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["usage"]["total_tokens"], 120)
        self.assertLessEqual(len(body["evidence"]), 5)
        generator.generate.assert_called_once()

        return body, captured

    def test_five_anchors_are_not_displaced_by_carried_page(self):
        anchors = [
            self.chunk("laser_ko", page)
            for page in range(101, 106)
        ]
        carried = self.chunk("laser_ko", 100)

        body, captured = self.invoke(anchors, {0: [carried]})

        self.assertEqual(
            [c["pdf_page"] for c in body["evidence"]],
            [101, 102, 103, 104, 105],
        )
        self.assertEqual(
            [c["pdf_page"] for c in captured["result"]["citations"]],
            [101, 102, 103, 104, 105, 100],
        )
        self.assertFalse(body["abstained"])

    def test_remaining_slots_preserve_carried_scope_and_documents(self):
        anchors = [
            self.chunk("laser_ko", 101),
            self.chunk("inkjet_ko", 101),
            self.chunk("laser_ko", 102),
        ]

        same_page = self.chunk("laser_ko", 101, 2)
        scope = self.chunk(
            "laser_ko", 100, text="관련 모델 적용 범위 안내"
        )
        extra = self.chunk("inkjet_ko", 100)
        overflow = self.chunk("laser_ko", 99)

        body, captured = self.invoke(
            anchors,
            {0: [same_page, scope, scope], 1: [extra, overflow]},
        )

        self.assertEqual(
            [(c["document_id"], c["pdf_page"]) for c in body["evidence"]],
            [
                ("MAN-LASER-CVL2508", 101),
                ("MAN-INKJET-CVT830", 101),
                ("MAN-LASER-CVL2508", 102),
                ("MAN-LASER-CVL2508", 100),
                ("MAN-INKJET-CVT830", 100),
            ],
        )

        log = captured["retrieval"]

        self.assertEqual(
            log["final_context_ids"],
            [c["chunk_id"] for c in anchors],
        )
        self.assertIn(scope["chunk_id"], log["context_chunk_ids"][0])
        self.assertIn(scope["chunk_id"], log["citation_chunk_ids"][0])
        self.assertEqual(
            log["citation_chunk_ids"][0].count(scope["chunk_id"]),
            1,
        )

    def test_duplicate_anchor_pages_do_not_consume_slots(self):
        anchors = [
            self.chunk("laser_ko", 101),
            self.chunk("laser_ko", 101, 2),
        ]
        carried = self.chunk("laser_ko", 100)

        body, _ = self.invoke(anchors, {0: [carried]})

        self.assertEqual(
            [c["pdf_page"] for c in body["evidence"]],
            [101, 100],
        )

    def test_empty_answer_drops_evidence(self):
        body, _ = self.invoke(
            [self.chunk("laser_ko", 101)],
            {},
            answer_text="   ",
        )
        self.assertTrue(body["abstained"])
        self.assertEqual(body["evidence"], [])

    def test_no_evidence_preserves_empty_citations(self):
        body, captured = self.invoke(
            [self.chunk("laser_ko", 101)],
            {},
            status="no_evidence",
            answer_text="확인할 수 없습니다.",
        )
        self.assertTrue(body["abstained"])
        self.assertEqual(body["evidence"], [])
        self.assertEqual(captured["result"]["citations"], [])


class UsageCallLog(unittest.TestCase):
    """RAG League 공지(11/25): 호출별 공급자 요청 ID·시각·사용량을 원문 없이 보관한다."""

    def test_log_has_provider_id_time_and_tokens_but_no_text(self):
        import json
        import tempfile
        import app.team_agent_api as api

        def answer_with_id(question, trace):
            out = fake_answer(question, trace)
            trace.calls.clear()
            trace.add_call("gpt-6-luna", 1234, 256, request_id="req_abc", response_id="resp_abc")
            trace.add_call("gpt-6-luna", 10, 5)                       # 공급자 ID가 없는 호출
            trace.add_failed_call("gpt-6-luna", "HTTP 503", "req_fail")  # usage 를 받지 못한 호출
            return out

        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "usage_calls.jsonl"
            with patch.object(api, "USAGE_LOG", log), patch("app.team_agent_api.answer", side_effect=answer_with_id):
                with TestClient(app) as client:
                    response = client.post("/agent/invoke", json={"question": "MFC-L2805DW 전력?", "request_id": "r-9"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["usage"]["total_tokens"], 1234 + 256 + 10 + 5)   # 모든 호출 합산
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            text = log.read_text(encoding="utf-8")
        used, failed = [r for r in rows if r["usage_received"]], [r for r in rows if not r["usage_received"]]
        self.assertEqual([r["provider_request_id"] for r in used], ["req_abc", None])
        self.assertEqual(used[0]["provider_response_id"], "resp_abc")
        self.assertEqual(used[1]["internal_call_id"], "r-9#2")
        self.assertEqual([(r["provider_request_id"], r["reason"]) for r in failed], [("req_fail", "HTTP 503")])
        self.assertTrue(all(r["called_at"] and r["request_id"] == "r-9" for r in rows))
        self.assertEqual(sum(r["total_tokens"] for r in used), 1505)                 # 실패 호출은 합계에 넣지 않음
        self.assertNotIn("전력", text)                                   # 질문·답변 원문은 남기지 않는다
        self.assertNotIn("920", text)


class UsageLogConcurrency(unittest.TestCase):
    """동시 요청의 기록이 섞이거나 빠지지 않는다 (2026-11-25 양성용 리뷰)."""

    def test_parallel_appends_are_complete_and_parseable(self):
        import json
        import tempfile
        from concurrent.futures import ThreadPoolExecutor
        from brag.tracing import Trace

        def write(i):
            trace = Trace()
            trace.add_call("gpt-6-luna", 100 + i, 10, request_id=f"req_{i}_a")
            trace.add_call("gpt-6-luna", 50, 5, request_id=f"req_{i}_b")
            _api._log_usage(f"r-{i}", trace)

        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "usage_calls.jsonl"
            with patch.object(_api, "USAGE_LOG", log):
                with ThreadPoolExecutor(max_workers=16) as pool:
                    list(pool.map(write, range(200)))
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 400)
        self.assertEqual({r["provider_request_id"] for r in rows}, {f"req_{i}_{s}" for i in range(200) for s in "ab"})


class UsageLogAfterTimeout(unittest.TestCase):
    """요청이 시간 초과(504)로 먼저 끝나도, 작업 스레드가 그 뒤에 한 과금 호출까지 기록한다 (2026-11-25 양성용 재리뷰)."""

    def test_calls_after_504_are_logged_when_worker_finishes(self):
        import json
        import tempfile
        import time as _time

        def slow_answer(question, trace):
            _time.sleep(0.2)
            trace.add_call("gpt-6-luna", 300, 20, request_id="req_late")
            trace.add_embedding_call("text-embedding-3-small", 9, 9, request_id="req_emb")
            return {"status": "answered", "answer": "늦은 답", "citations": []}

        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "usage_calls.jsonl"
            with patch.object(_api, "USAGE_LOG", log), patch.object(_api, "REQUEST_TIMEOUT_S", 0.05),                     patch("app.team_agent_api.answer", side_effect=slow_answer):
                with TestClient(app) as client:
                    response = client.post("/agent/invoke", json={"question": "질문", "request_id": "late-1"})
                self.assertEqual(response.status_code, 504)
                deadline = _time.monotonic() + 3
                while not log.exists() and _time.monotonic() < deadline:
                    _time.sleep(0.05)
                rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual({(r["kind"], r["provider_request_id"]) for r in rows},
                         {("generation", "req_late"), ("embedding", "req_emb")})
        self.assertTrue(all(r["request_id"] == "late-1" for r in rows))


if __name__ == "__main__":
    unittest.main()
