import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.official_pipeline import _is_spec_question, _spec_label_text


class OfficialSpecRetrieval(unittest.TestCase):
    def test_spec_intent_only_for_configured_terms(self):
        self.assertTrue(_is_spec_question("MFC-L2805DW의 소비 전력은 얼마입니까?"))
        self.assertTrue(_is_spec_question("두 모델 중 유선 LAN을 지원하는 모델은 무엇입니까?"))
        self.assertFalse(_is_spec_question("DCP-T830DW에서 봉투를 인쇄하려면 어떻게 합니까?"))

    def test_label_text_drops_long_table_values(self):
        chunk = {
            "section_path": ["부록", "사양"],
            "text": "사양 > 일반 사양\n소비 전력 (평균) | 아주 긴 모델별 값",
        }
        text = _spec_label_text(chunk)
        self.assertIn("부록 사양", text)
        self.assertIn("소비 전력 (평균)", text)
        self.assertNotIn("아주 긴 모델별 값", text)


if __name__ == "__main__":
    unittest.main()
