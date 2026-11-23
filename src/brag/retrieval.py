"""검색: A Vector / B BM25+Vector Hybrid(RRF) / C Hybrid+재정렬.  담당: 양성용 (임시)

이미 구현된 것
- rrf_fuse(): 여러 검색기 순위를 RRF로 합치기 (Cormack et al. 2009, k=60)
- filter_by_models(): 질문 모델에 맞지 않는 조각 빼기 (엄격 필터 — 아래 주의 참고)
- BM25Retriever (2026-11-20 Claude 기본형): Robertson BM25(k1, b), 토큰화는 brag.textproc
  (한글 2글자 bigram + 모델명 통째, 추가 설치 없음). 문서 제한(doc_ids) 지원.
- boost_by_models(): 질문 모델이 applicable_models 에 있으면 가산점 (거르지 않음)

구현할 것 (양성용)
- VectorRetriever: BGE-M3 등 임베딩 (PC 실행 가능 여부 측정)
- Hybrid: rrf_fuse 로 BM25 + Vector 결합
- Reranker: cross-encoder 재정렬 (후보 수와 P95 지연 함께 기록)

검색 결과 한 개의 모양 (docs/data_contract.md 3절 candidates 항목과 같음)
    {"chunk_id": "laser_ko:p0123:002", "rank": 1, "score": 12.3}
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

from .textproc import tokenize

UNSCOPED_SOURCES = {"document_default", "unresolved"}


def load_chunks(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} 가 없습니다. 먼저 python scripts/build_chunks.py 를 실행하세요.")
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


class BM25Retriever:
    """B 구성에 들어갈 키워드 검색 (Robertson & Zaragoza 2009 의 BM25).

    점수(문서 d, 질의 q) = Σ_t∈q  idf(t) · tf(t,d)·(k1+1) / (tf(t,d) + k1·(1 − b + b·|d|/avgdl))
    idf(t) = ln(1 + (N − df + 0.5) / (df + 0.5))   (음수가 나오지 않는 Lucene 방식)
    """

    def __init__(self, chunks: list[dict], k1: float = 1.2, b: float = 0.75,
                 query_tokenizer: Callable[[str], list[str]] | None = None):
        """query_tokenizer 를 주지 않으면 질문도 조각과 같은 textproc.tokenize 로 자른다(기존과 같음).
        주면 질문 쪽만 그 함수로 자른다(2026-11-23, 공식 경로의 textproc.query_tokens)."""
        self.chunks, self.k1, self.b = chunks, k1, b
        self.query_tokenizer = query_tokenizer or tokenize
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.doc_len = []
        for i, c in enumerate(chunks):
            tf = Counter(tokenize(c["text"]))
            self.doc_len.append(sum(tf.values()))
            for t, n in tf.items():
                self.postings[t].append((i, n))
        n = len(chunks)
        self.avgdl = (sum(self.doc_len) / n) if n else 0.0
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def search(self, query: str, models: list[str] | None = None, k: int = 50,
               doc_ids: list[str] | None = None) -> list[dict]:
        """상위 k개. doc_ids 를 주면 그 PDF 안에서만 찾는다. models 는 여기서 쓰지 않는다(가산점은 boost_by_models)."""
        allowed = set(doc_ids or [])
        scores: dict[int, float] = defaultdict(float)
        for t in set(self.query_tokenizer(query)):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, tf in self.postings[t]:
                if allowed and self.chunks[i]["document_id"] not in allowed:
                    continue
                norm = tf + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl)
                scores[i] += idf * tf * (self.k1 + 1) / norm
        top = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:k]
        return [{"chunk_id": self.chunks[i]["chunk_id"], "rank": r, "score": round(s, 4)}
                for r, (i, s) in enumerate(top, 1)]


def boost_by_models(ranked: list[dict], chunk_by_id: dict[str, dict], models: list[str], boost: float) -> list[dict]:
    """질문 모델이 조각의 applicable_models 에 있으면 점수 × (1 + boost). 순위를 다시 매긴다.

    조각을 버리지 않는다. "X 모델에서 되나요?"의 '안 된다' 근거(X가 빠진 조각)가 남아 있게 하기 위해서다.
    결과 각 항목에 rank_before(원래 순위)와 model_match 를 남긴다.
    """
    want = set(models or [])
    out = []
    for c in ranked:
        match = bool(want & set(chunk_by_id[c["chunk_id"]].get("applicable_models") or []))
        score = c["score"] * (1 + boost) if (want and boost and match) else c["score"]
        out.append({"chunk_id": c["chunk_id"], "score": round(score, 4), "rank_before": c["rank"], "model_match": match})
    out.sort(key=lambda x: (-x["score"], x["rank_before"]))
    for r, c in enumerate(out, 1):
        c["rank"] = r
    return out


def rrf_fuse(rankings: dict[str, list[dict]], k: int = 60, top_n: int | None = None,
             weights: dict[str, float] | None = None) -> list[dict]:
    """여러 순위 목록을 RRF로 합친다. 점수 = Σ 가중치 / (k + 순위).

    rankings: {"vector": [{"chunk_id", "rank", "score"}, ...], "bm25": [...]}
    weights: 검색기별 가중치. 생략한 검색기는 1.0을 사용한다.
    같은 chunk_id 는 한 번만 남는다(중복 제거). 결과에는 각 검색기의 원래 순위도 남긴다.
    """
    weights = weights or {}
    fused: dict[str, dict] = {}
    for name, ranked in rankings.items():
        weight = float(weights.get(name, 1.0))
        for item in ranked:
            cid = item["chunk_id"]
            row = fused.setdefault(cid, {"chunk_id": cid, "score": 0.0, "ranks": {}})
            row["score"] += weight / (k + item["rank"])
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


# ---------------------------------------------------------------- A. Vector / C. 재정렬
# 모델 실행은 sentence-transformers(PyTorch)가 필요하다. 테스트·설치 없는 PC를 위해
# 검색기 클래스는 "문장 → 벡터" / "(질문, 조각) → 점수" 함수를 주입받는다(load_* 함수가 실제 모델을 만든다).


def load_st_encoder(model_name: str, device: str | None = None, max_seq_length: int = 512, batch_size: int = 16):
    """sentence-transformers 임베딩 모델 → encode(texts) 함수. 벡터는 길이 1로 정규화된다(내적 = 코사인 유사도)."""
    import torch
    from sentence_transformers import SentenceTransformer

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = SentenceTransformer(model_name, device=device)
    if device == "cuda":
        model.half()
    model.max_seq_length = max_seq_length

    def encode(texts: list[str]):
        return model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                            convert_to_numpy=True, show_progress_bar=len(texts) > 200).astype("float32")
    encode.device = device
    return encode


def load_st_cross_encoder(model_name: str, device: str | None = None, max_length: int = 512, batch_size: int = 16):
    """sentence-transformers CrossEncoder 재정렬 모델 → score(pairs) 함수."""
    import torch
    from sentence_transformers import CrossEncoder

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = CrossEncoder(model_name, device=device, max_length=max_length)
    if device == "cuda":
        model.model.half()

    def score(pairs: list[tuple[str, str]]):
        return [float(s) for s in model.predict(pairs, batch_size=batch_size, show_progress_bar=False)]
    score.device = device
    return score


class VectorRetriever:
    """A 구성의 임베딩 검색 (기본 모델 BAAI/bge-m3 dense, Chen et al. 2024).

    조각 벡터는 한 번 계산해 indexes/ 에 저장한다(Git 제외). 조각 파일 해시가 같으면 다시 계산하지 않는다.
    """

    def __init__(self, chunks: list[dict], encode, cache_path: Path | None = None,
                 require_cache: bool = False, query_encode=None):
        """require_cache=True 이면 저장된 색인이 없거나 청크와 맞지 않을 때 새로 만들지 않고 FileNotFoundError.
        (공식 서버: 시작할 때 몰래 전체 청크를 유료 임베딩하지 않게 한다. 색인은 scripts/build_official_index.py 로 만든다.)
        query_encode: 질문 임베딩 함수(생략하면 encode). 공식 경로는 LRU 캐시·시간 제한이 붙은 함수를 넣는다.
        """
        import numpy as np

        self.chunks, self.encode = chunks, encode
        self.query_encode = query_encode or encode
        ids = [c["chunk_id"] for c in chunks]
        self.matrix = self._load_cache(cache_path, ids) if cache_path else None
        self.from_cache = self.matrix is not None
        if self.matrix is None:
            if require_cache:
                raise FileNotFoundError(
                    f"{cache_path} 벡터 색인이 없거나 현재 청크와 맞지 않습니다. "
                    "먼저 python scripts/build_official_index.py 를 실행하세요.")
            self.matrix = encode([c["text"] for c in chunks])
            if cache_path:
                self._save_cache(Path(cache_path), ids)
        self.doc_of = np.array([c["document_id"] for c in chunks])

    @staticmethod
    def _load_cache(cache_path: Path, ids: list[str]):
        """저장본이 있고 청크 ID 목록·행 수가 모두 맞을 때만 읽는다. 아니면 None."""
        import numpy as np

        cache_path = Path(cache_path)
        ids_path = Path(str(cache_path) + ".ids.json")
        if not (cache_path.exists() and ids_path.exists()):
            return None
        if json.loads(ids_path.read_text(encoding="utf-8")) != ids:
            return None
        matrix = np.load(cache_path)
        # 쓰다 만 파일이나 다른 청크의 색인을 조용히 쓰지 않는다(벡터 순서가 청크와 어긋나면 검색이 틀린다).
        if matrix.ndim != 2 or matrix.shape[0] != len(ids):
            return None
        return matrix

    def _save_cache(self, cache_path: Path, ids: list[str]) -> None:
        """임시 파일에 다 쓴 뒤 os.replace 로 바꾼다. 다른 프로세스가 쓰다 만 파일을 읽지 않는다."""
        import os

        import numpy as np

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_name(f"{cache_path.stem}.{os.getpid()}.tmp.npy")
        np.save(tmp, self.matrix)
        os.replace(tmp, cache_path)
        ids_path = Path(str(cache_path) + ".ids.json")
        tmp_ids = ids_path.with_name(f"{ids_path.name}.{os.getpid()}.tmp")
        tmp_ids.write_text(json.dumps(ids), encoding="utf-8")
        os.replace(tmp_ids, ids_path)

    def search(self, query: str, models: list[str] | None = None, k: int = 50,
               doc_ids: list[str] | None = None) -> list[dict]:
        return self.search_many([query], k=k, doc_ids=doc_ids)[0]

    def search_many(self, queries: list[str], k: int = 50, doc_ids: list[str] | None = None,
                    timeout: float | None = None) -> list[list[dict]]:
        """질의 여러 개를 임베딩 호출 한 번으로 찾는다(공식 경로의 원문·모델명 뺀 질의: API 왕복 2번 → 1번).
        timeout 은 그 임베딩 호출의 시간 제한(초). 주지 않으면 query_encode 의 기본값을 쓴다."""
        if not queries:
            return []
        texts = list(queries)
        vectors = self.query_encode(texts) if timeout is None else self.query_encode(texts, timeout=timeout)
        return [self._rank(q, k, doc_ids) for q in vectors]

    def _rank(self, q, k: int, doc_ids: list[str] | None) -> list[dict]:
        import numpy as np

        sims = self.matrix @ q
        if doc_ids:
            sims = np.where(np.isin(self.doc_of, doc_ids), sims, -np.inf)
        top = np.argsort(-sims)[:k]
        return [{"chunk_id": self.chunks[i]["chunk_id"], "rank": r, "score": round(float(sims[i]), 4)}
                for r, i in enumerate(top, 1) if np.isfinite(sims[i])]


def passage_text(chunk: dict, with_models: bool = False) -> str:
    """재정렬기에 넣을 조각 글. with_models 이면 적용 모델을 맨 앞에 적는다."""
    if not with_models:
        return chunk["text"]
    models = ", ".join(chunk.get("applicable_models") or []) or "대상 모델 없음"
    return f"[적용 모델: {models}]\n{chunk['text']}"


class Reranker:
    """C 구성의 재정렬 (기본 모델 BAAI/bge-reranker-v2-m3, cross-encoder — Nogueira & Cho 2019 방식).

    질문과 조각을 함께 읽혀 관련도를 다시 매긴다. 결과에 rank_before(재정렬 전 순위)를 남긴다.
    """

    def __init__(self, score):
        self.score = score

    def rerank(self, query: str, candidates: list[dict], chunk_by_id: dict[str, dict], top_n: int | None = None,
               passage_models: bool = False) -> list[dict]:
        """passage_models=True 이면 조각 앞에 "[적용 모델: …]" 줄을 붙여 재정렬기가 모델 적용 여부도 읽게 한다."""
        if not candidates:
            return []
        scores = self.score([(query, passage_text(chunk_by_id[c["chunk_id"]], passage_models)) for c in candidates])
        out = [{"chunk_id": c["chunk_id"], "score": round(s, 4), "rank_before": c["rank"]} for c, s in zip(candidates, scores)]
        out.sort(key=lambda x: (-x["score"], x["rank_before"]))
        for r, c in enumerate(out, 1):
            c["rank"] = r
        return out[:top_n] if top_n else out
