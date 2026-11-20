"""내부 평가 질문 파일의 형식 검사 (PDF 없이 실행). 실행: python -m unittest discover -s tests -v
원문 대조는 python scripts/verify_questions.py (PDF 필요).
"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import catalog, detect_models  # noqa: E402

QS = ROOT / "eval" / "extended_questions.jsonl"
CHECKS = ROOT / "eval" / "extended_questions.checks.json"
TYPES = {"spec", "howto", "model_diff", "complex", "no_evidence"}


class QuestionFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qs = [json.loads(l) for l in QS.read_text(encoding="utf-8").splitlines() if l.strip()]
        cls.checks = json.loads(CHECKS.read_text(encoding="utf-8"))

    def test_ids_unique_and_fields(self):
        ids = [q["question_id"] for q in self.qs]
        self.assertEqual(len(ids), len(set(ids)))
        for q in self.qs:
            for k in ("question", "type", "target_models", "expected_answer_points", "gold_evidence", "origin", "verified"):
                self.assertIn(k, q, q["question_id"])
            self.assertIn(q["type"], TYPES)
            self.assertEqual(q["origin"], "extended")       # 공개 개발 질문과 섞이지 않게
            self.assertIn(q["question_id"], self.checks)     # 원문 대조 기준이 있어야 함

    def test_type_ratio_matches_official_mix(self):  # 발제문 비공개 100문항 비율 25:25:20:20:10
        c = Counter(q["type"] for q in self.qs)
        n = len(self.qs)
        expected = {"spec": .25, "howto": .25, "model_diff": .20, "complex": .20, "no_evidence": .10}
        for t, r in expected.items():
            self.assertAlmostEqual(c[t] / n, r, delta=0.03, msg=t)

    def test_answerable_have_gold_and_no_evidence_has_none(self):
        for q in self.qs:
            if q["type"] == "no_evidence":
                self.assertEqual(q["gold_evidence"], [], q["question_id"])
            else:
                self.assertTrue(q["gold_evidence"], q["question_id"])
                self.assertTrue(q["expected_answer_points"], q["question_id"])

    def test_models_are_targets_and_detected_from_text(self):
        targets = set(catalog()["targets"])
        for q in self.qs:
            self.assertTrue(set(q["target_models"]) <= targets, q["question_id"])
            self.assertEqual(detect_models(q["question"])["targets"], q["target_models"], q["question_id"])

    def test_every_target_model_is_covered(self):
        used = Counter(m for q in self.qs for m in q["target_models"])
        self.assertEqual(set(used), set(catalog()["targets"]))


if __name__ == "__main__":
    unittest.main()
