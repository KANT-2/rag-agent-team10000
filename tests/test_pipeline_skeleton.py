"""검색 공통 함수와 answer() 진입점 테스트. 실행: python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.answer import answer  # noqa: E402
from brag.retrieval import filter_by_models, rrf_fuse  # noqa: E402
from brag.runner import run_one  # noqa: E402
from brag.tracing import RetrievalError, Trace  # noqa: E402


def ranked(*ids):
    return [{"chunk_id": c, "rank": i + 1, "score": 1.0} for i, c in enumerate(ids)]


class RRF(unittest.TestCase):
    def test_scores_and_dedup(self):
        out = rrf_fuse({"vector": ranked("a", "b", "c"), "bm25": ranked("b", "d")}, k=60)
        self.assertEqual([r["chunk_id"] for r in out], ["b", "a", "d", "c"])
        self.assertAlmostEqual(out[0]["score"], round(1 / 62 + 1 / 61, 6))
        self.assertEqual(out[0]["ranks"], {"vector": 2, "bm25": 1})
        self.assertEqual([r["rank"] for r in out], [1, 2, 3, 4])

    def test_top_n(self):
        self.assertEqual(len(rrf_fuse({"x": ranked("a", "b", "c")}, top_n=2)), 2)


class ModelFilter(unittest.TestCase):
    chunks = [
        {"chunk_id": "1", "applicable_models": ["DCP-T830DW", "MFC-T930DW"], "models_source": "section_related_models"},
        {"chunk_id": "2", "applicable_models": ["DCP-T530DW"], "models_source": "section_related_models"},
        {"chunk_id": "3", "applicable_models": ["DCP-T530DW", "DCP-T830DW"], "models_source": "unresolved"},
        {"chunk_id": "4", "applicable_models": [], "models_source": "section_related_models"},  # 범위 밖 모델 전용 절
    ]

    def ids(self, **kw):
        return [c["chunk_id"] for c in filter_by_models(self.chunks, **kw)]

    def test_filter(self):
        self.assertEqual(self.ids(models=["DCP-T830DW"]), ["1", "3"])
        self.assertEqual(self.ids(models=["MFC-T930DW"]), ["1", "3"])  # unresolved 는 기본으로 남김
        self.assertEqual(self.ids(models=["MFC-T930DW"], keep_unscoped=False), ["1"])
        self.assertEqual(self.ids(models=[]), ["1", "2", "3", "4"])  # 모델명 없는 질문은 거르지 않음


class AnswerEntry(unittest.TestCase):
    def test_out_of_scope_only(self):
        r = answer({"question_id": "x", "question": "DCP-T735DW 잉크 충전 방법"}, Trace())
        self.assertEqual(r["status"], "no_evidence")
        self.assertIn("DCP-T735DW", r["answer"])

    def test_not_connected_yet_is_retrieval_error(self):
        with self.assertRaises(RetrievalError):
            answer({"question_id": "x", "question": "DCP-T830DW 잉크 충전 방법"}, Trace())
        a, _ = run_one(answer, {"question_id": "x", "question": "DCP-T830DW 잉크 충전 방법"}, timeout_s=5)
        self.assertEqual(a["status"], "retrieval_error")


if __name__ == "__main__":
    unittest.main()
