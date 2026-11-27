"""번호 절차의 완전성·모델 범위와 실제 생성 입력/인용의 일치를 검증한다."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brag import official_pipeline as op
from brag.context_builder import DEFAULT_RENDER, PageIndex, build_page_contexts
from brag.context_evidence import (brochure_hit_limits, build_page_contexts_with_brochure_hits,
                                   supplement_same_page_procedure)
from brag.tracing import Trace

MODEL = "MFC-T930DW"


def chunk(cid, text="표제\n시험 본문", **extra):
    return {"chunk_id": cid, "document_id": "inkjet_ko", "page_pdf": 7,
            "document_type": "user_manual_pdf", "chunk_type": "text",
            "applicable_models": [MODEL], "models_source": "section_related_models",
            "section_path": ["원본", "투입"], "section_title": "투입", "subsection": "",
            "text": text, **extra}


class ProcedureEvidence(unittest.TestCase):
    def setUp(self):
        self.row = chunk("row", "표제\n허용 크기: 200 mm", chunk_type="table_row",
                         cells={"항목": "허용 크기", "값": "200 mm"})
        self.first = chunk("first", "표제\n1. 시험 덮개를 여십시오.")
        self.last = chunk("last", "표제\n2. 시험 원본을 넣으십시오.\n3. 시험 덮개를 닫으십시오.")
        self.context = {**self.row, "context_chunk_ids": ["row"], "citation_chunk_ids": ["row"]}

    def supplement(self, sources=None, contexts=None, limit=600):
        sources = sources or [self.row, self.first, self.last]
        by_id = {c["chunk_id"]: c for c in sources}
        return supplement_same_page_procedure(
            contexts or [self.context], by_id, PageIndex(sources), MODEL, limit, DEFAULT_RENDER)

    def test_adds_complete_steps_and_preserves_anchor_citations_and_inputs(self):
        original = copy.deepcopy(self.context)
        result = self.supplement()
        self.assertEqual(result[0]["chunk_id"], "row")
        self.assertEqual(result[0]["context_chunk_ids"], ["row", "first", "last"])
        self.assertEqual(result[0]["citation_chunk_ids"], ["row", "first", "last"])
        self.assertIn("3. 시험 덮개를 닫으십시오.", result[0]["text"])
        self.assertEqual(self.context, original)
        self.assertEqual(self.supplement(contexts=result), result)

    def test_missing_earlier_step_is_inserted_in_document_order(self):
        # 앞선 줄이기·맞는 청크 더하기로 2·3단계만 남고 1단계가 빠진 묶음: 1단계를 뒤가 아니라 제자리에 넣는다.
        steps = [chunk("s1", "표제\n1. 시험 덮개를 여십시오."), chunk("s2", "표제\n2. 시험 원본을 넣으십시오."),
                 chunk("s3", "표제\n3. 시험 덮개를 닫으십시오.")]
        context = {**self.row, "context_chunk_ids": ["row", "s2", "s3"], "citation_chunk_ids": ["row", "s2", "s3"]}
        result = self.supplement([self.row, *steps], [context])
        self.assertEqual(result[0]["context_chunk_ids"], ["row", "s1", "s2", "s3"])
        text = result[0]["text"]
        self.assertLess(text.index("1. 시험 덮개를 여십시오."), text.index("2. 시험 원본을 넣으십시오."))
        self.assertLess(text.index("2. 시험 원본을 넣으십시오."), text.index("3. 시험 덮개를 닫으십시오."))

    def test_keeps_existing_footnote_sources_and_context_numbers(self):
        note = chunk("note", "표제\n주1) 시험 주의사항")
        context = {**self.context, "citation_chunk_ids": ["row", "note"], "footnote_chunk_ids": ["note"]}
        other = {**self.row, "chunk_id": "other", "context_chunk_ids": ["other"]}
        result = self.supplement([self.row, self.first, self.last, note], [other, context])
        self.assertEqual(result[0], other)
        self.assertEqual(result[1]["citation_chunk_ids"], ["row", "note", "first", "last"])
        self.assertEqual(op._sent_context_ids(9, result[1]), {
            "context_number": 9, "chunk_ids": ["row", "first", "last", "note"], "footnote_chunk_ids": ["note"]})

    def test_rejects_gaps_resets_duplicates_and_partial_steps(self):
        for text in ["2. a\n3. b", "1. a\n3. b", "1. a\n2. b\n1. c", "1. a\n2. b\n2. c", "1. a"]:
            with self.subTest(text=text):
                self.assertEqual(self.supplement([self.row, chunk("steps", text)]), [self.context])

    def test_rejects_procedure_continued_on_next_page(self):
        next_page = chunk("next", "표제\n4. 시험 후속 조작", page_pdf=8)
        self.assertEqual(self.supplement([self.row, self.first, self.last, next_page]), [self.context])

    def test_subsection_is_not_a_boundary_for_contiguous_numbered_steps(self):
        result = self.supplement([self.row, {**self.first, "subsection": "주의"},
                                  {**self.last, "subsection": "1"}])
        self.assertEqual(result[0]["context_chunk_ids"], ["row", "first", "last"])

    def test_rejects_mixed_scopes(self):
        self.assertEqual(self.supplement([self.row, self.first, {**self.last, "models_source": "model_group"}]),
                         [self.context])

    def test_does_not_cross_page_document_section_model_or_document_type(self):
        for change in [{"page_pdf": 8}, {"document_id": "laser_ko"}, {"section_path": ["다른 절"]},
                       {"applicable_models": ["DCP-T730DW"]}]:
            with self.subTest(change=change):
                self.assertEqual(self.supplement([self.row, {**self.first, **change}, self.last]), [self.context])
        for change in [{"document_type": "product_brochure_pdf"}, {"chunk_type": "text"},
                       {"section_path": ["설정 테이블"]}, {"applicable_models": []}]:
            sources = [{**self.row, **change}, self.first, self.last]
            self.assertEqual(self.supplement(sources), [self.context])

    def test_budget_is_all_or_nothing_and_disabled_is_identity(self):
        size = len(self.first["text"]) + len(self.last["text"])
        self.assertEqual(self.supplement(limit=size - 1), [self.context])
        self.assertEqual(len(self.supplement(limit=size)[0]["context_chunk_ids"]), 3)
        contexts = [self.context]
        self.assertIs(self.supplement(contexts=contexts, limit=0), contexts)

    def test_only_one_bundle_is_extended(self):
        contexts = [self.context, dict(self.context)]
        result = self.supplement(contexts=contexts)
        self.assertEqual(result[1], contexts[1])
        self.assertEqual(len(result[0]["context_chunk_ids"]), 3)

    def test_generator_receives_supplement_before_call_and_trace_matches(self):
        sources = [self.row, self.first, self.last]
        by_id = {c["chunk_id"]: c for c in sources}
        question = f"{MODEL}의 원본을 넣는 방법은?"
        cfg = {"context_same_page_procedure_chars": 600, "context_prune_from_rank": 0,
               "context_match_chars": 0, "context_group_tail_chars": 0, "context_budget_extra": 0,
               "include_brochure_documents": False}
        for models, expected in [([MODEL], True), ([MODEL, "DCP-T730DW"], False), ([], False)]:
            trace = Trace()
            trace.retrieval = {}
            generator = Mock()
            generator.generate.return_value = {"used_evidence": [1]}
            with patch.dict(op.CONFIG["retrieval"], cfg), patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                    patch.object(op, "_chunks", return_value=(sources, by_id)), \
                    patch.object(op, "_page_index", return_value=PageIndex(sources)), \
                    patch.object(op, "_budget_context_indices", return_value=[0]), \
                    patch.object(op, "_render_options", return_value=DEFAULT_RENDER), \
                    patch.object(op, "_generator", return_value=generator):
                result = op._generate_grounded(question, [self.context], models, trace)
            sent = generator.generate.call_args.args[1][0]
            self.assertEqual("last" in sent["context_chunk_ids"], expected)
            self.assertEqual(result["sent_contexts"][1], sent)
            self.assertEqual(trace.retrieval["generation_context_chunk_ids"][-1], [op._sent_context_ids(1, sent)])

    @unittest.skipUnless(hasattr(op, "_generate_with_brochure_tail"), "최신 main의 tail 경로에서 검증")
    def test_latest_tail_path_keeps_manual_numbering_and_citations(self):
        sources = [self.row, self.first, self.last]
        bro = chunk("bro", "브로슈어\n시험 사양", document_id="inkjet_bro_ko", document_type="product_brochure_pdf")
        by_id = {c["chunk_id"]: c for c in [*sources, bro]}
        contexts = [self.context, bro]
        cfg = {"context_same_page_procedure_chars": 600, "context_prune_from_rank": 0,
               "context_match_chars": 0, "context_group_tail_chars": 0, "context_budget_extra": 0}
        generator = Mock()
        generator.generate.return_value = {"used_evidence": [1, 2]}
        trace = Trace()
        trace.retrieval = {}
        with patch.dict(op.CONFIG["retrieval"], cfg), patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_chunks", return_value=(sources, by_id)), \
                patch.object(op, "_page_index", return_value=PageIndex([*sources, bro])), \
                patch.object(op, "_budget_context_indices", return_value=[0]), \
                patch.object(op, "_brochure_tail_picks", return_value=([0], [])), \
                patch.object(op, "_brochure_send_contexts", side_effect=lambda items, models: items), \
                patch.object(op, "search_settings", return_value={"tail_mode": "append"}), \
                patch.object(op, "_render_options", return_value=DEFAULT_RENDER), \
                patch.object(op, "_generator", return_value=generator):
            result = op._generate_with_brochure_tail(f"{MODEL}의 시험 방법?", contexts, 1, [MODEL], trace)
        sent = generator.generate.call_args.args[1]
        self.assertIn("last", sent[0]["context_chunk_ids"])
        self.assertEqual(result["used_evidence"], [1, 2])
        self.assertEqual(result["sent_contexts"], {1: sent[0], 2: bro})
        self.assertEqual(trace.retrieval["generation_context_chunk_ids"][-1],
                         [op._sent_context_ids(1, sent[0]), op._sent_context_ids(2, bro)])


class BrochureEvidence(unittest.TestCase):
    def test_only_brochure_changes_and_explicit_larger_limits_are_preserved(self):
        by_id = {"manual": chunk("manual"), "bro": chunk("bro", document_type="product_brochure_pdf")}
        final = [{"chunk_id": "manual", "score": 1}, {"chunk_id": "bro", "required_context_hits": 4}]
        before = copy.deepcopy(final)
        self.assertIs(brochure_hit_limits(final, by_id, 0), final)
        result = brochure_hit_limits(final, by_id, 3)
        self.assertIs(result[0], final[0])
        self.assertEqual(result[1]["required_context_hits"], 4)
        self.assertEqual(final, before)

    def test_third_hit_is_kept_without_adding_excluded_model(self):
        sources = [chunk(str(n), f"표제\n시험 항목 {n}", document_type="product_brochure_pdf") for n in range(4)]
        by_id = {c["chunk_id"]: c for c in sources}
        final = [{"chunk_id": "0", "page_hits": ["0", "1", "2", "3"]}]
        result = build_page_contexts_with_brochure_hits(final, by_id, PageIndex(sources), minimum_hits=3,
                                                       page_chars=1, max_hits_per_page=2, drop_ids=frozenset({"1"}))
        self.assertEqual(set(result[0]["context_chunk_ids"]), {"0", "2", "3"})

    def test_third_hit_never_displaces_existing_filler_rows(self):
        sources = [chunk(str(n), f"표제\n시험 항목 {n}", document_type="product_brochure_pdf") for n in range(6)]
        sources[4]["text"] = "표제\n" + "추가 검색 행 " * 80
        by_id = {c["chunk_id"]: c for c in sources}
        index = PageIndex(sources)
        final = [{"chunk_id": "0", "page_hits": ["0", "5", "4"]}]
        baseline = build_page_contexts(final, by_id, index, page_chars=100, max_hits_per_page=2)
        candidate = build_page_contexts_with_brochure_hits(final, by_id, index, minimum_hits=3,
                                                         page_chars=100, max_hits_per_page=2)
        self.assertTrue(set(baseline[0]["context_chunk_ids"]) <= set(candidate[0]["context_chunk_ids"]))
        self.assertIn("4", candidate[0]["context_chunk_ids"])
        self.assertTrue(set(baseline[0]["citation_chunk_ids"]) <= set(candidate[0]["citation_chunk_ids"]))

    def test_configuration_rejects_negative_bool_float_and_string(self):
        for key in ("context_brochure_min_hits", "context_same_page_procedure_chars"):
            for value in (-1, True, 2.5, "3"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    op._validate_retrieval_config({**op.CONFIG["retrieval"], key: value})


if __name__ == "__main__":
    unittest.main()
