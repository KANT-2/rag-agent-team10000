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
  (토큰 절약 A안, 2026-11-25). 청크·순서·인용 목록은 그대로다.

청크 파일(chunks.jsonl)은 바꾸지 않는다. 질의 시점에 같은 쪽 청크를 다시 모으는 방식이다.
설정: configs/official.yaml 의 max_chunks_per_page, context_mode, context_page_chars,
context_hits_per_page, context_hit_depth, context_tag_runs, context_scope_source_names.
"""
from __future__ import annotations

import re
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass

from .generate import EXPLICIT_MODEL_SOURCES
from .models import primary_document

NO_TARGET = "대상 모델 없음(범위 밖 모델 전용)"
# 표 머리의 적용 범위 안내문. 표가 다음 쪽으로 이어지면 그 쪽 행에도 적용된다.
SCOPE_NOTE_RE = re.compile(r"모델에서 사용할 수 있습니다|모델만 해당|관련 모델")
# 표 아래 각주 조각('주1) …'). 값·조건·모델 제한이 각주에만 있는 경우가 있어 근거 줄이기에서 빼지 않는다.
FOOTNOTE_RE = re.compile(r"(?:^|\n)\s*주\s*\d+\)")
MODEL_CODE = re.compile(r"(?:DCP|MFC|HL)-[A-Z]\d{3,5}[A-Z0-9]*", re.IGNORECASE)
TAG_RUNS = ("off", "neutral")


@dataclass(frozen=True)
class RenderOptions:
    """근거 본문의 범위 표시 방식(토큰 절약 A안, 2026-11-25 설계). 기본값은 지금과 같은 글자를 만든다.

    tag_runs: "off" = 조각마다 범위 표시를 쓴다. "neutral" = 모델을 제한하지 않는 표시(문서 기본값·미확인·
              설정표 대상 모델)는 같은 제목 아래 바로 앞 조각과 같으면 다시 쓰지 않는다. 원문 명시 범위의 표시
              ([적용 모델] 포함)는 조각마다 쓰고, 제목이 바뀌면 첫 조각에 다시 쓴다.
    source_names: False 면 '[범위 근거: 원문 명시]'처럼 영어 출처 이름('(table_cell_models)')을 뺀다.
                  남는 글자는 프롬프트 규칙이 인용하는 표시와 같다.
    """
    tag_runs: str = "off"
    source_names: bool = True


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


def _settings_section_scope(c: dict) -> bool:
    if c.get("models_source") != "section_related_models":
        return False
    section = " ".join(c.get("section_path") or [])
    heading = _heading(c)
    return any(term in section or term in heading for term in ("설정 및 기능 표", "설정 테이블", "설정표"))


def _scope_tag(c: dict, source_names: bool = True) -> str:
    source = c.get("models_source")
    label = "원문 명시" if source in EXPLICIT_MODEL_SOURCES else "문서 기본값" if source == "document_default" else "미확인"
    return f"[범위 근거: {label} ({source or 'unknown'})]" if source_names else f"[범위 근거: {label}]"


def _cost(c: dict) -> int:
    return len(_body(c)) + 1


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
    groups = {_group(by_id[h]) for h in hit_ids if h in by_id and by_id[h].get("chunk_type") == "table_row"}
    out = []
    for g in groups:
        for back in range(1, back_pages + 1):
            prev = [c for c in index.pages.get((doc, page - back), []) if _group(c) == g]
            if not prev:
                break
            out = [c for c in prev if c.get("chunk_type") == "text" and len(c.get("text") or "") <= 300
                   and SCOPE_NOTE_RE.search(_body(c))] + out
    return out


def render_members(members: list[dict], render: RenderOptions = DEFAULT_RENDER) -> tuple[str, tuple[str, ...], str | None]:
    """읽는 순서의 본문, 머리 적용 모델(글자 수 기준 다수), 그 models_source. render: 범위 표시 방식."""
    weight: Counter = Counter()
    source: dict[tuple, str | None] = {}
    for c in members:
        weight[_models(c)] += _cost(c)
        source.setdefault(_models(c), c.get("models_source"))
    header = weight.most_common(1)[0][0] if weight else ()
    lines, last_heading, last_tags, seen_notes = [], None, None, set()
    for c in members:
        h = _heading(c)
        if h != last_heading:
            lines.append(h)
            last_heading, last_tags = h, None   # 제목이 바뀌면 첫 조각에 범위 표시를 다시 쓴다
        body = _body(c) if "\n" in (c.get("text") or "") else ""
        if not body:
            continue
        restricting = False
        if _settings_section_scope(c):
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
        for line in body.split("\n"):
            if line.startswith("주") and ")" in line[:4]:
                if line in seen_notes:
                    continue
                seen_notes.add(line)
            out.append(line)
        lines.extend(out)
    return "\n".join(x for x in lines if x), header, source.get(header)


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
    if limit_chars <= 0:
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


def _continued(c: dict, anchor: dict) -> str:
    """다음 쪽에서 이어 붙이는 조각의 본문. 빠른 설정 가이드는 한 단계 안에서 모델 그룹이 바뀌므로, 근거 조각과
    적용 모델이 다르면 표시를 붙인다. 설명서 조각은 기존 그대로다(바꾸려면 따로 측정한다)."""
    document = c.get("document_id")
    if primary_document(document) != document and _models(c) != _models(anchor):   # 보조 문서(가이드) 조각만
        return f"{_tag(_models(c))} {_body(c)}"
    return _body(c)


def build_page_contexts(final: list[dict], by_id: dict, index: PageIndex, page_chars: int = 800,
                        max_hits_per_page: int = 3, notes_chars: int = 300,
                        carry_scope_notes: bool = True, keep_hit_groups: bool = False,
                        continuation_chars: int = 0, top_pages: int = 0, top_page_chars: int = 0,
                        variant_models=()) -> list[dict]:
    """final 의 순서대로 쪽마다 근거 하나. item["page_hits"](같은 쪽의 다른 검색 hit)가 있으면 함께
    중심으로 삼는다. 같은 쪽이 final 에 여러 번 있으면 처음 것 하나로 합친다.
    continuation_chars > 0 이면 같은 절이 다음 쪽으로 이어질 때 그 앞부분을 덧붙인다(다음 쪽이 따로 근거로 오지 않을 때만).
    variant_models(질문 모델)가 있으면 빠른 설정 가이드의 다른 모델 묶음 조각을 같은 단계의 질문 모델용 묶음 조각으로
    바꾼다(asked_model_variants). 질문 모델용 묶음이 다른 쪽에 있으면 그 쪽이 근거가 된다."""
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
        members = select_members(selected_hits, index.pages[key], budget, notes_chars)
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


def matching_page_chunks(context: dict, index: "PageIndex", words: list[str], limit_chars: int = 250) -> list[dict]:
    """같은 쪽에서 근거 묶음에 빠진 청크 가운데 질문과 맞는 것을 limit_chars 까지 고른다(2026-11-25 실험).

    근거 묶음은 쪽 안에서 위치 순서로 글자 수 한도까지 담기 때문에, 질문과 맞는 표 행이 쪽 뒤쪽에 있으면 빠진다
    (예: 원격 명령 표의 '98 | 3 팩스만' 행, F25-14). 낱말마다 그 쪽에서 몇 개 청크에 나오는지 세어
    드문 낱말일수록 높게 점수를 매긴다(1/쪽 안 등장 청크 수의 합, 쪽의 절반 넘게 나오는 낱말 제외). 서로 다른 질문 낱말 2개 이상, 점수 1 이상인
    청크만 고른다. 빠른 설정 가이드 쪽은 근거에 든 마지막 단계 다음 단계들을 순서대로 고른다.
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
    scored = []
    for c in page:
        if c["chunk_id"] in have:
            continue
        found = [w for w in words if df[w] and w in texts[c["chunk_id"]]]
        # 쪽의 절반 넘는 청크에 나오는 낱말(예: 원격 명령 표의 '원격'·'명령')은 행을 가려 주지 못하므로 점수에서 뺀다.
        score = sum(1 / df[w] for w in found if df[w] * 2 <= len(page))
        if len(found) >= 2 and score >= 1:
            scored.append((score, c))
    scored.sort(key=lambda item: (-item[0], index.pos[item[1]["chunk_id"]]))
    out, used = [], 0
    for _, c in scored:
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


def render_page_context(context: dict, by_id: dict, render: RenderOptions) -> dict:
    """근거 묶음 글을 render 방식의 범위 표시로 다시 쓴다(토큰 절약 A안, 2026-11-25).

    근거 고르기(_budget_context_indices 는 근거 글의 낱말을 센다)·줄이기가 기본 표시로 끝난 뒤에 부르므로 고르는
    결과는 바뀌지 않는다. 청크(context_chunk_ids)·순서·인용 목록은 그대로 두고 글만 build_page_contexts·
    prune_page_context 와 같은 짜임(앞쪽 표의 범위 안내 + 같은 쪽 조각 + 다음 쪽 이어짐)으로 다시 만든다.
    DEFAULT_RENDER 로 부르면 원래 글과 같다. 쪽 묶음이 아닌 근거(청크 그대로·표 사실)는 그대로 돌려준다.
    """
    ids = context.get("context_chunk_ids") or []
    if not ids:
        return context
    key = page_of(context)
    chunks = [by_id[i] for i in ids if i in by_id]
    text = render_members([c for c in chunks if page_of(c) == key], render)[0]
    lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}"
            for c in chunks if page_of(c) != key and c["page_pdf"] < key[1]]
    if lead:
        text = "\n".join(dict.fromkeys(lead)) + "\n" + text
    following = [c for c in chunks if page_of(c) != key and c["page_pdf"] > key[1]]
    if following:
        anchor = by_id.get(context["chunk_id"]) or context
        text += f"\n(같은 절이 PDF {key[1] + 1}쪽으로 이어짐) " + " ".join(_continued(c, anchor) for c in following)
    return {**context, "text": text}
