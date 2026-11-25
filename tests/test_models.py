"""모델명 인식 테스트. 실행: python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.models import (catalog, companion_documents, detect_models, document_for, documents_for,  # noqa: E402
                         official_document_ids, primary_document)


class DetectModels(unittest.TestCase):
    def t(self, text):
        return detect_models(text)["targets"]

    def test_catalog_has_ten_targets(self):
        self.assertEqual(len(catalog()["targets"]), 10)
        self.assertEqual(len(catalog()["out_of_scope"]), 11)

    def test_full_name_variants(self):
        for text in ["DCP-T830DW 잉크 교체", "dcp-t830dw", "DCP T830DW", "DCPT830DW 문의", "DCP_T830DW"]:
            self.assertEqual(self.t(text), ["DCP-T830DW"], text)

    def test_short_name_with_korean_particle(self):
        self.assertEqual(self.t("T830에서 ADF 되나요?"), ["DCP-T830DW"])
        self.assertEqual(self.t("t930dw는 팩스가 되나요"), ["MFC-T930DW"])
        self.assertEqual(self.t("L2805 드럼 교체"), ["MFC-L2805DW"])
        self.assertEqual(self.t("L2464DW로 인쇄"), ["HL-L2464DW"])

    def test_two_models_in_order(self):
        self.assertEqual(self.t("HL-L2464DW와 MFC-L2885DW의 인쇄 속도 비교"), ["HL-L2464DW", "MFC-L2885DW"])

    def test_out_of_scope_is_separated(self):
        r = detect_models("DCP-T735DW 에서도 되나요? DCP-T730DW 는요?")
        self.assertEqual(r["targets"], ["DCP-T730DW"])
        self.assertEqual(r["out_of_scope"], ["DCP-T735DW"])

    def test_suffix_distinguishes_xl(self):
        self.assertEqual(detect_models("MFC-L2880DWXL")["out_of_scope"], ["MFC-L2880DWXL"])
        self.assertEqual(detect_models("MFC-L2880DW")["out_of_scope"], ["MFC-L2880DW"])
        self.assertEqual(detect_models("L2880 문의")["out_of_scope"], ["MFC-L2880DW"])  # 접미사 없으면 기본형

    def test_unknown_full_name(self):
        r = detect_models("MFC-J4540DW 와 DCP-T999DW 는?")
        self.assertEqual(r["targets"], [])
        self.assertIn("DCP-T999DW", r["unknown"])

    def test_explicit_suffix_must_match(self):
        # 접미사를 적었는데 맞는 모델이 없으면 다른 대상 모델로 바꾸지 않는다 (코드 점검 지적 사항)
        r = detect_models("DCP-T830DWXL 무게")
        self.assertEqual(r["targets"], [])
        self.assertEqual(r["unknown"], ["DCP-T830DWXL"])
        self.assertEqual(detect_models("T830DWXL 무게")["targets"], [])
        self.assertEqual(detect_models("MFC-L2885DWN")["targets"], [])
        self.assertEqual(self.t("DCP-T830D 무게"), ["DCP-T830DW"])  # 잘린 접미사는 허용

    def test_other_series_are_unknown(self):
        self.assertEqual(detect_models("MFC-J4540DW 무게")["unknown"], ["MFC-J4540DW"])
        self.assertEqual(detect_models("HL-1210W 무게")["unknown"], ["HL-1210W"])
        self.assertEqual(detect_models("DCP 250매 용지함")["unknown"], [])  # 시리즈 문자·접미사 없는 숫자는 모델명 아님

    def test_spec_units_are_not_model_names(self):
        for text in ["MFC 1200 dpi 해상도는?", "HL 600 DPI 인쇄가 되나요?"]:
            found = detect_models(text)
            self.assertEqual(found["targets"], [], text)
            self.assertEqual(found["out_of_scope"], [], text)
            self.assertEqual(found["unknown"], [], text)

    def test_no_false_positive_on_ink_codes_or_numbers(self):
        self.assertEqual(self.t("BTD100BK 잉크와 TN2560 토너, 2805매 출력"), [])
        self.assertEqual(self.t("모델명 없이 묻는 질문"), [])
        self.assertEqual(self.t(""), [])

    def test_strip_models_for_query_rewrite(self):
        from brag.models import strip_models
        self.assertEqual(strip_models("HL-L2464DW에 유선 LAN 있나요?"), "유선 LAN 있나요?")
        self.assertEqual(strip_models("T830에서 ADF 되나요"), "ADF 되나요")
        self.assertEqual(strip_models("HL-L2464DW와 MFC-L2885DW의 인쇄 속도 비교"), "인쇄 속도 비교")
        self.assertEqual(strip_models("BTD100BK 잉크 가격"), "BTD100BK 잉크 가격")   # 모델명이 아니면 그대로
        self.assertEqual(strip_models("모델명 없는 질문"), "모델명 없는 질문")
        self.assertEqual(strip_models("HL-L2464DW와MFC-L2805DW 비교"), "비교")
        self.assertEqual(strip_models("DCP-T830DW/T835DW 차이"), "차이")

    def test_documents(self):
        self.assertEqual(document_for("DCP-T530DW"), "inkjet_ko")
        self.assertEqual(document_for("MFC-L2920DW"), "laser_ko")  # 범위 밖도 문서는 알려줌
        self.assertIsNone(document_for("XYZ"))
        self.assertEqual(documents_for(["MFC-L2805DW", "DCP-T530DW", "HL-L2464DW"]), ["laser_ko", "inkjet_ko"])


class CompanionDocuments(unittest.TestCase):
    """빠른 설정 가이드(공지 #714)는 같은 제품군 설명서의 보조 문서다."""

    def test_guides_do_not_change_model_catalog(self):
        # 가이드 표지에만 있는 형제 모델(MFC-L2886DW 등)을 범위 밖 목록에 넣지 않는다 → 모델 인식이 그대로다.
        self.assertEqual(document_for("DCP-T830DW"), "inkjet_ko")
        self.assertEqual(document_for("MFC-L2885DW"), "laser_ko")
        self.assertEqual(detect_models("MFC-L2886DW 설치")["unknown"], ["MFC-L2886DW"])

    def test_companions_follow_their_manual(self):
        self.assertEqual(companion_documents(), {"inkjet_ko": ("inkjet_qsg_ko",), "laser_ko": ("laser_qsg_ko",)})
        self.assertEqual(documents_for(["DCP-T830DW"]), ["inkjet_ko"])
        self.assertEqual(documents_for(["DCP-T830DW"], companions=True), ["inkjet_ko", "inkjet_qsg_ko"])
        self.assertEqual(documents_for(["HL-L2464DW", "DCP-T530DW"], companions=True),
                         ["laser_ko", "laser_qsg_ko", "inkjet_ko", "inkjet_qsg_ko"])

    def test_primary_document_maps_a_guide_to_its_manual(self):
        self.assertEqual(primary_document("inkjet_qsg_ko"), "inkjet_ko")
        self.assertEqual(primary_document("laser_qsg_ko"), "laser_ko")
        self.assertEqual(primary_document("laser_ko"), "laser_ko")
        self.assertIsNone(primary_document(None))

    def test_official_document_ids_cover_four_documents(self):
        self.assertEqual(official_document_ids(), {
            "inkjet_ko": "MAN-INKJET-CVT830", "laser_ko": "MAN-LASER-CVL2508",
            "inkjet_qsg_ko": "QSG-INKJET-CVT830", "laser_qsg_ko": "QSG-LASER-CVL2480",
        })


if __name__ == "__main__":
    unittest.main()
