"""표 행을 칸(cells)으로 다시 쓰는 스위치(2026-11-26) 테스트. 기본값은 지금과 같은 글자이고, 켜면 보내는 근거·순서·
인용은 같고 표 행 줄만 바뀐다. 표는 시험용 가짜 표다(설명서 문장 없음). 실제 API를 쓰지 않는다."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (DEFAULT_RENDER, PageIndex, RenderOptions, build_page_contexts,  # noqa: E402
                                  continued_row, render_members, render_page_context, table_row_labels,
                                  table_row_line, table_row_text)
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
CELLS = RenderOptions(table_cells="cells")
LABELED = RenderOptions(table_cells="labeled")
CONT = RenderOptions(row_continuation=True)


def row(page, n, cells, section=("부록", "용지"), subsection="용지 표", notes=(), names=None):
    """ingest 와 같은 행 줄: 위치 칸(col1…)은 빈 칸을 빼고 같은 값을 한 번만, 이름 칸은 '이름: 값'."""
    names = names or [f"col{i}" for i in range(1, len(cells) + 1)]
    line = (" | ".join(v for v in dict.fromkeys(cells) if v) if names[0] == "col1"
            else " | ".join(f"{h}: {v}" for h, v in zip(names, cells) if v))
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
ERR = ("문제 해결", "오류 메시지")
CHUNKS = [
    # 60쪽: 두 줄 머리글(위 줄 '용도'가 아래 세 칸을 덮고, 크기 열이 두 칸)의 기능 표. 61쪽은 머리글 없이 이어진다.
    text_chunk(60, 1, "표 안내"),
    row(60, 2, ["용지", "크기", "", "용도", "", ""]),
    row(60, 3, ["용지", "크기", "", "팩스 1", "복사", "인쇄"]),
    row(60, 4, ["낱장", "A4", "210 mm", "예", "예", "예"]),
    row(60, 5, ["낱장", "Legal", "356 mm", "-", "예 2", "-"], notes=["주2) 일부 모델만 해당"]),
    row(60, 6, ["봉투", "DL", "", "-", "-", "예"]),
    row(61, 1, ["카드", "사진", "10 cm", "-", "예", "예"]),
    # 62→63쪽: 행이 쪽을 넘어 이어지고, 앞쪽 행 끝의 모델 묶음에는 값이 없다(값은 63쪽 첫 행).
    row(62, 1, ["프린터 유형", "", "레이저"], section=SPEC, subsection="일반 사양"),
    row(62, 2, ["소비 전력", "복사 2", "• (HL-L2464DW) 약 111 W • (DCP-L2640DW)"], section=SPEC, subsection="일반 사양"),
    row(63, 1, ["소비 전력", "", "약 222 W"], section=SPEC, subsection="일반 사양"),
    row(63, 2, ["소비 전력", "대기", "약 33 W"], section=SPEC, subsection="일반 사양"),
    # 70→71쪽: 이름 칸 표(이미 '이름: 값')의 행이 이어진다.
    row(70, 1, ["[오류 A]", "원인 글", "• (MFC-L2805DW)"], section=ERR, subsection="", names=["오류 메시지", "원인", "조치"]),
    row(71, 1, ["", "", "조치 글"], section=ERR, subsection="", names=["오류 메시지", "원인", "조치"]),
    # 80쪽: 칸 셋인 표(머리글 이름 셋)와 칸 둘인 표는 열 이름을 붙이지 않는다.
    row(80, 1, ["방식", "모드", "키"], subsection="세 칸 표"),
    row(80, 2, ["방식 B", "없음", "없음"], subsection="세 칸 표"),
    row(80, 3, ["무게", "10 kg"], subsection="두 칸 표"),
    # 90쪽: 설정 메뉴 표(값 행 대부분이 '[…]' 메뉴 이름)는 열 이름을 붙이지 않는다.
    row(90, 1, ["레벨 1", "레벨 2", "레벨 3", "설명"], subsection="메뉴 표"),
    row(90, 2, ["[설정]", "[일반]", "[절전]", "설명 A"], subsection="메뉴 표"),
    row(90, 3, ["[설정]", "[일반]", "-", "-"], subsection="메뉴 표"),
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}


def line(chunk_id, render, index=None):
    return table_row_line(BY_ID[chunk_id], index or PageIndex(CHUNKS), render)


class DefaultIsUnchanged(unittest.TestCase):
    def test_text_mode_returns_every_original_row_line(self):
        index = PageIndex(CHUNKS)
        for c in CHUNKS:
            if c["chunk_type"] == "table_row":
                self.assertEqual(table_row_line(c, index, DEFAULT_RENDER), c["text"].split("\n")[1])
                self.assertEqual(table_row_text(c, index, DEFAULT_RENDER), c["text"])
        self.assertEqual(RenderOptions(table_cells="text", row_continuation=False), DEFAULT_RENDER)

    def test_render_members_with_index_and_defaults_is_identical(self):
        rows = [c for c in CHUNKS if c["page_pdf"] == 60]
        self.assertEqual(render_members(rows, DEFAULT_RENDER, PageIndex(CHUNKS)), render_members(rows))


class CellsKeepColumnPositions(unittest.TestCase):
    def test_duplicates_and_inner_empty_cells_keep_their_place(self):
        # 지금 글은 같은 값('-')을 한 번만 써서 '복사' 열 값이 '팩스' 열 자리로 당겨진다.
        self.assertEqual(BY_ID["laser_ko:p0060:005"]["text"].split("\n")[1], "낱장 | Legal | 356 mm | - | 예 2")
        self.assertEqual(line("laser_ko:p0060:005", CELLS), "낱장 | Legal | 356 mm | - | 예 2 | -")
        self.assertEqual(line("laser_ko:p0060:004", CELLS), "낱장 | A4 | 210 mm | 예 | 예 | 예")
        self.assertEqual(line("laser_ko:p0060:003", CELLS), "용지 | 크기 | | 팩스 1 | 복사 | 인쇄")
        self.assertEqual(line("laser_ko:p0060:002", CELLS), "용지 | 크기 | | 용도")   # 맨 끝 빈 칸만 뺀다
        self.assertEqual(line("laser_ko:p0062:001", CELLS), "프린터 유형 | | 레이저")

    def test_cells_do_not_label_and_footnotes_stay(self):
        text = table_row_text(BY_ID["laser_ko:p0060:005"], PageIndex(CHUNKS), CELLS)
        self.assertEqual(text, "용지 > 용지 표\n낱장 | Legal | 356 mm | - | 예 2 | -\n주2) 일부 모델만 해당")
        self.assertEqual(line("laser_ko:p0070:001", CELLS), BY_ID["laser_ko:p0070:001"]["text"].split("\n")[1])


class LabeledRows(unittest.TestCase):
    def test_two_row_header_labels_value_cells(self):
        self.assertEqual(line("laser_ko:p0060:005", LABELED),
                         "낱장 | 크기: Legal | 356 mm | 팩스 1: - | 복사: 예 2 | 인쇄: -")
        # 머리글 행은 붙이지 않는다
        for chunk_id in ("laser_ko:p0060:002", "laser_ko:p0060:003"):
            self.assertEqual(line(chunk_id, LABELED), line(chunk_id, CELLS))

    def test_header_carries_to_the_next_page_of_the_same_table(self):
        self.assertEqual(line("laser_ko:p0061:001", LABELED), "카드 | 크기: 사진 | 10 cm | 팩스 1: - | 복사: 예 | 인쇄: 예")

    def test_merged_rows_small_tables_and_menus_are_not_labeled(self):
        index = PageIndex(CHUNKS)
        for chunk_id in ("laser_ko:p0060:006",   # 가운데 빈 칸(합친 칸)
                         "laser_ko:p0080:002", "laser_ko:p0080:003",   # 칸 셋·둘
                         "laser_ko:p0090:002", "laser_ko:p0090:003",   # 설정 메뉴 표
                         "laser_ko:p0062:002"):   # 머리글 없는 사양표
            with self.subTest(chunk_id=chunk_id):
                self.assertIsNone(table_row_labels(BY_ID[chunk_id], index))
                self.assertEqual(line(chunk_id, LABELED, index), line(chunk_id, CELLS, index))
        self.assertEqual(line("laser_ko:p0080:002", LABELED), "방식 B | 없음 | 없음")
        self.assertEqual(line("laser_ko:p0060:006", LABELED), "봉투 | DL | | - | - | 예")

    def test_copied_header_name_is_not_labeled(self):
        chunks = [row(60, 1, ["용지", "크기", "팩스", "복사"]), row(60, 2, ["낱장", "A4", "팩스", "예"])]
        self.assertIsNone(table_row_labels(chunks[1], PageIndex(chunks)))


class RowContinuation(unittest.TestCase):
    def test_continued_row_gets_note_and_dangling_model_group(self):
        index = PageIndex(CHUNKS)
        self.assertEqual(continued_row(BY_ID["laser_ko:p0063:001"], index)["chunk_id"], "laser_ko:p0062:002")
        self.assertIsNone(continued_row(BY_ID["laser_ko:p0063:002"], index))
        self.assertIsNone(continued_row(BY_ID["laser_ko:p0061:001"], index))   # 빈 칸 없이 새 행으로 시작
        self.assertEqual(line("laser_ko:p0063:001", CONT),
                         "(PDF 62쪽 '복사 2' 행에서 이어짐) 소비 전력 | • (DCP-L2640DW) 약 222 W")
        self.assertEqual(line("laser_ko:p0063:001", RenderOptions(table_cells="cells", row_continuation=True)),
                         "(PDF 62쪽 '복사 2' 행에서 이어짐) 소비 전력 | | • (DCP-L2640DW) 약 222 W")
        self.assertEqual(line("laser_ko:p0062:002", CONT),
                         "소비 전력 | 복사 2 | • (HL-L2464DW) 약 111 W • (DCP-L2640DW) (PDF 63쪽으로 이어짐)")
        self.assertEqual(line("laser_ko:p0063:002", CONT), "소비 전력 | 대기 | 약 33 W")

    def test_new_row_with_its_own_name_or_finished_value_is_not_continued(self):
        # 첫 칸에 앞쪽 행과 다른 이름이 있으면 가운데 칸이 비어도 새 행이다(63쪽). 글머리 없이 값 뒤에 모델을 적은 칸
        # ('값 (모델)')은 그 칸에서 끝난 값이므로 다음 쪽 첫 행을 이어진 행으로 보거나 모델 묶음을 옮겨 붙이지 않는다(65쪽).
        chunks = [row(62, 1, ["소비 전력", "복사 2", "약 111 W"], section=SPEC, subsection="일반 사양"),
                  row(63, 1, ["무게", "", "약 10 kg"], section=SPEC, subsection="일반 사양"),
                  row(64, 1, ["소음", "인쇄", "약 50 dB (HL-L2464DW)"], section=SPEC, subsection="일반 사양"),
                  row(65, 1, ["소음", "대기", "약 40 dB"], section=SPEC, subsection="일반 사양")]
        index = PageIndex(chunks)
        both = RenderOptions(table_cells="labeled", row_continuation=True)
        for c in chunks:
            with self.subTest(chunk_id=c["chunk_id"]):
                self.assertIsNone(continued_row(c, index))
                self.assertEqual(table_row_line(c, index, CONT), c["text"].split("\n")[1])
                self.assertEqual(table_row_line(c, index, both), table_row_line(c, index, CELLS))

    def test_named_table_continuation_keeps_the_name_value_form(self):
        self.assertEqual(line("laser_ko:p0071:001", CONT), "(PDF 70쪽 '[오류 A]' 행에서 이어짐) 조치: • (MFC-L2805DW) 조치 글")
        self.assertEqual(line("laser_ko:p0070:001", CONT),
                         "오류 메시지: [오류 A] | 원인: 원인 글 | 조치: • (MFC-L2805DW) (PDF 71쪽으로 이어짐)")


class RenderPageContextKeepsEvidence(unittest.TestCase):
    def setUp(self):
        self.index = PageIndex(CHUNKS)
        final = [{"chunk_id": "laser_ko:p0060:005"}, {"chunk_id": "laser_ko:p0062:002"}]
        self.contexts = build_page_contexts(final, BY_ID, self.index, page_chars=2000, continuation_chars=400)

    def test_only_row_lines_change(self):
        both = RenderOptions(table_cells="labeled", row_continuation=True)
        for context in self.contexts:
            self.assertEqual(render_page_context(context, BY_ID, DEFAULT_RENDER, self.index)["text"], context["text"])
            self.assertEqual(render_page_context(context, BY_ID, both)["text"], context["text"])   # 쪽 색인 없음
            out = render_page_context(context, BY_ID, both, self.index)
            self.assertEqual({k: v for k, v in out.items() if k != "text"},
                             {k: v for k, v in context.items() if k != "text"})
            old, new = context["text"].split("\n"), out["text"].split("\n")
            self.assertEqual(len(old), len(new))
            for a, b in zip(old, new):
                if a.startswith(("[범위 근거", "[적용 모델", "주")):   # 범위 표시·각주 줄은 그대로
                    self.assertEqual(a, b)
        first = render_page_context(self.contexts[0], BY_ID, both, self.index)["text"]
        self.assertIn("낱장 | 크기: Legal | 356 mm | 팩스 1: - | 복사: 예 2 | 인쇄: -\n주2) 일부 모델만 해당", first)

    def test_next_page_part_uses_the_same_rendering(self):
        text = render_page_context(self.contexts[1], BY_ID, CONT, self.index)["text"]
        self.assertIn("(같은 절이 PDF 63쪽으로 이어짐) (PDF 62쪽 '복사 2' 행에서 이어짐) 소비 전력 | "
                      "• (DCP-L2640DW) 약 222 W", text)
        self.assertIn("(PDF 63쪽으로 이어짐)", text)

    def test_prepared_table_fact_gets_the_row_line_only(self):
        fact = {**BY_ID["laser_ko:p0060:005"], "prepared_answer": "초안"}
        self.assertIs(render_page_context(fact, BY_ID, DEFAULT_RENDER, self.index), fact)
        out = render_page_context(fact, BY_ID, CELLS, self.index)
        self.assertEqual(out["text"], table_row_text(fact, self.index, CELLS))
        self.assertEqual({k: v for k, v in out.items() if k != "text"}, {k: v for k, v in fact.items() if k != "text"})
        changed = {**fact, "text": "다른 글"}   # 청크 글이 아닌 근거는 건드리지 않는다
        self.assertIs(render_page_context(changed, BY_ID, CELLS, self.index), changed)


class PipelineUsesTheSwitch(unittest.TestCase):
    def retrieval(self, **switches):
        return {**op.CONFIG["retrieval"], "context_prune_from_rank": 0, "context_match_chars": 0,
                "context_tag_runs": "off", "context_scope_source_names": True,
                "context_table_cells": "text", "context_row_continuation": False,
                "context_footnote_marks": False, "context_footnote_chars": 0, **switches}

    def grounded(self, contexts, **switches):
        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval(**switches)}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                patch.object(op, "_page_index", return_value=PageIndex(CHUNKS)):
            op._generate_grounded("DCP-L2640DW의 Legal 복사는?", contexts, ["DCP-L2640DW"], Trace())
        return generator.generate.call_args.args[1]

    def test_budget_and_prepared_paths(self):
        contexts = build_page_contexts([{"chunk_id": "laser_ko:p0060:005"}], BY_ID, PageIndex(CHUNKS), page_chars=2000)
        self.assertTrue(all(a is b for a, b in zip(self.grounded(contexts), contexts)))
        sent = self.grounded(contexts, context_table_cells="labeled")
        self.assertEqual([c["context_chunk_ids"] for c in sent], [c["context_chunk_ids"] for c in contexts])
        self.assertIn("복사: 예 2", sent[0]["text"])
        fact = [{**BY_ID["laser_ko:p0060:005"], "prepared_answer": "초안"}]
        self.assertEqual(self.grounded(fact)[0]["text"], fact[0]["text"])
        self.assertIn("낱장 | Legal | 356 mm | - | 예 2 | -", self.grounded(fact, context_table_cells="cells")[0]["text"])

    def test_spec_row_first_sends_the_rendered_row_and_cites_the_chunk(self):
        source = BY_ID["laser_ko:p0060:005"]
        for switches, expected in (({}, source["text"]),
                                   ({"context_table_cells": "cells"}, table_row_text(source, PageIndex(CHUNKS), CELLS))):
            with self.subTest(switches=switches):
                checker = Mock()
                checker.generate.return_value = dict(status="answered", answer="예입니다.", used_evidence=[1],
                                                     served_model="m", issues=[])
                trace = Trace(retrieval={})
                with patch.dict(op.CONFIG, {"retrieval": self.retrieval(**switches)}), \
                        patch.dict(op.CONFIG["generation"], {"spec_row_first": True}), \
                        patch.object(op, "_chunks", return_value=(CHUNKS, BY_ID)), \
                        patch.object(op, "_page_index", return_value=PageIndex(CHUNKS)), \
                        patch.object(op, "retrieve", return_value=[{"chunk_id": source["chunk_id"]}]), \
                        patch.object(op, "_contexts", return_value=[source]), \
                        patch.object(op, "_spec_row_match", return_value=(1, "낱장 Legal 복사", "예 2", [], source)), \
                        patch.object(op, "_generator", return_value=checker), \
                        patch.object(op, "_generate_grounded") as grounded:
                    result = op.answer({"question": "DCP-L2640DW로 Legal 용지를 복사할 수 있습니까?"}, trace)
                grounded.assert_not_called()
                sent = checker.generate.call_args.args[1]
                self.assertEqual(sent[0]["text"], expected)
                self.assertEqual(sent[0]["citation_chunk_ids"], [source["chunk_id"]])
                self.assertEqual([c["chunk_id"] for c in result["citations"]], [source["chunk_id"]])
                self.assertEqual(trace.retrieval["answer_route"], "spec_row_first")

    def test_invalid_switch_values_fail_fast(self):
        for key, bad in (("context_table_cells", "label"), ("context_table_cells", False),
                         ("context_row_continuation", "true"), ("context_row_continuation", 1)):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                op._validate_retrieval_config({**op.CONFIG["retrieval"], key: bad})
        for mode in ("text", "cells", "labeled"):
            op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_table_cells": mode,
                                           "context_row_continuation": True})

    def test_render_options_read_the_config(self):
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval()}):
            self.assertEqual(op._render_options(), DEFAULT_RENDER)
        with patch.dict(op.CONFIG, {"retrieval": self.retrieval(context_table_cells="cells",
                                                                context_row_continuation=True)}):
            self.assertEqual(op._render_options(), RenderOptions(table_cells="cells", row_continuation=True))


if __name__ == "__main__":
    unittest.main()
