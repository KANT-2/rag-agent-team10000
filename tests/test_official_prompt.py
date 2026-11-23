"""공식 시스템 프롬프트 형식 테스트 (규칙 번호 중복 없음, 유형별 답변 규칙, 내부 경로 p1 불변)."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.generate import SYSTEM_PROMPT, system_prompt  # noqa: E402
from brag.openai_models import OFFICIAL_SYSTEM_PROMPT  # noqa: E402


class OfficialPrompt(unittest.TestCase):
    def test_rule_numbers_are_unique_and_sequential(self):
        numbers = [int(n) for n in re.findall(r"^(\d+)\. ", OFFICIAL_SYSTEM_PROMPT, re.M)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertEqual(numbers[-1], 7)

    def test_type_specific_completeness_rules(self):
        self.assertIn("번호를 붙여", OFFICIAL_SYSTEM_PROMPT)              # 절차는 빠짐없이 번호 목록
        self.assertIn("모델·항목마다 값을 따로", OFFICIAL_SYSTEM_PROMPT)    # 각각·비교 질문
        self.assertIn("지원하는 대상 모델도 함께", OFFICIAL_SYSTEM_PROMPT)  # 미지원 답에는 지원 모델도
        self.assertIn("근거 번호를 빠짐없이", OFFICIAL_SYSTEM_PROMPT)      # 인용 누락 방지
        self.assertIn("조건이 붙은 설정 메뉴", OFFICIAL_SYSTEM_PROMPT)      # 기존 공식 규칙 유지
        self.assertIn("[적용 모델: …]", OFFICIAL_SYSTEM_PROMPT)            # 쪽 단위 근거 규칙 유지
        self.assertNotIn("2~6문장", OFFICIAL_SYSTEM_PROMPT)

    def test_internal_prompts_unchanged(self):
        self.assertIn("2~6문장", SYSTEM_PROMPT)
        self.assertIn("실제로 쓴 근거 번호만", SYSTEM_PROMPT)
        self.assertEqual(system_prompt("p1"), SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
