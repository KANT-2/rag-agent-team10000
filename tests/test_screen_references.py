
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import screen_b as screen
from app.screen_question import reference_outcome, returned_ranking_metrics


class ReferenceTests(unittest.TestCase):

    def record(self, kind, abstained, gold=None, source="evaluation_dataset"):
        return {
            "body": {"abstained": abstained},
            "reference": {
                "type": kind,
                "gold": gold or [],
                "source": source,
            },
        }

    def test_correct_refusal(self):
        self.assertEqual(
            reference_outcome(self.record("no_evidence", True)),
            "correct_refusal",
        )

    def test_false_answer(self):
        self.assertEqual(
            reference_outcome(self.record("no_evidence", False)),
            "false_answer",
        )

    def test_answerable_question(self):
        gold = [["A", 1]]
        self.assertEqual(
            reference_outcome(self.record("spec", True, gold)),
            "unjust_refusal",
        )
        self.assertEqual(
            reference_outcome(self.record("spec", False, gold)),
            "answered",
        )

    def test_unverified_reference_is_not_scored(self):
        for source in ("manual", "unknown"):
            self.assertIsNone(
                reference_outcome(
                    self.record("no_evidence", False, source=source)
                )
            )
        self.assertIsNone(reference_outcome(None))
        self.assertIsNone(reference_outcome({"error": "timeout"}))

    def test_dataset_exact_match_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [
                {
                    "question": "Known question",
                    "type": "spec",
                    "expected_answer_points": ["Point A", "Point B"],
                    "gold_evidence": [
                        {"document_id": "inkjet_ko", "page_pdf": 1}
                    ],
                },
                {
                    "question": "Conflict question",
                    "type": "no_evidence",
                },
                {
                    "question": "Conflict question",
                    "type": "spec",
                    "expected_answer_points": ["Point C"],
                },
            ]
            (root / "sample.jsonl").write_text(
                "\n".join(json.dumps(r) for r in rows),
                encoding="utf-8",
            )

            screen.load_question_sets.clear()

            try:
                with patch.object(screen, "ROOT", root), patch.object(
                    screen, "QUESTION_SETS", {"sample": "sample.jsonl"}
                ):
                    _, info = screen.load_question_sets(strict=True)
                    self.assertIn("Known question", info)
                    self.assertNotIn("Known question?", info)
                    self.assertNotIn("Conflict question", info)
                    self.assertEqual(
                        info["Known question"]["points"],
                        "Point A\nPoint B",
                    )
                    self.assertEqual(
                        info["Known question"]["gold"],
                        [("MAN-INKJET-CVT830", 1)],
                    )
            finally:
                screen.load_question_sets.clear()

    def test_manual_gold_can_measure_returned_ranking(self):
        record = self.record(
            "spec", False, [["A", 1]], source="manual"
        )
        record["body"]["retrieved_chunk_ids"] = ["A#p1#01"]

        self.assertIsNone(reference_outcome(record))
        self.assertEqual(
            returned_ranking_metrics(record)["hit_at_5"], 1
        )


if __name__ == "__main__":
    unittest.main()
