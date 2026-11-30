"""Question → original answer → evidence → measurements and optional manual review."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
from uuid import uuid4

import streamlit as st
import yaml

from brag.models import detect_models
from app import screen_history as history
from app import screen_sessions as session_store
from app.screen_judge import judge, save_judgment, settings as judge_settings
from app.screen_support import (SCORES, normalize_question, now_kst, parse_gold, pdf_link,
                                readable_answer, reference_checks, result_fingerprint, save_result, save_review)


def metric_card(label: str, value: str, note: str = "", *, ratio: float | None = None,
                tone: str = "blue", delta: tuple[str, str] | None = None) -> str:
    bar = ""
    if ratio is not None:
        percent = max(0, min(1, ratio)) * 100
        bar = (f'<div class="screen-kpi-track" aria-hidden="true">'
               f'<span class="screen-bar-{tone}" style="width:{percent:.2f}%"></span></div>')
    change = f'<div class="screen-delta-{delta[1]}">{escape(delta[0])}</div>' if delta else ""
    value_class = "screen-kpi-value is-long" if len(value) > 8 else "screen-kpi-value"
    return (f'<div class="screen-kpi"><div class="screen-label">{escape(label)}</div>'
            f'<div class="{value_class}">{escape(value)}</div>{bar}'
            f'<div class="screen-kpi-note">{escape(note)}</div>{change}</div>')


def metric_grid(cards: list[str], *, overview: bool = False) -> None:
    size = " is-overview" if overview else ""
    st.markdown(f'<div class="screen-metric-grid{size}">{"".join(cards)}</div>', unsafe_allow_html=True)


def _fill_example(text: str) -> None:
    st.session_state["question_input"] = text


def _load_session_into_state(session: dict, records: list[dict]) -> None:
    messages = session_store.records_for(session, records)
    st.session_state["active_session_id"] = session["session_id"]
    st.session_state["question_messages"] = messages
    st.session_state["result"] = messages[-1] if messages else None
    st.session_state["session_rename"] = session["title"]
    st.session_state.pop("selected_request", None)
    st.session_state.pop("question_review", None)
    st.session_state.pop("pending_question", None)
    for key in ("draft_points", "draft_gold", "question_input"):
        st.session_state[key] = ""


def _clear_question(root: Path) -> None:
    """Create a new session; previous sessions and every result file remain intact."""
    try:
        session = session_store.create_session(history.storage_root(root))
    except (OSError, ValueError):
        st.error("새 대화를 만들지 못했습니다. 현재 대화를 유지합니다.")
        return
    sessions = st.session_state.setdefault("question_sessions", [])
    sessions.insert(0, session)
    _load_session_into_state(session, [])
    st.session_state["session_view"] = "진행 중"
    st.session_state["session_search"] = ""


def _switch_session(session: dict) -> None:
    if session["session_id"] != st.session_state["active_session_id"]:
        _load_session_into_state(session, st.session_state["question_all_records"])


def _toggle_analysis(request_id: str) -> None:
    state = st.session_state
    if state.get("selected_request") == request_id:
        state.pop("selected_request", None)
    else:
        state["selected_request"] = request_id


def _rename_current(root: Path) -> None:
    session_id = st.session_state.get("active_session_id")
    try:
        updated = session_store.rename_session(history.storage_root(root), session_id,
                                               st.session_state.get("session_rename", ""))
    except (OSError, ValueError) as exc:
        st.session_state["session_action_error"] = str(exc)
        return
    st.session_state["question_sessions"] = [updated if s["session_id"] == session_id else s
                                             for s in st.session_state["question_sessions"]]


def _toggle_pin(root: Path) -> None:
    session_id = st.session_state.get("active_session_id")
    current = next(s for s in st.session_state["question_sessions"] if s["session_id"] == session_id)
    try:
        updated = session_store.set_pinned(history.storage_root(root), session_id, not current["pinned"])
    except (OSError, ValueError) as exc:
        st.session_state["session_action_error"] = str(exc)
        return
    st.session_state["question_sessions"] = [updated if s["session_id"] == session_id else s
                                             for s in st.session_state["question_sessions"]]


def _set_current_archived(root: Path, archived: bool) -> None:
    session_id = st.session_state.get("active_session_id")
    try:
        updated = session_store.set_archived(history.storage_root(root), session_id, archived)
    except (OSError, ValueError) as exc:
        st.session_state["session_action_error"] = str(exc)
        return
    st.session_state["question_sessions"] = [updated if s["session_id"] == session_id else s
                                             for s in st.session_state["question_sessions"]]
    if archived:
        active = [s for s in st.session_state["question_sessions"] if not s["archived"]]
        if active:
            _load_session_into_state(active[0], st.session_state["question_all_records"])
        else:
            _clear_question(root)
    else:
        st.session_state["session_view"] = "진행 중"
        st.session_state["session_search"] = ""


def current_review(record: dict) -> dict:
    review = (st.session_state.get("question_reviews") or {}).get(record["request_id"])
    review = review or st.session_state.get("question_review") or {}
    return review if review.get("result_sha256") == result_fingerprint(record) else {}


def current_ai_judgment(record: dict) -> dict:
    result = st.session_state.get("question_ai_judgments", {}).get(record["request_id"], {})
    return result if result.get("result_sha256") == result_fingerprint(record) else {}


def _document_urls(root: Path, aliases: dict) -> dict:
    try:
        data = yaml.safe_load((root / "configs/sources.yaml").read_text(encoding="utf-8")) or {}
        return {aliases.get(d["document_id"], d["document_id"]): d.get("url") or d.get("source_url")
                for d in data.get("documents", [])}
    except (OSError, ValueError, KeyError, yaml.YAMLError):
        return {}



def returned_ranking_metrics(record: dict | None) -> dict:
    if not record or not record.get("body"):
        return {}

    reference = record.get("reference") or {}
    gold = {tuple(g) for g in reference.get("gold", [])}
    ids = record["body"].get("retrieved_chunk_ids")

    if not gold or not isinstance(ids, list):
        return {}

    pages = []

    for cid in ids[:20]:
        try:
            docid, tail = cid.rsplit("#p", 1)
            page, chunk = tail.split("#", 1)

            if not docid or int(page) < 1 or not chunk.isdigit():
                return {}

            pages.append((docid, int(page)))
        except (AttributeError, TypeError, ValueError):
            return {}

    top5 = set(pages[:5])
    matches = gold & top5

    first_rank = next(
        (i for i, page in enumerate(pages, 1) if page in gold),
        None,
    )

    return {
        "hit_at_5": float(bool(matches)),
        "recall_at_5": len(matches) / len(gold),
        "precision_at_5": len(matches) / len(top5) if top5 else None,
        "rr_at_20": 1 / first_rank if first_rank else 0.0,
        "gold_count": len(gold),
    }



def reference_outcome(record):
    if not record or not record.get("body"):
        return None

    ref = record.get("reference") or {}
    if ref.get("source") != "evaluation_dataset":
        return None

    abstained = record["body"].get("abstained")
    if type(abstained) is not bool:
        return None

    if ref.get("type") == "no_evidence":
        return "correct_refusal" if abstained else "false_answer"

    if ref.get("type") and ref.get("gold"):
        return "unjust_refusal" if abstained else "answered"

    return None


def render_metrics(record: dict | None, cost, messages=None, *, review_override=None, ai_override=None,
                   metric_scope: str = "현재 질문", show_details: bool = True) -> None:
    """Render six core cards and an explicit twelve-metric detail view."""
    messages = list(messages or [])
    body = (record or {}).get("body") or {}
    usage = body.get("usage") or {}
    review = current_review(record) if record else {}
    ai = current_ai_judgment(record) if record else {}
    if review_override is not None:
        review = review_override
    if ai_override is not None:
        ai = ai_override

    selected_records = ([record] if record else []) if metric_scope == "현재 질문" else messages
    successful = [r for r in selected_records if r and r.get("body")]
    latencies = sorted(float(r["latency_ms"]) for r in successful
                       if type(r.get("latency_ms")) in (int, float) and r["latency_ms"] >= 0)

    def percentile(values, ratio):
        if not values:
            return None
        position = (len(values) - 1) * ratio
        lower, upper = int(position), min(int(position) + 1, len(values) - 1)
        return values[lower] + (values[upper] - values[lower]) * (position - lower)

    def raw_score(r, key):
        if r is record and review_override is not None:
            local_review, local_ai = review, ai
        elif r is record and ai_override is not None:
            local_review, local_ai = review, ai
        else:
            local_review, local_ai = current_review(r), current_ai_judgment(r)
        value = local_review.get(key)
        if value is None and local_ai.get("state") == "graded":
            value = local_ai.get(key)
        return value if type(value) in (int, float) and value in (0, .5, 1) else None

    def mean_score(key):
        values = [value for r in successful if (value := raw_score(r, key)) is not None]
        return (sum(values) / len(values), len(values)) if values else (None, 0)

    def saved_cost_value(r):
        value = r.get("generation_cost_value")
        if type(value) in (int, float) and value >= 0:
            return float(value)
        record_usage = ((r.get("body") or {}).get("usage") or {})
        text = r.get("generation_cost_display") or (cost(record_usage) if record_usage else "")
        try:
            return float(text.split("$")[-1]) if "$" in text else None
        except ValueError:
            return None

    total_input = sum(((r.get("body") or {}).get("usage") or {}).get("input_tokens", 0) for r in successful)
    total_output = sum(((r.get("body") or {}).get("usage") or {}).get("output_tokens", 0) for r in successful)
    total_tokens = total_input + total_output
    costs = [saved_cost_value(r) for r in successful]
    cost_known = [value for value in costs if value is not None]
    answer_mean, answer_n = mean_score("answer_score")
    evidence_mean, evidence_n = mean_score("evidence_score")
    rankings = [m for r in successful if (m := returned_ranking_metrics(r))]
    def ranking_mean(key):
        measured = [m[key] for m in rankings if m[key] is not None]
        return (sum(measured) / len(measured), len(measured)) if measured else (None, 0)

    p50, p95 = percentile(latencies, .5), percentile(latencies, .95)

    def pct(value):
        return f"{value:.1%}" if value is not None else "미측정"

    if metric_scope == "현재 질문":
        latency = record.get("latency_ms") if record else None
        score_a, basis_a = history.score_display(record, review, ai, "answer_score")
        score_e, basis_e = history.score_display(record, review, ai, "evidence_score")
        pages = {(e["document_id"], e.get("pdf_page")) for e in body.get("evidence", []) if e.get("pdf_page")}
        saved_cost = (record or {}).get("generation_cost_display")
        core = [
            ("응답 시간", f"{latency / 1000:.2f}초" if latency is not None else "—", "API 왕복"),
            ("생성 토큰", f"{usage.get('total_tokens', 0):,}" if usage else ("미확인" if record else "—"),
             f"입력 {usage.get('input_tokens', 0):,} · 출력 {usage.get('output_tokens', 0):,}" if usage else "응답 후 표시"),
            ("생성 비용 추정", (saved_cost or cost(usage)) if usage else ("미산정" if record else "—"),
             "실행 시 단가" if saved_cost else "현재 Standard 단가"),
            ("답변 정확성", score_a, basis_a),
            ("근거 정확성", score_e, basis_e),
            ("인용 페이지", f"{len(pages)}곳" if body else "—", "중복 페이지 제외"),
        ]
        ratios = {"답변 정확성": answer_mean, "근거 정확성": evidence_mean}
    else:
        core = [
            ("세션 질문", f"{len(selected_records)}건", f"성공 {len(successful)} · 실패 {len(selected_records) - len(successful)}"),
            ("성공률", pct(len(successful) / len(selected_records)) if selected_records else "—", "RAG 응답 수신"),
            ("P95 응답", f"{p95 / 1000:.2f}초" if p95 is not None else "미측정", f"성공 {len(latencies)}건"),
            ("누적 토큰", f"{total_tokens:,}" if successful else "—", f"입력 {total_input:,} · 출력 {total_output:,}"),
            ("누적 비용 추정", f"약 ${sum(cost_known):.5f}" if cost_known and len(cost_known) == len(successful) else "미산정", "모든 요청 단가 확인 시 합계"),
            ("답변 정확성", pct(answer_mean), f"채점 {answer_n}건"),
        ]
        ratios = {"답변 정확성": answer_mean,
                  "성공률": len(successful) / len(selected_records) if selected_records else None}
    metric_grid([metric_card(label, value, note, ratio=ratios.get(label))
                 for label, value, note in core], overview=True)
    if not show_details:
        return

    details = [metric_card(*item) for item in (
        ("평균 응답", f"{sum(latencies) / len(latencies) / 1000:.2f}초" if latencies else "미측정", f"성공 {len(latencies)}건"),
        ("P50 응답", f"{p50 / 1000:.2f}초" if p50 is not None else "미측정", "API 왕복"),
        ("P95 응답", f"{p95 / 1000:.2f}초" if p95 is not None else "미측정", "API 왕복"),
        ("성공률", pct(len(successful) / len(selected_records)) if selected_records else "미측정", f"전체 {len(selected_records)}건"),
        ("입력 토큰", f"{total_input:,}" if successful else "미측정", "생성 API"),
        ("출력 토큰", f"{total_output:,}" if successful else "미측정", "생성 API"),
    )]
    details += [metric_card(label, pct(value), note, ratio=value) for label, value, note in (
        ("답변 정확성", answer_mean, f"직접/AI 채점 {answer_n}건"),
        ("근거 정확성", evidence_mean, f"직접/AI 채점 {evidence_n}건"),
    )]
    for label, key in (("반환 Hit@5", "hit_at_5"), ("반환 Recall@5", "recall_at_5"),
                       ("반환 Precision@5", "precision_at_5"),
                       ("반환 RR@20" if metric_scope == "현재 질문" else "반환 MRR@20", "rr_at_20")):
        value, count = ranking_mean(key)
        details.append(metric_card(label, pct(value), f"측정 {count}건", ratio=value))
    with st.expander("전체 12개 상세 지표", expanded=False):
        metric_grid(details)
        outcomes = [reference_outcome(r) for r in selected_records]
        known = [o for o in outcomes if o]
        no_evidence = outcomes.count("correct_refusal") + outcomes.count("false_answer")
        abstention_correct = outcomes.count("correct_refusal") + outcomes.count("answered")
        st.caption(
            "거부 판정 " + (f"{abstention_correct}/{len(known)}건 정확" if known else "미측정")
            + " · 근거 없는 문항에 답한 비율 "
            + (f"{outcomes.count('false_answer') / no_evidence:.1%} ({no_evidence}건 기준)" if no_evidence else "미측정")
        )
        conditions = session_store.condition_summary(selected_records)
        st.caption(f"생성 모델 {conditions['generation_model']} · 임베딩 모델 {conditions['embedding_model']} · "
                   f"파이프라인 버전 {conditions['pipeline_version']}")
        st.caption("반환 검색 지표는 API 청크 순서와 등록된 정답 페이지를 대조한 보조 지표입니다.")

    if record:
        outcome_label = {"correct_refusal": "정상 거부", "false_answer": "근거 없음인데 답함",
                         "unjust_refusal": "부당 거부", "answered": "답변 가능 문항에 응답"}.get(reference_outcome(record), "판정 기준 없음")
        source_label = {"evaluation_dataset": "기존 평가 문항 자동 연결", "manual": "사용자 입력 정답 기준"}.get(
            (record.get("reference") or {}).get("source"), "등록된 정답 기준 없음")
        st.caption(f"정답 기준: {source_label} · {outcome_label} · 질문별 요청은 서로 독립")


def render_judgment_details(ai):
    status = {"graded": "채점 완료", "unavailable": "평가 불가", "error": "채점 실패"}.get(ai.get("state"), "미채점")
    def number(key, spec):
        value = ai.get(key)
        return format(value, spec) if type(value) in (int, float) else "미측정"
    st.table([
        {"항목": "채점 상태", "결과": status},
        {"항목": "답변 정확성", "결과": history.score_text(ai.get("answer_score"))},
        {"항목": "근거 정확성", "결과": history.score_text(ai.get("evidence_score"))},
        {"항목": "채점 입력 토큰", "결과": number("input_tokens", ",")},
        {"항목": "채점 출력 토큰", "결과": number("output_tokens", ",")},
        {"항목": "채점 비용 추정", "결과": number("cost_estimate", ".6f") + " " + str(ai.get("cost_currency") or "")},
        {"항목": "채점 시간(ms)", "결과": number("latency_ms", ".2f")},
        {"항목": "채점 호출 시도", "결과": number("calls_attempted", ",")},
    ])
    st.write("답변 판단:", ai.get("answer_reason") or ai.get("reason") or "미확인")
    st.write("근거 판단:", ai.get("evidence_reason") or "미확인")
    if ai.get("missing_items"):
        st.write("누락 항목:", ai["missing_items"])
    if ai.get("needs_review"):
        st.warning("원문 또는 정답 기준을 추가 확인해 주세요.")


def render_sources(root: Path, record: dict, documents: dict, aliases: dict) -> None:
    evidence = (record.get("body") or {}).get("evidence") or []
    pages = {(e["document_id"], e.get("pdf_page")) for e in evidence if e.get("pdf_page") is not None}
    if not evidence:
        st.caption("인용된 근거 없음")
        return
    with st.expander(f"근거 {len(pages)}개 페이지 · 원문 확인", expanded=False):
        urls = _document_urls(root, aliases)
        st.caption("인용한 페이지입니다. 사실을 뒷받침하는지는 원문과 대조해 주세요.")
        for index, item in enumerate(evidence, 1):
            name = documents.get(item["document_id"], item["document_id"])
            page = item.get("pdf_page")
            st.markdown(f"**{name} · {str(page) + '쪽' if page else '페이지 미기록'}**")
            if item.get("section"):
                st.caption(item["section"])
            link = pdf_link(item.get("url") or urls.get(item["document_id"]), page)
            if link:
                st.link_button("원문 페이지 열기 ↗", link, key=f"source-{record['request_id']}-{index}")


def render_question(connected: bool, *, root: Path, ask, examples: dict, documents: dict,
                    aliases: dict, cost, max_chars: int, references=None) -> None:
    state = st.session_state
    if "question_sessions" not in state:
        restored, reviews, judgments, skipped = history.load_questions(root, include_archived=True)
        previous = state.get("result")
        if previous and previous.get("request_id") not in {r["request_id"] for r in restored}:
            previous.setdefault("request_id", f"screen-restored-{uuid4().hex}")
            restored.append(previous)
        sessions, session_skipped = session_store.load_sessions(history.storage_root(root), restored)
        if not sessions:
            sessions = [session_store.create_session(history.storage_root(root))]
        state["question_all_records"] = restored
        state["question_sessions"] = sessions
        state["question_reviews"] = reviews
        state["question_ai_judgments"] = judgments
        state["question_history_skipped"] = skipped + session_skipped
        active = [session for session in sessions if not session["archived"]]
        chosen = active[0] if active else sessions[0]
        _load_session_into_state(chosen, restored)
        # An unsent draft can survive the transition from the previous screen.
        if state.get("draft_question"):
            state["question_input"] = state["draft_question"]
    if state.get("question_history_skipped"):
        st.warning(f"읽을 수 없는 저장 기록 {state['question_history_skipped']}건을 건너뛰었습니다. 원본은 보존됩니다.")
    state.setdefault("question_reviews", {})
    state.setdefault("question_ai_judgments", {})
    state.setdefault("result", None)
    state.setdefault("draft_points", "")
    state.setdefault("draft_gold", "")

    st.sidebar.divider()
    st.sidebar.markdown("#### 대화 세션")
    st.sidebar.button("새 대화", icon=":material/add:", type="primary",
                      on_click=_clear_question, args=(root,), width="stretch")
    query = st.sidebar.text_input("대화 검색", placeholder="이름 또는 질문 검색", key="session_search")
    view = st.sidebar.radio("대화 목록 범위", ["진행 중", "보관됨", "전체"], horizontal=True,
                            label_visibility="collapsed", key="session_view")
    sessions = state["question_sessions"]
    current_session = next(s for s in sessions if s["session_id"] == state["active_session_id"])
    visible = session_store.search_sessions(sessions, state["question_all_records"], query, view)
    visible.sort(key=lambda s: (s["pinned"], s.get("updated_at") or ""), reverse=True)
    with st.sidebar.container(key="conversation_list", height=280 if len(visible) > 5 else "content", border=False):
        if not visible:
            st.caption("조건에 맞는 대화가 없습니다.")
        for session in visible:
            active = session["session_id"] == current_session["session_id"]
            pin = "📌 " if session["pinned"] else ""
            count = len(session["request_ids"])
            st.button(f"{pin}{session['title']} · {count}건", key=f"open-{session['session_id']}",
                      type="secondary" if active else "tertiary", width="stretch",
                      on_click=_switch_session, args=(session,))
    with st.sidebar.expander("대화 관리", expanded=False):
        state.setdefault("session_rename", current_session["title"])
        st.text_input("대화 이름", key="session_rename")
        a, b = st.columns(2)
        a.button("이름 변경", on_click=_rename_current, args=(root,), width="stretch")
        a.button("고정 해제" if current_session["pinned"] else "상단 고정", on_click=_toggle_pin,
                 args=(root,), width="stretch")
        if current_session["archived"]:
            b.button("보관 복원", on_click=_set_current_archived, args=(root, False), width="stretch")
        else:
            b.button("삭제 대신 보관", on_click=_set_current_archived, args=(root, True), width="stretch",
                     help="질문·답변·채점 파일을 지우지 않고 보관 목록으로 옮깁니다.")
        st.caption("보관은 복구할 수 있습니다. 이 화면은 기록을 영구 삭제하지 않습니다.")
    if state.pop("session_action_error", None):
        st.sidebar.error("대화 정보를 저장하지 못했습니다.")

    # The public bottom container supersedes the legacy Streamlit bottom alias.
    composer = st.bottom if hasattr(st, "bottom") else st._bottom
    with composer:
        with st.container(key="question_composer"):
            ai_enabled = st.toggle(
                "새 답변 AI 자동 채점", value=bool(judge_settings(root)["default_enabled"]), key="screen_ai_enabled",
                help="켜면 답변 생성 후 별도 채점 API를 최대 1회 호출합니다. 추가 비용이 발생할 수 있습니다.",
            )
            prompt = st.chat_input("제품 모델명과 질문을 입력하세요", key="question_input",
                                   disabled=not connected, max_chars=max_chars)
    if prompt is not None:
        question = normalize_question(prompt)
        try:
            gold = parse_gold(state["draft_gold"], aliases, documents)
        except ValueError as exc:
            state["pending_question"] = prompt
            st.error(str(exc))
        else:
            if not question:
                st.warning("질문을 입력해 주세요.")
            elif len(question) > max_chars:
                state["pending_question"] = prompt
                st.warning(f"질문은 {max_chars}자 이내로 입력해 주세요.")
            else:
                with st.spinner("공식 문서에서 근거를 찾고 답변을 작성하고 있습니다…"):
                    record = {"question": question, **ask(question)}
                record.setdefault("request_id", f"screen-{uuid4().hex}")
                record["created_at"] = now_kst()
                record["session_id"] = state["active_session_id"]
                manual = bool(state["draft_points"].strip() or state["draft_gold"].strip())
                known, match = history.match_reference(question, references) if not manual else (None, None)
                record["ai_enabled"] = bool(ai_enabled)
                if record.get("body"):
                    record["generation_cost_display"] = cost(record["body"]["usage"])

                if known:
                    known_gold = known.get("gold") or []
                    record["reference"] = {
                        "points": known.get("points") or "",
                        "gold": known_gold,
                        "gold_text": "; ".join(f"{d}:{p}" for d, p in known_gold),
                        "type": known.get("type"),
                        "source": "evaluation_dataset",
                        "match": match,
                    }
                else:
                    record["reference"] = {
                        "points": state["draft_points"],
                        "gold_text": state["draft_gold"],
                        "gold": gold,
                        "source": "manual" if manual else "unknown",
                    }
                state["question_messages"].append(record)
                state["question_all_records"].append(record)
                state["result"] = record
                state.pop("selected_request", None)
                state.pop("question_review", None)
                state.pop("pending_question", None)
                # A new question starts without the previous question's gold answer.
                state["draft_points"] = ""
                state["draft_gold"] = ""
                try:
                    save_result(history.storage_root(root), record)
                except OSError:
                    st.warning("답변은 받았지만 기록을 저장하지 못했습니다. 결과를 내려받아 주세요.")
                else:
                    try:
                        updated_session = session_store.add_record(history.storage_root(root),
                                                                   state["active_session_id"], record)
                    except (OSError, ValueError):
                        st.warning("답변은 저장했지만 대화 목록 갱신에 실패했습니다. 재시작하면 복구 목록에서 찾을 수 있습니다.")
                    else:
                        state["question_sessions"] = [updated_session if s["session_id"] == updated_session["session_id"] else s
                                                       for s in state["question_sessions"]]
                        current_session = updated_session
                if ai_enabled and record.get("body"):
                    with st.spinner("AI가 답변과 원문 근거를 평가하고 있습니다..."):
                        try:
                            judgment = judge(root, record)
                        except Exception as exc:
                            judgment = {
                                "state": "error",
                                "reason": f"자동 채점 실패 ({type(exc).__name__})",
                                "result_sha256": result_fingerprint(record),
                                "answer_score": None,
                                "evidence_score": None,
                                "calls_attempted": None,
                            }
                        state["question_ai_judgments"][record["request_id"]] = judgment
                        try:
                            save_judgment(history.storage_root(root), record, judgment)
                        except (OSError, ValueError):
                            st.warning("AI 채점 결과를 파일에 저장하지 못했습니다.")
    if state.get("pending_question"):
        st.button("작성한 질문을 입력창으로 되돌리기", on_click=_fill_example, args=(state["pending_question"],))

    messages = state["question_messages"]
    st.markdown(
        '<section class="screen-heading">'
        f'<h1>{escape(current_session["title"])}</h1>'
        f'<p>{len(messages)}건 · 질문별 독립 실행'
        + (' · 보관됨' if current_session["archived"] else '') + '</p></section>',
        unsafe_allow_html=True,
    )
    if messages:
        heading_left, heading_right = st.columns([3, 2], vertical_alignment="center")
        metric_scope = heading_right.radio(
            "지표 범위", ["현재 질문", "이 세션"], horizontal=True, label_visibility="collapsed",
            format_func=lambda scope: "최근 답변" if scope == "현재 질문" else scope, key="metric_scope",
        )
        if metric_scope == "이 세션":
            heading_left.subheader("이 대화의 누적 성능")
            render_metrics(None, cost, messages, metric_scope=metric_scope)
        else:
            heading_left.subheader("최근 답변 성능")
            render_metrics(messages[-1], cost, show_details=False)
    if not connected:
        st.warning("질문 서버에 연결되지 않았습니다. 사이드바의 ‘서버 연결 안내’를 확인해 주세요.")

    if not messages:
        st.subheader("무엇이 궁금하신가요?")
        st.write("제품 모델명과 확인할 조건을 입력하거나 예시 질문을 선택하세요.")
        for col, (label, text) in zip(st.columns(3), list(examples.items())[:3]):
            col.button(label, key=f"question-example-{label}", on_click=_fill_example, args=(text,), width="stretch")
    for record in messages:
        rid = record["request_id"]
        with st.chat_message("user"):
            st.markdown(record["question"])
        with st.chat_message("assistant"):
            if "error" in record:
                st.error(f"처리 실패 · {record['error']}")
            else:
                if record["body"]["abstained"]:
                    st.warning("답변 보류 · 충분한 근거를 확인하지 못했습니다.")
                st.markdown(readable_answer(record["body"]["answer"]))
                models = detect_models(record["question"])
                if models["out_of_scope"] or models["unknown"]:
                    st.caption("대상 밖 또는 미등록 모델: " + " · ".join(models["out_of_scope"] + models["unknown"]))
                render_sources(root, record, documents, aliases)
            opened = state.get("selected_request") == rid
            label = "분석 닫기" if opened else ("이 답변 분석" if record.get("body") else "실패 요청 분석")
            st.button(label, key=f"analysis-{rid}", on_click=_toggle_analysis, args=(rid,))
            if opened:
                render_answer_analysis(root, record, documents, aliases, cost)
    with st.expander("다음 질문의 정답 기준 추가 · 선택", expanded=False):
        st.caption("다음 질문 한 건에만 적용합니다. 모델에는 전달하지 않고 응답 후 비교할 때만 사용합니다.")
        st.text_area("기대 답변 항목 · 한 줄에 하나", key="draft_points", height=90)
        st.text_input("정답 근거 페이지", key="draft_gold", placeholder="예: inkjet_ko:118; laser_ko:626")
        st.caption("문서 ID: inkjet_ko / laser_ko / inkjet_qsg_ko / laser_qsg_ko / inkjet_bro_ko / laser_bro_ko")


def render_answer_analysis(root: Path, record: dict, documents: dict, aliases: dict, cost) -> None:
    rid = record["request_id"]
    ai = current_ai_judgment(record)
    metric_tab, review_tab, run_tab = st.tabs(["검색·지표", "채점", "실행 기록"])
    with metric_tab:
        render_metrics(record, cost)
    with review_tab:
        if ai:
            with st.expander("AI 보조 채점 결과"):
                render_judgment_details(ai)
        if record.get("body"):
            render_review(root, record, documents, aliases)
        else:
            st.info("응답을 받지 못한 요청입니다. 실패 내용은 실행 기록에서 확인할 수 있습니다.")
    with run_tab:
        body = record.get("body") or {}
        usage = body.get("usage") or {}
        st.caption(f"{record.get('created_at') or '실행 시각 미기록'} · 요청 ID {rid}")
        st.write({"생성 모델": usage.get("model", "미확인"), "임베딩 모델": usage.get("embedding_model", "미확인"),
                  "파이프라인 버전": session_store.condition_summary([record])["pipeline_version"],
                  "캐시 적중": usage.get("cache_hit", "미확인")})
        if body.get("retrieved_chunk_ids"):
            st.caption("API가 반환한 청크 순서")
            st.dataframe([{"반환 순서": i, "청크 ID": cid}
                          for i, cid in enumerate(body["retrieved_chunk_ids"], 1)], hide_index=True)
        with st.expander("원본 응답"):
            st.json(record)
        st.download_button(
            "요청 기록 JSON 저장", json.dumps({"result": record, "review": current_review(record),
                                               "ai_judgment": ai}, ensure_ascii=False, indent=2),
            file_name=f"{rid}.json", mime="application/json", on_click="ignore", key=f"download-{rid}",
        )


def render_review(root: Path, record: dict, documents: dict, aliases: dict) -> None:
    review = current_review(record)
    reference = record.get("reference") or {}
    points = review.get("expected_points", reference.get("points", ""))
    gold_text = review.get("gold_text", reference.get("gold_text", ""))
    st.caption("상단 정확성 점수는 이 질문에 대한 직접 채점입니다. 문구·페이지 일치는 보조 확인입니다.")
    if points.strip() or gold_text.strip():
        checks = reference_checks(record["body"]["answer"], record["body"]["evidence"], points.splitlines(),
                                  parse_gold(gold_text, aliases, documents))
        with st.expander("입력한 정답 기준과 비교", expanded=True):
            st.caption("사용자가 제공한 기준입니다. 문구 미발견은 의미상 오답을 뜻하지 않고, 페이지 일치도 사실 정확성을 보장하지 않습니다.")
            if checks["points"]:
                st.dataframe(checks["points"], hide_index=True, width="stretch")
            if checks["page_total"]:
                st.write(f"정답 페이지 인용: **{checks['page_hits']} / {checks['page_total']}곳** · 검색 Hit@5와 다른 값입니다.")
    with st.expander("정답 기준 확인 · 직접 채점", expanded=False):
        st.caption("기대 답변과 인용 원문을 확인한 뒤 점수를 남겨 주세요. 추가 모델 호출이나 채점 비용은 없습니다.")
        with st.form(f"review-{record['request_id']}"):
            updated_points = st.text_area("기대 답변 항목", value=points, height=90)
            updated_gold = st.text_input("정답 근거 페이지", value=gold_text,
                                         placeholder="inkjet_ko:118; laser_ko:626")
            a, b = st.columns(2)
            labels = list(SCORES)
            def selected(key):
                return next((i for i, label in enumerate(labels) if SCORES[label] == review.get(key)), 0)
            answer_label = a.selectbox("답변 점수", labels, index=selected("answer_score"))
            evidence_label = b.selectbox("근거 점수", labels, index=selected("evidence_score"))
            notes = st.text_area("채점 메모 · 판단 이유와 확인한 원문", value=review.get("notes", ""), height=80)
            save = st.form_submit_button("채점 저장")
        if save:
            try:
                parse_gold(updated_gold, aliases, documents)
                saved = save_review(history.storage_root(root), record, SCORES[answer_label], SCORES[evidence_label], notes, updated_points, updated_gold)
            except ValueError as exc:
                st.error(str(exc))
            except OSError:
                st.error("채점 기록을 저장하지 못했습니다. 저장 위치의 권한을 확인해 주세요.")
            else:
                st.session_state["question_review"] = saved
                st.session_state["question_reviews"][record["request_id"]] = saved
                st.rerun()
