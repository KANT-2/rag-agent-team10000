import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.support_scope import named_procedure_scope, supported_scope_exclusion


class SupportScopeRegression(unittest.TestCase):
    def test_named_procedure_requires_the_exact_feature_and_explicit_model_scope(self):
        source = {
            "section_title": "Secure Function Lock 3.0 사용",
            "models_source": "section_related_models",
            "applicable_models": ["MFC-L2885DW"],
        }
        question = "MFC-L2805DW에서 Secure Function Lock 3.0 설정 방법을 알려 주세요."
        self.assertEqual(named_procedure_scope(question, "MFC-L2805DW", [source]),
                         (1, "Secure Function Lock 3.0", {"MFC-L2885DW"}))
        self.assertIsNone(named_procedure_scope(question, "MFC-L2805DW",
                          [source, {**source, "applicable_models": ["MFC-L2805DW"]}]))
        self.assertIsNone(named_procedure_scope(question, "MFC-L2805DW",
                          [{**source, "models_source": "unresolved"}]))
        self.assertIsNone(named_procedure_scope(question.replace("3.0", "2.0"), "MFC-L2805DW", [source]))

    def setUp(self):
        self.model = "DCP-T830DW"
        self.contexts = [{
            "section_title": "USB 플래시 드라이브에서 직접 사진 인쇄",
            "models_source": "section_related_models",
            "applicable_models": ["MFC-T930DW", "MFC-T935DW"],
        }]

    def test_usb_cable_printing(self):
        self.assertIsNone(supported_scope_exclusion(
            "컴퓨터와 USB로 연결하여 사진을 인쇄할 수 있습니까?",
            self.model, self.contexts,
        ))

    def test_usb_cable_without_memory(self):
        self.assertIsNone(supported_scope_exclusion(
            "USB 메모리 없이 USB 케이블로 사진 인쇄가 가능한가요?",
            self.model, self.contexts,
        ))

    def test_compound_usb_features(self):
        self.assertIsNone(supported_scope_exclusion(
            "USB 케이블 인쇄와 USB 메모리 직접 사진 인쇄를 모두 지원합니까?",
            self.model, self.contexts,
        ))

    def test_explicit_usb_memory_exclusion_preserved(self):
        self.assertEqual(supported_scope_exclusion(
            "USB 메모리에서 직접 사진 인쇄를 지원합니까?",
            self.model, self.contexts,
        ), (1, self.contexts[0]["section_title"]))

    def test_multiple_operations_not_overridden(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertIsNone(supported_scope_exclusion(
            "FTP로 스캔하고 복사할 수 있나요?",
            "기종 B", [context],
        ))

    def test_single_operation_exclusion_preserved(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertEqual(supported_scope_exclusion(
            "FTP로 스캔할 수 있나요?",
            "기종 B", [context],
        ), (1, "FTP로 스캔"))

    def test_same_operation_with_multiple_protocols_not_overridden(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertIsNone(supported_scope_exclusion(
            "FTP 스캔과 SMB 스캔이 가능한가요?",
            "기종 B", [context],
        ))

    def test_same_operation_with_compact_protocol_list_not_overridden(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertIsNone(supported_scope_exclusion(
            "FTP와 SMB로 스캔할 수 있나요?",
            "기종 B", [context],
        ))

    def test_same_operation_with_colloquial_conjunction_not_overridden(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertIsNone(supported_scope_exclusion(
            "FTP 스캔하고 SMB 스캔이 가능한가요?",
            "기종 B", [context],
        ))

    def test_model_code_is_not_treated_as_another_feature(self):
        context = {
            "section_title": "FTP로 스캔",
            "models_source": "section_related_models",
            "applicable_models": ["MFC-T930DW"],
        }
        self.assertEqual(supported_scope_exclusion(
            "DCP-T830DW에서 FTP로 스캔할 수 있나요?",
            "DCP-T830DW", [context],
        ), (1, "FTP로 스캔"))

    def test_table_connection_type_mismatch(self):
        context = {
            "section_title": "유선 LAN 인터페이스 사양",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
            "cells": {"label": "LAN"},
        }
        self.assertIsNone(supported_scope_exclusion(
            "무선 LAN 연결을 지원합니까?",
            "기종 B", [context],
        ))

    def test_table_connection_type_match_preserved(self):
        context = {
            "section_title": "유선 LAN 인터페이스 사양",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
            "cells": {"label": "LAN"},
        }
        self.assertEqual(supported_scope_exclusion(
            "유선 LAN 연결을 지원합니까?",
            "기종 B", [context],
        ), (1, "LAN"))

    def test_unspecified_table_connection_type_not_overridden(self):
        context = {
            "section_title": "인터페이스 사양",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
            "cells": {"label": "LAN"},
        }
        self.assertIsNone(supported_scope_exclusion(
            "무선 LAN 연결을 지원합니까?",
            "기종 B", [context],
        ))

    def test_fax_direction_is_one_operation(self):
        context = {
            "section_title": "Windows용 PC-FAX 송신",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertEqual(supported_scope_exclusion(
            "PC-FAX로 팩스 송신할 수 있나요?",
            "기종 B", [context],
        ), (1, "Windows용 PC-FAX 송신"))

    def test_multiple_fax_directions_not_overridden(self):
        context = {
            "section_title": "Windows용 PC-FAX 송신",
            "models_source": "section_related_models",
            "applicable_models": ["기종 A"],
        }
        self.assertIsNone(supported_scope_exclusion(
            "PC-FAX로 팩스 송신과 수신을 할 수 있나요?",
            "기종 B", [context],
        ))
