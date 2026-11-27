"""쪽 분산 순위와 쪽 단위 근거(small-to-big) 테스트. 실제 모델·색인을 쓰지 않는다."""
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (PageIndex, alternative_table_rows, build_page_contexts, diversify_pages, page_hits,  # noqa: E402
                                  page_of)
from brag.retrieval import BM25Retriever  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


ALL = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]


def row(cid, page, text, models=ALL, source="document_default", sub="팩스 사양참고"):
    return {"chunk_id": cid, "document_id": "laser_ko", "page_pdf": page, "page_pdf_end": page,
            "page_label": str(page - 7), "title": "레이저 설명서", "section_path": ["부록", "사양"],
            "subsection": sub, "chunk_type": "table_row", "applicable_models": list(models),
            "models_source": source, "text": f"사양 > {sub}\n{text}", "source_url": "https://example.invalid/pdf"}


def note(cid, page, text, sub="팩스 사양참고"):
    c = row(cid, page, text, sub=sub)
    c["chunk_type"] = "text"
    return c


CHUNKS = [
    note("laser_ko:p0625:013", 625, "이 기능은 MFC 모델에서 사용할 수 있습니다."),
    row("laser_ko:p0625:014", 625, "호환성 | ITU-T 수퍼 그룹 3"),
    row("laser_ko:p0625:016", 625, "모뎀 속도 | 33,600 bps(자동 폴백)"),
    row("laser_ko:p0625:018", 625, "자동 양면 송신 | (MFC-L2885DW/MFC-L2880DW) 가능 (ADF에서)",
        models=["MFC-L2885DW"], source="table_cell_models"),
    row("laser_ko:p0625:019", 625, "스캔 너비 | 최대 208 mm"),
    row("laser_ko:p0625:020", 625, "인쇄 너비 | 최대 207.4 mm"),
    row("laser_ko:p0626:001", 626, "그룹 | 최대 20"),
    row("laser_ko:p0626:002", 626, "동보 전송 | 260 위치"),
    row("laser_ko:p0627:001", 627, "스캔 너비 | 최대 210 mm", sub="스캐너 사양"),
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}


class DiversifyPages(unittest.TestCase):
    def test_one_chunk_per_page_first_then_rest_in_order(self):
        fused = [{"chunk_id": c} for c in ["laser_ko:p0625:019", "laser_ko:p0625:020", "laser_ko:p0625:016",
                                           "laser_ko:p0626:001", "laser_ko:p0627:001"]]
        out = [x["chunk_id"] for x in diversify_pages(fused, BY_ID, 1)]
        self.assertEqual(out, ["laser_ko:p0625:019", "laser_ko:p0626:001", "laser_ko:p0627:001",
                               "laser_ko:p0625:020", "laser_ko:p0625:016"])
        self.assertEqual(diversify_pages(fused, BY_ID, 0), fused)

    def test_first_position_of_every_page_never_gets_worse(self):
        rng = random.Random(7)
        ids = list(BY_ID)
        for _ in range(200):
            fused = [{"chunk_id": c} for c in rng.sample(ids, len(ids))]
            for cap in (1, 2):
                out = diversify_pages(fused, BY_ID, cap)
                self.assertEqual(sorted(x["chunk_id"] for x in out), sorted(ids))
                first_before, first_after = {}, {}
                for i, x in enumerate(fused):
                    first_before.setdefault(page_of(BY_ID[x["chunk_id"]]), i)
                for i, x in enumerate(out):
                    first_after.setdefault(page_of(BY_ID[x["chunk_id"]]), i)
                for page, i in first_before.items():
                    self.assertLessEqual(first_after[page], i)


class PageContexts(unittest.TestCase):
    def setUp(self):
        self.index = PageIndex(CHUNKS)

    def test_only_neighbors_of_the_selected_groups_are_kept(self):
        anchor = row("laser_ko:p0625:001", 625, "속도 | 30매", sub="인쇄 사양")
        sibling = note("laser_ko:p0625:002", 625, "단면 기준", sub="인쇄 사양")
        unrelated = row("laser_ko:p0625:003", 625, "중량 | 7 kg", sub="일반 사양")
        chunks = [anchor, sibling, unrelated]
        by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
        final = [{"chunk_id": anchor["chunk_id"]}]
        context = build_page_contexts(final, by_id, PageIndex(chunks), keep_hit_groups=True)[0]
        self.assertIn("단면 기준", context["text"])
        self.assertNotIn("중량", context["text"])
        final[0]["page_hits"] = [unrelated["chunk_id"]]
        context = build_page_contexts(final, by_id, PageIndex(chunks), keep_hit_groups=True)[0]
        self.assertIn("중량", context["text"])

    def test_alternative_table_rows_keep_the_media_and_same_input_limit(self):
        def spec(cid, route, tray, name, value):
            return row(cid, 625, value, sub="인쇄 용지 사양") | {
                "cells": dict(zip(("route", "tray", "name", "value"), (route, tray, name, value)))}

        duplex = spec("duplex", "양면", "자동 양면 인쇄", "용지 무게", "60 - 105 g/m2")
        media = spec("media", "용지 입력", "수동 급지 슬롯", "용지 유형", "일반 용지, 두꺼운 용지")
        weight = spec("weight", "용지 입력", "수동 급지 슬롯", "용지 무게", "60 - 230 g/m2")
        other = spec("other", "용지 입력", "용지함", "용지 무게", "60 - 163 g/m2")
        rows = alternative_table_rows([other, media, weight, duplex], duplex, "두꺼운 용지는?", [ALL[0]])
        self.assertEqual(rows, ["media", "weight"])

    def test_block_is_single_page_and_keeps_anchor_citation_fields(self):
        final = [{"chunk_id": "laser_ko:p0625:019", "page_hits": ["laser_ko:p0625:019", "laser_ko:p0625:020"]},
                 {"chunk_id": "laser_ko:p0626:001"}]
        ctx = build_page_contexts(final, BY_ID, self.index, page_chars=800)
        self.assertEqual([c["chunk_id"] for c in ctx], ["laser_ko:p0625:019", "laser_ko:p0626:001"])
        self.assertEqual({BY_ID[m]["page_pdf"] for m in ctx[0]["context_chunk_ids"]}, {625})
        self.assertEqual(ctx[0]["page_pdf"], 625)
        self.assertIn("스캔 너비 | 최대 208 mm", ctx[0]["text"])
        self.assertIn("인쇄 너비 | 최대 207.4 mm", ctx[0]["text"])
        # 표 행 hit 이면 같은 표의 안내문이 들어간다
        self.assertIn("이 기능은 MFC 모델에서 사용할 수 있습니다.", ctx[0]["text"])

    def test_rows_with_other_models_are_tagged(self):
        ctx = build_page_contexts([{"chunk_id": "laser_ko:p0625:019"}], BY_ID, self.index, page_chars=800)[0]
        self.assertEqual(ctx["applicable_models"], ALL)
        self.assertIn("[적용 모델: MFC-L2885DW] 자동 양면 송신", ctx["text"])
        self.assertIn("[범위 근거: 문서 기본값 (document_default)]", ctx["text"])
        self.assertNotIn(f"[적용 모델: {', '.join(ALL)}] 스캔 너비", ctx["text"])

    def test_budget_limits_neighbours_but_keeps_hits(self):
        ctx = build_page_contexts([{"chunk_id": "laser_ko:p0625:020"}], BY_ID, self.index, page_chars=10)[0]
        self.assertEqual(ctx["context_chunk_ids"], ["laser_ko:p0625:020"])

    def test_same_page_twice_in_final_becomes_one_block(self):
        final = [{"chunk_id": "laser_ko:p0625:019"}, {"chunk_id": "laser_ko:p0625:020"}]
        self.assertEqual(len(build_page_contexts(final, BY_ID, self.index)), 1)

    def test_scope_note_is_carried_to_the_next_page_of_the_same_table(self):
        ctx = build_page_contexts([{"chunk_id": "laser_ko:p0626:001"}], BY_ID, self.index)[0]
        self.assertTrue(ctx["text"].startswith("(PDF 625쪽에서 이어지는 표의 안내) 이 기능은 MFC 모델에서 사용할 수 있습니다."))
        self.assertEqual(ctx["page_pdf"], 626)
        self.assertEqual(ctx["citation_chunk_ids"],
                         ["laser_ko:p0626:001", "laser_ko:p0626:002", "laser_ko:p0625:013"])
        off = build_page_contexts([{"chunk_id": "laser_ko:p0626:001"}], BY_ID, self.index, carry_scope_notes=False)[0]
        self.assertNotIn("MFC 모델에서", off["text"])

    def test_explicit_and_default_scope_are_distinguished(self):
        chunks = [
            row("laser_ko:p0700:001", 700, "기본값 행 | 값", source="document_default"),
            row("laser_ko:p0700:002", 700, "명시 행 | 값", models=["MFC-L2885DW"],
                source="table_cell_models"),
        ]
        by_id = {c["chunk_id"]: c for c in chunks}
        ctx = build_page_contexts(
            [{"chunk_id": chunks[0]["chunk_id"], "page_hits": [c["chunk_id"] for c in chunks]}],
            by_id, PageIndex(chunks), page_chars=800,
        )[0]
        self.assertIn("[범위 근거: 문서 기본값 (document_default)]", ctx["text"])
        self.assertIn("[범위 근거: 원문 명시 (table_cell_models)]", ctx["text"])
        self.assertIn("[적용 모델: MFC-L2885DW] 명시 행", ctx["text"])
        self.assertNotIn("[적용 모델: HL-L2464DW] 기본값 행", ctx["text"])

    def test_page_hits_follow_original_order(self):
        fused = [{"chunk_id": c} for c in ["laser_ko:p0625:020", "laser_ko:p0626:001", "laser_ko:p0625:016"]]
        self.assertEqual(page_hits(fused, BY_ID)[("laser_ko", 625)], ["laser_ko:p0625:020", "laser_ko:p0625:016"])


class ContinuationScope(unittest.TestCase):
    """다음 쪽으로 이어 붙는 조각: 빠른 설정 가이드는 적용 모델이 다르면 표시하고, 설명서는 기존 그대로 둔다."""

    def chunk(self, document, page, seq, text, models):
        return {"chunk_id": f"{document}:p{page:04d}:{seq:03d}", "document_id": document, "page_pdf": page,
                "page_pdf_end": page, "section_path": ["빠른 설정 가이드", "8. 시험 단계"], "subsection": "",
                "chunk_type": "text", "applicable_models": list(models), "models_source": "model_group",
                "text": f"빠른 설정 가이드 > 8. 시험 단계\n{text}"}

    def context(self, document):
        first = self.chunk(document, 4, 1, "첫 쪽 안내", ["DCP-T530DW"])
        chunks = [first, self.chunk(document, 5, 1, "다른 모델 안내", ["MFC-T930DW"]),
                  self.chunk(document, 5, 2, "같은 모델 안내", ["DCP-T530DW"])]
        by_id = {c["chunk_id"]: c for c in chunks}
        return build_page_contexts([{"chunk_id": first["chunk_id"]}], by_id, PageIndex(chunks), continuation_chars=400)[0]

    def test_guide_piece_for_other_models_is_tagged(self):
        context = self.context("inkjet_qsg_ko")
        self.assertIn("(같은 절이 PDF 5쪽으로 이어짐) [적용 모델: MFC-T930DW] 다른 모델 안내 같은 모델 안내", context["text"])
        self.assertEqual(context["citation_chunk_ids"],
                         ["inkjet_qsg_ko:p0004:001", "inkjet_qsg_ko:p0005:001", "inkjet_qsg_ko:p0005:002"])

    def test_manual_piece_is_left_as_before(self):
        self.assertIn("(같은 절이 PDF 5쪽으로 이어짐) 다른 모델 안내 같은 모델 안내", self.context("inkjet_ko")["text"])


class GuideModelVariants(unittest.TestCase):
    """빠른 설정 가이드의 한 단계가 모델 묶음별로 나뉘어 있을 때, 질문 모델용 묶음만 근거에 남긴다 (문장은 시험용 가짜)."""

    DCP = ["DCP-T530DW", "DCP-T830DW"]
    MFC = ["MFC-T930DW"]
    ALL = DCP + MFC

    def chunk(self, page, seq, text, models, source="model_group", step=13, document="inkjet_qsg_ko"):
        title = f"{step}. 시험 단계"
        return {"chunk_id": f"{document}:p{page:04d}:{seq:03d}", "document_id": document, "page_pdf": page,
                "page_pdf_end": page, "section_path": ["빠른 설정 가이드", title], "subsection": "", "step": step,
                "chunk_type": "text", "applicable_models": list(models), "models_source": source,
                "text": f"빠른 설정 가이드 > {title}\n{text}"}

    def setUp(self):
        self.chunks = [
            self.chunk(6, 1, "공통 안내", self.ALL, "document_default"),
            self.chunk(6, 2, "DCP 첫 조작", self.DCP),
            self.chunk(7, 1, "DCP 다음 조작", self.DCP),
            self.chunk(7, 2, "MFC 조작", self.MFC),
            self.chunk(7, 3, "공통 마무리", self.ALL, "document_default"),
        ]
        self.by_id = {c["chunk_id"]: c for c in self.chunks}

    def contexts(self, anchor, targets, hits=(), **options):
        ids = [self.chunks[i]["chunk_id"] for i in hits]
        return build_page_contexts([{"chunk_id": self.chunks[anchor]["chunk_id"], "page_hits": ids}], self.by_id,
                                   PageIndex(self.chunks), continuation_chars=400, variant_models=targets, **options)

    def test_next_page_piece_of_the_asked_model_replaces_the_other_group(self):
        context = self.contexts(0, self.MFC, hits=[0, 1])[0]
        self.assertNotIn("DCP", context["text"])
        self.assertIn("(같은 절이 PDF 7쪽으로 이어짐) [적용 모델: MFC-T930DW] MFC 조작 공통 마무리", context["text"])
        self.assertEqual(context["citation_chunk_ids"],
                         ["inkjet_qsg_ko:p0006:001", "inkjet_qsg_ko:p0007:002", "inkjet_qsg_ko:p0007:003"])

    def test_the_asked_group_keeps_its_own_pieces(self):
        context = self.contexts(0, ["DCP-T830DW"], hits=[0, 1])[0]
        self.assertIn("DCP 첫 조작", context["text"])
        self.assertIn("(같은 절이 PDF 7쪽으로 이어짐) [적용 모델: DCP-T530DW, DCP-T830DW] DCP 다음 조작 공통 마무리",
                      context["text"])
        self.assertNotIn("MFC 조작", context["text"])

    def test_hit_on_the_other_group_moves_to_the_page_of_the_asked_group(self):
        context = self.contexts(1, self.MFC)[0]          # DCP 조각에 걸렸지만 질문은 MFC
        self.assertEqual((context["chunk_id"], context["page_pdf"]), ("inkjet_qsg_ko:p0007:002", 7))
        self.assertIn("MFC 조작", context["text"])
        self.assertNotIn("DCP", context["text"])

    def test_same_page_piece_of_the_asked_model_is_swapped_in(self):
        self.chunks[3] = self.chunk(6, 3, "MFC 조작", self.MFC)      # MFC 묶음이 같은 쪽에 있는 단계
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        context = self.contexts(0, self.MFC, hits=[0, 1])[0]
        self.assertIn("MFC 조작", context["text"])
        self.assertNotIn("DCP 첫 조작", context["text"])
        self.assertIn("inkjet_qsg_ko:p0006:003", context["citation_chunk_ids"])

    def test_both_groups_stay_when_the_question_names_both(self):
        text = self.contexts(0, ["DCP-T830DW", "MFC-T930DW"], hits=[0, 1])[0]["text"]
        self.assertIn("DCP 첫 조작", text)
        self.assertIn("DCP 다음 조작", text)

    def test_unchanged_without_models_and_for_steps_of_one_group_only(self):
        with_models = self.contexts(0, self.MFC, hits=[0, 1])[0]["text"]
        without = self.contexts(0, (), hits=[0, 1])[0]["text"]
        self.assertIn("DCP 첫 조작", without)
        self.assertNotEqual(with_models, without)
        only = [self.chunk(2, 1, "MFC 전용 단계", self.MFC, step=3)]      # 질문 모델용 묶음이 없는 단계는 그대로(범위 근거)
        context = build_page_contexts([{"chunk_id": only[0]["chunk_id"]}], {only[0]["chunk_id"]: only[0]},
                                      PageIndex(only), variant_models=["DCP-T830DW"])[0]
        self.assertIn("MFC 전용 단계", context["text"])

    def test_manual_chunks_are_never_swapped(self):
        chunks = [self.chunk(6, 1, "DCP 설명", self.DCP, document="inkjet_ko"),
                  self.chunk(6, 2, "MFC 설명", self.MFC, document="inkjet_ko")]
        by_id = {c["chunk_id"]: c for c in chunks}
        context = build_page_contexts([{"chunk_id": chunks[0]["chunk_id"]}], by_id, PageIndex(chunks),
                                      variant_models=self.MFC)[0]
        self.assertEqual(context["chunk_id"], "inkjet_ko:p0006:001")
        self.assertIn("DCP 설명", context["text"])


class FakeVector:
    def search_many(self, queries, k=50, doc_ids=None):
        return [[] for _ in queries]


class FakeGenerator:
    def __init__(self):
        self.contexts = None

    def generate(self, question, contexts, detected_models, trace):
        self.contexts = contexts
        trace.add_call("gpt-6-luna", 100, 10)
        return {"status": "answered", "answer": "최대 208 mm", "used_evidence": [1], "served_model": "gpt-6-luna"}


class OfficialAnswerWithPageContexts(unittest.TestCase):
    def test_retrieved_ids_are_page_diverse_and_citation_is_anchor_page(self):
        bm25 = BM25Retriever(CHUNKS)
        spec = BM25Retriever([{**c, "text": op._spec_label_text(c)} for c in CHUNKS])
        gen = FakeGenerator()
        with patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                patch.object(op, "_bm25", return_value=bm25), \
                patch.object(op, "_spec_bm25", return_value=spec), \
                patch.object(op, "_vector", return_value=FakeVector()), \
                patch.object(op, "_page_index", return_value=PageIndex(CHUNKS)), \
                patch.object(op, "_generator", return_value=gen), \
                patch.dict(op.CONFIG["retrieval"], {"max_chunks_per_page": 1, "context_mode": "page",
                                                    "context_k": 5, "final_k": 5}):
            trace = Trace()
            result = op.answer({"question": "MFC-L2885DW 팩스 스캔 너비와 인쇄 너비는?"}, trace)
        final = trace.retrieval["final_ranking"]
        pages = [item["page_pdf"] for item in final]
        n_pages = len({c["page_pdf"] for c in CHUNKS})  # 3쪽뿐이라 4·5위는 같은 쪽의 다음 청크로 채워진다
        self.assertEqual(len(set(pages[:n_pages])), n_pages)
        # 같은 쪽 청크는 근거 하나로 합쳐져 생성 근거는 쪽 수만큼만 생긴다
        self.assertEqual(len(gen.contexts), n_pages)
        self.assertEqual(len({c["page_pdf"] for c in gen.contexts}), n_pages)
        self.assertEqual(result["citations"][0]["pdf_page"], gen.contexts[0]["page_pdf"])
        self.assertEqual(result["citations"][0]["chunk_id"], final[0]["chunk_id"])
        self.assertEqual([c["chunk_id"] for c in result["citations"]], gen.contexts[0]["citation_chunk_ids"])
        self.assertEqual(trace.retrieval["final_context_ids"], [c["chunk_id"] for c in gen.contexts])
        self.assertTrue(all(len(ids) >= 1 for ids in trace.retrieval["context_chunk_ids"]))
        self.assertEqual(trace.retrieval["citation_chunk_ids"],
                         [c["citation_chunk_ids"] for c in gen.contexts])


class ScopedTableRows(unittest.TestCase):
    def test_for_requested_model_skip_explicit_region_exclusion(self):
        from brag.context_builder import scoped_table_rows

        def row(cid, scope):
            return {"chunk_id": cid, "chunk_type": "table_row",
                    "cells": {"kind": "소모품", "scope": scope}}

        chunks = [
            row("other-model", "MFC-L2885DW"),
            row("excluded", "(인도, 한국 및 필리핀 제외) MFC-L2805DW"),
            row("standard", "MFC-L2805DW/MFC-L2885DW"),
            row("regional", "(한국의 경우) MFC-L2805DW"),
            row("free-text", "MFC-L2805DW의 참고용 수치입니다."),
        ]
        selected = scoped_table_rows(chunks, [c["chunk_id"] for c in chunks],
                                     ["MFC-L2805DW"], "한국에서 산 모델의 소모품을 알려 주세요.")
        self.assertEqual(selected, ["regional", "standard"])

    def test_named_rows_come_from_the_same_table_group(self):
        from brag.context_builder import named_table_rows

        rows = [
            {"chunk_id": "paper", "cells": {"group": "급지 슬롯", "item": "일반 용지"}},
            {"chunk_id": "photo", "cells": {"group": "급지 슬롯", "item": "광택지 2, Photo 2"}},
            {"chunk_id": "thick", "cells": {"group": "급지 슬롯", "item": "두꺼운 용지"}},
            {"chunk_id": "other", "cells": {"group": "다른 용지함", "item": "광택지 2, Photo 2"}},
        ]
        found = named_table_rows(rows, rows[0], "급지 슬롯에 광택지를 몇 장까지 넣나요?")
        self.assertEqual(found, ["photo"])

    def test_parallel_table_items_keep_each_requested_row_in_scope(self):
        from brag.context_builder import named_table_rows

        def row(cid, heading, field, models=("MFC-T930DW",), subsection="저장 사양"):
            return {"chunk_id": cid, "chunk_type": "table_row", "section_path": ["부록", "사양"],
                    "subsection": subsection, "applicable_models": models,
                    "cells": {"col1": heading, "col2": field, "col3": "시험용 값"}}

        anchor = row("transmit-format", "팩스 전송", "지원 형식")
        rows = [
            anchor,
            row("receive-color", "팩스 수신", "색상"),
            row("receive-format", "팩스 수신", "지원 형식"),
            row("other-model", "팩스 수신", "지원 형식", models=("MFC-L2805DW",)),
            row("other-subsection", "팩스 수신", "지원 형식", subsection="인쇄 사양"),
        ]
        self.assertEqual(named_table_rows(rows, anchor, "팩스 전송·수신 지원 형식은?"),
                         ["transmit-format", "receive-format"])
        self.assertEqual(named_table_rows(rows, anchor, "팩스 전송 지원 형식은?"), ["transmit-format"])


if __name__ == "__main__":
    unittest.main()


class PrunePageContext(unittest.TestCase):
    """질문과 겹치지 않는 같은 쪽 청크를 빼되, 중심 청크·범위 안내는 남긴다 (2026-11-25 토큰 절약 실험)."""

    def test_keeps_anchor_matches_and_scope_note(self):
        from brag.context_builder import prune_page_context
        def row(i, text, kind="table_row"):
            return {"chunk_id": f"laser_ko:p0622:{i:03d}", "document_id": "laser_ko", "page_pdf": 622,
                    "chunk_type": kind, "text": f"사양 > 일반 사양\n{text}", "section_path": ["부록", "사양"],
                    "subsection": "일반 사양", "applicable_models": ["MFC-L2805DW"], "models_source": "document_default"}
        chunks = [row(1, "무게 | 11.6 kg"), row(2, "소비 전력 (평균) | 피크 | 약 920 W"),
                  row(3, "메모리 용량 | 표준 | 256 MB"), row(4, "이 기능은 MFC 모델에서 사용할 수 있습니다.", "text")]
        by_id = {c["chunk_id"]: c for c in chunks}
        ctx = {**chunks[0], "text": "전체", "context_chunk_ids": [c["chunk_id"] for c in chunks],
               "citation_chunk_ids": [c["chunk_id"] for c in chunks]}
        out = prune_page_context(ctx, by_id, ["피크", "소비", "전력"])
        self.assertEqual(out["context_chunk_ids"], ["laser_ko:p0622:001", "laser_ko:p0622:002", "laser_ko:p0622:004"])
        self.assertIn("920 W", out["text"])
        self.assertNotIn("256 MB", out["text"])
        self.assertEqual(out["pruned_from"], 4)

    def test_no_words_or_nothing_to_drop_returns_same(self):
        from brag.context_builder import prune_page_context
        ctx = {"chunk_id": "a:p0001:001", "document_id": "a", "page_pdf": 1, "context_chunk_ids": []}
        self.assertIs(prune_page_context(ctx, {}, ["전력"]), ctx)
        self.assertIs(prune_page_context(ctx, {}, []), ctx)

    def test_value_rows_after_a_matching_header_row_are_kept(self):
        """값 행에는 열 이름이 없으므로, 질문과 겹치는 숫자 없는 열 이름 행 뒤의 표 행을 함께 남긴다(ext-spec-005)."""
        from brag.context_builder import prune_page_context
        def row(i, text, kind="table_row"):
            return {"chunk_id": f"laser_ko:p0631:{i:03d}", "document_id": "laser_ko", "page_pdf": 631,
                    "chunk_type": kind, "text": f"비품\n{text}", "section_path": ["부록", "비품"], "subsection": "",
                    "applicable_models": ["HL-L2464DW"], "models_source": "document_default"}
        chunks = [row(1, "토너 카트리지 안내", "text"), row(2, "제품 코드 | 대략적인 수명 (페이지 출력량) | 적용 모델"),
                  row(3, "DR2560 | 약 15,000페이지 | HL-L2464DW"), row(4, "주2) 각주 안내", "text"),
                  row(5, "TN2560 | 약 1,200페이지 | HL-L2464DW")]
        by_id = {c["chunk_id"]: c for c in chunks}
        ctx = {**chunks[0], "text": "전체", "context_chunk_ids": [c["chunk_id"] for c in chunks],
               "citation_chunk_ids": [c["chunk_id"] for c in chunks]}
        out = prune_page_context(ctx, by_id, ["드럼", "대략적인", "수명"])
        self.assertIn("15,000페이지", out["text"])
        self.assertNotIn("1,200페이지", out["text"])
        self.assertIn("주2) 각주 안내", out["text"])   # 각주는 질문 낱말이 없어도 남긴다

    def test_matching_rows_missing_from_the_page_context_are_added_in_page_order(self):
        """쪽 뒤쪽에 있어 글자 수 한도에 밀린, 질문과 맞는 표 행을 더 넣는다(F25-14 원격 명령 98 | 3 팩스만)."""
        from brag.context_builder import PageIndex, matching_page_chunks, prune_page_context
        def row(i, text):
            return {"chunk_id": f"laser_ko:p0206:{i:03d}", "document_id": "laser_ko", "page_pdf": 206,
                    "chunk_type": "table_row", "text": f"원격 검색 명령\n{text}", "section_path": ["팩스"],
                    "subsection": "", "applicable_models": ["MFC-L2805DW"], "models_source": "document_default"}
        chunks = [row(1, "원격 명령: 95 | 옵션: 2 팩스 전달 | 변경이 적용"),
                  row(2, "원격 명령: 97 | 옵션: 1 팩스 | 수신 여부 확인"),
                  row(3, "원격 명령: 98 | 옵션: 수신 모드 변경"),
                  row(4, "원격 명령: 98 | 옵션: 3 팩스만 | 긴 비프음이 1회 울리면 변경이 적용")]
        by_id = {c["chunk_id"]: c for c in chunks}
        index = PageIndex(chunks)
        ctx = {**chunks[0], "text": "95행", "context_chunk_ids": [chunks[0]["chunk_id"]],
               "citation_chunk_ids": [chunks[0]["chunk_id"]]}
        words = ["원격", "수신", "모드", "팩스만", "명령", "옵션", "변경"]
        extra = matching_page_chunks(ctx, index, words, 250)
        self.assertEqual([c["chunk_id"] for c in extra], ["laser_ko:p0206:003", "laser_ko:p0206:004"])
        out = prune_page_context(ctx, by_id, words, extra=extra, prune=False)
        self.assertEqual(out["context_chunk_ids"], ["laser_ko:p0206:001", "laser_ko:p0206:003", "laser_ko:p0206:004"])
        self.assertIn("3 팩스만", out["text"])
        self.assertEqual(matching_page_chunks(ctx, index, words, 0), [])

    def test_guide_page_gets_the_following_steps(self):
        """가이드 쪽은 근거에 든 마지막 단계 다음 단계를 이어 붙인다(F25-24). 다른 모델 묶음 조각은 넣지 않는다."""
        from brag.context_builder import PageIndex, matching_page_chunks, prune_page_context
        guide = GuideModelVariants()
        def step(seq, n, text, source="document_default", models=None):
            c = guide.chunk(1, seq, text, models or guide.ALL, source, step=n, document="laser_qsg_ko")
            return c
        chunks = [step(1, 1, "포장재 제거"), step(2, 2, "용지 넣기"), step(3, 3, "전원 켜기"),
                  step(4, 4, "DCP 전용 조작", "model_group", guide.DCP)]
        by_id = {c["chunk_id"]: c for c in chunks}
        ctx = {**chunks[0], "text": "1단계", "context_chunk_ids": [chunks[0]["chunk_id"]],
               "citation_chunk_ids": [chunks[0]["chunk_id"]]}
        extra = matching_page_chunks(ctx, PageIndex(chunks), ["설치", "순서"], 250)
        self.assertEqual([c["chunk_id"] for c in extra], ["laser_qsg_ko:p0001:002", "laser_qsg_ko:p0001:003"])
        out = prune_page_context(ctx, by_id, ["설치", "순서"], extra=extra, prune=True)
        self.assertIn("전원 켜기", out["text"])
        self.assertIn("포장재 제거", out["text"])   # 가이드 쪽은 prune=True 여도 빼지 않는다

    def test_quick_setup_guide_page_is_not_pruned(self):
        """가이드 쪽은 단계를 빼면 순서가 끊기므로 질문 낱말과 겹치지 않아도 그대로 둔다."""
        from brag.context_builder import prune_page_context
        guide = GuideModelVariants()
        guide.setUp()
        context = guide.contexts(0, guide.MFC, hits=[0, 1])[0]
        self.assertIs(prune_page_context(context, guide.by_id, ["전혀", "없는", "낱말"]), context)
