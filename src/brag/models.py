"""모델명 인식·표기 통일 — 검색·답변·평가가 공통으로 쓴다.

질문 속 다양한 표기를 정식 모델명으로 바꾼다.
    "DCP-T830DW", "dcp t830dw", "DCPT830DW", "T830", "t830dw에서", "L2805DW"  ->  DCP-T830DW / MFC-L2805DW
과제 범위 밖 모델(표지에만 있는 모델, 예: DCP-T735DW)은 따로 돌려준다. 답변에서 "범위 밖"이라고 알릴 때 쓴다.

모델 목록은 configs/sources.yaml 의 target_models / out_of_scope_models 에서 읽는다.

    >>> detect_models("t830 에서 ADF 쓸 수 있나요?")["targets"]
    ['DCP-T830DW']
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

SOURCES = Path(__file__).resolve().parents[2] / "configs" / "sources.yaml"

# 전체 표기: DCP-T830DW, MFC L2885DW, hl-l2464dw, DCPT830DW, MFC-L2880DWXL
# 시리즈 문자는 T/L 외(J·B 등, 예: MFC-J4540DW)와 없는 경우(HL-1210W)도 잡는다 → 대상이 아니면 unknown 으로 돌려준다.
_FULL = re.compile(r"(?<![A-Za-z0-9])(DCP|MFC|HL)[\s\-_]*([A-Z]?)[\s\-_]*(\d{3,4})[\s\-_]*([A-Z]{0,4})(?![A-Za-z0-9])", re.I)

# 시리즈 문자가 생략된 표기(예: HL-1210W)는 실제 제품 접미사일 때만 모델 후보로 본다.
# 그렇지 않으면 "MFC 1200 dpi", "HL 600 DPI" 같은 사양 단위가 미등록 모델로 오인되어
# official_pipeline 의 unknown-only 보호 분기에서 검색 자체를 차단한다.
_SERIESLESS_SUFFIXES = {"D", "N", "W", "DN", "DW", "DWXL"}


def _full_matches(text: str):
    """전체 표기 후보. 시리즈 문자도 접미사도 없으면('DCP 250매') 모델명으로 보지 않는다."""
    return [
        m for m in _FULL.finditer(text or "")
        if m[2] or (m[4] and m[4].upper() in _SERIESLESS_SUFFIXES)
    ]


# 줄인 표기: T830, t830dw, L2805, L2880DWXL  (한글 조사가 바로 붙어도 인식: "T830에서")
_SHORT = re.compile(r"(?<![A-Za-z0-9\-])([TL])[\s\-]?(\d{3,4})(DW|DWXL)?(?![A-Za-z0-9])", re.I)


@lru_cache(maxsize=1)
def _source_documents() -> tuple[dict, ...]:
    return tuple(yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["documents"])


@lru_cache(maxsize=1)
def catalog() -> dict:
    """{'targets': {model: doc}, 'out_of_scope': {model: doc}}

    모델 → 문서는 제품군의 기본 문서(사용자 설명서)만 본다. 빠른 설정 가이드처럼 companion_of 가 있는
    보조 문서는 같은 모델을 다시 적어도 이 표를 바꾸지 않는다(모델 인식·범위 판정이 문서 추가로 달라지지 않게).
    """
    docs = [d for d in _source_documents() if not d.get("companion_of")]
    return {
        "targets": {m: d["document_id"] for d in docs for m in d.get("target_models", [])},
        "out_of_scope": {m: d["document_id"] for d in docs for m in d.get("out_of_scope_models", [])},
    }


@lru_cache(maxsize=1)
def companion_documents() -> dict[str, tuple[str, ...]]:
    """기본 문서 → 함께 검색할 보조 문서.  {'inkjet_ko': ('inkjet_qsg_ko',), 'laser_ko': ('laser_qsg_ko',)}"""
    out: dict[str, list[str]] = {}
    for d in _source_documents():
        if d.get("companion_of"):
            out.setdefault(d["companion_of"], []).append(d["document_id"])
    return {k: tuple(v) for k, v in out.items()}


def primary_document(document_id: str | None) -> str | None:
    """보조 문서(빠른 설정 가이드)면 같은 제품군 설명서의 ID, 아니면 그대로.  'inkjet_qsg_ko' -> 'inkjet_ko'"""
    for primary, extra in companion_documents().items():
        if document_id in extra:
            return primary
    return document_id


@lru_cache(maxsize=1)
def official_document_ids() -> dict[str, str]:
    """내부 document_id → 공식 평가 document_id.  {'inkjet_ko': 'MAN-INKJET-CVT830', ...}"""
    return {d["document_id"]: d["official_document_id"] for d in _source_documents() if d.get("official_document_id")}


def _key(series_letter: str, digits: str) -> str:
    return f"{series_letter.upper()}{digits}"


@lru_cache(maxsize=1)
def _index() -> dict[str, list[str]]:
    """'T830' -> ['DCP-T830DW'], 'L2880' -> ['MFC-L2880DW', 'MFC-L2880DWXL'] 처럼 줄인 표기로 찾는 표."""
    idx: dict[str, list[str]] = {}
    cat = catalog()
    for m in list(cat["targets"]) + list(cat["out_of_scope"]):
        mm = re.match(r"(DCP|MFC|HL)-([TL])(\d{3,4})([A-Z]*)$", m)
        if mm:
            idx.setdefault(_key(mm[2], mm[3]), []).append(m)
    return idx


def canonical(prefix: str | None, letter: str, digits: str, suffix: str | None) -> list[str]:
    """인식한 조각으로 알려진 모델명을 찾는다. 접미사(DW/DWXL)가 없으면 같은 번호의 모델을 모두 후보로 돌려준다."""
    if not letter:
        return []
    cands = _index().get(_key(letter, digits), [])
    if prefix:
        cands = [m for m in cands if m.startswith(prefix.upper() + "-")]
    if suffix:
        exact = [m for m in cands if m.endswith(f"{digits}{suffix.upper()}")]
        if exact:
            return exact
        # 접미사를 적었는데 정확히 맞는 모델이 없으면(예: DCP-T830DWXL) 다른 모델로 바꾸지 않는다.
        # 잘린 표기(DCP-T830D → DW)만 허용한다: 적은 접미사로 시작하는 후보가 하나일 때.
        tail = [m for m in cands if m.split(digits, 1)[-1].startswith(suffix.upper())]
        return tail if len(tail) == 1 else []
    elif len(cands) > 1:
        # 'L2880' 처럼 접미사가 없고 후보가 여럿이면, 가장 짧은 이름(기본형)을 우선한다
        base = [m for m in cands if m.endswith(f"{digits}DW")]
        return base or cands
    return cands


def _resolve_full(m: re.Match) -> tuple[list[str], tuple[int, int]]:
    """전체 표기 일치 하나를 모델명으로 바꾼다. 돌려주는 span 은 실제 모델명 부분이다.

    'DCP-L2640 ADF', 'MFC-L2805 LAN' 처럼 번호 뒤에 띄어 쓴 영어 약어는 접미사가 아니라 기능 이름일 수 있다.
    적은 접미사로 맞는 모델이 없고, 접미사가 번호와 공백으로 떨어져 있으며, 접미사를 빼면 모델이 정해지면
    그 모델로 보고 약어는 질문(검색어)에 남긴다.
    """
    names = canonical(m[1], m[2], m[3], m[4] or None)
    if names or not m[4]:
        return names, m.span()
    gap = m.string[m.end(3):m.start(4)]
    if re.search(r"\s", gap):
        bare = canonical(m[1], m[2], m[3], None)
        if bare:
            return bare, (m.start(), m.end(3))
    return [], m.span()


def detect_models(text: str) -> dict[str, list[str]]:
    """질문에서 모델명을 찾는다.

    돌려주는 값 (나온 순서대로, 중복 제거)
    - targets      : 과제 대상 10개 중 질문에 나온 모델
    - out_of_scope : 표지에만 있는 범위 밖 모델 (답변 대상 아님)
    - unknown      : 모델명처럼 생겼지만 두 PDF 어디에도 없는 이름 (예: 오타, 다른 제품)
    """
    cat = catalog()
    found: list[str] = []
    unknown: list[str] = []
    spans: list[tuple[int, int]] = []

    for m in _full_matches(text):
        names, span = _resolve_full(m)
        spans.append(span)
        if names:
            found.extend(names)
        else:
            unknown.append(f"{m[1].upper()}-{(m[2] or '').upper()}{m[3]}{(m[4] or '').upper()}")
    for m in _SHORT.finditer(text or ""):
        if any(s <= m.start() < e for s, e in spans):
            continue  # 이미 전체 표기로 잡은 부분
        names = canonical(None, m[1], m[2], m[3] or None)
        if names:
            found.extend(names)
        elif m[3] and _index().get(_key(m[1], m[2])):
            unknown.append(f"{m[1].upper()}{m[2]}{m[3].upper()}")  # 'T830DWXL': 번호는 있으나 접미사가 다름
        # 줄인 표기에서 못 찾은 것(예: 'T100')은 모델이 아닐 가능성이 커서 unknown 에 넣지 않는다

    seen: set[str] = set()
    ordered = [x for x in found if not (x in seen or seen.add(x))]
    return {
        "targets": [x for x in ordered if x in cat["targets"]],
        "out_of_scope": [x for x in ordered if x in cat["out_of_scope"]],
        "unknown": list(dict.fromkeys(unknown)),
    }


_PARTICLE = re.compile(r"^(에서는|에서도|에서|에는|에도|에|의|은|는|이|가|로|으로|와|과|을|를|도)(?=\s|$|[?!.,])")
# 조사 바로 뒤에 다음 모델명이 붙은 경우: "HL-L2464DW와MFC-L2805DW"
_PARTICLE_GLUED = re.compile(r"^(와|과|랑|및|하고)(?=[A-Za-z])")


def strip_models(text: str) -> str:
    """질문에서 모델명(전체·줄인 표기)과 바로 뒤 조사를 지운다 — 쿼리 리라이트용.

    "HL-L2464DW에 유선 LAN 있나요?" → "유선 LAN 있나요?"
    모델명은 검색어에서만 빼고, 문서 제한·생성에는 detect_models() 결과를 그대로 쓴다.
    """
    spans = [_resolve_full(m)[1] for m in _full_matches(text)]
    for m in _SHORT.finditer(text or ""):
        if not any(s <= m.start() < e for s, e in spans) and canonical(None, m[1], m[2], m[3] or None):
            spans.append(m.span())
    out, pos = [], 0
    for s, e in sorted(spans):
        if s < pos:
            continue
        out.append(text[pos:s])
        rest = text[e:]
        p = _PARTICLE.match(rest) or _PARTICLE_GLUED.match(rest)
        pos = e + (p.end() if p else 0)
    out.append(text[pos:])
    # 모델 사이 구분 기호("T830DW/T835DW", "T530·T730")가 남지 않게 한다
    cleaned = re.sub(r"(^|\s)[/·,]+(?=\s|$)", " ", "".join(out))
    return re.sub(r"\s+", " ", cleaned).strip()


def document_for(model: str) -> str | None:
    """모델이 들어 있는 PDF의 document_id (대상·범위 밖 모두)."""
    cat = catalog()
    return cat["targets"].get(model) or cat["out_of_scope"].get(model)


def documents_for(models: list[str], companions: bool = False) -> list[str]:
    """여러 모델의 PDF 목록 (순서 유지, 중복 제거). 검색할 문서를 고를 때 쓴다.

    companions=True 이면 각 설명서 바로 뒤에 같은 제품군의 보조 문서(빠른 설정 가이드)를 붙인다.
        documents_for(["DCP-T830DW"], companions=True) -> ["inkjet_ko", "inkjet_qsg_ko"]
    """
    primary = list(dict.fromkeys(d for d in (document_for(m) for m in models) if d))
    if not companions:
        return primary
    extra = companion_documents()
    return list(dict.fromkeys(doc for d in primary for doc in (d, *extra.get(d, ()))))
