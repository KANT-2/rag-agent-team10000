import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brag.support_scope import supported_scope_exclusion


class SupportScope(unittest.TestCase):
    def test_case_insensitive_compound_feature_matches_scoped_heading(self):
        context = {"section_title": "Windows용 PC-FAX",
                   "models_source": "section_related_models", "applicable_models": ["기종 A"]}
        self.assertEqual(supported_scope_exclusion("PC-Fax로 팩스를 보낼 수 있나요?", "기종 B", [context]),
                         (1, "Windows용 PC-FAX"))
        self.assertIsNone(supported_scope_exclusion("PC-Fax에서 스캔을 지원합니까?", "기종 B", [context]))

    def test_explicit_same_feature_excludes_a_model(self):
        context = {"section_title": "USB 플래시 드라이브에서 사진 인쇄",
                   "models_source": "section_related_models", "applicable_models": ["기종 A"]}
        question = "USB 메모리의 사진을 바로 인쇄할 수 있나요?"
        self.assertEqual(supported_scope_exclusion(question, "기종 B", [context]),
                         (1, "USB 플래시 드라이브에서 사진 인쇄"))
        self.assertIsNone(supported_scope_exclusion(question, "기종 A", [context]))
        self.assertIsNone(supported_scope_exclusion("USB로 스캔할 수 있나요?", "기종 B", [context]))

    def test_shared_menu_and_conflicting_explicit_scope_do_not_override(self):
        evidence = {"section_title": "기능 표 (공통 설정)", "models_source": "section_related_models",
                    "applicable_models": ["기종 A"], "cells": {"label": "LAN"}}
        question = "유선 LAN 연결을 지원합니까?"
        self.assertIsNone(supported_scope_exclusion(question, "기종 B", [evidence]))
        evidence["section_title"] = "인터페이스 사양"
        self.assertIsNone(supported_scope_exclusion(question, "기종 B", [evidence]))
        evidence["section_title"] = "유선 LAN 인터페이스 사양"
        self.assertEqual(supported_scope_exclusion(question, "기종 B", [evidence]), (1, "LAN"))
        positive = {**evidence, "applicable_models": ["기종 B"]}
        self.assertIsNone(supported_scope_exclusion(question, "기종 B", [evidence, positive]))
