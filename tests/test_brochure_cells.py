"""브로슈어 표 행에서 질문 모델 칸만 남기기(configs/brochures.yaml 의 search.asked_model_cells, 2026-11-27) 테스트.

가짜 근거로 context_builder.keep_asked_model_cells 와 official_pipeline._brochure_send_contexts 를 부른다
(조각 파일·API 키·네트워크 불필요).

확인하는 것:
1. 질문 모델이 하나인 질문: 같은 행의 다른 모델 칸('DCP-T830DW: … | MFC-T930DW: …')을 뺀다. 제목·범위 표시 줄·청크 ID 는 그대로.
2. 여러 모델이 같은 값을 쓰는 칸('DCP-T830DW / MFC-T930DW: 128MB')은 질문 모델이 하나라도 있으면 남긴다.
3. 비교 질문(질문 모델 둘)·모델 없는 질문·설명서 근거·질문 모델 칸이 없는 행·모델 칸이 하나뿐인 줄·각주 줄은 바꾸지 않는다.
   바꾼 근거가 없으면 같은 목록을 돌려준다.
4. 모델 이름으로 시작하지 않는 칸은 남긴다. 모델 이름은 대소문자를 가리지 않는다.
5. _brochure_send_contexts: 각주를 붙인 뒤 칸을 거른다. asked_model_cells: false 면 각주만 붙인다.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag import context_builder as cb  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.brochures import BROCHURE_TYPE  # noqa: E402

HEAD = "브로슈어 > 사양표 > 일반"
TAG = "[브로슈어 기재 모델: DCP-T830DW, MFC-T930DW; 다른 모델 미지원 근거 아님]"
DISPLAY = '디스플레이 | DCP-T830DW: 한 줄 LCD(영문 16자) | MFC-T930DW: 1.8" 컬러 LCD(한글)'
MEMORY = "메모리 | DCP-T830DW / MFC-T930DW: 128MB"
FUNCS = "기능 | DCP-T830DW: 인쇄, 스캔, 복사 | MFC-T930DW: 인쇄, 스캔, 복사, 팩스"


def bro(*lines: str, cid: str = "inkjet_bro_ko:p0007:003", **extra) -> dict:
    return {"chunk_id": cid, "document_id": "inkjet_bro_ko", "document_type": BROCHURE_TYPE, "page_pdf": 7,
            "text": "\n".join(lines), **extra}


def manual(*lines: str) -> dict:
    return {"chunk_id": "inkjet_ko:p0100:001", "document_id": "inkjet_ko", "document_type": "user_manual_pdf",
            "page_pdf": 100, "text": "\n".join(lines)}


class Cells(unittest.TestCase):
    def test_single_model_question_drops_other_model_cell(self):
        context = bro(HEAD, TAG, DISPLAY, MEMORY, context_chunk_ids=["inkjet_bro_ko:p0007:003", "inkjet_bro_ko:p0007:002"])
        out = cb.keep_asked_model_cells([context], ["MFC-T930DW"])
        self.assertEqual(out[0]["text"].split("\n"),
                         [HEAD, TAG, '디스플레이 | MFC-T930DW: 1.8" 컬러 LCD(한글)', MEMORY])
        self.assertEqual({k: v for k, v in out[0].items() if k != "text"},
                         {k: v for k, v in context.items() if k != "text"})   # 청크·인용 ID 는 그대로
        self.assertIn("DCP-T830DW: 한 줄 LCD", context["text"])                # 원래 근거는 바꾸지 않는다

    def test_each_single_model_keeps_its_own_cell(self):
        context = bro(HEAD, FUNCS)
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T830DW"])[0]["text"],
                         f"{HEAD}\n기능 | DCP-T830DW: 인쇄, 스캔, 복사")
        self.assertEqual(cb.keep_asked_model_cells([context], ["MFC-T930DW"])[0]["text"],
                         f"{HEAD}\n기능 | MFC-T930DW: 인쇄, 스캔, 복사, 팩스")

    def test_shared_value_cell_is_kept_with_its_group(self):
        row = "용지함 | DCP-T730DW: 150매 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)"
        context = bro(HEAD, row)
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T830DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)")
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T730DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T730DW: 150매")

    def test_unchanged_cases_return_the_same_list(self):
        contexts = [bro(HEAD, TAG, DISPLAY, MEMORY)]
        self.assertIs(cb.keep_asked_model_cells(contexts, ["DCP-T830DW", "MFC-T930DW"]), contexts)   # 비교 질문
        self.assertIs(cb.keep_asked_model_cells(contexts, []), contexts)                             # 모델 없는 질문
        self.assertIs(cb.keep_asked_model_cells(contexts, ["MFC-L2805DW"]), contexts)                # 질문 모델 칸 없음
        manuals = [manual("사양", DISPLAY)]
        self.assertIs(cb.keep_asked_model_cells(manuals, ["MFC-T930DW"]), manuals)                   # 설명서 근거
        one = [bro(HEAD, "참고 | DCP-T830DW: 한 줄 LCD", "(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준.")]
        self.assertIs(cb.keep_asked_model_cells(one, ["MFC-T930DW"]), one)   # 모델 칸 하나뿐인 줄·각주 줄

    def test_plain_cells_are_kept_and_names_ignore_case(self):
        context = bro(HEAD, "용지 크기 | A4 | DCP-T830DW: A4, LTR | MFC-T930DW: A4, LTR, LGL")
        self.assertEqual(cb.keep_asked_model_cells([context], ["dcp-t830dw"])[0]["text"],
                         f"{HEAD}\n용지 크기 | A4 | DCP-T830DW: A4, LTR")

    def test_only_brochure_contexts_change(self):
        contexts = [manual("사양", DISPLAY), bro(HEAD, DISPLAY)]
        out = cb.keep_asked_model_cells(contexts, ["DCP-T830DW"])
        self.assertIs(out[0], contexts[0])
        self.assertEqual(out[1]["text"], f"{HEAD}\n디스플레이 | DCP-T830DW: 한 줄 LCD(영문 16자)")


class SendContexts(unittest.TestCase):
    ROW = bro("브로슈어 > 사양표 > 컬러 인쇄 기능",
              "인쇄 속도(ESAT) (각주 i) | DCP-T830DW: 최대 17.0 ipm | MFC-T930DW: 최대 16.5 ipm",
              cid="inkjet_bro_ko:p0007:005", note_chunk_ids=["inkjet_bro_ko:p0006:037"])
    NOTE = bro("브로슈어 > 각주", "각주 i: ISO/IEC 24734 기준.", cid="inkjet_bro_ko:p0006:037", page_pdf=6)

    def send(self, asked_model_cells: bool, models=("DCP-T830DW",)):
        by_id = {c["chunk_id"]: c for c in (self.ROW, self.NOTE)}
        with patch.object(op, "_chunks", return_value=([], by_id)), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(op, "search_settings", return_value={"asked_model_cells": asked_model_cells}):
            return op._brochure_send_contexts([dict(self.ROW)], list(models))

    def test_notes_then_asked_model_cells(self):
        out = self.send(True)
        self.assertEqual(out[0]["text"].split("\n"), [
            "브로슈어 > 사양표 > 컬러 인쇄 기능",
            "인쇄 속도(ESAT) (각주 i) | DCP-T830DW: 최대 17.0 ipm",
            "(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준."])
        self.assertEqual(out[0]["citation_chunk_ids"], ["inkjet_bro_ko:p0007:005", "inkjet_bro_ko:p0006:037"])

    def test_switch_off_only_attaches_notes(self):
        out = self.send(False)
        self.assertIn("MFC-T930DW: 최대 16.5 ipm", out[0]["text"])
        self.assertTrue(out[0]["text"].endswith("(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준."))

    def test_nothing_to_change_returns_same_list(self):
        items = [manual("사양", "메모리 | 128MB")]
        with patch.object(op, "_chunks", return_value=([], {})), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(op, "search_settings", return_value={"asked_model_cells": True}):
            self.assertIs(op._brochure_send_contexts(items, ["DCP-T830DW"]), items)


if __name__ == "__main__":
    unittest.main()
