"""Evaluation data integrity regression tests."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.score_run import validate_ids, validate_question_hash


class ScoreRunIntegrityTests(unittest.TestCase):

    def test_matching_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "questions.jsonl"
            p.write_bytes(b"original")
            meta = {
                "questions_sha256": hashlib.sha256(p.read_bytes()).hexdigest()
            }
            validate_question_hash(p, meta)

    def test_changed_question_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "questions.jsonl"
            p.write_bytes(b"original")
            meta = {
                "questions_sha256": hashlib.sha256(p.read_bytes()).hexdigest()
            }
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                validate_question_hash(p, meta)

    def test_missing_original_hash(self):
        with self.assertRaises(ValueError):
            validate_question_hash(Path("unused.jsonl"), {})

    def test_duplicate_ids(self):
        rows = [{"question_id": "q1"}, {"question_id": "q1"}]
        with self.assertRaises(ValueError):
            validate_ids(rows, "questions")

    def test_unexpected_ids(self):
        rows = [{"question_id": "q3"}]
        with self.assertRaises(ValueError):
            validate_ids(rows, "answers", ["q1", "q2"])

    def test_missing_grading_rows(self):
        rows = [{"question_id": "q1"}]
        with self.assertRaises(ValueError):
            validate_ids(rows, "grading", ["q1", "q2"], require_all=True)

    def test_incomplete_answer_log_allowed(self):
        rows = [{"question_id": "q1"}]
        validate_ids(rows, "answers", ["q1", "q2"])


if __name__ == "__main__":
    unittest.main()
