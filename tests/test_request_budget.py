"""Official request deadline regression tests."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.request_budget import request_budget, request_timeout_kwargs
from brag.openai_models import OpenAIEmbedder, OpenAIResponseGenerator
from brag.tracing import Trace


class FakeAPIError(Exception):
    pass


SDK = SimpleNamespace(
    APITimeoutError=FakeAPIError,
    APIConnectionError=FakeAPIError,
    APIStatusError=FakeAPIError,
)


class RequestBudgetTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.clock = patch(
            "brag.request_budget.monotonic",
            side_effect=lambda: self.now,
        )
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_no_budget_preserves_default(self):
        self.assertEqual(request_timeout_kwargs(45), {})

    def test_remaining_budget_limits_timeout(self):
        with request_budget(55):
            self.assertEqual(request_timeout_kwargs(45), {"timeout": 45})
            self.now += 30
            self.assertEqual(request_timeout_kwargs(45), {"timeout": 25})

    def test_expired_budget_rejects_call(self):
        with request_budget(55):
            self.now += 55
            with self.assertRaises(TimeoutError):
                request_timeout_kwargs(45)

    def test_nested_budget_cannot_extend_deadline(self):
        with request_budget(55):
            self.now += 30
            with request_budget(90):
                self.assertEqual(request_timeout_kwargs(45), {"timeout": 25})
            self.assertEqual(request_timeout_kwargs(45), {"timeout": 25})
        self.assertEqual(request_timeout_kwargs(45), {})

    def test_worker_thread_inherits_deadline(self):
        async def run():
            with request_budget(55):
                self.now += 30
                return await asyncio.to_thread(
                    request_timeout_kwargs, 45
                )

        self.assertEqual(asyncio.run(run()), {"timeout": 25})

    def test_embedding_stops_additional_batches(self):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            self.now += 56
            return SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[1.0, 0.0])]
            )

        client = SimpleNamespace(
            embeddings=SimpleNamespace(create=create)
        )
        embedder = OpenAIEmbedder(
            "text-embedding-3-small",
            batch_size=1,
            client=client,
            sdk=SDK,
        )

        with request_budget(55):
            with self.assertRaises(TimeoutError):
                embedder(["first", "second"])

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["timeout"], 45)

    def test_generation_blocked_after_deadline(self):
        calls = []

        client = SimpleNamespace(
            responses=SimpleNamespace(
                create=lambda **kwargs: calls.append(kwargs)
            )
        )
        generator = OpenAIResponseGenerator(
            "gpt-6-luna", client=client, sdk=SDK
        )

        with request_budget(55):
            self.now += 56
            with self.assertRaises(TimeoutError):
                generator.generate("test", [], [], Trace())

        self.assertEqual(calls, [])

    def test_generation_uses_remaining_timeout(self):
        calls = []

        response = SimpleNamespace(
            status="completed",
            model="gpt-6-luna",
            usage=SimpleNamespace(input_tokens=20, output_tokens=10),
            output_text=json.dumps({
                "status": "no_evidence",
                "answer": "No evidence.",
                "used_evidence": [],
            }),
        )

        client = SimpleNamespace(
            responses=SimpleNamespace(
                create=lambda **kwargs: calls.append(kwargs) or response
            )
        )
        generator = OpenAIResponseGenerator(
            "gpt-6-luna", client=client, sdk=SDK
        )

        with request_budget(55):
            self.now += 30
            generator.generate("test", [], [], Trace())

        self.assertEqual(calls[0]["timeout"], 25)


if __name__ == "__main__":
    unittest.main()
