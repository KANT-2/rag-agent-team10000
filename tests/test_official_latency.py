"""공식 경로의 외부 호출 수·시간 예산·견고성 테스트. 실제 OpenAI API와 청크 파일 없이 가짜로 확인한다."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.retrieval import BM25Retriever, VectorRetriever, rrf_fuse  # noqa: E402
from brag.tracing import RetryableError, Trace  # noqa: E402

CHUNKS = [
    {"chunk_id": "laser_ko:p0622:001", "document_id": "laser_ko", "page_pdf": 622, "page_label": "615",
     "title": "사양", "section_path": ["부록", "사양"], "applicable_models": ["MFC-L2805DW"],
     "models_source": "table_cell_models", "text": "사양 > 일반 사양\n소비 전력 | 피크 약 920 W"},
    {"chunk_id": "laser_ko:p0622:002", "document_id": "laser_ko", "page_pdf": 622, "page_label": "615",
     "title": "사양", "section_path": ["부록", "사양"], "applicable_models": ["MFC-L2805DW"],
     "models_source": "table_cell_models", "text": "사양 > 일반 사양\n소비 전력 (저소음 모드) | 약 270 W"},
    {"chunk_id": "laser_ko:p0100:001", "document_id": "laser_ko", "page_pdf": 100, "page_label": "93",
     "title": "용지", "section_path": ["용지 취급"], "applicable_models": ["MFC-L2805DW"],
     "models_source": "document_default", "text": "용지 넣기\n용지함에 용지를 넣고 소비 전력을 줄입니다"},
    {"chunk_id": "inkjet_ko:p0456:001", "document_id": "inkjet_ko", "page_pdf": 456, "page_label": "450",
     "title": "사양", "section_path": ["부록", "사양"], "applicable_models": ["DCP-T830DW"],
     "models_source": "document_default", "text": "사양 > 일반 사양\n프린터 유형 | 잉크젯"},
]
QUESTION = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"


def _vec(text: str, dim: int = 16):
    """질의 문장마다 같은 값이 나오는 가짜 벡터(토큰 해시)."""
    v = np.zeros(dim, dtype="float32")
    for i, ch in enumerate(text):
        v[(ord(ch) + i) % dim] += 1.0
    return v / max(float(np.linalg.norm(v)), 1e-12)


class CountingEmbedder:
    """OpenAIEmbedder 와 같은 호출 모양(texts, timeout=)을 흉내 내며 API 호출 수를 센다."""

    def __init__(self, fail: Exception | None = None, delay_s: float = 0.0):
        self.calls: list[tuple[list[str], float | None]] = []
        self.fail, self.delay_s = fail, delay_s

    def __call__(self, texts, timeout=None):
        self.calls.append((list(texts), timeout))
        if self.delay_s:
            time.sleep(self.delay_s)
        if self.fail is not None:
            raise self.fail
        return np.stack([_vec(t) for t in texts])


class FakeGenerator:
    def __init__(self):
        self.calls = []

    def generate(self, question, contexts, models, trace, timeout=None):
        self.calls.append({"n_contexts": len(contexts), "timeout": timeout})
        trace.add_call("gpt-6-luna", 100, 10)
        return {"status": "answered", "answer": "약 920 W입니다.", "used_evidence": [1] if contexts else [],
                "served_model": "gpt-6-luna"}


class OfficialPathFixture(unittest.TestCase):
    def install(self, embedder, cache_size=512, generator=None):
        by_id = {c["chunk_id"]: c for c in CHUNKS}
        qcache = op.QueryEmbeddingCache(embedder, cache_size)
        vector = VectorRetriever(CHUNKS, lambda texts: np.stack([_vec(t) for t in texts]), None,
                                 query_encode=qcache)
        bm25, spec = BM25Retriever(CHUNKS), BM25Retriever([{**c, "text": op._spec_label_text(c)} for c in CHUNKS])
        self.generator = generator or FakeGenerator()
        from brag.context_builder import PageIndex
        page_index = PageIndex(CHUNKS)
        for name, value in {"_chunks": lambda: (CHUNKS, by_id), "_bm25": lambda: bm25, "_spec_bm25": lambda: spec,
                            "_vector": lambda require_index=False: vector, "_generator": lambda: self.generator,
                            "_page_index": lambda: page_index, "_spec_row_label_patterns": lambda: ()}.items():
            p = mock.patch.object(op, name, value)
            p.start()
            self.addCleanup(p.stop)
        return vector


class OneEmbeddingCallPerQuestion(OfficialPathFixture):
    def test_original_and_rewrite_are_embedded_in_one_call(self):
        emb = CountingEmbedder()
        self.install(emb)
        op.retrieve(QUESTION, detect_models(QUESTION), Trace())
        self.assertEqual(len(emb.calls), 1)                       # 예전 코드: 질의마다 1번씩 2번
        texts, timeout = emb.calls[0]
        self.assertEqual(texts[0], QUESTION)
        self.assertEqual(len(texts), 2)
        self.assertNotIn("L2805", texts[1])
        self.assertEqual(timeout, op.CONFIG["embedding"]["query_timeout_s"])

    def test_same_question_again_makes_no_api_call(self):
        emb = CountingEmbedder()
        self.install(emb)
        first = op.retrieve(QUESTION, detect_models(QUESTION), Trace())
        second = op.retrieve(QUESTION, detect_models(QUESTION), Trace())
        self.assertEqual(len(emb.calls), 1)
        self.assertEqual([r["chunk_id"] for r in first], [r["chunk_id"] for r in second])

    def test_cache_off_still_one_call_per_question(self):
        emb = CountingEmbedder()
        self.install(emb, cache_size=0)
        op.retrieve(QUESTION, detect_models(QUESTION), Trace())
        op.retrieve(QUESTION, detect_models(QUESTION), Trace())
        self.assertEqual(len(emb.calls), 2)

    def test_ranking_equals_sequential_per_query_search(self):
        """한 번 호출·BM25 병행으로 바꿔도 RRF 결과는 예전 방식(질의마다 차례로 검색)과 같다."""
        vector = self.install(CountingEmbedder())
        found = detect_models(QUESTION)
        trace = Trace()
        final = op.retrieve(QUESTION, found, trace)
        cfg = op.CONFIG["retrieval"]
        docs = ["laser_ko"]
        rewrite = trace.retrieval["query_rewrite"]["rewritten"]
        rankings = {}
        for suffix, q in {"original": QUESTION, "rewrite": rewrite}.items():
            rankings[f"bm25_{suffix}"] = op._bm25().search(q, k=cfg["per_retriever_k"], doc_ids=docs)
            rankings[f"vector_{suffix}"] = vector.search(q, k=cfg["per_retriever_k"], doc_ids=docs)
        weights = None
        spec_weight = op._spec_label_weight(QUESTION)
        if spec_weight > 0:
            rankings["bm25_spec_labels"] = op._spec_bm25().search(rewrite, k=cfg["per_retriever_k"], doc_ids=docs)
            weights = {"bm25_spec_labels": spec_weight}
        fused = rrf_fuse(rankings, k=cfg["rrf_k"], weights=weights)
        by_id = {c["chunk_id"]: c for c in CHUNKS}
        expected = op.diversify_pages(fused, by_id, cfg.get("max_chunks_per_page", 0))[:cfg["final_k"]]
        self.assertEqual([r["chunk_id"] for r in final], [r["chunk_id"] for r in expected])
        self.assertEqual([r["score"] for r in final], [r["score"] for r in expected])


class EmbeddingFailureFallsBackToBm25(OfficialPathFixture):
    def test_retryable_embedding_error_keeps_bm25_ranking(self):
        self.install(CountingEmbedder(fail=RetryableError("연결 오류", stage="retrieval")))
        trace = Trace()
        final = op.retrieve(QUESTION, detect_models(QUESTION), trace)
        self.assertTrue(final)
        self.assertTrue(trace.retrieval["vector_error"].startswith("RetryableError"))
        self.assertFalse(any(name.startswith("vector_") for name in trace.retrieval["candidates"]))

    def test_fallback_can_be_turned_off(self):
        self.install(CountingEmbedder(fail=RetryableError("연결 오류", stage="retrieval")))
        with mock.patch.dict(op.CONFIG["embedding"], {"fallback_to_bm25": False}):
            with self.assertRaises(RetryableError):
                op.retrieve(QUESTION, detect_models(QUESTION), Trace())

    def test_embedding_timeout_is_skipped_when_deadline_is_too_close(self):
        emb = CountingEmbedder()
        self.install(emb)
        trace = Trace(deadline=time.monotonic() + op.CONFIG["generation"]["min_start_s"])  # 생성 몫만 남음
        final = op.retrieve(QUESTION, detect_models(QUESTION), trace)
        self.assertTrue(final)                                 # BM25 로 순위는 만든다
        self.assertEqual(emb.calls, [])                        # 임베딩 API 는 부르지 않는다
        self.assertTrue(trace.retrieval["vector_error"].startswith("DeadlineExceeded"))


class DeadlineBudget(OfficialPathFixture):
    def test_no_paid_call_starts_after_deadline(self):
        emb = CountingEmbedder()
        self.install(emb)
        with self.assertRaises(op.DeadlineExceeded):
            op.answer({"question": QUESTION}, Trace(deadline=time.monotonic() - 1))
        self.assertEqual(emb.calls, [])                        # 임베딩도
        self.assertEqual(self.generator.calls, [])             # 생성도 시작하지 않는다

    def test_call_timeouts_are_clipped_to_the_deadline(self):
        emb = CountingEmbedder()
        self.install(emb)
        deadline = time.monotonic() + 6.0
        out = op.answer({"question": QUESTION}, Trace(deadline=deadline))
        self.assertEqual(out["status"], "answered")
        emb_timeout = emb.calls[0][1]
        self.assertLessEqual(emb_timeout, 6.0 - op.CONFIG["generation"]["min_start_s"])
        gen_timeout = self.generator.calls[0]["timeout"]
        self.assertLessEqual(gen_timeout, 6.0)
        self.assertGreater(gen_timeout, 5.0)

    def test_without_deadline_behaves_as_before(self):
        self.install(CountingEmbedder())
        out = op.answer({"question": QUESTION}, Trace())
        self.assertEqual(out["status"], "answered")
        self.assertIsNone(self.generator.calls[0]["timeout"])  # 클라이언트 기본 시간 제한(generation.timeout_s)


class PrebuiltIndex(unittest.TestCase):
    def test_required_index_is_not_built_with_paid_embeddings(self):
        emb = CountingEmbedder()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                VectorRetriever(CHUNKS, emb, Path(tmp) / "missing.npy", require_cache=True)
        self.assertEqual(emb.calls, [])

    def test_index_with_wrong_row_count_is_not_used(self):
        import json

        emb = CountingEmbedder()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vec.npy"
            np.save(path, np.zeros((len(CHUNKS) - 1, 16), dtype="float32"))   # 쓰다 만 색인
            Path(str(path) + ".ids.json").write_text(json.dumps([c["chunk_id"] for c in CHUNKS]), encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                VectorRetriever(CHUNKS, emb, path, require_cache=True)
            rebuilt = VectorRetriever(CHUNKS, emb, path)          # 허용하면 다시 만들고 원자적으로 저장
            self.assertFalse(rebuilt.from_cache)
            self.assertEqual(np.load(path).shape[0], len(CHUNKS))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["vec.npy", "vec.npy.ids.json"])
            again = VectorRetriever(CHUNKS, emb, path, require_cache=True)
            self.assertTrue(again.from_cache)
        self.assertEqual(len(emb.calls), 1)


class SingletonUnderConcurrency(unittest.TestCase):
    N = 8

    def _hammer(self, getter):
        barrier = threading.Barrier(self.N)
        results = []

        def worker():
            barrier.wait()
            results.append(getter())

        threads = [threading.Thread(target=worker) for _ in range(self.N)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return results

    def test_singleton_builds_once(self):
        builds = []

        @op._singleton
        def slow():
            builds.append(1)
            time.sleep(0.05)
            return object()

        results = self._hammer(slow)
        self.assertEqual(len(builds), 1)
        self.assertEqual(len({id(r) for r in results}), 1)

    def test_plain_lru_cache_can_build_more_than_once(self):
        """예전 방식(functools.lru_cache)의 문제를 기록: 첫 호출이 끝나기 전 동시 호출은 다시 만든다."""
        from functools import lru_cache

        builds = []

        @lru_cache(maxsize=1)
        def slow():
            builds.append(1)
            time.sleep(0.05)
            return object()

        self._hammer(slow)
        self.assertGreater(len(builds), 1)


if __name__ == "__main__":
    unittest.main()
