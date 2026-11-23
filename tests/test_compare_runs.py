"""compare_runs.py 의 '같은 질문으로 돌렸는지' 확인 테스트. 실행: python -m unittest discover -s tests -v"""
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "compare_runs.py"
spec = importlib.util.spec_from_file_location("compare_runs", SCRIPT)
compare_runs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_runs)
question_warnings = compare_runs.question_warnings


def meta(run_id, ids, sha="same"):
    return {"run_id": run_id, "questions_sha256": sha, "question_ids": ids}


class Composite(unittest.TestCase):
    def test_league_weights_and_pending_grading(self):
        self.assertEqual(compare_runs.composite(0.9, 1.0), "93.00")
        self.assertEqual(compare_runs.composite(1.0, 1.0), "100.00")
        self.assertEqual(compare_runs.composite(0.0, 0.0), "0.00")
        self.assertEqual(compare_runs.composite(1.0, None), "—")
        self.assertEqual(compare_runs.composite(None, 1.0), "—")


class QuestionWarnings(unittest.TestCase):
    def test_same_questions_no_warning(self):
        self.assertEqual(question_warnings([meta("A", ["q1", "q2", "q3"]), meta("B", ["q1", "q2", "q3"])]), [])

    def test_same_file_but_limit_is_caught(self):
        """같은 질문 파일(해시 같음)이라도 --limit 으로 일부만 돌렸으면 경고해야 한다 (Codex 지적)."""
        w = question_warnings([meta("full", ["q1", "q2", "q3"]), meta("part", ["q1"])])
        self.assertEqual(len(w), 1)
        self.assertIn("실행한 문항이 다릅니다", w[0])
        self.assertIn("q2", w[0])

    def test_extra_question_in_second_run(self):
        w = question_warnings([meta("A", ["q1"]), meta("B", ["q1", "q9"])])
        self.assertIn("B에만 있음: q9", w[0])

    def test_order_difference(self):
        w = question_warnings([meta("A", ["q1", "q2"]), meta("B", ["q2", "q1"])])
        self.assertEqual(len(w), 1)
        self.assertIn("순서", w[0])

    def test_file_hash_mismatch_still_warned(self):
        w = question_warnings([meta("A", ["q1"], sha="x"), meta("B", ["q1"], sha="y")])
        self.assertTrue(any("sha256" in x for x in w))

    def test_old_run_without_ids(self):
        w = question_warnings([meta("A", ["q1"]), {"run_id": "old", "questions_sha256": "same"}])
        self.assertTrue(any("old" in x and "question_ids" in x for x in w))


if __name__ == "__main__":
    unittest.main()
