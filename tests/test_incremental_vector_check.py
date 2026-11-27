"""회귀 지표의 문서/쪽 구분과 색인 부재 시 API 비호출을 검증한다."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
spec = importlib.util.spec_from_file_location("incremental_vector_check", ROOT / "scripts/check_vector_incremental.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class IncrementalVectorCheck(unittest.TestCase):
    def test_page_match_needs_same_document(self):
        by_id = {"other:p0005:001": {"document_id": "other", "page_pdf": 5}}
        result = module.metrics({"gold_evidence": [{"document_id": "doc", "page_pdf": 5}]},
                                [{"chunk_id": "other:p0005:001"}], by_id, 5)
        self.assertFalse(result["hit_at_k"])

    def test_page_span_and_reciprocal_rank(self):
        by_id = {"a": {"document_id": "doc", "page_pdf": 2},
                 "b": {"document_id": "doc", "page_pdf": 4, "page_pdf_end": 6}}
        result = module.metrics({"gold_evidence": [{"document_id": "doc", "page_pdf": 5}]},
                                [{"chunk_id": "a"}, {"chunk_id": "b"}], by_id, 5)
        self.assertEqual(result["reciprocal_rank_at_k"], 0.5)
        self.assertEqual(result["labeled_page_recall"], 1)

    def test_two_documents_need_both_in_candidates(self):
        by_id = {"a": {"document_id": "manual", "page_pdf": 2}}
        result = module.metrics({"gold_evidence": [{"document_id": "manual", "page_pdf": 2},
                                                   {"document_id": "brochure", "page_pdf": 6}]},
                                [{"chunk_id": "a"}], by_id, 5)
        self.assertTrue(result["hit_at_k"])
        self.assertFalse(result["all_labeled_documents_in_candidates"])
        self.assertEqual(result["labeled_page_recall"], 0.5)

    def test_no_gold_is_not_reported_as_answerable(self):
        result = module.metrics({}, [], {}, 5)
        self.assertFalse(result["has_gold"])
        self.assertIsNone(result["labeled_page_recall"])

    def test_missing_index_blocks_before_query_api_or_questions_read(self):
        config = {"embedding": {"model": "fixture"}, "cache_dir": "indexes",
                  "shards": [{"chunks": "missing.jsonl"}]}
        with patch.object(module, "build_shard", return_value={"status": "missing"}), \
                patch.object(module, "OpenAIEmbedder") as provider:
            result = module.run(config, ROOT / "fixture.yaml", Mock())
        self.assertEqual(result["status"], "blocked_missing_index")
        self.assertEqual(result["questions_executed"], 0)
        provider.assert_not_called()


if __name__ == "__main__":
    unittest.main()
