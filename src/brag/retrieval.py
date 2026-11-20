"""검색: A Vector / B BM25+Vector Hybrid(RRF) / C Hybrid+재정렬.  담당: 양성용 (임시)

이미 구현된 것 (공통 약속이라 먼저 만들어 둠)
- rrf_fuse(): 여러 검색기 순위를 RRF로 합치기 (Cormack et al. 2009, k=60)
- filter_by_models(): 질문 모델에 맞지 않는 조각 빼기

구현할 것
- BM25Retriever: 한국어 형태소(Kiwi) + 모델명·오류 코드는 쪼개지 않기
- VectorRetriever: BGE-M3 등 임베딩 (PC 실행 가능 여부 측정)
- Reranker: cross-encoder 재정렬 (후보 수와 P95 지연 함께 기록)

검색 결과 한 개의 모양 (docs/data_contract.md 3절 candidates 항목과 같음)
    {"chunk_id": "laser_ko:p0123:002", "rank": 1, "score": 12.3}
"""
from __future__ import annotations

UNSCOPED_SOURCES = {"document_default", "unresolved"}


def rrf_fuse(rankings: dict[str, list[dict]], k: int = 60, top_n: int | None = None) -> list[dict]:
    """여러 순위 목록을 RRF로 합친다. 점수 = Σ 1 / (k + 순위).

    rankings: {"vector": [{"chunk_id", "rank", "score"}, ...], "bm25": [...]}
    같은 chunk_id 는 한 번만 남는다(중복 제거). 결과에는 각 검색기의 원래 순위도 남긴다.
    """
    fused: dict[str, dict] = {}
    for name, ranked in rankings.items():
        for item in ranked:
            cid = item["chunk_id"]
            row = fused.setdefault(cid, {"chunk_id": cid, "score": 0.0, "ranks": {}})
            row["score"] += 1.0 / (k + item["rank"])
            row["ranks"][name] = item["rank"]
    out = sorted(fused.values(), key=lambda r: (-r["score"], min(r["ranks"].values()), r["chunk_id"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
        r["score"] = round(r["score"], 6)
    return out[:top_n] if top_n else out


def filter_by_models(chunks: list[dict], models: list[str], keep_unscoped: bool = True) -> list[dict]:
    """질문 모델에 해당하는 조각만 남긴다.

    - models 가 비어 있으면(질문에 모델명이 없으면) 거르지 않는다.
    - applicable_models 가 질문 모델과 하나라도 겹치면 남긴다.
    - models_source 가 document_default/unresolved 인 조각은 keep_unscoped=True 일 때 남긴다
      (적용 모델을 확인하지 못했다고 버리면 근거를 놓칠 수 있음. 실험으로 비교할 것).

    ⚠ 주의 (2026-11-20 조각 v0.1 검증 결과): "X 모델에서 ○○ 되나요?" 같은 유사 제품 구분 질문은
    **X가 빠진 조각**(예: ADF 절의 관련 모델에 DCP-T530DW 없음)이 바로 "안 된다"의 근거다.
    이 함수로 엄격히 거르면 그 근거가 사라진다. 검색에서는 모델 일치를 가산점(재정렬·순위 보정)으로 쓰고,
    생성 단계에 각 조각의 applicable_models 를 함께 보여 주는 방식을 먼저 시험할 것.
    """
    if not models:
        return list(chunks)
    want = set(models)
    out = []
    for c in chunks:
        if want & set(c.get("applicable_models") or []):
            out.append(c)
        elif keep_unscoped and c.get("models_source") in UNSCOPED_SOURCES:
            out.append(c)
    return out


class BM25Retriever:
    """B 구성의 키워드 검색. 3단계에서 기본형을 만들 예정."""

    def search(self, query: str, models: list[str], k: int = 50) -> list[dict]:
        raise NotImplementedError("BM25 검색 미구현")


class VectorRetriever:
    """A 구성의 임베딩 검색."""

    def search(self, query: str, models: list[str], k: int = 50) -> list[dict]:
        raise NotImplementedError("Vector 검색 미구현")


class Reranker:
    """C 구성의 재정렬. candidates 를 받아 rank/score 를 다시 매기고 rank_before 를 남긴다."""

    def rerank(self, query: str, candidates: list[dict], top_n: int = 5) -> list[dict]:
        raise NotImplementedError("재정렬 미구현")
