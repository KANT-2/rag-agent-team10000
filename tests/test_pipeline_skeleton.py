"""검색 공통 함수와 answer() 진입점 테스트. 실행: python -m unittest discover -s tests -v"""
import os
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
# 기본 검색 구성(C)은 4.6GB 모델이 필요하다. 테스트는 빠르게 BM25로 돌리고, 기본값 자체는 아래 테스트로 확인한다.
os.environ.setdefault("BRAG_RETRIEVER", "bm25")
os.environ.setdefault("BRAG_GENERATOR", "none")  # 테스트는 생성 API(과금·네트워크)를 부르지 않는다

from brag.answer import MISSING_MODELS_HELP, answer  # noqa: E402
from brag.retrieval import BM25Retriever, Reranker, VectorRetriever, boost_by_models, filter_by_models, rrf_fuse  # noqa: E402
from brag.runner import run_one  # noqa: E402
from brag.textproc import tokenize  # noqa: E402
from brag.tracing import Trace  # noqa: E402

CHUNKS = Path(__file__).resolve().parents[1] / "data" / "processed" / "chunks.jsonl"


class Tokenize(unittest.TestCase):
    def test_model_tokens_and_bigrams(self):
        t = tokenize("DCP-T830DW에 다용도 용지함이 있나요?")
        for tok in ("dcp-t830dw", "t830dw", "t830", "다용", "용도", "용지", "지함"):
            self.assertIn(tok, t)
        self.assertIn("t830", tokenize("T830 잉크"))          # 줄인 모델명도 같은 토큰으로 만난다
        self.assertIn("adf", tokenize("자동 문서 공급장치(ADF)"))
        self.assertIn("wi-fi", tokenize("Wi-Fi Direct"))


class BM25(unittest.TestCase):
    chunks = [
        {"chunk_id": "inkjet_ko:p0001:001", "document_id": "inkjet_ko", "text": "다용도 용지함에 용지 적재", "applicable_models": ["DCP-T830DW"]},
        {"chunk_id": "inkjet_ko:p0002:001", "document_id": "inkjet_ko", "text": "잉크 탱크 충전", "applicable_models": ["DCP-T530DW"]},
        {"chunk_id": "laser_ko:p0001:001", "document_id": "laser_ko", "text": "용지함에 용지 적재 방법", "applicable_models": ["HL-L2464DW"]},
    ]

    def test_ranking_and_doc_filter(self):
        bm = BM25Retriever(self.chunks)
        top = bm.search("다용도 용지함 적재")
        self.assertEqual(top[0]["chunk_id"], "inkjet_ko:p0001:001")
        only_laser = bm.search("용지함 적재", doc_ids=["laser_ko"])
        self.assertEqual([c["chunk_id"] for c in only_laser], ["laser_ko:p0001:001"])
        self.assertEqual(bm.search("없는단어xyz"), [])

    def test_boost_reorders_but_keeps_all(self):
        by_id = {c["chunk_id"]: c for c in self.chunks}
        ranked = [{"chunk_id": "inkjet_ko:p0001:001", "rank": 1, "score": 1.0},
                  {"chunk_id": "inkjet_ko:p0002:001", "rank": 2, "score": 0.9}]
        out = boost_by_models(ranked, by_id, ["DCP-T530DW"], 0.3)
        self.assertEqual([c["chunk_id"] for c in out], ["inkjet_ko:p0002:001", "inkjet_ko:p0001:001"])
        self.assertEqual(len(out), 2)                       # 모델이 안 맞는 조각도 버리지 않음
        self.assertEqual(out[0]["rank_before"], 2)
        self.assertEqual(boost_by_models(ranked, by_id, [], 0.3)[0]["chunk_id"], "inkjet_ko:p0001:001")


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

    def test_source_weight(self):
        out = rrf_fuse({"broad": ranked("a"), "specific": ranked("b")}, weights={"specific": 2.0})
        self.assertEqual([row["chunk_id"] for row in out], ["b", "a"])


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


def fake_encode(texts):
    """가짜 임베딩: 단어 '용지함'/'잉크'/'용지' 포함 여부로 3차원 벡터 (실제 모델 없이 검색 로직만 확인)."""
    import numpy as np
    rows = [[float("용지함" in t), float("잉크" in t), float("용지" in t) + 0.01] for t in texts]
    m = np.array(rows, dtype="float32")
    return m / np.linalg.norm(m, axis=1, keepdims=True)


class VectorAndRerank(unittest.TestCase):
    chunks = BM25.chunks

    def test_vector_search_doc_filter_and_cache(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "vec.npy"
            v = VectorRetriever(self.chunks, fake_encode, cache)
            self.assertFalse(v.from_cache)
            top = v.search("잉크 충전")
            self.assertEqual(top[0]["chunk_id"], "inkjet_ko:p0002:001")
            only_laser = v.search("용지함", doc_ids=["laser_ko"])
            self.assertEqual([c["chunk_id"] for c in only_laser], ["laser_ko:p0001:001"])
            self.assertTrue(VectorRetriever(self.chunks, fake_encode, cache).from_cache)  # 두 번째는 저장본 사용

    def test_reranker_reorders_and_keeps_rank_before(self):
        by_id = {c["chunk_id"]: c for c in self.chunks}
        cands = [{"chunk_id": "inkjet_ko:p0001:001", "rank": 1, "score": 0.9},
                 {"chunk_id": "inkjet_ko:p0002:001", "rank": 2, "score": 0.8}]
        rr = Reranker(lambda pairs: [float("잉크" in p[1]) for p in pairs])
        out = rr.rerank("잉크 충전", cands, by_id)
        self.assertEqual([c["chunk_id"] for c in out], ["inkjet_ko:p0002:001", "inkjet_ko:p0001:001"])
        self.assertEqual([c["rank_before"] for c in out], [2, 1])
        self.assertEqual(rr.rerank("x", [], by_id), [])

    def test_reranker_passage_models_prefix(self):
        by_id = {c["chunk_id"]: c for c in self.chunks}
        seen = []
        rr = Reranker(lambda pairs: seen.extend(pairs) or [0.0] * len(pairs))
        rr.rerank("q", [{"chunk_id": "inkjet_ko:p0001:001", "rank": 1, "score": 1}], by_id, passage_models=True)
        self.assertTrue(seen[0][1].startswith("[적용 모델: DCP-T830DW]"))

    def test_hybrid_rrf_of_bm25_and_vector(self):
        bm = BM25Retriever(self.chunks).search("다용도 용지함")
        vec = VectorRetriever(self.chunks, fake_encode).search("다용도 용지함")
        fused = rrf_fuse({"bm25": bm, "vector": vec})
        self.assertEqual(fused[0]["chunk_id"], "inkjet_ko:p0001:001")
        self.assertEqual(set(fused[0]["ranks"]), {"bm25", "vector"})


class DefaultConfig(unittest.TestCase):
    def test_default_retriever_is_c_with_rrf(self):
        cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs" / "retrieval.yaml").read_text(encoding="utf-8"))
        self.assertEqual(cfg["retriever"], "hybrid_rerank")
        self.assertEqual(cfg["rerank"]["final"], "rrf_with_hybrid")
        self.assertTrue(cfg["route_by_document"])
        self.assertEqual(cfg["model_boost"], 0.0)
        self.assertIn("BRAG_RETRIEVER=bm25", MISSING_MODELS_HELP)  # 모델 없는 PC 안내


class AnswerEntry(unittest.TestCase):
    def test_out_of_scope_only(self):
        r = answer({"question_id": "x", "question": "DCP-T735DW 잉크 충전 방법"}, Trace())
        self.assertEqual(r["status"], "no_evidence")
        self.assertIn("DCP-T735DW", r["answer"])

    def test_search_or_clear_error(self):
        """chunks.jsonl 이 있으면 질문 모델의 PDF에서 근거를 찾고, 없으면 검색 오류로 기록된다."""
        q = {"question_id": "x", "question": "DCP-T830DW 잉크 충전 방법"}
        a, r = run_one(answer, q, timeout_s=30)
        if CHUNKS.exists():
            self.assertEqual(a["status"], "answered")
            self.assertTrue(a["citations"])
            self.assertTrue(all(c["document_id"] == "inkjet_ko" for c in a["citations"]))  # 잉크젯 모델 → 잉크젯 PDF만
            self.assertEqual(r["documents"], ["inkjet_ko"])
        else:
            self.assertEqual(a["status"], "retrieval_error")

    @unittest.skipUnless(CHUNKS.exists(), "chunks.jsonl 없음")
    def test_query_rewrite_logged_and_models_kept(self):
        import brag.answer as A
        old = dict(A.CONFIG["query_rewrite"])
        A.CONFIG["query_rewrite"]["strip_models"] = True
        try:
            a, r = run_one(answer, {"question_id": "x", "question": "HL-L2464DW에 유선 LAN 있나요?"}, timeout_s=30)
        finally:
            A.CONFIG["query_rewrite"] = old
        self.assertEqual(a["status"], "answered")
        self.assertEqual(r["query_rewrite"]["rewritten"], "유선 LAN 있나요?")
        self.assertEqual(r["query_rewrite"]["models_kept_for_routing_and_generation"], ["HL-L2464DW"])
        self.assertEqual(r["documents"], ["laser_ko"])           # 제품 코드는 문서 제한에 그대로 쓰임
        self.assertIn("bm25_rw", r["candidates"])


if __name__ == "__main__":
    unittest.main()
