import unittest
from unittest import mock

from brag import official_pipeline as op


class PreserveQuickSetupGuideContext(unittest.TestCase):
    """4번째 검색 근거가 빠른 설정 가이드인데 근거 고르기에서 빠졌을 때만 다시 넣는다."""

    CASES = [
        ("laser_qsg_ko", 5, [0, 1, 2, 4], [0, 1, 2, 3, 4]),
        ("inkjet_qsg_ko", 5, [0, 1, 2], [0, 1, 2, 3]),
        ("laser_ko", 5, [0, 1, 2, 4], [0, 1, 2, 4]),
        ("laser_bro_ko", 5, [0, 1, 2], [0, 1, 2]),
        ("laser_qsg_ko", 5, [0, 1, 2, 3], [0, 1, 2, 3]),
        ("laser_qsg_ko", 3, [0, 1, 2], [0, 1, 2]),
    ]

    def check_selection(
        self, document="laser_qsg_ko", count=5,
        selected=None, enabled=True, model=None,
        scope=None, source="document_default",
        question=None, body=None, extras=None,
    ):
        selected = [0, 1, 2, 4] if selected is None else selected
        if model is None:
            model = ["DCP-T830DW"] if "inkjet" in document else ["DCP-L2640DW"]
        scope = model if scope is None else scope
        question = question or (model[0] + ' ' + '유선 네트워크 케이블 규격은?')
        body = '유선 네트워크 케이블 카테고리 5' if body is None else body

        contexts = [
            {"document_id": "laser_ko", "text": "existing evidence"}
            for _ in range(count)
        ]
        if count >= 4:
            contexts[3] = {
                "document_id": document,
                "anchor_applicable_models": scope,
                "anchor_models_source": source,
                "text": body,
            }

        with mock.patch.dict(
            op.CONFIG["retrieval"], {"context_qsg_fourth_slot": enabled}
        ), mock.patch.object(
            op, "_budget_context_indices_base",
            return_value=selected.copy()
        ), mock.patch.object(
            op, "_budget_extra_indices",
            side_effect=extras or (lambda *args: [])
        ):
            return op._budget_context_indices(question, contexts, model)

    def test_preserve_qsg_context(self):
        for document, count, selected, expected in self.CASES:
            with self.subTest(document=document, count=count, selected=selected):
                self.assertEqual(
                    self.check_selection(document, count, selected),
                    expected,
                )

    def test_default_off(self):
        self.assertIs(op.CONFIG["retrieval"]["context_qsg_fourth_slot"], False)
        self.assertEqual(self.check_selection(enabled=False), [0, 1, 2, 4])

    def test_invalid_switch(self):
        cfg = dict(op.CONFIG["retrieval"], context_qsg_fourth_slot="true")
        with self.assertRaises(ValueError):
            op._validate_retrieval_config(cfg)

    def test_model_mismatch(self):
        self.assertEqual(
            self.check_selection(scope=["MFC-L2805DW"]),
            [0, 1, 2, 4],
        )

    def test_wrong_document_family(self):
        self.assertEqual(
            self.check_selection(model=["DCP-T830DW"]),
            [0, 1, 2, 4],
        )

    def test_unknown_scope(self):
        self.assertEqual(
            self.check_selection(source="unresolved"),
            [0, 1, 2, 4],
        )

    def test_unrelated_guide(self):
        self.assertEqual(
            self.check_selection(body='전원 버튼을 누르고 잉크를 보충합니다.'),
            [0, 1, 2, 4],
        )

    def test_multiple_models(self):
        self.assertEqual(
            self.check_selection(model=["DCP-L2640DW", "MFC-L2805DW"]),
            [0, 1, 2, 4],
        )

    def test_compound_question_preserves_previous_evidence(self):
        self.assertEqual(
            self.check_selection(
                question='DCP-L2640DW 유선 네트워크 케이블 규격과 포함 여부는?',
                selected=[0, 1, 2, 4, 5],
                count=6,
            ),
            [0, 1, 2, 3, 4, 5],
        )

    def test_message_row_protection(self):
        self.assertEqual(
            self.check_selection(
                question='DCP-L2640DW [오류] 메시지가 뜰 때 네트워크 케이블은?'
            ),
            [0, 1, 2, 4],
        )

    def test_existing_extra_protection(self):
        self.assertEqual(
            self.check_selection(
                extras=lambda q, c, s, m: [6] if 3 not in s else [7],
                count=8,
            ),
            [0, 1, 2, 4],
        )

    def test_already_sent_as_extra(self):
        self.assertEqual(
            self.check_selection(extras=lambda *args: [3]),
            [0, 1, 2, 4],
        )


    def test_unresolved_explicit_item_scope(self):
        body = (
            "• 이더넷 네트워크용 케이블을 사용하십시오. "
            "(DCP-L2640DW / MFC-L2805DW)"
        )
        self.assertEqual(
            self.check_selection(source="unresolved", body=body),
            [0, 1, 2, 3, 4],
        )

    def test_unresolved_item_excludes_model(self):
        body = (
            "• 이더넷 네트워크용 케이블을 사용하십시오. "
            "(MFC-L2805DW)"
        )
        self.assertEqual(
            self.check_selection(source="unresolved", body=body),
            [0, 1, 2, 4],
        )

    def test_unresolved_feature_scope_confirmed(self):
        body = (
            "• 네트워크 케이블 (유선 네트워크 모델만 해당) "
            "카테고리 5 케이블"
        )

        row = {
            "document_id": "laser_ko",
            "chunk_type": "table_row",
            "models_source": "table_cell_models",
            "applicable_models": ["DCP-L2640DW"],
            "text": "LAN | 10Base-T/100Base-TX",
        }

        with mock.patch.object(op, "_main_chunks", return_value=[row]):
            self.assertEqual(
                self.check_selection(source="unresolved", body=body),
                [0, 1, 2, 3, 4],
            )

    def test_unresolved_feature_scope_mismatch(self):
        body = (
            "• 네트워크 케이블 (유선 네트워크 모델만 해당) "
            "카테고리 5 케이블"
        )

        row = {
            "document_id": "laser_ko",
            "chunk_type": "table_row",
            "models_source": "table_cell_models",
            "applicable_models": ["MFC-L2805DW"],
            "text": "LAN | 10Base-T/100Base-TX",
        }

        with mock.patch.object(op, "_main_chunks", return_value=[row]):
            self.assertEqual(
                self.check_selection(source="unresolved", body=body),
                [0, 1, 2, 4],
            )

    def test_unresolved_feature_without_proof(self):
        body = "• 네트워크 케이블 (유선 네트워크 모델만 해당)"

        with mock.patch.object(op, "_main_chunks", return_value=[]):
            self.assertEqual(
                self.check_selection(source="unresolved", body=body),
                [0, 1, 2, 4],
            )

    def test_unresolved_usb_not_wired_network(self):
        body = (
            "• USB 케이블은 제품에 포함됩니다. "
            "(DCP-L2640DW)"
        )
        self.assertEqual(
            self.check_selection(source="unresolved", body=body),
            [0, 1, 2, 4],
        )


if __name__ == "__main__":
    unittest.main()
