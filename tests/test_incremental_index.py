"""색인 보존·재사용과 손상/생성 실패 시의 파일 상태를 검증한다."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brag.incremental_index import build_shard, cache_path, file_hash  # noqa: E402
from brag.retrieval import VectorRetriever  # noqa: E402


class IncrementalIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "chunks.jsonl"
        self.rows = [{"chunk_id": f"doc:p0001:{i:03d}", "document_id": "doc", "text": f"fixture {i}",
                      "chunker_version": "test", "version": "v1"} for i in (1, 2)]
        self.source.write_text("\n".join(json.dumps(r) for r in self.rows), encoding="utf-8")
        self.spec = {"model": "test-model", "dimensions": 2, "normalization": "l2-float32-v1"}
        self.matrix = np.eye(2, dtype="float32")
        self.path = cache_path(self.root, self.spec["model"], file_hash(self.source))

    def build(self, **kwargs):
        return build_shard(self.source, self.root, self.spec, **kwargs)

    def create(self):
        return self.build(provider=Mock(return_value=self.matrix))

    def test_repeated_build_calls_provider_once_and_preserves_bytes(self):
        provider = Mock(return_value=self.matrix)
        self.assertEqual(self.build(provider=provider)["created_rows"], 2)
        before = {p.name: p.read_bytes() for p in self.root.glob("*.npy*")}
        self.assertEqual(self.build(provider=provider)["status"], "reused")
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.npy*")})

    def test_legacy_cache_loads_without_embedding_or_metadata_rewrite(self):
        np.save(self.path, self.matrix)
        Path(str(self.path) + ".ids.json").write_text(json.dumps([r["chunk_id"] for r in self.rows]), encoding="utf-8")
        provider = Mock(side_effect=AssertionError("보존 대상 임베딩 호출"))
        result = self.build(provider=provider, allow_create=False)
        self.assertEqual(result["status"], "reused")
        self.assertFalse(Path(str(self.path) + ".meta.json").exists())
        provider.assert_not_called()

    def test_missing_protected_index_never_calls_provider(self):
        provider = Mock()
        with self.assertRaises(FileNotFoundError):
            self.build(provider=provider, allow_create=False)
        provider.assert_not_called()

    def test_check_only_never_creates_cache(self):
        provider = Mock()
        self.assertEqual(self.build(provider=provider, check_only=True)["status"], "missing")
        provider.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_invalid_response_leaves_no_partial_cache(self):
        for bad in (np.ones((1, 2)), np.zeros((2, 2)), np.full((2, 2), np.nan)):
            with self.subTest(shape=bad.shape):
                with self.assertRaises(ValueError):
                    self.build(provider=lambda _: bad)
                self.assertEqual(list(self.root.glob("*.npy*")), [])

    def test_provider_failure_leaves_no_cache_or_lock(self):
        with self.assertRaises(ConnectionError):
            self.build(provider=Mock(side_effect=ConnectionError))
        self.assertEqual(list(self.root.glob("*.npy*")), [])

    def test_existing_wrong_id_order_is_not_overwritten(self):
        self.create()
        side = Path(str(self.path) + ".ids.json")
        side.write_text(json.dumps([r["chunk_id"] for r in reversed(self.rows)]), encoding="utf-8")
        before = self.path.read_bytes()
        provider = Mock()
        with self.assertRaises(ValueError):
            self.build(provider=provider)
        self.assertEqual(self.path.read_bytes(), before)
        provider.assert_not_called()

    def test_incomplete_existing_cache_is_not_repaired_by_embedding(self):
        np.save(self.path, self.matrix)
        before = self.path.read_bytes()
        provider = Mock()
        with self.assertRaises(FileNotFoundError):
            self.build(provider=provider)
        self.assertEqual(self.path.read_bytes(), before)
        provider.assert_not_called()

    def test_wrong_normalization_in_metadata_is_rejected(self):
        self.create()
        meta = Path(str(self.path) + ".meta.json")
        value = json.loads(meta.read_text(encoding="utf-8"))
        value["normalization"] = "other"
        meta.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build(check_only=True)

    def test_valid_but_changed_matrix_fails_manifest_hash(self):
        self.create()
        np.save(self.path, self.matrix[::-1])
        with self.assertRaises(ValueError):
            self.build(check_only=True)

    def test_source_change_during_encoding_is_not_published(self):
        def changing(_):
            self.source.write_text(self.source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            return self.matrix
        with self.assertRaises(ValueError):
            self.build(provider=changing)
        self.assertEqual(list(self.root.glob("*.npy*")), [])

    def test_metadata_publish_failure_rolls_back_new_pair(self):
        from brag import incremental_index as module
        original = module.atomic_json
        def fail_meta(path, value):
            if str(path).endswith(".meta.json"):
                raise OSError("fixture")
            return original(path, value)
        with patch.object(module, "atomic_json", side_effect=fail_meta):
            with self.assertRaises(OSError):
                self.create()
        self.assertEqual(list(self.root.glob("*.npy*")), [])

    def test_existing_loader_reads_new_cache_without_encoder(self):
        self.create()
        encoder = Mock(side_effect=AssertionError("재사용 경로에서 임베딩 호출"))
        loaded = VectorRetriever(self.rows, encoder, self.path)
        self.assertTrue(loaded.from_cache)
        np.testing.assert_array_equal(loaded.matrix, self.matrix)
        encoder.assert_not_called()

    def test_duplicate_chunks_fail_before_provider_call(self):
        self.source.write_text("\n".join(json.dumps(self.rows[0]) for _ in range(2)), encoding="utf-8")
        provider = Mock()
        with self.assertRaises(ValueError):
            self.build(provider=provider)
        provider.assert_not_called()

    def test_adding_shard_preserves_old_cache_and_only_encodes_new_rows(self):
        self.create()
        old_files = {p: p.read_bytes() for p in self.root.glob("*.npy*")}
        extra = self.root / "extra.jsonl"
        extra.write_text(json.dumps({**self.rows[0], "chunk_id": "extra:p0001:001", "document_id": "extra"}), encoding="utf-8")
        provider = Mock(return_value=self.matrix[:1])
        result = build_shard(extra, self.root, self.spec, provider=provider)
        self.assertEqual(result["created_rows"], 1)
        self.assertEqual(provider.call_args.args[0], [self.rows[0]["text"]])
        for path, content in old_files.items():
            self.assertEqual(path.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
