
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import screen_judge as engine


class JudgeEngineTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "configs").mkdir()
        (self.root / "configs/eval.yaml").write_text(
            "prices: {}",
            encoding="utf-8",
        )

        self.record = {
            "request_id": "screen-judge-test",
            "question": "Synthetic question",
            "body": {
                "answer": "Synthetic answer",
                "abstained": False,
                "evidence": [],
            },
        }

        self.cfg = {
            "model": "test-model",
            "timeout_s": 35,
            "reasoning_effort": "none",
            "max_output_tokens": 1000,
        }

        self.value = {
            "answer_score": 0,
            "evidence_score": 1,
            "answer_reason": "Answer incorrect",
            "evidence_reason": "Evidence supported",
            "missing_items": ["Missing condition"],
            "needs_review": False,
        }

        self.loader = Mock(return_value=(
            [{
                "document_id": "test-doc",
                "pdf_page": 1,
                "text": "Synthetic source",
                "actually_cited": True,
            }],
            [],
        ))

        self.client = Mock()
        self.client.responses.create.return_value = SimpleNamespace(
            status="completed",
            output_text=json.dumps(self.value),
            model="test-model",
            usage=SimpleNamespace(
                input_tokens=500,
                output_tokens=50,
            ),
        )

        patcher = patch.object(
            engine, "settings", return_value=self.cfg
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_judge(self):
        return engine.judge(
            self.root,
            self.record,
            client=self.client,
            source_loader=self.loader,
        )

    def test_valid_scores_and_usage(self):
        result = self.run_judge()
        self.assertEqual(result["state"], "graded")
        self.assertEqual(result["answer_score"], 0)
        self.assertEqual(result["evidence_score"], 1)
        self.assertEqual(result["input_tokens"], 500)
        self.assertEqual(result["output_tokens"], 50)
        self.client.responses.create.assert_called_once()

    def test_missing_source_skips_api(self):
        self.loader.return_value = ([], ["Missing source"])
        result = self.run_judge()
        self.assertEqual(result["state"], "unavailable")
        self.assertIsNone(result["answer_score"])
        self.assertEqual(result["calls_attempted"], 0)
        self.client.responses.create.assert_not_called()

    def test_invalid_score_is_rejected(self):
        self.value["answer_score"] = 99
        self.client.responses.create.return_value.output_text = (
            json.dumps(self.value)
        )
        result = self.run_judge()
        self.assertEqual(result["state"], "error")
        self.assertIsNone(result["answer_score"])

    def test_incomplete_response_is_rejected(self):
        self.client.responses.create.return_value.status = "incomplete"
        result = self.run_judge()
        self.assertEqual(result["state"], "error")
        self.assertIsNone(result["answer_score"])

    def test_api_exception_hides_sensitive_details(self):
        self.client.responses.create.side_effect = RuntimeError(
            "SECRET_TEST_VALUE"
        )
        result = self.run_judge()
        self.assertEqual(result["state"], "error")
        self.assertEqual(result["calls_attempted"], 1)
        self.assertNotIn(
            "SECRET_TEST_VALUE", json.dumps(result)
        )

    def test_saved_judgment_matches_original_answer(self):
        result = self.run_judge()
        engine.save_judgment(self.root, self.record, result)
        files = list(self.root.rglob("ai_judgment_*.json"))
        self.assertEqual(len(files), 1)

        self.record["body"]["answer"] = "Changed answer"
        with self.assertRaises(ValueError):
            engine.save_judgment(self.root, self.record, result)


if __name__ == "__main__":
    unittest.main()
