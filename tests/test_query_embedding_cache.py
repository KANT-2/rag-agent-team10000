import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from brag.query_embedding_cache import QueryEmbeddingCache


class QueryEmbeddingCacheTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "queries.sqlite3"
        self.cache = QueryEmbeddingCache(self.path, "model", 2, "norm-v1")

    def test_reopens_and_fetches_only_misses_in_order(self):
        first = Mock(return_value=np.array([[1, 0], [0, 1]], dtype="float32"))
        np.testing.assert_array_equal(self.cache.encode(["질문", "확장", "질문"], first),
                                      [[1, 0], [0, 1], [1, 0]])
        first.assert_called_once_with(["질문", "확장"])
        reopened = QueryEmbeddingCache(self.path, "model", 2, "norm-v1")
        provider = Mock(return_value=np.array([[-1, 0]], dtype="float32"))
        np.testing.assert_array_equal(reopened.encode(["확장", "질문 ", "질문"], provider, trace="trace"),
                                      [[0, 1], [-1, 0], [1, 0]])
        provider.assert_called_once_with(["질문 "], trace="trace")
        hit = Mock()
        np.testing.assert_array_equal(reopened.encode(["질문", "확장"], hit), [[1, 0], [0, 1]])
        hit.assert_not_called()

    def test_model_dimension_and_normalization_invalidate(self):
        first = Mock(return_value=np.array([[1, 0]], dtype="float32"))
        self.cache.encode(["질문"], first)
        for model, dimensions, normalization in [("other", 2, "norm-v1"),
                                                  ("model", 2, "norm-v2"), ("model", 3, "norm-v1")]:
            vector = np.zeros((1, dimensions), dtype="float32")
            vector[0, 1] = 1
            provider = Mock(return_value=vector)
            cache = QueryEmbeddingCache(self.path, model, dimensions, normalization)
            np.testing.assert_array_equal(cache.encode(["질문"], provider), vector)
            provider.assert_called_once_with(["질문"])

    def test_invalid_vector_is_replaced(self):
        self.cache.encode(["질문"], Mock(return_value=np.array([[1, 0]], dtype="float32")))
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("UPDATE query_vectors SET vector = ?", (b"bad",))
        finally:
            db.close()
        provider = Mock(return_value=np.array([[0, 1]], dtype="float32"))
        np.testing.assert_array_equal(self.cache.encode(["질문"], provider), [[0, 1]])
        provider.assert_called_once_with(["질문"])
        hit = Mock()
        self.cache.encode(["질문"], hit)
        hit.assert_not_called()

    def test_concurrent_miss_uses_first_committed_vector(self):
        competing = QueryEmbeddingCache(self.path, "model", 2, "norm-v1")

        def provider(queries):
            competing.encode(queries, Mock(return_value=np.array([[0, 1]], dtype="float32")))
            return np.array([[1, 0]], dtype="float32")

        np.testing.assert_array_equal(self.cache.encode(["질문"], provider), [[0, 1]])

    def test_corrupt_database_uses_provider(self):
        self.path.write_bytes(b"not a database")
        provider = Mock(return_value=np.array([[1, 0]], dtype="float32"))
        with self.assertLogs("brag.query_embedding_cache", "WARNING"):
            np.testing.assert_array_equal(self.cache.encode(["질문"], provider), [[1, 0]])
        provider.assert_called_once_with(["질문"])
