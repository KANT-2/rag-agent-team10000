"""시안 B(3단 패널) 화면 — 공식 Team Agent API 응답을 그대로 보여 준다.

실행 (공식 API 서버가 따로 떠 있어야 한다. 평가용 운영 서버(8001)는 쓰지 않는다):
    python -m uvicorn app.team_agent_api:app --port 8002
    streamlit run app/screen_b.py

탭 두 개: [질문 하나] 3단 화면, [여러 문항 한꺼번에] 목록을 순서대로 보내 표로 확인.
화면은 API 키를 갖지 않는다. 키는 API 서버만 읽는다.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import detect_models  # noqa: E402

API_URL = os.environ.get("BRAG_SCREEN_API", "http://127.0.0.1:8002").rstrip("/")
REQUEST_TIMEOUT_S = 60
MAX_QUESTION_CHARS = 400  # 한 번에 질문 하나. 여러 문항을 한 질문으로 붙이면 모델 출력 한도를 넘어 서버 오류가 난다.
MAX_BATCH = 120

DOC_NAME = {
    "MAN-INKJET-CVT830": "잉크젯 사용자 설명서",
    "MAN-LASER-CVL2508": "흑백 레이저 사용자 설명서",
    "QSG-INKJET-CVT830": "잉크젯 빠른 설정 가이드",
    "QSG-LASER-CVL2480": "흑백 레이저 빠른 설정 가이드",
}
DOC_ID = {"inkjet_ko": "MAN-INKJET-CVT830", "laser_ko": "MAN-LASER-CVL2508"}
EXAMPLES = {
    "정답형 · 사양 조회": "HL-L2464DW의 기본 메모리 용량은 얼마인가요?",
    "미지원 기능 질문": "MFC-L2805DW에 NFC(카드 인증) 기능이 있나요?",
    "두 기종 비교": "HL-L2464DW와 MFC-L2885DW의 A4 단면 인쇄 속도를 비교해 주세요.",
    "절차 질문": "HL-L2464DW에서 [양면 비활성화]라는 메시지가 나오며 양면 인쇄가 안 됩니다. 원인과 조치 방법은?",
    "근거 없는 질문": "DCP-T830DW의 무상 보증 기간은 몇 년인가요?",
}
# 목록으로 불러올 수 있는 팀 문항 파일 (저장소에 있는 공개 개발·연습·시험 문항)
QUESTION_SETS = {
    "공개 개발 10": "eval/dev_questions.jsonl",
    "연습용 50": "eval/extended_questions.jsonl",
    "시험용 40": "eval/heldout_questions.jsonl",
}


def _price() -> dict | None:
    cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}
    return (cfg.get("prices") or {}).get("gpt-6-luna")


def estimated_cost_value(usage: dict) -> float | None:
    price = _price()
    if not price:
        return None
    return (usage["input_tokens"] * price["input_per_1m"] + usage["output_tokens"] * price["output_per_1m"]) / 1_000_000


def estimated_cost(usage: dict) -> str:
    value = estimated_cost_value(usage)
    return "-" if value is None else f"약 ${value:.5f}"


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
                                 json={"question": question, "request_id": f"screen-{time.time_ns()}"})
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


# ---------------------------------------------------------------- 질문 하나


def single_screen(connected: bool) -> None:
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
            st.warning(f"질문은 한 번에 하나씩 입력해 주세요. 줄바꿈이 있거나 {MAX_QUESTION_CHARS}자를 넘으면 보내지 않습니다. "
                       "여러 문항은 [여러 문항 한꺼번에] 탭을 쓰세요.")
        if st.button("질문하기", type="primary", width="stretch",
                     disabled=not (connected and typed) or too_long):
            with st.spinner("매뉴얼을 검색하고 답변을 만드는 중…"):
                st.session_state.result = {"question": typed, **ask(typed)}
        st.caption("예시 질문")
        for label, text in EXAMPLES.items():
            if st.button(label, width="stretch", key=f"ex-{label}"):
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
                } for e in body["evidence"]], hide_index=True, width="stretch")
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


# ---------------------------------------------------------------- 여러 문항 한꺼번에


def _gold_pages(row: dict) -> set[tuple[str, int]]:
    pages = set()
    for item in row.get("gold_evidence") or []:
        if isinstance(item, dict) and item.get("page_pdf"):
            pages.add((DOC_ID.get(item.get("document_id"), item.get("document_id")), int(item["page_pdf"])))
    return pages


@st.cache_data(show_spinner=False)
def load_question_sets() -> tuple[dict[str, list[str]], dict[str, dict]]:
    """팀 문항 파일에서 목록(세트별)과 참고 정보(정답 요점·정답 쪽·유형)를 읽는다."""
    sets: dict[str, list[str]] = {}
    info: dict[str, dict] = {}
    for label, name in QUESTION_SETS.items():
        path = ROOT / name
        sets[label] = []
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            text = " ".join(row["question"].split())
            sets[label].append(text)
            info[text] = {
                "type": row.get("type"),
                "points": " | ".join(row.get("expected_answer_points") or []),
                "gold": sorted(_gold_pages(row)),
            }
    return sets, info


def _judge(info: dict | None, body: dict) -> tuple[str, str]:
    """참고 정보가 있으면 자동으로 볼 수 있는 것만 확인한다 (답이 맞는지는 사람이 본다)."""
    if not info:
        return "-", "-"
    if info["type"] == "no_evidence":
        return ("정상 거부" if body["abstained"] else "근거 없음인데 답함"), "-"
    check = "부당 거부" if body["abstained"] else "답함"
    gold = {tuple(g) for g in info["gold"]}
    cited = {(e["document_id"], e.get("pdf_page")) for e in body["evidence"]}
    page = "-" if not gold else ("일치" if gold & cited else "불일치")
    return check, page


def run_batch(questions: list[str], info: dict[str, dict], workers: int, table, bar) -> list[dict]:
    rows: list[dict] = []
    done = 0

    def one(item: tuple[int, str]) -> dict:
        index, question = item
        result = ask(question)
        return {"index": index, "question": question, **result}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(one, enumerate(questions, 1)):
            done += 1
            if "error" in result:
                row = {"번호": result["index"], "질문": result["question"], "상태": f"오류: {result['error']}",
                       "자동 확인": "-", "근거 쪽": "-", "답변": "", "인용": "", "응답(초)": None,
                       "입력 토큰": None, "출력 토큰": None, "정답 요점(참고)": (info.get(result["question"]) or {}).get("points", "")}
            else:
                body = result["body"]
                check, page = _judge(info.get(result["question"]), body)
                row = {
                    "번호": result["index"], "질문": result["question"],
                    "상태": "답변 보류" if body["abstained"] else "답변",
                    "자동 확인": check, "근거 쪽": page, "답변": body["answer"],
                    "인용": ", ".join(f"{DOC_NAME.get(e['document_id'], e['document_id'])} {e.get('pdf_page')}쪽"
                                    for e in body["evidence"]),
                    "응답(초)": round(result["latency_ms"] / 1000, 2),
                    "입력 토큰": body["usage"]["input_tokens"], "출력 토큰": body["usage"]["output_tokens"],
                    "정답 요점(참고)": (info.get(result["question"]) or {}).get("points", ""),
                }
            rows.append(row)
            bar.progress(done / len(questions), text=f"{done}/{len(questions)}개 완료")
            table.dataframe(rows, hide_index=True, width="stretch", height=360)
    return rows


def summarize(rows: list[dict]) -> None:
    ok = [r for r in rows if not str(r["상태"]).startswith("오류")]
    errors = len(rows) - len(ok)
    abstained = sum(1 for r in ok if r["상태"] == "답변 보류")
    unjust = sum(1 for r in ok if r["자동 확인"] == "부당 거부")
    leak = sum(1 for r in ok if r["자동 확인"] == "근거 없음인데 답함")
    normal_refuse = sum(1 for r in ok if r["자동 확인"] == "정상 거부")
    pages = [r["근거 쪽"] for r in ok if r["근거 쪽"] in ("일치", "불일치")]
    times = sorted(r["응답(초)"] for r in ok if r["응답(초)"] is not None)
    tokens_in = sum(r["입력 토큰"] or 0 for r in ok)
    tokens_out = sum(r["출력 토큰"] or 0 for r in ok)
    p95 = times[min(len(times) - 1, int(len(times) * 0.95))] if times else None

    c = st.columns(4)
    c[0].metric("처리", f"{len(rows)}개", f"오류 {errors}개")
    c[1].metric("답변 / 보류", f"{len(ok) - abstained} / {abstained}")
    c[2].metric("부당 거부", f"{unjust}개", help="정답이 있는 문항인데 보류한 경우(문항 파일의 유형 기준)")
    c[3].metric("근거 없음인데 답함", f"{leak}개", help=f"근거 없음 문항 중 정상 거부 {normal_refuse}개")
    d = st.columns(4)
    d[0].metric("근거 쪽 일치", f"{sum(1 for p in pages if p == '일치')}/{len(pages)}" if pages else "-",
                help="정답 쪽이 인용에 하나라도 있으면 일치. 다른 쪽도 답을 뒷받침할 수 있어 참고용입니다.")
    d[1].metric("응답 시간 평균 / P95", f"{sum(times) / len(times):.1f} / {p95:.1f}초" if times else "-")
    d[2].metric("토큰 합계", f"{tokens_in + tokens_out:,}", f"평균 {(tokens_in + tokens_out) // max(len(ok), 1):,}")
    cost = (tokens_in * (_price() or {}).get("input_per_1m", 0) + tokens_out * (_price() or {}).get("output_per_1m", 0)) / 1_000_000
    d[3].metric("비용 추정", f"약 ${cost:.4f}", help="Standard 등급 단가 기준 추정")


def to_csv(rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def batch_screen(connected: bool) -> None:
    sets, info = load_question_sets()
    st.markdown("한 줄에 질문 하나씩 입력하면 순서대로 보내고, 결과를 표로 모아 보여 줍니다. 비용이 들고 평가용 서버(8001)는 쓰지 않습니다.")

    chosen = st.multiselect("팀 문항에서 불러오기 (저장소의 공개 개발·연습·시험 문항)", list(sets),
                            format_func=lambda k: f"{k} ({len(sets[k])}개)")
    loaded = [q for k in chosen for q in sets[k]]
    default_text = "\n".join(loaded)
    key = "batch_text"
    if st.session_state.get("batch_loaded") != chosen:
        st.session_state[key] = default_text
        st.session_state["batch_loaded"] = list(chosen)
    text = st.text_area("질문 목록 (한 줄에 하나)", key=key, height=200,
                        placeholder="MFC-L2805DW에 NFC가 있나요?\nHL-L2464DW의 기본 메모리 용량은 얼마인가요?")
    questions = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if line and line not in questions:
            questions.append(line)

    left, right = st.columns([1, 1])
    workers = left.slider("동시에 보낼 개수", 1, 3, 1, help="1이면 순서대로 하나씩. 늘리면 빠르지만 응답 시간이 서로 영향을 줍니다.")
    right.markdown(f"**{len(questions)}개** 질문 · 예상 토큰 약 {len(questions) * 3000:,}개(문항당 약 3,000 기준 추정)")
    too_many = len(questions) > MAX_BATCH
    if too_many:
        st.warning(f"한 번에 최대 {MAX_BATCH}개까지 보낼 수 있습니다. 목록을 줄여 주세요.")
    if len(questions) >= 30:
        st.caption("문항이 많으면 비용과 시간이 큽니다. 예산이 초과된 공용 API일 수 있으니 필요한 만큼만 돌려 주세요.")

    if st.button("한꺼번에 질문하기", type="primary", disabled=not (connected and questions) or too_many):
        bar = st.progress(0.0, text="시작")
        table = st.empty()
        started = time.perf_counter()
        st.session_state["batch_rows"] = run_batch(questions, info, workers, table, bar)
        st.session_state["batch_seconds"] = time.perf_counter() - started
        bar.empty()
        table.empty()

    rows = st.session_state.get("batch_rows")
    if rows:
        st.subheader("결과")
        summarize(rows)
        st.caption(f"전체 걸린 시간 {st.session_state.get('batch_seconds', 0):.0f}초 · 표의 [자동 확인]은 문항 파일의 유형과 정답 쪽으로 "
                   "볼 수 있는 것만 확인합니다. 답이 맞는지는 [정답 요점(참고)]과 비교해 직접 보세요.")
        st.dataframe(rows, hide_index=True, width="stretch", height=520)
        st.download_button("결과 CSV로 저장", to_csv(rows), file_name="screen_batch_result.csv", mime="text/csv")


# ---------------------------------------------------------------- 본문

st.set_page_config(page_title="Brother RAG Agent — 만팀", layout="wide")
st.title("Brother 프린터·복합기 기술지원 RAG Agent")
connected = health()
st.caption(f"공식 API 응답을 그대로 표시합니다 · 서버 {API_URL} · "
           + ("연결됨" if connected else "연결 안 됨 — API 서버를 먼저 켜 주세요"))

tab_single, tab_batch = st.tabs(["질문 하나", "여러 문항 한꺼번에"])
with tab_single:
    single_screen(connected)
with tab_batch:
    batch_screen(connected)
