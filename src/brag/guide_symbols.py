"""빠른 설정 가이드에서 글자가 아니라 그림으로 인쇄된 기호를 글자로 읽는다.  작성: Claude (2026-11-25, 안중섭 요청)

가이드는 버튼 화살표·단계 번호 상자·아이콘을 글자 층이 아닌 선·면 그림으로 넣는다. 글자만 읽으면
"▼을 누르십시오" 가 "을 누르십시오" 로, "7단계로 이동합니다" 가 "단계로 이동합니다" 로 빠진다.
이 모듈은 쪽의 그림 목록(page.get_drawings)·작은 이미지에서 아래 네 가지만 골라 위치와 함께 돌려준다.
문장의 어느 자리에 넣을지는 ingest.guide_lines 가 정한다.

| kind      | 생김새 (가이드 2종 실측, docs/data_contract.md 2.1절)                  | text      |
| --------- | --------------------------------------------------------------------- | --------- |
| arrow     | 어두운 색으로 채운 작은 삼각형 (약 4.5×6.2pt, 직선만)                 | ▲ ▼ ◀ ▶   |
| step      | 색을 채운 둥근 네모(약 12.7pt) 안의 흰 숫자 그림                      | "7", "12" |
| icon      | 글줄 높이의 작은 그림 묶음·이미지. 아는 모양 3개만 이름을 읽는다      | (아이콘)  |
| connector | 색을 채운 오른쪽 방향 삼각형 (약 9.5×14.5pt). 흐름도의 칸 사이 화살표 | →         |

숫자는 글자 층이 없어 모양으로 읽는다: 흰 그림을 24×16 격자로 줄여 Helvetica 숫자 10개와 겹치는 비율(IoU)을 본다.
가장 닮은 숫자의 점수가 낮거나 둘째와 차이가 작으면 읽지 않는다(틀린 번호를 넣느니 빠진 채 두는 편이 안전하다).

아이콘은 글줄 안에서 버튼 이름 자리에 인쇄된 그림 3개(KNOWN_ICONS)만 이름으로 읽는다: 그림을 16×16 칸으로 줄여
적어 둔 모양과 겹치는 비율을 본다. 닮지 않은 그림은 지금처럼 "(아이콘)" 으로 남긴다(짐작한 이름을 넣지 않는다).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import pymupdf


ARROW_TEXT = {"up": "▲", "down": "▼", "left": "◀", "right": "▶"}
ICON_TEXT = "(아이콘)"
ARROW_SIZE = (3.0, 9.0)             # 버튼 화살표 삼각형의 가로·세로 범위(pt)
CONNECTOR_WIDTH = (6.0, 16.0)       # 흐름 화살표 삼각형의 가로 범위
CONNECTOR_HEIGHT = (9.0, 22.0)      #                       세로 범위
BADGE_SIZE = (9.0, 18.0)            # 단계 번호 상자 한 변
DIGIT_WIDTH = (1.5, 8.0)            # 상자 안 흰 숫자 그림의 가로 범위
DIGIT_HEIGHT = (4.5, 11.0)          #                        세로 범위
ICON_PART_MAX = 14.0                # 아이콘을 이루는 그림 한 개의 최대 변
ICON_IMAGE_MAX = 20.0               # 아이콘으로 볼 이미지의 최대 변
ICON_SIZE = (6.0, 20.0)             # 묶은 아이콘 전체의 가로·세로 범위
ICON_GAP = 1.5                      # 이 거리 안의 작은 그림은 한 아이콘으로 묶는다
DARK_MAX = 0.35                     # 채움색의 가장 밝은 성분이 이보다 어두우면 '어두운 색'
COLOR_MIN = 0.2                     # 채움색 성분의 최대-최소가 이 이상이면 '색이 있는' 채움
WHITE_MIN = 0.95
GRID_ROWS, GRID_COLS = 24, 16
DIGIT_MIN_SCORE = 0.7               # 실측: 맞는 숫자 0.77~0.92
DIGIT_MIN_MARGIN = 0.08             # 실측: 둘째 숫자와의 차이 0.13 이상
ICON_GRID = 16                      # 아이콘 모양 격자(가로·세로 칸 수)
ICON_INK_MAX = 235                  # 회색 값이 이보다 어두운 점 = 그림 (흰 바탕이 아닌 곳)
ICON_CELL_MIN = 0.3                 # 칸의 이 비율 이상이 그림이면 채운 칸
ICON_MIN_SCORE = 0.9                # 실측: 같은 그림 1.0. 가이드 2종의 다른 그림 88개는 0.85 이하(그림 속 무선 표시), 대부분 0.6 이하
ICON_MIN_MARGIN = 0.15              # 실측: 아는 그림끼리 0.20~0.41
# 글줄 안에서 버튼 이름 자리에 인쇄된 그림 (가이드 2종에 3곳, 2026-11-25 쪽 그림과 대조). 값은 16×16 모양이고
# 줄마다 16칸을 16진수 4자리(왼쪽 칸이 높은 자리)로 적었다. 넣는 글자는 그림에 보이는 것만 쓴다.
KNOWN_ICONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # 잉크젯 가이드 13단계(MFC): ▼ 버튼 그림 아래 무선 부채꼴과 'Wi-Fi' 글자 — 설명서의 "무선 설정을 구성하려면 누릅니다" 버튼
    ("▼(Wi-Fi)", (
        "07f8", "03f0", "03e0", "01e0", "00c0", "0080", "0000", "03f0",
        "0e18", "03e0", "0080", "00c0", "0000", "b51d", "7ddd", "6d11",
    )),
    # 레이저 가이드 5단계(터치스크린 모델): 집 모양 — 설명서의 "(홈) 홈 화면으로 돌아가려면 누릅니다"
    ("홈(아이콘)", (
        "ffff", "ffe7", "fe67", "fc27", "f807", "f007", "c003", "c003",
        "c003", "c003", "c3c3", "c3c3", "c3c3", "c3c3", "c3c3", "ffff",
    )),
    # 레이저 가이드 8단계(터치스크린 모델): 무선 상태 그림 — 설명서의 "무선 설정을 구성하려면 누릅니다"
    ("Wi-Fi(아이콘)", (
        "ffff", "8001", "8801", "9fe1", "8ff1", "9e79", "9f19", "83e1",
        "87e1", "86e1", "81e1", "81e1", "81b1", "8001", "8001", "ffff",
    )),
)


@dataclass(frozen=True)
class Symbol:
    x0: float
    y0: float
    x1: float
    y1: float
    kind: str      # arrow | step | icon | connector
    text: str

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


# ---------------------------------------------------------------- 도형

def _kinds(drawing: dict) -> list[str]:
    """경로 조각의 종류 목록: l(직선), c(곡선), re(네모), qu(사각형)."""
    return [item[0] for item in drawing["items"]]


def _fill(drawing: dict) -> tuple[float, ...] | None:
    fill = drawing.get("fill")
    return tuple(fill) if fill and "f" in (drawing.get("type") or "") else None


def _points(drawing: dict) -> list[tuple[float, float]]:
    """경로를 꼭짓점 목록으로. 곡선은 양 끝점만 쓴다(둥근 모서리는 작아서 다각형으로 봐도 된다)."""
    raw = []
    for item in drawing["items"]:
        kind = item[0]
        if kind == "l":
            raw += [item[1], item[2]]
        elif kind == "c":
            raw += [item[1], item[4]]
        elif kind == "re":
            rect = item[1]
            raw += [rect.tl, rect.tr, rect.br, rect.bl]
        elif kind == "qu":
            quad = item[1]
            raw += [quad.ul, quad.ur, quad.lr, quad.ll]
    out: list[tuple[float, float]] = []
    for p in raw:
        xy = (p.x, p.y)
        if not out or abs(out[-1][0] - xy[0]) > 1e-3 or abs(out[-1][1] - xy[1]) > 1e-3:
            out.append(xy)
    return out


def triangle_direction(drawing: dict) -> str | None:
    """채운 도형이 삼각형이면 뾰족한 쪽(up/down/left/right), 아니면 None.

    넓이가 둘러싼 네모의 절반 안팎이고, 무게중심이 한 축에서는 가운데, 다른 축에서는 밑변 쪽 1/3 지점에 있어야 한다.
    """
    rect = drawing["rect"]
    width, height = rect.width, rect.height
    points = _points(drawing)
    if len(points) < 3 or width <= 0 or height <= 0:
        return None
    area = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area) < 1e-6:
        return None
    cx, cy, area = cx / (3 * area), cy / (3 * area), abs(area) / 2
    if not 0.38 <= area / (width * height) <= 0.62:
        return None
    fx, fy = (cx - rect.x0) / width, (cy - rect.y0) / height
    if abs(fx - 0.5) <= 0.08:
        if abs(fy - 1 / 3) <= 0.08:
            return "down"       # 밑변이 위
        if abs(fy - 2 / 3) <= 0.08:
            return "up"
    if abs(fy - 0.5) <= 0.08:
        if abs(fx - 1 / 3) <= 0.08:
            return "right"      # 밑변이 왼쪽
        if abs(fx - 2 / 3) <= 0.08:
            return "left"
    return None


def _within(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


def _symbol(rect, kind: str, text: str) -> Symbol:
    return Symbol(round(rect.x0, 1), round(rect.y0, 1), round(rect.x1, 1), round(rect.y1, 1), kind, text)


# ---------------------------------------------------------------- 숫자 모양 읽기

def _grid(pix: pymupdf.Pixmap, light: bool) -> tuple[bool, ...] | None:
    """회색 그림에서 글자 부분(light=True 면 밝은 부분)을 잘라 24×16 격자로 줄인다."""
    width, height, stride, data = pix.width, pix.height, pix.stride, pix.samples
    mask = [[(data[y * stride + x] > 200) if light else (data[y * stride + x] < 128) for x in range(width)]
            for y in range(height)]
    rows = [y for y in range(height) if any(mask[y])]
    cols = [x for x in range(width) if any(mask[y][x] for y in range(height))]
    if not rows or not cols:
        return None
    top, left = rows[0], cols[0]
    h, w = rows[-1] - top + 1, cols[-1] - left + 1
    return tuple(mask[top + int((r + 0.5) * h / GRID_ROWS)][left + int((c + 0.5) * w / GRID_COLS)]
                 for r in range(GRID_ROWS) for c in range(GRID_COLS))


@lru_cache(maxsize=1)
def _digit_templates() -> dict[str, tuple[bool, ...]]:
    out = {}
    doc = pymupdf.open()
    for digit in "0123456789":
        page = doc.new_page(width=60, height=60)
        page.insert_text((10, 45), digit, fontname="helv", fontsize=40)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(4, 4), colorspace=pymupdf.csGRAY, alpha=False)
        out[digit] = _grid(pix, light=False)
    doc.close()
    return out


def classify_digit(grid: tuple[bool, ...] | None) -> str | None:
    """격자 모양과 가장 닮은 숫자. 확실하지 않으면 None."""
    if grid is None:
        return None
    scores = []
    for digit, template in _digit_templates().items():
        both = sum(1 for a, b in zip(grid, template) if a and b)
        either = sum(1 for a, b in zip(grid, template) if a or b)
        scores.append((both / either if either else 0.0, digit))
    scores.sort(reverse=True)
    best, second = scores[0], scores[1]
    if best[0] < DIGIT_MIN_SCORE or best[0] - second[0] < DIGIT_MIN_MARGIN:
        return None
    return best[1]


def read_digit(page: pymupdf.Page, rect: pymupdf.Rect) -> str | None:
    """어두운 바탕 위 흰 숫자 그림(rect)을 읽는다."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(12, 12), clip=rect, colorspace=pymupdf.csGRAY, alpha=False)
    return classify_digit(_grid(pix, light=True))


# ---------------------------------------------------------------- 아이콘 모양 읽기

def icon_grid(page: pymupdf.Page, rect: pymupdf.Rect) -> tuple[int, ...]:
    """그림(rect)을 16×16 칸으로 줄인 모양. 줄마다 16비트 정수(왼쪽 칸이 높은 자리), 흰 바탕이 아닌 칸이 1."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(8, 8), clip=rect, colorspace=pymupdf.csGRAY, alpha=False)
    width, height, stride, data = pix.width, pix.height, pix.stride, pix.samples
    rows = []
    for r in range(ICON_GRID):
        y0 = r * height // ICON_GRID
        y1 = max((r + 1) * height // ICON_GRID, y0 + 1)
        bits = 0
        for c in range(ICON_GRID):
            x0 = c * width // ICON_GRID
            x1 = max((c + 1) * width // ICON_GRID, x0 + 1)
            ink = sum(1 for y in range(y0, min(y1, height)) for x in range(x0, min(x1, width))
                      if data[y * stride + x] < ICON_INK_MAX)
            bits = (bits << 1) | int(ink >= ICON_CELL_MIN * (y1 - y0) * (x1 - x0))
        rows.append(bits)
    return tuple(rows)


def icon_score(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """두 모양이 겹치는 비율(IoU)."""
    both = sum(bin(x & y).count("1") for x, y in zip(a, b))
    either = sum(bin(x | y).count("1") for x, y in zip(a, b))
    return both / either if either else 0.0


def read_icon(page: pymupdf.Page, rect: pymupdf.Rect,
              known: tuple[tuple[str, tuple[str, ...]], ...] | None = None) -> str | None:
    """그림이 아는 모양(known, 기본 KNOWN_ICONS)이면 넣을 글자, 아니면 None.

    점수가 낮거나 이름이 다른 둘째 모양과 차이가 작으면 읽지 않는다(틀린 이름을 넣느니 "(아이콘)" 으로 둔다).
    """
    known = KNOWN_ICONS if known is None else known
    if not known or rect.is_empty:
        return None
    grid = icon_grid(page, rect)
    scores = sorted(((icon_score(grid, tuple(int(row, 16) for row in rows)), text) for text, rows in known),
                    reverse=True)
    best = scores[0]
    rival = next((s for s in scores[1:] if s[1] != best[1]), None)
    if best[0] < ICON_MIN_SCORE or (rival is not None and best[0] - rival[0] < ICON_MIN_MARGIN):
        return None
    return best[1]


# ---------------------------------------------------------------- 쪽의 기호 목록

def _is_arrow(drawing: dict) -> bool:
    fill, rect, kinds = _fill(drawing), drawing["rect"], _kinds(drawing)
    return (fill is not None and max(fill) <= DARK_MAX and set(kinds) == {"l"} and 3 <= len(kinds) <= 8
            and _within(rect.width, ARROW_SIZE) and _within(rect.height, ARROW_SIZE))


def _is_connector(drawing: dict) -> bool:
    fill, rect = _fill(drawing), drawing["rect"]
    return (fill is not None and max(fill) - min(fill) >= COLOR_MIN and len(drawing["items"]) <= 8
            and _within(rect.width, CONNECTOR_WIDTH) and _within(rect.height, CONNECTOR_HEIGHT))


def _is_badge(drawing: dict) -> bool:
    fill, rect, kinds = _fill(drawing), drawing["rect"], set(_kinds(drawing))
    return (fill is not None and max(fill) - min(fill) >= COLOR_MIN and abs(rect.width - rect.height) <= 1.5
            and _within(rect.width, BADGE_SIZE) and bool(kinds & {"l", "re", "qu"}))


def _is_white(drawing: dict) -> bool:
    fill = _fill(drawing)
    return fill is not None and min(fill) >= WHITE_MIN


def _near(a: pymupdf.Rect, b: pymupdf.Rect, gap: float) -> bool:
    return a.x0 - gap <= b.x1 and b.x0 - gap <= a.x1 and a.y0 - gap <= b.y1 and b.y0 - gap <= a.y1


def _clusters(rects: list[pymupdf.Rect], gap: float) -> list[list[int]]:
    """gap 안에서 맞닿은 네모끼리 묶는다(x 순서로 훑어 가까운 것만 비교)."""
    order = sorted(range(len(rects)), key=lambda i: rects[i].x0)
    parent = list(range(len(rects)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for pos, i in enumerate(order):
        for j in order[pos + 1:]:
            if rects[j].x0 - gap > rects[i].x1:
                break
            if _near(rects[i], rects[j], gap):
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(rects)):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def page_symbols(page: pymupdf.Page) -> list[Symbol]:
    """쪽의 그림에서 버튼 화살표·단계 번호 상자·아이콘·흐름 화살표를 찾는다 (x 순서)."""
    drawings = [d for d in page.get_drawings() if d.get("rect") is not None and not d["rect"].is_empty]
    out: list[Symbol] = []
    used: set[int] = set()

    # 1) 단계 번호 상자: 색 네모 + 그 안의 흰 숫자 그림(여러 자리면 왼쪽부터)
    whites = [i for i, d in enumerate(drawings) if _is_white(d)]
    for i, d in enumerate(drawings):
        if not _is_badge(d):
            continue
        outer = d["rect"] + (-0.5, -0.5, 0.5, 0.5)
        inner = sorted((j for j in whites if j != i and outer.contains(drawings[j]["rect"])
                        and _within(drawings[j]["rect"].width, DIGIT_WIDTH)
                        and _within(drawings[j]["rect"].height, DIGIT_HEIGHT)),
                       key=lambda j: drawings[j]["rect"].x0)
        if not inner:
            continue
        digits = [read_digit(page, drawings[j]["rect"]) for j in inner]
        if all(digits):
            out.append(_symbol(d["rect"], "step", "".join(digits)))
            used.update({i, *inner})

    # 2) 삼각형: 색이 있고 큰 오른쪽 방향 = 흐름 화살표, 어둡고 작은 것 = 버튼 화살표 후보
    arrows: dict[int, str] = {}
    for i, d in enumerate(drawings):
        if i in used:
            continue
        if _is_connector(d) and triangle_direction(d) == "right":
            out.append(_symbol(d["rect"], "connector", "→"))
            used.add(i)
        elif _is_arrow(d):
            direction = triangle_direction(d)
            if direction:
                arrows[i] = ARROW_TEXT[direction]

    # 3) 작은 그림 묶음·작은 이미지 = 아이콘. 삼각형이 다른 그림과 붙어 있으면 아이콘의 일부다(예: 무선 표시).
    small = [i for i, d in enumerate(drawings) if i not in used
             and (d.get("fill") or d.get("color")) and d["rect"].width <= ICON_PART_MAX
             and d["rect"].height <= ICON_PART_MAX]
    for group in _clusters([drawings[i]["rect"] for i in small], ICON_GAP):
        members = [small[k] for k in group]
        if len(members) == 1 and members[0] in arrows:
            continue
        box = pymupdf.Rect(drawings[members[0]]["rect"])
        for i in members[1:]:
            box |= drawings[i]["rect"]
        distinct = {tuple(round(v, 1) for v in drawings[i]["rect"]) for i in members}
        if len(distinct) >= 2 and _within(box.width, ICON_SIZE) and _within(box.height, ICON_SIZE):
            out.append(_symbol(box, "icon", read_icon(page, box) or ICON_TEXT))
            used.update(members)
            for i in members:
                arrows.pop(i, None)
    for i, text in arrows.items():
        out.append(_symbol(drawings[i]["rect"], "arrow", text))
    for info in page.get_image_info():
        rect = pymupdf.Rect(info["bbox"])
        if (_within(rect.width, (ICON_SIZE[0], ICON_IMAGE_MAX)) and _within(rect.height, (ICON_SIZE[0], ICON_IMAGE_MAX))):
            out.append(_symbol(rect, "icon", read_icon(page, rect) or ICON_TEXT))
    return sorted(out, key=lambda s: (s.x0, s.y0))
