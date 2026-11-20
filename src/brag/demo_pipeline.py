"""데모 파이프라인 — 평가 실행기·채점기가 작동하는지 확인하는 용도. **실제 검색·생성이 아니다.**

PDF를 읽지 않고, 정답도 보지 않는다. 질문 문장으로 가짜 chunk_id를 만들어 돌려줄 뿐이라
Hit@5 가 낮게 나오는 것이 정상이다. 실제 파이프라인을 만들 때 함수 모양(인자·반환값)을 참고한다.

환경변수로 상황을 흉내 낼 수 있다 (실행기 시험용).
- BRAG_DEMO_SLEEP_QID=<question_id>   그 질문에서 오래 멈춤 → 시간 초과
- BRAG_DEMO_FLAKY_QID=<question_id>   첫 시도에서 네트워크 오류(RetryableError) → 재시도 후 성공
"""
from __future__ import annotations

import hashlib
import os
import time

from .tracing import RetryableError, Trace

DEMO_MODEL = "demo-no-llm"
_flaky_seen: set[str] = set()


def answer(question: dict, trace: Trace) -> dict:
    qid = question["question_id"]
    if qid == os.environ.get("BRAG_DEMO_SLEEP_QID"):
        time.sleep(float(os.environ.get("BRAG_DEMO_SLEEP_S", "5")))
    if qid == os.environ.get("BRAG_DEMO_FLAKY_QID") and qid not in _flaky_seen:
        _flaky_seen.add(qid)
        trace.add_call(DEMO_MODEL, input_tokens=100, output_tokens=0, cost_usd=0.0)
        raise RetryableError("demo: 연결이 끊긴 상황을 흉내 냄", stage="generation")

    # 가짜 검색: 질문 문장 해시로 쪽 번호를 만든다 (정답과 무관).
    h = int(hashlib.sha1(question["question"].encode("utf-8")).hexdigest(), 16)
    doc = "inkjet_ko" if any(m.startswith(("DCP-T", "MFC-T")) for m in question.get("target_models", [])) else "laser_ko"
    vector = [{"chunk_id": f"{doc}:p{(h >> (8 * i)) % 400 + 1:04d}:001", "rank": i + 1, "score": round(0.9 - 0.05 * i, 3)}
              for i in range(5)]
    trace.retrieval = {"retriever": "demo", "candidates": {"vector": vector},
                       "final_context_ids": [c["chunk_id"] for c in vector[:3]]}

    trace.add_call(DEMO_MODEL, input_tokens=800, output_tokens=60, cost_usd=0.0, measured=False)
    if question.get("type") == "no_evidence":
        return {"status": "no_evidence", "answer": "(데모) 매뉴얼에서 근거를 찾지 못했습니다.", "citations": []}
    top = vector[0]
    return {
        "status": "answered",
        "answer": "(데모) 실제 답변이 아닙니다.",
        "citations": [{"chunk_id": top["chunk_id"], "document_id": doc,
                       "page_pdf": int(top["chunk_id"].split(":p")[1][:4])}],
        "meta": {"generator": DEMO_MODEL, "prompt_version": "demo"},
    }
