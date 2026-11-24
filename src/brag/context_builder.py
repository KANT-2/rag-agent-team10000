"""공식 경로용 근거 묶음(small-to-big) 만들기.

검색 결과 순위(retrieved_chunk_ids)는 청크 단위로 그대로 두고, 생성 모델에는 페이지 단위 묶음을 준다.

- diversify_pages(): RRF 결합 순위에서 같은 PDF 쪽의 청크가 상위를 독차지하지 않도록, 쪽마다
  max_per_page 개까지만 앞에 두고 나머지는 뒤로 미룬다(순서 유지). 각 쪽의 첫 청크는 상대 순서가
  바뀌지 않으므로 쪽 단위 Hit@k 는 같거나 좋아지기만 한다.
- build_page_contexts(): final 의 쪽마다 근거 하나를 만든다. 그 쪽의 청크를 읽는 순서대로 놓고,
  검색에 걸린 청크(최대 max_hits_per_page 개)를 중심으로 page_chars 글자까지 넓힌다. 표 행이
  걸리면 같은 표의 안내문·각주(짧은 text 청크)를 먼저 넣는다. 적용 모델이 다른 행에는
  "[적용 모델: …]" 표시를 붙여 모델 구분 근거가 사라지지 않게 한다.
  반환 값은 앵커 청크를 복사하되, 생성 본문에 실제로 넣은 검색 hit·앞쪽 범위 안내의 청크 ID를
  citation_chunk_ids 에 별도로 보존한다. 공식 evidence 는 이 목록을 펼쳐 실제 원본 쪽을 추적한다.

청크 파일(chunks.jsonl)은 바꾸지 않는다. 질의 시점에 같은 쪽 청크를 다시 모으는 방식이다.
설정: configs/official.yaml 의 max_chunks_per_page, context_mode, context_page_chars,
context_hits_per_page, context_hit_depth.
"""
from __future__ import annotations

import re
from collections import Counter, OrderedDict, defaultdict

NO_TARGET = "대상 모델 없음(범위 밖 모델 전용)"
# 표 머리의 적용 범위 안내문. 표가 다음 쪽으로 이어지면 그 쪽 행에도 적용된다.
SCOPE_NOTE_RE = re.compile(r"모델에서 사용할 수 있습니다|모델만 해당|관련 모델")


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
        for c in chunks:
            self.pages[page_of(c)].append(c)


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

    return any(
        term in section or term in heading
        for term in (
            "\uc124\uc815 \ubc0f \uae30\ub2a5 \ud45c",
            "\uc124\uc815 \ud14c\uc774\ube14",
            "\uc124\uc815\ud45c",
        )
    )


def _scope_tag(c: dict) -> str:
    source = c.get("models_source")
    explicit = {
        "section_related_models",
        "table_cell_models",
        "model_group",
        "subsection_scope",
        "adf_usage_section",
    }

    if source in explicit:
        label = "\uc6d0\ubb38 \uba85\uc2dc"
    elif source == "document_default":
        label = "\ubb38\uc11c \uae30\ubcf8\uac12"
    else:
        label = "\ubbf8\ud655\uc778"

    return f"[\ubc94\uc704 \uadfc\uac70: {label} ({source or 'unknown'})]"


def _cost(c: dict) -> int:
    return len(_body(c)) + 1


def select_members(hit_ids: list[str], page_chunks: list[dict], page_chars: int, notes_chars: int = 300) -> list[dict]:
    """hit 청크는 항상 넣고, 표 행 hit 의 안내문·각주, 그다음 가까운 청크를 넣는다.

    page_chars 는 이웃 청크를 추가하는 소프트 목표다. 검색 hit 자체는 근거 손실을 막기 위해 목표를
    초과해도 유지되며, 렌더링 시 붙는 제목·범위 태그와 앞쪽 페이지 안내문도 이 값에 포함되지 않는다.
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


def render_members(members: list[dict]) -> tuple[str, tuple[str, ...], str | None]:
    """읽는 순서의 본문, 머리 적용 모델(글자 수 기준 다수), 그 models_source."""
    weight: Counter = Counter()
    source: dict[tuple, str | None] = {}
    for c in members:
        weight[_models(c)] += _cost(c)
        source.setdefault(_models(c), c.get("models_source"))
    header = weight.most_common(1)[0][0] if weight else ()
    lines, last_heading, seen_notes = [], None, set()
    for c in members:
        h = _heading(c)
        if h != last_heading:
            lines.append(h)
            last_heading = h
        body = _body(c) if "\n" in (c.get("text") or "") else ""
        if not body:
            continue
        if _settings_section_scope(c):
            models = ", ".join(_models(c)) or NO_TARGET
            lines.append(
                f"[\uc124\uc815\ud45c \ub300\uc0c1 \ubaa8\ub378: {models}; "
                "\uac1c\ubcc4 \uae30\ub2a5 \uc9c0\uc6d0 \ubaa9\ub85d \uc544\ub2d8]"
            )
        else:
            lines.append(_scope_tag(c))

        if not _settings_section_scope(c) and c.get("models_source") in {
            "section_related_models",
            "table_cell_models",
            "model_group",
            "subsection_scope",
            "adf_usage_section",
        }:
            if c.get("chunk_type") == "table_row":
                body = f"{_tag(_models(c))} {body}"
            else:
                lines.append(_tag(_models(c)))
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


def build_page_contexts(final: list[dict], by_id: dict, index: PageIndex, page_chars: int = 800,
                        max_hits_per_page: int = 3, notes_chars: int = 300,
                        carry_scope_notes: bool = True) -> list[dict]:
    """final 의 순서대로 쪽마다 근거 하나. item["page_hits"](같은 쪽의 다른 검색 hit)가 있으면 함께
    중심으로 삼는다. 같은 쪽이 final 에 여러 번 있으면 처음 것 하나로 합친다."""
    contexts, done = [], set()
    for item in final:
        anchor = by_id[item["chunk_id"]]
        key = page_of(anchor)
        if key in done:
            continue
        done.add(key)
        hits = [anchor["chunk_id"]] + [h for h in item.get("page_hits") or [] if h != anchor["chunk_id"]]
        members = select_members(hits[:max_hits_per_page], index.pages[key], page_chars, notes_chars)
        text, header, source = render_members(members)
        carried = carried_scope_notes(hits[:max_hits_per_page], key, index, by_id) if carry_scope_notes else []
        if carried:
            lead = [f"(PDF {c['page_pdf']}쪽에서 이어지는 표의 안내) {_body(c)}" for c in carried]
            text = "\n".join(dict.fromkeys(lead)) + "\n" + text
        contexts.append({
            **anchor,
            "text": text,
            "applicable_models": list(header),
            "models_source": source,
            "context_chunk_ids": [c["chunk_id"] for c in members] + [c["chunk_id"] for c in carried],
            # 모델이 실제로 선택한 페이지 묶음을 공식 evidence 로 펼칠 때, 검색으로 직접 선택된 행과
            # 다른 쪽에서 가져온 적용 범위 안내를 원본 청크·쪽 그대로 남긴다. 이웃 청크 전체를 evidence 로
            # 내보내 응답이 과도하게 커지는 것은 피한다.
            "citation_chunk_ids": list(dict.fromkeys(
                hits[:max_hits_per_page] + [c["chunk_id"] for c in carried]
            )),
        })
    return contexts
