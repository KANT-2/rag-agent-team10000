"""공식 경로 응답 견고성 테스트(2026-11-23 제안): 잘린 응답은 다시 묻지 않음, 일시 오류 분류, 설정 시간 예산,
스냅샷 모델명 허용, 거부 응답 근거 제거, 같은 쪽 근거 중복 제거, 재시도 사용량 합산. 실제 API 호출 없음.
마감·재시도 자체의 동작은 tests/test_official_latency.py, tests/test_team_agent_api.py 에서 본다."""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ["BRAG_SKIP_OFFICIAL_WARMUP"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.team_agent_api import app  # noqa: E402
from brag.openai_models import OpenAIResponseGenerator  # noqa: E402
from brag.tracing import GenerationError, RetryableError, Trace  # noqa: E402


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


class FakeStatus(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatus)
OK = {"status": "answered", "answer": "최대 15매입니다.", "used_evidence": [1]}
CTX = [{"title": "x", "page_pdf": 64, "page_label": "58", "section_path": [], "applicable_models": ["DCP-T830DW"],
        "models_source": "section_related_models", "text": "ADF 최대 15매"}]


def response(status="completed", reason=None, payload=OK, model="gpt-6-luna", out_tokens=30):
    return SimpleNamespace(status=status, model=model, incomplete_details=SimpleNamespace(reason=reason),
                           output_text="" if status != "completed" else json.dumps(payload, ensure_ascii=False),
                           usage=SimpleNamespace(input_tokens=500, output_tokens=out_tokens))


class ScriptedClient:
    def __init__(self, results):
        self.results, self.calls = list(results), []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class GeneratorRobustness(unittest.TestCase):
    def make(self, results, **kw):
        client = ScriptedClient(results)
        return OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK, **kw), client

    def test_truncated_response_is_not_asked_again_and_usage_is_kept(self):
        # 규칙상 재시도는 네트워크·5xx 1회뿐이므로 잘린 응답(incomplete)은 다시 묻지 않는다. 과금된 usage 는 남긴다.
        g, client = self.make([response("incomplete", "max_output_tokens", out_tokens=2000)], max_output_tokens=2000)
        trace = Trace()
        with self.assertRaises(GenerationError) as ctx:
            g.generate("q", CTX, [], trace)
        self.assertNotIsInstance(ctx.exception, RetryableError)
        self.assertIn("max_output_tokens", str(ctx.exception))
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(client.calls[0]["max_output_tokens"], 2000)
        self.assertEqual([c["output_tokens"] for c in trace.calls], [2000])

    def test_official_config_token_cap_and_time_budget_fit_the_request_limit(self):
        from brag.official_pipeline import CONFIG
        gen, server = CONFIG["generation"], CONFIG["server"]
        self.assertGreaterEqual(gen["max_output_tokens"], 2000)
        # 첫 시도 생성 제한 + 재시도에 필요한 최소 남은 시간 <= 요청 마감(요청 제한 - 여유)
        self.assertLessEqual(gen["timeout_s"] + server["min_retry_budget_s"],
                             server["request_timeout_s"] - server["deadline_margin_s"])
        self.assertLess(CONFIG["embedding"]["query_timeout_s"], gen["timeout_s"])

    def test_transient_errors_stay_retryable(self):
        for exc in (FakeTimeout(), FakeConnection(), FakeStatus(503)):
            g, _ = self.make([exc])
            with self.assertRaises(RetryableError):
                g.generate("q", CTX, [], Trace())
        g, _ = self.make([FakeStatus(429)])
        with self.assertRaises(GenerationError):
            g.generate("q", CTX, [], Trace())


def ok_answer(question, trace):
    trace.retrieval = {"final_ranking": [{"chunk_id": "laser_ko:p0622:001", "rank": 1}]}
    trace.add_call("gpt-6-luna", 1000, 100)
    return {"status": "answered", "answer": "약 920 W입니다.",
            "citations": [{"document_id": "MAN-LASER-CVL2508", "pdf_page": 622, "title": "t", "section": None, "url": None},
                          {"document_id": "MAN-LASER-CVL2508", "pdf_page": 622, "title": "t", "section": "s", "url": None}]}


class ApiRobustness(unittest.TestCase):
    def post(self, side_effect):
        with patch("app.team_agent_api.answer", side_effect=side_effect):
            with TestClient(app) as client:
                return client.post("/agent/invoke", json={"question": "MFC-L2805DW 전력?", "request_id": "r"})

    def test_retryable_error_is_retried_once_and_usage_includes_both_attempts(self):
        state = {"n": 0}

        def flaky(question, trace):
            state["n"] += 1
            if state["n"] == 1:
                trace.add_call("gpt-6-luna", 700, 0)       # 첫 시도에서 과금된 호출이 있었다고 가정
                raise RetryableError("5xx", stage="generation")
            return ok_answer(question, trace)

        r = self.post(flaky)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(state["n"], 2)
        self.assertEqual(r.json()["usage"]["input_tokens"], 1700)
        self.assertEqual(len(r.json()["evidence"]), 1)          # 같은 (문서, 쪽) 근거는 한 번만

    def test_generation_error_is_not_retried(self):
        state = {"n": 0}

        def bad(question, trace):
            state["n"] += 1
            raise GenerationError("400")
        self.assertEqual(self.post(bad).status_code, 500)
        self.assertEqual(state["n"], 1)

    def test_dated_snapshot_model_name_is_accepted_other_models_are_not(self):
        def snap(question, trace):
            out = ok_answer(question, Trace())
            trace.retrieval = {"final_ranking": []}
            trace.add_call("gpt-6-luna-2026-11-01", 10, 5)
            return out
        self.assertEqual(self.post(snap).status_code, 200)

        def other(question, trace):
            trace.add_call("gpt-6-luna-mini", 10, 5)
            return {"status": "answered", "answer": "x", "citations": []}
        self.assertEqual(self.post(other).status_code, 500)

    def test_abstained_response_carries_no_evidence(self):
        def abstain(question, trace):
            trace.retrieval = {"final_ranking": []}
            trace.add_call("gpt-6-luna", 10, 5)
            return {"status": "no_evidence", "answer": "확인할 수 없습니다.",
                    "citations": [{"document_id": "MAN-INKJET-CVT830", "pdf_page": 64}]}
        body = self.post(abstain).json()
        self.assertTrue(body["abstained"])
        self.assertEqual(body["evidence"], [])


if __name__ == "__main__":
    unittest.main()
