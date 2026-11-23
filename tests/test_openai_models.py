"""공식 OpenAI 어댑터 테스트. 실제 API를 호출하지 않는다."""
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.openai_models import OpenAIEmbedder, OpenAIResponseGenerator  # noqa: E402
from brag.tracing import GenerationError, Trace  # noqa: E402


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


class FakeStatus(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatus)


class OpenAIModels(unittest.TestCase):
    def test_embedding_batches_and_preserves_order(self):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            data = [SimpleNamespace(index=i, embedding=[float(i + 1), 0.0]) for i, _ in enumerate(kwargs["input"])]
            return SimpleNamespace(data=data)

        client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
        matrix = OpenAIEmbedder("text-embedding-3-small", batch_size=2, client=client, sdk=SDK)(["a", "b", "c"])
        self.assertEqual(matrix.shape, (3, 2))
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call["model"] == "text-embedding-3-small" for call in calls))

    def test_generation_records_actual_usage(self):
        payload = {"status": "answered", "answer": "20매입니다.", "used_evidence": [1]}
        response = SimpleNamespace(
            status="completed",
            model="gpt-6-luna",
            output_text=json.dumps(payload, ensure_ascii=False),
            usage=SimpleNamespace(input_tokens=120, output_tokens=30),
        )
        seen = []
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: seen.append(kwargs) or response))
        trace = Trace()
        context = [{"title": "x", "page_pdf": 1, "page_label": "1", "section_path": [],
                    "applicable_models": [], "models_source": "document_default", "text": "최대 20매"}]
        result = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK).generate("몇 매?", context, [], trace)
        self.assertEqual(result["answer"], "20매입니다.")
        self.assertEqual(trace.calls[0]["input_tokens"], 120)
        self.assertEqual(trace.calls[0]["output_tokens"], 30)
        self.assertEqual(seen[0]["text"]["format"]["type"], "json_schema")
        self.assertEqual(seen[0]["reasoning"]["effort"], "low")
        self.assertIn("조건이 붙은 설정 메뉴", seen[0]["instructions"])

    def test_usage_must_contain_real_counts(self):
        payload = {"status": "answered", "answer": "20매입니다.", "used_evidence": [1]}
        for usage in (None, SimpleNamespace(input_tokens=120),
                      SimpleNamespace(input_tokens=0, output_tokens=0),
                      SimpleNamespace(input_tokens=120, output_tokens=True)):
            with self.subTest(usage=usage):
                response = SimpleNamespace(status="completed", model="gpt-6-luna", output_text=json.dumps(payload), usage=usage)
                client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
                trace = Trace()
                with self.assertRaises(GenerationError):
                    OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK).generate("몇 매?", [], [], trace)
                self.assertEqual(trace.calls, [])

    def test_generation_stays_inside_remaining_request_budget(self):
        from unittest.mock import Mock, patch

        create = Mock(return_value=SimpleNamespace(
            status="completed", model="gpt-6-luna",
            output_text='{"status":"no_evidence","answer":"근거를 찾을 수 없습니다.","used_evidence":[]}',
            usage=SimpleNamespace(input_tokens=100, output_tokens=10),
        ))
        client = SimpleNamespace(responses=SimpleNamespace(create=create))
        generator = OpenAIResponseGenerator("gpt-6-luna", timeout_s=45, client=client, sdk=SDK)
        with patch.object(time, "monotonic", return_value=10):
            generator.generate("질문", [], [], Trace(deadline=12))
            self.assertEqual(create.call_args.kwargs["timeout"], 2)
            with self.assertRaises(TimeoutError):
                generator.generate("질문", [], [], Trace(deadline=9))
        self.assertEqual(create.call_count, 1)


if __name__ == "__main__":
    unittest.main()
