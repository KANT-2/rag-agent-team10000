import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app import screen_history as h
from app.screen_support import save_result, save_review, result_fingerprint, atomic_json, record_folder
from app.screen_judge import save_judgment


def sample(rid="screen-test", **extra):
    return dict(request_id=rid, question="test question", created_at="2026-11-30T11:00:00+09:00",
                reference={"gold": [], "points": "", "gold_text": ""},
                body={"answer": "answer", "abstained": False, "evidence": [], "retrieved_chunk_ids": [],
                      "usage": {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12,
                                "model": "gen", "embedding_model": "embed"}}, **extra)


class ScreenHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        env = patch.dict("os.environ", {"BRAG_SCREEN_HISTORY_ROOT": str(self.root)})
        env.start()
        self.addCleanup(env.stop)

    def test_restore_result_review_and_ai_without_calls(self):
        r = sample()
        save_result(self.root, r)
        save_review(self.root, r, 0, .5, "note", "", "")
        save_judgment(self.root, r, {"state": "graded", "answer_score": 1, "evidence_score": 1,
                                   "result_sha256": result_fingerprint(r)})
        rows, reviews, ai, skipped = h.load_questions(self.root)
        self.assertEqual(rows[0]["request_id"], r["request_id"])
        self.assertEqual(reviews[r["request_id"]]["answer_score"], 0)
        self.assertEqual(ai[r["request_id"]]["answer_score"], 1)
        self.assertEqual(skipped, 0)

    def test_archive_preserves_files_and_history(self):
        r = sample()
        save_result(self.root, r)
        h.archive_questions(self.root, [r])
        self.assertEqual(h.load_questions(self.root)[0], [])
        self.assertTrue(h.load_questions(self.root, True)[0][0]["archived"])
        self.assertTrue((record_folder(self.root, r["request_id"]) / "result.json").is_file())

    def test_corrupt_and_mismatched_grade_are_not_restored(self):
        r = sample()
        save_result(self.root, r)
        folder = record_folder(self.root, r["request_id"])
        atomic_json(folder / "review_wrong.json", {"result_sha256": "wrong", "answer_score": 1})
        bad = record_folder(self.root, "screen-bad")
        bad.mkdir(parents=True)
        (bad / "result.json").write_text("{", encoding="utf-8")
        rows, reviews, _, skipped = h.load_questions(self.root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(reviews, {})
        self.assertEqual(skipped, 1)

    def test_batch_restore_separate_from_single(self):
        rid = "batch-" + "a" * 32
        row = {k: None for k in ("상태", "자동 확인", "근거 쪽", "인용", "응답(초)", "입력 토큰", "출력 토큰")}
        h.save_batch(self.root, {"batch_id": rid, "rows": [row], "records": [sample()]})
        self.assertEqual(h.load_batches(self.root)[0]["batch_id"], rid)
        self.assertEqual(h.load_questions(self.root)[0], [])

    def test_numbered_copy_only(self):
        refs = {"exact?": {"gold": []}}
        self.assertEqual(h.match_reference("01 · exact?", refs)[1], "numbered_copy")
        self.assertEqual(h.match_reference("exact?", refs)[1], "exact")
        self.assertEqual(h.match_reference("similar?", refs), (None, None))

    def test_score_states_and_zero(self):
        r = sample(ai_enabled=False)
        self.assertEqual(h.score_display(r, {}, {}, "answer_score")[0], "채점 OFF")
        self.assertEqual(h.score_display(r, {}, {"state": "unavailable"}, "answer_score")[0], "평가 불가")
        self.assertEqual(h.score_display(r, {}, {"state": "error"}, "answer_score")[0], "채점 실패")
        self.assertEqual(h.score_display(r, {"answer_score": 0}, {"state": "graded", "answer_score": 1}, "answer_score")[0], "0%")
        self.assertEqual(h.score_display(r, {}, {"state": "graded", "answer_score": .5}, "answer_score")[0], "50%")
