"""공식 경로용 근거 묶음(small-to-big) 만들기.

검색 결과 순위(retrieved_chunk_ids)는 청크 단위로 그대로 두고, 생성 모델에는 페이지 단위 묶음을 준다.

- diversify_pages(): RRF 결합 순위에서 같은 PDF 쪽의 청크가 상위를 독차지하지 않도록, 쪽마다
  max_per_page 개까지만 앞에 두고 나머지는 뒤로 미룬다(순서 유지). 각 쪽의 첫 청크는 상대 순서가
  바뀌지 않으므로 쪽 단위 Hit@k 는 같거나 좋아지기만 한다.
- build_page_contexts(): final 의 쪽마다 근거 하나를 만든다. 그 쪽의 청크를 읽는 순서대로 놓고,
  검색에 걸린 청크(최대 max_hits_per_page 개)를 중심으로 page_chars 글자까지 넓힌다. 표 행이
  걸리면 같은 표의 안내문·각주(짧은 text 청크)를 먼저 넣는다. 적용 모델이 다른 행에는
  "[적용 모델: …]" 표시를 붙여 모델 구분 근거가 사라지지 않게 한다.
  반환 값은 앵커 청크를 복사하되 생성 본문에 실제로 포함된 원본 청크 ID를
  citation_chunk_ids 에 보존한다. 공식 evidence 는 이 목록을 펼쳐 원본 쪽을 추적한다.
- render_page_context(): 고르기·줄이기가 끝난 근거 묶음의 범위 표시만 RenderOptions 방식으로 다시 쓴다
  (토큰 절약 A안, 2026-11-25). 청크·순서는 그대로다. 표 행 줄을 칸(cells)으로 다시 쓰는 방식
  (table_cells, row_continuation, 2026-11-26)과 표 칸의 각주 번호를 각주 줄과 잇는 방식(footnote_marks,
  footnote_chars, 2026-11-26)도 같은 자리에서 적용한다. footnote_chars 로 같은 쪽 다른 청크의 각주 줄을 더하면 그
  출처 청크를 footnote_chunk_ids 에 적고 인용 목록 뒤에 붙인다(보낸 근거 기록·인용, 2026-11-26 양성용 리뷰 P1).
  절 첫머리 안내의 '먼저 할 일' 문장을 번호 절차 앞에
  '0. (절차 전) …'으로 다시 쓰는 방식(prereq_step, 2026-11-26, 절차 질문만)도 여기서 쓴다.
- parallel_table_rows()·group_tail_chunks()·matching_page_chunks(tiebreak=...)(2026-11-26): 조건별로 나뉜 표의
  같은 이름 행, 모델 묶음 절차의 뒷부분, 점수가 같은 청크의 순서. 모두 스위치를 켤 때만 쓴다(기본값은 지금과 같다).
- 제품 브로슈어 청크(brochures.is_brochure, 2026-11-26, retrieval.include_brochure_documents): 다음 쪽 이어짐·쪽을 넘은
  표 행·앞쪽 표 안내를 쓰지 않고(브로슈어의 절 경로는 '브로슈어 > 사양표' 하나라 6쪽 표와 7쪽 표가 같은 절로 보인다),
  모델을 제한하지 않는 '[브로슈어 기재 모델: …]' 표시를 쓴다. build_page_contexts(drop_ids=…)는 질문 모델이 없는 브로슈어
  청크를 쪽 채움에서 빼고, attach_brochure_notes() 는 마지막 표시 뒤에 행이 가리키는 각주 글을 붙인다.
  끄면 브로슈어 청크가 없으므로 모두 지나간다.

청크 파일(chunks.jsonl)은 바꾸지 않는다. 질의 시점에 같은 쪽 청크를 다시 모으는 방식이다.
설정: configs/official.yaml 의 max_chunks_per_page, context_mode, context_page_chars,
context_hits_per_page, context_hit_depth, context_tag_runs, context_scope_source_names,
context_table_cells, context_row_continuation, context_footnote_marks, context_footnote_chars,
context_parallel_rows, context_group_tail_chars, context_match_tiebreak, context_prereq_step.
"""
from __future__ import annotations

import re
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass

from .brochures import is_brochure
from .generate import EXPLICIT_MODEL_SOURCES
from .models import primary_document

NO_TARGET = "대상 모델 없음(범위 밖 모델 전용)"
# 브로슈어 범위 표시 줄의 머리(_brochure_tag). 꼬리 병합의 낱말 확인(official_pipeline._brochure_tail_picks)이 이 줄을 뺀다.
BROCHURE_TAG_HEAD = "[브로슈어 기재 모델: "
# 표 머리의 적용 범위 안내문. 표가 다음 쪽으로 이어지면 그 쪽 행에도 적용된다.
SCOPE_NOTE_RE = re.compile(r"모델에서 사용할 수 있습니다|모델만 해당|관련 모델")
# 표 아래 각주 조각('주1) …'). 값·조건·모델 제한이 각주에만 있는 경우가 있어 근거 줄이기에서 빼지 않는다.
FOOTNOTE_RE = re.compile(r"(?:^|\n)\s*주\s*\d+\)")
MODEL_CODE = re.compile(r"(?:DCP|MFC|HL)-[A-Z]\d{3,5}[A-Z0-9]*", re.IGNORECASE)
TAG_RUNS = ("off", "neutral")
TABLE_CELLS = ("text", "cells", "labeled")
# 머리글을 알아내지 못한 표의 칸 이름(col1, col2 …). 머리글 이름 칸 행은 청크 글이 이미 '이름: 값' 꼴이다.
POSITIONAL_KEY = re.compile(r"col\d+")
# 열 이름이 될 수 없는 표 값(예·아니요·없음·-).
TABLE_VALUE = re.compile(r"^(?:예|아니요|아니오|yes|no|없음|-|–|—)(?=\s|\(|$)", re.IGNORECASE)
# 열 이름 뒤의 각주·번호 표시('팩스 1', '상단 (1)', '레벨 3'). 이것을 빼고도 숫자가 남으면 열 이름이 아니라 값이다.
CELL_MARK = re.compile(r"(?<!\S)\(?\d\)?(?!\S)")
# 앞쪽 행 마지막 칸 끝의 값 없는 모델 묶음('• (A/B)'). 그 값은 다음 쪽 첫 행에 이어진다(예: 레이저 622→623쪽 사양표 행).
# 글머리('•')가 있어야 한다. 값 뒤에 모델을 적는 칸('값 (A/B)')은 그 칸 안에서 끝난 값이다.
DANGLING_GROUP = re.compile(rf"•\s*\((?:{MODEL_CODE.pattern}\s*/?\s*)+\)$", re.IGNORECASE)
CELL_LABEL_CHARS = 30   # 열 이름·값 칸·이어짐 표시의 행 이름으로 쓰는 칸의 최대 글자 수
# 설정 메뉴 표 장의 이름(설명서마다 다르게 쓴다). 메뉴 이름만 늘어선 표라 같은 이름 행·모델 전용 절 고르기에서 뺀다.
SETTINGS_TABLE_TERMS = ("설정 및 기능 표", "설정 테이블", "설정표")
MATCH_TIEBREAKS = ("position", "subsection")
# 번호 단계가 없는 글 조각(절 첫머리 안내)의 '…전에/먼저 …해야 합니다/하십시오.' 문장(절차 앞에 먼저 할 일)과
# 번호 절차의 첫 단계 줄('1. ') 앞자리.
PREREQ_SENTENCE = re.compile(r"[^.\n]*(?:전에|먼저)[^.\n]{0,80}(?:해야\s*합니다|하십시오)\.")
FIRST_STEP = re.compile(r"(^|\n)(?=1\.\s)")


@dataclass(frozen=True)
class RenderOptions:
    """근거 본문의 표시 방식(토큰 절약 A안 2026-11-25, 표 칸 2026-11-26). 기본값은 지금과 같은 글자를 만든다.

    tag_runs: "off" = 조각마다 범위 표시를 쓴다. "neutral" = 모델을 제한하지 않는 표시(문서 기본값·미확인·
              설정표 대상 모델)는 같은 제목 아래 바로 앞 조각과 같으면 다시 쓰지 않는다. 원문 명시 범위의 표시
              ([적용 모델] 포함)는 조각마다 쓰고, 제목이 바뀌면 첫 조각에 다시 쓴다.
    source_names: False 면 '[범위 근거: 원문 명시]'처럼 영어 출처 이름('(table_cell_models)')을 뺀다.
                  남는 글자는 프롬프트 규칙이 인용하는 표시와 같다.
    table_cells: 표 행 줄. "text" = 청크 글 그대로(빈 칸을 빼고 같은 값을 한 번만 써서 칸 위치가 어긋날 수 있다).
                 "cells" = 칸(cells)에서 다시 쓴다: 칸 위치를 지키고(빈 칸은 빈 자리, 같은 값도 칸마다) 맨 끝 빈 칸만 뺀다.
                 "labeled" = cells + 머리글 행을 알아낸 표(table_row_labels)의 짧은 값 칸에 '열 이름: 값'을 쓴다.
    row_continuation: True 면 쪽이 바뀌며 끊긴 표 행(continued_row)에 '(PDF n쪽 '행 이름' 행에서 이어짐)'을 앞에,
                      앞쪽 행에는 '(PDF n쪽으로 이어짐)'을 뒤에 쓰고, 앞쪽 행 끝의 값 없는 모델 묶음을 이어지는 값 앞에 다시 쓴다.
    footnote_marks: True 면 표 행 칸의 각주 번호('3mm 2')를, 그 번호의 각주 줄이 근거(같은 표 절·소제목)에 있을 때
                    '3mm (주2)'로 쓴다(mark_footnotes). 숫자가 값일 수 있으므로 각주 줄이 없으면 그대로 둔다.
    footnote_chars: 0 보다 크면 보내는 표 행의 각주 번호 가운데 근거에 각주 줄이 없는 것을 같은 쪽·같은 절·소제목의
                    각주 줄로 행 뒤에 더한다(근거 묶음마다 이 글자 수까지, context_footnotes).
    prereq_step: True 면 번호 단계가 없는 글 조각(절 첫머리 안내)의 먼저 할 일 문장(prerequisite_sentence)을, 같은 절의
                 다음 조각이 번호 절차일 때 그 1단계 앞에 '0. (절차 전) <문장>'으로 한 번 더 쓴다. 절차 질문에만 켠다
                 (official_pipeline 이 질문을 보고 정한다).
    """
    tag_runs: str = "off"
    source_names: bool = True
    table_cells: str = "text"
    row_continuation: bool = False
    footnote_marks: bool = False
    footnote_chars: int = 0
    prereq_step: bool = False


DEFAULT_RENDER = RenderOptions()


def scoped_table_rows(page_chunks: list[dict], hits: list[str], targets: list[str], question: str) -> list[str]:
    """마지막 셀이 원문 적용 모델 목록인 행을 질문 모델과 지역 조건으로 고른다."""
    if len(targets) != 1:
        return []
    question_terms = {re.sub(r"(?:에서|용|의)$", "", token) for token in re.findall(r"[가-힣]+", question)}
    hit_order = {cid: rank for rank, cid in enumerate(hits)}
    matches = []
    for chunk in page_chunks:
        cells = chunk.get("cells") or {}
        if chunk.get("chunk_type") != "table_row" or len(cells) < 2:
            continue
        scope = next(reversed(cells.values())) or ""
        qualifiers = re.findall(r"\(([^()]*)\)", scope)
        unqualified = re.sub(r"\([^()]*\)", "", scope)
        models = {model.upper() for model in MODEL_CODE.findall(unqualified)}
        if targets[0] not in models or MODEL_CODE.sub("", unqualified).strip(" /,·\t\r\n"):
            continue
        requested = [qualifier for qualifier in qualifiers
                     if question_terms & set(re.findall(r"[가-힣]+", qualifier.replace("의 경우", "")))]
        if any("제외" in qualifier for qualifier in requested):
            continue
        cid = chunk["chunk_id"]
        matches.append((not requested, hit_order.get(cid, len(hits)), cid))
    return [cid for _, _, cid in sorted(matches)] if len(matches) >= 2 else []


def named_table_rows(page_chunks: list[dict], anchor: dict, question: str) -> list[str]:
    """머리글을 공유하는 표에서 질문에 직접 나온 항목 이름이 있는 행을 찾는다."""
    anchor_cells = anchor.get("cells") or {}
    group = next(iter(anchor_cells.values()), None)
    if not group:
        return []
    rows = []
    for chunk in page_chunks:
        values = list((chunk.get("cells") or {}).values())
        if not values or values[0] != group:
            continue
        names = {word.casefold() for cell in values[1:] if cell and len(cell) <= 24
                 for word in re.findall(r"[가-힣A-Za-z]{2,}", cell)}
        rows.append((chunk["chunk_id"], names))
    counts = Counter(name for _, names in rows for name in names)
    folded_question = question.casefold()
    named = [cid for cid, names in rows if any(counts[name] == 1 and name in folded_question for name in names)]
    if len(anchor_cells) < 3:
        return named
    field = list(anchor_cells.values())[-2]
    subject = set(re.findall(r"[가-힣A-Za-z]{2,}", group.casefold()))
    asked = set(re.findall(r"[가-힣A-Za-z]{2,}", folded_question))
    if not field or len(field.split()) < 2 or field.casefold() not in folded_question or not (asked & subject):
        return named
    models = set(_models(anchor))
    for chunk in page_chunks:
        cells = list((chunk.get("cells") or {}).values())
        if (chunk.get("chunk_type") != "table_row" or len(cells) != len(anchor_cells)
                or not cells[0] or cells[0] == group or cells[-2] != field or _group(chunk) != _group(anchor)
                or models.isdisjoint(_models(chunk))):
            continue
        sibling = set(re.findall(r"[가-힣A-Za-z]{2,}", cells[0].casefold()))
        if asked & (sibling - subject):
            named.append(chunk["chunk_id"])
    return named


def alternative_table_rows(page_chunks: list[dict], anchor: dict, question: str, targets: list[str]) -> list[str]:
    """대체 방법을 묻는 질문에서 같은 표의 다른 방법과 해당 제약 값을 찾는다."""
    anchor_cells = tuple((anchor.get("cells") or {}).values())
    if len(anchor_cells) < 4 or len(targets) != 1:
        return []
    rows = []
    for chunk in page_chunks:
        cells = tuple((chunk.get("cells") or {}).values())
        if (len(cells) == len(anchor_cells) and _group(chunk) == _group(anchor)
                and cells[:2] != anchor_cells[:2] and targets[0] in chunk.get("applicable_models", ())):
            rows.append((chunk["chunk_id"], cells))
    for cid, cells in rows:
        options = [item.strip() for item in (cells[-1] or "").split(",")]
        if not any(len(option.split()) >= 2 and option in question for option in options):
            continue
        limits = [key for key, values in rows if values[:2] == cells[:2] and values[-2] == anchor_cells[-2]]
        return list(dict.fromkeys([cid, *limits]))
    return []


def under_settings_table(section_path) -> bool:
    """절 경로가 설정 메뉴 표 장(SETTINGS_TABLE_TERMS) 아래인가."""
    return any(term in part for part in section_path or () for term in SETTINGS_TABLE_TERMS)


def _filled(cells: list) -> int:
    return sum(1 for value in cells if (value or "").strip())


def parallel_table_rows(page_chunks: list[dict], anchor: dict, limit: int = 2) -> list[str]:
    """조건별로 나뉜 표(같은 쪽·같은 절·같은 적용 모델에서 소제목만 다른 표. 예: 기본 표와 '(… 경우)' 표)에서
    앵커 행과 첫 칸(행 이름)이 같은 다른 소제목의 행을 읽는 순서로 limit 개까지 돌려준다(2026-11-26,
    retrieval.context_parallel_rows). 앵커가 조건 표의 행이면 기본 표의 같은 행도 함께 보여 준다.
    앵커와 후보 모두 칸 셋 이상, 채운 칸 셋 이상이어야 한다(빈 칸뿐인 잘린 행 제외). 설정 메뉴 표의 앵커는 쓰지 않는다."""
    cells = list((anchor.get("cells") or {}).values())
    if (anchor.get("chunk_type") != "table_row" or len(cells) < 3 or _filled(cells) < 3 or not (cells[0] or "").strip()
            or under_settings_table(anchor.get("section_path"))):
        return []
    out = []
    for chunk in page_chunks:
        values = list((chunk.get("cells") or {}).values())
        if (chunk["chunk_id"] == anchor["chunk_id"] or chunk.get("chunk_type") != "table_row"
                or len(values) < 3 or _filled(values) < 3 or values[0] != cells[0]
                or chunk.get("section_path") != anchor.get("section_path")
                or (chunk.get("subsection") or "") == (anchor.get("subsection") or "")
                or set(_models(chunk)) != set(_models(anchor))):
            continue
        out.append(chunk["chunk_id"])
    return out[:limit]


def page_of(chunk: dict) -> tuple[str, int]:
    return (chunk["document_id"], int(chunk["page_pdf"]))


def diversify_pages(fused: list[dict], by_id: dict, max_per_page: int) -> list[dict]:
    """쪽마다 max_per_page 개까지만 앞에 둔다. 0 이하면 그대로 돌려준다."""
    if not max_per_page or max_per_page < 1:
        return list(fused)
    head, tail, seen = [], [], Counter()
    for item in fused:
        key = page_of(by_id[item["chunk_id"]])
        if seen[key] < max_per_page:
            head.append(item)
            seen[key] += 1
        else:
            tail.append(item)
    return head + tail


class PageIndex:
    """(문서, 쪽) → 그 쪽의 청크(읽는 순서). chunks.jsonl 의 순서가 읽는 순서다."""

    def __init__(self, chunks: list[dict]):
        self.pos = {c["chunk_id"]: i for i, c in enumerate(chunks)}
        self.pages: dict[tuple[str, int], list[dict]] = defaultdict(list)
        # (문서, 단계 번호) → 그 단계에서 모델 묶음별로 나뉜 조각(읽는 순서). 빠른 설정 가이드 조각에만 step 이 있다.
        self.variants: dict[tuple[str, int], list[dict]] = defaultdict(list)
        self.tables: dict[tuple[str, int], list[dict]] = {}   # 쪽 → 위치 칸 표 묶음(page_tables 가 채우는 캐시)
        for c in chunks:
            self.pages[page_of(c)].append(c)
            if c.get("step") is not None and c.get("models_source") == "model_group":
                self.variants[(c.get("document_id"), c["step"])].append(c)


def _heading(c: dict) -> str:
    return (c.get("text") or "").split("\n", 1)[0]


def _body(c: dict) -> str:
    parts = (c.get("text") or "").split("\n", 1)
    return parts[1] if len(parts) > 1 else parts[0]


def _group(c: dict) -> tuple:
    return (tuple(c.get("section_path") or []), c.get("subsection") or "")


def _models(c: dict) -> tuple[str, ...]:
    return tuple(c.get("applicable_models") or [])


def _tag(models: tuple[str, ...]) -> str:
    return f"[적용 모델: {', '.join(models) if models else NO_TARGET}]"


def _brochure_tag(c: dict) -> str:
    """브로슈어 조각의 범위 표시(2026-11-26). 표의 모델 열은 그 브로슈어에 실린 모델일 뿐이라 모델을 제한하지 않는다.
    조각 파일의 범위가 '미확인'(unresolved)이면 그렇게 적는다."""
    models = ", ".join(_models(c)) or NO_TARGET
    if c.get("brochure_models_source") == "unresolved":
        models += " (모델 범위 미확정)"
    return f"{BROCHURE_TAG_HEAD}{models}; 다른 모델 미지원 근거 아님]"


def _settings_section_scope(c: dict) -> bool:
    if c.get("models_source") != "section_related_models":
        return False
    section = " ".join(c.get("section_path") or [])
    heading = _heading(c)
    return any(term in section or term in heading for term in SETTINGS_TABLE_TERMS)


def _scope_tag(c: dict, source_names: bool = True) -> str:
    source = c.get("models_source")
    label = "원문 명시" if source in EXPLICIT_MODEL_SOURCES else "문서 기본값" if source == "document_default" else "미확인"
    return f"[범위 근거: {label} ({source or 'unknown'})]" if source_names else f"[범위 근거: {label}]"


def _cost(c: dict) -> int:
    return len(_body(c)) + 1


# ---------------------------------------------------------------- 표 행을 칸으로 다시 쓰기 (2026-11-26)
# 청크 글의 표 행 줄은 빈 칸을 빼고 같은 값을 한 번만 쓴다(ingest.table_items). 그래서 머리글 행과 값 행의 칸 수가
# 달라져 어떤 열의 값을 옆 열의 값으로 읽는 일이 생긴다(예: 잉크젯 60쪽 7칸 표). 아래 함수는 청크의 cells 로
# 칸 위치를 지킨 행 줄을 만든다. 청크 파일·근거 고르기·인용은 바꾸지 않고 보낼 글에만 쓴다.

def _positional(c: dict) -> bool:
    """칸 이름이 col1, col2 … 인 표 행(ingest 가 머리글을 못 알아낸 표)."""
    cells = c.get("cells") or {}
    return c.get("chunk_type") == "table_row" and bool(cells) and all(POSITIONAL_KEY.fullmatch(k) for k in cells)


def _name_cell(value: str) -> bool:
    """열 이름으로 볼 수 있는 칸: 짧고 글자가 있으며, 각주 번호 말고는 숫자·글머리·메뉴 괄호·쉼표·모델명·표 값이 없다."""
    if (len(value) > CELL_LABEL_CHARS or any(mark in value for mark in "•[],") or MODEL_CODE.search(value)
            or TABLE_VALUE.match(value)):
        return False
    rest = CELL_MARK.sub("", value)
    return not re.search(r"\d", rest) and bool(re.search(r"[가-힣A-Za-z]", rest))


def _header_block(rows: list[dict]) -> tuple[int, list[str] | None]:
    """표 맨 위 머리글의 줄 수와 칸별 열 이름. 채운 칸이 하나뿐인 표 제목 줄('… 경우')은 건너뛴다. 첫 칸이 같은
    머리글 줄이 바로 이어지면(위아래 두 줄 머리글) 아래 줄 이름을 쓰고 아래 줄이 빈 칸은 위 줄 이름으로 채운다.
    채운 칸이 둘 이상이고 모두 열 이름 같은 줄이 없으면 머리글 없음 (0, None)."""
    header, i = None, 0
    while i < len(rows):
        values = list(rows[i]["cells"].values())
        filled = [v for v in values if v]
        if len(filled) >= 2 and all(_name_cell(v) for v in filled) and (
                header is None or filled[0] == next(v for v in header if v)):
            header = values if header is None else [v or h for v, h in zip(values, header)]
        elif header is not None or len(filled) > 1:
            break
        i += 1
    return (i, header) if header else (0, None)


def page_tables(index: "PageIndex", key: tuple[str, int]) -> list[dict]:
    """쪽 안의 위치 칸 표: 같은 절·소제목·칸 수의 표 행이 다른 조각 없이 이어지는 묶음.
    {"shape": (절, 칸 수), "rows": [...], "header_rows": 머리글 줄 수, "header": 열 이름 | None}. 쪽마다 한 번 만든다."""
    if key not in index.tables:
        tables, run = [], None
        for c in index.pages.get(key, []):
            shape = (_group(c), len(c["cells"])) if _positional(c) else None
            if shape is None:
                run = None
            elif run is not None and run["shape"] == shape:
                run["rows"].append(c)
            else:
                run = {"shape": shape, "rows": [c]}
                tables.append(run)
        for table in tables:
            table["header_rows"], table["header"] = _header_block(table["rows"])
        index.tables[key] = tables
    return index.tables[key]


def _first_of_group(c: dict, index: "PageIndex", page_shift: int) -> dict | None:
    """c 와 같은 문서·절·소제목인, page_shift 쪽 옮긴 쪽의 첫 조각(page_shift=0 이면 c 의 쪽)."""
    doc, page = page_of(c)
    return next((x for x in index.pages.get((doc, page + page_shift), []) if _group(x) == _group(c)), None)


def _last_of_group(c: dict, index: "PageIndex", page_shift: int) -> dict | None:
    doc, page = page_of(c)
    return next((x for x in reversed(index.pages.get((doc, page + page_shift), [])) if _group(x) == _group(c)), None)


def _table_header(table: dict, key: tuple[str, int], index: "PageIndex", pages_back: int = 3) -> list[str] | None:
    """표의 열 이름. 이 쪽에 머리글이 없어도 표가 이 쪽 그 절의 첫 조각에서 시작하고, 앞쪽에서 그 절의 마지막
    조각까지 이어진 같은 칸 수의 표가 있으면 그 표의 머리글을 쓴다(머리글을 다시 찍지 않고 쪽을 넘긴 표)."""
    if table["header"] is not None or pages_back <= 0:
        return table["header"]
    first = table["rows"][0]
    if (_first_of_group(first, index, 0) or {}).get("chunk_id") != first["chunk_id"]:
        return None
    last = _last_of_group(first, index, -1)
    prev_key = (key[0], key[1] - 1)
    previous = next((t for t in page_tables(index, prev_key)
                     if last is not None and t["rows"][-1]["chunk_id"] == last["chunk_id"]), None)
    if previous is None or previous["shape"] != table["shape"]:
        return None
    return _table_header(previous, prev_key, index, pages_back - 1)


def table_row_labels(c: dict, index: "PageIndex") -> list[str] | None:
    """labeled 방식에서 값 행의 칸마다 붙일 열 이름. 머리글을 알아낸 표의 머리글 아래 행만 붙인다.
    칸이 셋 이하이거나 열 이름이 셋 미만인 표('항목 | 값', '항목 | 세부 항목 | 값' 사양표)와 값 행 대부분에 메뉴
    이름('[…]')으로 시작하는 칸이 있는 설정 메뉴 표(레벨별 메뉴 경로)는 지금 글로도 읽히므로 붙이지 않는다(토큰 절약).
    가운데 빈 칸(옆 칸과 합친 칸)이나 머리글 이름을 그대로 옮겨 적은 칸이 있는 행도 칸과 열이 맞는지 알 수 없으므로
    붙이지 않는다(칸 위치만 지킨다)."""
    key = page_of(c)
    for table in page_tables(index, key):
        ids = [row["chunk_id"] for row in table["rows"]]
        if c["chunk_id"] not in ids:
            continue
        header = _table_header(table, key, index)
        if (not header or ids.index(c["chunk_id"]) < table["header_rows"] or len(header) < 4
                or sum(1 for h in header if h) < 3):
            return None
        data = table["rows"][table["header_rows"]:]
        menus = sum(any(v.startswith(("[", "([")) for v in row["cells"].values()) for row in data)
        values = list(c["cells"].values())
        last = max((i for i, value in enumerate(values) if value), default=0)
        merged = any(not values[i] for i in range(last)) or any(v and v == h for v, h in zip(values[1:], header[1:]))
        return None if 2 * menus > len(data) or merged else header
    return None


def _labeled(value: str, name: str, column: int, mark=str) -> str:
    """값 칸에 열 이름을 붙인다. 첫 칸(행 이름), 빈 칸, 이름 없는 열, 긴 값, 메뉴 이름('[…]')은 그대로 둔다.
    mark(각주 번호 쓰기)는 붙일지 정한 뒤 이름과 값에 쓴다(붙이는 칸은 원래 값의 길이로 정한다)."""
    if column == 0 or not value or not name or len(value) > CELL_LABEL_CHARS or value.startswith("["):
        return mark(value)
    return f"{mark(name)}: {mark(value)}"


# ---------------------------------------------------------------- 표 행의 각주 번호 (2026-11-26)
# 표 칸의 각주 번호는 값·이름 뒤에 한 칸 띄운 한 자리 숫자다('3mm 2', '예 2', '팩스 1', '광택지 2, Photo 2',
# '다용도 용지함 3 (…)', '길이 1:', 'Windows 10 Pro 4 5'). 생성 모델이 이 숫자를 값의 일부로 읽거나 건너뛰어
# 각주에만 있는 조건·모델 제한을 놓쳤다(F25-06·F25-04 등). 그 번호의 각주 줄('주2) …')이 보내는 근거에 있을 때만
# 번호를 '(주2)'로 써서 각주와 잇는다. 각주 줄이 없으면 숫자를 그대로 둔다(값인 숫자일 수 있다).
FOOTNOTE_MARKS = re.compile(r"(?<=\S) ((?:[1-9] )*[1-9])(?=$|, |:| (?!in\b))")   # '2 in 1'(모아 찍기)의 2는 값
# 앞말이 수량 낱말이거나 한 자리 숫자·쉼표 붙은 숫자면 그 숫자는 값이다('최대 6', '약 1', 그림 속 번호 '0 1 2 3 4',
# 'N in 1, 2 in 1').
VALUE_BEFORE_MARK = re.compile(r"최대|최소|약|x|×|in|\d|\d+,")
NOTE_LINE = re.compile(r"\s*주\s*([1-9])\)")


def footnote_lines(c: dict) -> dict[str, str]:
    """청크 글의 각주 줄('주N) …'): 번호 → 줄(같은 번호는 처음 줄)."""
    out: dict[str, str] = {}
    for line in (c.get("text") or "").split("\n"):
        m = NOTE_LINE.match(line)
        if m:
            out.setdefault(m[1], line)
    return out


def _mark_runs(text: str) -> list[tuple[re.Match, list[str]]]:
    """칸 글에서 각주 번호로 볼 수 있는 숫자 묶음과 번호들. 여러 번호는 커지는 순서일 때만('4 5'; '1 2 1 2' 같은
    그림 속 순서는 아님), 앞말이 수량 낱말·한 자리 숫자·쉼표 붙은 숫자(VALUE_BEFORE_MARK)면 뺀다."""
    runs = []
    for m in FOOTNOTE_MARKS.finditer(text):
        digits = m[1].split(" ")
        if (not VALUE_BEFORE_MARK.fullmatch(text[:m.start()].rsplit(" ", 1)[-1])
                and all(int(a) < int(b) for a, b in zip(digits, digits[1:]))):
            runs.append((m, digits))
    return runs


def mark_footnotes(text: str, numbers) -> str:
    """칸 글의 각주 번호 묶음을 '(주N)'으로 쓴다. 묶음의 번호마다 각주 줄이 근거에 있을 때만(numbers) 바꾼다."""
    out, end = [], 0
    for m, digits in _mark_runs(text):
        if all(d in numbers for d in digits):
            out += [text[end:m.start()], " ", " ".join(f"(주{d})" for d in digits)]
            end = m.end()
    return "".join(out) + text[end:] if out else text


class FootnoteNotes(dict):
    """context_footnotes 결과. 값은 예전과 같은 두 칸 (각주 줄이 근거에 있는 번호, 더할 각주 줄)이다.
    sources 는 행 청크 ID → 더할 각주 줄마다 그 줄을 준 청크(footnote_lines 를 준 같은 쪽 청크)의 ID 다(줄과 같은 순서,
    줄 하나에 출처 하나). 다른 청크에서 더한 줄은 보낸 근거이므로 그 출처를 보낸 근거 기록과 인용에 넣는다(2026-11-26,
    양성용 리뷰 P1, footnote_sources·render_page_context)."""

    def __init__(self, entries=(), sources: dict[str, list[str]] | None = None):
        super().__init__(entries)
        self.sources: dict[str, list[str]] = dict(sources or {})


def context_footnotes(chunks: list[dict], index: "PageIndex", render: RenderOptions,
                      page: tuple | None = None) -> FootnoteNotes:
    """근거 묶음(chunks: 보내는 청크 전부)의 표 행마다 (각주 줄이 근거에 있는 번호, 더할 각주 줄).
    번호는 그 행과 같은 문서·절·소제목인 묶음 안 청크(행 자신 포함)의 각주 줄 번호다. 다른 표의 같은 번호는 쓰지 않는다.
    render.footnote_chars > 0 이면 행의 각주 번호 가운데 묶음에 각주 줄이 없는 것은 같은 쪽·같은 절·소제목 청크의
    그 각주 줄을 행 뒤에 더한다(행 순서대로, 묶음마다 그 글자 수까지, 같은 줄은 한 번). page 를 주면 그 쪽의 행에만
    더한다(다음 쪽 이어짐 조각은 한 줄로 이어 쓰므로 줄을 끼우면 뒤 조각이 각주 줄에 붙는다).
    더한 줄마다 그 줄을 준 청크 ID 를 결과의 sources 에 같은 순서로 둔다(FootnoteNotes)."""
    have: dict[tuple, dict[str, str]] = defaultdict(dict)
    for c in chunks:
        for n, line in footnote_lines(c).items():
            have[(c.get("document_id"), _group(c))].setdefault(n, line)
    rows = [c for c in chunks if c.get("chunk_type") == "table_row"]
    extra: dict[str, list[str]] = defaultdict(list)
    origin: dict[str, list[str]] = defaultdict(list)   # 더한 줄마다 그 줄을 준 청크 ID (extra 와 같은 순서)
    used = 0
    if render.footnote_chars > 0:
        for c in rows:
            if page is not None and page_of(c) != page:
                continue
            known = have[(c.get("document_id"), _group(c))]
            marks = dict.fromkeys(n for cell in (c.get("cells") or {}).values()
                                  for _, digits in _mark_runs(cell or "") for n in digits)
            missing = [n for n in marks if n not in known]
            if not missing:
                continue
            here = [(x["chunk_id"], footnote_lines(x))
                    for x in index.pages.get(page_of(c), []) if _group(x) == _group(c)]
            for n in missing:
                source, line = next(((cid, notes[n]) for cid, notes in here if n in notes), (None, None))
                if line and used + len(line) + 1 <= render.footnote_chars:
                    known[n] = line
                    extra[c["chunk_id"]].append(line)
                    origin[c["chunk_id"]].append(source)
                    used += len(line) + 1
    return FootnoteNotes(
        {c["chunk_id"]: (set(have[(c.get("document_id"), _group(c))]), extra.get(c["chunk_id"], [])) for c in rows},
        origin)


def footnote_sources(written, sent_ids=()) -> list[str]:
    """보낸 글에 실제로 쓴 더한 각주 줄의 출처 청크 ID(written: 쓴 순서 = 행 순서 → 줄 순서)를 한 번씩 돌려준다.
    글이 이미 보내진 청크(sent_ids: 행 자신, 근거 묶음의 context_chunk_ids)는 새 출처가 아니므로 뺀다."""
    sent = set(sent_ids)
    return [cid for cid in dict.fromkeys(written) if cid and cid not in sent]


def continued_row(c: dict, index: "PageIndex") -> dict | None:
    """c 가 앞쪽 마지막 표 행이 쪽을 넘어 이어진 행이면 그 앞쪽 행을 돌려준다.
    c 가 이 쪽에서 그 절의 첫 조각이고 앞쪽 그 절의 마지막 조각이 표 행이며, c 의 첫 칸(행 이름)이 비었거나 앞쪽 행과
    같고, 앞쪽 행이 채운 이름 칸이 c 에서 비었거나(칸 수가 다르면 c 의 첫 칸이 비었거나) 앞쪽 행이 값 없는 모델
    묶음('• (A/B)')으로 끝날 때다. 첫 칸에 다른 이름이 있으면 가운데 칸이 비어도 새 행이다('새 항목 | | 값')."""
    if (c.get("chunk_type") != "table_row" or is_brochure(c)
            or (_first_of_group(c, index, 0) or {}).get("chunk_id") != c["chunk_id"]):
        return None   # 브로슈어 표는 쪽마다 따로다(6쪽 DCP-T730DW 표, 7쪽 DCP-T830DW·MFC-T930DW 표)
    previous = _last_of_group(c, index, -1)
    if previous is None or previous.get("chunk_type") != "table_row":
        return None
    mine, theirs = list((c.get("cells") or {}).values()), list((previous.get("cells") or {}).values())
    last = max((i for i, value in enumerate(mine) if value), default=0)
    if last == 0 or not theirs or mine[0] not in ("", theirs[0]):
        return None
    if len(mine) == len(theirs):
        gap = any(not mine[i] and theirs[i] for i in range(last))
    else:
        gap = not mine[0]
    dangling = DANGLING_GROUP.search(next((v for v in reversed(theirs) if v), ""))
    return previous if gap or dangling else None


def continuing_row(c: dict, index: "PageIndex") -> dict | None:
    """c(표 행)가 다음 쪽으로 이어지면 그 이어지는 행(다음 쪽에서 그 절의 첫 조각이고 continued_row 가 c 인 행), 아니면 None."""
    following = _first_of_group(c, index, 1)
    if following is not None and (continued_row(following, index) or {}).get("chunk_id") == c["chunk_id"]:
        return following
    return None


def _continues_next_page(c: dict, index: "PageIndex") -> bool:
    return continuing_row(c, index) is not None


def table_row_line(c: dict, index: "PageIndex", render: RenderOptions, numbers=None) -> str:
    """표 행 청크의 행 줄(본문 첫 줄)을 render 방식으로 만든다. text 방식이고 이어짐 표시·각주 번호 쓰기가 없으면
    원래 줄 그대로다. render.footnote_marks 면 각주 줄이 근거에 있는 번호(numbers, 없으면 이 청크의 각주 줄 번호)를
    칸마다 '(주N)'으로 쓴다(mark_footnotes)."""
    line = _body(c).split("\n", 1)[0]
    cells = c.get("cells") or {}
    if c.get("chunk_type") != "table_row" or not cells:
        return line
    names, values = list(cells), list(cells.values())
    if numbers is None:
        numbers = set(footnote_lines(c))
    mark = (lambda text: mark_footnotes(text, numbers)) if render.footnote_marks else str
    note = suffix = ""
    if render.row_continuation:
        previous = continued_row(c, index)
        if previous is not None:
            theirs = list(previous["cells"].values())
            last = max(i for i, value in enumerate(values) if value)
            if len(theirs) == len(values):
                gaps = [theirs[i] for i in range(last) if not values[i] and theirs[i]]
            else:
                gaps = [v for v in theirs[:1] if v]
            name = mark(next((v for v in gaps[:1] if len(v) <= CELL_LABEL_CHARS and re.search(r"[가-힣A-Za-z]", v)), ""))
            note = f"(PDF {previous['page_pdf']}쪽 '{name}' 행에서 이어짐) " if name else f"(PDF {previous['page_pdf']}쪽 행에서 이어짐) "
            group = DANGLING_GROUP.search(next((v for v in reversed(theirs) if v), ""))
            if group:   # 앞쪽 행 끝의 모델 묶음에 이 값이 이어진다
                values[last] = f"{group[0]} {values[last]}"
        if _continues_next_page(c, index):
            suffix = f" (PDF {c['page_pdf'] + 1}쪽으로 이어짐)"
    if _positional(c) and render.table_cells in ("cells", "labeled"):
        labels = table_row_labels(c, index) if render.table_cells == "labeled" else None
        parts = [_labeled(v, labels[i], i, mark) if labels else mark(v) for i, v in enumerate(values)]
        while parts and not parts[-1]:
            parts.pop()   # 맨 끝 빈 칸은 뒤 칸의 위치를 바꾸지 않으므로 뺀다
        line = re.sub(r"\|  (?=\|)", "| ", " | ".join(parts)).strip()   # 가운데 빈 칸은 빈 자리('| |')로 남긴다
    else:
        values = [mark(v) for v in values]
        if note or suffix or values != list(cells.values()):
            line = (" | ".join(v for v in dict.fromkeys(values) if v) if _positional(c)
                    else " | ".join(f"{h}: {v}" for h, v in zip(names, values) if v))   # ingest 의 행 줄 만들기와 같다
    return note + line + suffix


def rewrites_rows(render: RenderOptions) -> bool:
    return (render.table_cells != "text" or render.row_continuation or render.footnote_marks
            or render.footnote_chars > 0)


def _table_body(c: dict, index: "PageIndex | None", render: RenderOptions, footnotes: dict | None = None,
                added: list | None = None) -> str:
    """조각 본문. 표 행이고 render 가 표 행을 다시 쓰면 첫 줄(행 줄)만 바꾸고 각주 줄은 그대로 둔다.
    footnotes(context_footnotes 결과)가 있으면 그 행의 근거 각주 번호로 번호를 쓰고, 더할 각주 줄을 행 뒤에 붙인다.
    added(목록)를 주면 행 뒤에 붙인 각주 줄마다 그 줄을 준 청크 ID 를 줄 순서대로 더한다(FootnoteNotes.sources).
    붙인 줄은 돌려주는 본문의 마지막 줄들이다."""
    body = _body(c)
    if index is None or c.get("chunk_type") != "table_row" or not rewrites_rows(render):
        return body
    numbers, extra = (footnotes or {}).get(c["chunk_id"], (None, []))
    if added is not None and extra:
        added.extend(getattr(footnotes, "sources", {}).get(c["chunk_id"], []))
    _, newline, notes = body.partition("\n")
    return table_row_line(c, index, render, numbers) + newline + notes + "".join(f"\n{line}" for line in extra)


def table_row_text_with_sources(c: dict, index: "PageIndex", render: RenderOptions) -> tuple[str, list[str]]:
    """table_row_text 의 글과, 그 글에 행 뒤로 더한 같은 쪽 다른 청크 각주 줄의 출처 청크 ID(줄 순서, 한 번씩, 행 자신 뺌).
    출처는 보낸 근거다(표 직답 확인 호출이 기록·인용에 쓴다, 2026-11-26 양성용 리뷰 P1)."""
    text = c.get("text") or ""
    if "\n" not in text:
        return text, []
    added: list[str] = []
    body = _table_body(c, index, render, context_footnotes([c], index, render), added)
    return f"{_heading(c)}\n{body}", footnote_sources(added, [c["chunk_id"]])


def table_row_text(c: dict, index: "PageIndex", render: RenderOptions) -> str:
    """청크 글 전체(제목 줄 + 본문)에서 표 행 줄만 render 방식으로 바꾼 글. 표 직답·표 사실 확인 호출용.
    각주 번호는 이 청크의 각주 줄로만 잇고, 더할 각주 줄은 같은 쪽·같은 절에서 찾는다(context_footnotes).
    더한 줄의 출처 청크 ID 가 필요하면 table_row_text_with_sources 를 쓴다."""
    return table_row_text_with_sources(c, index, render)[0]


def select_members(hit_ids: list[str], page_chunks: list[dict], page_chars: int, notes_chars: int = 300) -> list[dict]:
    """hit는 항상 넣고 표 안내·각주와 가까운 청크를 page_chars 소프트 목표까지 넣는다.

    검색 hit 자체, 렌더링 태그와 다른 쪽에서 가져온 범위 안내는 목표를 초과할 수 있다.
    """
    by_id = {c["chunk_id"]: c for c in page_chunks}
    order = {c["chunk_id"]: i for i, c in enumerate(page_chunks)}
    hits = [h for h in dict.fromkeys(hit_ids) if h in by_id]
    chosen = list(hits)
    used = sum(_cost(by_id[h]) for h in hits)
    hit_groups = {_group(by_id[h]) for h in hits if by_id[h].get("chunk_type") == "table_row"}
    notes = [c for c in page_chunks if c["chunk_id"] not in chosen and c.get("chunk_type") == "text"
             and _group(c) in hit_groups and len(c.get("text") or "") <= notes_chars]
    for c in notes:
        if used + _cost(c) <= page_chars:
            chosen.append(c["chunk_id"])
            used += _cost(c)
    centers = [order[h] for h in hits] or [0]
    rest = sorted((c for c in page_chunks if c["chunk_id"] not in chosen),
                  key=lambda c: (min(abs(order[c["chunk_id"]] - x) for x in centers), order[c["chunk_id"]]))
    for c in rest:
        if used + _cost(c) <= page_chars:
            chosen.append(c["chunk_id"])
            used += _cost(c)
    return sorted((by_id[i] for i in chosen), key=lambda c: order[c["chunk_id"]])


def carried_scope_notes(hit_ids: list[str], key: tuple[str, int], index: "PageIndex", by_id: dict,
                        back_pages: int = 2) -> list[dict]:
    """표 행 hit 의 표(같은 절·소제목)가 앞쪽에서 시작했으면, 앞쪽에 있는 범위 안내문(짧은 text 청크)을 가져온다.
    예: 레이저 PDF 626쪽 팩스 사양 행 ← 625쪽 '이 기능은 MFC 모델에서 사용할 수 있습니다.'"""
    doc, page = key
    groups = {_group(by_id[h]) for h in hit_ids if h in by_id and by_id[h].get("chunk_type") == "table_row"
              and not is_brochure(by_id[h])}   # 브로슈어 각주는 attach_brochure_notes 가 붙인다
    out = []
    for g in groups:
        for back in range(1, back_pages + 1):
            prev = [c for c in index.pages.get((doc, page - back), []) if _group(c) == g]
            if not prev:
                break
            out = [c for c in prev if c.get("chunk_type") == "text" and len(c.get("text") or "") <= 300
                   and SCOPE_NOTE_RE.search(_body(c))] + out
    return out


def render_members(members: list[dict], render: RenderOptions = DEFAULT_RENDER,
                   index: "PageIndex | None" = None, footnotes: dict | None = None,
                   note_sources: list | None = None) -> tuple[str, tuple[str, ...], str | None]:
    """읽는 순서의 본문, 머리 적용 모델(글자 수 기준 다수), 그 models_source. render: 표시 방식.
    index(쪽 색인)가 있으면 표 행 줄을 render.table_cells·row_continuation 방식으로 쓴다(머리글·앞뒤 쪽 행을 찾는 데 쓴다).
    footnotes(context_footnotes 결과)는 표 행의 각주 번호 쓰기·각주 줄 더하기에 쓴다.
    note_sources(목록)를 주면, 행 뒤에 더한 각주 줄 가운데 실제로 쓴 줄의 출처 청크 ID 를 쓴 순서대로 더한다. 같은 각주
    줄은 한 번만 쓰므로, 앞에서 이미 쓴 줄과 같아 빠진 줄의 출처는 넣지 않는다(render_page_context 의 보낸 근거 기록용)."""
    weight: Counter = Counter()
    source: dict[tuple, str | None] = {}
    for c in members:
        weight[_models(c)] += _cost(c)
        source.setdefault(_models(c), c.get("models_source"))
    header = weight.most_common(1)[0][0] if weight else ()
    lines, last_heading, last_tags, seen_notes = [], None, None, set()
    last_brochure_tag = None   # 브로슈어 표시는 바로 앞 브로슈어 조각과 같으면 다시 쓰지 않는다(제목이 바뀌어도)
    prereq = None   # (절 경로, 먼저 할 일 문장): 같은 절의 다음 조각이 번호 절차이면 1단계 앞에 쓴다(render.prereq_step)
    for c in members:
        h = _heading(c)
        if h != last_heading:
            lines.append(h)
            last_heading, last_tags = h, None   # 제목이 바뀌면 첫 조각에 범위 표시를 다시 쓴다
        body = _body(c) if "\n" in (c.get("text") or "") else ""
        if not body:
            continue
        added: list[str] = []   # 이 행 뒤에 더한 각주 줄의 출처(줄 순서). 더한 줄은 본문의 마지막 줄들이다.
        body = _table_body(c, index, render, footnotes, added)
        if render.prereq_step:
            path = tuple(c.get("section_path") or ())
            if prereq and prereq[0] == path:
                sentence = prereq[1]
                if c.get("chunk_type") == "text" and FIRST_STEP.search(body):
                    body = FIRST_STEP.sub(lambda m: f"{m[1]}0. (절차 전) {sentence}\n", body, count=1)
                prereq = None   # 같은 절의 다음 조각에만 쓴다(번호 절차가 아니면 버린다)
            sentence = prerequisite_sentence(c)
            if sentence:
                prereq = (path, sentence)
        restricting = False
        if is_brochure(c):
            tag = _brochure_tag(c)
            tags = [] if tag == last_brochure_tag else [tag]
            last_brochure_tag = tag
        elif _settings_section_scope(c):
            models = ", ".join(_models(c)) or NO_TARGET
            tags = [f"[설정표 대상 모델: {models}; 개별 기능 지원 목록 아님]"]
        else:
            tags = [_scope_tag(c, render.source_names)]
            restricting = c.get("models_source") in EXPLICIT_MODEL_SOURCES
            if restricting:
                if c.get("chunk_type") == "table_row":
                    body = f"{_tag(_models(c))} {body}"
                else:
                    tags.append(_tag(_models(c)))
        # neutral: 모델을 제한하지 않는 표시는 같은 제목 아래 바로 앞 조각의 표시와 같으면 다시 쓰지 않는다.
        if not (render.tag_runs == "neutral" and not restricting and tags == last_tags):
            lines.extend(tags)
        last_tags = tags
        out = []
        body_lines = body.split("\n")
        first_added = len(body_lines) - len(added)
        for i, line in enumerate(body_lines):
            if line.startswith("주") and ")" in line[:4]:
                if line in seen_notes:
                    continue
                seen_notes.add(line)
            if note_sources is not None and i >= first_added:
                note_sources.append(added[i - first_added])   # 실제로 쓴 더한 각주 줄의 출처
            out.append(line)
        lines.extend(out)
    return "\n".join(x for x in lines if x), header, source.get(header)


def prerequisite_sentence(c: dict) -> str | None:
    """번호 단계가 없는 글 조각(절 첫머리 안내)에서 절차 앞에 먼저 할 일을 말하는 첫 문장(PREREQ_SENTENCE, 원문 그대로).
    글머리('•')로 시작하는 문장(선택 사항 목록)과 '하려면'이 든 문장(다른 목적의 조건)은 쓰지 않는다."""
    if c.get("chunk_type") != "text" or "\n" not in (c.get("text") or ""):
        return None
    body = _body(c)
    if FIRST_STEP.search(body):
        return None
    for m in PREREQ_SENTENCE.finditer(body):
        sentence = m[0].strip()
        if not sentence.startswith("•") and "하려면" not in sentence:
            return sentence
    return None


def page_hits(fused: list[dict], by_id: dict, depth: int = 50) -> dict[tuple[str, int], list[str]]:
    """원래 RRF 순위(쪽 분산 전) 상위 depth 개에서 쪽마다 걸린 청크 ID (순위 순)."""
    hits: OrderedDict = OrderedDict()
    for item in fused[:depth]:
        c = by_id[item["chunk_id"]]
        hits.setdefault(page_of(c), []).append(c["chunk_id"])
    return hits


def asked_model_variants(c: dict, targets, index: "PageIndex") -> list[dict]:
    """빠른 설정 가이드는 한 단계 안에서 모델 묶음마다 조작이 다르다(예: 13단계의 DCP 묶음과 MFC 묶음).
    c 가 질문 모델이 하나도 없는 묶음의 조각이고 같은 단계에 질문 모델용 묶음이 따로 있으면 그 조각들을 읽는 순서로 돌려준다.
    설명서 조각, 질문 모델이 들어 있는 묶음, 질문 모델용 묶음이 없는 단계(그 단계가 일부 모델 전용)는 빈 목록이다."""
    if not targets or c.get("step") is None or c.get("models_source") != "model_group":
        return []
    document = c.get("document_id")
    if primary_document(document) == document or set(targets) & set(_models(c)):
        return []
    return [v for v in index.variants.get((document, c["step"]), ()) if set(targets) & set(_models(v))]


def continuation_chunks(anchor: dict, key: tuple[str, int], index: "PageIndex", limit_chars: int,
                        targets=()) -> list[dict]:
    """근거 쪽의 절이 다음 쪽 첫 부분으로 이어지면(같은 절 경로) 그 이어지는 청크를 limit_chars 까지 돌려준다.
    여러 쪽에 걸친 절차·표에서 뒤쪽 단계가 빠지는 일을 막는다. targets(질문 모델)가 있으면 가이드의 다른 모델
    묶음 조각은 건너뛰어, 다음 쪽에 있는 질문 모델용 묶음이 글자 수 한도에 밀려 빠지지 않게 한다."""
    if limit_chars <= 0 or is_brochure(anchor):   # 브로슈어는 6쪽 표와 7쪽 표가 같은 절 경로다(이어지는 절 아님)
        return []
    doc, page = key
    section = tuple(anchor.get("section_path") or [])
    out, used = [], 0
    for c in index.pages.get((doc, page + 1), []):
        if tuple(c.get("section_path") or []) != section:
            break  # 다음 쪽이 다른 절로 시작하거나 같은 절이 끝나면 멈춘다
        if asked_model_variants(c, targets, index):
            continue
        if out and used + _cost(c) > limit_chars:
            break
        out.append(c)
        used += _cost(c)
    return out


def _continued(c: dict, anchor: dict, render: RenderOptions = DEFAULT_RENDER, index: "PageIndex | None" = None,
               footnotes: dict | None = None) -> str:
    """다음 쪽에서 이어 붙이는 조각의 본문. 빠른 설정 가이드는 한 단계 안에서 모델 그룹이 바뀌므로, 근거 조각과
    적용 모델이 다르면 표시를 붙인다. 설명서 조각은 기존 그대로다(바꾸려면 따로 측정한다).
    index 가 있으면 표 행 줄은 render 방식으로 쓴다(render_members 와 같다)."""
    body = _table_body(c, index, render, footnotes)
    document = c.get("document_id")
    if primary_document(document) != document and _models(c) != _models(anchor):   # 보조 문서(가이드) 조각만
        return f"{_tag(_models(c))} {body}"
    return body


def build_page_contexts(final: list[dict], by_id: dict, index: PageIndex, page_chars: int = 800,
                        max_hits_per_page: int = 3, notes_chars: int = 300,
                        carry_scope_notes: bool = True, keep_hit_groups: bool = False,
                        continuation_chars: int = 0, top_pages: int = 0, top_page_chars: int = 0,
                        variant_models=(), drop_ids=frozenset()) -> list[dict]:
    """final 의 순서대로 쪽마다 근거 하나. item["page_hits"](같은 쪽의 다른 검색 hit)가 있으면 함께
    중심으로 삼는다. 같은 쪽이 final 에 여러 번 있으면 처음 것 하나로 합친다.
    continuation_chars > 0 이면 같은 절이 다음 쪽으로 이어질 때 그 앞부분을 덧붙인다(다음 쪽이 따로 근거로 오지 않을 때만).
    variant_models(질문 모델)가 있으면 빠른 설정 가이드의 다른 모델 묶음 조각을 같은 단계의 질문 모델용 묶음 조각으로
    바꾼다(asked_model_variants). 질문 모델용 묶음이 다른 쪽에 있으면 그 쪽이 근거가 된다.
    drop_ids(2026-11-26): 브로슈어 쪽에서 hit·채움으로 쓰지 않을 청크(질문 모델이 하나도 없는 브로슈어 청크). 다른 쪽에는
    쓰지 않는다(빈 집합이면 지금과 같다)."""
    contexts, done = [], set()
    anchors = []
    for item in final:
        anchor = by_id[item["chunk_id"]]
        own = asked_model_variants(anchor, variant_models, index)
        anchors.append(own[0] if own else anchor)
    final_pages = {page_of(anchor) for anchor in anchors}
    for item, anchor in zip(final, anchors):
        key = page_of(anchor)
        if key in done:
            continue
        done.add(key)
        hits = [anchor["chunk_id"]] + [h for h in item.get("page_hits") or [] if h != anchor["chunk_id"]]
        page_chunks = index.pages[key]
        if drop_ids and is_brochure(anchor):
            # 같은 쪽의 다른 모델 열 행(예: DCP-T830DW 질문에 6쪽 DCP-T730DW 행)이 채움으로 들어오지 않게 한다.
            if anchor["chunk_id"] in drop_ids:
                continue
            hits = [h for h in hits if h not in drop_ids]
            page_chunks = [c for c in page_chunks if c["chunk_id"] not in drop_ids]
        # 다른 모델 묶음에 걸린 hit 는 같은 쪽의 질문 모델용 묶음 조각으로 바꾼다(같은 쪽에 없으면 뺀다).
        if variant_models:
            swapped = []
            for h in hits:
                own = asked_model_variants(by_id[h], variant_models, index) if h in by_id else []
                swapped.extend([v["chunk_id"] for v in own if page_of(v) == key] if own else [h])
            hits = list(dict.fromkeys(swapped))
        hit_limit = max(max_hits_per_page, item.get("required_context_hits", 0))
        selected_hits = hits[:hit_limit]
        # 상위 top_pages 개 쪽은 top_page_chars 까지 깊게(절차 뒷단계·각주가 잘리지 않게), 나머지는 page_chars 로 얕게.
        budget = top_page_chars if top_pages and len(contexts) < top_pages and top_page_chars > page_chars else page_chars
        members = select_members(selected_hits, page_chunks, budget, notes_chars)
        if keep_hit_groups:
            hit_groups = {_group(c) for c in members if c["chunk_id"] in selected_hits}
            if hit_groups:
                members = [c for c in members if _group(c) in hit_groups]
        if variant_models:   # 글자 수를 채우려고 딸려 온 다른 모델 묶음 조각도 같은 쪽의 질문 모델용 조각으로 바꾼다
            kept = {}
            for c in members:
                own = asked_model_variants(c, variant_models, index)
                for v in ([v for v in own if page_of(v) == key] if own else [c]):
                    kept[v["chunk_id"]] = v
            members = sorted(kept.values(), key=lambda c: index.pos[c["chunk_id"]])
        text, header, source = render_members(members)
        carried = carried_scope_notes(selected_hits, key, index, by_id) if carry_scope_notes else []
        if carried:
            lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}" for c in carried]
            text = "\n".join(dict.fromkeys(lead)) + "\n" + text
        following = []
        if (key[0], key[1] + 1) not in final_pages:
            following = continuation_chunks(anchor, key, index, continuation_chars, variant_models)
        if following:
            text += f"\n(같은 절이 PDF {key[1] + 1}쪽으로 이어짐) " + " ".join(_continued(c, anchor) for c in following)
            carried = carried + following
        contexts.append({
            **anchor,
            "text": text,
            "applicable_models": list(header),
            "models_source": source,
            "anchor_applicable_models": anchor.get("applicable_models", []),
            "anchor_models_source": anchor.get("models_source"),
            "context_chunk_ids": [c["chunk_id"] for c in members] + [c["chunk_id"] for c in carried],
            "citation_chunk_ids": list(dict.fromkeys(
                [anchor["chunk_id"]]
                + [c["chunk_id"] for c in members if c["chunk_id"] != anchor["chunk_id"]]
                + [c["chunk_id"] for c in carried]
            )),
        })
    return contexts


def group_tail_chunks(context: dict, index: "PageIndex", models, limit_chars: int) -> list[dict]:
    """근거 묶음에 든 모델 묶음 글 조각(models_source=model_group, 질문 모델 포함) 바로 뒤에 같은 쪽·같은 절·같은 모델
    묶음의 글 조각(참고·특수한 경우·안 될 때 조치)이 이어지는데 묶음에 없으면, 그 조각들을 읽는 순서로 limit_chars 까지
    돌려준다(2026-11-26, retrieval.context_group_tail_chars). 다른 모델 묶음·다른 절·표 행이 나오면 멈춘다.
    쪽 글자 수 목표(context_page_chars) 때문에 한 모델 묶음 절차의 뒷부분이 잘리는 일을 막는다. 설명서(주 문서) 쪽만
    다룬다(빠른 설정 가이드의 모델 묶음은 asked_model_variants 가 따로 바꾼다)."""
    document = context.get("document_id")
    if limit_chars <= 0 or not models or primary_document(document) != document:
        return []
    page = index.pages.get(page_of(context), [])
    have = set(context.get("context_chunk_ids") or [])
    asked = set(models)

    def grouped(c: dict) -> bool:
        return c.get("chunk_type") == "text" and c.get("models_source") == "model_group"

    out, used, taken = [], 0, set()
    for i, first in enumerate(page):
        if first["chunk_id"] not in have or not grouped(first) or not asked & set(_models(first)):
            continue
        for c in page[i + 1:]:
            if (not grouped(c) or c.get("section_path") != first.get("section_path")
                    or set(_models(c)) != set(_models(first))):
                break
            if c["chunk_id"] in have or c["chunk_id"] in taken:
                continue
            if used + _cost(c) > limit_chars:
                break
            out.append(c)
            taken.add(c["chunk_id"])
            used += _cost(c)
    return sorted(out, key=lambda c: index.pos[c["chunk_id"]])


def _literal_pattern(term: str) -> re.Pattern:
    """묶은 이름(소문자, 공백 한 칸)을 찾는 식. 질문이 띄어 쓴 자리는 붙여 써도 맞고(설명서 글의 띄어쓰기가 고르지 않다),
    붙여 쓴 자리는 붙여 쓴 글자만 맞는다. 영문·숫자로 시작·끝나면 더 긴 영문·숫자 낱말의 일부는 맞지 않는다('ok' ≠ 'book')."""
    body = r"\s*".join(map(re.escape, term.split()))
    head = r"(?<![a-z0-9])" if term[0].isascii() and term[0].isalnum() else ""
    tail = r"(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else ""
    return re.compile(head + body + tail)


def matching_page_chunks(context: dict, index: "PageIndex", words: list[str], limit_chars: int = 250,
                         literals: list[str] | tuple = (), tiebreak: str = "position") -> list[dict]:
    """같은 쪽에서 근거 묶음에 빠진 청크 가운데 질문과 맞는 것을 limit_chars 까지 고른다(2026-11-25 실험).

    근거 묶음은 쪽 안에서 위치 순서로 글자 수 한도까지 담기 때문에, 질문과 맞는 표 행이 쪽 뒤쪽에 있으면 빠진다
    (예: 원격 명령 표의 '98 | 3 팩스만' 행, F25-14). 낱말마다 그 쪽에서 몇 개 청크에 나오는지 세어
    드문 낱말일수록 높게 점수를 매긴다(1/쪽 안 등장 청크 수의 합, 쪽의 절반 넘게 나오는 낱말 제외). 서로 다른 질문 낱말 2개 이상, 점수 1 이상인
    청크만 고른다. 빠른 설정 가이드 쪽은 근거에 든 마지막 단계 다음 단계들을 순서대로 고른다.

    literals(2026-11-26, retrieval.context_match_literals): 질문이 대괄호·따옴표로 묶어 옮긴 이름(textproc.quoted_terms).
    조사·어미를 떼지 않은 통째 글자로 찾아(_literal_pattern) 낱말과 같이 드문 정도(1/쪽 안 등장 청크 수, 쪽의 절반 넘게
    나오면 뺌)로 센다. 낱말 수로는 하나다(그 이름 안에 든 질문 낱말은 따로 세지 않는다). 다만 원래 센 낱말 수보다 줄이지
    않는다('[확대 축소]' 행의 '확대'·'축소'는 그대로 두 낱말). query_words() 는 '[팩스만]'을
    '팩스'로 줄이는데 '팩스'는 그 쪽 청크 절반 넘게 나와 점수에서 빠지므로, 그 이름의 표 행(laser_ko:p0206:015)이
    점수 1에 못 미쳐 빠졌다(F25-14). 쪽에서 한 청크에만 나오는 이름은 그것만으로 점수 1이다.
    이름 덕분에만 맞는 청크는 낱말로 맞는 청크를 다 고른 뒤 남은 글자 수 안에서 더한다. 그래서 켜도 지금 고르는 청크는
    그대로이고 더해지기만 한다.

    tiebreak(2026-11-26, retrieval.context_match_tiebreak): 점수가 같은 청크의 순서. "position" = 쪽 안 위치 순서
    (지금과 같음). "subsection" = 근거 묶음에 이미 든 청크와 소제목·종류(표 행/글)가 같은 청크 먼저, 그다음 위치 순서
    (글자 수 한도 때문에 같은 점수의 다른 표 행이 근거 표의 행을 밀어내지 않게).
    """
    words = list(dict.fromkeys(w.casefold() for w in words if len(w) >= 2))
    document = context.get("document_id")
    if not words or limit_chars <= 0:
        return []
    key = page_of(context)
    have = set(context.get("context_chunk_ids") or [])
    page = index.pages.get(key, [])
    if primary_document(document) != document:
        # 빠른 설정 가이드: 단계 조각이 짧고 순서가 답이다(F25-24 포장 풀기 → 용지 → 전원). 근거에 든 마지막 단계
        # 다음 단계들을 같은 쪽에서 이어 붙인다. 다른 모델 묶음 조각(model_group)은 넣지 않는다.
        last = max((c.get("step") or 0 for c in page if c["chunk_id"] in have), default=0)
        out, used = [], 0
        for c in page:
            if (c["chunk_id"] in have or c.get("step") is None or c["step"] <= last
                    or c.get("models_source") == "model_group"):
                continue
            if used + len(_body(c)) > limit_chars:
                break
            out.append(c)
            used += len(_body(c))
        return out
    texts = {c["chunk_id"]: (c.get("text") or "").casefold() for c in page}
    df = {w: sum(1 for t in texts.values() if w in t) for w in words}
    patterns = {q: _literal_pattern(q) for q in dict.fromkeys(" ".join(q.split()).casefold() for q in literals) if q}
    ldf = {q: sum(1 for t in texts.values() if p.search(t)) for q, p in patterns.items()}
    scored, named = [], []
    for c in page:
        if c["chunk_id"] in have:
            continue
        found = [w for w in words if df[w] and w in texts[c["chunk_id"]]]
        # 쪽의 절반 넘는 청크에 나오는 낱말(예: 원격 명령 표의 '원격'·'명령')은 행을 가려 주지 못하므로 점수에서 뺀다.
        score = sum(1 / df[w] for w in found if df[w] * 2 <= len(page))
        if len(found) >= 2 and score >= 1:
            scored.append((score, c))
            continue
        quoted = [q for q, p in patterns.items() if ldf[q] * 2 <= len(page) and p.search(texts[c["chunk_id"]])]
        if quoted:
            rest = [w for w in found if not any(w in q for q in quoted)] + quoted
            score += sum(1 / ldf[q] for q in quoted)
            if max(len(found), len(rest)) >= 2 and score >= 1:
                named.append((score, c))
    near = ({(c.get("subsection") or "", c.get("chunk_type")) for c in page if c["chunk_id"] in have}
            if tiebreak == "subsection" else None)

    def order(item: tuple) -> tuple:
        score, c = item
        if near is None:
            return (-score, index.pos[c["chunk_id"]])
        return (-score, (c.get("subsection") or "", c.get("chunk_type")) not in near, index.pos[c["chunk_id"]])
    for group in (scored, named):
        group.sort(key=order)
    out, used = [], 0
    for _, c in scored + named:   # 이름 덕분에만 맞는 청크(named)는 남은 글자 수 안에서만 더한다
        cost = len(_body(c))
        if used + cost > limit_chars:
            continue
        out.append(c)
        used += cost
    return sorted(out, key=lambda c: index.pos[c["chunk_id"]])


def prune_page_context(context: dict, by_id: dict, words: list[str], extra: list[dict] | tuple = (),
                       prune: bool = True) -> dict:
    """질문과 겹치지 않는 같은 쪽 청크를 뺀 근거 묶음(토큰 절약, 2026-11-25 실험).

    RECOMP(Xu et al., 2023)·LongLLMLingua(Jiang et al., ACL 2024)의 '질문 관련 정보만 남기기'를 단순화했다.
    청크(표 행·문단·절차) 단위로만 빼므로 한 절차나 한 행이 중간에 잘리지 않는다.
    남기는 것: 묶음의 중심 청크, 질문 내용어가 하나라도 들어 있는 청크, 범위 안내문(SCOPE_NOTE_RE),
    앞쪽에서 이어지는 표의 범위 안내. 다음 쪽 이어짐은 질문과 겹칠 때만 남긴다.
    빠른 설정 가이드(보조 문서) 쪽은 줄이지 않는다.
    extra(matching_page_chunks 결과, 같은 쪽 청크)는 쪽 순서대로 끼워 넣는다. prune=False 면 기존 청크는 빼지 않는다.
    """
    words = [w.casefold() for w in words if len(w) >= 2]
    ids = context.get("context_chunk_ids") or []
    if not words or not ids:
        return context
    key = page_of(context)
    added = [c for c in extra if page_of(c) == key and c["chunk_id"] not in set(ids)]
    document = context.get("document_id")
    if primary_document(document) != document:
        # 빠른 설정 가이드 쪽은 짧은 단계 절차라 단계를 빼면 순서가 끊긴다(모델 묶음 바꾸기도 이미 끝난 상태).
        # 빼지 않고, 이어지는 단계(extra)만 더한다.
        prune = False
    if not prune and not added:
        return context
    members = [by_id[i] for i in ids if i in by_id and page_of(by_id[i]) == key]
    if added:
        members = sorted(members + added, key=lambda c: c["chunk_id"])   # 쪽 안 순서(청크 번호)대로 끼워 넣는다
    others = [by_id[i] for i in ids if i in by_id and page_of(by_id[i]) != key]
    added_ids = {c["chunk_id"] for c in added}

    def hits(c: dict) -> bool:
        text = (c.get("text") or "").casefold()
        return any(w in text for w in words)

    anchor = context.get("chunk_id")
    keep = set()
    header_open = False
    for c in members:
        matched = c["chunk_id"] == anchor or hits(c)
        if not prune or c["chunk_id"] in added_ids or matched or (c.get("chunk_type") == "text"
                       and (SCOPE_NOTE_RE.search(_body(c)) or FOOTNOTE_RE.search(_body(c)))):
            keep.add(c["chunk_id"])
        if c.get("chunk_type") != "table_row":
            header_open = False
        elif header_open:
            keep.add(c["chunk_id"])
        elif matched and not re.search(r"\d", _body(c)):
            # 숫자 없는 표 행(표 제목·열 이름 행)이 질문과 겹치면 뒤에 이어지는 값 행도 남긴다. 값 행에는 열 이름이 없다
            # (예: '대략적인 수명 (페이지 출력량)' 열 이름 행 뒤의 '약 15,000페이지' 행). 다음 글 조각이 나오면 멈춘다.
            header_open = True
    kept = [c for c in members if c["chunk_id"] in keep]
    carried = [c for c in others if c["page_pdf"] < key[1]]
    following = [c for c in others if c["page_pdf"] > key[1] and (hits(c) or not prune)]
    if not added and len(kept) == len(members) and len(following) == len(others) - len(carried):
        return context
    text, header, source = render_members(kept)
    if carried:
        lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}" for c in carried]
        text = "\n".join(dict.fromkeys(lead)) + "\n" + text
    if following:
        anchor_chunk = by_id.get(anchor) or context
        text += f"\n(같은 절이 PDF {key[1] + 1}쪽으로 이어짐) " + " ".join(_continued(c, anchor_chunk) for c in following)
    kept_ids = [c["chunk_id"] for c in kept] + [c["chunk_id"] for c in carried + following]
    return {
        **context,
        "text": text,
        "applicable_models": list(header) if kept else context.get("applicable_models", []),
        "models_source": source if kept else context.get("models_source"),
        "context_chunk_ids": kept_ids,
        "citation_chunk_ids": [cid for cid in [*context.get("citation_chunk_ids", kept_ids), *(c["chunk_id"] for c in added)]
                               if cid in set(kept_ids)] or kept_ids,
        "pruned_from": len(ids),
    }


def trim_page_context(context: dict, by_id: dict, words: list[str], limit_chars: int) -> dict:
    """근거 수 늘리기로 뒤에 더한 근거를 짧게 보낸다(2026-11-26, retrieval.context_budget_extra_chars).

    중심 청크(검색 hit)는 늘 남긴다. 같은 쪽의 다른 청크는 범위 안내문·각주 글 조각, 그다음 질문 내용어가 든 청크 순으로
    limit_chars(본문 글자 수) 안에서만 남기고 쪽 순서대로 쓴다. 질문 내용어가 없는 청크와 다음 쪽 이어짐은 뺀다.
    앞쪽에서 이어지는 표의 범위 안내는 남긴다. 빠른 설정 가이드(보조 문서) 쪽은 단계가 끊기므로 줄이지 않는다.
    limit_chars 가 0 이하이면 그대로 돌려준다."""
    ids = context.get("context_chunk_ids") or []
    document = context.get("document_id")
    if limit_chars <= 0 or not ids or primary_document(document) != document:
        return context
    key = page_of(context)
    words = [w.casefold() for w in words if len(w) >= 2]
    members = [by_id[i] for i in ids if i in by_id and page_of(by_id[i]) == key]
    carried = [by_id[i] for i in ids if i in by_id and page_of(by_id[i]) != key and by_id[i]["page_pdf"] < key[1]]
    if not members:
        return context
    anchor = context.get("chunk_id")
    if all(c["chunk_id"] != anchor for c in members):
        anchor = members[0]["chunk_id"]

    def priority(c: dict) -> int | None:
        if c["chunk_id"] == anchor:
            return 0
        if c.get("chunk_type") == "text" and (SCOPE_NOTE_RE.search(_body(c)) or FOOTNOTE_RE.search(_body(c))):
            return 1
        text = (c.get("text") or "").casefold()
        return 2 if any(w in text for w in words) else None

    ranked = sorted((p, n) for n, c in enumerate(members) if (p := priority(c)) is not None)
    keep, used = set(), 0
    for p, n in ranked:
        c = members[n]
        if p == 0 or used + _cost(c) <= limit_chars:
            keep.add(c["chunk_id"])
            used += _cost(c)
    kept = [c for c in members if c["chunk_id"] in keep]
    kept_ids = [c["chunk_id"] for c in kept] + [c["chunk_id"] for c in carried]
    if kept_ids == list(ids):
        return context
    text, header, source = render_members(kept)
    if carried:
        lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}" for c in carried]
        text = "\n".join(dict.fromkeys(lead)) + "\n" + text
    return {
        **context,
        "text": text,
        "applicable_models": list(header),
        "models_source": source,
        "context_chunk_ids": kept_ids,
        "citation_chunk_ids": [cid for cid in context.get("citation_chunk_ids", kept_ids) if cid in set(kept_ids)]
                              or kept_ids,
        "trimmed_from": len(ids),
    }


def render_page_context(context: dict, by_id: dict, render: RenderOptions, index: "PageIndex | None" = None) -> dict:
    """근거 묶음 글을 render 방식의 표시로 다시 쓴다(토큰 절약 A안 2026-11-25, 표 칸 2026-11-26).

    근거 고르기(_budget_context_indices 는 근거 글의 낱말을 센다)·줄이기가 기본 표시로 끝난 뒤에 부르므로 고르는
    결과는 바뀌지 않는다. 청크(context_chunk_ids)·순서는 그대로 두고 글만 build_page_contexts·
    prune_page_context 와 같은 짜임(앞쪽 표의 범위 안내 + 같은 쪽 조각 + 다음 쪽 이어짐)으로 다시 만든다(인용 목록은
    아래 인용 규칙의 각주 출처만 뒤에 붙는다).
    DEFAULT_RENDER 로 부르면 원래 글과 같다. 쪽 묶음이 아닌 근거(청크 그대로·표 사실)는 그대로 돌려준다.
    다만 index 가 있고 render 가 표 행을 다시 쓰면, 청크 글 그대로인 표 행 근거(표 사실 확인)는 행 줄만 바꾼다.
    표 행의 각주 번호는 이 묶음에 든 청크 전부(앞쪽 안내·다음 쪽 이어짐 포함)의 각주 줄로 잇고, 빠진 각주 줄은 이 쪽
    행에만 더한다(context_footnotes).

    인용 규칙(2026-11-26, 양성용 리뷰 P1): 같은 쪽 다른 청크에서 더한 각주 줄은 보낸 근거다. 그 줄을 실제로 썼으면 출처
    청크 ID 를 footnote_chunk_ids 에 적고 citation_chunk_ids 뒤에 보조 인용으로 더한다(_with_footnote_sources). 출처는
    늘 근거 행과 같은 문서·PDF 쪽이라 공식 응답 evidence(문서·쪽으로 중복 제거)는 바뀌지 않는다. 생성 모델이 읽는
    context_chunk_ids 와 글은 그대로다. 더한 줄이 없으면 돌려주는 키·값이 지금과 같다.
    """
    ids = context.get("context_chunk_ids") or []
    if not ids:
        source = by_id.get(context.get("chunk_id")) or {}
        if (index is not None and rewrites_rows(render) and context.get("chunk_type") == "table_row"
                and context.get("text") == source.get("text")):
            text, notes = table_row_text_with_sources(context, index, render)
            return _with_footnote_sources({**context, "text": text}, notes)
        return context
    key = page_of(context)
    chunks = [by_id[i] for i in ids if i in by_id]
    footnotes = context_footnotes(chunks, index, render, key) if index is not None else None
    written: list[str] = []   # 실제로 쓴 더한 각주 줄의 출처(행 순서 → 줄 순서). 다음 쪽 이어짐 행에는 줄을 더하지 않는다.
    text = render_members([c for c in chunks if page_of(c) == key], render, index, footnotes, written)[0]
    lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}"
            for c in chunks if page_of(c) != key and c["page_pdf"] < key[1]]
    if lead:
        text = "\n".join(dict.fromkeys(lead)) + "\n" + text
    following = [c for c in chunks if page_of(c) != key and c["page_pdf"] > key[1]]
    if following:
        anchor = by_id.get(context["chunk_id"]) or context
        text += f"\n(같은 절이 PDF {key[1] + 1}쪽으로 이어짐) " + " ".join(_continued(c, anchor, render, index, footnotes)
                                                                    for c in following)
    return _with_footnote_sources({**context, "text": text}, written)


def _with_footnote_sources(context: dict, written) -> dict:
    """근거 글에 실제로 쓴 더한 각주 줄의 출처(written) 가운데 이 근거에 글이 없던 청크(행 자신·context_chunk_ids 가 아닌 것)를
    footnote_chunk_ids 로 적고 citation_chunk_ids 뒤에 보조 인용으로 더한다(이미 있는 ID 는 다시 넣지 않는다).
    새 출처가 없으면 context 를 그대로 돌려준다(키·값이 지금과 같다)."""
    new = footnote_sources(written, [context["chunk_id"], *(context.get("context_chunk_ids") or [])])
    if not new:
        return context
    cited = list(context.get("citation_chunk_ids") or [context["chunk_id"]])
    return {**context, "footnote_chunk_ids": new,
            "citation_chunk_ids": [*cited, *(cid for cid in new if cid not in cited)]}


def attach_brochure_notes(contexts: list[dict], by_id: dict, drop_ids=frozenset()) -> list[dict]:
    """브로슈어 근거 묶음에 행·문장이 가리키는 각주 글을 붙인다(2026-11-26). 예: 7쪽 '인쇄 속도(ESAT) (각주 i)' 행 →
    6쪽 '각주 i: ISO/IEC 24734 기준. …'. 각주 표시는 원문에서 다른 쪽에 있어 쪽 묶음에 들어오지 않는다.

    마지막 표시(render_page_context) 뒤에 부른다(그 전에 붙이면 표시가 묶음 청크로 글을 다시 만들며 지운다).
    묶음 청크(context_chunk_ids) 순서대로 note_chunk_ids(브로슈어 로더가 footnote_chunk_ids 를 바꾼 이름)를 한 번씩 모은다.
    이미 묶음에 든 청크, drop_ids(질문 모델이 없는 청크), 없는 ID 는 뺀다. 각주마다 '(각주, PDF n쪽) <각주 본문>' 줄을 글
    끝에 더하고, 그 ID 를 footnote_chunk_ids(보낸 근거 기록)와 citation_chunk_ids 끝(인용: 7쪽 행 근거를 인용하면 6쪽도
    인용)에 넣는다. 붙일 각주가 없으면 contexts 를 그대로(같은 목록) 돌려준다(브로슈어를 끄면 늘 그렇다)."""
    out, changed = [], False
    for context in contexts:
        if not is_brochure(context):
            out.append(context)
            continue
        members = context.get("context_chunk_ids") or [context["chunk_id"]]
        have = set(members)
        notes: list[str] = []
        for cid in members:
            for note in (by_id.get(cid) or {}).get("note_chunk_ids") or ():
                if note not in have and note not in drop_ids and note in by_id and note not in notes:
                    notes.append(note)
        if not notes:
            out.append(context)
            continue
        lines = [f"(각주, PDF {by_id[n]['page_pdf']}쪽) {_body(by_id[n])}" for n in notes]
        cited = list(context.get("citation_chunk_ids") or [context["chunk_id"]])
        out.append({**context, "text": "\n".join([context.get("text") or "", *lines]),
                    "footnote_chunk_ids": list(dict.fromkeys([*(context.get("footnote_chunk_ids") or []), *notes])),
                    "citation_chunk_ids": [*cited, *(n for n in notes if n not in cited)]})
        changed = True
    return out if changed else contexts


# 브로슈어 표 행의 모델 칸(2026-11-27): '행 이름 | 모델[ / 모델]: 값 | …'. 칸 머리의 모델 이름(한 개 이상, ' / ' 로 묶음).
BROCHURE_CELL = re.compile(rf"^\s*({MODEL_CODE.pattern}(?:\s*/\s*{MODEL_CODE.pattern})*)\s*:\s", re.IGNORECASE)


def _cell_models(cell: str) -> set[str] | None:
    """칸이 모델 이름으로 시작하면 그 모델들(대문자), 아니면 None."""
    m = BROCHURE_CELL.match(cell)
    return {x.strip().upper() for x in m.group(1).split("/")} if m else None


def _asked_cells_line(line: str, asked: set[str]) -> str:
    """한 줄이 브로슈어 표 행이면 질문 모델(asked)이 없는 모델 칸을 뺀 줄. 그 밖에는 그대로.
    - 모델 이름으로 시작하는 칸이 둘 이상인 행만 다룬다(행 이름 | 칸 | 칸 …).
    - 여러 모델이 같은 값을 쓰는 칸('DCP-T830DW / MFC-T930DW: 128MB')은 질문 모델이 하나라도 있으면 남긴다.
    - 첫 모델 칸 앞의 모델 이름으로 시작하지 않는 칸(행 이름 뒤 공통 값 등)은 늘 남긴다. 질문 모델 칸이 하나도 남지 않으면
      행을 그대로 둔다.
    - 모델 칸 뒤에 모델 이름으로 시작하지 않는 조각이 오면(값 안에 ' | ' 가 있어 칸이 갈라진 줄, 모델 칸 사이의 주석 칸 등)
      그 조각이 어느 모델의 값인지 알 수 없으므로 행을 그대로 둔다(2026-11-27, 지금 조각 파일에는 이런 줄이 없다).
      빈 칸(공백뿐인 칸, 줄 끝의 ' | ' 뒤 등)은 조각으로 보지 않는다. 빈 칸은 565037a 처럼 남기고 줄을 거른다."""
    if " | " not in line:
        return line
    label, *cells = line.split(" | ")
    groups = [_cell_models(cell) for cell in cells]
    if sum(g is not None for g in groups) < 2:
        return line
    first = next(i for i, g in enumerate(groups) if g is not None)
    if any(g is None and cell.strip() for cell, g in zip(cells[first:], groups[first:])):
        return line
    kept = [cell for cell, g in zip(cells, groups) if g is None or g & asked]
    if len(kept) == len(cells) or not any(g and g & asked for g in groups):
        return line
    return " | ".join([label, *kept])


def keep_asked_model_cells(contexts: list[dict], models) -> list[dict]:
    """보내는 브로슈어 근거의 표 행에서 질문 모델(models)이 없는 모델 칸을 뺀다(2026-11-27, configs/brochures.yaml 의
    search.asked_model_cells). 예: MFC-T930DW 질문에 '디스플레이 | DCP-T830DW: 한 줄 LCD(영문 16자) | MFC-T930DW: 1.8" 컬러
    LCD(한글)' → '디스플레이 | MFC-T930DW: 1.8" 컬러 LCD(한글)'. 공지 #735 가 강조한 열 구분을 지키고 다른 모델 값을 읽는 일을
    막는다. 청크 파일·검색·근거 고르기·인용 ID 는 그대로이고 보낼 글만 바꾼다.

    마지막 표시와 각주 붙이기(attach_brochure_notes) 뒤에 부른다. 브로슈어가 아닌 근거, 질문 모델이 없는 질문, 비교 질문의
    질문 모델 칸은 바꾸지 않는다. 바꾼 근거가 없으면 contexts 를 그대로(같은 목록) 돌려준다(브로슈어를 끄면 늘 그렇다)."""
    asked = {str(m).upper() for m in models or ()}
    if not asked:
        return contexts
    out, changed = [], False
    for context in contexts:
        if not is_brochure(context):
            out.append(context)
            continue
        lines = (context.get("text") or "").split("\n")
        kept = [_asked_cells_line(line, asked) for line in lines]
        if kept == lines:
            out.append(context)
            continue
        out.append({**context, "text": "\n".join(kept)})
        changed = True
    return out if changed else contexts
