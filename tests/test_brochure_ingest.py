import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.brochure_ingest import _cover_text, _display_row_label, _notes, _overview, _spec_rows


class BrochureModelColumns(unittest.TestCase):
    def test_cover_keeps_yield_labels_with_their_own_values(self):
        def line(*spans):
            return {"spans": [{"origin": (x, y), "text": text} for x, y, text in spans]}

        page = SimpleNamespace(get_text=lambda *args, **kwargs: {"blocks": [{"lines": [
            line((386, 737, "매수"), (410, 742, "흑백")),
            line((484, 742, "컬러")),
            line((410, 726, "7,500"), (456, 720, "매#")),
            line((484, 726, "5,000"), (529, 720, "매#")),
        ]}]})
        self.assertEqual(_cover_text(page, [
            [[385, 710, 408, 746]],
            [[408, 737, 474, 748], [408, 710, 474, 735]],
            [[476, 737, 548, 749], [476, 710, 548, 735]],
        ]), "매수\n흑백 7,500매#\n컬러 5,000매#")

    def test_display_label_separates_the_footnote_marker(self):
        self.assertEqual(_display_row_label("대용량 토너iii"), "대용량 토너 (각주 iii)")
        self.assertEqual(_display_row_label("잉크(xi)"), "잉크 (각주 xi)")
        self.assertEqual(_display_row_label("인쇄 속도(ESAT)"), "인쇄 속도(ESAT)")

    def test_overview_distinguishes_paper_size_suffix_from_footnote(self):
        page = SimpleNamespace(get_text=lambda *args, **kwargs: {"blocks": [{"lines": [
            {"spans": [{"origin": (10, 20), "size": 8, "text": "A4, A5"},
                       {"origin": (30, 18), "size": 4, "text": "+"}]},
            {"spans": [{"origin": (10, 40), "size": 8, "text": "ADF 스캔"},
                       {"origin": (30, 38), "size": 4, "text": "+"}]},
        ]}]})
        first, second = _overview(page, [[0, 0, 50, 30], [0, 30, 50, 50]], {"DCP-T830DW"})
        self.assertEqual((first[0], first[3]), ("A4, A5+", []))
        self.assertEqual((second[0], second[3]), ("ADF 스캔+", ["+"]))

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
