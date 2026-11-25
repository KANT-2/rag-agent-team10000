import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brag.support_scope import apply_family_scope_notes


class FamilyScopeNotes(unittest.TestCase):
    """'이 기능은 MFC 모델에서 사용할 수 있습니다.' 소절의 행을 MFC 모델로 좁힌다 (레이저 팩스 사양, 2026-11-25)."""

    TARGETS = {"laser_ko": ["HL-L2464DW", "DCP-L2605DW", "MFC-L2805DW", "MFC-L2885DW"]}
    ALL = TARGETS["laser_ko"]

    def chunk(self, seq, text, sub="팩스 사양", source="document_default", models=None, kind="table_row", page=625):
        return {"chunk_id": f"laser_ko:p{page:04d}:{seq:03d}", "document_id": "laser_ko", "page_pdf": page,
                "section_path": ["부록", "사양"], "subsection": sub, "chunk_type": kind,
                "applicable_models": list(models or self.ALL), "models_source": source,
                "text": f"사양 > {sub}\n{text}"}

    def test_rows_after_family_note_are_narrowed_until_next_subsection(self):
        chunks = [
            self.chunk(1, "모뎀 속도 | 1 bps", sub="일반 사양"),
            self.chunk(2, "이 기능은 MFC 모델에서 사용할 수 있습니다.", kind="text"),
            self.chunk(3, "스캔 너비 | 최대 208 mm"),
            self.chunk(4, "자동 양면 송신 | (MFC-L2885DW) 가능", source="table_cell_models", models=["MFC-L2885DW"]),
            self.chunk(5, "그룹 | 최대 20", page=626),               # 다음 쪽으로 이어져도 같은 소절이면 적용
            self.chunk(6, "복사 너비 | 최대 210 mm", sub="복사 사양", page=626),
        ]
        out = {c["chunk_id"]: c for c in apply_family_scope_notes(chunks, self.TARGETS)}
        self.assertEqual(out["laser_ko:p0625:001"]["applicable_models"], self.ALL)          # 앞 소절은 그대로
        self.assertEqual(out["laser_ko:p0625:003"]["applicable_models"], ["MFC-L2805DW", "MFC-L2885DW"])
        self.assertEqual(out["laser_ko:p0625:003"]["models_source"], "subsection_scope")
        self.assertEqual(out["laser_ko:p0625:004"]["applicable_models"], ["MFC-L2885DW"])
        self.assertEqual(out["laser_ko:p0625:004"]["models_source"], "table_cell_models")
        self.assertEqual(out["laser_ko:p0626:005"]["applicable_models"], ["MFC-L2805DW", "MFC-L2885DW"])
        self.assertEqual(out["laser_ko:p0626:006"]["applicable_models"], self.ALL)          # 다음 소절은 그대로
        self.assertNotIn("scope_patch", out["laser_ko:p0626:006"])

    def test_input_chunks_are_not_modified(self):
        chunks = [self.chunk(1, "이 기능은 MFC 모델에서 사용할 수 있습니다.", kind="text"), self.chunk(2, "해상도 | 203 dpi")]
        apply_family_scope_notes(chunks, self.TARGETS)
        self.assertEqual(chunks[1]["applicable_models"], self.ALL)


if __name__ == "__main__":
    unittest.main()
