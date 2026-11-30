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

    def test_preserve_qsg_context(self):
        for document, count, selected, expected in self.CASES:
            with self.subTest(document=document, count=count, selected=selected):
                contexts = [{"document_id": "laser_ko"} for _ in range(count)]
                if count >= 4:
                    contexts[3]["document_id"] = document
                with mock.patch.object(op, "_budget_context_indices_base",
                                       side_effect=lambda *args, s=selected: s.copy()):
                    self.assertEqual(op._budget_context_indices("test question", contexts, []), expected)


if __name__ == "__main__":
    unittest.main()
