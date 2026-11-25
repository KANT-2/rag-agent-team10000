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
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from .guide_symbols import Symbol, page_symbols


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
# 사용자 설명서와 달리 `Home >` 경로가 없고, 한 쪽에 여러 단(또는 가로 띠)이 있으며 번호가 붙은 설정 단계가
# 단·쪽을 넘어 이어진다. 처리 순서 (2026-11-25 Claude, 가이드 2종 실측 — docs/data_contract.md 2.1절):
#   1) 쪽의 글자 줄을 읽고 잡음(쪽 번호·문서 코드·그림 속 번호)을 뺀다. 단계 번호 글꼴은 숫자로 바꾼다.
#   2) 단계 번호와 제목 줄(두 줄 제목 포함)을 제목 상자 하나로 합친다.
#   3) 배치(sources.yaml 의 layout)대로 영역을 나누고, 영역 안에서 끊긴 줄을 문단으로 이은 뒤 읽는 순서로 놓는다.
#      - columns (잉크젯): 쪽 가운데를 기준으로 왼쪽 단 → 오른쪽 단. 두 단에 걸친 줄은 그 높이에서 끊는 띠로 본다.
#      - bands (레이저): 단계 제목 줄(가로 띠)마다 나누고, 같은 띠의 단계는 제목 x 위치로 나눈다.
#        영역 안은 가로 빈틈 먼저, 다음 세로 빈틈 순서로 자른다(재귀 XY 자르기).
#   4) 단계 제목마다 끊는다. 모델 목록 줄 아래는 그 모델 전용(model_group), 단계 제목·첫 문장의 모델 한정은
#      단계 전체(section_related_models)로 둔다. 조각은 쪽·단계·소제목·모델 그룹이 바뀌거나 max_chars 를 넘으면 새로 시작한다.
#   5) 글자가 아닌 그림 기호는 guide_symbols 가 읽어 준다: 버튼 화살표(▲▼◀▶)와 본문 속 단계 번호 상자("7단계")는
#      문장의 제자리에 넣는다. 버튼 그림은 조사 앞 빈자리에 넣되, 모양을 적어 둔 3개는 이름("▼(Wi-Fi)", "홈(아이콘)",
#      "Wi-Fi(아이콘)")으로, 그 밖은 "(아이콘)" 으로 표시한다.
#      bands 영역에서 오른쪽 방향 흐름 화살표(▶)는 칸 경계다: 한 줄이면 칸 순서로, 두 줄 이상(표 모양 흐름도)이면
#      줄마다 "칸 → 칸 → 칸" 한 문단으로 읽는다.
#   6) 쪽 맨 아래 색 띠에 흰 글자로 인쇄된 맺음 안내(온라인 사용자 설명서 안내)는 단계 본문이 아니므로 "안내" 절의
#      제 조각으로 낸다. 그 아래의 쪽 번호·저작권·문서 코드 줄만 버린다.
# 알려진 한계: 아이콘은 guide_symbols.KNOWN_ICONS 에 모양을 적어 둔 것만 읽는다. 그 밖의 그림 속 글자와 그림만 있는
#   하위 단계(2-A, 2-B)는 내용이 없다.

GUIDE_STEP_FONT = "BrotherNum"      # 잉크젯 가이드의 단계 번호 상자 글꼴: 글자 a, b, c … 가 1, 2, 3 … 으로 보인다
GUIDE_ARROW_FONT = "ZapfDingbat"    # 모델 목록 → 하위 단계(2-A) 화살표
GUIDE_SYMBOL_FONT = "Wingdings"     # ■ 글머리 (LCD 모델의 경우 등)
GUIDE_HEADING_SIZE = 13.0           # 단계 제목, 제목 없는 큰 제목(간편 설정, 설정 완료 …)
GUIDE_SUBHEADING_SIZE = 11.5        # 굵은 작은 제목(연결이 안 됩니까? …)
GUIDE_COVER_SIZE = 18.0             # 표지 제목
GUIDE_STEP_DIGIT_SIZE = 18.0        # 레이저 가이드의 단계 번호(24pt 숫자 줄)
GUIDE_FOOTER_RATIO = 0.95           # 쪽 높이의 이 비율보다 아래는 쪽 번호·저작권·문서 코드 줄
GUIDE_CLOSING_RATIO = 0.9           # 이 비율보다 아래에 흰 글자로 인쇄된 한글 줄 = 쪽 맨 아래 색 띠의 맺음 안내(문서 공통)
GUIDE_BAND_TEXT_COLOR = 0xFFFFFF    # 색 띠 위 글자색(흰색)
GUIDE_CLOSING_TITLE = "안내"        # 맺음 안내 조각의 절 제목
GUIDE_ROW_GAP = 15.0                # 같은 높이에서 버튼 그림 때문에 끊긴 조각("2." + 본문) 사이 최대 간격(pt)
GUIDE_ROW_OVERLAP = 1.5             # 기호를 붙인 줄은 앞 조각과 이만큼 겹쳐도 같은 줄로 잇는다
GUIDE_ROUTE_GAP = 90.0              # "모델 목록        → 2-B" 처럼 화살표로 시작하는 조각은 더 멀어도 같은 줄
GUIDE_SYMBOL_PREFIX_GAP = 2.5       # 기호 오른쪽 끝에서 이 거리 안에서 시작하는 줄 = 기호가 그 줄의 첫머리
GUIDE_SYMBOL_SUFFIX_GAP = 6.0       # 줄 끝에서 이 거리 안의 기호 = 그 줄의 끝
GUIDE_GROUP_GAP = 40.0              # 같은 단에서 모델 그룹 본문 뒤가 이만큼 비면(그림) 그 뒤는 공통 본문으로 본다
GUIDE_BAND_ROW_GAP = 8.0            # bands 영역 안에서 위/아래로 자를 최소 가로 빈틈
GUIDE_NOISE_RE = re.compile(r"^(?:다음 열에서 계속|KOR?|버전 \S{1,3}|©.*|[A-Z0-9]{9,10}-\d{2})$")
GUIDE_CALLOUT_RE = re.compile(r"^\(?\d{1,2}\)?$")     # 그림 속 번호(1, 2, (1)) · 쪽 번호
GUIDE_SUBSTEP_RE = re.compile(r"^\d{1,2}-[A-Z]$")     # 하위 단계 표시 2-A, 2-B
GUIDE_LABEL_RE = re.compile(r"^■\s*(.+?)\s*:?$")      # ■ LCD 모델의 경우:
GUIDE_ITEM_RE = re.compile(r"^(?:[•■▪]|\d{1,2}\.(?:\s|$))")
GUIDE_SENTENCE_END = (".", ":", "!", "?", ")")
_GUIDE_MODELS = rf"{MODEL_RE}(?:\s*/\s*{MODEL_RE})*"
GUIDE_STEP_SCOPE_RE = re.compile(
    rf"^(?:이 단계는\s*(?P<a>{_GUIDE_MODELS})\s*모델|(?P<b>{_GUIDE_MODELS})\s*모델만\s*이 단계)")
GUIDE_FAMILY_RE = re.compile(r"\((DCP|MFC|HL) 모델의 경우\)")
GUIDE_TITLE_QUALIFIER_RE = re.compile(r"\([^()]*모델[^()]*\)")
GUIDE_NOTE_LABELS = ("참고", "참고:")
# 아이콘 바로 뒤가 조사나 '>' 로 시작하면 그 자리에 명사(버튼 이름)가 빠진 것이다: "(아이콘)를 누릅니다", "(아이콘) > [...]"
GUIDE_ICON_NEXT_RE = re.compile(r"^\s*(?:(?:[을를은는와과]|으로|로|에서)(?=\s|$)|>)")
_STEP_MARK = "\x01"                 # "7단계" 뒤 조사 맞춤용 임시 표시 (본문에는 남지 않는다)


@dataclass
class Box:
    """쪽 위의 글자 줄 하나(또는 이어 붙인 문단·제목)."""
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    text: str
    font: str = ""
    bold: bool = False
    step: int | None = None          # 단계 번호 제목이면 그 번호
    title_x0: float | None = None    # 번호 오른쪽 제목 글자의 시작 x (제목 둘째 줄 판별)
    soft_end: bool = False           # 원래 줄 끝에 띄어쓰기가 있었다 = 낱말 경계에서 줄이 바뀌었다
    col: int = 0                     # 쪽 안의 영역 번호 (columns: 단·띠, bands: 단계 영역)
    col_x0: float = 0.0              # 그 단·영역의 왼쪽 끝 x (단이 바뀌어도 들여쓰기를 비교하려고)
    first_x0: float | None = None    # 문단 첫 줄 x0
    last_x0: float | None = None     # 문단 마지막 줄 x0 / x1 / y0
    last_x1: float | None = None
    last_y0: float | None = None
    lines: int = 1
    closing: bool = False            # 쪽 맨 아래 색 띠의 맺음 안내 문장 (단계 본문이 아니다)

    def __post_init__(self):
        if self.first_x0 is None:
            self.first_x0 = self.x0
        if self.last_x0 is None:
            self.last_x0 = self.x0
        if self.last_x1 is None:
            self.last_x1 = self.x1
        if self.last_y0 is None:
            self.last_y0 = self.y0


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


def reading_order(boxes: list[Box], column_gap: float = 12.0, row_gap: float = GUIDE_BAND_ROW_GAP) -> list[Box]:
    """한 영역 안의 상자를 읽는 순서로 놓는다 (재귀 XY 자르기, 가로 빈틈 먼저).

    1. 영역 전체를 가로지르는 빈 띠(row_gap 이상)가 있으면 위 → 아래로 나눈다.
    2. 없으면 가장 넓은 세로 빈틈(column_gap 이상)에서 왼쪽 → 오른쪽으로 나눈다(작은 단, 흐름도 칸).
    3. 둘 다 없으면 위→아래, 같은 높이(3pt 안)는 왼→오른.
    """
    if len(boxes) <= 1:
        return list(boxes)
    cut = _first_gap([(b.y0, b.y1) for b in boxes], row_gap)
    if cut is not None:
        top = [b for b in boxes if (b.y0 + b.y1) / 2 < cut]
        bottom = [b for b in boxes if (b.y0 + b.y1) / 2 >= cut]
        if top and bottom:
            return reading_order(top, column_gap, row_gap) + reading_order(bottom, column_gap, row_gap)
    cut = _widest_gap([(b.x0, b.x1) for b in boxes], column_gap)
    if cut is not None:
        left = [b for b in boxes if (b.x0 + b.x1) / 2 < cut]
        right = [b for b in boxes if (b.x0 + b.x1) / 2 >= cut]
        if left and right:
            return reading_order(left, column_gap, row_gap) + reading_order(right, column_gap, row_gap)
    return sorted(boxes, key=lambda b: (round(b.y0 / 3), b.x0))


# ---------------------------------------------------------------- 가이드: 줄 읽기

def _is_bold(font: str) -> bool:
    return bool(re.search(r"Bold|,B$|Bo$", font))


def _guide_span_text(span: dict) -> str:
    """글꼴 때문에 다른 글자로 저장된 조각을 보이는 대로 바꾼다. 그림 글꼴의 제어 문자는 뺀다."""
    font, text = span["font"], span["text"]
    if font.startswith(GUIDE_STEP_FONT):
        return "".join(str(ord(ch) - ord("a") + 1) if "a" <= ch <= "z" else ch for ch in text)
    if GUIDE_ARROW_FONT in font and text.strip():
        return "→"
    if font.startswith(GUIDE_SYMBOL_FONT) and text.strip():
        return "■"
    return "".join(" " if ch == "\t" else ch for ch in text
                   if ch == "\t" or unicodedata.category(ch) not in {"Cc", "Co", "Cn"})


def _normalize(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+\)", ")", re.sub(r"\(\s+", "(", text))


def _guide_atoms(line: dict) -> list[list]:
    """줄의 글자를 [x0, x1, 글자] 목록으로. 그림 글꼴 조각(→, ■)은 조각 하나가 한 덩어리다."""
    atoms: list[list] = []
    for span in line["spans"]:
        font = span["font"]
        if GUIDE_ARROW_FONT in font or font.startswith(GUIDE_SYMBOL_FONT):
            atoms.append([span["bbox"][0], span["bbox"][2], _guide_span_text(span)])
        else:
            atoms += [[ch["bbox"][0], ch["bbox"][2], _guide_span_text({"font": font, "text": ch["c"]})]
                      for ch in span["chars"]]
    return atoms


def _symbol_text(sym: Symbol, following: str) -> str:
    """기호를 문장에 넣을 글자. 단계 번호 상자는 "7단계" 로 읽고, 뒤 글이 이미 "단계…" 면 숫자만 넣는다."""
    if sym.kind != "step":
        return sym.text + (" " if sym.kind == "icon" and re.match(r"[\[(A-Za-z0-9]", following) else "")
    return sym.text if following.lstrip().startswith("단계") else f"{sym.text}단계{_STEP_MARK}"


def _attach_symbols(lines: list[dict], symbols: list[Symbol]) -> None:
    """버튼 화살표·단계 번호·아이콘을 글줄의 제자리에 넣는다 (line["atoms"], line["bbox"] 를 고친다).

    - 줄 안의 빈자리(글자 사이)에 있으면 그 x 위치에 넣는다.
    - 기호 바로 오른쪽에서 줄이 시작하면 그 줄의 첫머리, 줄 끝 바로 뒤에 있으면 그 줄의 끝에 붙인다.
    - 글자와 겹치는 그림(그림 속 번호 동그라미 등)은 기호가 아니다.
    - 아이콘은 뒤 글이 조사나 '>' 로 시작해 명사가 빠진 자리일 때만 넣는다(아는 모양이면 이름, 아니면 "(아이콘)").
    """
    for sym in sorted((s for s in symbols if s.kind in {"arrow", "step", "icon"}), key=lambda s: (s.x0, s.y0)):
        rows = [ln for ln in lines if ln["bbox"][1] - 1 <= sym.cy <= ln["bbox"][3] + 1
                and sym.y1 - sym.y0 <= 1.8 * (ln["bbox"][3] - ln["bbox"][1])]
        if any(a[2].strip() and min(a[1], sym.x1) - max(a[0], sym.x0) > 1.0 for ln in rows for a in ln["atoms"]):
            continue
        inside = [ln for ln in rows if ln["bbox"][0] - 0.5 <= sym.x0 and sym.x1 <= ln["bbox"][2] + 0.5]
        after = [ln for ln in rows if -1.0 <= ln["bbox"][0] - sym.x1 <= GUIDE_SYMBOL_PREFIX_GAP]
        before = [ln for ln in rows if -1.0 <= sym.x0 - ln["bbox"][2] <= GUIDE_SYMBOL_SUFFIX_GAP]
        if inside:
            ln = min(inside, key=lambda ln: ln["bbox"][3] - ln["bbox"][1])
            at = next((i for i, a in enumerate(ln["atoms"]) if (a[0] + a[1]) / 2 > sym.cx), len(ln["atoms"]))
            if sym.kind == "icon" and not (any(a[2].strip() for a in ln["atoms"][:at])
                                           and any(a[2].strip() for a in ln["atoms"][at:])):
                continue
        elif after:
            ln = min(after, key=lambda ln: abs(ln["bbox"][0] - sym.x1))
            at = 0
        elif before and sym.kind != "icon":
            ln = min(before, key=lambda ln: abs(sym.x0 - ln["bbox"][2]))
            at = len(ln["atoms"])
        else:
            continue
        following = "".join(a[2] for a in ln["atoms"][at:])
        if sym.kind == "icon" and not inside and not GUIDE_ICON_NEXT_RE.match(following):
            continue
        text = _symbol_text(sym, following)
        if at > 0 and ln["atoms"][at - 1][2].strip():
            text = f" {text}"      # 앞 글자와 붙어 있으면 띄운다("표시되면 ▼을"). 뒤는 조사가 바로 올 수 있어 그대로 둔다
        ln["atoms"].insert(at, [sym.x0, sym.x1, text])
        x0, y0, x1, y1 = ln["bbox"]
        ln["bbox"] = (min(x0, sym.x0), y0, max(x1, sym.x1), y1)
        ln["symbols"] = True


def _finish_step_marks(text: str) -> str:
    """"7단계" 를 넣은 자리 뒤의 조사를 받침 없는 말에 맞춘다(을→를, 으로→로). 임시 표시는 지운다."""
    text = re.sub(rf"{_STEP_MARK}\s*을(?=\s|$)", "를", text)
    text = re.sub(rf"{_STEP_MARK}\s*으로(?=\s|$)", "로", text)
    return text.replace(_STEP_MARK, "")


def guide_lines(page: pymupdf.Page, page_no: int, symbols: list[Symbol] | None = None) -> list[Box]:
    """쪽의 글자 줄. 잡음 줄(쪽 번호·문서 코드·그림 속 번호·아래 여백)은 뺀다.
    쪽 맨 아래 색 띠에 흰 글자로 인쇄된 한글 문장(온라인 사용자 설명서 안내)은 남기고 closing 으로 표시한다.

    잉크젯 가이드: 단계 번호 글꼴로 시작하고 큰 글자가 이어지는 줄은 단계 제목(step)으로 표시한다.
    글자 크기·굵기는 글자 수가 가장 많은 조각을 따른다(번호 "1." 만 큰 줄을 본문으로 보려고).
    symbols(guide_symbols.page_symbols)를 주면 그림으로 인쇄된 버튼 화살표·단계 번호·아이콘을 문장에 넣는다.
    """
    lines = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                span["text"] = "".join(ch["c"] for ch in span["chars"])
            lines.append({"line": line, "bbox": tuple(line["bbox"]), "atoms": _guide_atoms(line), "symbols": False})
    if symbols:
        _attach_symbols(lines, symbols)
    out = []
    bottom = page.rect.height * GUIDE_FOOTER_RATIO
    for entry in lines:
        line = entry["line"]
        parts = [(span, _guide_span_text(span)) for span in line["spans"] if span["text"]]
        raw = "".join(a[2] for a in entry["atoms"])
        text = _finish_step_marks(_normalize(raw))
        visible = [(span, t) for span, t in parts if t.strip()]
        if not text or not visible:
            continue
        x0, y0, x1, y1 = entry["bbox"]
        main = max(visible, key=lambda p: len(p[1].strip()))[0]
        closing = (y0 > page.rect.height * GUIDE_CLOSING_RATIO and main.get("color") == GUIDE_BAND_TEXT_COLOR
                   and bool(re.search(r"[가-힣]", text)))
        if y0 > bottom and not closing:
            continue
        box = Box(page_no, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1), round(main["size"], 1),
                  text, main["font"], _is_bold(main["font"]), soft_end=raw[-1:].isspace(), closing=closing)
        first, rest = visible[0][0], visible[1:]
        if (first["font"].startswith(GUIDE_STEP_FONT) and first["size"] >= 6.5 and rest
                and max(span["size"] for span, _ in rest) >= GUIDE_HEADING_SIZE):
            number = _guide_span_text(first).strip()
            start = next(i for i, (_, t) in enumerate(parts) if t.strip())
            title = _normalize("".join(t for _, t in parts[start + 1:]))
            if number.isdigit() and title:
                box.step, box.text, box.title_x0 = int(number), title, round(rest[0][0]["bbox"][0], 1)
        plain = _normalize("".join(t for _, t in parts))     # 잡음 판정은 기호를 넣기 전 글자로 한다
        if GUIDE_NOISE_RE.match(plain) or (GUIDE_CALLOUT_RE.match(plain) and box.size < GUIDE_STEP_DIGIT_SIZE):
            continue
        out.append(box)
    return out


def _is_model_line(text: str) -> bool:
    """모델 이름만 '/' 로 이은 줄 (끝의 '/' 와 바깥 괄호 허용, 괄호가 짝이 맞아야 함)."""
    t = text.strip()
    if t.count("(") != t.count(")"):
        return False
    t = t.strip("()").strip().rstrip("/").strip()
    return bool(t) and is_model_list(t)


def _is_heading(b: Box) -> bool:
    return b.step is not None or b.size >= GUIDE_HEADING_SIZE


def _is_subheading(b: Box) -> bool:
    if _is_heading(b):
        return False
    return ((b.bold and b.size >= GUIDE_SUBHEADING_SIZE) or bool(GUIDE_SUBSTEP_RE.match(b.text))
            or bool(GUIDE_LABEL_RE.match(b.text)))


def _is_text(b: Box) -> bool:
    return not _is_heading(b) and not _is_subheading(b) and not _is_model_line(b.text)


def _guide_join(prev: Box, nxt: str) -> str:
    """문단 잇기. 원래 줄 끝에 띄어쓰기가 있었으면 띄우고, 없으면 설명서와 같은 규칙(한글-한글은 붙임)."""
    if prev.text in GUIDE_NOTE_LABELS:
        return f"참고: {nxt}"
    if prev.soft_end:
        return f"{prev.text} {nxt}"
    return join_wrapped(prev.text, nxt)


def _absorb(into: Box, b: Box, text: str) -> None:
    into.text = text
    into.x0, into.x1 = min(into.x0, b.x0), max(into.x1, b.x1)
    into.y0, into.y1 = min(into.y0, b.y0), max(into.y1, b.y1)
    into.last_x0, into.last_x1, into.last_y0, into.soft_end = b.x0, b.x1, b.y0, b.soft_end
    into.lines += 1


def _merge_step_titles(boxes: list[Box]) -> list[Box]:
    """단계 번호와 제목을 제목 상자 하나로 합치고, 제목 둘째 줄도 붙인다.

    - 레이저 가이드: 24pt 숫자만 있는 줄 + 그 오른쪽 45pt 안에서 시작하는 큰 글자 줄
    - 잉크젯 가이드: 번호 글꼴로 시작하는 줄(guide_lines 가 step 표시)
    둘째 줄: 바로 아래(줄 간격 1.65배 안)에서 제목 글자와 같은 x 로 시작하는 같은 크기의 줄.
    """
    used: set[int] = set()
    heads: list[Box] = []
    for i, b in enumerate(boxes):
        if b.step is not None:
            heads.append(b)
            used.add(i)
        elif b.text.isdigit() and b.size >= GUIDE_STEP_DIGIT_SIZE:
            titles = [j for j, c in enumerate(boxes) if j != i and j not in used and c.step is None
                      and c.size >= GUIDE_HEADING_SIZE and 0 <= c.x0 - b.x1 <= 45 and b.y0 - 5 <= c.y0 <= b.y1]
            if not titles:
                continue
            j = min(titles, key=lambda j: (boxes[j].y0, boxes[j].x0))
            t = boxes[j]
            heads.append(Box(b.page, b.x0, min(b.y0, t.y0), max(b.x1, t.x1), max(b.y1, t.y1), t.size, t.text,
                             t.font, t.bold, step=int(b.text), title_x0=t.x0, soft_end=t.soft_end,
                             last_y0=t.y0))
            used.update({i, j})
    for h in heads:
        while True:
            more = [j for j, c in enumerate(boxes) if j not in used and c.step is None
                    and abs(c.size - h.size) <= 1.0 and abs(c.x0 - (h.title_x0 or h.x0)) <= 4
                    and 0 < c.y0 - h.last_y0 <= 1.65 * h.size]
            if not more:
                break
            j = min(more, key=lambda j: boxes[j].y0)
            _absorb(h, boxes[j], _guide_join(h, boxes[j].text))
            used.add(j)
    return heads + [b for i, b in enumerate(boxes) if i not in used]


def _merge_model_lines(boxes: list[Box]) -> list[Box]:
    """모델 이름만 있는 줄이 바로 아래로 이어지면(2~3줄 그룹 표시) 한 목록으로 합친다."""
    out: list[Box] = []
    for b in sorted(boxes, key=lambda b: (b.y0, b.x0)):
        if not _is_heading(b) and _is_model_line(b.text):
            prev = next((a for a in reversed(out) if not _is_heading(a) and _is_model_line(a.text)
                         and abs(a.x0 - b.x0) <= 1.5 and abs(a.size - b.size) <= 0.5
                         and 0 < b.y0 - a.last_y0 <= 1.65 * max(a.size, b.size)), None)
            if prev is not None:
                models = parse_model_list(prev.text) + parse_model_list(b.text)
                _absorb(prev, b, " / ".join(dict.fromkeys(models)))
                continue
        out.append(b)
    return out


def _v_overlap(a: Box, b: Box) -> float:
    return min(a.y1, b.y1) - max(a.y0, b.y0)


def _merge_rows(boxes: list[Box]) -> list[Box]:
    """같은 높이에서 버튼 그림·화살표 때문에 끊긴 조각을 왼쪽부터 잇는다.
    예: "2." + "▲ 또는 ▼을 눌러 …", 모델 목록 + "→ 2-B"(화살표 조각은 멀어도 잇는다). 제목 줄은 잇지 않는다."""
    out: list[Box] = []
    for b in sorted(boxes, key=lambda b: (b.x0, b.y0)):
        if not _is_heading(b) and not GUIDE_ITEM_RE.match(b.text) and not re.match(r"^\d+\s", b.text):
            reach = GUIDE_ROUTE_GAP if b.text.startswith("→") else GUIDE_ROW_GAP
            left = [a for a in out if not _is_heading(a) and -GUIDE_ROW_OVERLAP <= b.x0 - a.x1 <= reach
                    and _v_overlap(a, b) >= 0.6 * min(a.y1 - a.y0, b.y1 - b.y0)]
            if left:
                a = min(left, key=lambda a: b.x0 - a.x1)
                longer = a if len(a.text) >= len(b.text) else b
                a.size, a.font, a.bold = longer.size, longer.font, longer.bold
                a.text = f"{a.text} {b.text}"
                a.x1, a.y0, a.y1, a.soft_end = b.x1, min(a.y0, b.y0), max(a.y1, b.y1), b.soft_end
                a.last_x1 = b.x1
                continue
        out.append(b)
    return out


def _continues(a: Box, b: Box) -> bool:
    """b 가 문단 a 의 다음 줄인가. 줄 간격, 글자 크기, 정렬(왼쪽 맞춤·글머리 들여쓰기·가운데 맞춤),
    또는 a 가 문장 중간에서 끝났을 때의 짧은 내어쓰기(아이콘 때문에 첫 줄만 들여 쓴 경우)를 본다."""
    if not _is_text(a) or GUIDE_ITEM_RE.match(b.text):
        return False
    size = max(a.size, b.size)
    if not (0.5 * size <= b.y0 - a.last_y0 <= 1.65 * size) or abs(a.size - b.size) > 1.2:
        return False
    aligned = min(abs(b.x0 - a.last_x0), abs(b.x0 - a.first_x0)) <= 1.5
    indent = bool(GUIDE_ITEM_RE.match(a.text)) and 4 <= b.x0 - a.first_x0 <= 16
    centered = (abs((a.last_x0 + a.last_x1) / 2 - (b.x0 + b.x1) / 2) <= 4
                and a.last_x1 - a.last_x0 < 150 and b.x1 - b.x0 < 150)
    unfinished = (not a.text.endswith(GUIDE_SENTENCE_END) or a.text.endswith("/")
                  or a.text.count("(") > a.text.count(")"))
    return aligned or indent or centered or (unfinished and -20 <= b.x0 - a.last_x0 <= 16)


def _merge_paragraphs(boxes: list[Box]) -> list[Box]:
    """줄을 문단으로 잇는다. 제목·소제목·모델 목록 줄은 따로 둔다(모델 목록이 앞 문장의 괄호 안이면 잇는다)."""
    out: list[Box] = []
    for b in sorted(boxes, key=lambda b: (b.y0, b.x0)):
        if _is_text(b):
            cands = [a for a in out if _continues(a, b)]
            if cands:
                a = min(cands, key=lambda a: (b.y0 - a.last_y0, abs(b.x0 - a.last_x0)))
                _absorb(a, b, _guide_join(a, b.text))
                continue
        out.append(b)
    return out


def _tidy(boxes: list[Box]) -> list[Box]:
    return _merge_paragraphs(_merge_rows(_merge_model_lines(boxes)))


# ---------------------------------------------------------------- 가이드: 배치별 영역

def _center(b: Box) -> tuple[float, float]:
    return (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2


def _column_regions(boxes: list[Box], mid: float, origins: tuple[float, float]) -> list[tuple[list[Box], float]]:
    """columns: 가운데(mid)를 가로지르는 줄은 띠로 따로 두고, 띠 사이 구간마다 왼쪽 단 → 오른쪽 단."""
    def spans(b: Box) -> bool:
        return b.x0 < mid - 4 and b.x1 > mid + 4

    bars = sorted((b for b in boxes if spans(b)), key=lambda b: b.y0)
    rest = []
    for b in sorted((b for b in boxes if not spans(b)), key=lambda b: (b.y0, b.x0)):
        # 띠 문단의 짧은 마지막 줄은 가운데를 넘지 않아도 그 문단의 일부다("… 이 설명서의 6" + "단계로 바로 이동하십시오.")
        bar = next((a for a in bars if _is_text(a) and _is_text(b) and not a.text.endswith(GUIDE_SENTENCE_END)
                    and abs(b.x0 - a.last_x0) <= 1.5 and abs(a.size - b.size) <= 1.2
                    and 0.5 * a.size <= b.y0 - a.last_y0 <= 1.65 * a.size), None)
        if bar is not None:
            _absorb(bar, b, _guide_join(bar, b.text))
        else:
            rest.append(b)
    regions: list[tuple[list[Box], float]] = []
    lower, pending = float("-inf"), []

    def add_bars() -> None:
        if pending:
            regions.append((reading_order(_tidy(pending)), min(b.x0 for b in pending)))
            pending.clear()

    for bar in [*bars, None]:
        upper = _center(bar)[1] if bar is not None else float("inf")
        seg = [b for b in rest if lower <= _center(b)[1] < upper]
        if seg:
            add_bars()
        left = [b for b in seg if _center(b)[0] < mid]
        right = [b for b in seg if _center(b)[0] >= mid]
        for side, origin in ((left, origins[0]), (right, origins[1])):
            if side:
                regions.append((sorted(_tidy(side), key=lambda b: (round(b.y0 / 3), b.x0)), origin))
        if bar is not None:
            pending.append(bar)
            lower = upper
    add_bars()
    return regions


def _cluster(values: list[float], gap: float) -> list[float]:
    """가까운 값끼리 묶어 묶음마다 평균을 돌려준다(오름차순)."""
    groups: list[list[float]] = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= gap:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def _flow_order(boxes: list[Box], connectors: list[Symbol]) -> list[Box]:
    """bands 영역의 읽는 순서. 오른쪽 방향 흐름 화살표(▶)가 있으면 화살표의 x 를 칸 경계로 쓴다.

    - 화살표가 없으면 reading_order (가로 빈틈 먼저) 그대로.
    - 맨 위 화살표 줄부터 본다. 그 화살표들의 x 를 가로지르는 상자(안내 문장, 작은 제목)는 흐름의 위·아래 끝이다.
      위쪽 상자들 → 흐름 → 아래쪽 상자들(다시 같은 방법) 순서로 읽는다.
    - 화살표 줄이 하나면 칸마다 위→아래로 읽는다. 칸 아래 떨어져 있는 참고 글도 그 칸에 속한다.
    - 같은 x 의 화살표 줄이 둘 이상이면 표 모양 흐름도다: 줄마다 "칸 → 칸 → 칸" 한 문단으로 만든다.
      두 줄에 걸친 칸은 두 줄 모두에 넣는다.
    """
    if not boxes:
        return []
    left, right = min(b.x0 for b in boxes), max(b.x1 for b in boxes)
    top, bottom = min(b.y0 for b in boxes), max(b.y1 for b in boxes)
    inside = [c for c in connectors if left <= c.cx <= right and top - 6 <= c.cy <= bottom + 6]
    if not inside:
        return reading_order(boxes)
    row_ys = _cluster([c.cy for c in inside], 8.0)
    first = [c for c in inside if abs(c.cy - row_ys[0]) <= 8.0]
    cuts = _cluster([c.cx for c in first], 4.0)
    rows = [row_ys[0]]
    for y in row_ys[1:]:       # 바로 아래 화살표 줄이 같은 x 에 있으면 같은 흐름도의 다음 줄
        xs = _cluster([c.cx for c in inside if abs(c.cy - y) <= 8.0], 4.0)
        if len(xs) == len(cuts) and all(abs(a - b) <= 4.0 for a, b in zip(xs, cuts)):
            rows.append(y)
        else:
            break

    def crosses(b: Box) -> bool:
        return any(b.x0 < x - 2 and b.x1 > x + 2 for x in cuts)

    ceiling = max((b.y1 for b in boxes if crosses(b) and _center(b)[1] < rows[0]), default=float("-inf"))
    floor = min((b.y0 for b in boxes if crosses(b) and _center(b)[1] > rows[-1]), default=float("inf"))
    above = [b for b in boxes if _center(b)[1] <= ceiling]
    below = [b for b in boxes if _center(b)[1] >= floor]
    taken = {id(b) for b in above + below}
    members = [b for b in boxes if id(b) not in taken]
    columns: list[list[Box]] = [[] for _ in range(len(cuts) + 1)]
    for b in members:
        columns[sum(1 for x in cuts if _center(b)[0] > x)].append(b)
    flow: list[Box] = []
    if len(rows) == 1:
        for column in columns:
            flow += reading_order(column)
    else:
        bounds = [(a + b) / 2 for a, b in zip(rows, rows[1:])]
        edges = [float("-inf"), *bounds, float("inf")]
        for lo, hi in zip(edges, edges[1:]):
            cells = []
            for column in columns:
                cell = [b for b in column if (lo <= _center(b)[1] < hi) or (b.y0 < lo - 2 and b.y1 > lo + 2)
                        or (b.y0 < hi - 2 and b.y1 > hi + 2)]
                if cell:
                    cells.append(reading_order(cell))
            if not cells:
                continue
            every = [b for cell in cells for b in cell]
            flow.append(Box(every[0].page, min(b.x0 for b in every), min(b.y0 for b in every),
                            max(b.x1 for b in every), max(b.y1 for b in every), every[0].size,
                            " → ".join(" / ".join(b.text for b in cell) for cell in cells), every[0].font))
    rest = [c for c in connectors if c.cy > rows[-1] + 8.0]
    return reading_order(above) + flow + _flow_order(below, rest)


def _band_regions(boxes: list[Box], before_first_step: bool,
                  connectors: list[Symbol] | None = None) -> list[tuple[list[Box], float]]:
    """bands: 단계 제목 줄(높이 15pt 안은 같은 띠)마다 가로로 나누고, 같은 띠의 제목은 x 위치로 나눈다.
    첫 단계보다 위의 번호 없는 큰 제목(레이저: 제품 포장 풀기 및 구성품 점검)도 띠 제목으로 본다.
    제목 위쪽(쪽 첫 띠 전)은 표지 또는 앞 쪽에서 이어지는 영역이다."""
    steps = [b for b in boxes if b.step is not None]
    first_step = min((b.y0 for b in steps), default=float("inf"))
    heads = steps + [b for b in boxes if b.step is None and GUIDE_HEADING_SIZE <= b.size < GUIDE_COVER_SIZE
                     and before_first_step and b.y0 < first_step]
    head_ids = {id(h) for h in heads}
    others = [b for b in boxes if id(b) not in head_ids]
    rows: list[list[Box]] = []
    for h in sorted(heads, key=lambda h: (h.y0, h.x0)):
        if rows and abs(h.y0 - rows[-1][0].y0) <= 15:
            rows[-1].append(h)
        else:
            rows.append([h])
    regions: list[tuple[list[Box], float]] = []

    def add(head: Box | None, members: list[Box]) -> None:
        body = _flow_order(_tidy(members), connectors or [])
        items = ([head] if head is not None else []) + body
        if items:
            regions.append((items, min(b.x0 for b in items)))

    top = min(h.y0 for h in rows[0]) - 4 if rows else float("inf")
    add(None, [b for b in others if _center(b)[1] < top])
    for i, row in enumerate(rows):
        y_lo = min(h.y0 for h in row) - 4
        y_hi = min(h.y0 for h in rows[i + 1]) - 4 if i + 1 < len(rows) else float("inf")
        row = sorted(row, key=lambda h: h.x0)
        for j, head in enumerate(row):
            x_lo = head.x0 - 6 if j > 0 else float("-inf")
            x_hi = row[j + 1].x0 - 6 if j + 1 < len(row) else float("inf")
            add(head, [b for b in others if y_lo <= _center(b)[1] < y_hi and x_lo <= _center(b)[0] < x_hi])
    return regions


def guide_flow(pdf: pymupdf.Document, layout: str) -> list[Box]:
    """가이드 전체를 읽는 순서의 상자 목록으로 (제목·소제목·모델 목록·문단)."""
    if layout not in {"columns", "bands"}:
        raise ValueError(f"빠른 설정 가이드 layout 은 columns 또는 bands 여야 합니다: {layout!r}")
    pages = []
    for i in range(pdf.page_count):
        symbols = page_symbols(pdf[i])
        pages.append((pdf[i], _merge_step_titles(guide_lines(pdf[i], i + 1, symbols)),
                      [s for s in symbols if s.kind == "connector"]))
    origins = (0.0, 0.0)
    if layout == "columns":
        mid = pdf[0].rect.width / 2
        side = [b for _, boxes, _ in pages for b in boxes if not (b.x0 < mid - 4 and b.x1 > mid + 4)]
        origins = (min((b.x0 for b in side if _center(b)[0] < mid), default=0.0),
                   min((b.x0 for b in side if _center(b)[0] >= mid), default=mid))
    flow: list[Box] = []
    seen_step = False
    for page, boxes, connectors in pages:
        closing = [b for b in boxes if b.closing]       # 맺음 안내는 단·띠에 넣지 않고 쪽의 마지막 영역으로 둔다
        boxes = [b for b in boxes if not b.closing]
        if layout == "columns":
            regions = _column_regions(boxes, page.rect.width / 2, origins)
        else:
            regions = _band_regions(boxes, before_first_step=not seen_step, connectors=connectors)
        if closing:
            regions.append((_merge_paragraphs(closing), min(b.x0 for b in closing)))
        for number, (items, origin) in enumerate(regions):
            for b in items:
                b.col, b.col_x0 = number, origin
                flow.append(b)
        seen_step = seen_step or any(b.step is not None for b in boxes)
    return flow


# ---------------------------------------------------------------- 가이드: 단계 나누기 → 조각

def _guide_title_models(title: str, targets: list[str]) -> list[str] | None:
    """단계 제목의 모델 한정: "(MFC-T930DW / MFC-T935DW)" → 그 목록, "(MFC 모델의 경우)" → 대상 중 MFC 모델."""
    found = parse_model_list(title)
    if found:
        return found
    family = GUIDE_FAMILY_RE.search(title)
    if family:
        return [m for m in targets if m.startswith(f"{family.group(1)}-")]
    return None


def build_guide_chunks(doc: dict, manifest_entry: dict | None = None, max_chars: int = 500,
                       chunker_version: str = "qsg-0.1", root: Path | None = None) -> tuple[list[dict], dict]:
    """빠른 설정 가이드 1종을 조각 목록으로 만든다 (docs/data_contract.md 2.1절 형식).

    조각 = 한 쪽 안에서 같은 단계·소제목·모델 그룹에 속한 문단들(max_chars 글자까지).
    표지(첫 단계 전)는 "표지" 절로 둔다. 본문이 없는 단계도 제목만으로 조각 하나를 남긴다(단계 번호 질문용).
    """
    root = root or Path(__file__).resolve().parents[2]
    targets = doc["target_models"]
    pdf = pymupdf.open(root / doc["local_path"])
    flow = guide_flow(pdf, doc.get("layout", "columns"))
    me = manifest_entry or {}
    base = {
        "document_id": doc["document_id"], "document_type": doc.get("document_type"), "title": doc.get("title"),
        "source_url": doc.get("source_url"),
        "version": (me.get("server") or {}).get("last_modified") or me.get("sha256", "")[:12],
        "collected_at": me.get("collected_at"), "chunker_version": chunker_version,
    }
    chunks: list[dict] = []
    seq: dict[int, int] = {}
    cur = {"step": None, "title": "표지", "models": None, "page": 1, "chunks": 0, "has_text": False, "cover": True}
    sections = [cur]
    sub: dict | None = None
    group: dict | None = None
    buf: list[str] = []
    buf_page = 0
    note: dict | None = None       # 혼자 선 "참고" 표시: 뒤따르는 문단(모델 그룹이면 그룹마다 첫 문단) 앞에 붙인다

    def emit(page: int, lines: list[str]) -> None:
        seq[page] = seq.get(page, 0) + 1
        title = f"{cur['step']}. {cur['title']}" if cur["step"] is not None else cur["title"]
        path = ["빠른 설정 가이드", title]
        sub_title = sub["title"] if sub else ""
        models = group["models"] if group else None
        head = " > ".join(path + ([sub_title] if sub_title else []))
        if models:
            head += f" [{'/'.join(m for m in models if m in targets) or '/'.join(models)}]"
        body = "\n".join(lines)
        section = Section(page, "", "", cur["title"], cur["models"])
        scope = assign_models(section, models, "\n".join([cur["title"], sub_title, body]), targets)
        if scope["models_source"] == "document_default" and (
                GUIDE_TITLE_QUALIFIER_RE.search(cur["title"]) or "모델" in sub_title):
            scope["models_source"] = "unresolved"  # "(무선 모델)", "LCD 모델의 경우" 처럼 기능으로 한정
        chunks.append({
            "chunk_id": f"{doc['document_id']}:p{page:04d}:{seq[page]:03d}",
            **base,
            "page_pdf": page, "page_pdf_end": page, "page_label": pdf[page - 1].get_label() or str(page),
            "section_path": path, "section_title": title, "subsection": sub_title, "step": cur["step"],
            "chunk_type": "text",
            **scope,
            "text": f"{head}\n{body}" if body else head,
        })
        cur["chunks"] += 1

    def flush() -> None:
        nonlocal buf
        if buf:
            emit(buf_page, buf)
        buf = []

    def end_note() -> None:
        """붙일 문단을 만나지 못한 "참고" 표시는 제 줄로 남긴다(글자를 버리지 않는다)."""
        nonlocal note, buf_page
        if note is not None and not note["used"]:
            if buf and note["page"] != buf_page:
                flush()
            buf.append(note["text"])
            buf_page = note["page"]
        note = None

    def close_section() -> None:
        nonlocal sub, group
        end_note()
        flush()
        if cur["chunks"] == 0 and not cur["cover"]:
            sub = group = None
            emit(cur["page"], [])

    for b in flow:
        if b.closing:      # 쪽 맨 아래 띠의 맺음 안내: 단계에 넣지 않고 제 조각으로 낸다(단계는 그대로 이어진다)
            end_note()
            flush()
            held = (cur, sub, group)
            cur, sub, group = ({"step": None, "title": GUIDE_CLOSING_TITLE, "models": None, "page": b.page,
                                "chunks": 0, "has_text": True, "cover": False}, None, None)
            emit(b.page, [b.text])
            cur, sub, group = held
            continue
        if b.step is not None or (_is_heading(b) and b.size < GUIDE_COVER_SIZE and cur["step"] is None
                                  and not any(s["step"] is not None for s in sections)):
            close_section()
            cur = {"step": b.step, "title": b.text, "models": _guide_title_models(b.text, targets), "page": b.page,
                   "chunks": 0, "has_text": False, "cover": False}
            sections.append(cur)
            sub = group = None
            continue
        if _is_heading(b) and b.size >= GUIDE_COVER_SIZE:
            continue  # 표지 제목 "빠른 설정 가이드" (머리 줄에 이미 있음)
        if _is_heading(b) or _is_subheading(b):
            end_note()
            flush()
            label = GUIDE_LABEL_RE.match(b.text)
            sub = {"title": label.group(1) if label else b.text.rstrip(":").strip(),
                   "label_x0": b.x0 if label else None, "anchor": None}
            group = None
            continue
        if _is_model_line(b.text) and not cur["cover"]:
            flush()
            group = {"models": parse_model_list(b.text), "dx": None, "key": (b.page, b.col), "y1": b.y1}
            continue
        dx = b.x0 - b.col_x0
        if sub is not None:
            if sub["label_x0"] is not None:
                ended = not (sub["label_x0"] - 6 <= b.x0 <= sub["label_x0"] + 40)
            else:
                ended = sub["anchor"] is not None and dx < sub["anchor"] - 10
                if sub["anchor"] is None:
                    sub["anchor"] = dx
            if ended:
                flush()
                sub = group = None
        if group is not None:
            gap = b.y0 - group["y1"] if (b.page, b.col) == group["key"] else 0.0
            if gap >= GUIDE_GROUP_GAP or (group["dx"] is not None and dx < group["dx"] - 3):
                flush()
                group = None
            else:
                if group["dx"] is None:
                    group["dx"] = dx
                group["key"], group["y1"] = (b.page, b.col), b.y1
        if not cur["has_text"] and not cur["cover"]:
            scope = GUIDE_STEP_SCOPE_RE.match(b.text)
            if scope:
                stated = parse_model_list(scope["a"] or scope["b"])
                cur["models"] = [m for m in cur["models"] if m in stated] if cur["models"] else stated
        text = b.text
        if text in GUIDE_NOTE_LABELS:
            end_note()
            note = {"text": text, "page": b.page, "used": False, "group": None}
            continue
        if note is not None:
            if GUIDE_ITEM_RE.match(text):            # 글머리 목록이 이어지면 "참고" 는 목록 위 제 줄
                text, note = f"{note['text']}\n{text}", None
            elif group is None:
                if not note["used"]:
                    text = f"참고: {text}"
                note = None
            elif note["group"] is not group:         # 모델 그룹마다 첫 문단에 붙인다
                text = f"참고: {text}"
                note["used"], note["group"] = True, group
        if buf and (b.page != buf_page or len("\n".join(buf)) + 1 + len(text) > max_chars):
            flush()
        buf.append(text)
        buf_page = b.page
        cur["has_text"] = True
    close_section()

    if not chunks:
        raise ValueError(f"{doc['document_id']}: 생성된 청크가 없습니다. 가이드 PDF의 글자 줄과 layout 설정을 확인하세요.")
    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{doc['document_id']}: chunk_id 가 중복됩니다.")
    stats = {"pages": pdf.page_count, "skipped_front_pages": 0, "tables": 0, "layout": doc.get("layout", "columns"),
             "sections": len(sections), "steps": len({s["step"] for s in sections if s["step"] is not None}),
             "chunks": len(chunks)}
    return chunks, stats
