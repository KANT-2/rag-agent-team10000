"""Brother RAG Agent 화면 (뼈대).  담당: 장충만 (임시)

실행 (저장소 루트):
    streamlit run app/streamlit_app.py

평가 실행기와 같은 runner.run_one 을 써서 60초 제한·재시도·상태 구분이 평가와 똑같이 적용된다.
파이프라인은 사이드바에서 고른다.
- 데모: 화면 동작 확인용 가짜 (실제 검색·생성 아님)
- brag.answer:answer: 실제 파이프라인 (검색·생성이 연결되기 전에는 '검색 오류'로 표시됨)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import catalog, detect_models  # noqa: E402
from brag.runner import load_pipeline, run_one  # noqa: E402

PIPELINES = {
    "실제 파이프라인 (brag.answer:answer)": "brag.answer:answer",
    "데모 — 가짜 답변 (brag.demo_pipeline:answer)": "brag.demo_pipeline:answer",
}
STATUS_LABEL = {
    "answered": ("정상 답변", "success"),
    "no_evidence": ("근거 부족 — 자료에서 확인할 수 없음", "warning"),
    "retrieval_error": ("검색 오류", "error"),
    "generation_error": ("생성 오류", "error"),
    "pipeline_error": ("처리 오류 (코드 확인 필요)", "error"),
    "timeout": ("시간 초과 (60초)", "error"),
}

RETRIEVER_LABEL = {"bm25": "BM25 (기준점)", "vector": "A. Vector", "hybrid": "B. Hybrid",
                   "hybrid_rerank": "C. Hybrid + 재정렬"}

st.set_page_config(page_title="Brother RAG Agent — 만팀", page_icon="🖨️", layout="wide")
eval_cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}


@st.cache_resource(show_spinner="검색 모델을 불러오는 중… (앱을 켤 때 한 번, 약 20초)")
def warm_pipeline():
    """실제 파이프라인의 모델·색인을 앱 시작 때 한 번만 올린다 (첫 질문이 느려지지 않게)."""
    from brag import answer
    return answer.warmup(), answer.CONFIG["retriever"], answer.CONFIG["generation"]["generator"]


with st.sidebar:
    st.header("설정")
    choice = st.radio("파이프라인", list(PIPELINES), index=0)
    if "demo" not in PIPELINES[choice]:
        warm, retriever, generator = warm_pipeline()
        st.caption(f"검색: {RETRIEVER_LABEL.get(retriever, retriever)} · 생성: {generator}")
        for key in ("retrieval_warning", "generator_warning"):
            if warm.get(key):
                st.warning(warm[key])
    st.caption(f"제한 시간 {eval_cfg.get('timeout_s', 60)}초 · 네트워크·5xx 오류만 {eval_cfg.get('max_retries', 1)}회 재시도")
    st.subheader("대상 모델")
    st.write(", ".join(catalog()["targets"]))

st.title("Brother 프린터·복합기 기술지원 RAG Agent")
st.caption("공식 한국어 매뉴얼 2종에서 모델별 근거를 찾아 답하고, 문서와 페이지를 표시합니다.")
if "demo" in PIPELINES[choice]:
    st.info("데모 파이프라인은 화면 확인용 가짜입니다. 실제 매뉴얼을 검색하지 않습니다.")

question = st.text_area("질문 (모델명을 포함해 주세요)", placeholder="예: DCP-T830DW에 다용도 용지함이 있나요?")
ask = st.button("질문하기", type="primary", disabled=not question.strip())

if ask and question.strip():
    found = detect_models(question)
    no_model_note = "없음" if (found["out_of_scope"] or found["unknown"]) else "없음 (모델명 없이 전체 검색)"
    st.markdown(f"**인식한 대상 모델:** {', '.join(found['targets']) or no_model_note}")
    if found["out_of_scope"]:
        st.markdown(f"**범위 밖 모델:** {', '.join(found['out_of_scope'])}")
    if found["unknown"]:
        st.markdown(f"**알 수 없는 모델명:** {', '.join(found['unknown'])}")

    q = {"question_id": f"ui-{int(time.time())}", "question": question.strip(), "type": None, "target_models": []}
    with st.spinner("검색하고 답변을 만드는 중…"):
        rec, retrieval = run_one(load_pipeline(PIPELINES[choice]), q,
                                 eval_cfg.get("timeout_s", 60), eval_cfg.get("max_retries", 1), eval_cfg.get("prices"))

    label, kind = STATUS_LABEL.get(rec["status"], (rec["status"], "error"))
    getattr(st, kind)(f"처리 상태: {label}")
    if rec.get("answer"):
        st.subheader("답변")
        st.write(rec["answer"])
    if rec.get("error"):
        st.caption(f"오류: {rec['error']['type']} — {rec['error']['message']}")

    st.subheader("근거 (실제 인용한 문서·페이지)")
    if rec.get("citations"):
        st.dataframe([{
            "문서": c.get("title") or c.get("document_id"), "PDF 쪽": c.get("page_pdf"), "인쇄 쪽": c.get("page_label"),
            "절": c.get("section"), "chunk_id": c.get("chunk_id"), "URL": c.get("source_url"),
        } for c in rec["citations"]], width="stretch")
    else:
        st.write("인용한 근거 없음")

    m = st.columns(4)
    m[0].metric("응답 시간", f"{rec['latency_ms_total']:.0f} ms")
    m[1].metric("시도 횟수", rec["attempts"])
    m[2].metric("토큰 (입력/출력)", f"{rec['tokens']['input']}/{rec['tokens']['output']}")
    m[3].metric("비용", "미산정" if rec.get("cost") is None else f"{rec['cost']:.4f} {rec.get('cost_currency') or ''}")
    with st.expander("검색 후보 (순위·점수)"):
        st.json(retrieval)
