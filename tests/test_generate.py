"""답변 생성 테스트 (실제 API 호출 없음: 가짜 SDK/클라이언트). 실행: python -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.generate import ClaudeGenerator, ExtractiveGenerator, build_prompt, parse_output  # noqa: E402
from brag.tracing import GenerationError, RetryableError, Trace  # noqa: E402

CTX = [
    {"title": "잉크젯 설명서", "page_pdf": 64, "page_label": "58", "section_path": ["문서 공급", "ADF"],
     "applicable_models": ["DCP-T730DW", "DCP-T830DW"], "models_source": "section_related_models",
     "text": "자동 문서 공급장치(ADF)에 문서를 넣습니다.\nADF는 최대 20매까지 넣을 수 있습니다. 문서를 넣으십시오."},
    {"title": "잉크젯 설명서", "page_pdf": 458, "page_label": "452", "section_path": ["부록", "사양"],
     "applicable_models": ["DCP-T530DW", "DCP-T730DW"], "models_source": "document_default", "text": "사양\n무게 7.2kg"},
]


# ---- 가짜 Anthropic SDK -------------------------------------------------
class FakeStatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code, self.message = status_code, f"status {status_code}"


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


FAKE_SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatusError)


def response(payload, stop="end_turn", model="claude-opus-5-5"):
    return SimpleNamespace(
        model=model, stop_reason=stop, stop_details=None,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=json.dumps(payload, ensure_ascii=False))],
        usage=SimpleNamespace(input_tokens=1000, output_tokens=120, cache_read_input_tokens=0, cache_creation_input_tokens=0))


class FakeClient:
    def __init__(self, result):
        self.result, self.calls = result, []
        self.messages = SimpleNamespace(create=self._create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create_beta))

    def _do(self, kind, kwargs):
        self.calls.append((kind, kwargs))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def _create(self, **kw):
        return self._do("plain", kw)

    def _create_beta(self, **kw):
        return self._do("beta", kw)


def gen(result, model="claude-opus-5-5"):
    client = FakeClient(result)
    return ClaudeGenerator(model, client=client, sdk=FAKE_SDK), client


class Prompt(unittest.TestCase):
    def test_prompt_shows_models_and_order(self):
        p = build_prompt("DCP-T530DW ADF 되나요?", CTX, ["DCP-T530DW"])
        self.assertIn("질문에서 인식한 모델: DCP-T530DW", p)
        self.assertIn("[근거 1]", p)
        self.assertIn("적용 모델: DCP-T730DW, DCP-T830DW", p)
        self.assertIn("문서 전체 모델로 둠", p)  # document_default 경고
        self.assertLess(p.index("[근거 1]"), p.index("[근거 2]"))

    def test_parse_output(self):
        out = parse_output('{"status": "answered", "answer": " 됩니다 ", "used_evidence": [1, 9, 1]}', 2)
        self.assertEqual(out, {"status": "answered", "answer": "됩니다", "used_evidence": [1],
                               "issues": ["invalid_evidence_dropped"]})  # 범위 밖 번호 9를 버렸다는 기록
        with self.assertRaises(GenerationError):
            parse_output("not json", 2)
        with self.assertRaises(GenerationError):
            parse_output('{"status": "maybe", "answer": "x", "used_evidence": []}', 2)


class Claude(unittest.TestCase):
    def test_success_records_tokens_and_uses_fallbacks_for_opus(self):
        g, client = gen(response({"status": "answered", "answer": "불가", "used_evidence": [1]}))
        t = Trace()
        out = g.generate("DCP-T530DW ADF?", CTX, ["DCP-T530DW"], t)
        self.assertEqual((out["status"], out["used_evidence"]), ("answered", [1]))
        self.assertEqual(t.calls[0]["input_tokens"], 1000)
        kind, kw = client.calls[0]
        self.assertEqual(kind, "beta")
        self.assertEqual(kw["fallbacks"], "default")
        self.assertEqual(kw["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(kw["output_config"]["effort"], "low")

    def test_haiku_has_no_fallbacks(self):
        g, client = gen(response({"status": "no_evidence", "answer": "없음", "used_evidence": []}), "claude-haiku-5-5")
        g.generate("q", CTX, [], Trace())
        self.assertEqual(client.calls[0][0], "plain")

    def test_error_classification(self):
        for exc, expected in [(FakeTimeout("t"), RetryableError), (FakeConnection("c"), RetryableError),
                              (FakeStatusError(503), RetryableError), (FakeStatusError(529), RetryableError),
                              (FakeStatusError(429), GenerationError), (FakeStatusError(400), GenerationError)]:
            g, _ = gen(exc)
            with self.assertRaises(expected, msg=str(exc)):
                g.generate("q", CTX, [], Trace())

    def test_refusal_and_truncation_are_generation_errors(self):
        for stop in ("refusal", "max_tokens"):
            g, _ = gen(response({"status": "answered", "answer": "x", "used_evidence": []}, stop=stop))
            t = Trace()
            with self.assertRaises(GenerationError):
                g.generate("q", CTX, [], t)
            self.assertEqual(len(t.calls), 1)  # 실패해도 쓴 토큰은 기록


class Extractive(unittest.TestCase):
    def test_picks_sentence_from_top_evidence(self):
        out = ExtractiveGenerator().generate("ADF에 몇 매까지 넣나요?", CTX, [], Trace())
        self.assertEqual(out["status"], "answered")
        self.assertIn("20매", out["answer"])
        self.assertEqual(out["used_evidence"], [1])
        self.assertEqual(ExtractiveGenerator().generate("q", [], [], Trace())["status"], "no_evidence")


if __name__ == "__main__":
    unittest.main()
