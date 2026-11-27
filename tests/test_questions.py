"""평가 질문 파일의 형식 검사 (PDF 없이 실행). 실행: python -m unittest discover -s tests -v
원문 대조는 python scripts/verify_questions.py (PDF 필요).

- 연습용 eval/extended_questions.jsonl (origin: extended): 설정을 고르는 데 쓴다
- 시험용 eval/heldout_questions.jsonl  (origin: heldout) : 설정을 확정한 뒤 한 번만 채점한다
"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import catalog, detect_models  # noqa: E402

TYPES = {"spec", "howto", "model_diff", "complex", "no_evidence"}
SETS = {  # 파일 이름: (origin, checks 파일)
    "extended_questions": ("extended", "extended_questions.checks.json"),
    "heldout_questions": ("heldout", "heldout_questions.checks.json"),
}


def load(name):
    qs = [json.loads(l) for l in (ROOT / "eval" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    checks = json.loads((ROOT / "eval" / SETS[name][1]).read_text(encoding="utf-8"))
    return qs, checks


class QuestionFiles(unittest.TestCase):
    def test_each_file(self):
        for name, (origin, _) in SETS.items():
            with self.subTest(file=name):
                qs, checks = load(name)
                ids = [q["question_id"] for q in qs]
                self.assertEqual(len(ids), len(set(ids)))
                c = Counter(q["type"] for q in qs)
                expected = {"spec": .25, "howto": .25, "model_diff": .20, "complex": .20, "no_evidence": .10}
                for t, r in expected.items():  # 발제문 비공개 100문항 비율 25:25:20:20:10
                    # ±3%p 이내(경계 포함). 1e-9 는 0.28 - 0.25 = 0.030000000000000027 같은 소수 오차만 흡수한다(2026-11-27).
                    self.assertAlmostEqual(c[t] / len(qs), r, delta=0.03 + 1e-9, msg=f"{name} {t}")
                targets = set(catalog()["targets"])
                for q in qs:
                    qid = q["question_id"]
                    for k in ("question", "type", "target_models", "expected_answer_points", "gold_evidence", "origin", "verified"):
                        self.assertIn(k, q, qid)
                    self.assertIn(q["type"], TYPES, qid)
                    self.assertEqual(q["origin"], origin, qid)            # 공개·연습·시험 질문이 섞이지 않게
                    self.assertIn(qid, checks, qid)                       # 원문 대조 기준이 있어야 함
                    self.assertTrue(set(q["target_models"]) <= targets, qid)
                    self.assertEqual(detect_models(q["question"])["targets"], q["target_models"], qid)
                    if q["type"] == "no_evidence":
                        self.assertEqual(q["gold_evidence"], [], qid)
                    else:
                        self.assertTrue(q["gold_evidence"] and q["expected_answer_points"], qid)

    def test_practice_covers_every_target_model(self):
        qs, _ = load("extended_questions")
        self.assertEqual({m for q in qs for m in q["target_models"]}, set(catalog()["targets"]))

    def test_no_question_text_shared_between_practice_and_test(self):
        practice = {q["question"] for q in load("extended_questions")[0]}
        test = {q["question"] for q in load("heldout_questions")[0]}
        self.assertFalse(practice & test)


if __name__ == "__main__":
    unittest.main()
