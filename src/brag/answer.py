"""질문 → 검색 → 답변의 진입점 answer(question, trace).  담당: 장충만 (임시)

평가 실행기와 화면이 모두 이 함수를 부른다.
    python scripts/run_eval.py --questions <파일> --pipeline brag.answer:answer
함수 모양과 오류 규칙은 src/brag/tracing.py 맨 위 설명을 따른다.

지금 구현된 것
- 질문에서 모델명 인식 (brag.models). 평가 정답의 target_models 는 쓰지 않는다(실제 사용자는 질문 문장만 준다).
- 범위 밖 모델만 물으면 근거 없음으로 안내
- BM25 검색 (configs/retrieval.yaml): 질문 모델의 PDF로 제한(route_by_document) + 모델 가산점(model_boost)
- 생성 모델이 아직 없어서, 답변 대신 "검색 결과만" 돌려준다 (meta.generator = "none").
  → 평가에서는 Hit@5·지연만 의미가 있다. Answer Accuracy 는 생성 연결 후에 잰다.

구현할 것 (장충만)
- 생성 연결: 근거 3~5개, 관련 높은 것을 맨 앞에(Lost in the Middle), 실제 받은 근거만 인용,
  조각의 applicable_models 를 프롬프트에 함께 넣어 "이 모델에는 해당 없음"을 판단하게 하기
- 근거 부족 판단(정답형 거부는 오답이므로 너무 엄격하지 않게), 캐싱 또는 쿼리 리라이트
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from functools import lru_cache
from pathlib import Path

import yaml

from .models import detect_models, documents_for
from .retrieval import BM25Retriever, boost_by_models, load_chunks
from .tracing import RetrievalError, Trace

ROOT = Path(__file__).resolve().parents[2]


def _load_config() -> dict:
    cfg = yaml.safe_load((ROOT / "configs" / "retrieval.yaml").read_text(encoding="utf-8"))
    env = os.environ
    if "BRAG_ROUTE" in env:
        cfg["route_by_document"] = env["BRAG_ROUTE"] not in ("0", "false", "False")
    if "BRAG_MODEL_BOOST" in env:
        cfg["model_boost"] = float(env["BRAG_MODEL_BOOST"])
    if "BRAG_CANDIDATES_K" in env:
        cfg["candidates_k"] = int(env["BRAG_CANDIDATES_K"])
    if "BRAG_FINAL_K" in env:
        cfg["final_k"] = int(env["BRAG_FINAL_K"])
    cfg["generator"] = "none"
    cfg["prompt_version"] = "none"
    # 재현성: 어떤 조각 파일로 검색했는지 설정 해시에 들어가게 한다 (조각 규칙이 바뀌면 해시도 바뀜)
    chunks_path = ROOT / cfg["chunks"]
    if chunks_path.exists():
        cfg["chunks_sha256"] = hashlib.sha256(chunks_path.read_bytes()).hexdigest()[:16]
        first = json.loads(chunks_path.open(encoding="utf-8").readline() or "{}")
        cfg["chunker_version"] = first.get("chunker_version")
    return cfg


CONFIG = _load_config()  # 실험 설정 (run_eval 이 run_meta.json 에 해시와 함께 남긴다)


@lru_cache(maxsize=1)
def _index():
    chunks = load_chunks(ROOT / CONFIG["chunks"])
    bm25 = BM25Retriever(chunks, CONFIG["bm25"]["k1"], CONFIG["bm25"]["b"])
    return bm25, {c["chunk_id"]: c for c in chunks}


def citation(chunk: dict) -> dict:
    return {k: chunk.get(k) for k in ("chunk_id", "document_id", "title", "source_url", "page_pdf", "page_label",
                                       "section_title", "applicable_models", "models_source")} | {
        "section": " > ".join(chunk.get("section_path") or [])}


def answer(question: dict, trace: Trace) -> dict:
    text = question["question"]
    found = detect_models(text)

    if found["out_of_scope"] and not found["targets"]:
        return {
            "status": "no_evidence",
            "answer": (f"{', '.join(found['out_of_scope'])}은(는) 이 프로젝트의 대상 모델이 아니어서 답할 수 없습니다. "
                       "대상 모델: 잉크젯 DCP-T530DW/T730DW/T830DW/T835DW, MFC-T930DW, "
                       "레이저 HL-L2464DW, DCP-L2605DW/L2640DW, MFC-L2805DW/L2885DW."),
            "citations": [],
            "meta": {"detected_models": found, **CONFIG},
        }

    try:
        t0 = time.perf_counter()
        bm25, by_id = _index()
        t_index = time.perf_counter()
    except FileNotFoundError as e:
        raise RetrievalError(str(e)) from e

    docs = documents_for(found["targets"]) if CONFIG["route_by_document"] else []
    cands = bm25.search(text, k=CONFIG["candidates_k"], doc_ids=docs)
    t_search = time.perf_counter()
    final = boost_by_models(cands, by_id, found["targets"], CONFIG["model_boost"])[: CONFIG["final_k"]]
    for c in final:  # 여러 쪽에 걸친 조각도 Hit@k 에서 정확히 판정되도록 쪽 범위를 남긴다
        ch = by_id[c["chunk_id"]]
        c["page_pdf"], c["page_pdf_end"] = ch["page_pdf"], ch.get("page_pdf_end", ch["page_pdf"])
    t_boost = time.perf_counter()

    trace.retrieval = {
        "retriever": "bm25" + ("+route" if docs else "") + (f"+boost{CONFIG['model_boost']}" if CONFIG["model_boost"] and found["targets"] else ""),
        "detected_models": found,
        "documents": docs,
        "candidates": {"bm25": cands},
        "final_ranking": final,
        "final_context_ids": [c["chunk_id"] for c in final],
        "latency_ms": {"index_load": round((t_index - t0) * 1000, 1), "bm25": round((t_search - t_index) * 1000, 1),
                       "boost": round((t_boost - t_search) * 1000, 1)},
    }
    if not final:
        return {"status": "no_evidence", "answer": "매뉴얼에서 관련 근거를 찾지 못했습니다.", "citations": [],
                "meta": {"detected_models": found, "generator": "none"}}

    # TODO(생성 담당): 여기서 final 조각들로 생성 모델을 불러 답변을 만든다. trace.add_call(...) 로 토큰 기록.
    cites = [citation(by_id[c["chunk_id"]]) for c in final[: CONFIG["citations_k"]]]
    return {
        "status": "answered",
        "answer": "[생성 모델 미연결] 아래는 검색된 근거입니다. 답변 문장은 생성 모델을 연결한 뒤 만들어집니다.",
        "citations": cites,
        "meta": {"detected_models": found, "generator": "none", "retriever": trace.retrieval["retriever"]},
    }
