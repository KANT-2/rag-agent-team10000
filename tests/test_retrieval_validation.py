"""쪽 적중을 사실 완전성으로 오인하거나 근거 없음을 정답으로 집계하지 않는지 검증한다."""
import importlib.util
from pathlib import Path
import unittest
from functools import lru_cache
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("retrieval_validation", ROOT / "scripts/validate_retrieval.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RetrievalValidationMetrics(unittest.TestCase):
    def setUp(self):
        self.chunks = {"a": {"document_id": "manual", "page_pdf": 5},
                       "b": {"document_id": "brochure", "page_pdf": 2},
                       "wrong": {"document_id": "manual", "page_pdf": 5}}
        self.q = {"gold_evidence": [{"document_id": "manual", "page_pdf": 5},
                                    {"document_id": "brochure", "page_pdf": 2}],
                  "required_evidence_groups": [{"chunk_ids": ["a"]}, {"chunk_ids": ["b"]}]}

    def test_same_page_does_not_satisfy_required_chunk(self):
        result = module.measure(self.q, [{"chunk_id": "wrong"}, {"chunk_id": "b"}], self.chunks, 5)
        self.assertTrue(result["hit_at_k"])
        self.assertEqual(result["page_recall_at_k_proxy"], 1)
        self.assertFalse(result["all_required_evidence_at_k"])
        self.assertEqual(result["required_evidence_recall_at_k"], 0.5)

    def test_both_documents_required_and_top_k_respected(self):
        hits = [{"chunk_id": "a"}, {"chunk_id": "b"}]
        self.assertFalse(module.measure(self.q, hits, self.chunks, 1)["all_required_evidence_at_k"])
        self.assertTrue(module.measure(self.q, hits, self.chunks, 2)["all_required_evidence_at_k"])

    def test_no_gold_is_unscored(self):
        result = module.measure({}, [{"chunk_id": "a"}], self.chunks, 5)
        self.assertIsNone(result["hit_at_k"])
        self.assertIsNone(result["mrr_at_k"])
        self.assertIsNone(result["all_required_evidence_at_k"])

    def test_missing_slots_and_duplicate_pages_do_not_inflate_recall(self):
        result = module.measure(self.q, [{"chunk_id": "wrong"}, {"chunk_id": "a"}], self.chunks, 5)
        self.assertEqual(result["page_recall_at_k_proxy"], 0.5)
        self.assertEqual(result["page_precision_at_k_proxy"], 0.4)
        self.assertEqual(result["mrr_at_k"], 1)

    def test_official_context_reads_chunk_ids_and_keeps_footnote_sources(self):
        from brag.official_pipeline import _sent_context_ids

        ranking = [{"chunk_id": "a", "rank": 1}]
        contexts = [{"chunk_id": "a", "context_chunk_ids": ["a", "b"], "footnote_chunk_ids": ["note", "b"]},
                    {"chunk_id": "b", "context_chunk_ids": ["b"]}]
        op = SimpleNamespace(CONFIG={"generation": {"context_profile": "standard"}},
                             retrieve=Mock(return_value=ranking), _chunks=Mock(return_value=([], {})),
                             _contexts=Mock(return_value=contexts), _generator=Mock(),
                             _sent_context_ids=_sent_context_ids)
        def prepare(question, selected, models, trace):
            op._generator().generate(question, selected, models, trace)
            return {"sent_contexts": dict(enumerate(selected, 1))}
        op._generate_grounded = prepare
        hits, ids = module.official_context("test", {"targets": []}, op)
        self.assertEqual(hits, ranking)
        self.assertEqual(ids, ["a", "b", "note"])
        op._generator.assert_not_called()

    def test_brochure_modes_do_not_share_cached_scope_even_on_exception(self):
        op = SimpleNamespace(CONFIG={"retrieval": {"include_brochure_documents": True}})
        @lru_cache(maxsize=1)
        def cached():
            return op.CONFIG["retrieval"]["include_brochure_documents"]
        for name in ("_brochure_chunks", "_chunks", "_page_index", "_bm25_all",
                     "_spec_bm25_all", "_question_bm25", "_brochure_drop_ids"):
            setattr(op, name, cached)
        self.assertTrue(cached())
        with module.brochure_mode(op, False):
            self.assertFalse(cached())
        self.assertTrue(op.CONFIG["retrieval"]["include_brochure_documents"])
        with module.brochure_mode(op, True):
            self.assertTrue(cached())
        with self.assertRaises(RuntimeError):
            with module.brochure_mode(op, False):
                self.assertFalse(cached())
                raise RuntimeError("test")
        self.assertTrue(cached())


if __name__ == "__main__":
    unittest.main()
