import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.brochure_ingest import _notes, _spec_rows


class BrochureModelColumns(unittest.TestCase):
    def test_merged_cells_cover_target_columns_and_drop_excluded_values(self):
        models = ["DCP-T236", "DCP-T730DW", "DCP-T830DW", "MFC-T930DW/MFC-T935DW"]
        header = [(i * 10, 0, (i + 1) * 10, 10) for i in range(5)]
        group = [(0, 10, 50, 20), None, None, None, None]
        row = [(0, 20, 10, 30), (10, 20, 20, 30), (20, 20, 40, 30), None, (40, 20, 50, 30)]
        split = [(0, 30, 10, 40), (10, 30, 50, 40), None, None, None]
        table = SimpleNamespace(
            rows=[SimpleNamespace(cells=cells) for cells in (header, group, row, split)],
            extract=lambda: [
                ["", *models], ["일반", None, None, None, None],
                ["항목 A(i)", "다른 값", "공통 값", None, "-"],
                ["항목 B", "기본값 (MFC-T930DW, MFC-T935DW의 경우 조건 A)", None, None, None],
            ],
        )
        rows, seen = _spec_rows(table, {"DCP-T730DW", "DCP-T830DW", "MFC-T930DW"})
        self.assertIn("DCP-T236", seen)
        self.assertEqual(rows[0]["cells"], {"항목": "항목 A(i)", "DCP-T730DW": "공통 값",
                                           "DCP-T830DW": "공통 값", "MFC-T930DW": "-"})
        self.assertEqual(rows[0]["subsection"], "일반")
        self.assertEqual(rows[0]["footnote_keys"], ["i"])
        self.assertEqual(rows[1]["cells"]["MFC-T930DW"], "기본값 (MFC-T930DW의 경우 조건 A)")

    def test_detached_footnotes_match_column_before_line_baseline(self):
        def line(x, y, label):
            return {"bbox": (x, y - 5, x + 4, y + 2), "spans": [{"text": label, "origin": (x, y)}]}

        page = SimpleNamespace(get_text=lambda *args, **kwargs: {"blocks": [{"lines": [
            line(10, 90, "(i)"), line(110, 90, "(ii)"), line(20, 91, "첫 조건"),
            line(120, 91, "다른 조건"), line(20, 99, "첫 조건의 계속"),
        ]}]})
        self.assertEqual(_notes(page, 80, [0, 100, 200]),
                         {"i": "첫 조건 첫 조건의 계속", "ii": "다른 조건"})
