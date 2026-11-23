"""OpenAI 생성기 테스트 (가짜 SDK, 네트워크 없음). 실행: python -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.generate import SYSTEM_PROMPT, OpenAIGenerator, build_prompt  # noqa: E402
from brag.tracing import GenerationError, RetryableError, Trace  # noqa: E402

CTX = [{"title": "잉크젯 설명서", "page_pdf": 64, "page_label": "58", "section_path": ["ADF"],
        "applicable_models": ["DCP-T830DW"], "models_source": "section_related_models",
        "text": "ADF는 최대 20매까지 넣을 수 있습니다."}]


class FakeStatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code, self.message = status_code, f"status {status_code}"


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatusError)


def resp(payload=None, status="completed", refusal=None, model="gpt-6-luna"):
    content = [SimpleNamespace(type="refusal", refusal=refusal)] if refusal else \
        [SimpleNamespace(type="output_text", text=json.dumps(payload, ensure_ascii=False))]
    return SimpleNamespace(model=model, status=status, incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                           output=[SimpleNamespace(type="message", content=content)],
                           output_text="" if refusal else json.dumps(payload, ensure_ascii=False),
                           usage=SimpleNamespace(input_tokens=900, output_tokens=150))


class FakeClient:
    def __init__(self, result):
        self.result, self.calls = result, []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make(result, effort="low"):
    client = FakeClient(result)
    return OpenAIGenerator("gpt-6-luna", effort=effort, client=client, sdk=SDK), client


OK = {"status": "answered", "answer": "최대 20매입니다.", "used_evidence": [1, 1, 9]}


class OpenAIGen(unittest.TestCase):
    def test_same_prompt_as_claude_and_records_tokens(self):
        g, client = make(resp(OK))
        trace = Trace()
        out = g.generate("DCP-T830DW ADF 몇 매?", CTX, ["DCP-T830DW"], trace)
        kw = client.calls[0]
        self.assertEqual(kw["instructions"], SYSTEM_PROMPT)                       # 같은 시스템 프롬프트
        self.assertEqual(kw["input"], build_prompt("DCP-T830DW ADF 몇 매?", CTX, ["DCP-T830DW"]))
        self.assertEqual(kw["text"]["format"]["type"], "json_schema")
        self.assertEqual(kw["reasoning"], {"effort": "low"})
        self.assertEqual(out["used_evidence"], [1])                               # 범위 밖·중복 번호 제거
        self.assertEqual(out["served_model"], "gpt-6-luna")
        self.assertEqual(trace.calls[0]["input_tokens"], 900)
        self.assertEqual(trace.calls[0]["output_tokens"], 150)

    def test_effort_none_omits_reasoning(self):
        g, client = make(resp(OK), effort=None)
        g.generate("q", CTX, [], Trace())
        self.assertNotIn("reasoning", client.calls[0])

    def test_error_classification(self):
        for exc, kind in ((FakeTimeout(), RetryableError), (FakeConnection(), RetryableError),
                          (FakeStatusError(503), RetryableError), (FakeStatusError(429), GenerationError),
                          (FakeStatusError(400), GenerationError)):
            with self.subTest(exc=exc):
                g, _ = make(exc)
                with self.assertRaises(kind):
                    g.generate("q", CTX, [], Trace())

    def test_incomplete_and_refusal_are_generation_errors_but_tokens_kept(self):
        for r in (resp(OK, status="incomplete"), resp(refusal="안 됩니다")):
            g, _ = make(r)
            trace = Trace()
            with self.assertRaises(GenerationError):
                g.generate("q", CTX, [], trace)
            self.assertEqual(len(trace.calls), 1)          # 실패해도 과금된 토큰은 기록


class PromptVersions(unittest.TestCase):
    def test_p2_only_changes_status_rule_and_is_selectable(self):
        from brag.generate import PROMPTS, system_prompt
        self.assertEqual(system_prompt("p1"), SYSTEM_PROMPT)                 # p1 은 그대로 (재현성)
        self.assertIn("근거 부족이 아니라", system_prompt("p2"))
        self.assertEqual(sorted(PROMPTS), ["p1", "p2"])
        with self.assertRaises(ValueError):
            system_prompt("p9")
        g, client = make(resp(OK))
        g.prompt_version = "p2"
        g.generate("q", CTX, [], Trace())
        self.assertEqual(client.calls[0]["instructions"], system_prompt("p2"))


class LocalJson(unittest.TestCase):
    def test_extract_json_from_code_block_and_chatter(self):
        from brag.generate import extract_json, parse_output
        text = '설명입니다.\n```json\n{"status": "answered", "answer": "20매", "used_evidence": [1]}\n```\n끝'
        self.assertEqual(parse_output(extract_json(text), 1)["answer"], "20매")
        with self.assertRaises(GenerationError):
            parse_output(extract_json("JSON 없음"), 1)


if __name__ == "__main__":
    unittest.main()
