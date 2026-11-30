"""선택한 근거의 범위·인용을 보존하는 제한된 검색 근거 보완."""
from __future__ import annotations

import re

from .brochures import is_brochure
from .context_builder import (DEFAULT_RENDER, PageIndex, RenderOptions, build_page_contexts,
                              page_of, render_page_context, under_settings_table)

STEP_NUMBER = re.compile(r"^[ \t]*(\d{1,2})\.[ \t]+", re.MULTILINE)


def brochure_hit_limits(final: list[dict], by_id: dict, minimum: int) -> list[dict]:
    """브로슈어에만 최소 hit 수를 지정한다. 후보·순위·기존 필드는 보존한다."""
    if minimum <= 0:
        return final
    return [dict(item, required_context_hits=max(minimum, item.get("required_context_hits", 0)))
            if is_brochure(by_id[item.get("context_anchor_id", item["chunk_id"])]) else item
            for item in final]


def build_page_contexts_with_brochure_hits(
    final: list[dict], by_id: dict, index: PageIndex, *, minimum_hits: int = 0, **options,
) -> list[dict]:
    """기존 쪽 묶음을 보존한 채 브로슈어의 빠진 직접 검색 hit만 추가한다.

    hit 한도를 먼저 늘려 페이지를 다시 채우면 원래 포함된 행이 글자 수 한도로 밀릴 수 있다.
    따라서 기존 조립을 먼저 끝내고 필요한 직접 hit를 더한다. 다른 모델 제외 규칙은 그대로 쓴다.
    """
    contexts = build_page_contexts(final, by_id, index, **options)
    if minimum_hits <= 0:
        return contexts
    planned = {}
    for item in brochure_hit_limits(final, by_id, minimum_hits):
        anchor = by_id[item["chunk_id"]]
        if is_brochure(anchor):
            planned.setdefault(page_of(anchor), item)
    drop = options.get("drop_ids", frozenset())
    result = []
    for context in contexts:
        item = planned.get(page_of(context))
        if item is None:
            result.append(context)
            continue
        key = page_of(context)
        hits = list(dict.fromkeys([item["chunk_id"], *(item.get("page_hits") or [])]))
        hits = [cid for cid in hits if cid not in drop and cid in by_id and page_of(by_id[cid]) == key]
        limit = max(options.get("max_hits_per_page", 3), item["required_context_hits"])
        have = set(context.get("context_chunk_ids", ()))
        added = [cid for cid in hits[:limit] if cid not in have]
        if not added:
            result.append(context)
            continue
        ids = sorted([*context["context_chunk_ids"], *added], key=index.pos.__getitem__)
        updated = {**context, "context_chunk_ids": ids,
                   "citation_chunk_ids": list(dict.fromkeys([*context["citation_chunk_ids"], *added]))}
        result.append(render_page_context(updated, by_id, DEFAULT_RENDER, index))
    return result


def _merge_in_document_order(existing: list[str], added: list[str], pos: dict) -> list[str]:
    """기존 ID 순서는 그대로 두고, 더할 ID 를 문서 위치(pos) 순서에 맞는 자리에 끼워 넣는다.
    render_page_context 는 받은 ID 순서대로 글을 이으므로, 뒤에 붙이기만 하면 이미 있던 2·3단계 뒤에
    1단계가 오는 식으로 절차가 뒤섞인다(2026-11-27 PR #67 리뷰). 위치를 모르는 기존 ID 는 그 자리에 둔다."""
    result = list(existing)
    for cid in sorted((c for c in dict.fromkeys(added) if c not in result), key=pos.__getitem__):
        at = next((i for i, other in enumerate(result) if pos.get(other, -1) > pos[cid]), len(result))
        result.insert(at, cid)
    return result


def add_context_chunks(context: dict, by_id: dict, index: PageIndex, chunks) -> dict:
    """쪽 묶음에 없는 청크(chunks: 그 쪽 또는 다음 쪽의 청크)를 문서 위치 순서 자리에 넣는다(2026-11-27,
    retrieval.context_message_row_slot). 글은 기본 표시로 다시 만들고(같은 쪽 조각 + 다음 쪽 이어짐), 넣은 청크는
    전달·인용 ID 에 함께 넣는다. 넣을 것이 없거나 쪽 묶음이 아닌 근거(청크 그대로·표 사실)는 그대로 돌려준다."""
    have = context.get("context_chunk_ids") or []
    added = [c["chunk_id"] for c in chunks if c["chunk_id"] not in have]
    if not have or not added:
        return context
    updated = {**context, "context_chunk_ids": _merge_in_document_order(have, added, index.pos),
               "citation_chunk_ids": list(dict.fromkeys(
                   [*(context.get("citation_chunk_ids") or [context["chunk_id"]]), *added]))}
    return render_page_context(updated, by_id, DEFAULT_RENDER, index)


def supplement_same_page_procedure(
    contexts: list[dict], by_id: dict, index: PageIndex, model: str,
    limit_chars: int, render: RenderOptions,
) -> list[dict]:
    """설명서 표 앵커와 같은 쪽·절의 온전한 번호 절차를 한 묶음에만 더한다.

    단계가 1부터 연속하지 않거나 여러 모델 묶음이 섞이면 건너뛴다.
    다른 쪽에 같은 절차의 후속 단계가 있으면 부분 절차를 추가하지 않는다.
    반환 근거의 번호·순서·앵커는 유지하고 실제 본문과 전달·인용 ID를 함께 갱신한다.
    """
    if limit_chars <= 0:
        return contexts
    for position, context in enumerate(contexts):
        anchor = by_id.get(context["chunk_id"], {})
        section = anchor.get("section_path")
        if (anchor.get("document_type") != "user_manual_pdf"
                or anchor.get("chunk_type") != "table_row" or not section
                or model not in anchor.get("applicable_models", ()) or under_settings_table(section)
                or not context.get("context_chunk_ids")):
            continue
        key = page_of(anchor)

        def eligible(chunk: dict) -> bool:
            return (chunk.get("section_path") == section and chunk.get("chunk_type") == "text"
                    and model in chunk.get("applicable_models", ())
                    and bool(STEP_NUMBER.search(chunk.get("text", ""))))

        candidates = [c for c in index.pages.get(key, ()) if eligible(c)]
        steps = [int(n) for c in candidates for n in STEP_NUMBER.findall(c["text"])]
        # 파서는 단계 중간의 그림 번호를 소제목으로 쓰기도 하므로 subsection은 절차 경계가 아니다.
        groups = {(c.get("models_source"), tuple(c.get("applicable_models", ())))
                  for c in candidates}
        if len(steps) < 2 or steps != list(range(1, len(steps) + 1)) or len(groups) != 1:
            continue
        # 같은 절·묶음의 다음 쪽이 단계 N+1부터 시작하면 이 쪽만 추가하지 않는다.
        following = [c for c in index.pages.get((key[0], key[1] + 1), ()) if eligible(c)
                     and (c.get("models_source"), tuple(c.get("applicable_models", ()))) in groups]
        if following and int(STEP_NUMBER.findall(following[0]["text"])[0]) == steps[-1] + 1:
            continue
        have = set(context["context_chunk_ids"])
        missing = [c for c in candidates if c["chunk_id"] not in have]
        if not missing or sum(len(c["text"]) for c in missing) > limit_chars:
            continue
        ids = _merge_in_document_order(context["context_chunk_ids"], [c["chunk_id"] for c in missing], index.pos)
        updated = {**context, "context_chunk_ids": ids,
                   "citation_chunk_ids": list(dict.fromkeys(
                       [*(context.get("citation_chunk_ids") or [context["chunk_id"]]), *ids]))}
        updated = render_page_context(updated, by_id, render, index)
        return [*contexts[:position], updated, *contexts[position + 1:]]
    return contexts
