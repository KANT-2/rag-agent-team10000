"""각주 줄 출처 청크를 보낸 근거 기록·인용에 넣기(2026-11-26, 양성용 리뷰 P1) 회귀 테스트.

retrieval.context_footnote_chars 가 표 행 뒤에 같은 쪽·같은 표의 다른 청크에서 각주 줄('주N) …')을 더하면, 그 줄은
생성 모델에 보낸 근거다. 인용 규칙:
  1. 그 줄을 준 청크(출처)는 generation_context_chunk_ids(budget 경로) 또는 표 직답 경로의 context_chunk_ids 에 기록한다.
  2. 출처는 같은 근거의 보조 인용(citation_chunk_ids 뒤)으로 인용할 수 있다.
  3. 출처는 늘 그 근거 행과 같은 문서·같은 PDF 쪽이다. 그래서 공식 응답 evidence(문서·쪽으로 중복 제거, 앞 5개)와
     evidence_first 순위는 바뀌지 않는다.
  4. 생성 모델이 읽는 글·context_chunk_ids 는 그대로다(새 ID 는 footnote_chunk_ids·citation_chunk_ids 에만).
  5. 행 자신이나 이미 근거 묶음에 든 청크, 같은 줄을 한 번만 쓰는 정리로 빠진 줄의 청크는 새 출처가 아니다.
표는 시험용 가짜 표다(설명서 문장 없음). 실제 API를 쓰지 않는다.
"""
import copy
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("BRAG_SKIP_OFFICIAL_WARMUP", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.team_agent_api as api  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (DEFAULT_RENDER, FootnoteNotes, PageIndex, RenderOptions,  # noqa: E402
                                  build_page_contexts, context_footnotes, footnote_sources, page_of,
                                  render_page_context, table_row_text, table_row_text_with_sources)
from brag.generate import build_prompt  # noqa: E402
from brag.openai_models import build_official_prompt  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


ALL = ["HL-L2464DW", "DCP-L2640DW", "MFC-L2805DW"]
MARKS = RenderOptions(footnote_marks=True)
ADD = RenderOptions(footnote_marks=True, footnote_chars=200)


def row(page, n, cells, subsection="용지 표", notes=()):
    names = [f"col{i}" for i in range(1, len(cells) + 1)]
    line = " | ".join(v for v in dict.fromkeys(cells) if v)
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": ["부록", "용지"], "subsection": subsection, "chunk_type": "table_row",
            "applicable_models": list(ALL), "models_source": "document_default",
            "cells": dict(zip(names, cells)), "text": "\n".join([f"용지 > {subsection}", line, *notes])}


def text_chunk(page, n, text, subsection="용지 표"):
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": ["부록", "용지"], "subsection": subsection, "chunk_type": "text",
            "applicable_models": list(ALL), "models_source": "document_default", "text": f"용지 > {subsection}\n{text}"}


CHUNKS = [
    # 100쪽: 리뷰의 재현과 같은 모양. 행 004 의 '3mm 2'의 각주 줄 '주2) 조건 나'는 같은 표의 글 조각 007 에만 있다.
    row(100, 2, ["용지", "용량", "팩스", "복사"]),
    row(100, 3, ["보통 용지", "최대 50매 1", "예", "예"], notes=["주1) 조건 가"]),
    row(100, 4, ["두꺼운 용지", "3mm 2", "-", "예"]),
    row(100, 5, ["봉투", "10매 3", "-", "예"]),
    row(100, 6, ["엽서", "4매 2", "예 4", "-"]),
    text_chunk(100, 7, "주2) 조건 나\n주3) 조건 다"),
    text_chunk(100, 8, "주4) 조건 라"),
    # 101~105쪽: 다른 쪽 근거(각주 없음). 공식 응답의 5쪽 한도를 채운다.
    *[text_chunk(page, 1, f"안내 {page}") for page in range(101, 106)],
    # 200쪽: 다른 표(B)의 같은 글 각주 줄이 행보다 먼저 쓰인다 → 행 뒤에 더한 같은 줄은 한 번만 쓰는 정리로 빠진다.
    text_chunk(200, 1, "주2) 같은 조건", subsection="표 B"),
    row(200, 2, ["항목", "값 2"], subsection="표 A"),
    text_chunk(200, 3, "주2) 같은 조건", subsection="표 A"),
    # 201쪽: 순서가 반대. 행 뒤에 더한 줄이 먼저 쓰이고, 뒤 조각(표 B)의 같은 줄이 빠진다.
    row(201, 1, ["항목", "값 2"], subsection="표 A"),
    text_chunk(201, 2, "주2) 같은 조건", subsection="표 A"),
    text_chunk(201, 3, "주2) 같은 조건", subsection="표 B"),
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}
INDEX = PageIndex(CHUNKS)


def short_context(hit):
    """글자 수 한도로 같은 쪽 각주 조각이 빠진 근거 묶음(행 하나)."""
    return build_page_contexts([{"chunk_id": hit}], BY_ID, INDEX, page_chars=1, notes_chars=0)[0]


def context_of(ids):
    """build_page_contexts 와 같은 모양으로, 쪽 안 청크를 고른 근거 묶음(첫 ID 가 앵커)."""
    return {**BY_ID[ids[0]], "context_chunk_ids": list(ids), "citation_chunk_ids": list(ids)}


def before_fix(context, original):
    """고치기 전 render_page_context 가 돌려주던 모양(새 키 없음, 인용 목록은 원래 묶음 그대로)."""
    out = {k: v for k, v in context.items() if k != "footnote_chunk_ids"}
    if "citation_chunk_ids" in original:
        out["citation_chunk_ids"] = original["citation_chunk_ids"]
    else:
        out.pop("citation_chunk_ids", None)
    return out


class ReviewRepro(unittest.TestCase):
    def test_footnote_line_from_another_chunk_is_traced_and_citable(self):
        context = short_context("laser_ko:p0100:004")
        self.assertEqual(context["context_chunk_ids"], ["laser_ko:p0100:004"])
        out = render_page_context(context, BY_ID, ADD, INDEX)
        self.assertEqual(out["text"].split("\n")[-2:], ["두꺼운 용지 | 3mm (주2) | - | 예", "주2) 조건 나"])   # 보낸 글
        self.assertEqual(out["footnote_chunk_ids"], ["laser_ko:p0100:007"])
        self.assertEqual(out["citation_chunk_ids"], ["laser_ko:p0100:004", "laser_ko:p0100:007"])
        self.assertEqual(out["context_chunk_ids"], ["laser_ko:p0100:004"])   # 생성 모델 쪽 목록은 그대로
        self.assertEqual(page_of(BY_ID["laser_ko:p0100:007"]), page_of(context))   # 출처는 같은 문서·쪽

    def test_model_input_is_byte_identical(self):
        # 새 ID 는 생성 프롬프트가 읽지 않는 키에만 있다: 프롬프트 글자가 고치기 전과 같다.
        context = short_context("laser_ko:p0100:004")
        out = render_page_context(context, BY_ID, ADD, INDEX)
        old = before_fix(out, context)
        for compact in (False, True):
            self.assertEqual(build_official_prompt("질문", [out], ["DCP-L2640DW"], compact=compact),
                             build_official_prompt("질문", [old], ["DCP-L2640DW"], compact=compact))
        self.assertEqual(build_prompt("질문", [out], ["DCP-L2640DW"]), build_prompt("질문", [old], ["DCP-L2640DW"]))


class FootnoteNotesStaysCompatible(unittest.TestCase):
    def test_entries_are_the_old_pairs_and_sources_follow_the_lines(self):
        ids = ["laser_ko:p0100:004", "laser_ko:p0100:005", "laser_ko:p0100:006"]
        found = context_footnotes([BY_ID[i] for i in ids], INDEX, ADD, ("laser_ko", 100))
        self.assertIsInstance(found, FootnoteNotes)
        self.assertEqual(found, {"laser_ko:p0100:004": ({"2", "3", "4"}, ["주2) 조건 나"]),
                                 "laser_ko:p0100:005": ({"2", "3", "4"}, ["주3) 조건 다"]),
                                 "laser_ko:p0100:006": ({"2", "3", "4"}, ["주4) 조건 라"])})   # 2) 는 앞 행이 더한 줄
        self.assertEqual(found.sources, {"laser_ko:p0100:004": ["laser_ko:p0100:007"],
                                         "laser_ko:p0100:005": ["laser_ko:p0100:007"],
                                         "laser_ko:p0100:006": ["laser_ko:p0100:008"]})
        two = context_footnotes([BY_ID["laser_ko:p0100:006"]], INDEX, ADD)   # 줄마다 출처 하나, 줄 순서대로
        self.assertEqual(two["laser_ko:p0100:006"], ({"2", "4"}, ["주2) 조건 나", "주4) 조건 라"]))
        self.assertEqual(two.sources, {"laser_ko:p0100:006": ["laser_ko:p0100:007", "laser_ko:p0100:008"]})
        self.assertEqual(context_footnotes([BY_ID["laser_ko:p0100:004"]], INDEX, MARKS).sources, {})   # 더하지 않음

    def test_footnote_sources_helper(self):
        self.assertEqual(footnote_sources(["a", "b", "a", "c", "b"]), ["a", "b", "c"])   # 쓴 순서, 한 번씩
        self.assertEqual(footnote_sources(["a", "b", "c"], ["b", "x"]), ["a", "c"])   # 이미 보낸 청크는 뺀다
        self.assertEqual(footnote_sources([]), [])

    def test_rendered_order_is_row_then_line(self):
        context = context_of(["laser_ko:p0100:004", "laser_ko:p0100:006"])
        out = render_page_context(context, BY_ID, ADD, INDEX)
        self.assertEqual(out["footnote_chunk_ids"], ["laser_ko:p0100:007", "laser_ko:p0100:008"])
        self.assertEqual(out["citation_chunk_ids"],
                         ["laser_ko:p0100:004", "laser_ko:p0100:006", "laser_ko:p0100:007", "laser_ko:p0100:008"])


class NothingAddedKeepsTodaysContext(unittest.TestCase):
    def test_same_keys_and_values_when_no_line_from_another_chunk_is_written(self):
        full = build_page_contexts([{"chunk_id": "laser_ko:p0100:004"}], BY_ID, INDEX, page_chars=2000)[0]
        self.assertIn("laser_ko:p0100:007", full["context_chunk_ids"])   # 각주 조각이 이미 근거에 있다
        short = short_context("laser_ko:p0100:004")
        for context, render in ((full, ADD), (short, MARKS), (short, DEFAULT_RENDER),
                                (short_context("laser_ko:p0100:003"), ADD)):   # 003: 행 자신의 각주 줄
            with self.subTest(ids=context["context_chunk_ids"], render=render):
                out = render_page_context(context, BY_ID, render, INDEX)
                self.assertEqual({k: v for k, v in out.items() if k != "text"},
                                 {k: v for k, v in context.items() if k != "text"})
                self.assertNotIn("footnote_chunk_ids", out)

    def test_line_dropped_by_the_same_line_rule_has_no_source(self):
        # 200쪽: 표 B 조각의 같은 글 줄이 먼저 쓰여, 행 뒤에 더한 줄(표 A 조각 003 의 줄)은 빠진다 → 003 은 출처가 아니다.
        context = context_of(["laser_ko:p0200:002", "laser_ko:p0200:001"])
        context["context_chunk_ids"] = ["laser_ko:p0200:001", "laser_ko:p0200:002"]   # 읽는 순서: B 조각 → A 행
        found = context_footnotes([BY_ID[i] for i in context["context_chunk_ids"]], INDEX, ADD, ("laser_ko", 200))
        self.assertEqual(found.sources, {"laser_ko:p0200:002": ["laser_ko:p0200:003"]})   # 더하기는 했다
        out = render_page_context(context, BY_ID, ADD, INDEX)
        self.assertEqual(out["text"].count("주2) 같은 조건"), 1)
        self.assertNotIn("footnote_chunk_ids", out)
        self.assertEqual(out["citation_chunk_ids"], context["citation_chunk_ids"])
        # 201쪽: 행 뒤에 더한 줄이 먼저 쓰이고(출처 002), 뒤 조각(표 B, 003)의 같은 줄이 빠진다.
        other = context_of(["laser_ko:p0201:001", "laser_ko:p0201:003"])
        out = render_page_context(other, BY_ID, ADD, INDEX)
        self.assertEqual(out["text"].count("주2) 같은 조건"), 1)
        self.assertEqual(out["footnote_chunk_ids"], ["laser_ko:p0201:002"])


class SingleRowPath(unittest.TestCase):
    def test_table_row_text_with_sources(self):
        c = BY_ID["laser_ko:p0100:004"]
        text, sources = table_row_text_with_sources(c, INDEX, ADD)
        self.assertEqual(text, table_row_text(c, INDEX, ADD))
        self.assertEqual(text, "용지 > 용지 표\n두꺼운 용지 | 3mm (주2) | - | 예\n주2) 조건 나")
        self.assertEqual(sources, ["laser_ko:p0100:007"])
        self.assertEqual(table_row_text_with_sources(c, INDEX, MARKS), (table_row_text(c, INDEX, MARKS), []))
        own = BY_ID["laser_ko:p0100:003"]   # 행 자신의 각주 줄만 쓴다: 새 출처 없음
        self.assertEqual(table_row_text_with_sources(own, INDEX, ADD)[1], [])
        one_line = {**c, "text": "두꺼운 용지 | 3mm 2 | - | 예"}   # 줄이 하나면 글을 바꾸지 않는다
        self.assertEqual(table_row_text_with_sources(one_line, INDEX, ADD), (one_line["text"], []))

    def test_fact_context_without_context_chunk_ids(self):
        fact = {**BY_ID["laser_ko:p0100:004"], "prepared_answer": "3mm"}
        out = render_page_context(fact, BY_ID, ADD, INDEX)
        self.assertEqual(out["text"], table_row_text(fact, INDEX, ADD))
        self.assertEqual(out["footnote_chunk_ids"], ["laser_ko:p0100:007"])
        self.assertEqual(out["citation_chunk_ids"], ["laser_ko:p0100:004", "laser_ko:p0100:007"])
        self.assertNotIn("context_chunk_ids", out)   # 프롬프트의 '페이지 묶음' 표시가 바뀌지 않게
        self.assertEqual(render_page_context(fact, BY_ID, MARKS, INDEX),
                         {**fact, "text": table_row_text(fact, INDEX, MARKS)})   # 더한 줄이 없으면 지금과 같다


def retrieval_config(**switches):
    return {**op.CONFIG["retrieval"], "structured_spec_context": False, "context_prune_from_rank": 0,
            "context_match_chars": 0, "context_group_tail_chars": 0, "context_tag_runs": "off",
            "context_scope_source_names": True, "context_table_cells": "text", "context_row_continuation": False,
            "context_footnote_marks": True, "context_footnote_chars": 0, "evidence_first_ranking": True, **switches}


class TraceRecordsTheSource(unittest.TestCase):
    def grounded(self, contexts, **switches):
        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        trace = Trace(retrieval={})
        with patch.dict(op.CONFIG, {"retrieval": retrieval_config(**switches)}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                patch.object(op, "_page_index", return_value=INDEX):
            op._generate_grounded("두꺼운 용지 두께는?", contexts, ["DCP-L2640DW"], trace)
        return generator.generate.call_args.args[1], trace.retrieval["generation_context_chunk_ids"]

    def test_generation_context_chunk_ids(self):
        contexts = [short_context("laser_ko:p0100:004"), short_context("laser_ko:p0101:001")]
        sent, logged = self.grounded(contexts, context_footnote_chars=200)
        self.assertEqual(logged, [[
            {"context_number": 1, "chunk_ids": ["laser_ko:p0100:004", "laser_ko:p0100:007"],
             "footnote_chunk_ids": ["laser_ko:p0100:007"]},
            {"context_number": 2, "chunk_ids": ["laser_ko:p0101:001"]}]])   # 더한 줄이 없는 근거는 지금과 같은 모양
        self.assertEqual([c["context_chunk_ids"] for c in sent], [c["context_chunk_ids"] for c in contexts])
        self.assertIn("3mm (주2) | - | 예\n주2) 조건 나", sent[0]["text"])
        _, without = self.grounded(contexts)   # 더하기를 끄면 고치기 전 기록과 같다
        self.assertEqual(without, [[{"context_number": 1, "chunk_ids": ["laser_ko:p0100:004"]},
                                    {"context_number": 2, "chunk_ids": ["laser_ko:p0101:001"]}]])

    def test_spec_row_first_route(self):
        source = BY_ID["laser_ko:p0100:004"]
        for chars, recorded in ((0, [source["chunk_id"]]), (200, [source["chunk_id"], "laser_ko:p0100:007"])):
            with self.subTest(footnote_chars=chars):
                checker = Mock()
                checker.generate.return_value = dict(status="answered", answer="3mm 입니다.", used_evidence=[1],
                                                     served_model="m", issues=[])
                trace = Trace(retrieval={})
                with patch.dict(op.CONFIG, {"retrieval": retrieval_config(context_footnote_chars=chars)}), \
                        patch.dict(op.CONFIG["generation"], {"spec_row_first": True}), \
                        patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                        patch.object(op, "_page_index", return_value=INDEX), \
                        patch.object(op, "retrieve", return_value=[{"chunk_id": source["chunk_id"]}]), \
                        patch.object(op, "_contexts", return_value=[source]), \
                        patch.object(op, "_spec_row_match", return_value=(1, "두꺼운 용지 용량", "3mm 2", [], source)), \
                        patch.object(op, "_generator", return_value=checker), \
                        patch.object(op, "_generate_grounded") as grounded:
                    result = op.answer({"question": "DCP-L2640DW의 두꺼운 용지 용량은?"}, trace)
                grounded.assert_not_called()
                sent = checker.generate.call_args.args[1][0]
                render = ADD if chars else MARKS
                self.assertEqual(sent["text"], table_row_text(source, INDEX, render))   # 확인 호출의 글은 그대로
                self.assertEqual(sent["context_chunk_ids"], [source["chunk_id"]])
                self.assertEqual(sent.get("footnote_chunk_ids", []), recorded[1:])
                self.assertEqual(trace.retrieval["answer_route"], "spec_row_first")
                self.assertEqual(trace.retrieval["final_context_ids"], [source["chunk_id"]])
                self.assertEqual(trace.retrieval["context_chunk_ids"], [recorded])
                self.assertEqual(trace.retrieval["citation_chunk_ids"], [recorded])
                self.assertEqual([c["chunk_id"] for c in result["citations"]], recorded)


class CitationPolicyKeepsOfficialEvidence(unittest.TestCase):
    """같은 쪽 출처를 보조 인용으로 더해도 공식 응답 evidence(app/team_agent_api._build_response 를 그대로 부른다)와
    evidence_first 순위가 같다."""

    def run_answer(self, contexts):
        final = [{"chunk_id": c["chunk_id"], "rank": i, "score": 1.0} for i, c in enumerate(contexts, 1)]
        original = copy.deepcopy(final)

        def retrieve(question, found, trace, **_):
            trace.retrieval = {"final_ranking": copy.deepcopy(final)}
            return copy.deepcopy(final)

        def generate(question, sent, targets, trace):
            trace.add_call(api.GENERATION_MODEL, 100, 20)
            return {"status": "answered", "answer": "답", "used_evidence": list(range(1, len(sent) + 1)),
                    "served_model": api.GENERATION_MODEL, "issues": []}

        generator = Mock()
        generator.generate.side_effect = generate
        trace = Trace()
        with patch.dict(op.CONFIG, {"retrieval": retrieval_config(context_footnote_chars=200)}), \
                patch.dict(op.CONFIG["generation"], {"context_profile": "budget", "spec_row_first": False}), \
                patch.object(op, "retrieve", side_effect=retrieve), \
                patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                patch.object(op, "_page_index", return_value=INDEX), \
                patch.object(op, "_contexts", return_value=contexts), \
                patch.object(op, "_generator", return_value=generator):
            # 모델 둘 = 근거 8개까지 보낸다(6개 모두 보내고 모두 인용).
            result = op.answer({"question": "HL-L2464DW와 DCP-L2640DW의 두꺼운 용지 두께는?"}, trace)
        return result, trace, original

    def assert_same_official_evidence(self, contexts):
        result, trace, original = self.run_answer(contexts)
        cited = [c["chunk_id"] for c in result["citations"]]
        self.assertIn("laser_ko:p0100:007", cited)   # 각주 출처는 보조 인용이다
        self.assertLess(cited.index("laser_ko:p0100:004"), cited.index("laser_ko:p0100:007"))   # 같은 쪽 행이 먼저
        logged = [entry for call in trace.retrieval["generation_context_chunk_ids"] for entry in call]
        self.assertEqual([e.get("footnote_chunk_ids") for e in logged if "footnote_chunk_ids" in e],
                         [["laser_ko:p0100:007"]])
        without = {**result, "citations": [c for c in result["citations"] if c["chunk_id"] != "laser_ko:p0100:007"]}
        with_footnote = api._build_response(result, trace).evidence
        self.assertEqual(with_footnote, api._build_response(without, trace).evidence)
        self.assertEqual(len(with_footnote), 5)
        # evidence_first: 답변 경로가 다시 매긴 순위 = 각주 출처를 뺀 인용으로 다시 매긴 순위
        reordered = op._evidence_first(copy.deepcopy(original), without["citations"], BY_ID)
        self.assertEqual(trace.retrieval["final_ranking"], reordered)
        return [(e.document_id, e.pdf_page) for e in with_footnote]

    def test_footnote_context_first_or_last(self):
        pages = [short_context("laser_ko:p0100:004"),
                 *(short_context(f"laser_ko:p{p:04d}:001") for p in range(101, 106))]
        self.assertEqual(self.assert_same_official_evidence(pages),
                         [("MAN-LASER-CVL2508", p) for p in range(100, 105)])
        self.assertEqual(self.assert_same_official_evidence(pages[1:] + pages[:1]),   # 6번째 쪽은 한도 밖
                         [("MAN-LASER-CVL2508", p) for p in range(101, 106)])

    def test_evidence_first_on_a_small_ranking(self):
        # 순위에 100쪽이 없어도(인용만 있는 쪽) 그 쪽의 대표 청크는 각주 출처가 아니라 먼저 인용된 행이다.
        ranking = [{"chunk_id": "laser_ko:p0101:001", "rank": 1}, {"chunk_id": "laser_ko:p0102:001", "rank": 2}]
        row, note, other = (op._citation(BY_ID[i]) for i in
                            ("laser_ko:p0100:004", "laser_ko:p0100:007", "laser_ko:p0102:001"))
        with_note = op._evidence_first(copy.deepcopy(ranking), [row, other, note], BY_ID)
        self.assertEqual(with_note, op._evidence_first(copy.deepcopy(ranking), [row, other], BY_ID))
        self.assertEqual([item["chunk_id"] for item in with_note],
                         ["laser_ko:p0100:004", "laser_ko:p0102:001", "laser_ko:p0101:001"])


if __name__ == "__main__":
    unittest.main()
