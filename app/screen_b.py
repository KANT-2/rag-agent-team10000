"""시안 B(3단 패널) 화면 — 공식 Team Agent API 응답을 그대로 보여 준다.

실행 (공식 API 서버가 따로 떠 있어야 한다. 평가용 운영 서버(8001)는 쓰지 않는다):
    python -m uvicorn app.team_agent_api:app --port 8002
    streamlit run app/screen_b.py

화면은 API 키를 갖지 않는다. 키는 API 서버만 읽는다.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import detect_models  # noqa: E402

API_URL = os.environ.get("BRAG_SCREEN_API", "http://127.0.0.1:8002").rstrip("/")
REQUEST_TIMEOUT_S = 60
MAX_QUESTION_CHARS = 400  # 한 번에 질문 하나. 여러 문항을 붙여 넣으면 모델 출력 한도를 넘어 서버 오류가 난다.

DOC_NAME = {
    "MAN-INKJET-CVT830": "잉크젯 사용자 설명서",
    "MAN-LASER-CVL2508": "흑백 레이저 사용자 설명서",
    "QSG-INKJET-CVT830": "잉크젯 빠른 설정 가이드",
    "QSG-LASER-CVL2480": "흑백 레이저 빠른 설정 가이드",
}
EXAMPLES = {
    "정답형 · 사양 조회": "HL-L2464DW의 기본 메모리 용량은 얼마인가요?",
    "미지원 기능 질문": "MFC-L2805DW에 NFC(카드 인증) 기능이 있나요?",
    "두 기종 비교": "HL-L2464DW와 MFC-L2885DW의 A4 단면 인쇄 속도를 비교해 주세요.",
    "절차 질문": "HL-L2464DW에서 [양면 비활성화]라는 메시지가 나오며 양면 인쇄가 안 됩니다. 원인과 조치 방법은?",
    "근거 없는 질문": "DCP-T830DW의 무상 보증 기간은 몇 년인가요?",
}


def _price() -> dict | None:
    cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}
    return (cfg.get("prices") or {}).get("gpt-6-luna")


def estimated_cost(usage: dict) -> str:
    price = _price()
    if not price:
        return "-"
    cost = (usage["input_tokens"] * price["input_per_1m"] + usage["output_tokens"] * price["output_per_1m"]) / 1_000_000
    return f"약 ${cost:.5f}"


def health() -> bool:
    try:
        return requests.get(f"{API_URL}/health", timeout=3).status_code == 200
    except requests.RequestException:
        return False


def ask(question: str) -> dict:
    """공식 API를 한 번 호출한다. 오류는 거부로 바꾸지 않고 그대로 돌려준다."""
    started = time.perf_counter()
    try:
        response = requests.post(f"{API_URL}/agent/invoke", timeout=REQUEST_TIMEOUT_S,
                                 json={"question": question, "request_id": f"screen-{int(time.time() * 1000)}"})
    except requests.RequestException as exc:
        return {"error": f"서버에 연결하지 못했습니다 ({type(exc).__name__})", "latency_ms": None}
    latency_ms = (time.perf_counter() - started) * 1000
    if response.status_code != 200:
        return {"error": f"서버 오류 {response.status_code}", "latency_ms": latency_ms}
    return {"body": response.json(), "latency_ms": latency_ms}


def metric(label: str, value: str, help_text: str | None = None) -> None:
    st.markdown(
        f"<div style='background:var(--secondary-background-color);border-radius:8px;padding:10px 12px;margin-bottom:8px'>"
        f"<div style='font-size:12px;opacity:.7'>{label}</div><div style='font-size:22px;font-weight:500'>{value}</div>"
        f"{f'<div style=font-size:11px;opacity:.6>{help_text}</div>' if help_text else ''}</div>",
        unsafe_allow_html=True,
    )


st.set_page_config(page_title="Brother RAG Agent — 만팀", layout="wide")
st.title("Brother 프린터·복합기 기술지원 RAG Agent")
connected = health()
st.caption(f"공식 API 응답을 그대로 표시합니다 · 서버 {API_URL} · "
           + ("연결됨" if connected else "연결 안 됨 — API 서버를 먼저 켜 주세요"))

if "question" not in st.session_state:
    st.session_state.question = ""
if "result" not in st.session_state:
    st.session_state.result = None

left, center, right = st.columns([1, 1.8, 1], gap="medium")

with left:
    st.subheader("질문")
    st.session_state.question = st.text_area("모델명을 포함해 질문하세요", value=st.session_state.question, height=110,
                                             label_visibility="collapsed",
                                             placeholder="예: MFC-L2805DW에 NFC가 있나요?")
    typed = st.session_state.question.strip()
    too_long = "\n" in typed or len(typed) > MAX_QUESTION_CHARS
    if too_long:
        st.warning(f"질문은 한 번에 하나씩 입력해 주세요. 줄바꿈이 있거나 {MAX_QUESTION_CHARS}자를 넘으면 보내지 않습니다.")
    if st.button("질문하기", type="primary", use_container_width=True,
                 disabled=not (connected and typed) or too_long):
        with st.spinner("매뉴얼을 검색하고 답변을 만드는 중…"):
            st.session_state.result = {"question": st.session_state.question.strip(),
                                       **ask(st.session_state.question.strip())}
    st.caption("예시 질문")
    for label, text in EXAMPLES.items():
        if st.button(label, use_container_width=True, key=f"ex-{label}"):
            st.session_state.question = text
            st.rerun()

result = st.session_state.result

with center:
    st.subheader("답변과 근거")
    if result is None:
        st.info("질문을 입력하고 [질문하기]를 누르세요.")
    elif "error" in result:
        st.error(f"처리 오류: {result['error']}. 답변 거부가 아니라 서버 문제입니다.")
    else:
        body = result["body"]
        found = detect_models(result["question"])
        if body["abstained"]:
            st.warning("설명서에서 확인할 수 없음 (답변 보류)")
        else:
            st.success("정상 답변")
        chips = [f"인식한 기종: {', '.join(found['targets'])}"] if found["targets"] else ["인식한 기종 없음"]
        if found["out_of_scope"]:
            chips.append(f"범위 밖: {', '.join(found['out_of_scope'])}")
        if found["unknown"]:
            chips.append(f"알 수 없는 모델명: {', '.join(found['unknown'])}")
        st.caption(" · ".join(chips))
        st.write(body["answer"])
        st.markdown("**근거**")
        if body["evidence"]:
            st.dataframe([{
                "문서": DOC_NAME.get(e["document_id"], e["document_id"]),
                "PDF 쪽": e.get("pdf_page"),
                "절": e.get("section"),
            } for e in body["evidence"]], hide_index=True, use_container_width=True)
        else:
            st.write("인용한 근거 없음")

with right:
    st.subheader("측정값")
    if result is not None and "body" in result:
        usage = result["body"]["usage"]
        metric("응답 시간", f"{result['latency_ms'] / 1000:.1f}초", "서버 응답까지 걸린 시간")
        metric("토큰 합계", f"{usage['total_tokens']:,}", f"입력 {usage['input_tokens']:,} · 출력 {usage['output_tokens']:,}")
        metric("비용 추정", estimated_cost(usage), "Standard 등급 단가 기준 추정")
        metric("근거 쪽 수", str(len(result["body"]["evidence"])))
    elif result is not None and result.get("latency_ms"):
        metric("응답 시간", f"{result['latency_ms'] / 1000:.1f}초")
    else:
        st.caption("질문하면 응답 시간과 토큰이 표시됩니다.")
