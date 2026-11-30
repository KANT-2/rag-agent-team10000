import copy
import unittest

from brag.country_scope import (
    MASK, applies, parse_scope, question_country, mask_country_rows,
    masked_citation_ids, masked_chunk_ids, masked_row_lines
)

KR = "\ud55c\uad6d"
IN = "\uc778\ub3c4"
PH = "\ud544\ub9ac\ud540"
EX = "\uc81c\uc678"
INC = "\uc758 \uacbd\uc6b0"

A = "MFC-L2885DW"
B = "MFC-L2805DW"
C = "DCP-L2640DW"

FIRST = (
    f"({IN}, {KR} \ubc0f {PH} {EX}) "
    f"{C}/DCP-L2680DW/{B}/{A}"
)

SECOND = (
    f"({IN}{INC}) DCP-L2605DW/{C}/DCP-L2680DW "
    f"({PH}{INC}) {C} ({KR}{INC}) {B}"
)


class CountryScopeTests(unittest.TestCase):

    def setUp(self):
        self.contexts = [{
            "chunk_id": "fixture",
            "context_chunk_ids": ["a", "b", "c"],
            "text": (
                "Toner\n"
                "Inbox toner | 5000 | MFC-L2880DWXL\n"
                f"Inbox toner | 1200 | {FIRST}\n"
                f"Inbox toner | 3000 | {SECOND}\n"
                "Unrelated row | 250 | DCP-L2605DW"
            )
        }]

    def question(self, model, country=KR):
        return (
            country + "\uc5d0\uc11c \uad6c\uc785\ud55c "
            + model + " inbox toner?"
        )

    def test_excluded_country(self):
        self.assertFalse(applies(parse_scope(FIRST), "KR", A))

    def test_correct_country_model(self):
        self.assertTrue(applies(parse_scope(SECOND), "KR", B))

    def test_wrong_country_model(self):
        self.assertFalse(applies(parse_scope(SECOND), "KR", A))

    def test_india_and_philippines(self):
        for country in ("IN", "PH"):
            self.assertTrue(applies(parse_scope(SECOND), country, C))

    def test_exclusion_outside_country(self):
        self.assertTrue(applies(parse_scope(FIRST), "AU", A))

    def test_unknown_format(self):
        self.assertIsNone(parse_scope("unknown " + FIRST))

    def test_negative_query_masks_three_values(self):
        result = mask_country_rows(
            self.question(A), self.contexts, [A]
        )
        self.assertEqual(result[0]["text"].count(MASK), 3)
        for value in ("1200", "3000", "5000"):
            self.assertNotIn(value, result[0]["text"])

    def test_positive_query_preserves_correct_value(self):
        result = mask_country_rows(
            self.question(B), self.contexts, [B]
        )
        self.assertIn("3000", result[0]["text"])
        self.assertNotIn("1200", result[0]["text"])
        self.assertNotIn("5000", result[0]["text"])

    def test_unrelated_row_preserved(self):
        result = mask_country_rows(
            self.question(A), self.contexts, [A]
        )
        self.assertIn(
            "Unrelated row | 250 | DCP-L2605DW",
            result[0]["text"]
        )

    def test_no_country_unchanged(self):
        self.assertEqual(
            mask_country_rows("Inbox toner?", self.contexts, [A]),
            self.contexts
        )

    def test_multi_model_unchanged(self):
        self.assertEqual(
            mask_country_rows(self.question(A), self.contexts, [A, B]),
            self.contexts
        )

    def test_original_context_unchanged(self):
        original = copy.deepcopy(self.contexts)
        result = mask_country_rows(
            self.question(A), self.contexts, [A]
        )
        self.assertEqual(self.contexts, original)
        self.assertEqual(
            result[0]["context_chunk_ids"],
            original[0]["context_chunk_ids"]
        )


    def citation_fixture(self):
        context = {
            **self.contexts[0],
            "citation_chunk_ids": ["a", "b", "c"]
        }

        by_id = {}

        for cid, scope, value in [
            ("a", "MFC-L2880DWXL", "5000"),
            ("b", FIRST, "1200"),
            ("c", SECOND, "3000")
        ]:
            by_id[cid] = {
                "chunk_type": "table_row",
                "document_id": "laser_ko",
                "page_pdf": 630,
                "subsection": "toner",
                "cells": {
                    "col1": "Inbox toner",
                    "col2": value,
                    "col3": scope
                },
                "footnotes": ["shared note"]
            }

        return context, by_id

    def test_remove_masked_citations(self):
        context, by_id = self.citation_fixture()

        self.assertEqual(
            masked_citation_ids(
                self.question(B), context, [B], by_id
            ),
            {"a", "b"}
        )

    def test_no_valid_replacement_keeps_citations(self):
        context, by_id = self.citation_fixture()

        self.assertEqual(
            masked_citation_ids(
                self.question(A), context, [A], by_id
            ),
            set()
        )

    def test_unique_footnote_is_preserved(self):
        context, by_id = self.citation_fixture()
        by_id["b"]["footnotes"].append("unique note")

        self.assertEqual(
            masked_citation_ids(
                self.question(B), context, [B], by_id
            ),
            {"a"}
        )

    def test_prepared_answer_unchanged(self):
        context, by_id = self.citation_fixture()
        context["prepared_answer"] = "draft"

        self.assertEqual(
            masked_citation_ids(
                self.question(B), context, [B], by_id
            ),
            set()
        )

    def test_no_country_citation_unchanged(self):
        context, by_id = self.citation_fixture()

        self.assertEqual(
            masked_citation_ids(
                "Inbox toner?", context, [B], by_id
            ),
            set()
        )

    def test_negated_or_ambiguous_country_never_masks_or_removes_citations(self):
        context, by_id = self.citation_fixture()
        for question in (
            f"한국용이 아닌 {B}의 토너 용량은?",
            f"한국에서 구입하지 않은 {B}의 토너 용량은?",
            f"한국에서 구매 안 한 {B}의 토너 용량은?",
            f"한국 제외 {B}의 토너 용량은?",
            f"한국용 말고 {B}의 토너 용량은?",
            f"한국에서 구입 예정인 {B}의 토너 용량은?",
            f"한국에서 구입한 {B}를 해외에서 쓸 때 토너 용량은?",
        ):
            with self.subTest(question=question):
                self.assertIsNone(question_country(question))
                self.assertEqual(mask_country_rows(question, [context], [B]), [context])
                self.assertEqual(masked_citation_ids(question, context, [B], by_id), set())

    def test_explicit_affirmative_country(self):
        for question in (
            f"한국에서 구입한 {B}의 토너 용량은?",
            f"한국에서 구매한 {B}의 토너 용량은?",
            f"한국용 {B}의 토너 용량은?",
            f"한국의 경우 {B}의 토너 용량은?",
        ):
            with self.subTest(question=question):
                self.assertEqual(question_country(question), "KR")

    def test_masked_evidence_number_remapping(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace
        trace = Trace()
        trace.retrieval = {}
        result = {"country_scope_masked_evidence": [2]}
        op._record_country_scope_masking(
            result, [0, 5], [{"chunk_id": "a"}, {"chunk_id": "b"}], trace)
        self.assertEqual(result["country_scope_masked_evidence"], [6])
        self.assertEqual(trace.retrieval["country_scope_filter"][0][0]["context_number"], 6)
        self.assertEqual(trace.retrieval["country_scope_filter"][0][0]["anchor_chunk_id"], "b")

    def test_no_actual_masking_no_metadata(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace
        trace = Trace()
        trace.retrieval = {}
        result = {}
        op._record_country_scope_masking(result, [0], [{"chunk_id": "a"}], trace)
        self.assertEqual(result, {})
        self.assertNotIn("country_scope_filter", trace.retrieval)

    def test_exact_value_required_for_citation_mapping(self):
        context, by_id = self.citation_fixture()
        by_id["d"] = copy.deepcopy(by_id["b"])
        by_id["d"]["cells"]["col2"] = "9999"
        context["context_chunk_ids"] = ["a", "b", "c", "d"]
        context["citation_chunk_ids"] = ["a", "b", "c", "d"]
        lines = masked_row_lines(context, mask_country_rows(self.question(B), [context], [B])[0])
        self.assertEqual(masked_chunk_ids(context, lines, by_id), ["a", "b"])
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id,
                                           masked_lines=lines), {"a", "b"})

    def test_ambiguous_identical_source_preserved(self):
        context, by_id = self.citation_fixture()
        by_id["d"] = copy.deepcopy(by_id["b"])
        context["context_chunk_ids"] = ["a", "b", "c", "d"]
        context["citation_chunk_ids"] = ["a", "b", "c", "d"]
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})

    def test_other_subsection_cannot_replace_citation(self):
        context, by_id = self.citation_fixture()
        by_id["c"]["subsection"] = "different"
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), set())

    def test_no_actual_masked_lines_keeps_citations(self):
        context, by_id = self.citation_fixture()
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id,
                                           masked_lines=[]), set())

    def test_unmatched_rendered_value_keeps_original_citation(self):
        context, by_id = self.citation_fixture()
        context["text"] = context["text"].replace("1200", "1200 (note)")
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})

    def test_masked_source_ids_logged_and_context_numbers_remapped(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace
        context, by_id = self.citation_fixture()
        lines = masked_row_lines(context, mask_country_rows(self.question(B), [context], [B])[0])
        trace = Trace()
        trace.retrieval = {}
        result = {"country_scope_masked_evidence": [1], "country_scope_masked_rows": {1: lines}}
        op._record_country_scope_masking(result, [4], [context], trace, by_id)
        self.assertEqual(result["country_scope_masked_rows"], {5: lines})
        entry = trace.retrieval["country_scope_filter"][0][0]
        self.assertEqual(entry["context_number"], 5)
        self.assertEqual(entry["masked_chunk_ids"], ["a", "b"])
        self.assertEqual(entry["unresolved_row_count"], 0)

    def rendered_footnote_fixture(self):
        from brag.context_builder import mark_footnotes
        context, by_id = self.citation_fixture()
        for cid, value in (("a", "5,000"), ("b", "1,200"), ("c", "3,000")):
            row = by_id[cid]
            row["cells"]["col2"] = f"약 {value}페이지 1 2"
            row["footnotes"] = ["주1) ISO/IEC 19752", "주2) A4/Letter 단면 페이지"]
        context["text"] = "\n".join(
            " | ".join(mark_footnotes(cell, {"1", "2"}) for cell in by_id[cid]["cells"].values())
            for cid in ("a", "b", "c")
        )
        return context, by_id

    def test_rendered_footnote_marks_resolve_exact_original_rows(self):
        context, by_id = self.rendered_footnote_fixture()
        self.assertIn("약 1,200페이지 (주1) (주2)", context["text"])
        lines = masked_row_lines(context, mask_country_rows(self.question(B), [context], [B])[0])
        self.assertEqual(masked_chunk_ids(context, lines, by_id), ["a", "b"])
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id,
                                           masked_lines=lines), {"a", "b"})

    def test_wrong_rendered_footnote_number_preserves_citation(self):
        context, by_id = self.rendered_footnote_fixture()
        context["text"] = context["text"].replace("1,200페이지 (주1) (주2)",
                                                  "1,200페이지 (주1) (주3)")
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})

    def test_different_rendered_value_preserves_citation(self):
        context, by_id = self.rendered_footnote_fixture()
        context["text"] = context["text"].replace("1,200페이지", "1,201페이지")
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})

    def test_unverified_footnote_numbers_preserve_citation(self):
        context, by_id = self.rendered_footnote_fixture()
        by_id["b"]["footnotes"] = ["주1) ISO/IEC 19752"]
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})

    def test_raw_and_rendered_duplicate_preserve_citation(self):
        context, by_id = self.rendered_footnote_fixture()
        context["text"] += "\n" + " | ".join(by_id["b"]["cells"].values())
        self.assertEqual(masked_citation_ids(self.question(B), context, [B], by_id), {"a"})
