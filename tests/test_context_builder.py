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
    def test_single_spec_keeps_named_table_condition_when_ranked_below_page_cut(self):
        conditions = [
            ("인쇄", "470 W"),
            ("복사", "480 W"),
            ("피크", "920 W"),
        ]
        chunks = [
            {**row(f"laser_ko:p0622:{i:03d}", 622, f"소비 전력 (평균) | {condition} | 약 {value}",
                   sub="일반 사양"),
             "cells": {"label": "소비 전력 (평균)", "condition": condition, "value": f"약 {value}"}}
            for i, (condition, value) in enumerate(conditions, 1)
        ]
        by_id = {c["chunk_id"]: c for c in chunks}
        ranking = [{"chunk_id": c["chunk_id"], "rank": i, "score": 4 - i} for i, c in enumerate(chunks, 1)]
        generator = FakeGenerator()
        with patch.object(op, "_chunks", return_value=(chunks, by_id)), \
                patch.object(op, "_bm25") as bm25, patch.object(op, "_spec_bm25") as spec, \
                patch.object(op, "_vector", return_value=FakeVector()), \
                patch.object(op, "_page_index", return_value=PageIndex(chunks)), \
                patch.object(op, "_generator", return_value=generator), \
                patch.dict(op.CONFIG["retrieval"], {"context_mode": "page", "context_hits_per_page": 2,
                                                   "context_page_chars": 1, "max_chunks_per_page": 1}):
            bm25.return_value.search.return_value = ranking
            spec.return_value.search.return_value = ranking
            op.answer({"question": "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"}, Trace())
        self.assertIn(chunks[2]["chunk_id"], generator.contexts[0]["context_chunk_ids"])
        self.assertIn("920 W", generator.contexts[0]["text"])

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
    def test_compound_request_keeps_table_subjects_with_the_same_field(self):
        from brag.context_builder import related_subject_rows

        def media_row(id, subject, sub, models):
            return {**row(id, 461, subject, models=models, sub=sub),
                    "cells": {"subject": subject, "field": "파일 형식", "value": "형식 목록"}}

        anchor = media_row("photo", "사진", "USB 플래시 드라이브 사양", ["MFC-T930DW"])
        scan = media_row("scan", "미디어로 스캔", "USB 플래시 드라이브 사양", ["MFC-T930DW"])
        wrong_table = media_row("other", "스캔", "스캐너 사양", ["MFC-T930DW"])
        wrong_model = media_row("wrong-model", "미디어로 스캔", "USB 플래시 드라이브 사양", ALL)
        sources = [anchor, scan, wrong_table, wrong_model]
        request = "사진·스캔 파일 형식과 파일 시스템을 함께 설명해 주세요."
        self.assertEqual(related_subject_rows(sources, anchor, request, ["MFC-T930DW"]), ["scan"])
        self.assertEqual(related_subject_rows(sources, anchor, "사진 인쇄 파일 형식은?", ["MFC-T930DW"]), [])

    def test_prefers_the_unique_requested_model_paragraph_in_the_same_section(self):
        from brag.context_builder import model_paragraph_on_page

        def procedure(id, model, title):
            return {**note(id, 204, "1. 모델에 맞는 조작을 선택합니다.", sub=title),
                    "section_path": [title], "applicable_models": [model], "models_source": "model_group"}

        initial = procedure("wrong", "MFC-L2885DW", "코드 설정")
        exact = procedure("wanted", "MFC-L2805DW", "코드 설정")
        related = procedure("other", "MFC-L2805DW", "코드 사용")
        self.assertIs(model_paragraph_on_page([initial, related, exact], initial, "MFC-L2805DW"), exact)
        self.assertIsNone(model_paragraph_on_page([initial, related], initial, "MFC-L2805DW"))
        self.assertIsNone(model_paragraph_on_page([initial, exact], initial, "MFC-L2885DW"))

    def test_single_request_requires_model_and_full_row_condition(self):
        from brag.context_builder import named_table_rows

        def power_row(i, condition, models):
            return {**row(f"laser_ko:p0622:{i:03d}", 622, condition, models=models, sub="일반 사양"),
                    "cells": {"label": "소비 전력 (평균)", "condition": condition, "value": "값"}}

        anchor = power_row(1, "인쇄", ALL)
        quiet = power_row(2, "복사 (저소음 모드)", ["MFC-L2805DW"])
        options = {"exact_condition": True, "targets": ("MFC-L2805DW",)}
        self.assertEqual(named_table_rows([anchor, quiet], anchor, "복사 소비 전력은?", **options), [])
        question = "저소음으로 복사할 때 소비 전력은?"
        self.assertEqual(named_table_rows([anchor, quiet], anchor, question, **options), [quiet["chunk_id"]])
        self.assertEqual(named_table_rows([anchor, quiet], anchor, question,
                         exact_condition=True, targets=("MFC-L2885DW",)), [])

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


if __name__ == "__main__":
    unittest.main()
