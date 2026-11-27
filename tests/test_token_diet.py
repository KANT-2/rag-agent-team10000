"""토큰 절약 A안(2026-11-25 설계) 테스트. 기본값은 지금과 같은 글자, 켜면 보내는 근거는 같고 표시만 준다.
실제 API를 쓰지 않는다."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (DEFAULT_RENDER, PageIndex, RenderOptions, build_page_contexts,  # noqa: E402
                                  prune_page_context, render_members, render_page_context)
from brag.openai_models import (BUDGET_ITEM_INSTRUCTIONS, BUDGET_SYSTEM_PROMPT, NO_CONTEXT_SYSTEM_PROMPT,  # noqa: E402
                                OFFICIAL_SYSTEM_PROMPT, OpenAIResponseGenerator, build_official_prompt)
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
PLAN_A = RenderOptions(tag_runs="neutral", source_names=False)


def chunk(n, text, models=ALL, source="document_default", kind="table_row", heading="사양 > 팩스 사양", page=625):
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": ["부록", "사양"], "subsection": heading, "chunk_type": kind,
            "applicable_models": list(models), "models_source": source, "text": f"{heading}\n{text}"}


ROWS = [
    chunk(1, "호환성 | ITU-T 수퍼 그룹 3"),
    chunk(2, "모뎀 속도 | 33,600 bps"),
    chunk(3, "자동 양면 송신 | 가능", models=["MFC-L2885DW"], source="table_cell_models"),
    chunk(4, "양면 수신 | 가능", models=["MFC-L2885DW"], source="table_cell_models"),
    chunk(5, "스캔 너비 | 최대 208 mm"),
]
# 쪽 묶음: 625쪽 표 머리 범위 안내 → 626쪽 행(앞쪽 안내를 가져옴), 627쪽으로 같은 절이 이어진다.
PAGES = [
    chunk(0, "이 기능은 MFC 모델에서 사용할 수 있습니다.", kind="text"),
    *ROWS,
    chunk(1, "그룹 | 최대 20", page=626),
    chunk(2, "동보 전송 | 260 위치", page=626),
    chunk(3, "팩스 수신 | 가능", models=["MFC-L2805DW", "MFC-L2885DW"], source="table_cell_models", page=626),
    chunk(4, "주소록 | 200", page=626),
    chunk(1, "PC-Fax 송신 | 가능", page=627),
]
BY_ID = {c["chunk_id"]: c for c in PAGES}
FAKE_SDK = SimpleNamespace(APITimeoutError=TimeoutError, APIConnectionError=ConnectionError, APIStatusError=RuntimeError)


def fake_client(sent):
    def create(**kwargs):
        sent.append(kwargs)
        if kwargs["text"]["format"]["name"] == "brother_rag_answer_items":
            payload = {"items": [{"topic": "t", "status": "answered", "answer": "가능합니다.", "used_evidence": [1]}]}
        else:
            payload = {"status": "no_evidence", "answer": "", "used_evidence": []}
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=5, output_tokens=3), model="m", id="r",
                               status="completed", _request_id="q", output_text=json.dumps(payload, ensure_ascii=False))
    return SimpleNamespace(responses=SimpleNamespace(create=create))


class RenderDefaultIsUnchanged(unittest.TestCase):
    def test_default_render_writes_a_tag_for_every_member(self):
        text, _, _ = render_members(ROWS)
        self.assertEqual(text.count("[범위 근거: 문서 기본값 (document_default)]"), 3)
        self.assertEqual(text.count("[범위 근거: 원문 명시 (table_cell_models)]"), 2)
        self.assertEqual(text.count("[적용 모델: MFC-L2885DW]"), 2)
        self.assertEqual(render_members(ROWS, DEFAULT_RENDER)[0], text)
        self.assertEqual(RenderOptions(tag_runs="off", source_names=True), DEFAULT_RENDER)


class NeutralTagRuns(unittest.TestCase):
    def test_neutral_drops_only_repeated_non_restricting_tags(self):
        text, _, _ = render_members(ROWS, RenderOptions(tag_runs="neutral"))
        lines = text.split("\n")
        # 문서 기본값 두 행은 표시 한 번, 원문 명시 두 행은 지금처럼 행마다, 명시 행 뒤 기본값 행은 다시 표시
        self.assertEqual(lines[:4], ["사양 > 팩스 사양", "[범위 근거: 문서 기본값 (document_default)]",
                                     "호환성 | ITU-T 수퍼 그룹 3", "모뎀 속도 | 33,600 bps"])
        self.assertEqual(text.count("[적용 모델: MFC-L2885DW]"), 2)
        self.assertEqual(text.count("[범위 근거: 원문 명시 (table_cell_models)]"), 2)
        self.assertIn("[범위 근거: 문서 기본값 (document_default)]\n스캔 너비 | 최대 208 mm", text)

    def test_explicit_text_chunk_keeps_its_model_line_every_time(self):
        rows = [chunk(i, f"안내 {i}", models=["MFC-L2885DW"], source="section_related_models", kind="text")
                for i in range(1, 3)]
        text, _, _ = render_members(rows, PLAN_A)
        self.assertEqual(text.count("[범위 근거: 원문 명시]\n[적용 모델: MFC-L2885DW]"), 2)

    def test_heading_change_prints_tags_again(self):
        rows = [ROWS[0], chunk(6, "해상도 | 300 dpi", heading="사양 > 스캐너 사양")]
        text, _, _ = render_members(rows, RenderOptions(tag_runs="neutral"))
        self.assertEqual(text.count("[범위 근거: 문서 기본값 (document_default)]"), 2)

    def test_label_change_prints_tag_again(self):
        rows = [ROWS[0], ROWS[1], chunk(6, "해상도 | 300 dpi", source="unresolved"),
                chunk(7, "색상 | 흑백", source="unresolved")]
        text, _, _ = render_members(rows, PLAN_A)
        self.assertEqual((text.count("[범위 근거: 문서 기본값]"), text.count("[범위 근거: 미확인]")), (1, 1))

    def test_settings_table_tag_once_per_heading(self):
        rows = [chunk(i, f"설정 {i} | 값", source="section_related_models", heading="설정 테이블 > 팩스")
                for i in range(1, 4)]
        text, _, _ = render_members(rows, RenderOptions(tag_runs="neutral"))
        self.assertEqual(text.count("[설정표 대상 모델:"), 1)
        self.assertEqual(render_members(rows)[0].count("[설정표 대상 모델:"), 3)

    def test_source_names_off_matches_rule_labels(self):
        text, _, _ = render_members(ROWS, RenderOptions(source_names=False))
        for label in ("[범위 근거: 원문 명시]", "[범위 근거: 문서 기본값]"):
            self.assertIn(label, text)
        self.assertIn("[범위 근거: 원문 명시]", BUDGET_SYSTEM_PROMPT)   # 규칙이 인용하는 글자와 같다
        self.assertNotIn("(table_cell_models)", text)
        self.assertEqual(text.count("[범위 근거:"), 5)


class RenderPageContext(unittest.TestCase):
    def setUp(self):
        self.index = PageIndex(PAGES)
        final = [{"chunk_id": "laser_ko:p0626:001", "page_hits": ["laser_ko:p0626:001", "laser_ko:p0626:003"]},
                 {"chunk_id": "laser_ko:p0625:005"}]
        self.contexts = build_page_contexts(final, BY_ID, self.index, page_chars=800, continuation_chars=400)

    def test_fixture_has_lead_note_and_continuation(self):
        first = self.contexts[0]
        self.assertTrue(first["text"].startswith("(PDF 625쪽에서 이어지는 표의 안내) "))
        self.assertIn("(같은 절이 PDF 627쪽으로 이어짐) PC-Fax 송신 | 가능", first["text"])

    def test_default_render_reproduces_built_and_pruned_text(self):
        pruned = prune_page_context(self.contexts[0], BY_ID, ["동보", "전송"])
        self.assertLess(len(pruned["context_chunk_ids"]), len(self.contexts[0]["context_chunk_ids"]))
        for context in [*self.contexts, pruned]:
            self.assertEqual(render_page_context(context, BY_ID, DEFAULT_RENDER)["text"], context["text"])

    def test_plan_a_changes_only_the_text(self):
        for context in self.contexts:
            out = render_page_context(context, BY_ID, PLAN_A)
            self.assertEqual({k: v for k, v in out.items() if k != "text"},
                             {k: v for k, v in context.items() if k != "text"})
            self.assertLess(len(out["text"]), len(context["text"]))
            self.assertNotIn("(document_default)", out["text"])
            # 원문 명시 [적용 모델] 표시 수, 앞쪽 범위 안내·다음 쪽 이어짐 줄은 그대로다
            self.assertEqual(out["text"].count("[적용 모델:"), context["text"].count("[적용 모델:"))
            for line in context["text"].split("\n"):
                if line.startswith(("(PDF ", "(같은 절이 ")):
                    self.assertIn(line, out["text"].split("\n"))

    def test_non_page_context_is_untouched(self):
        fact = {**ROWS[0], "prepared_answer": "초안"}
        self.assertIs(render_page_context(fact, BY_ID, PLAN_A), fact)


class BudgetGenerationRendersAfterSelection(unittest.TestCase):
    def setUp(self):
        self.contexts = build_page_contexts([{"chunk_id": c["chunk_id"]} for c in PAGES], BY_ID, PageIndex(PAGES),
                                            page_chars=800)

    def run_budget(self, retrieval):
        seen = {}
        original = op._budget_context_indices

        def indices(question, contexts, models):
            seen["selection_texts"] = [c["text"] for c in contexts]
            return original(question, contexts, models)

        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        # 표시 스위치는 configs/official.yaml 값과 상관없이 여기서 정한다(기본 = 끔, 인자로 켬).
        retrieval = {**op.CONFIG["retrieval"], "context_prune_from_rank": 0, "context_match_chars": 0,
                     "context_tag_runs": "off", "context_scope_source_names": True,
                     "context_table_cells": "text", "context_row_continuation": False,
                     "context_footnote_marks": False, "context_footnote_chars": 0, **retrieval}
        with patch.dict(op.CONFIG, {"retrieval": retrieval}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(PAGES, BY_ID)), \
                patch.object(op, "_budget_context_indices", side_effect=indices):
            op._generate_grounded("MFC-L2805DW의 팩스 사양은?", self.contexts, ["MFC-L2805DW"], Trace())
        return seen["selection_texts"], generator.generate.call_args.args[1]

    def test_defaults_send_the_selected_contexts_unchanged(self):
        selection, sent = self.run_budget({})
        self.assertEqual(selection, [c["text"] for c in self.contexts])
        self.assertTrue(all(any(s is c for c in self.contexts) for s in sent))

    def test_plan_a_selects_on_default_text_and_sends_plan_a_text(self):
        selection_default, sent_default = self.run_budget({})
        selection, sent = self.run_budget({"context_tag_runs": "neutral", "context_scope_source_names": False})
        self.assertEqual(selection, selection_default)   # 근거 고르기는 기본 표시의 글을 본다
        self.assertEqual([c["context_chunk_ids"] for c in sent], [c["context_chunk_ids"] for c in sent_default])
        self.assertEqual([c["text"] for c in sent],
                         [render_page_context(c, BY_ID, PLAN_A)["text"] for c in sent_default])
        self.assertNotEqual([c["text"] for c in sent], [c["text"] for c in sent_default])


class BudgetPromptOptions(unittest.TestCase):
    CONTEXT = {"chunk_id": "laser_ko:p0622:002", "document_id": "laser_ko", "page_pdf": 622,
               "section_path": ["부록", "사양", "일반 사양"], "context_chunk_ids": ["laser_ko:p0622:002"],
               "text": "일반 사양 > 전원\n[범위 근거: 문서 기본값]\n행"}

    def generate(self, contexts, **options):
        sent = []
        generator = OpenAIResponseGenerator("m", client=fake_client(sent), sdk=FAKE_SDK, compact_context=True,
                                            **{"budget_context": True, **options})
        generator.generate("팩스 사양은?", contexts, ["MFC-L2805DW"], Trace())
        return sent[0]

    def test_no_options_is_byte_identical(self):
        for contexts in ([self.CONTEXT], []):
            base = self.generate(contexts)
            for options in ({}, {"short_headers": False, "minimal_no_context": False}):
                self.assertEqual(self.generate(contexts, prompt_options=options), base)
        self.assertEqual(self.generate([self.CONTEXT])["instructions"], BUDGET_SYSTEM_PROMPT + BUDGET_ITEM_INSTRUCTIONS)
        self.assertEqual(self.generate([])["instructions"], BUDGET_SYSTEM_PROMPT)
        self.assertEqual(self.generate([self.CONTEXT])["input"],
                         build_official_prompt("팩스 사양은?", [self.CONTEXT], ["MFC-L2805DW"], compact=True))

    def test_short_headers(self):
        default = build_official_prompt("전력?", [self.CONTEXT], ["MFC-L2805DW"], compact=True)
        self.assertIn("[근거 1] 레이저 PDF 622 사양 > 일반 사양\n일반 사양 > 전원", default)
        short = build_official_prompt("전력?", [self.CONTEXT], ["MFC-L2805DW"], compact=True, short_headers=True)
        self.assertEqual(short, default.replace("[근거 1] 레이저 PDF 622 사양 > 일반 사양\n", "[근거 1] 레이저 PDF 622 사양\n"))
        self.assertNotEqual(short, default)
        # 다음 줄이 같은 낱말로 시작하지 않으면(앞쪽 표 안내·다른 제목·낱말 일부만 같음) 그대로 둔다
        for first in ("(PDF 621쪽에서 이어지는 표의 안내) 안내", "전원 사양", "일반 사양서"):
            other = {**self.CONTEXT, "text": f"{first}\n행"}
            self.assertIn("[근거 1] 레이저 PDF 622 사양 > 일반 사양\n",
                          build_official_prompt("전력?", [other], [], compact=True, short_headers=True))
        lone = {**self.CONTEXT, "section_path": ["일반 사양"]}
        self.assertIn("[근거 1] 레이저 PDF 622\n일반 사양 > 전원",
                      build_official_prompt("전력?", [lone], [], compact=True, short_headers=True))
        self.assertIn("[근거 1] 레이저 PDF 622 사양\n",
                      self.generate([self.CONTEXT], prompt_options={"short_headers": True})["input"])

    def test_unknown_option_fails_fast(self):
        with self.assertRaises(ValueError):
            OpenAIResponseGenerator("m", client=object(), sdk=FAKE_SDK, prompt_options={"typo": True})
        for bad in ({"typo": True}, {"short_headers": "yes"}, ["short_headers"], {"tag_runs_rule": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                op._validate_budget_prompt({"budget_prompt": bad})
        for good in ({}, None, {"short_headers": True, "minimal_no_context": False}):
            op._validate_budget_prompt({"budget_prompt": good})

    def test_tag_run_mode_and_source_names_fail_fast(self):
        for key, bad in (("context_tag_runs", "all"), ("context_tag_runs", False), ("context_tag_runs", "some"),
                         ("context_scope_source_names", "false")):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                op._validate_retrieval_config({**op.CONFIG["retrieval"], key: bad})
        for mode in ("off", "neutral"):
            op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_tag_runs": mode})

    def test_minimal_instruction_only_without_contexts(self):
        options = {"prompt_options": {"minimal_no_context": True}}
        self.assertEqual(self.generate([], **options)["instructions"], NO_CONTEXT_SYSTEM_PROMPT)
        self.assertEqual(self.generate([], **options)["input"], self.generate([])["input"])
        self.assertEqual(self.generate([self.CONTEXT], **options)["instructions"],
                         BUDGET_SYSTEM_PROMPT + BUDGET_ITEM_INSTRUCTIONS)
        # budget 프롬프트가 아니면 쓰지 않는다
        self.assertEqual(self.generate([], budget_context=False, **options)["instructions"], OFFICIAL_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
