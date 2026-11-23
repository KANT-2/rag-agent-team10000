"""Brother RAG Agent 화면.  담당: 장충만

실행 (저장소 루트):
    streamlit run app/streamlit_app.py

평가 실행기와 같은 runner.run_one 을 써서 60초 제한·재시도·상태 구분이 평가와 똑같이 적용된다.
파이프라인은 사이드바에서 고른다.
- 실제 파이프라인 (brag.answer:answer): 실제 매뉴얼 검색 + 고른 생성 모델로 답변
- 데모: 화면 동작 확인용 가짜 (실제 검색·생성 아님)

생성 모델 비교 (발제문: 같은 검색 결과·같은 프롬프트로 생성 모델 2개 이상 비교)
- 사이드바에서 생성 모델을 여러 개 고르면, 검색은 한 번만 하고 모든 모델이 같은 근거를 받아 답한다.
- 모델별로 답변·인용·처리 상태·응답 시간·토큰·비용을 나란히 보여 준다.
- Claude 모델은 configs/generation.yaml 의 allow_external_api 가 true 일 때만 고를 수 있다.
"""
from __future__ import annotations

import sys
import time
from functools import partial
from pathlib import Path

import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import catalog, detect_models  # noqa: E402
from brag.runner import load_pipeline, run_one  # noqa: E402

REAL, DEMO = "brag.answer:answer", "brag.demo_pipeline:answer"
PIPELINES = {
    "실제 파이프라인 (brag.answer:answer)": REAL,
    "데모 — 가짜 답변 (brag.demo_pipeline:answer)": DEMO,
}
STATUS_LABEL = {
    "answered": ("정상 답변", "success"),
    "no_evidence": ("근거 부족 — 자료에서 확인할 수 없음", "warning"),
    "retrieval_error": ("검색 오류", "error"),
    "generation_error": ("생성 오류", "error"),
    "pipeline_error": ("처리 오류 (코드 확인 필요)", "error"),
    "timeout": ("시간 초과 (60초)", "error"),
}
# 적용 모델이 원문 표시로 확인되지 않은 경우만 괄호로 알린다 (data_contract.md 2절 models_source)
MODELS_SOURCE_LABEL = {
    "document_default": "절에 모델 표시 없음 — 문서 전체 모델로 둠",
    "unresolved": "적용 모델 미확인",
}
RETRIEVER_LABEL = {"bm25": "BM25 (기준점)", "vector": "A. Vector", "hybrid": "B. Hybrid",
                   "hybrid_rerank": "C. Hybrid + 재정렬"}

st.set_page_config(page_title="Brother RAG Agent — 만팀", page_icon="🖨️", layout="wide")
eval_cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}
TIMEOUT, RETRIES, PRICES = eval_cfg.get("timeout_s", 60), eval_cfg.get("max_retries", 1), eval_cfg.get("prices")


@st.cache_resource(show_spinner="검색 모델을 불러오는 중… (앱을 켤 때 한 번, 약 20초)")
def warm_pipeline():
    """실제 파이프라인의 모델·색인을 앱 시작 때 한 번만 올린다 (첫 질문이 느려지지 않게)."""
    from brag import answer
    return answer.warmup(), answer.CONFIG["retriever"], answer.default_generator_spec(), answer.generator_options()


def models_text(c: dict) -> str:
    """근거의 적용 모델. 범위 밖 모델 전용이면 '대상 모델 없음', 출처가 불확실하면 괄호로 표시."""
    models = ", ".join(c.get("applicable_models") or []) or "대상 모델 없음"
    src = MODELS_SOURCE_LABEL.get(c.get("models_source"))
    return f"{models} ({src})" if src else models


def cost_text(rec: dict) -> str:
    if rec.get("cost") is None:
        return "미산정"
    return f"{rec['cost']:.4f} {rec.get('cost_currency') or 'USD'}"


def show_result(rec: dict, title: str | None = None) -> None:
    """답변 레코드 1개(모델 1개)를 그린다."""
    if title:
        st.subheader(title)
    label, kind = STATUS_LABEL.get(rec["status"], (rec["status"], "error"))
    getattr(st, kind)(f"처리 상태: {label}")
    if rec.get("answer"):
        st.markdown("**답변**")
        st.write(rec["answer"])
    if rec.get("error"):
        st.caption(f"오류: {rec['error']['type']} — {rec['error']['message']}")

    st.markdown("**근거 (실제 인용한 문서·페이지)**")
    if rec.get("citations"):
        st.dataframe([{
            "문서": c.get("title") or c.get("document_id"), "PDF 쪽": c.get("page_pdf"), "인쇄 쪽": c.get("page_label"),
            "절": c.get("section"), "적용 모델": models_text(c), "chunk_id": c.get("chunk_id"), "URL": c.get("source_url"),
        } for c in rec["citations"]], width="stretch")
    else:
        st.write("인용한 근거 없음")

    meta = rec.get("meta") or {}
    served = meta.get("generator_model") or meta.get("generator") or "-"
    m = st.columns(4)
    m[0].metric("생성 모델", served)
    m[1].metric("응답 시간", f"{rec['latency_ms_total']:.0f} ms", help=f"시도 {rec['attempts']}회")
    m[2].metric("토큰 (입력/출력)", f"{rec['tokens']['input']}/{rec['tokens']['output']}")
    m[3].metric("비용", cost_text(rec))


# ---------------------------------------------------------------- 사이드바

with st.sidebar:
    st.header("설정")
    choice = st.radio("파이프라인", list(PIPELINES), index=0)
    specs: list[str] = []
    if PIPELINES[choice] == REAL:
        warm, retriever, default_spec, options = warm_pipeline()
        st.caption(f"검색: {RETRIEVER_LABEL.get(retriever, retriever)}")
        for key in ("retrieval_warning", "generator_warning"):
            if warm.get(key):
                st.warning(warm[key])
        usable = {o["spec"]: o["label"] for o in options if o["available"]}
        locked = [o for o in options if not o["available"]]
        default = [default_spec] if default_spec in usable else [next(iter(usable))]
        specs = st.multiselect("생성 모델 (여러 개 고르면 같은 근거로 비교)", list(usable), default=default,
                               format_func=usable.get)
        if locked:
            st.caption("사용 불가: " + ", ".join(o["label"] for o in locked)
                       + " — 외부 API 전송이 꺼져 있습니다 (configs/generation.yaml 의 allow_external_api)")
    st.caption(f"제한 시간 {TIMEOUT}초 · 네트워크·5xx 오류만 {RETRIES}회 재시도")
    st.subheader("대상 모델")
    st.write(", ".join(catalog()["targets"]))

# ---------------------------------------------------------------- 본문

st.title("Brother 프린터·복합기 기술지원 RAG Agent")
st.caption("공식 한국어 매뉴얼 2종에서 모델별 근거를 찾아 답하고, 문서와 페이지를 표시합니다.")
if PIPELINES[choice] == DEMO:
    st.info("데모 파이프라인은 화면 확인용 가짜입니다. 실제 매뉴얼을 검색하지 않습니다.")

question = st.text_area("질문 (모델명을 포함해 주세요)", placeholder="예: DCP-T830DW에 다용도 용지함이 있나요?")
ask = st.button("질문하기", type="primary", disabled=not question.strip() or (PIPELINES[choice] == REAL and not specs))

if ask and question.strip():
    found = detect_models(question)
    no_model_note = "없음" if (found["out_of_scope"] or found["unknown"]) else "없음 (모델명 없이 전체 검색)"
    st.markdown(f"**인식한 대상 모델:** {', '.join(found['targets']) or no_model_note}")
    if found["out_of_scope"]:
        st.markdown(f"**범위 밖 모델:** {', '.join(found['out_of_scope'])}")
    if found["unknown"]:
        st.markdown(f"**알 수 없는 모델명:** {', '.join(found['unknown'])}")

    q = {"question_id": f"ui-{int(time.time())}", "question": question.strip(), "type": None, "target_models": []}
    fn = load_pipeline(PIPELINES[choice])

    if PIPELINES[choice] == DEMO:
        with st.spinner("답변을 만드는 중…"):
            rec, retrieval = run_one(fn, q, TIMEOUT, RETRIES, PRICES)
        results = [rec]
    else:
        # 1) 검색 한 번 (생성 없음) → 2) 고른 모델마다 같은 근거로 생성
        shared: dict = {}
        with st.spinner("매뉴얼을 검색하는 중…"):
            base, retrieval = run_one(partial(fn, generator="none", shared_retrieval=shared), q, TIMEOUT, RETRIES, PRICES)
        if base["status"] != "answered" or not shared:  # 검색 오류·범위 밖 모델 등: 생성할 근거가 없음
            results = [base]
        else:
            st.caption(f"검색 시간 {base['latency_ms_total']:.0f} ms · 모든 생성 모델이 같은 근거 "
                       f"{len(shared[q['question']].get('final_context_ids') or [])}개를 받습니다 "
                       "(아래 응답 시간은 생성 시간만)")
            results = []
            for spec in specs:
                if spec == "none":
                    results.append(base)
                    continue
                with st.spinner(f"{spec} 로 답변을 만드는 중…"):
                    rec, _ = run_one(partial(fn, generator=spec, shared_retrieval=shared), q, TIMEOUT, RETRIES, PRICES)
                results.append(rec)

    if len(results) == 1:
        show_result(results[0])
    else:
        st.subheader("생성 모델 비교 (같은 근거·같은 프롬프트)")
        for col, rec in zip(st.columns(len(results)), results):
            with col:
                show_result(rec, title=(rec.get("meta") or {}).get("generator"))

    with st.expander("검색 후보 (순위·점수)"):
        st.json(retrieval)
