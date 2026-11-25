"""빠른 설정 가이드(전단지형 PDF) 조각 만들기 테스트. 실행: python -m unittest tests.test_guide_chunks -v

Brother 원문을 쓰지 않는다. PyMuPDF 로 가짜 가이드 한 쪽을 그려서(글자 + 그림 기호) 실제 읽기 경로를 통과시킨다.
1부 guide_symbols: 그림으로 인쇄된 버튼 화살표·단계 번호 상자·아이콘·흐름 화살표 찾기
2부 ingest: 기호를 문장 제자리에 넣기, 끊긴 줄 잇기, 흐름도 읽는 순서, "참고" 표시
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag import guide_symbols as gs  # noqa: E402
from brag.guide_symbols import Symbol, page_symbols  # noqa: E402
from brag.ingest import (Box, _column_regions, _flow_order, _merge_rows, build_guide_chunks,  # noqa: E402
                         guide_lines)

DARK = (0.14, 0.12, 0.13)
BLUE = (0.0, 0.29, 0.61)
LIGHT_BLUE = (0.27, 0.43, 0.69)
GRAY = (0.35, 0.34, 0.34)
WHITE = (1.0, 1.0, 1.0)
SEVEN = [(0, 0), (1, 0), (1, 0.12), (0.62, 0.5), (0.45, 1), (0.2, 1), (0.42, 0.5), (0.78, 0.13), (0, 0.13)]
TARGETS = ["DCP-T530DW", "DCP-T730DW", "DCP-T830DW"]


class Sketch:
    """가짜 가이드 쪽을 그리는 도우미. 글자는 한글 내장 글꼴, 기호는 채운 도형."""

    def __init__(self, width=600, height=800):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=width, height=height)

    def text(self, x, y, s, size=9.0, font="korea", color=None):
        """(x, y) 에 글자를 쓰고 그 줄의 오른쪽 끝 x 를 돌려준다. color 를 주면 그 색(색 띠 위 흰 글자 등)으로 쓴다."""
        self.page.insert_text((x, y), s, fontname=font, fontsize=size, **({"color": color} if color else {}))
        ends = [line["bbox"][2] for block in self.page.get_text("dict")["blocks"] for line in block.get("lines", [])
                if abs(line["bbox"][3] - (y + 0.2 * size)) < 0.6 * size]
        return max(ends)       # 같은 높이에서는 늘 왼쪽부터 쓰므로 가장 오른쪽 끝이 방금 쓴 글의 끝

    def polygon(self, points, fill):
        shape = self.page.new_shape()
        shape.draw_polyline(list(points) + [points[0]])
        shape.finish(fill=fill, color=None, closePath=True)
        shape.commit()

    def triangle(self, x, y, direction, w=4.5, h=6.2, fill=DARK):
        points = {"down": [(x, y), (x + w, y), (x + w / 2, y + h)],
                  "up": [(x, y + h), (x + w, y + h), (x + w / 2, y)],
                  "right": [(x, y), (x, y + h), (x + w, y + h / 2)],
                  "left": [(x + w, y), (x + w, y + h), (x, y + h / 2)]}[direction]
        self.polygon(points, fill)
        return x + w

    def arrow(self, x, baseline, direction):
        """글줄(9pt, 기준선 baseline) 높이에 맞춘 버튼 화살표."""
        return self.triangle(x, baseline - 6.7, direction)

    def rect(self, x, y, w, h, fill):
        shape = self.page.new_shape()
        shape.draw_rect(pymupdf.Rect(x, y, x + w, y + h))
        shape.finish(fill=fill, color=None)
        shape.commit()

    def badge(self, x, baseline, side=12.7):
        """색 네모 안의 흰 숫자 7 (단계 번호 상자)."""
        y = baseline - 3.6 - side / 2
        self.rect(x, y, side, side, BLUE)
        gx, gy, w, h = x + 4.0, y + 2.8, 4.6, 7.0
        self.polygon([(gx + a * w, gy + b * h) for a, b in SEVEN], WHITE)
        return x + side

    def icon(self, x, baseline, side=10.0):
        """회색 네모 + 흰 작은 그림 (무슨 그림인지 알 수 없는 버튼)."""
        y = baseline - 3.6 - side / 2
        self.rect(x, y, side, side, GRAY)
        self.triangle(x + 2.5, y + 2, "up", w=5, h=5, fill=WHITE)
        return x + side

    def connector(self, x, y):
        return self.triangle(x, y, "right", w=9.5, h=14.5, fill=LIGHT_BLUE)

    def step(self, number, y, title):
        self.text(20, y, str(number), 24, "helv")
        self.text(50, y - 2, title, 14)

    def save(self, folder):
        path = Path(folder) / "guide.pdf"
        self.doc.save(path)
        return path


def digit_grid(digit, font):
    doc = pymupdf.open()
    page = doc.new_page(width=60, height=60)
    page.insert_text((10, 45), digit, fontname=font, fontsize=30)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(4, 4), colorspace=pymupdf.csGRAY, alpha=False)
    return gs._grid(pix, light=False)


class GuideSymbols(unittest.TestCase):
    def test_button_arrows_are_read_with_their_direction(self):
        sketch = Sketch()
        for i, direction in enumerate(["up", "down", "left", "right"]):
            sketch.triangle(50 + 40 * i, 100, direction)
        found = [(s.kind, s.text) for s in page_symbols(sketch.page)]
        self.assertEqual(found, [("arrow", "▲"), ("arrow", "▼"), ("arrow", "◀"), ("arrow", "▶")])

    def test_shapes_that_are_not_triangles_are_ignored(self):
        sketch = Sketch()
        sketch.rect(50, 100, 4.5, 6.2, DARK)                                             # 네모
        sketch.polygon([(90, 100), (96, 100), (96, 103), (93, 103), (93, 106), (90, 106)], DARK)   # ㄱ자
        sketch.triangle(130, 100, "down", w=30, h=30)                                    # 너무 큰 삼각형
        self.assertEqual(page_symbols(sketch.page), [])

    def test_colored_right_triangle_is_a_flow_connector(self):
        sketch = Sketch()
        sketch.connector(100, 200)
        sketch.triangle(200, 200, "down", w=14.5, h=9.5, fill=LIGHT_BLUE)    # 아래 방향은 흐름 화살표가 아니다
        found = page_symbols(sketch.page)
        self.assertEqual([(s.kind, s.text) for s in found], [("connector", "→")])
        self.assertAlmostEqual(found[0].x0, 100, places=1)

    def test_step_badge_digit_is_read_from_its_shape(self):
        sketch = Sketch()
        sketch.badge(100, 200)
        found = page_symbols(sketch.page)
        self.assertEqual([(s.kind, s.text) for s in found], [("step", "7")])

    def test_badge_with_an_unreadable_shape_is_not_a_step(self):
        sketch = Sketch()
        sketch.rect(100, 190, 12.7, 12.7, BLUE)
        sketch.rect(104, 193, 4.6, 7.0, WHITE)                      # 숫자가 아닌 흰 네모
        self.assertNotIn("step", [s.kind for s in page_symbols(sketch.page)])

    def test_two_digit_badge_reads_left_to_right(self):
        sketch = Sketch()
        sketch.rect(100, 190, 16.0, 16.0, BLUE)
        sketch.rect(102, 194, 4.0, 7.0, WHITE)
        sketch.rect(108, 194, 4.0, 7.0, WHITE)
        with patch.object(gs, "read_digit", side_effect=lambda page, rect: "1" if rect.x0 < 105 else "2"):
            found = page_symbols(sketch.page)
        self.assertEqual([(s.kind, s.text) for s in found], [("step", "12")])

    def test_digit_reader_is_right_or_silent(self):
        """닮은 글꼴은 맞게 읽고, 모양이 다른 글꼴은 틀린 숫자를 내느니 읽지 않는다."""
        for digit in "0123456789":
            self.assertEqual(gs.classify_digit(digit_grid(digit, "helv")), digit)
            for font in ("hebo", "tiro", "cour"):
                self.assertIn(gs.classify_digit(digit_grid(digit, font)), (digit, None), f"{font} {digit}")
        self.assertIsNone(gs.classify_digit(None))

    def test_small_drawing_cluster_is_an_icon_even_with_a_triangle_in_it(self):
        sketch = Sketch()
        sketch.triangle(100, 100, "up", w=5.3, h=5.0)               # 무선 표시의 윗부분처럼 삼각형이 섞인 그림
        sketch.rect(99, 105.5, 7, 4, GRAY)
        found = page_symbols(sketch.page)
        self.assertEqual([(s.kind, s.text) for s in found], [("icon", "(아이콘)")])


def icon_shape(sketch):
    """page_symbols 가 아이콘으로 본 첫 그림의 모양을 KNOWN_ICONS 에 적는 형식(16진수 16줄)으로."""
    seen = []
    with patch.object(gs, "read_icon", side_effect=lambda page, rect, known=None: seen.append(gs.icon_grid(page, rect))):
        page_symbols(sketch.page)
    return tuple(f"{row:04x}" for row in seen[0])


class KnownIcons(unittest.TestCase):
    """글줄 안 버튼 그림 가운데 모양을 적어 둔 것만 이름으로 읽는다."""

    def test_known_shape_is_read_and_other_shapes_stay_unnamed(self):
        sketch = Sketch()
        sketch.icon(100, 100)                                       # 회색 네모 + 흰 삼각형
        known = (("집(아이콘)", icon_shape(sketch)),)
        with patch.object(gs, "KNOWN_ICONS", known):
            self.assertEqual([(s.kind, s.text) for s in page_symbols(sketch.page)], [("icon", "집(아이콘)")])
            other = Sketch()
            other.triangle(100, 100, "up", w=5.3, h=5.0)            # 전혀 다른 그림
            other.rect(99, 105.5, 7, 4, GRAY)
            self.assertEqual([(s.kind, s.text) for s in page_symbols(other.page)], [("icon", "(아이콘)")])

    def test_two_different_names_with_the_same_shape_are_not_guessed(self):
        sketch = Sketch()
        sketch.icon(100, 100)
        shape = icon_shape(sketch)
        with patch.object(gs, "KNOWN_ICONS", (("가(아이콘)", shape), ("나(아이콘)", shape))):
            self.assertEqual([s.text for s in page_symbols(sketch.page)], ["(아이콘)"])
        with patch.object(gs, "KNOWN_ICONS", (("가(아이콘)", shape), ("가(아이콘)", shape))):
            self.assertEqual([s.text for s in page_symbols(sketch.page)], ["가(아이콘)"])

    def test_without_known_shapes_nothing_is_named(self):
        sketch = Sketch()
        sketch.icon(100, 100)
        with patch.object(gs, "KNOWN_ICONS", ()):
            self.assertEqual([s.text for s in page_symbols(sketch.page)], ["(아이콘)"])

    def test_listed_shapes_are_well_formed_and_far_apart(self):
        shapes = []
        for text, rows in gs.KNOWN_ICONS:
            self.assertTrue(text.strip())
            self.assertEqual(len(rows), gs.ICON_GRID)
            self.assertTrue(all(len(row) == 4 for row in rows), text)
            shapes.append(tuple(int(row, 16) for row in rows))
        for i, a in enumerate(shapes):
            self.assertEqual(gs.icon_score(a, a), 1.0)
            for b in shapes[i + 1:]:
                self.assertLess(gs.icon_score(a, b), gs.ICON_MIN_SCORE - gs.ICON_MIN_MARGIN)
        self.assertEqual(gs.icon_score((0,) * gs.ICON_GRID, (0,) * gs.ICON_GRID), 0.0)

    def test_known_icon_name_goes_into_the_sentence(self):
        sketch = Sketch()
        end = sketch.icon(20, 100)
        sketch.text(end, 100, "를 누릅니다.")
        end = sketch.icon(20, 130)
        sketch.text(end, 130, " > [찾기]를 누릅니다.")
        with patch.object(gs, "KNOWN_ICONS", (("홈(아이콘)", icon_shape(sketch)),)):
            self.assertEqual(lines_of(sketch), ["홈(아이콘)를 누릅니다.", "홈(아이콘) > [찾기]를 누릅니다."])


def lines_of(sketch):
    """기호를 넣은 글줄. 같은 높이의 조각은 이어서 본다(PDF 가 한 줄로 주든 두 조각으로 주든 결과가 같아야 한다)."""
    rows = _merge_rows(guide_lines(sketch.page, 1, page_symbols(sketch.page)))
    return [b.text for b in sorted(rows, key=lambda b: (b.y0, b.x0))]


class SymbolsInSentences(unittest.TestCase):
    def test_arrow_between_two_fragments_joins_them(self):
        sketch = Sketch()
        end = sketch.text(20, 100, "1. 화면이 켜지면")
        end = sketch.arrow(end + 2, 100, "down")
        sketch.text(end + 0.3, 100, "을 누릅니다.")
        self.assertEqual(lines_of(sketch), ["1. 화면이 켜지면 ▼을 누릅니다."])

    def test_arrow_in_a_gap_inside_one_line_is_placed_by_position(self):
        sketch = Sketch()
        sketch.text(20, 100, "값을 바꾸려면          를 누릅니다.")        # 한 줄 안의 빈자리
        chars = [ch for block in sketch.page.get_text("rawdict")["blocks"] for line in block["lines"]
                 for span in line["spans"] for ch in span["chars"]]
        gap = [ch for ch in chars if ch["c"] == " "][2]
        sketch.arrow(gap["bbox"][0], 100, "right")
        self.assertEqual(lines_of(sketch), ["값을 바꾸려면 ▶ 를 누릅니다."])

    def test_step_badge_reads_as_step_and_fixes_the_particle(self):
        sketch = Sketch()
        end = sketch.text(20, 100, "문제가 계속되면")
        end = sketch.badge(end + 0.5, 100)
        sketch.text(end, 100, "로 이동합니다.")
        end = sketch.badge(20, 130)
        sketch.text(end, 130, "을 반복합니다.")
        end = sketch.badge(20, 160)
        sketch.text(end, 160, "단계로 이동합니다.")
        self.assertEqual(lines_of(sketch), ["문제가 계속되면 7단계로 이동합니다.", "7단계를 반복합니다.",
                                            "7단계로 이동합니다."])

    def test_icon_is_marked_only_where_a_noun_is_missing(self):
        sketch = Sketch()
        end = sketch.icon(20, 100)
        sketch.text(end, 100, "를 누릅니다.")
        end = sketch.icon(20, 130)
        sketch.text(end, 130, "[설정] 메뉴를 엽니다.")                # 이름이 바로 뒤에 있으면 표시하지 않는다
        end = sketch.icon(20, 160)
        sketch.text(end, 160, " > [찾기]를 누릅니다.")
        self.assertEqual(lines_of(sketch), ["(아이콘)를 누릅니다.", "[설정] 메뉴를 엽니다.",
                                            "(아이콘) > [찾기]를 누릅니다."])

    def test_drawing_over_text_is_not_a_symbol(self):
        sketch = Sketch()
        sketch.text(20, 100, "가나다라마바사")
        sketch.triangle(40, 93.3, "down")                           # 글자 위에 겹친 삼각형(그림의 일부)
        self.assertEqual(lines_of(sketch), ["가나다라마바사"])

    def test_symbol_far_from_any_line_is_dropped(self):
        sketch = Sketch()
        sketch.text(20, 100, "를 누릅니다.")
        sketch.arrow(300, 100, "up")
        sketch.arrow(20, 300, "up")
        self.assertEqual(lines_of(sketch), ["를 누릅니다."])


def box(text, x0, y0, x1, y1=None, size=9.0, **kw):
    return Box(1, x0, y0, x1, y0 + 11 if y1 is None else y1, size, text, **kw)


class RowsAndRegions(unittest.TestCase):
    def test_fragment_touching_or_slightly_overlapping_is_joined(self):
        merged = _merge_rows([box("그래도 안 되면", 20, 100, 90.1), box("7단계로 이동합니다.", 90.0, 100, 170)])
        self.assertEqual([b.text for b in merged], ["그래도 안 되면 7단계로 이동합니다."])

    def test_route_arrow_joins_a_distant_model_list(self):
        merged = _merge_rows([box("DCP-T830DW / DCP-T835DW", 20, 100, 130), box("→", 190, 100, 198),
                              box("2-B", 202, 100, 215)])
        self.assertEqual([b.text for b in merged], ["DCP-T830DW / DCP-T835DW → 2-B"])

    def test_distant_fragment_without_arrow_stays_separate(self):
        merged = _merge_rows([box("왼쪽 글", 20, 100, 60), box("오른쪽 글", 120, 100, 170)])
        self.assertEqual(len(merged), 2)

    def test_last_short_line_of_a_spanning_paragraph_stays_with_it(self):
        bar = box("가운데를 넘는 긴 안내 문장은 두 단에 걸쳐 있고 여기서 줄이", 30, 100, 480, soft_end=True)
        tail = box("바뀝니다.", 30, 112, 70)
        left = box("왼쪽 단 본문.", 30, 160, 120)
        regions = _column_regions([bar, tail, left], mid=258, origins=(30.0, 280.0))
        texts = [[b.text for b in items] for items, _ in regions]
        self.assertEqual(texts, [["가운데를 넘는 긴 안내 문장은 두 단에 걸쳐 있고 여기서 줄이 바뀝니다."], ["왼쪽 단 본문."]])

    def test_finished_spanning_sentence_does_not_swallow_the_next_line(self):
        bar = box("가운데를 넘는 긴 안내 문장은 두 단에 걸쳐 있고 여기서 끝납니다.", 30, 100, 480)
        left = box("왼쪽 단 본문.", 30, 112, 120)
        regions = _column_regions([bar, left], mid=258, origins=(30.0, 280.0))
        self.assertEqual(len(regions), 2)


def connector(x, y):
    return Symbol(x, y, x + 9.5, y + 14.5, "connector", "→")


class FlowOrder(unittest.TestCase):
    def test_without_connectors_rows_come_first(self):
        boxes = [box("왼쪽 위", 20, 100, 80), box("오른쪽 위", 200, 100, 260), box("왼쪽 아래", 20, 160, 80)]
        self.assertEqual([b.text for b in _flow_order(boxes, [])], ["왼쪽 위", "오른쪽 위", "왼쪽 아래"])

    def test_single_row_reads_each_column_to_its_bottom(self):
        boxes = [box("한 줄 안내가 화살표 자리를 가로지릅니다. 길게 이어집니다.", 20, 60, 330),
                 box("1칸 본문", 20, 100, 100), box("2칸 본문", 150, 100, 230), box("3칸 본문", 280, 100, 360),
                 box("1칸 아래 참고", 20, 170, 110), box("3칸 아래 참고", 280, 160, 370)]
        order = _flow_order(boxes, [connector(125, 98), connector(255, 98)])
        self.assertEqual([b.text for b in order], ["한 줄 안내가 화살표 자리를 가로지릅니다. 길게 이어집니다.",
                                                    "1칸 본문", "1칸 아래 참고", "2칸 본문", "3칸 본문", "3칸 아래 참고"])

    def test_two_connector_rows_make_one_paragraph_per_row(self):
        boxes = [box("확인할 것", 20, 60, 200, bold=True, size=12.0),
                 box("무선", 20, 100, 60), box("공유기를 다시 켭니다.", 150, 100, 240),
                 box("제품을 다시 켭니다.", 280, 122, 370), box("그래도 안 되면 7단계로 이동합니다.", 410, 100, 560),
                 box("유선", 20, 138, 60), box("USB", 20, 156, 60), box("케이블을 뺍니다.", 150, 148, 240),
                 box("그래도 안 되면 지원 사이트를 봅니다.", 410, 148, 560)]
        conns = [connector(x, y) for y in (98, 146) for x in (125, 255, 385)]
        order = _flow_order(boxes, conns)
        self.assertEqual([b.text for b in order], [
            "확인할 것",
            "무선 → 공유기를 다시 켭니다. → 제품을 다시 켭니다. → 그래도 안 되면 7단계로 이동합니다.",
            "유선 / USB → 케이블을 뺍니다. → 제품을 다시 켭니다. → 그래도 안 되면 지원 사이트를 봅니다."])

    def test_second_flow_below_a_crossing_line_is_ordered_on_its_own(self):
        boxes = [box("가", 20, 100, 60), box("나", 150, 100, 190),
                 box("두 번째 흐름의 제목이 첫 화살표 자리를 가로지릅니다.", 20, 200, 300),
                 box("다", 20, 240, 60), box("라", 240, 240, 280), box("다 아래", 20, 300, 80)]
        order = _flow_order(boxes, [connector(100, 98), connector(200, 238)])
        self.assertEqual([b.text for b in order], ["가", "나", "두 번째 흐름의 제목이 첫 화살표 자리를 가로지릅니다.",
                                                    "다", "다 아래", "라"])


class GuideChunksEndToEnd(unittest.TestCase):
    """가짜 가이드 한 쪽(bands 배치)을 조각으로 만든다."""

    @classmethod
    def setUpClass(cls):
        sketch = Sketch()
        sketch.step(1, 60, "전원 켜기")
        end = sketch.text(20, 100, "1. 화면이 켜지면")
        end = sketch.arrow(end + 2, 100, "down")
        sketch.text(end + 0.3, 100, "을 누릅니다.")
        end = sketch.text(20, 120, "2.")
        end = sketch.arrow(end + 4, 120, "up")
        end = sketch.text(end + 0.3, 120, " 또는")
        end = sketch.arrow(end + 2, 120, "down")
        sketch.text(end + 0.3, 120, "을 눌러 값을 고릅니다.")
        end = sketch.icon(20, 150)
        sketch.text(end, 150, "를 누릅니다.")
        sketch.text(20, 180, "참고")
        sketch.text(20, 200, "DCP-T530DW/DCP-T730DW", font="helv")
        sketch.text(20, 215, "옆면 포트를 찾으십시오.")
        sketch.text(20, 240, "DCP-T830DW", font="helv")
        sketch.text(20, 255, "안쪽 포트를 찾으십시오.")

        sketch.step(2, 330, "연결 확인")
        sketch.text(20, 360, "아래 순서대로 확인하십시오. 연결 방법에 따라 줄이 다릅니다.")
        for y in (392, 440):
            for x in (125, 255, 385):
                sketch.connector(x, y)
        sketch.text(30, 402, "무선 연결")
        sketch.text(150, 402, "공유기를 다시 켭니다.")
        sketch.text(280, 426, "제품을 다시 켭니다.")
        end = sketch.text(410, 402, "그래도 안 되면")
        end = sketch.badge(end + 0.5, 402)
        sketch.text(end, 402, "로 이동합니다.")
        sketch.text(30, 450, "유선 연결")
        sketch.text(150, 450, "케이블을 뺍니다.")
        sketch.text(410, 450, "지원 사이트를 봅니다.")

        sketch.step(3, 540, "이름 입력")
        sketch.text(20, 570, "아래 순서로 진행합니다. 화살표를 따라 오른쪽으로 읽으십시오.")
        for x in (215, 400):
            sketch.connector(x, 602)
        sketch.text(30, 612, "이름을 적어 둡니다.")
        sketch.text(240, 612, "메뉴에서 찾기를 누릅니다.")
        sketch.text(425, 612, "암호를 입력합니다.")
        sketch.text(30, 690, "이름을 모르면 관리자에게 묻습니다.")     # 1칸 아래, 가로 빈 띠를 사이에 둔 참고 글
        cls.tmp = tempfile.TemporaryDirectory()
        sketch.save(cls.tmp.name)
        doc = {"document_id": "test_qsg", "document_type": "quick_setup_guide_pdf", "title": "가짜 가이드",
               "source_url": None, "local_path": "guide.pdf", "target_models": TARGETS, "layout": "bands"}
        cls.chunks, cls.stats = build_guide_chunks(doc, None, 500, "qsg-test", Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def bodies(self, step, models=None):
        return [c["text"].split("\n", 1)[1] for c in self.chunks
                if c["step"] == step and "\n" in c["text"] and (models is None or c["applicable_models"] == models)]

    def test_steps_and_chunk_ids(self):
        self.assertEqual(self.stats["steps"], 3)
        self.assertEqual([c["chunk_id"] for c in self.chunks][:2], ["test_qsg:p0001:001", "test_qsg:p0001:002"])
        self.assertEqual({c["section_title"] for c in self.chunks}, {"1. 전원 켜기", "2. 연결 확인", "3. 이름 입력"})

    def test_button_symbols_are_in_the_sentences(self):
        body = self.bodies(1)[0]
        self.assertIn("1. 화면이 켜지면 ▼을 누릅니다.", body)
        self.assertIn("2. ▲ 또는 ▼을 눌러 값을 고릅니다.", body)
        self.assertIn("(아이콘)를 누릅니다.", body)

    def test_note_label_goes_to_each_model_group(self):
        self.assertNotIn("참고", self.bodies(1)[0])
        self.assertEqual(self.bodies(1, ["DCP-T530DW", "DCP-T730DW"]), ["참고: 옆면 포트를 찾으십시오."])
        self.assertEqual(self.bodies(1, ["DCP-T830DW"]), ["참고: 안쪽 포트를 찾으십시오."])

    def test_flow_chart_rows_read_left_to_right(self):
        self.assertEqual(self.bodies(2)[0].split("\n"), [
            "아래 순서대로 확인하십시오. 연결 방법에 따라 줄이 다릅니다.",
            "무선 연결 → 공유기를 다시 켭니다. → 제품을 다시 켭니다. → 그래도 안 되면 7단계로 이동합니다.",
            "유선 연결 → 케이블을 뺍니다. → 제품을 다시 켭니다. → 지원 사이트를 봅니다."])

    def test_note_under_a_column_stays_with_that_column(self):
        self.assertEqual(self.bodies(3)[0].split("\n"), [
            "아래 순서로 진행합니다. 화살표를 따라 오른쪽으로 읽으십시오.",
            "이름을 적어 둡니다.", "이름을 모르면 관리자에게 묻습니다.", "메뉴에서 찾기를 누릅니다.", "암호를 입력합니다."])


class ClosingBand(unittest.TestCase):
    """쪽 맨 아래 색 띠의 맺음 안내(흰 글자 문장)는 버리지 않고, 단계 본문과 따로 "안내" 조각으로 낸다."""

    def build(self, layout, band_y):
        sketch = Sketch()
        sketch.step(1, 60, "전원 켜기")
        sketch.text(20, 100, "전원 버튼을 누릅니다.")
        sketch.rect(20, 300, 300, 16, BLUE)
        sketch.text(24, 311, "가운데 띠의 흰 글자도 이 단계의 본문입니다.", color=WHITE)     # 쪽 가운데: 맺음 안내가 아니다
        sketch.rect(0, band_y - 11, 600, 16, BLUE)
        sketch.text(20, band_y, "자세한 내용은 온라인 설명서를 참조하십시오.", color=WHITE)
        sketch.text(430, band_y, "© 2099 Test Ltd. All rights reserved.", font="helv", color=WHITE)
        sketch.text(20, 792, "아래 여백의 검은 글자는 본문이 아닙니다.")
        sketch.text(300, 792, "3", font="helv")
        with tempfile.TemporaryDirectory() as tmp:
            sketch.save(tmp)
            doc = {"document_id": "test_qsg", "document_type": "quick_setup_guide_pdf", "title": "가짜 가이드",
                   "source_url": None, "local_path": "guide.pdf", "target_models": TARGETS, "layout": layout}
            chunks, stats = build_guide_chunks(doc, None, 500, "qsg-test", Path(tmp))
        return chunks, stats

    def check(self, layout, band_y):
        chunks, stats = self.build(layout, band_y)
        closing = [c for c in chunks if c["section_title"] == "안내"]
        self.assertEqual([c["text"] for c in closing], ["빠른 설정 가이드 > 안내\n자세한 내용은 온라인 설명서를 참조하십시오."])
        self.assertEqual(closing[0]["chunk_id"], chunks[-1]["chunk_id"])          # 그 쪽의 마지막 조각
        self.assertIsNone(closing[0]["step"])
        self.assertEqual((closing[0]["models_source"], closing[0]["applicable_models"]), ("document_default", TARGETS))
        steps = [c for c in chunks if c["step"] == 1]
        self.assertEqual([c["text"].split("\n")[1:] for c in steps],
                         [["전원 버튼을 누릅니다.", "가운데 띠의 흰 글자도 이 단계의 본문입니다."]])
        everything = "\n".join(c["text"] for c in chunks)
        for dropped in ("All rights reserved", "아래 여백의 검은 글자", "\n3"):
            self.assertNotIn(dropped, everything)
        self.assertEqual(stats["steps"], 1)

    def test_band_inside_the_bottom_margin_is_kept_as_its_own_chunk(self):
        self.check("bands", 781)       # 쪽 높이의 96% (레이저 가이드처럼 쪽 번호 자리에 있는 띠)

    def test_band_above_the_bottom_margin_leaves_the_step(self):
        self.check("columns", 735)     # 쪽 높이의 91% (잉크젯 가이드처럼 두 단을 가로지르는 띠)


if __name__ == "__main__":
    unittest.main()
