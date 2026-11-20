"""모델명 인식 테스트. 실행: python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.models import catalog, detect_models, document_for, documents_for  # noqa: E402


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

    def test_documents(self):
        self.assertEqual(document_for("DCP-T530DW"), "inkjet_ko")
        self.assertEqual(document_for("MFC-L2920DW"), "laser_ko")  # 범위 밖도 문서는 알려줌
        self.assertIsNone(document_for("XYZ"))
        self.assertEqual(documents_for(["MFC-L2805DW", "DCP-T530DW", "HL-L2464DW"]), ["laser_ko", "inkjet_ko"])


if __name__ == "__main__":
    unittest.main()
