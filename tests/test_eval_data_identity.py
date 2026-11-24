"""Evaluation data identity regression tests."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_eval import collect_data_identity
from brag.runner import config_hash, run_config_hash


class EvalDataIdentityTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.chunks = self.root / "chunks.jsonl"
        self.index = self.root / "index.npy"
        self.index.write_bytes(b"test-index")
        self.write_chunks()

    def write_chunks(self, version="0.4", text="original"):
        self.chunks.write_text(
            json.dumps({
                "document_id": "inkjet_ko",
                "chunker_version": version,
                "text": text,
            }) + "\n",
            encoding="utf-8",
        )

    def identity(self):
        return collect_data_identity(self.chunks, self.index)

    def fingerprint(self):
        return run_config_hash(
            "brag.official_pipeline:answer",
            {},
            {},
            {"data_identity": self.identity()},
        )

    def test_same_data_same_hash(self):
        self.assertEqual(self.fingerprint(), self.fingerprint())

    def test_chunk_content_changes_hash(self):
        before = self.fingerprint()
        self.write_chunks(text="modified")
        self.assertNotEqual(before, self.fingerprint())

    def test_index_changes_hash(self):
        before = self.fingerprint()
        self.index.write_bytes(b"modified-index")
        self.assertNotEqual(before, self.fingerprint())

    def test_chunker_version_changes_hash(self):
        before = self.fingerprint()
        self.write_chunks(version="0.5")
        self.assertNotEqual(before, self.fingerprint())
        self.assertEqual(
            self.identity()["chunker_versions"], ["0.5"]
        )

    def test_empty_chunks_rejected(self):
        self.chunks.write_bytes(b"")
        with self.assertRaises(ValueError):
            self.identity()

    def test_legacy_hash_preserved(self):
        pipeline = "brag.demo_pipeline:answer"
        cfg = {"test": True}
        ev = {"timeout_s": 60, "max_retries": 1}

        old = config_hash({
            "pipeline": pipeline,
            "pipeline_config": cfg,
            "eval": ev,
        })

        self.assertEqual(
            old, run_config_hash(pipeline, cfg, ev)
        )


if __name__ == "__main__":
    unittest.main()
