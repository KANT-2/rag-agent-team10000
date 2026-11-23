"""공식 answer()의 거부·인용·범위 밖 처리 테스트(src/brag/response_guard.py). 가짜 생성기·가짜 색인만 쓴다(네트워크 없음).
임베딩 실패 시 BM25 대체는 tests/test_official_latency.py 에서 본다."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.tracing import Trace  # noqa: E402


def chunk(i, text, page=None):
    page = page or 600 + i
    return {"chunk_id": f"laser_ko:p{page:04d}:{i:03d}", "document_id": "laser_ko", "page_pdf": page,
            "page_pdf_end": page, "page_label": str(page - 7), "title": "레이저 설명서", "section_path": ["사양"],
            "source_url": "https://example.invalid/laser.pdf", "applicable_models": ["MFC-L2805DW"],
            "models_source": "document_default", "text": text}


CHUNKS = [chunk(i, f"사양\n관련 없는 행 {i}") for i in range(1, 13)]
CHUNKS[2] = chunk(3, "사양 > 일반 사양\n소비 전력 | 피크 약 920 W")
BY_ID = {c["chunk_id"]: c for c in CHUNKS}


class FakeGen:
    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), []

    def generate(self, question, contexts, models, trace, timeout=None):
        self.calls.append([c["chunk_id"] for c in contexts])
        trace.add_call("gpt-6-luna", 100, 10)
        out = dict(self.outputs.pop(0))
        out.setdefault("served_model", "gpt-6-luna")
        return out


def fake_retrieve(text, found, trace):
    fused = [{"chunk_id": c["chunk_id"], "rank": r, "score": 1.0 / r} for r, c in enumerate(CHUNKS, 1)]
    final = [dict(x) for x in fused[:5]]
    trace.retrieval = {"candidates": {"fused": fused}, "final_ranking": final}
    return final


class AnswerGuard(unittest.TestCase):
    def run_answer(self, outputs, question="MFC-L2805DW의 피크 소비 전력은 얼마입니까?", augment="unsupported"):
        gen = FakeGen(outputs)
        trace = Trace()
        with mock.patch.object(op, "_generator", return_value=gen), \
                mock.patch.object(op, "retrieve", side_effect=fake_retrieve), \
                mock.patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                mock.patch.object(op, "_bm25", return_value=SimpleNamespace(idf=None)), \
                mock.patch.dict(op.CONFIG["generation"], {"citation_augment": augment}), \
                mock.patch.dict(op.CONFIG["retrieval"], {"context_k": 4, "final_k": 5, "context_mode": "chunk"}):
            out = op.answer({"question": question}, trace)
        return out, gen, trace

    def test_answered_with_citation_is_kept_single_call(self):
        out, gen, trace = self.run_answer([{"status": "answered", "answer": "관련 없는 행 2 입니다", "used_evidence": [2]}])
        self.assertEqual(len(gen.calls), 1)
        self.assertEqual(len(trace.calls), 1)                              # LLM 을 다시 부르지 않는다
        self.assertEqual(out["status"], "answered")
        self.assertEqual([c["pdf_page"] for c in out["citations"]], [602])

    def test_refusal_never_carries_citations(self):
        out, _, _ = self.run_answer([{"status": "no_evidence", "answer": "확인할 수 없습니다.", "used_evidence": [1, 2]}])
        self.assertEqual((out["status"], out["citations"]), ("no_evidence", []))

    def test_uncited_refusal_text_marked_answered_becomes_abstention(self):
        out, _, _ = self.run_answer([{"status": "answered", "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
                                      "used_evidence": []}])
        self.assertEqual((out["status"], out["citations"]), ("no_evidence", []))

    def test_uncited_answer_gets_answer_grounded_citation(self):
        out, _, _ = self.run_answer([{"status": "answered", "answer": "피크 약 920 W", "used_evidence": []}])
        self.assertEqual([c["pdf_page"] for c in out["citations"]], [603])
        out, _, _ = self.run_answer([{"status": "answered", "answer": "예.", "used_evidence": []}])
        self.assertEqual([c["pdf_page"] for c in out["citations"]], [601])   # 겹침이 없으면 1번 근거

    def test_unsupported_citation_gets_one_supporting_page(self):
        out, _, _ = self.run_answer([{"status": "answered", "answer": "피크 약 920 W입니다.", "used_evidence": [1]}])
        self.assertEqual([c["pdf_page"] for c in out["citations"]], [601, 603])   # 모델 인용 순서 유지 + 1개
        out, _, _ = self.run_answer([{"status": "answered", "answer": "피크 약 920 W입니다.", "used_evidence": [1]}],
                                    augment=False)
        self.assertEqual([c["pdf_page"] for c in out["citations"]], [601])

    def test_out_of_scope_answer_text_is_not_a_hallucinated_answer(self):
        gen = FakeGen([{"status": "answered", "answer": "DCP-T735DW는 잉크젯 복합기입니다.", "used_evidence": []}])
        with mock.patch.object(op, "_generator", return_value=gen):
            out = op.answer({"question": "DCP-T735DW의 무게는?"}, Trace())
        self.assertEqual(out["status"], "no_evidence")
        self.assertEqual(out["answer"], op.OUT_OF_SCOPE_MESSAGE)
        gen = FakeGen([{"status": "no_evidence", "answer": "DCP-T735DW는 평가 대상 모델이 아닙니다.", "used_evidence": []}])
        with mock.patch.object(op, "_generator", return_value=gen):
            out = op.answer({"question": "DCP-T735DW의 무게는?"}, Trace())
        self.assertEqual(out["answer"], "DCP-T735DW는 평가 대상 모델이 아닙니다.")


if __name__ == "__main__":
    unittest.main()
