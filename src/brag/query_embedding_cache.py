"""공식 검색에서 질의 벡터만 재사용하는 파일 캐시."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np


logger = logging.getLogger(__name__)
VECTOR_DTYPE = np.dtype("<f4")


class QueryEmbeddingCache:
    def __init__(self, path: Path, model: str, dimensions: int, normalization: str):
        self.path = path
        self.dimensions = dimensions
        self.namespace = json.dumps(["query-embedding-v1", model, dimensions, normalization]).encode("utf-8")

    def _key(self, query: str) -> str:
        return hashlib.sha256(self.namespace + b"\0" + query.encode("utf-8")).hexdigest()

    def _read(self, db: sqlite3.Connection, key: str) -> np.ndarray | None:
        row = db.execute("SELECT vector FROM query_vectors WHERE key = ?", (key,)).fetchone()
        if row is None or not isinstance(row[0], bytes) or len(row[0]) != self.dimensions * VECTOR_DTYPE.itemsize:
            return None
        vector = np.frombuffer(row[0], dtype=VECTOR_DTYPE)
        return vector if self._valid(vector) else None

    def _valid(self, vector: np.ndarray) -> bool:
        return (vector.shape == (self.dimensions,) and bool(np.isfinite(vector).all())
                and bool(np.isclose(np.linalg.norm(vector), 1.0, atol=1e-4)))

    def encode(self, queries: list[str], provider, **kwargs) -> np.ndarray:
        if not queries:
            return provider(queries, **kwargs)
        keys = {self._key(query): query for query in queries}
        vectors: dict[str, np.ndarray] = {}
        try:
            if self.path.is_file():
                with closing(sqlite3.connect(self.path, timeout=0.05)) as db:
                    vectors = {key: vector for key in keys if (vector := self._read(db, key)) is not None}
        except (OSError, sqlite3.Error) as exc:
            logger.warning("질의 임베딩 캐시 읽기 실패 (%s)", type(exc).__name__)
            return provider(queries, **kwargs)

        missing = [key for key in keys if key not in vectors]
        if missing:
            fresh = provider([keys[key] for key in missing], **kwargs)
            if fresh.shape != (len(missing), self.dimensions):
                raise ValueError("질의 임베딩 응답 차원이 검색 색인과 다릅니다.")
            vectors.update(zip(missing, fresh))
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with closing(sqlite3.connect(self.path, timeout=0.05)) as db, db:
                    # 공급자 호출은 트랜잭션 밖에서 한다. 동시 미스는 먼저 저장된 정상 벡터를 채택한다.
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("CREATE TABLE IF NOT EXISTS query_vectors (key TEXT PRIMARY KEY, vector BLOB NOT NULL)")
                    for key in missing:
                        saved = self._read(db, key)
                        if saved is not None:
                            vectors[key] = saved
                        elif self._valid(vectors[key]):
                            blob = vectors[key].astype(VECTOR_DTYPE, copy=False).tobytes()
                            db.execute("INSERT OR REPLACE INTO query_vectors VALUES (?, ?)", (key, blob))
            except (OSError, sqlite3.Error) as exc:
                logger.warning("질의 임베딩 캐시 저장 실패 (%s)", type(exc).__name__)

        return np.stack([vectors[self._key(query)] for query in queries]).astype("float32", copy=False)
