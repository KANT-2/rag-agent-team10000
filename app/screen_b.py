"""질문·답변·해당 요청의 성능을 한 화면에서 확인하는 로컬 UI.

실행 (공식 API 서버가 따로 떠 있어야 한다. 평가용 운영 서버(8001)는 쓰지 않는다):
    python -m uvicorn app.team_agent_api:app --port 8002
    streamlit run app/screen_b.py

메뉴: [질문·답변], [여러 문항 실행], [과거 평가 기록].
화면은 API 키를 갖지 않는다. 키는 API 서버만 읽는다.
"""
from __future__ import annotations

import csv
import io
import importlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from brag.metrics import percentile  # noqa: E402
from app.screen_support import normalize_question, validate_body, now_kst
from app import screen_history as history  # noqa: E402
from app import screen_sessions as session_store  # noqa: E402
from app import screen_question as question_ui  # noqa: E402

# Long-running local Streamlit sessions can retain an imported UI module.
# Refresh only this presentation module when its source changes, never the API/pipeline.
_ui_revision = (ROOT / "app/screen_question.py").stat().st_mtime_ns
_ui_module_name = "app.screen_question"
if _ui_module_name not in sys.modules:
    # Streamlit may evict the module while the app package still keeps its old attribute.
    question_ui = importlib.import_module(_ui_module_name)
elif getattr(question_ui, "_source_revision", None) != _ui_revision:
    question_ui = importlib.reload(sys.modules[_ui_module_name])
question_ui._source_revision = _ui_revision
render_question = question_ui.render_question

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


def _price(model: str = "gpt-6-luna") -> dict | None:
    cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}
    return (cfg.get("prices") or {}).get(model)


def estimated_cost_value(usage: dict) -> float | None:
    price = _price(usage.get("model", "gpt-6-luna"))
    if not price or any(price.get(key) is None for key in ("input_per_1m", "output_per_1m")):
        return None
    return (usage["input_tokens"] * price["input_per_1m"] + usage["output_tokens"] * price["output_per_1m"]) / 1_000_000


def estimated_cost(usage: dict) -> str:
    value = estimated_cost_value(usage)
    return "미산정" if value is None else f"약 ${value:.5f}"


def health() -> bool:
    try:
        return requests.get(f"{API_URL}/health", timeout=3).status_code == 200
    except requests.RequestException:
        return False


def ask(question: str) -> dict:
    """공식 API를 한 번 호출한다. 오류는 거부로 바꾸지 않고 그대로 돌려준다."""
    started = time.perf_counter()
    request_id = f"screen-{uuid4().hex}"
    def result(**kwargs):
        return {"request_id": request_id, "latency_ms": (time.perf_counter() - started) * 1000, **kwargs}
    try:
        response = requests.post(f"{API_URL}/agent/invoke", timeout=REQUEST_TIMEOUT_S,
                                 json={"question": normalize_question(question), "request_id": request_id})
    except requests.Timeout:
        return result(error="응답 대기 시간을 초과했습니다", status="timeout")
    except requests.RequestException as exc:
        return result(error=f"서버에 연결하지 못했습니다 ({type(exc).__name__})", status="connection_error")
    if response.status_code != 200:
        return result(error=f"서버 오류 {response.status_code}", http_status=response.status_code,
                      status="timeout" if response.status_code == 504 else "server_error")
    try:
        body = response.json()
    except ValueError:
        return result(error="서버 응답을 JSON으로 읽을 수 없습니다", status="response_error")
    if not validate_body(body):
        return result(error="서버 응답의 필수 항목이 올바르지 않습니다", status="response_error")
    return result(body=body, status="no_evidence" if body["abstained"] else "answered")


# ---------------------------------------------------------------- 질문 하나


def single_screen(connected: bool) -> None:
    render_question(connected, root=ROOT, ask=ask, examples=EXAMPLES, documents=DOC_NAME,
                    aliases=DOC_ID, cost=estimated_cost, max_chars=MAX_QUESTION_CHARS,
                    references=load_question_sets(strict=True)[1])


# ---------------------------------------------------------------- 여러 문항 한꺼번에


def _gold_pages(row: dict) -> set[tuple[str, int]]:
    pages = set()
    for item in row.get("gold_evidence") or []:
        if isinstance(item, dict) and item.get("page_pdf"):
            pages.add((DOC_ID.get(item.get("document_id"), item.get("document_id")), int(item["page_pdf"])))
    return pages


@st.cache_data(show_spinner=False)
def load_question_sets(strict=False) -> tuple[dict[str, list[str]], dict[str, dict]]:
    """팀 문항 파일에서 목록(세트별)과 참고 정보(정답 요점·정답 쪽·유형)를 읽는다."""
    sets: dict[str, list[str]] = {}
    info: dict[str, dict] = {}
    conflicts = set()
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
            item = {
                "type": row.get("type"),
                "points": ("\n" if strict else " | ").join(row.get("expected_answer_points") or []),
                "gold": sorted(_gold_pages(row)),
            }
            if strict and text in info and info[text] != item:
                conflicts.add(text)
            info[text] = item
    for question in conflicts:
        info.pop(question, None)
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


def run_batch(questions: list[str], info: dict[str, dict], workers: int, table, bar, on_result=None) -> list[dict]:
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
                       "입력 토큰": None, "출력 토큰": None, "정답 요점(참고)": (info.get(result["question"]) or {}).get("points", ""),
                       "오류 유형": result.get("status", "server_error")}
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
                    "오류 유형": None,
                }
            rows.append(row)
            if on_result is not None:
                on_result(result, rows)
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
    p95 = percentile(times, 95)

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
    cost = estimated_cost_value({"input_tokens": tokens_in, "output_tokens": tokens_out}) if ok else None
    d[3].metric("생성 비용 추정", "미산정" if cost is None else f"약 ${cost:.4f}",
                help="정상 응답에서 기록된 생성 토큰의 Standard 단가 추정. 실패·임베딩 사용량 미포함.")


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
        run = {"batch_id": f"batch-{uuid4().hex}", "started_at": now_kst(),
               "planned": len(questions), "workers": workers, "records": [], "complete": False}
        strict_info = load_question_sets(strict=True)[1]
        save_failed = False
        def journal(result, rows):
            nonlocal save_failed
            record = dict(result, created_at=now_kst(), reference=strict_info.get(result["question"]))
            run["records"].append(record)
            run.update(rows=rows, seconds=time.perf_counter() - started)
            try:
                history.save_batch(ROOT, run)
            except (OSError, ValueError):
                save_failed = True
        st.session_state["batch_rows"] = run_batch(questions, strict_info, workers, table, bar, on_result=journal)
        st.session_state["batch_seconds"] = time.perf_counter() - started
        run.update(complete=True, seconds=st.session_state["batch_seconds"])
        try:
            history.save_batch(ROOT, run)
        except (OSError, ValueError):
            save_failed = True
        if save_failed:
            st.warning("일괄 실행 저장 중 오류가 있었습니다. CSV로 별도 보관해 주세요.")
        bar.empty()
        table.empty()

    if "batch_rows" not in st.session_state:
        saved = history.load_batches(ROOT)
        if saved:
            st.session_state["batch_rows"] = saved[0]["rows"]
            st.session_state["batch_seconds"] = saved[0].get("seconds", 0)
            st.caption("최근 저장한 일괄 실행 복원 · " + ("완료" if saved[0].get("complete") else "중단된 실행"))
    rows = st.session_state.get("batch_rows")
    if rows:
        st.subheader("결과")
        summarize(rows)
        st.caption(f"전체 걸린 시간 {st.session_state.get('batch_seconds', 0):.0f}초 · 표의 [자동 확인]은 문항 파일의 유형과 정답 쪽으로 "
                   "볼 수 있는 것만 확인합니다. 답이 맞는지는 [정답 요점(참고)]과 비교해 직접 보세요.")
        st.dataframe(rows, hide_index=True, width="stretch", height=520)
        st.download_button("결과 CSV로 저장", to_csv(rows), file_name="screen_batch_result.csv", mime="text/csv")
        st.divider()
        render_dashboard(group_from_rows(rows), {}, "이번 실행의 성능 분석")
        st.caption("이번 실행의 표에서 바로 셀 수 있는 값만 보여 줍니다. 정답·근거 정확도는 채점이 필요해 '채점 대기'로 두고, "
                   "인용 페이지 적중률은 인용과 정답 페이지를 비교한 값이며, 검색 Hit@5가 아닙니다.")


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


def load_run_metadata(run_id: str) -> dict:
    path = ROOT / "runs" / run_id / "run_meta.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def comparison_compatibility(left: dict, right: dict) -> tuple[bool, str]:
    """Only evaluation inputs and scoring rules must match; pipeline configs may differ."""
    required = ("questions_sha256", "question_ids", "eval_config")
    missing = [key for key in required if not left.get(key) or not right.get(key)]
    if missing:
        return False, "평가 조건 메타데이터가 부족합니다."
    if left["questions_sha256"] != right["questions_sha256"] or left["question_ids"] != right["question_ids"]:
        return False, "질문 묶음 또는 문항 순서가 다릅니다."
    if left["eval_config"] != right["eval_config"]:
        return False, "제한 시간·재시도·검색 k 등 평가 규칙이 다릅니다."
    if any(left.get(key) != right.get(key) for key in ("grading_policy", "grading_version", "scoring_version")):
        return False, "기록된 채점 기준 또는 버전이 다릅니다."
    return True, "질문 해시·문항 순서·평가 규칙이 같습니다."


def report_time(meta: dict) -> datetime | None:
    value = meta.get("started_at")
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    kst = timezone(timedelta(hours=9))
    return stamp.astimezone(kst) if stamp.tzinfo else stamp.replace(tzinfo=kst)


def report_version(meta: dict) -> str:
    git = meta.get("git")
    commit = git.get("commit") if isinstance(git, dict) else None
    if isinstance(commit, str) and commit:
        return commit
    config = meta.get("config_hash")
    return config if isinstance(config, str) and config else "미확인"


TREND_METRICS = (("답변 정확도", "answer_accuracy"), ("근거 정확도", "evidence_accuracy"), ("Hit@5", "hit_at_5"))


def report_trend(files: dict, metadata: dict, names: list[str], picked: str) -> list[dict]:
    points = []
    for name in names:
        stamp = report_time(metadata[name])
        if stamp is None or not comparison_compatibility(metadata[picked], metadata[name])[0]:
            continue
        values = {label: files[name].get(key) for label, key in TREND_METRICS}
        values = {label: value if type(value) in (int, float) and 0 <= value <= 1 else None
                  for label, value in values.items()}
        if any(value is not None for value in values.values()):
            points.append({"실행 시각": stamp, "실행 ID": name, **values})
    return sorted(points, key=lambda row: (row["실행 시각"], row["실행 ID"]))


def render_report_trend(points: list[dict]) -> None:
    import altair as alt

    st.markdown("#### 성능 변화 추이")
    labels = [label for label, _ in TREND_METRICS
              if sum(point[label] is not None for point in points) >= 2]
    if len(points) < 2 or not labels:
        st.caption("실행 시각과 평가 조건이 확인되고 같은 지표가 측정된 기록이 2건 이상이면 표시합니다.")
        return
    rows = [
        {"실행 시각": point["실행 시각"].strftime("%Y-%m-%d %H:%M:%S"),
         "실행 ID": point["실행 ID"], "지표": label, "비율": point[label]}
        for point in points for label in labels
    ]
    palette = {"답변 정확도": "#215cbd", "근거 정확도": "#08745d", "Hit@5": "#986000"}
    chart = alt.Chart(alt.Data(values=rows)).mark_line(
        point=True, invalid="break-paths-filter-domains",
    ).encode(
        x=alt.X("실행 시각:T", title="실행 시각 (KST)", axis=alt.Axis(format="%m/%d %H:%M")),
        y=alt.Y("비율:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".0%"), title=None),
        color=alt.Color("지표:N", scale=alt.Scale(domain=labels, range=[palette[label] for label in labels]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["실행 ID:N", "실행 시각:N", "지표:N", alt.Tooltip("비율:Q", format=".1%")],
    ).properties(height=220)
    st.altair_chart(chart, width="stretch", theme=None)
    st.caption(f"문항과 평가 규칙이 일치하는 기록 {len(points)}건 · 미측정 값은 비워 둡니다.")


def _pct(value: float | None) -> str:
    return "측정 안 됨" if value is None else f"{value * 100:.1f}%".replace(".0%", "%")


def stat_card(label: str, value: float | None, *, prev: float | None = None, note: str | None = None,
              tone: str = "blue", text: str | None = None, lower_is_better: bool = False) -> str:
    shown = text if text is not None else _pct(value)
    delta = None
    if value is not None and prev is not None and text is None:
        diff = (value - prev) * 100
        good = (diff < 0) if lower_is_better else (diff > 0)
        arrow = "→" if diff == 0 else ("↑" if diff > 0 else "↓")
        tone_key = "neutral" if diff == 0 else ("good" if good else "bad")
        delta = (f"{arrow} {abs(diff):.1f}%p · 비교 실행 기준", tone_key)
    return question_ui.metric_card(label, shown, note or "", ratio=value if text is None else None,
                                   tone=tone, delta=delta)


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
    kind = st.radio("기록 유형", ["개별 질문 기록", "여러 문항 기록", "기존 평가 보고서"], horizontal=True)
    if kind == "개별 질문 기록":
        records, reviews, judgments, skipped = history.load_questions(ROOT, include_archived=True)
        if skipped:
            st.warning(f"읽을 수 없는 기록 {skipped}건 · 원본 보존")
        if not records:
            st.info("저장된 개별 질문 기록이 없습니다.")
            return
        sessions, session_skipped = session_store.load_sessions(history.storage_root(ROOT), records)
        skipped += session_skipped
        request_sessions = {rid: session for session in sessions for rid in session["request_ids"]}
        filter_cols = st.columns([2, 1, 1])
        query = filter_cols[0].text_input("기록 검색", placeholder="질문 또는 대화 이름")
        state_filter = filter_cols[1].selectbox("상태", ["전체", "성공", "실패", "보관됨"])
        model_values = sorted({history.model_scope(r)[0] for r in records})
        model_filter = filter_cols[2].selectbox("생성 모델", ["전체", *model_values])
        normalized_query = normalize_question(query).casefold()
        filtered = []
        for item in records:
            session = request_sessions.get(item["request_id"], {})
            is_archived = bool(session.get("archived"))
            if state_filter == "성공" and not item.get("body"):
                continue
            if state_filter == "실패" and item.get("body"):
                continue
            if state_filter == "보관됨" and not is_archived:
                continue
            if model_filter != "전체" and history.model_scope(item)[0] != model_filter:
                continue
            haystack = f"{item.get('question', '')} {session.get('title', '')}".casefold()
            if normalized_query and normalized_query not in haystack:
                continue
            filtered.append(item)
        if not filtered:
            st.info("검색·필터 조건에 맞는 개별 기록이 없습니다.")
            return
        records = filtered
        by_id = {r["request_id"]: r for r in records}
        ids = list(reversed(list(by_id)))
        rid = st.selectbox("저장된 질문", ids, format_func=lambda k: (
            ("보관 · " if request_sessions.get(k, {}).get("archived") else "")
            + f"{request_sessions.get(k, {}).get('title', '세션 미확인')} · {by_id[k]['question'][:60]}"))
        record = by_id[rid]
        scope = history.model_scope(record)
        condition = session_store.condition_summary([record])
        st.caption(f"생성 모델: {scope[0]} · 임베딩 모델: {scope[1]} · 파이프라인 버전: {condition['pipeline_version']}")
        st.caption("개별 실행의 보조 지표입니다. 여기서는 선택한 한 건만 집계하며 공식 보고서와 합산하지 않습니다.")
        question_ui.render_metrics(record, estimated_cost, [record], review_override=reviews.get(rid, {}), ai_override=judgments.get(rid, {}))
        st.markdown("**질문**")
        st.write(record["question"])
        if record.get("body"):
            st.markdown(record["body"]["answer"])
            question_ui.render_sources(ROOT, record, DOC_NAME, DOC_ID)
        else:
            st.error(record.get("error", "처리 실패"))
        if judgments.get(rid):
            with st.expander("AI 보조 채점 상세"):
                question_ui.render_judgment_details(judgments[rid])
        if reviews.get(rid):
            with st.expander("직접 채점 기록"):
                st.write(reviews[rid])
        st.download_button("개별 기록 JSON 저장", json.dumps({"result": record, "review": reviews.get(rid), "ai_judgment": judgments.get(rid)}, ensure_ascii=False, indent=2), file_name=f"{rid}.json", mime="application/json")
        return
    if kind == "여러 문항 기록":
        runs = history.load_batches(ROOT)
        if not runs:
            st.info("저장된 일괄 실행 기록이 없습니다.")
            return
        left, right = st.columns([2, 1])
        batch_query = normalize_question(left.text_input("일괄 기록 검색", placeholder="실행 ID 또는 질문 내용")).casefold()
        batch_state = right.selectbox("실행 상태", ["전체", "완료", "중단"])
        runs = [run for run in runs if
                (not batch_query or batch_query in (run["batch_id"] + " " + json.dumps(run.get("rows", []), ensure_ascii=False)).casefold())
                and (batch_state == "전체" or (batch_state == "완료") == bool(run.get("complete")))]
        if not runs:
            st.info("검색·필터 조건에 맞는 일괄 기록이 없습니다.")
            return
        by_id = {r["batch_id"]: r for r in runs}
        rid = st.selectbox("일괄 실행 선택", list(by_id), format_func=lambda k: f"{by_id[k].get('started_at', '')} · {len(by_id[k]['rows'])}건")
        run = by_id[rid]
        st.caption("일괄 실행 보조 평가 · " + ("완료" if run.get("complete") else "중단된 실행"))
        summarize(run["rows"])
        st.dataframe(run["rows"], hide_index=True, width="stretch")
        render_dashboard(group_from_rows(run["rows"]), {}, "저장된 일괄 실행 성능")
        st.download_button("일괄 기록 JSON 저장", json.dumps(run, ensure_ascii=False, indent=2), file_name=f"{rid}.json", mime="application/json")
        return
    files = load_metric_files()
    sample_mode = st.toggle("화면 설계 예시 보기 (가상 수치)", value=False,
                            help="실제 측정이 아니라 화면 배치를 보여 주는 예시입니다.")
    trend = None
    if sample_mode:
        group, prev, title = SAMPLE, SAMPLE_PREV, "Brother RAG 성능 분석"
        st.caption("화면 설계 예시 · 아래 수치는 가상 평가 데이터입니다.")
    else:
        if not files:
            st.info("reports/ 폴더에 *.metrics.json 이 없습니다. python scripts/score_run.py runs/<run_id> 로 만들어 주세요.")
            return
        metadata = {name: load_run_metadata(name) for name in files}
        filters = st.columns([2, 1, 1])
        report_query = normalize_question(filters[0].text_input("평가 기록 검색", placeholder="실행 ID 검색")).casefold()
        dataset_values = sorted({meta.get("questions_path") or "미확인" for meta in metadata.values()})
        dataset_filter = filters[1].selectbox("문항 유형", ["전체", *dataset_values])
        model_values = sorted({((meta.get("pipeline_config") or {}).get("generation") or {}).get("model") or "미확인"
                               for meta in metadata.values()})
        model_filter = filters[2].selectbox("평가 모델", ["전체", *model_values])
        dates = {name: stamp.date().isoformat() if (stamp := report_time(meta)) else "미확인"
                 for name, meta in metadata.items()}
        versions = {name: report_version(meta) for name, meta in metadata.items()}
        date_col, version_col = st.columns(2)
        date_filter = date_col.selectbox("실행 날짜 (KST)", ["전체", *sorted(set(dates.values()), reverse=True)])
        version_filter = version_col.selectbox("버전", ["전체", *sorted(set(versions.values()))],
                                              format_func=lambda version: version[:12])
        names = [name for name in files if (not report_query or report_query in name.casefold())
                 and (dataset_filter == "전체" or (metadata[name].get("questions_path") or "미확인") == dataset_filter)
                 and (model_filter == "전체" or (((metadata[name].get("pipeline_config") or {}).get("generation") or {}).get("model") or "미확인") == model_filter)
                 and (date_filter == "전체" or dates[name] == date_filter)
                 and (version_filter == "전체" or versions[name] == version_filter)]
        if not names:
            st.info("검색·필터 조건에 맞는 평가 보고서가 없습니다.")
            return
        left, right = st.columns(2)
        picked = left.selectbox("평가 결과", names, help="reports/ 의 *.metrics.json (최근 파일 먼저)")
        comparison_names = [name for name in names if name != picked
                            and comparison_compatibility(metadata[picked], metadata[name])[0]]
        previous = right.selectbox("비교할 이전 평가", ["선택 안 함", *comparison_names])
        group, prev = files[picked], {}
        st.caption(f"저장된 실행 ID: {picked} · 선택한 평가 묶음의 과거 기록")
        picked_meta = metadata[picked]
        st.caption(f"실행 시각: {picked_meta.get('started_at', '미기록')} · 설정 해시: {picked_meta.get('config_hash', '미기록')} · "
                   f"버전: {versions[picked][:12]} · 문항: {picked_meta.get('questions_path', '미확인')}")
        if not comparison_names:
            st.caption("현재 필터에서 평가 조건이 일치하는 비교 기록이 없습니다.")
        if previous != "선택 안 함":
            prev = files[previous]
            st.caption("비교 기준 · 질문 해시, 문항 순서와 기록된 평가 규칙 일치")
            st.dataframe([{"평가 기록": name, "문항 수": data.get("n_questions"),
                           "답변 정확도": _pct(data.get("answer_accuracy")), "근거 정확도": _pct(data.get("evidence_accuracy"))}
                          for name, data in ((picked, group), (previous, files[previous]))], hide_index=True)
        title = "Brother RAG 성능 분석"
        trend = report_trend(files, metadata, names, picked)
    render_dashboard(group, prev, title, sample_mode)
    if trend is not None:
        render_report_trend(trend)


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
        "n_questions": len(rows), "n_attempted": len(rows),
        "errors": sum(1 for r in rows if str(r["상태"]).startswith("오류") and r.get("오류 유형") != "timeout"),
        "timeouts": sum(1 for r in rows if r.get("오류 유형") == "timeout"),
        "metric_basis": "api_citations",
        "answer_accuracy": None, "answer_accuracy_pending": len(answered), "evidence_accuracy": None,
        "unjust_refusals": sum(1 for r in ok if r["자동 확인"] == "부당 거부"),
        "answered_without_citation_rate": (sum(1 for r in answered if not r["인용"]) / len(answered)) if answered else None,
    }
    if pages:
        group["citation_page_hit_rate"] = sum(1 for p in pages if p == "일치") / len(pages)
        group["citation_page_denominator"] = len(pages)
    if normal + leaked:
        group["no_evidence_refusal_rate"] = normal / (normal + leaked)
        group["no_evidence_answer_rate"] = leaked / (normal + leaked)
    known = [r for r in rows if r.get("자동 확인") in {"답함", "부당 거부", "정상 거부", "근거 없음인데 답함"}]
    if known:
        group["abstention_accuracy"] = sum(r["자동 확인"] in {"답함", "정상 거부"} for r in known) / len(known)
        group["abstention_accuracy_denominator"] = len(known)
    if times:
        group["latency"] = {"p95_ms": percentile([t * 1000 for t in times], 95)}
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
    st.markdown("#### 핵심 성능 지표")
    accuracy = group.get("answer_accuracy")
    graded_only = group.get("answer_accuracy_graded_only")
    evidence = group.get("evidence_accuracy")
    citation_basis = group.get("metric_basis") == "api_citations"
    hit_key = "citation_page_hit_rate" if citation_basis else "hit_at_5"
    denominator = group.get("citation_page_denominator" if citation_basis else "hit_at_5_denominator")
    p95 = (group.get("latency") or {}).get("p95_ms")
    question_ui.metric_grid([
        stat_card("답변 정확도", accuracy, prev=prev.get("answer_accuracy"),
                  text="채점 대기" if accuracy is None else None,
                  note=f"채점한 문항만 {_pct(graded_only)}" if accuracy is None and graded_only is not None else None),
        stat_card("근거 정확도", evidence, prev=prev.get("evidence_accuracy"), tone="green",
                  text="채점 대기" if evidence is None else None),
        stat_card("인용 페이지 적중률" if citation_basis else "Hit@5", group.get(hit_key), prev=prev.get(hit_key),
                  note=f"정답 쪽이 있는 {denominator}문항 기준" if denominator else None),
        stat_card("답변 거부 평가", group.get("abstention_accuracy"), prev=prev.get("abstention_accuracy")),
        stat_card("근거 없는데 답한 비율", group.get("no_evidence_answer_rate"),
                  prev=prev.get("no_evidence_answer_rate"), tone="amber", lower_is_better=True),
        stat_card("P95 응답 시간", None, text="측정 안 됨" if p95 is None else f"{p95 / 1000:.2f}초"),
    ])
    with st.expander("상세 검색 지표"):
        question_ui.metric_grid([stat_card(label, group.get(key), prev=prev.get(key)) for label, key in
                                 (("Recall@5", "recall_at_5"), ("Precision@5", "precision_at_5"), ("MRR", "mrr"))])
    st.markdown("#### 종합 성능 진단")
    icons = {"ok": "✅", "warn": "⚠️", "info": "ℹ️"}
    for level, headline, detail in diagnose(group):
        st.markdown(f"{icons[level]} **{headline}**  \n{detail}")
    if not sample_mode:
        st.caption("선택한 기록의 측정값만 표시합니다. 값이 없는 지표는 비워 두고 추측하지 않습니다.")


# ---------------------------------------------------------------- 본문

def main() -> None:
    st.set_page_config(page_title="Brother RAG Analytics", page_icon="📄", layout="wide")
    st.markdown("<style>" + (ROOT / "app/screen_style.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)
    connected = health()
    with st.sidebar:
        st.markdown('<div class="screen-brand">Brother <span>RAG Analytics</span></div>', unsafe_allow_html=True)
        menu = st.radio("화면", ["질문·답변", "여러 문항 실행", "과거 평가 기록"], label_visibility="collapsed")
    if menu == "질문·답변":
        single_screen(connected)
    elif menu == "여러 문항 실행":
        st.title("여러 문항 실행")
        batch_screen(connected)
    else:
        st.title("과거 평가 기록")
        st.info("저장된 평가 묶음의 기록입니다. 방금 질문한 답변의 점수가 아니며, 현재 코드의 성능을 보장하지 않습니다.")
        performance_screen()
    with st.sidebar.expander("서버 연결 안내"):
        st.caption("질문 서버 연결됨" if connected else "질문 서버 연결 안 됨")
        st.caption(f"질문 API: {API_URL}")
        st.code(".\\.venv\\Scripts\\python.exe -m uvicorn app.team_agent_api:app --host 127.0.0.1 --port 8002", language="powershell")
        st.button("연결 다시 확인")


if __name__ == "__main__":
    main()
