"""쪽 적중을 사실 완전성으로 오인하거나 근거 없음을 정답으로 집계하지 않는지 검증한다."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from functools import lru_cache
from types import SimpleNamespace
from unittest.mock import Mock, patch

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


class ProtectedSnapshotAndFailureReports(unittest.TestCase):
    """다른 PC 재현(보호 스냅샷 준비·누락 안내)과 검사 실패 기록(2026-11-27 PR #61 리뷰 반영)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for rel in ("src/brag/a.py", "src/brag/incremental_index.py", "configs/x.yaml", "data/raw/m.pdf"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(rel, encoding="utf-8")
        self.config = {"protected_snapshot": "runs/env/protected_before.json",
                       "protected_files": {"include": ["src/brag/*.py", "configs/*.yaml", "data/raw/*.pdf", "none/*.py"],
                                           "exclude": ["src/brag/incremental_index.py"]}}
        self.root_patch = patch.object(module, "ROOT", self.root)
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.tmp.cleanup()

    def test_write_snapshot_lists_hashes_and_refuses_overwrite_without_force(self):
        info = module.write_protected_snapshot(self.config)
        self.assertEqual(info["count"], 3)
        saved = json.loads((self.root / "runs/env/protected_before.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(saved), ["configs/x.yaml", "data/raw/m.pdf", "src/brag/a.py"])
        self.assertEqual(saved["src/brag/a.py"], module.file_hash(self.root / "src/brag/a.py"))
        with self.assertRaises(FileExistsError):
            module.write_protected_snapshot(self.config)
        self.assertEqual(module.write_protected_snapshot(self.config, force=True)["count"], 3)

    def test_missing_snapshot_explains_how_to_prepare(self):
        with self.assertRaises(module.MissingProtectedSnapshot) as ctx:
            module.load_protected_snapshot(self.config)
        self.assertIn("--write-protected-snapshot", str(ctx.exception))

    def test_windows_snapshot_paths_are_normalized(self):
        path = self.root / "runs/env/protected_before.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"src\\brag\\a.py": "h"}), encoding="utf-8")
        self.assertEqual(module.load_protected_snapshot(self.config), {"src/brag/a.py": "h"})

    def test_audit_exception_is_recorded_and_replaces_stale_latest(self):
        (self.root / "configs/retrieval_validation.yaml").write_text(
            "output_dir: runs/out\nprotected_snapshot: runs/env/p.json\n", encoding="utf-8")
        latest = self.root / "runs/out/latest.json"
        latest.parent.mkdir(parents=True)
        latest.write_text(json.dumps({"audit": {"status": "pass"}}), encoding="utf-8")
        with patch.object(module, "audit", side_effect=ValueError("ids mismatch")), \
             patch.object(module, "verify_development", return_value={"status": "pass"}), \
             patch.object(module, "file_hash", return_value="h"), \
             patch.object(sys, "argv", ["validate_retrieval.py"]), redirect_stdout(io.TextIOWrapper(io.BytesIO())):
            code = module.main()
        self.assertEqual(code, 1)
        report = json.loads(latest.read_text(encoding="utf-8"))
        self.assertEqual(report["audit"]["status"], "error")
        self.assertEqual(report["audit"]["error_type"], "ValueError")
        self.assertNotIn("comparison", report)
        self.assertEqual(len(list((self.root / "runs/out").glob("audit_*.json"))), 1)

    def test_cached_indexes_cover_brochure_tail_loader(self):
        def live():
            raise AssertionError("실제 임베딩 색인을 만들면 안 됨")
        op = SimpleNamespace(_vector=live, _vector_all=live, _vector_brochures=live)
        with module.cached_vector_indexes(op, "base", "all", "brochures"):
            self.assertEqual((op._vector(), op._vector_all(), op._vector_brochures()), ("base", "all", "brochures"))
        self.assertIs(op._vector_brochures, live)


if __name__ == "__main__":
    unittest.main()
