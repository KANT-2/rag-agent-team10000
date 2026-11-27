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
    "BRO-INKJET-T830": "잉크젯 제품 브로슈어",          # 제품 브로슈어(공지 #735, include_brochure_documents 를 켰을 때)
    "BRO-LASER-L2805": "흑백 레이저 제품 브로슈어",
}
DOC_ID = {"inkjet_ko": "MAN-INKJET-CVT830", "laser_ko": "MAN-LASER-CVL2508",
          "inkjet_bro_ko": "BRO-INKJET-T830", "laser_bro_ko": "BRO-LASER-L2805",
          "inkjet_qsg_ko": "QSG-INKJET-CVT830", "laser_qsg_ko": "QSG-LASER-CVL2480"}   # 문항 파일의 내부 ID → 공식 ID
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
    "브로슈어 20": "eval/brochure_1126_questions.jsonl",   # 브로슈어(Day-5)를 켠 서버에서 쓴다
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
        st.divider()
        files = load_metric_files()
        previous = st.selectbox("성능 분석에서 비교할 이전 평가 (reports/)", ["선택 안 함", *files], key="batch_prev",
                                help="고르면 이번 실행과 같은 지표의 증감이 카드에 붙습니다.")
        render_dashboard(group_from_rows(rows), files[previous] if previous != "선택 안 함" else {}, "이번 실행의 성능 분석")
        st.caption("이번 실행의 표에서 바로 셀 수 있는 값만 보여 줍니다. 정답·근거 정확도는 채점이 필요해 '채점 대기'로 두고, "
                   "Hit@5는 정답 쪽이 있는 문항만 센 값이라 평가 도구의 값과 다를 수 있습니다.")


# ---------------------------------------------------------------- 성능 분석

REPORT_DIR = ROOT / "reports"
# 화면 설계 예시: 실제 측정이 아니라 배치를 보여 주기 위한 가상 수치다. 화면에 그대로 "가상 평가 데이터"라고 표시한다.
SAMPLE = {
    "n_questions": 100, "answer_accuracy": 0.84, "evidence_accuracy": 0.94, "hit_at_5": 1.0,
    "recall_at_5": 0.76, "precision_at_5": 0.64, "mrr": 0.88, "abstention_accuracy": 0.90,
    "no_evidence_answer_rate": 0.10, "latency": {"p95_ms": 3800}, "unjust_refusals": 0,
}
SAMPLE_PREV = {"answer_accuracy": 0.76, "evidence_accuracy": 0.92, "hit_at_5": 1.0, "recall_at_5": 0.70,
               "precision_at_5": 0.60, "mrr": 0.85}


def load_metric_files() -> dict[str, dict]:
    """reports/*.metrics.json 에서 [all] 묶음을 읽는다. 최근에 만든 파일이 먼저 온다."""
    found: dict[str, dict] = {}
    for path in sorted(REPORT_DIR.glob("*.metrics.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            group = (json.loads(path.read_text(encoding="utf-8")).get("groups") or {}).get("all")
        except (OSError, ValueError):
            continue
        if group:
            found[path.name.removesuffix(".metrics.json")] = group
    return found


def _pct(value: float | None) -> str:
    return "측정 안 됨" if value is None else f"{value * 100:.1f}%".replace(".0%", "%")


def stat_card(label: str, value: float | None, *, prev: float | None = None, note: str | None = None,
              color: str = "#4c78ff", text: str | None = None, lower_is_better: bool = False) -> None:
    shown = text if text is not None else _pct(value)
    bar = ""
    if value is not None and text is None:
        bar = (f"<div style='height:6px;background:rgba(128,128,128,.25);border-radius:3px;margin-top:8px'>"
               f"<div style='width:{max(0, min(1, value)) * 100:.0f}%;height:100%;background:{color};border-radius:3px'></div></div>")
    extra = note or ""
    if value is not None and prev is not None and text is None:
        diff = (value - prev) * 100
        good = (diff < 0) if lower_is_better else (diff > 0)
        arrow = "→" if diff == 0 else ("↑" if diff > 0 else "↓")
        paint = "#7a8" if diff == 0 else ("#4caf50" if good else "#e57373")
        extra = f"<span style='color:{paint}'>{arrow} {abs(diff):.1f}%p</span> 이전 평가 대비"
    st.markdown(
        f"<div style='border:1px solid rgba(128,128,128,.3);border-radius:10px;padding:14px 16px;margin-bottom:10px'>"
        f"<div style='font-size:13px;opacity:.75'>{label}</div>"
        f"<div style='font-size:30px;font-weight:600;line-height:1.3'>{shown}</div>{bar}"
        f"<div style='font-size:12px;opacity:.75;margin-top:6px'>{extra}</div></div>",
        unsafe_allow_html=True,
    )


def diagnose(group: dict) -> list[tuple[str, str, str]]:
    """측정값에서 바로 읽히는 것만 진단한다. 측정하지 않은 값은 추측하지 않는다. (수준, 제목, 설명)"""
    notes: list[tuple[str, str, str]] = []
    hit = group.get("hit_at_5")
    if hit is not None:
        denominator = group.get("hit_at_5_denominator")
        scope = f" (정답 쪽이 있는 {denominator}문항 기준)" if denominator else ""
        if hit >= 0.95:
            notes.append(("ok", "정답 근거 발견 성능이 우수합니다.", f"Hit@5가 {_pct(hit)}입니다{scope}."))
        elif hit < 0.8:
            notes.append(("warn", "정답 근거를 놓치는 문항이 많습니다.", f"Hit@5가 {_pct(hit)}입니다{scope}."))
        else:
            notes.append(("info", "정답 근거 발견 성능은 보통입니다.", f"Hit@5가 {_pct(hit)}입니다{scope}."))
    if group.get("answer_accuracy") is None:
        pending = group.get("answer_accuracy_pending")
        notes.append(("info", "정답·근거 정확도는 아직 채점 전입니다.",
                      f"채점 대기 {pending}문항." if pending is not None else "채점 결과가 없습니다."))
    if group.get("unjust_refusals"):
        notes.append(("warn", "답할 수 있는 문항을 거부했습니다.", f"{group['unjust_refusals']}문항. 거부하면 답변·근거 점수를 받지 못합니다."))
    if group.get("no_evidence_answer_rate"):
        notes.append(("warn", "근거가 없는 문항에 답한 경우가 있습니다.", f"근거 없는 문항 중 {_pct(group['no_evidence_answer_rate'])}에 답했습니다."))
    if group.get("answered_without_citation_rate"):
        notes.append(("warn", "인용 없이 답한 문항이 있습니다.", f"답변한 문항 중 {_pct(group['answered_without_citation_rate'])}."))
    if group.get("errors") or group.get("timeouts"):
        notes.append(("warn", "오류나 시간 초과가 있었습니다.", f"오류 {group.get('errors', 0)}건, 시간 초과 {group.get('timeouts', 0)}건."))
    p95 = (group.get("latency") or {}).get("p95_ms")
    if p95 is not None:
        notes.append(("warn" if p95 > 5000 else "ok", "응답 시간이 느립니다." if p95 > 5000 else "응답 시간은 안정적입니다.",
                      f"P95 {p95 / 1000:.1f}초."))
    missing = [name for name, key in (("Recall@5", "recall_at_5"), ("Precision@5", "precision_at_5"), ("MRR", "mrr"))
               if group.get(key) is None]
    if missing:
        notes.append(("info", f"{' · '.join(missing)}는 측정하지 않았습니다.", "지금 평가 도구가 계산하지 않는 지표라 비워 두었습니다."))
    return notes


def performance_screen() -> None:
    files = load_metric_files()
    sample_mode = st.toggle("화면 설계 예시 보기 (가상 수치)", value=not files,
                            help="실제 측정이 아니라 화면 배치를 보여 주는 예시입니다.")
    if sample_mode:
        group, prev, title = SAMPLE, SAMPLE_PREV, "Brother RAG 성능 분석"
        st.caption("화면 설계 예시 · 아래 수치는 가상 평가 데이터입니다.")
    else:
        if not files:
            st.info("reports/ 폴더에 *.metrics.json 이 없습니다. python scripts/score_run.py runs/<run_id> 로 만들어 주세요.")
            return
        names = list(files)
        left, right = st.columns(2)
        picked = left.selectbox("평가 결과", names, help="reports/ 의 *.metrics.json (최근 파일 먼저)")
        previous = right.selectbox("비교할 이전 평가", ["선택 안 함", *[n for n in names if n != picked]])
        group, prev = files[picked], (files[previous] if previous != "선택 안 함" else {})
        title = "Brother RAG 성능 분석"
    render_dashboard(group, prev, title, sample_mode)


def group_from_rows(rows: list[dict]) -> dict:
    """[여러 문항 한꺼번에] 결과 표에서 성능 분석 카드가 읽는 모양(metrics.json 의 [all] 묶음과 같은 키)을 만든다.
    표에서 바로 셀 수 있는 것만 채운다. 정답·근거 정확도는 채점이 필요해 비워 두고, Recall·Precision·MRR 도 계산하지 않는다."""
    ok = [r for r in rows if not str(r["상태"]).startswith("오류")]
    answered = [r for r in ok if r["상태"] == "답변"]
    pages = [r["근거 쪽"] for r in ok if r["근거 쪽"] in ("일치", "불일치")]
    normal = sum(1 for r in ok if r["자동 확인"] == "정상 거부")
    leaked = sum(1 for r in ok if r["자동 확인"] == "근거 없음인데 답함")
    times = sorted(r["응답(초)"] for r in ok if r["응답(초)"] is not None)
    tokens = [(r["입력 토큰"] or 0) + (r["출력 토큰"] or 0) for r in ok]
    group: dict = {
        "n_questions": len(rows), "n_attempted": len(rows), "errors": len(rows) - len(ok), "timeouts": 0,
        "answer_accuracy": None, "answer_accuracy_pending": len(answered), "evidence_accuracy": None,
        "unjust_refusals": sum(1 for r in ok if r["자동 확인"] == "부당 거부"),
        "answered_without_citation_rate": (sum(1 for r in answered if not r["인용"]) / len(answered)) if answered else None,
    }
    if pages:
        group["hit_at_5"] = sum(1 for p in pages if p == "일치") / len(pages)
        group["hit_at_5_denominator"] = len(pages)
    if normal + leaked:
        group["abstention_accuracy"] = normal / (normal + leaked)
        group["no_evidence_answer_rate"] = leaked / (normal + leaked)
    if times:
        group["latency"] = {"p95_ms": times[min(len(times) - 1, int(len(times) * 0.95))] * 1000}
    if tokens:
        group["usage"] = {"avg_total_tokens": sum(tokens) / len(tokens)}
    return group


def render_dashboard(group: dict, prev: dict, title: str, sample_mode: bool = False) -> None:
    st.subheader(title)
    top = st.columns(3)
    top[0].markdown(f"**평가 문항**  \n{group.get('n_questions', '-')}개")
    attempted = group.get("n_attempted")
    top[1].markdown(f"**실행한 문항**  \n{attempted if attempted is not None else '-'}개")
    usage = group.get("usage") or {}
    avg = usage.get("avg_total_tokens")
    top[2].markdown(f"**문항당 토큰**  \n{f'{avg:,.0f}' if avg else '측정 안 됨'}")
    st.divider()
    st.markdown("#### 핵심 성능 지표")
    accuracy = group.get("answer_accuracy")
    graded_only = group.get("answer_accuracy_graded_only")
    row1 = st.columns(3)
    with row1[0]:
        stat_card("정답 정확도", accuracy if accuracy is not None else None, prev=prev.get("answer_accuracy"),
                  text=None if accuracy is not None else "채점 대기",
                  note=None if accuracy is not None else (f"지금까지 채점한 문항만 {_pct(graded_only)}" if graded_only is not None else None))
    with row1[1]:
        evidence = group.get("evidence_accuracy")
        stat_card("근거 정확도", evidence, prev=prev.get("evidence_accuracy"), color="#5fa85f",
                  text=None if evidence is not None else "채점 대기")
    with row1[2]:
        hit = group.get("hit_at_5")
        denominator = group.get("hit_at_5_denominator")
        stat_card("Hit@5", hit, prev=prev.get("hit_at_5"), color="#5fa85f",
                  note=f"정답 쪽이 있는 {denominator}문항 기준" if denominator else None)
    row2 = st.columns(3)
    with row2[0]:
        stat_card("Recall@5", group.get("recall_at_5"), prev=prev.get("recall_at_5"), color="#c8842c",
                  note=None if group.get("recall_at_5") is not None else "현재 평가 도구가 계산하지 않음")
    with row2[1]:
        stat_card("Precision@5", group.get("precision_at_5"), prev=prev.get("precision_at_5"), color="#c8842c",
                  note=None if group.get("precision_at_5") is not None else "현재 평가 도구가 계산하지 않음")
    with row2[2]:
        stat_card("MRR", group.get("mrr"), prev=prev.get("mrr"),
                  note=None if group.get("mrr") is not None else "현재 평가 도구가 계산하지 않음")
    row3 = st.columns(3)
    with row3[0]:
        stat_card("답변 거부 평가", group.get("abstention_accuracy"), prev=prev.get("abstention_accuracy"),
                  note=None if group.get("abstention_accuracy") is not None else "근거 없는 문항이 없음")
    with row3[1]:
        rate = group.get("no_evidence_answer_rate")
        stat_card("근거 없는데 답한 비율", rate, prev=prev.get("no_evidence_answer_rate"), color="#e57373",
                  lower_is_better=True, note=None if rate is not None else "측정 안 됨")
    with row3[2]:
        p95 = (group.get("latency") or {}).get("p95_ms")
        stat_card("P95 응답 시간", None, text="측정 안 됨" if p95 is None else f"{p95 / 1000:.1f}초")
    st.divider()
    st.markdown("#### 종합 성능 진단")
    icons = {"ok": "✅", "warn": "⚠️", "info": "ℹ️"}
    for level, headline, detail in diagnose(group):
        st.markdown(f"{icons[level]} **{headline}**  \n{detail}")
    if not sample_mode:
        st.caption("측정값은 reports/ 의 *.metrics.json 을 그대로 읽습니다. 값이 없는 지표는 비워 두고 추측하지 않습니다.")


# ---------------------------------------------------------------- 본문

st.set_page_config(page_title="Brother RAG Agent — 만팀", layout="wide")
st.title("Brother 프린터·복합기 기술지원 RAG Agent")
connected = health()
st.caption(f"공식 API 응답을 그대로 표시합니다 · 서버 {API_URL} · "
           + ("연결됨" if connected else "연결 안 됨 — API 서버를 먼저 켜 주세요"))

tab_single, tab_batch, tab_perf = st.tabs(["질문 하나", "여러 문항 한꺼번에", "성능 분석"])
with tab_single:
    single_screen(connected)
with tab_batch:
    batch_screen(connected)
with tab_perf:
    performance_screen()
