"""제품 브로슈어 2종(BRO-INKJET-T830, BRO-LASER-L2805 — 공지 #735)의 등록 정보와 검색 경로 규칙 (2026-11-26).

configs/brochures.yaml 에서 읽는다.
- documents: 조각 만들기(scripts/build_brochure_chunks.py)와 같은 목록. 여기서는 내부 ID, 공식 인용 ID, 대상 모델과 그 모델의
  사용자 설명서(같은 제품군)만 쓴다.
- search: 공식 경로가 어떤 질문에서 브로슈어를 함께 검색할지(question_terms, routing).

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


@lru_cache(maxsize=1)
def search_settings() -> dict:
    """configs/brochures.yaml 의 search({question_terms, routing}). 처음 쓸 때 값을 확인한다(모르는 routing → ValueError).
    공식 경로는 브로슈어를 켰을 때 warmup() 에서 한 번 불러 잘못된 값이면 서버를 시작하지 않는다."""
    search = _config().get("search") or {}
    terms = search.get("question_terms")
    routing = search.get("routing", "covered")
    if not isinstance(terms, list) or not terms or not all(isinstance(t, str) and t.strip() for t in terms):
        raise ValueError(f"{BROCHURES.name}: search.question_terms 는 비어 있지 않은 문자열 배열이어야 합니다: {terms!r}")
    if routing not in ROUTING_MODES:
        raise ValueError(f"{BROCHURES.name}: search.routing 은 {', '.join(ROUTING_MODES)} 중 하나여야 합니다: {routing!r}")
    return {"question_terms": tuple(t.strip() for t in terms), "routing": routing}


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
