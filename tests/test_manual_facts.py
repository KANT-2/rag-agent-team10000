import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.manual_facts import find_manual_comparison, find_manual_fact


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
    def test_print_resolution_ignores_the_scanner_row(self):
        model = "HL-L2464DW"
        row = specification("Resolution(해상도)", "1200 x 1200 dpi 이하", source="document_default",
                            subsection="프린터 사양")
        scanner = specification("Resolution(해상도)", "600 x 600 dpi", source="document_default",
                                subsection="스캐너 사양")
        question = f"Brother {model}의 인쇄 해상도는 최대 얼마까지 지원해?"
        self.assertIs(find_manual_fact(question, model, [scanner, row]).chunk, row)
        self.assertIsNone(find_manual_fact(question, model, [scanner]))
        self.assertIsNone(find_manual_fact(question + " 스캔은요?", model, [row]))

    def test_sleep_power_preserves_measurement_conditions_and_excludes_deep_sleep(self):
        model = "HL-L2464DW"
        sleep = specification("소비 전력 (평균)", "약 4.1 W", middle="절전 2", source="document_default")
        sleep["text"] = "소비 전력 (평균) | 절전 2 | 약 4.1 W\n주2) 지정된 네트워크 연결에서 측정."
        deep = specification("소비 전력 (평균)", "약 0.6 W", middle="최대 절전 2", source="document_default")
        question = f"{model}가 절전 모드일 때 평균 소비 전력은 얼마야?"
        fact = find_manual_fact(question, model, [deep, sleep])
        self.assertEqual(fact.value, "약 4.1 W")
        self.assertIn("지정된 네트워크 연결", fact.answer)
        self.assertIsNone(find_manual_fact(question, model, [deep]))
        self.assertIsNone(find_manual_fact("현재 절전 모드의 실제 소비 전력은 얼마야?", model, [sleep]))

    def test_memory_comparison_keeps_both_model_labels_even_when_values_match(self):
        models = ["HL-L2464DW", "DCP-L2640DW"]
        row = specification("메모리 용량", "256 MB", middle="표준", source="document_default")
        question = "HL-L2464DW와 DCP-L2640DW를 비교하면 메모리 용량은 각각 얼마야?"
        fact = find_manual_comparison(question, models, [row])
        self.assertEqual(fact.value, "256 MB / 256 MB")
        self.assertTrue(all(model in fact.answer for model in models))

    def test_tray_capacity_requires_the_requested_tray_and_paper_condition(self):
        model = "DCP-T830DW"
        template = {"document_id": "inkjet_ko", "chunk_type": "table_row",
                    "subsection": "인쇄 용지 사양", "applicable_models": [model]}
        base = {**template, "cells": {"col1": "용지 입력", "col2": "용지함",
                                     "col3": "최대 용지용량", "col4": "최대 120매, 80gsm 일반 용지"}}
        multi = {**template, "cells": {"col1": "용지 입력", "col2": f"다용도 용지함 ({model})",
                                      "col3": "최대 용지용량", "col4": "최대 40매, 80gsm 일반 용지"}}
        question = f"{model}에서 기본 용지함에 80 g/m² 일반 용지를 몇 장까지 넣나요?"
        fact = find_manual_fact(question, model, [multi, base])
        self.assertIs(fact.chunk, base)
        self.assertIn("120매", fact.answer)
        self.assertIs(find_manual_fact(question.replace("기본", "다용도"), model, [base, multi]).chunk, multi)
        self.assertIsNone(find_manual_fact(question.replace("80", "120"), model, [base, multi]))
        self.assertIsNone(find_manual_fact(question + " 실제로 몇 장 들어 있나요?", model, [base, multi]))

    def test_multipurpose_tray_keeps_capacity_note_and_cites_its_page(self):
        model = "DCP-T830DW"
        note_text = "주3) 큰 용지는 한 번에 1매만 넣을 수 있습니다."
        row = {"document_id": "inkjet_ko", "chunk_type": "table_row",
               "chunk_id": "inkjet_ko:p0040:001", "page_pdf": 40,
               "section_path": ["사양", "인쇄 용지 사양"], "subsection": "인쇄 용지 사양",
               "applicable_models": [model], "footnotes": [note_text],
               "cells": {"a": "용지 입력", "b": "다용도 용지함",
                         "c": "최대 용지용량 3", "d": "최대 80매, 80gsm 일반 용지"}}
        source = {"document_id": "inkjet_ko", "chunk_type": "text",
                  "chunk_id": "inkjet_ko:p0041:001", "page_pdf": 41,
                  "section_path": row["section_path"], "subsection": row["subsection"],
                  "text": note_text}
        question = f"{model} 다용도 용지함에 최대 몇 매 넣나요?"
        fact = find_manual_fact(question, model, [row, source])
        self.assertIsNotNone(fact)
        self.assertIn("80매", fact.answer)
        self.assertIn("1매", fact.answer)
        self.assertEqual(fact.chunk["citation_chunk_ids"], [row["chunk_id"], source["chunk_id"]])
        self.assertEqual(fact.chunk["context_chunk_ids"], [row["chunk_id"], source["chunk_id"]])
        self.assertIsNone(find_manual_fact(question, model, [row]))

    def test_model_swap_selects_a_different_number_from_the_same_row(self):
        row = specification("중량(비품 포함)", "• (HL-L2464DW) 10.1 kg • (DCP-L2640DW) 11.4 kg")
        for model, value in [("HL-L2464DW", "10.1 kg"), ("DCP-L2640DW", "11.4 kg")]:
            with self.subTest(model=model):
                fact = find_manual_fact(f"{model} 본체 무게는 몇 kg인가요?", model, [row])
                self.assertEqual(fact.value, value)
                self.assertIn("비품 포함", fact.answer)
        self.assertIsNone(find_manual_fact("MFC-L2805DW 무게는 얼마인가요?", "MFC-L2805DW", [row]))

    def test_missing_fax_mode_requires_a_documented_device_category_exclusion(self):
        scope = {"document_id": "inkjet_ko", "section_title": "팩스 수신", "text": "수신 모드 설정",
                 "models_source": "section_related_models", "applicable_models": ["MFC-T930DW"]}
        prohibition = {"document_id": "inkjet_ko", "text": "DCP 모델에는 팩스 기능이 지원되지 않습니다."}
        question = "DCP-T830DW로 팩스를 받을 수 있나요? 수신 모드는 어디서 설정하나요?"
        fact = find_manual_fact(question, "DCP-T830DW", [scope, prohibition])
        self.assertIn("수신 모드도 설정할 수 없습니다", fact.answer)
        self.assertIn("원문 관련 모델: MFC-T930DW", fact.chunk["text"])
        self.assertIsNone(find_manual_fact(question, "DCP-T830DW", [scope]))
        self.assertIsNone(find_manual_fact("MFC-T930DW로 팩스를 받을 수 있나요?", "MFC-T930DW", [scope, prohibition]))

    def test_touchscreen_menu_includes_the_last_documented_selection(self):
        row = {"document_id": "laser_ko", "section_title": "주소록에 송신 호출 번호 저장",
               "models_source": "section_related_models", "applicable_models": ["MFC-L2885DW"],
               "text": "1. 번호를 선택합니다.\n2. [편집] > [주소록에 추가] > [이름]를 누릅니다."}
        question = "MFC-L2885DW의 송신 호출 번호를 터치스크린에서 주소록에 넣을 때 번호를 선택하고 어떤 메뉴를 누르나요?"
        fact = find_manual_fact(question, "MFC-L2885DW", [row])
        self.assertEqual(fact.value, "[편집] > [주소록에 추가] > [이름]")
        self.assertIsNone(find_manual_fact(question, "MFC-L2805DW", [row]))
        self.assertIsNone(find_manual_fact(question + " 그리고 번호를 지울 수 있나요?", "MFC-L2885DW", [row]))

    def test_lan_requires_explicit_model_scope_and_same_manual(self):
        row = specification("LAN", "10Base-T/100Base-TX", models=["MFC-L2805DW"],
                            source="table_cell_models", subsection="인터페이스 사양")
        self.assertEqual(find_manual_fact("MFC-L2805DW 유선 LAN을 지원합니까?", "MFC-L2805DW", [row]).value, "지원")
        self.assertEqual(find_manual_fact("HL-L2464DW 랜선으로 공유기에 연결할 수 있나요?", "HL-L2464DW", [row]).value, "미지원")
        self.assertIsNone(find_manual_fact("HL-L2464DW 유선 LAN 지원하나요?", "HL-L2464DW",
                                           [{**row, "models_source": "document_default"}]))
        self.assertIsNone(find_manual_fact("DCP-T830DW 유선 LAN 지원하나요?", "DCP-T830DW", [row]))

    def test_comparison_requires_one_row_that_supports_both_facts(self):
        models = ["HL-L2464DW", "DCP-L2640DW"]
        row = specification("중량(비품 포함)", "• (HL-L2464DW) 10.1 kg • (DCP-L2640DW) 11.4 kg")
        question = "HL-L2464DW와 DCP-L2640DW 본체 중량은 각각 얼마입니까?"
        fact = find_manual_comparison(question, models, [row])
        self.assertEqual(fact.value, "10.1 kg / 11.4 kg")
        self.assertIsNone(find_manual_comparison(question + " LAN 연결도 되나요?", models, [row]))
        self.assertIsNone(find_manual_comparison(question, [models[0], "DCP-T830DW"], [row]))
        wired = specification("LAN", "10Base-T/100Base-TX", models=["DCP-L2640DW"],
                              source="table_cell_models", subsection="인터페이스 사양")
        question = "HL-L2464DW와 DCP-L2640DW 중 유선 LAN을 지원하는 모델은 무엇입니까?"
        self.assertEqual(find_manual_comparison(question, models, [wired]).value, "미지원 / 지원")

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

    def test_regional_display_comparison_keeps_every_value_for_the_requested_country(self):
        models = ["HL-L2464DW", "MFC-L2805DW"]
        row = specification("액정 디스플레이(LCD)",
                            "• (HL-L2464DW/DCP-L2640DW) (한국의 경우) 10자 x 2줄 / 20자 x 2줄 "
                            "(한국 제외) 16자 x 2줄 • (MFC-L2805DW) TFT 컬러 LCD 1",
                            middle="표준")
        question = "한국 기준으로 HL-L2464DW와 MFC-L2805DW의 LCD 종류를 비교해 주세요."
        fact = find_manual_comparison(question, models, [row])
        self.assertEqual(fact.value, "10자 x 2줄 / 20자 x 2줄 / TFT 컬러 LCD")
        self.assertNotIn("16자", fact.answer)
        self.assertIsNone(find_manual_comparison(question.replace("한국", "일본"), models, [row]))
        ambiguous = specification("액정 디스플레이(LCD)",
                                  "• (HL-L2464DW) (한국 제외) 16자 x 2줄 • (MFC-L2805DW) TFT 컬러 LCD",
                                  middle="표준")
        self.assertIsNone(find_manual_comparison(question, models, [ambiguous]))
