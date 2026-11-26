"""근거 대조 검사(grounding check, 1단계 표시만) 테스트. 실제 API를 쓰지 않는다."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.grounding import answer_numbers, check_answer, numbers_in  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


class NumberTests(unittest.TestCase):
    def test_numbers_normalize_commas_and_trailing_zeros(self):
        self.assertEqual(numbers_in("용량 1,200매, 무게 10.50 kg, 온도 20.0°C"), {"1200", "10.5", "20"})

    def test_single_digit_integers_question_numbers_model_names_and_list_markers_are_skipped(self):
        answer = "DCP-T830DW는 다음과 같습니다.\n1. 용지 250장을 넣습니다.\n2. 3번을 누르고 1200 dpi로 설정합니다."
        self.assertEqual(answer_numbers(answer, "DCP-T830DW 해상도는 1200 dpi인가요?"), ["250"])

    def test_decimals_are_checked_even_when_single_digit(self):
        self.assertEqual(answer_numbers("무게는 7.5 kg입니다.", "무게는?"), ["7.5"])


class CheckAnswerTests(unittest.TestCase):
    def test_all_numbers_in_citation_gives_no_flags(self):
        self.assertEqual(check_answer("용량은 150장입니다.", "용량은?", ["급지 용량 | 150장"], ["급지 용량 | 150장"]), [])

    def test_number_only_in_other_read_context_is_flagged_as_not_in_citation(self):
        flags = check_answer("용량은 250장입니다.", "용량은?", ["급지 용량 | 150장"], ["급지 용량 | 150장", "다른 모델 250장"])
        self.assertEqual(flags, ["grounding:number_not_in_citation:250"])

    def test_number_in_no_context_is_flagged_as_not_in_evidence(self):
        flags = check_answer("용량은 999장입니다.", "용량은?", ["급지 용량 | 150장"], ["급지 용량 | 150장"])
        self.assertEqual(flags, ["grounding:number_not_in_evidence:999"])

    def test_flags_are_capped(self):
        answer = " ".join(f"{n}장" for n in range(10, 30))
        self.assertEqual(len(check_answer(answer, "?", ["없음"], ["없음"])), 5)


class PipelineSwitchTests(unittest.TestCase):
    ROW = {
        "chunk_id": "laser_ko:p0623:008", "document_id": "laser_ko", "page_pdf": 623, "chunk_type": "table_row",
        "subsection": "일반 사양", "cells": {"col1": "급지 용량", "col2": "150장"},
        "applicable_models": ["HL-L2464DW"], "text": "급지 용량 | 150장",
    }

    def _answer(self, config_check):
        generator = Mock()
        generator.generate.return_value = {
            "status": "answered", "answer": "HL-L2464DW 급지 용량은 250장입니다.",
            "used_evidence": [1], "served_model": "gpt-6-luna",
        }
        grounding = {} if config_check is None else {"check": config_check}
        with patch.dict(op.CONFIG, {"grounding": grounding}), \
                patch.object(op, "_chunks", return_value=([self.ROW], {self.ROW["chunk_id"]: self.ROW})), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": self.ROW["chunk_id"]}]), \
                patch.object(op, "_contexts", return_value=[self.ROW]), \
                patch.object(op, "_generator", return_value=generator):
            return op.answer({"question": "HL-L2464DW 급지 용량이 얼마인가요?"}, Trace())

    def test_off_and_missing_key_give_identical_responses_without_grounding_flags(self):
        off, missing = self._answer(False), self._answer(None)
        self.assertEqual(off, missing)
        self.assertFalse([i for i in off["meta"]["answer_issues"] if i.startswith("grounding:")])

    def test_on_only_adds_flags_and_keeps_answer_and_citations(self):
        off, on = self._answer(False), self._answer(True)
        self.assertEqual(on["status"], off["status"])
        self.assertEqual(on["answer"], off["answer"])
        self.assertEqual(on["citations"], off["citations"])
        added = [i for i in on["meta"]["answer_issues"] if i not in off["meta"]["answer_issues"]]
        self.assertEqual(added, ["grounding:number_not_in_evidence:250"])
        rest = copy.deepcopy(on)
        rest["meta"]["answer_issues"] = off["meta"]["answer_issues"]
        self.assertEqual(rest, off)

    def test_shipped_config_keeps_the_switch_off(self):
        self.assertIs(op.CONFIG["grounding"]["check"], False)


if __name__ == "__main__":
    unittest.main()
