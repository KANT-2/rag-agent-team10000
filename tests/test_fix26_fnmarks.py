"""표 칸의 각주 번호를 각주 줄과 잇는 스위치(2026-11-26) 테스트. 기본값은 지금과 같은 글자이고, 켜면 각주 줄이
보내는 근거(같은 표)에 있는 번호만 '(주N)'으로 쓴다. 값인 숫자는 바꾸지 않는다. 표는 시험용 가짜 표다(설명서 문장
없음). 실제 API를 쓰지 않는다."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (DEFAULT_RENDER, PageIndex, RenderOptions, build_page_contexts,  # noqa: E402
                                  context_footnotes, footnote_lines, mark_footnotes, render_members,
                                  render_page_context, table_row_line, table_row_text)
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


def row(page, n, cells, section=("부록", "용지"), subsection="용지 표", notes=()):
    """ingest 와 같은 행 줄: 위치 칸(col1…)은 빈 칸을 빼고 같은 값을 한 번만 쓴다."""
    names = [f"col{i}" for i in range(1, len(cells) + 1)]
    line = " | ".join(v for v in dict.fromkeys(cells) if v)
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": list(section), "subsection": subsection, "chunk_type": "table_row",
            "applicable_models": list(ALL), "models_source": "document_default",
            "cells": dict(zip(names, cells)), "text": "\n".join([f"{section[-1]} > {subsection}", line, *notes])}


def text_chunk(page, n, text, section=("부록", "용지"), subsection="용지 표"):
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": list(section), "subsection": subsection, "chunk_type": "text",
            "applicable_models": list(ALL), "models_source": "document_default",
            "text": f"{section[-1]} > {subsection}\n{text}"}


SPEC = ("부록", "사양")
CHUNKS = [
    # 100쪽 '용지 표'(칸 넷, 머리글 한 줄). 주1)은 행 안에, 주2)·주3)·주6)은 같은 표의 글 조각(007)에 있다.
    text_chunk(100, 1, "표 안내"),
    row(100, 2, ["용지", "용량", "팩스 1", "복사"]),
    row(100, 3, ["보통 용지", "최대 50매 1", "예", "예 2"], notes=["주1) 조건 가"]),
    row(100, 4, ["두꺼운 용지", "3mm 2", "-", "예"]),
    row(100, 5, ["광택지 2, Photo 2", "최대 6", "-", "-"]),
    row(100, 6, ["다용도 용지함 3 (DCP-L2640DW)", "약 1", "-", "예"]),
    text_chunk(100, 7, "주2) 조건 나\n주3) 조건 다\n주6) 조건 라"),
    # 100쪽 다른 표(다른 소제목): 이 표에는 주2) 줄이 없다(같은 쪽 다른 표의 주2)는 이 번호의 각주가 아니다).
    row(100, 8, ["방식", "그룹 2"], subsection="다른 표"),
    # 101쪽: 같은 표가 이어지지만 이 쪽에는 각주 줄이 없다.
    row(101, 1, ["봉투", "10매 2", "-", "예"]),
    # 102→103쪽: 쪽을 넘어 이어지는 사양표 행. 주2)는 103쪽 표 아래에 있다.
    row(102, 1, ["소비 전력", "복사 2", "• (HL-L2464DW) 약 111 W • (DCP-L2640DW)"], section=SPEC, subsection="일반 사양"),
    row(103, 1, ["소비 전력", "", "약 222 W"], section=SPEC, subsection="일반 사양"),
    text_chunk(103, 2, "주2) 조건 마", section=SPEC, subsection="일반 사양"),
    # 104→105쪽: 같은 절이 다음 쪽으로 이어지고, 이어지는 행의 주2)는 105쪽 글 조각에 있다.
    row(104, 1, ["항목 A", "값 a"], section=("부록", "기타"), subsection="기타 표"),
    row(105, 1, ["항목 B", "값 b 2"], section=("부록", "기타"), subsection="기타 표"),
    text_chunk(105, 2, "주2) 조건 바", section=("부록", "기타"), subsection="기타 표"),
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}
INDEX = PageIndex(CHUNKS)


def original(chunk_id):
    return BY_ID[chunk_id]["text"].split("\n")[1]


def line(chunk_id, render, numbers=None):
    return table_row_line(BY_ID[chunk_id], INDEX, render, numbers)


def page_context(hit, page_chars=2000, notes_chars=300, continuation_chars=0):
    return build_page_contexts([{"chunk_id": hit}], BY_ID, INDEX, page_chars=page_chars, notes_chars=notes_chars,
                               continuation_chars=continuation_chars)[0]


class DefaultIsUnchanged(unittest.TestCase):
    def test_defaults_are_off(self):
        self.assertEqual(RenderOptions(footnote_marks=False, footnote_chars=0), DEFAULT_RENDER)
        for c in CHUNKS:
            if c["chunk_type"] == "table_row":
                self.assertEqual(table_row_line(c, INDEX, DEFAULT_RENDER), original(c["chunk_id"]))
                self.assertEqual(table_row_text(c, INDEX, DEFAULT_RENDER), c["text"])

    def test_render_page_context_with_defaults_is_identical(self):
        for hit in ("laser_ko:p0100:004", "laser_ko:p0101:001", "laser_ko:p0102:001"):
            context = page_context(hit)
            self.assertEqual(render_page_context(context, BY_ID, DEFAULT_RENDER, INDEX)["text"], context["text"])
        rows = [c for c in CHUNKS if c["page_pdf"] == 100]
        self.assertEqual(render_members(rows, DEFAULT_RENDER, INDEX, context_footnotes(rows, INDEX, DEFAULT_RENDER)),
                         render_members(rows))

    def test_marks_without_footnote_lines_keep_the_line_byte_for_byte(self):
        for c in CHUNKS:
            if c["chunk_type"] == "table_row":
                self.assertEqual(table_row_line(c, INDEX, MARKS, set()), original(c["chunk_id"]))


class MarkOnlyFootnoteNumbers(unittest.TestCase):
    def test_mark_shapes(self):
        for text, numbers, expected in (
                ("3mm 2", {"2"}, "3mm (주2)"),
                ("최대 50매 1", {"1"}, "최대 50매 (주1)"),
                ("예 2", {"2"}, "예 (주2)"),
                ("팩스 1", {"1"}, "팩스 (주1)"),
                ("광택지 2, Photo 2", {"2"}, "광택지 (주2), Photo (주2)"),
                ("다용도 용지함 3 (DCP-L2640DW)", {"3"}, "다용도 용지함 (주3) (DCP-L2640DW)"),
                ("길이 1: 100 mm", {"1"}, "길이 (주1): 100 mm"),
                ("Windows 10 Pro 4 5", {"4", "5"}, "Windows 10 Pro (주4) (주5)")):
            with self.subTest(text=text):
                self.assertEqual(mark_footnotes(text, numbers), expected)

    def test_number_without_its_footnote_line_stays(self):
        self.assertEqual(mark_footnotes("3mm 2", set()), "3mm 2")
        self.assertEqual(mark_footnotes("3mm 2", {"1", "3"}), "3mm 2")
        self.assertEqual(mark_footnotes("Windows 10 Pro 4 5", {"4"}), "Windows 10 Pro 4 5")   # 묶음은 통째로만

    def test_value_digits_are_never_rewritten(self):
        every = {str(n) for n in range(1, 10)}
        for text in ("2", "최대 6", "최소 2", "약 1", "2 x 3", "N in 1, 2 in 1", "사본 4 in 1", "1 2", "단계 1 2 1 2",
                     "정렬 1 1 2 2", "1,200페이지", "수명 1,200페이지", "용량 1(A4)", "10 cm", "A4 2매", "Windows 10",
                     "0 1 2 3 4", "[용지함 1]"):
            with self.subTest(text=text):
                self.assertEqual(mark_footnotes(text, every), text)

    def test_footnote_lines(self):
        self.assertEqual(footnote_lines(BY_ID["laser_ko:p0100:007"]), {"2": "주2) 조건 나", "3": "주3) 조건 다",
                                                                      "6": "주6) 조건 라"})
        self.assertEqual(footnote_lines(BY_ID["laser_ko:p0100:003"]), {"1": "주1) 조건 가"})
        self.assertEqual(footnote_lines(text_chunk(1, 1, "주10) 두 자리\n본문 주2) 가운데")), {})


class FootnoteMustBeInTheSentTable(unittest.TestCase):
    def test_own_footnote_only_without_context(self):
        # 행 하나만 볼 때(numbers 없음)는 그 행 청크의 각주 줄 번호만 잇는다.
        self.assertEqual(line("laser_ko:p0100:003", MARKS), "보통 용지 | 최대 50매 (주1) | 예 | 예 2")
        self.assertEqual(line("laser_ko:p0100:004", MARKS), original("laser_ko:p0100:004"))

    def test_page_context_ties_marks_to_the_same_table_only(self):
        context = page_context("laser_ko:p0100:004")
        self.assertIn("laser_ko:p0100:007", context["context_chunk_ids"])
        out = render_page_context(context, BY_ID, MARKS, INDEX)
        self.assertEqual({k: v for k, v in out.items() if k != "text"},
                         {k: v for k, v in context.items() if k != "text"})   # 청크·순서·인용은 그대로
        expected = {
            "laser_ko:p0100:002": "용지 | 용량 | 팩스 (주1) | 복사",
            "laser_ko:p0100:003": "보통 용지 | 최대 50매 (주1) | 예 | 예 (주2)",
            "laser_ko:p0100:004": "두꺼운 용지 | 3mm (주2) | - | 예",
            "laser_ko:p0100:005": "광택지 (주2), Photo (주2) | 최대 6 | -",   # '최대 6'은 주6) 줄이 있어도 값
            "laser_ko:p0100:006": "다용도 용지함 (주3) (DCP-L2640DW) | 약 1 | - | 예",
        }
        old, new = context["text"].split("\n"), out["text"].split("\n")
        self.assertEqual(len(old), len(new))
        changed = {a: b for a, b in zip(old, new) if a != b}
        self.assertEqual(changed, {original(k): v for k, v in expected.items()})
        self.assertIn("방식 | 그룹 2", new)   # 다른 표의 '2'는 그대로

    def test_next_page_of_the_same_table_without_footnote_stays(self):
        context = page_context("laser_ko:p0101:001")
        out = render_page_context(context, BY_ID, MARKS, INDEX)
        self.assertEqual(out["text"], context["text"])

    def test_cells_and_labeled_modes_mark_names_and_values(self):
        ids = page_context("laser_ko:p0100:004")["context_chunk_ids"]
        numbers = context_footnotes([BY_ID[i] for i in ids], INDEX, MARKS)["laser_ko:p0100:003"][0]
        self.assertEqual(numbers, {"1", "2", "3", "6"})
        cells = RenderOptions(table_cells="cells", footnote_marks=True)
        labeled = RenderOptions(table_cells="labeled", footnote_marks=True)
        self.assertEqual(line("laser_ko:p0100:005", cells, numbers), "광택지 (주2), Photo (주2) | 최대 6 | - | -")
        self.assertEqual(line("laser_ko:p0100:003", labeled, numbers),
                         "보통 용지 | 용량: 최대 50매 (주1) | 팩스 (주1): 예 | 복사: 예 (주2)")
        self.assertEqual(line("laser_ko:p0100:002", labeled, numbers), "용지 | 용량 | 팩스 (주1) | 복사")
        self.assertEqual(line("laser_ko:p0100:003", RenderOptions(table_cells="labeled"), numbers),
                         "보통 용지 | 용량: 최대 50매 1 | 팩스 1: 예 | 복사: 예 2")   # 스위치를 끄면 지금과 같음

    def test_label_choice_uses_the_original_value_length(self):
        long = "가" * 28 + " 2"   # 원래 30자(열 이름을 붙이는 한도), 바꾸면 33자
        chunks = [row(100, 2, ["용지", "용량", "팩스 1", "복사"]), row(100, 3, ["보통 용지", "a", "b", long])]
        index = PageIndex(chunks)
        labeled = RenderOptions(table_cells="labeled", footnote_marks=True)
        self.assertEqual(table_row_line(chunks[1], index, labeled, {"2"}),
                         f"보통 용지 | 용량: a | 팩스 1: b | 복사: {'가' * 28} (주2)")

    def test_continued_row_name_is_marked_like_the_cells(self):
        both = RenderOptions(row_continuation=True, footnote_marks=True)
        self.assertEqual(line("laser_ko:p0103:001", both, {"2"}),
                         "(PDF 102쪽 '복사 (주2)' 행에서 이어짐) 소비 전력 | • (DCP-L2640DW) 약 222 W")
        self.assertEqual(line("laser_ko:p0103:001", both, set()),
                         "(PDF 102쪽 '복사 2' 행에서 이어짐) 소비 전력 | • (DCP-L2640DW) 약 222 W")
        context = page_context("laser_ko:p0102:001")
        self.assertEqual(context["context_chunk_ids"], ["laser_ko:p0102:001"])
        self.assertEqual(render_page_context(context, BY_ID, MARKS, INDEX)["text"], context["text"])   # 주2)가 다른 쪽


class AddMissingFootnoteLines(unittest.TestCase):
    def setUp(self):
        # 글자 수 한도로 같은 쪽 각주 조각(007)이 빠진 근거 묶음.
        self.context = page_context("laser_ko:p0100:004", page_chars=1, notes_chars=0)
        self.assertEqual(self.context["context_chunk_ids"], ["laser_ko:p0100:004"])

    def test_adds_the_same_page_same_table_line_and_marks_it(self):
        out = render_page_context(self.context, BY_ID, ADD, INDEX)
        self.assertEqual(out["text"].split("\n")[-2:], ["두꺼운 용지 | 3mm (주2) | - | 예", "주2) 조건 나"])
        # 더한 '주2) 조건 나'는 007 의 글이므로 007 은 보낸 근거다(2026-11-26 양성용 리뷰 P1): 보조 인용 뒤에 붙고
        # footnote_chunk_ids 에 따로 적힌다. 생성 모델이 읽는 context_chunk_ids 는 그대로다(tests/test_fix26_fnids.py).
        self.assertEqual({k: v for k, v in out.items() if k != "text"},
                         {**{k: v for k, v in self.context.items() if k != "text"},
                          "citation_chunk_ids": ["laser_ko:p0100:004", "laser_ko:p0100:007"],
                          "footnote_chunk_ids": ["laser_ko:p0100:007"]})
        self.assertEqual(render_page_context(self.context, BY_ID, MARKS, INDEX)["text"], self.context["text"])

    def test_adding_without_marks_and_budget_limits(self):
        add_only = RenderOptions(footnote_chars=200)
        self.assertEqual(render_page_context(self.context, BY_ID, add_only, INDEX)["text"],
                         self.context["text"] + "\n주2) 조건 나")
        small = RenderOptions(footnote_marks=True, footnote_chars=len("주2) 조건 나"))   # 줄 + 줄바꿈 1자가 넘는다
        self.assertEqual(render_page_context(self.context, BY_ID, small, INDEX)["text"], self.context["text"])

    def test_each_line_once_per_context_and_only_from_the_same_page_and_table(self):
        ids = ["laser_ko:p0100:004", "laser_ko:p0100:005", "laser_ko:p0100:008"]
        found = context_footnotes([BY_ID[i] for i in ids], INDEX, ADD)
        self.assertEqual(found["laser_ko:p0100:004"], ({"2"}, ["주2) 조건 나"]))
        self.assertEqual(found["laser_ko:p0100:005"], ({"2"}, []))   # 앞 행에 더한 줄로 잇는다
        self.assertEqual(found["laser_ko:p0100:008"], (set(), []))   # 다른 표: 더하지 않는다
        two = context_footnotes([BY_ID[i] for i in ("laser_ko:p0100:004", "laser_ko:p0100:006")], INDEX, ADD,
                                ("laser_ko", 100))   # 행마다 빠진 각주 줄을 그 행 뒤에 하나씩
        self.assertEqual(two["laser_ko:p0100:004"], ({"2", "3"}, ["주2) 조건 나"]))
        self.assertEqual(two["laser_ko:p0100:006"], ({"2", "3"}, ["주3) 조건 다"]))
        self.assertEqual(context_footnotes([BY_ID["laser_ko:p0101:001"]], INDEX, ADD)["laser_ko:p0101:001"],
                         (set(), []))   # 같은 표라도 다른 쪽의 각주 줄은 더하지 않는다
        self.assertEqual(context_footnotes([BY_ID["laser_ko:p0100:004"]], INDEX, MARKS)["laser_ko:p0100:004"],
                         (set(), []))   # footnote_chars 0: 더하지 않는다

    def test_next_page_part_gets_marks_but_no_added_lines(self):
        # 다음 쪽 이어짐 조각은 한 줄로 이어 쓰므로 각주 줄을 끼우지 않는다(번호도 그대로). 각주 조각이 함께 오면 잇는다.
        short = page_context("laser_ko:p0104:001", continuation_chars=1)
        self.assertEqual(short["context_chunk_ids"], ["laser_ko:p0104:001", "laser_ko:p0105:001"])
        self.assertEqual(render_page_context(short, BY_ID, ADD, INDEX)["text"], short["text"])
        found = context_footnotes([BY_ID[i] for i in short["context_chunk_ids"]], INDEX, ADD, ("laser_ko", 104))
        self.assertEqual(found["laser_ko:p0105:001"], (set(), []))
        full = page_context("laser_ko:p0104:001", continuation_chars=400)
        self.assertIn("laser_ko:p0105:002", full["context_chunk_ids"])
        out = render_page_context(full, BY_ID, ADD, INDEX)["text"]
        self.assertEqual(out, full["text"].replace("항목 B | 값 b 2", "항목 B | 값 b (주2)"))

    def test_table_row_text_uses_own_lines_and_adds_same_page_lines(self):
        c = BY_ID["laser_ko:p0100:003"]
        self.assertEqual(table_row_text(c, INDEX, MARKS), "용지 > 용지 표\n보통 용지 | 최대 50매 (주1) | 예 | 예 2\n주1) 조건 가")
        self.assertEqual(table_row_text(c, INDEX, ADD),
                         "용지 > 용지 표\n보통 용지 | 최대 50매 (주1) | 예 | 예 (주2)\n주1) 조건 가\n주2) 조건 나")


class PipelineUsesTheSwitch(unittest.TestCase):
    def retrieval(self, **switches):
        return {**op.CONFIG["retrieval"], "context_prune_from_rank": 0, "context_match_chars": 0,
                "context_tag_runs": "off", "context_scope_source_names": True, "context_table_cells": "text",
                "context_row_continuation": False, "context_footnote_marks": False, "context_footnote_chars": 0,
                **switches}

    def grounded(self, contexts, **switches):
        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval(**switches)}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                patch.object(op, "_page_index", return_value=INDEX):
            op._generate_grounded("DCP-L2640DW의 두꺼운 용지 두께는?", contexts, ["DCP-L2640DW"], Trace())
        return generator.generate.call_args.args[1]

    def test_budget_path(self):
        contexts = [page_context("laser_ko:p0100:004")]
        self.assertTrue(all(a is b for a, b in zip(self.grounded(contexts), contexts)))
        sent = self.grounded(contexts, context_footnote_marks=True)
        self.assertEqual([c["context_chunk_ids"] for c in sent], [c["context_chunk_ids"] for c in contexts])
        self.assertEqual([c["citation_chunk_ids"] for c in sent], [c["citation_chunk_ids"] for c in contexts])
        self.assertIn("두꺼운 용지 | 3mm (주2) | - | 예", sent[0]["text"])
        short = [page_context("laser_ko:p0100:004", page_chars=1, notes_chars=0)]
        self.assertNotIn("주2)", self.grounded(short, context_footnote_marks=True)[0]["text"])
        self.assertIn("3mm (주2) | - | 예\n주2) 조건 나",
                      self.grounded(short, context_footnote_marks=True, context_footnote_chars=200)[0]["text"])

    def test_spec_row_first_sends_the_marked_row_and_cites_the_chunk(self):
        source = BY_ID["laser_ko:p0100:003"]
        # 각주 줄을 더하면('주2) 조건 나', 007 의 글) 007 도 행 다음 보조 인용이다(2026-11-26 양성용 리뷰 P1).
        for switches, expected, cited in (
                ({}, source["text"], [source["chunk_id"]]),
                ({"context_footnote_marks": True}, table_row_text(source, INDEX, MARKS), [source["chunk_id"]]),
                ({"context_footnote_marks": True, "context_footnote_chars": 200}, table_row_text(source, INDEX, ADD),
                 [source["chunk_id"], "laser_ko:p0100:007"])):
            with self.subTest(switches=switches):
                checker = Mock()
                checker.generate.return_value = dict(status="answered", answer="최대 50매입니다.", used_evidence=[1],
                                                     served_model="m", issues=[])
                trace = Trace(retrieval={})
                with patch.dict(op.CONFIG, {"retrieval": self.retrieval(**switches)}), \
                        patch.dict(op.CONFIG["generation"], {"spec_row_first": True}), \
                        patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                        patch.object(op, "_page_index", return_value=INDEX), \
                        patch.object(op, "retrieve", return_value=[{"chunk_id": source["chunk_id"]}]), \
                        patch.object(op, "_contexts", return_value=[source]), \
                        patch.object(op, "_spec_row_match", return_value=(1, "보통 용지 용량", "최대 50매 1", [], source)), \
                        patch.object(op, "_generator", return_value=checker), \
                        patch.object(op, "_generate_grounded") as grounded:
                    result = op.answer({"question": "DCP-L2640DW의 보통 용지 용량은?"}, trace)
                grounded.assert_not_called()
                sent = checker.generate.call_args.args[1]
                self.assertEqual(sent[0]["text"], expected)
                self.assertEqual(sent[0]["context_chunk_ids"], [source["chunk_id"]])   # 모델 입력 쪽 목록은 그대로
                self.assertEqual(sent[0]["citation_chunk_ids"], cited)
                self.assertEqual([c["chunk_id"] for c in result["citations"]], cited)

    def test_invalid_switch_values_fail_fast(self):
        for key, bad in (("context_footnote_marks", "true"), ("context_footnote_marks", 1),
                         ("context_footnote_chars", -1), ("context_footnote_chars", True),
                         ("context_footnote_chars", "200"), ("context_footnote_chars", 1.5)):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                op._validate_retrieval_config({**op.CONFIG["retrieval"], key: bad})
        op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_footnote_marks": True,
                                       "context_footnote_chars": 200})

    def test_render_options_read_the_config(self):
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval()}):
            self.assertEqual(op._render_options(), DEFAULT_RENDER)
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval(context_footnote_marks=True,
                                                                context_footnote_chars=200)}):
            self.assertEqual(op._render_options(), ADD)


if __name__ == "__main__":
    unittest.main()
