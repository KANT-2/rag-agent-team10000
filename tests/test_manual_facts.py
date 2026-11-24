import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.manual_facts import find_manual_fact


MODELS = ["HL-L2464DW", "DCP-L2640DW", "MFC-L2805DW"]


def specification(label, value, *, middle="", models=MODELS, source="unresolved", subsection="일반 사양"):
    return {
        "document_id": "laser_ko",
        "chunk_type": "table_row",
        "subsection": subsection,
        "cells": {"col1": label, "col2": middle, "col3": value},
        "models_source": source,
        "applicable_models": models,
    }


class ManualFacts(unittest.TestCase):
    def test_model_swap_selects_a_different_number_from_the_same_row(self):
        row = specification("중량(비품 포함)", "• (HL-L2464DW) 10.1 kg • (DCP-L2640DW) 11.4 kg")
        for model, value in [("HL-L2464DW", "10.1 kg"), ("DCP-L2640DW", "11.4 kg")]:
            with self.subTest(model=model):
                fact = find_manual_fact(f"{model} 본체 무게는 몇 kg인가요?", model, [row])
                self.assertEqual(fact.value, value)
                self.assertIn("비품 포함", fact.answer)
        self.assertIsNone(find_manual_fact("MFC-L2805DW 무게는 얼마인가요?", "MFC-L2805DW", [row]))

    def test_lan_requires_explicit_model_scope_and_same_manual(self):
        row = specification("LAN", "10Base-T/100Base-TX", models=["MFC-L2805DW"],
                            source="table_cell_models", subsection="인터페이스 사양")
        self.assertEqual(find_manual_fact("MFC-L2805DW 유선 LAN을 지원합니까?", "MFC-L2805DW", [row]).value, "지원")
        self.assertEqual(find_manual_fact("HL-L2464DW 랜선으로 공유기에 연결할 수 있나요?", "HL-L2464DW", [row]).value, "미지원")
        self.assertIsNone(find_manual_fact("HL-L2464DW 유선 LAN 지원하나요?", "HL-L2464DW",
                                           [{**row, "models_source": "document_default"}]))
        self.assertIsNone(find_manual_fact("DCP-T830DW 유선 LAN 지원하나요?", "DCP-T830DW", [row]))

    def test_ambiguous_rows_and_non_scalar_requests_keep_the_existing_path(self):
        row = specification("메모리 용량", "128 MB", middle="표준", source="document_default")
        model = "HL-L2464DW"
        self.assertEqual(find_manual_fact(f"{model} 기본 메모리 용량은 얼마인가요?", model, [row]).value, "128 MB")
        different = {**row, "cells": {**row["cells"], "col3": "256 MB"}}
        self.assertIsNone(find_manual_fact(f"{model} 메모리 용량은 얼마인가요?", model, [row, different]))
        for question in ("메모리는 몇 GB인가요?", "메모리는 얼마인가요? 확장할 수 있나요?",
                         "팩스 메모리 전송은 몇 페이지인가요?", "메모리 증설 방법을 알려주세요."):
            with self.subTest(question=question):
                self.assertIsNone(find_manual_fact(f"{model} {question}", model, [row]))
