"""PDF → 검색용 조각(청크) + 적용 모델.  v0.1 작성: Claude (2026-11-20), 검토·개선 담당: 안중섭 (임시)

입력: configs/sources.yaml 의 문서 2개 (data/raw/*.pdf)
출력: data/processed/chunks.jsonl (Git 제외). 한 줄 = 조각 1개, 형식은 docs/data_contract.md 2절.
실행: python scripts/build_chunks.py

Brother 매뉴얼 PDF 구조 (2026-11-20 실측, docs/data_contract.md 0절)
- 절(section)은 항상 쪽 맨 위에서 시작한다: `Home > …` 경로(10.5pt, 두 줄 가능) → 제목(14.5pt, 두 줄 가능)
  → `관련 모델: A/B/…`(10pt, '/'로 끝나면 다음 줄에 이어짐). 경로가 없는 쪽은 앞 절이 이어지는 쪽이다.
- 절 안에서 모델 목록만 적힌 소제목(12.5pt 등)이 나오면 그 아래 내용은 그 모델 그룹 전용이다(오류 표, 드럼 재설정 등).
- 표는 PyMuPDF find_tables 로 행 단위로 뽑는다. 병합된 칸(빈 칸)은 위 행 값으로 채운다.
- 표지·목차(첫 `Home >` 쪽 이전)는 건너뛴다.

적용 모델(applicable_models) 규칙 — 대상 10개 모델만 남긴다
0. 소제목 직후 기능 안내문에 모델이 명시되면 그 소절을 해당 모델로 제한한다.
   표 행의 모델 목록은 이 범위를 더 좁힐 수 있다.
   모델 목록이 없는 일반 사양의 ADF 행은 같은 PDF의 ADF 사용 절의 관련 모델을 적용한다.
1. 모델 그룹 소제목 아래        → 그룹 모델 ∩ 대상           (models_source=model_group)
2. 절에 `관련 모델:` 이 있음     → 관련 모델 ∩ 대상            (section_related_models)
   교집합이 비면 applicable_models=[] + excluded_reason=out_of_scope_models_only (버리지 않음)
3. 표시 없음 + 본문에 모델명/기능 한정 표현("ADF 모델만 해당" 등)이 있음
                                → 문서 대상 모델 전체 + unresolved (전 모델 적용으로 단정하지 않음)
4. 표시 없음 + 모델 언급 없음   → 문서 대상 모델 전체          (document_default)
조각 본문에 나온 대상 모델은 mentioned_models 에 따로 남긴다(모델별 값 나열을 구분할 때 사용).

알려진 한계 (v0.1)
- 표 각주는 같은 절·같은/다음 쪽의 각주 번호로만 연결한다.
- 절 안 모델별 값 나열(`• DCP-T730DW/… 210 - 355.6mm`)은 조각을 나누지 않고 mentioned_models 로만 표시한다.
- 그림 속 글자(아이콘 이름 등)는 추출되지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf


BREADCRUMB_SIZE = 10.5
TITLE_SIZE = 14.5
GROUP_MIN_SIZE = 11.5
FOOTER_Y = 790
MODEL_RE = r"(?:DCP|MFC|HL)-[A-Z]\d{3,4}[A-Z]*"
MODEL_LIST_RE = re.compile(rf"^\(?(?:{MODEL_RE}/?)+\)?$")
MODEL_FIND_RE = re.compile(MODEL_RE)
SUBSECTION_SCOPE_RE = re.compile(
    rf"^이 기능은\s+(?P<models>{MODEL_RE}(?:\s*/\s*{MODEL_RE})*)\s*"
    r"(?:모델\s*)?(?:에서만|에서|에만|에)\s*사용할\s*수\s*있습니다(?:\.|$)"
)
QUALIFIER_RE = re.compile(r"모델(?:만|에만)\s*해당|모델의 경우|특정 모델")
ADF_LABEL = "자동 문서 공급장치(ADF)"
ADF_USAGE_TITLE = f"{ADF_LABEL}에 문서를 넣습니다."
RELATED_INFO_RE = re.compile(r"uu\s*관련 정보:[^\n|]*")
BULLET = "•"
HANGUL = re.compile(r"[가-힣]")


# ---------------------------------------------------------------- 텍스트 도우미

def join_wrapped(prev: str, nxt: str) -> str:
    """줄바꿈으로 끊긴 두 줄을 잇는다. 한글-한글 사이는 붙이고(PDF가 글자 단위로 줄을 바꿈), 그 외는 띄운다."""
    prev, nxt = prev.rstrip(), nxt.lstrip()
    if not prev:
        return nxt
    if not nxt:
        return prev
    if HANGUL.match(prev[-1]) and HANGUL.match(nxt[0]):
        return prev + nxt
    if prev.endswith("/") or prev.endswith("-"):
        return prev + nxt
    return prev + " " + nxt


def clean_cell(text: str | None) -> str:
    if not text:
        return ""
    out = ""
    for line in text.split("\n"):
        out = join_wrapped(out, line)
    out = RELATED_INFO_RE.sub("", out)
    return re.sub(r"\s+", " ", out).strip()


def parse_model_list(text: str) -> list[str]:
    return MODEL_FIND_RE.findall(text)


def is_model_list(text: str) -> bool:
    return bool(MODEL_LIST_RE.match(text.replace(" ", "")))


# ---------------------------------------------------------------- 자료 구조

@dataclass
class Line:
    page: int
    y: float
    x: float
    size: float
    text: str


@dataclass
class Item:
    """절 안의 내용 하나: 문단(text), 표 행(table_row), 모델 그룹 시작(group), 각주(footnote)."""
    kind: str
    page: int
    text: str = ""
    models: list[str] = field(default_factory=list)
    cells: dict | None = None
    markers: list[str] = field(default_factory=list)
    table_id: int | None = None       # 표 행: 속한 표 번호 / 각주: 바로 위 표 번호
    cell_models: list[str] | None = None  # 표 행 값이 "(모델/모델) 값" 형태일 때 그 모델 목록


@dataclass
class Section:
    page: int
    page_label: str
    breadcrumb: str
    title: str
    related_models: list[str] | None
    items: list[Item] = field(default_factory=list)
    footnotes: dict[tuple[int, str], str] = field(default_factory=dict)  # (표 번호, 각주 번호) -> 각주 문장
    last_page: int = 0
    table_count: int = 0


# ---------------------------------------------------------------- 쪽 읽기

def page_lines(page: pymupdf.Page, page_no: int, exclude: list[tuple] = ()) -> list[Line]:
    """쪽의 글자 줄을 위→아래, 왼→오른 순서로. 쪽 번호(아래 여백)와 표 영역 안의 줄은 뺀다."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            text = "".join(s["text"] for s in l["spans"]).strip()
            if not text:
                continue
            x0, y0, x1, y1 = l["bbox"]
            if y0 > FOOTER_Y:
                continue
            if any(bx0 - 1 <= x0 and by0 - 1 <= y0 and x1 <= bx1 + 1 and y1 <= by1 + 1 for bx0, by0, bx1, by1 in exclude):
                continue
            out.append(Line(page_no, round(y0, 1), round(x0, 1), round(l["spans"][0]["size"], 1), text))
    # y가 3pt 이내면 같은 줄(글머리 기호와 본문 등)로 보고 x 순서로 정렬
    out.sort(key=lambda ln: (round(ln.y / 3), ln.x))
    return out


def merge_bullets(lines: list[Line]) -> list[Line]:
    """'•' 만 있는 줄을 같은 높이의 본문 줄 앞에 붙인다."""
    out: list[Line] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.text == BULLET and i + 1 < len(lines) and abs(lines[i + 1].y - ln.y) < 3:
            nxt = lines[i + 1]
            out.append(Line(nxt.page, nxt.y, ln.x, nxt.size, f"{BULLET} {nxt.text}"))
            i += 2
            continue
        out.append(ln)
        i += 1
    return out


def table_header(rows: list[list[str]], col_count: int) -> list[str] | None:
    """첫 행이 머리글처럼 보이면(모든 칸이 짧은 글자, 숫자·글머리 없음) 머리글로 쓴다."""
    if not rows:
        return None
    first = [clean_cell(c) for c in rows[0]]
    if len(first) != col_count or not all(first):
        return None
    if all(len(c) <= 12 and not re.search(r"\d|•|\(|:", c) for c in first):
        return first
    return None


MARKER_RE = re.compile(r"(?:(?<=\s)|^)(\d)(?=\s|$|:)")
PAREN_MODELS_RE = re.compile(rf"\(((?:{MODEL_RE}/?\s*)+)\)")


def table_items(table, page_no: int, prev_header: list[str] | None, table_id: int = 0) -> tuple[list[Item], list[str] | None]:
    raw = table.extract()
    rows = [[clean_cell(c) for c in r] for r in raw]
    header = table_header(raw, table.col_count)
    if header is None and prev_header and rows and rows[0] == prev_header:
        header = prev_header
    if header and rows and rows[0] == header:
        rows = rows[1:]
    items, prev = [], None
    for r in rows:
        if not any(r):
            continue
        if prev is not None:  # 병합된 칸(빈 칸)은 위 행 값으로 채운다
            r = [c if c else p for c, p in zip(r, prev)]
        prev = r
        if header:
            text = " | ".join(f"{h}: {c}" for h, c in zip(header, r) if c)
            cells = dict(zip(header, r))
        else:
            text = " | ".join(c for c in dict.fromkeys(r) if c)  # 같은 값이 반복된 병합 칸은 한 번만
            cells = {f"col{i + 1}": c for i, c in enumerate(r)}
        label_cols = r[:-1] if len(r) > 1 else r
        markers = sorted({m for c in label_cols for m in MARKER_RE.findall(c)})
        # 행 전체에 "(A/B/C)" 모델 목록이 정확히 하나면 그 행은 해당 모델 전용 (사양표의 LAN·ADF·에뮬레이션 행 등).
        # 여러 개면 "• (A) 값 • (B) 값" 처럼 모델별 값 나열이라 행을 한 모델 그룹으로 볼 수 없다 → unresolved 유지.
        groups = [g for c in dict.fromkeys(r) for g in PAREN_MODELS_RE.findall(c)]
        cell_models = parse_model_list(groups[0]) if len(groups) == 1 else None
        items.append(Item("table_row", page_no, text=text, cells=cells, markers=markers,
                          table_id=table_id, cell_models=cell_models))
    return items, header or prev_header


# ---------------------------------------------------------------- 절 나누기

def read_sections(pdf_path: Path) -> tuple[list[Section], dict]:
    doc = pymupdf.open(pdf_path)
    sections: list[Section] = []
    cur: Section | None = None
    stats = {"pages": doc.page_count, "skipped_front_pages": 0, "tables": 0}
    prev_header: list[str] | None = None

    for pno in range(1, doc.page_count + 1):
        page = doc[pno - 1]
        tables = page.find_tables().tables
        lines = merge_bullets(page_lines(page, pno, exclude=[t.bbox for t in tables]))
        if lines and lines[0].text.startswith("Home >") and lines[0].y < 50:
            # 새 절: 경로(10.5pt) 줄들 → 제목(14.5pt) 줄들 → 관련 모델
            i, crumb = 0, ""
            while i < len(lines) and lines[i].size == BREADCRUMB_SIZE and lines[i].y < 80:
                crumb = join_wrapped(crumb, lines[i].text)
                i += 1
            title = ""
            while i < len(lines) and lines[i].size == TITLE_SIZE:
                title = join_wrapped(title, lines[i].text)
                i += 1
            related = None
            if i < len(lines) and lines[i].text.startswith("관련 모델:"):
                rel = lines[i].text.split(":", 1)[1].strip()
                i += 1
                while rel.endswith("/") and i < len(lines) and is_model_list(lines[i].text):
                    rel += lines[i].text.strip()
                    i += 1
                related = parse_model_list(rel)
            cur = Section(pno, page.get_label(), crumb, title, related, last_page=pno)
            sections.append(cur)
            prev_header = None
            lines = lines[i:]
        elif cur is None:
            stats["skipped_front_pages"] += 1
            continue
        cur.last_page = pno

        # 표와 본문 줄을 위치(y) 순서로 섞는다
        flow: list[tuple[float, str, object]] = [(ln.y, "line", ln) for ln in lines]
        last_tid = cur.table_count  # 쪽 맨 위 각주는 앞 쪽에서 이어진 표에 붙는다
        for t in sorted(tables, key=lambda t: t.bbox[1]):
            stats["tables"] += 1
            cur.table_count += 1
            items, prev_header = table_items(t, pno, prev_header, cur.table_count)
            flow.append((t.bbox[1], "table", (cur.table_count, items)))
        flow.sort(key=lambda f: f[0])

        pending_group = ""
        para: Line | None = None
        foot_no: str | None = None
        foot: Item | None = None          # 지금 이어 붙이는 중인 각주 (여러 줄 각주)
        link_open = False                  # '>>' 바로가기 줄이 다음 줄로 이어지는 중
        for _, kind, obj in flow:
            if kind == "table":
                if para:
                    cur.items.append(Item("text", para.page, para.text)); para = None
                last_tid, items = obj
                cur.items.extend(items)
                foot_no, foot = None, None
                continue
            ln: Line = obj
            text = ln.text
            if text.startswith(">>") or (link_open and is_model_list(text)):
                link_open = text.endswith("/")
                continue  # 같은 절 안 모델 그룹 바로가기 링크 (두 줄로 이어질 수 있음)
            link_open = False
            if text == "관련 정보" or RELATED_INFO_RE.fullmatch(text):
                continue
            # 모델 그룹 소제목 (여러 줄일 수 있음)
            if ln.size >= GROUP_MIN_SIZE and is_model_list(text):
                pending_group += text.strip()
                if not pending_group.endswith("/"):
                    if para:
                        cur.items.append(Item("text", para.page, para.text)); para = None
                    cur.items.append(Item("group", ln.page, models=parse_model_list(pending_group)))
                    pending_group = ""
                foot = None
                continue
            # 소제목 (예: "팩스 사양", "프린터 사양"): 큰 글자·글머리 없음. 아래 조각 머리에 붙여 문맥을 준다.
            if ln.size >= GROUP_MIN_SIZE and not text.startswith(BULLET) and not re.match(r"^\d+\.\s", text):
                if para:
                    cur.items.append(Item("text", para.page, para.text)); para = None
                last = cur.items[-1] if cur.items else None
                if last and last.kind == "sub" and last.page == ln.page:
                    last.text = join_wrapped(last.text, text)  # 두 줄 소제목
                else:
                    cur.items.append(Item("sub", ln.page, text=text))
                foot = None
                continue
            # 각주: 숫자만 있는 줄 + 같은 높이(±4pt)·오른쪽의 문장. 바로 위 표(table_count)에 연결한다.
            # 같은 높이에 문장이 없는 숫자만 있는 줄은 그림 속 번호(콜아웃)라서 버린다.
            if re.fullmatch(r"\d{1,2}", text):
                foot_no, foot = text, None
                foot_digit = ln
                continue
            if foot_no is not None and not (abs(ln.y - foot_digit.y) < 4 and ln.x > foot_digit.x):
                foot_no = None
            if foot_no is not None:
                if para:
                    cur.items.append(Item("text", para.page, para.text)); para = None
                foot = Item("footnote", ln.page, text=text, markers=[foot_no], table_id=last_tid)
                foot.cells = {"x": ln.x, "y": ln.y}
                cur.items.append(foot)
                foot_no = None
                continue
            if foot is not None and ln.x >= foot.cells["x"] - 2 and ln.y - foot.cells["y"] < 16 \
                    and not text.startswith(BULLET) and ln.size < GROUP_MIN_SIZE:
                foot.text = join_wrapped(foot.text, text)  # 각주 둘째 줄
                foot.cells["y"] = ln.y
                continue
            foot = None
            # 문단 잇기: 새 글머리/번호/소제목이면 새 문단, 아니면 이전 줄에 이어 붙임
            starts_new = (text.startswith(BULLET) or re.match(r"^\d+\.\s", text) or ln.size >= GROUP_MIN_SIZE
                          or para is None or ln.x < para.x - 2 or ln.y - para.y > 22)
            if starts_new:
                if para:
                    cur.items.append(Item("text", para.page, para.text))
                para = Line(ln.page, ln.y, ln.x if not text.startswith(BULLET) else ln.x + 16, ln.size, text)
            else:
                para.text = join_wrapped(para.text, text)
                para.y = ln.y
        if para:
            cur.items.append(Item("text", para.page, para.text))
    # 각주 문장을 (표 번호, 각주 번호)로 모아 둔다 → 표 행에 연결
    for sec in sections:
        for it in sec.items:
            if it.kind == "footnote":
                sec.footnotes[(it.table_id or 0, it.markers[0])] = it.text
                it.text = f"주{it.markers[0]}) {it.text}"
    return sections, stats


# ---------------------------------------------------------------- 조각 만들기

def assign_models(section: Section, group: list[str] | None, text: str, targets: list[str],
                  cell_models: list[str] | None = None, subsection_models: list[str] | None = None,
                  adf_usage: Section | None = None) -> dict:
    tset = set(targets)
    mentioned = [m for m in dict.fromkeys(parse_model_list(text)) if m in tset]
    if cell_models:
        adf_usage = None
    adf_models = adf_usage.related_models if adf_usage is not None else None
    explicit_models = cell_models or adf_models or subsection_models
    if explicit_models:
        base = tset.intersection(group or section.related_models or targets)
        if subsection_models is not None:
            base.intersection_update(subsection_models)
        if (subsection_models is not None or adf_models) and section.related_models is not None:
            base.intersection_update(section.related_models)
        app = [m for m in explicit_models if m in base]
        source = "table_cell_models" if cell_models else "subsection_scope"
        out = {"applicable_models": app, "models_source": source, "mentioned_models": mentioned}
        if adf_usage is not None and adf_models:
            out.update(models_source="adf_usage_section", models_source_page_pdf=adf_usage.page)
        if not app:
            out["excluded_reason"] = "out_of_scope_models_only"
        return out
    if group or section.related_models is not None:
        app = [m for m in (group or section.related_models) if m in tset]
        source = "model_group" if group else "section_related_models"
        out = {"applicable_models": app, "models_source": source, "mentioned_models": mentioned}
        if not app:
            out["excluded_reason"] = "out_of_scope_models_only"
        return out
    if mentioned or QUALIFIER_RE.search(text) or parse_model_list(text):
        return {"applicable_models": list(targets), "models_source": "unresolved", "mentioned_models": mentioned}
    return {"applicable_models": list(targets), "models_source": "document_default", "mentioned_models": []}


def build_chunks(doc: dict, manifest_entry: dict | None = None, max_chars: int = 900, min_chars: int = 80,
                 chunker_version: str = "0.1", root: Path | None = None) -> tuple[list[dict], dict]:
    """configs/sources.yaml 의 문서 1개를 조각 목록으로 만든다 (docs/data_contract.md 2절 형식)."""
    root = root or Path(__file__).resolve().parents[2]
    targets = doc["target_models"]
    sections, stats = read_sections(root / doc["local_path"])
    adf_sections = [s for s in sections if s.title == ADF_USAGE_TITLE and s.related_models]
    adf_usage = adf_sections[0] if len(adf_sections) == 1 else None
    pdf = pymupdf.open(root / doc["local_path"])
    me = manifest_entry or {}
    base = {
        "document_id": doc["document_id"], "document_type": doc.get("document_type"), "title": doc.get("title"),
        "source_url": doc.get("source_url"),
        "version": (me.get("server") or {}).get("last_modified") or me.get("sha256", "")[:12],
        "collected_at": me.get("collected_at"), "chunker_version": chunker_version,
    }
    chunks: list[dict] = []
    seq: dict[int, int] = {}

    def emit(section: Section, kind: str, pages: list[int], text: str, group: list[str] | None, extra: dict | None = None,
             cell_models: list[str] | None = None, sub: str = "", subsection_models: list[str] | None = None,
             adf_reference: Section | None = None):
        start, end = min(pages), max(pages)
        seq[start] = seq.get(start, 0) + 1
        head = (section.title + (f" > {sub}" if sub else "")
                + (f" [{'/'.join(m for m in group if m in targets) or '/'.join(group)}]" if group else ""))
        chunk = {
            "chunk_id": f"{doc['document_id']}:p{start:04d}:{seq[start]:03d}",
            **base,
            "page_pdf": start, "page_pdf_end": end, "page_label": pdf[start - 1].get_label(),
            "section_path": [s.strip() for s in section.breadcrumb.replace("Home >", "").split(">") if s.strip()],
            "section_title": section.title,
            "subsection": sub,
            "chunk_type": kind,
            **assign_models(section, group, text, targets, cell_models, subsection_models, adf_usage=adf_reference),
            "text": f"{head}\n{text}",
        }
        if extra:
            chunk.update(extra)
        chunks.append(chunk)

    for sec in sections:
        group: list[str] | None = None
        sub = ""
        subsection_models: list[str] | None = None
        buf: list[str] = []
        buf_pages: list[int] = []

        def flush():
            nonlocal buf, buf_pages
            if buf:
                emit(sec, "text", buf_pages, "\n".join(buf), group, sub=sub, subsection_models=subsection_models)
            buf, buf_pages = [], []

        for index, it in enumerate(sec.items):
            if it.kind == "group":
                flush()
                group = it.models
                subsection_models = None
                continue
            if it.kind == "sub":
                flush()
                sub = it.text
                subsection_models = None
                continue
            if it.kind == "text" and index > 0 and sec.items[index - 1].kind == "sub":
                scope = SUBSECTION_SCOPE_RE.match(it.text)
                if scope:
                    subsection_models = parse_model_list(scope["models"])
            if it.kind == "table_row":
                flush()
                notes = []
                for m in it.markers:  # 같은 표 아래의 각주 (표가 다음 쪽으로 이어지면 다음 표 번호까지 확인)
                    note = sec.footnotes.get((it.table_id, m)) or sec.footnotes.get(((it.table_id or 0) + 1, m))
                    if note:
                        notes.append(f"주{m}) {note}")
                text = it.text + ("\n" + "\n".join(notes) if notes else "")
                is_adf_spec = (sec.title == "사양" and sub == "일반 사양"
                               and next(iter((it.cells or {}).values()), "") == ADF_LABEL)
                emit(sec, "table_row", [it.page], text, group, {"footnotes": notes, "cells": it.cells},
                     cell_models=it.cell_models, sub=sub, subsection_models=subsection_models,
                     adf_reference=adf_usage if is_adf_spec else None)
                continue
            piece = it.text
            if buf and len("\n".join(buf)) + len(piece) > max_chars:
                flush()
            buf.append(piece)
            buf_pages.append(it.page)
        flush()

    # 너무 짧은 본문 조각은 바로 앞의 같은 절·같은 모델 본문 조각에 붙인다
    merged: list[dict] = []
    for c in chunks:
        p = merged[-1] if merged else None
        if (p and c["chunk_type"] == "text" and p["chunk_type"] == "text" and len(c["text"]) < min_chars
                and p["section_title"] == c["section_title"] and p["applicable_models"] == c["applicable_models"]
                and p.get("subsection") == c.get("subsection")
                and p["page_pdf"] <= c["page_pdf"]):
            p["text"] += "\n" + c["text"].split("\n", 1)[-1]
            p["page_pdf_end"] = max(p["page_pdf_end"], c["page_pdf_end"])
            continue
        merged.append(c)

    if not merged:
        raise ValueError(f"{doc['document_id']}: 생성된 청크가 없습니다. PDF의 절 머리말과 본문 추출 결과를 확인하세요.")
    stats.update({"sections": len(sections), "chunks": len(merged)})
    return merged, stats


def extract_pages(pdf_path: Path) -> list[dict]:
    """쪽별 원문. [{"page_pdf": 1, "page_label": "C1", "text": "..."}] (원문 대조용)"""
    doc = pymupdf.open(pdf_path)
    return [{"page_pdf": i + 1, "page_label": p.get_label(), "text": p.get_text()} for i, p in enumerate(doc)]


# ================================================================ 빠른 설정 가이드 (전단지형 PDF)
# 사용자 설명서와 달리 `Home >` 경로가 없고, 한 쪽에 여러 단이 있으며 번호가 붙은 설정 단계가 단·쪽을 넘어 이어진다.
# 1) 쪽의 글자 줄을 읽는 순서로 놓고(reading_order), 2) 단계 번호 제목마다 끊고, 3) 모델 목록 상자 아래는 그 모델 전용으로 둔다.

@dataclass
class Box:
    """쪽 위의 글자 줄 하나(또는 이어 붙인 문단)."""
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    text: str
    font: str = ""


def _widest_gap(spans: list[tuple[float, float]], minimum: float) -> float | None:
    """구간들 사이의 가장 넓은 빈틈의 가운데 좌표. minimum 보다 좁으면 None."""
    best, cut, reach = minimum, None, None
    for start, end in sorted(spans):
        if reach is not None and start - reach >= best:
            best, cut = start - reach, (start + reach) / 2
        reach = end if reach is None else max(reach, end)
    return cut


def _first_gap(spans: list[tuple[float, float]], minimum: float) -> float | None:
    """구간들 사이의 첫 빈틈(minimum 이상)의 가운데 좌표."""
    reach = None
    for start, end in sorted(spans):
        if reach is not None and start - reach >= minimum:
            return (start + reach) / 2
        reach = end if reach is None else max(reach, end)
    return None


def reading_order(boxes: list[Box], column_gap: float = 12.0, row_gap: float = 4.0, wide: float = 0.6) -> list[Box]:
    """여러 단으로 짠 쪽의 글자 상자를 읽는 순서로 놓는다 (재귀 XY 자르기).

    1. 세로 빈틈(단 사이)이 있으면 왼쪽 단 전체 → 오른쪽 단 전체.
    2. 없는데, 영역 폭의 wide 이상을 가로지르는 상자(제목·안내 줄)를 빼면 세로 빈틈이 생기는 경우:
       그 가로지르는 상자를 경계로 위 / 상자 / 아래로 나눈다(제목 아래 2단, 2단 아래 맺음말).
    3. 그래도 없으면 첫 가로 빈틈에서 위/아래로 나눈다. 빈틈이 없으면 위→아래, 왼→오른 순서.
    """
    if len(boxes) <= 1:
        return list(boxes)
    cut = _widest_gap([(b.x0, b.x1) for b in boxes], column_gap)
    if cut is not None:
        left = [b for b in boxes if (b.x0 + b.x1) / 2 < cut]
        right = [b for b in boxes if (b.x0 + b.x1) / 2 >= cut]
        return reading_order(left, column_gap, row_gap, wide) + reading_order(right, column_gap, row_gap, wide)
    width = max(b.x1 for b in boxes) - min(b.x0 for b in boxes)
    spanning = [b for b in boxes if b.x1 - b.x0 >= wide * width]
    narrow = [b for b in boxes if b.x1 - b.x0 < wide * width]
    if spanning and narrow and _widest_gap([(b.x0, b.x1) for b in narrow], column_gap) is not None:
        bar = min(spanning, key=lambda b: (b.y0, b.x0))
        above = [b for b in boxes if b is not bar and (b.y0 + b.y1) / 2 < bar.y0]
        below = [b for b in boxes if b is not bar and (b.y0 + b.y1) / 2 >= bar.y0]
        return (reading_order(above, column_gap, row_gap, wide) + [bar]
                + reading_order(below, column_gap, row_gap, wide))
    cut = _first_gap([(b.y0, b.y1) for b in boxes], row_gap)
    if cut is not None:
        top = [b for b in boxes if (b.y0 + b.y1) / 2 < cut]
        bottom = [b for b in boxes if (b.y0 + b.y1) / 2 >= cut]
        return reading_order(top, column_gap, row_gap, wide) + reading_order(bottom, column_gap, row_gap, wide)
    return sorted(boxes, key=lambda b: (round(b.y0 / 3), b.x0))


def build_guide_chunks(doc: dict, manifest_entry: dict | None = None, max_chars: int = 500,
                       chunker_version: str = "qsg-0.1", root: Path | None = None) -> tuple[list[dict], dict]:
    """빠른 설정 가이드 1종을 조각 목록으로 만든다 (아직 구현 전).

    실제 PDF로 단·단계 번호·모델 목록 상자 표시를 확인한 뒤 구현한다. 그 전까지는 분명하게 멈춘다.
    """
    raise NotImplementedError(
        f"[{doc.get('document_id')}] 빠른 설정 가이드 조각 만들기는 아직 구현 전입니다. "
        "설명서만 만들려면: python scripts/build_chunks.py --manuals-only")
