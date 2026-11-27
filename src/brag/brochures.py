"""제품 브로슈어 2종(BRO-INKJET-T830, BRO-LASER-L2805 — 공지 #735)의 등록 정보와 검색 경로 규칙 (2026-11-26).

configs/brochures.yaml 에서 읽는다.
- documents: 조각 만들기(scripts/build_brochure_chunks.py)와 같은 목록. 여기서는 내부 ID, 공식 인용 ID, 대상 모델과 그 모델의
  사용자 설명서(같은 제품군)만 쓴다.
- search: 공식 경로가 어떤 질문에서 브로슈어를 함께 검색할지(question_terms, routing)와, 찾은 브로슈어 근거를 설명서
  근거와 어떻게 합칠지(merge, 꼬리 병합의 tail_k·tail_contexts·tail_mode·tail_min_words — 2026-11-26).

공식 경로(official_pipeline)는 retrieval.include_brochure_documents 를 켰을 때만 이 설정 파일을 읽는다(끄면 열지 않는다).
is_brochure() 는 파일을 읽지 않으므로 context_builder·openai_models 가 언제든 부를 수 있다.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from .models import catalog, document_for, official_document_ids

BROCHURES = Path(__file__).resolve().parents[2] / "configs" / "brochures.yaml"
BROCHURE_TYPE = "product_brochure_pdf"
# covered = 질문 모델이 모두 브로슈어 모델이거나 질문이 브로슈어를 말할 때 / mentioned = 질문이 브로슈어를 말할 때만
ROUTING_MODES = ("covered", "mentioned")
# unified = 설명서·가이드·브로슈어를 한 색인에서 함께 찾는다(8457ee5 동작) / tail = 설명서 쪽은 끈 때와 똑같이 두고
# 브로슈어만 따로 찾아 그 뒤에 붙인다(2026-11-26)
MERGE_MODES = ("unified", "tail")
# 꼬리 병합에서 보낼 브로슈어 근거의 자리: replace = budget 낱말 채움으로 고른 근거 가운데 가장 나중 것의 자리를 쓴다
# (보내는 근거 수 그대로) / append = 고른 설명서 근거 뒤에 더한다(근거 수·토큰이 는다)
TAIL_MODES = ("replace", "append")
# search 블록의 키와, 파일에 없을 때 쓰는 값(파일에 쓴 값과 같다). 모르는 키는 오타로 보고 멈춘다.
SEARCH_DEFAULTS = {"routing": "covered", "merge": "tail", "tail_k": 3, "tail_contexts": 2, "tail_mode": "append",
                   "tail_min_words": 1, "asked_model_cells": True}


def is_brochure(chunk: dict) -> bool:
    """브로슈어 조각(또는 그 조각을 중심으로 만든 근거 묶음)인가. 파일을 읽지 않는다."""
    return chunk.get("document_type") == BROCHURE_TYPE


@lru_cache(maxsize=1)
def _config() -> dict:
    return yaml.safe_load(BROCHURES.read_text(encoding="utf-8")) or {}


@lru_cache(maxsize=1)
def brochure_documents() -> tuple[dict, ...]:
    """브로슈어마다 {document_id, official_document_id, target_models, family}. family 는 대상 모델의 사용자 설명서이고
    정확히 하나여야 한다(inkjet_bro_ko → inkjet_ko, laser_bro_ko → laser_ko). 아니면 ValueError."""
    targets = catalog()["targets"]
    manuals = official_document_ids()
    out, seen = [], set()
    for doc in _config().get("documents") or []:
        document_id, official = doc.get("document_id"), doc.get("official_document_id")
        models = tuple(doc.get("target_models") or ())
        family = {document_for(model) for model in models}
        if not document_id or not official or doc.get("document_type") != BROCHURE_TYPE:
            raise ValueError(f"{BROCHURES.name}: 브로슈어 문서에 document_id·official_document_id·document_type"
                             f"({BROCHURE_TYPE})이 필요합니다: {document_id!r}")
        if not models or any(model not in targets for model in models) or len(family) != 1:
            raise ValueError(f"{BROCHURES.name}: {document_id} 의 target_models 는 한 사용자 설명서의 대상 모델이어야 "
                             f"합니다: {list(models)}")
        if document_id in manuals or official in manuals.values() or {document_id, official} & seen:
            raise ValueError(f"{BROCHURES.name}: 문서 ID 가 겹칩니다: {document_id}, {official}")
        seen |= {document_id, official}
        out.append({"document_id": document_id, "official_document_id": official,
                    "target_models": models, "family": family.pop()})
    return tuple(out)


def brochure_official_ids() -> dict[str, str]:
    """내부 ID → 공식 인용 ID.  {'inkjet_bro_ko': 'BRO-INKJET-T830', 'laser_bro_ko': 'BRO-LASER-L2805'}"""
    return {doc["document_id"]: doc["official_document_id"] for doc in brochure_documents()}


def brochure_family() -> dict[str, str]:
    """브로슈어 → 같은 제품군의 사용자 설명서.  {'inkjet_bro_ko': 'inkjet_ko', 'laser_bro_ko': 'laser_ko'}"""
    return {doc["document_id"]: doc["family"] for doc in brochure_documents()}


def _whole(key: str, value, minimum: int) -> int:
    """search 의 정수 값 확인(true/false 는 정수로 보지 않는다)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{BROCHURES.name}: search.{key} 는 {minimum} 이상의 정수여야 합니다: {value!r}")
    return value


@lru_cache(maxsize=1)
def search_settings() -> dict:
    """configs/brochures.yaml 의 search. 처음 쓸 때 값을 모두 확인한다(잘못된 값·모르는 키 → ValueError).
    공식 경로는 브로슈어를 켰을 때 warmup() 에서 한 번 불러 잘못된 값이면 서버를 시작하지 않는다.

    돌려주는 값: question_terms(튜플), routing, merge, tail_k, tail_contexts, tail_mode, tail_min_words, asked_model_cells.
    tail_* 는 merge: tail 일 때만 쓰지만 merge: unified 에서도 확인한다(나중에 tail 로 바꿀 때 오타가 숨지 않게).
    - tail_k(1 이상): 브로슈어만 찾은 순위에서 남길 쪽 수(질문 모델이 없는 브로슈어 청크를 뺀 뒤).
    - tail_contexts(0 이상, tail_k 이하): 생성에 보낼 브로슈어 근거의 최대 수(0 = 순위 기록에만 남기고 보내지 않음).
    - tail_mode: replace 또는 append(TAIL_MODES).
    - tail_min_words(0 이상): 브로슈어 근거가 질문 낱말(_budget_fill_signals 와 같은 제목·글 토큰)을 이만큼 이상 담을 때만
      보낸다(0 = 모두).
    - asked_model_cells(true/false, 2026-11-27): 보내는 브로슈어 표 행에서 질문 모델이 없는 모델 칸을 뺀다
      (context_builder.keep_asked_model_cells). false 면 행을 그대로 보낸다."""
    search = _config().get("search") or {}
    if not isinstance(search, dict):
        raise ValueError(f"{BROCHURES.name}: search 는 키-값 묶음이어야 합니다: {search!r}")
    unknown = sorted(set(search) - {"question_terms", *SEARCH_DEFAULTS}, key=str)
    if unknown:
        raise ValueError(f"{BROCHURES.name}: search 에 없는 키(오타?): {unknown}")
    values = {**SEARCH_DEFAULTS, **{k: v for k, v in search.items() if k != "question_terms"}}
    terms = search.get("question_terms")
    if not isinstance(terms, list) or not terms or not all(isinstance(t, str) and t.strip() for t in terms):
        raise ValueError(f"{BROCHURES.name}: search.question_terms 는 비어 있지 않은 문자열 배열이어야 합니다: {terms!r}")
    routing = values["routing"]
    if routing not in ROUTING_MODES:
        raise ValueError(f"{BROCHURES.name}: search.routing 은 {', '.join(ROUTING_MODES)} 중 하나여야 합니다: {routing!r}")
    if values["merge"] not in MERGE_MODES:
        raise ValueError(f"{BROCHURES.name}: search.merge 는 {', '.join(MERGE_MODES)} 중 하나여야 합니다: "
                         f"{values['merge']!r}")
    if values["tail_mode"] not in TAIL_MODES:
        raise ValueError(f"{BROCHURES.name}: search.tail_mode 는 {', '.join(TAIL_MODES)} 중 하나여야 합니다: "
                         f"{values['tail_mode']!r}")
    tail_k = _whole("tail_k", values["tail_k"], 1)
    tail_contexts = _whole("tail_contexts", values["tail_contexts"], 0)
    if tail_contexts > tail_k:
        raise ValueError(f"{BROCHURES.name}: search.tail_contexts 는 tail_k({tail_k}) 이하여야 합니다: {tail_contexts}")
    if not isinstance(values["asked_model_cells"], bool):
        raise ValueError(f"{BROCHURES.name}: search.asked_model_cells 는 true 또는 false 여야 합니다: "
                         f"{values['asked_model_cells']!r}")
    return {"question_terms": tuple(t.strip() for t in terms), "routing": routing, "merge": values["merge"],
            "tail_k": tail_k, "tail_contexts": tail_contexts, "tail_mode": values["tail_mode"],
            "tail_min_words": _whole("tail_min_words", values["tail_min_words"], 0),
            "asked_model_cells": values["asked_model_cells"]}


def mentions_brochure(question: str) -> bool:
    """질문이 브로슈어를 지정했는가(search.question_terms 의 말이 있는가, 예: '브로슈어', '카탈로그')."""
    folded = (question or "").casefold()
    return any(term.casefold() in folded for term in search_settings()["question_terms"])


def brochures_for(targets, question: str) -> list[str]:
    """이 질문에서 함께 검색할 브로슈어(내부 ID, 질문 모델 순서).

    - 질문 모델이 없으면: 질문이 브로슈어를 말할 때만 브로슈어 전부, 아니면 없음.
    - 질문이 브로슈어를 말하면: 질문 모델 가운데 하나라도 대상 모델인 브로슈어.
    - routing=covered: 질문 모델이 모두 어떤 브로슈어의 대상 모델일 때만 그 브로슈어들. 하나라도 아니면 없음
      (DCP-T835DW·MFC-L2885DW·DCP-T530DW 등 브로슈어에 없는 모델 질문은 브로슈어를 보지 않는다).
    - routing=mentioned: 브로슈어를 말하지 않은 질문은 없음.
    """
    documents = brochure_documents()
    mentioned = mentions_brochure(question)
    if not targets:
        return [doc["document_id"] for doc in documents] if mentioned else []
    owners = [next((doc["document_id"] for doc in documents if model in doc["target_models"]), None)
              for model in targets]
    if mentioned:
        return list(dict.fromkeys(owner for owner in owners if owner))
    if search_settings()["routing"] != "covered" or None in owners:
        return []
    return list(dict.fromkeys(owners))
