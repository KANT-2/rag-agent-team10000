"""채점기: runs/<run_id>/ 의 원본 로그로 발제문 지표를 계산한다.

자동으로 계산하는 것
- Hit@k (정답 근거 쪽이 검색 상위 k개에 있는지), 상태별 건수, 지연(평균·P50·P95), 토큰, 비용, 성공률·시간 초과율
- 근거 없음 유형의 거부 여부, 정답형의 부당 거부, 다른 문서(다른 모델 계열) 인용, 근거 없이 답한 답변

사람이 채점해야 하는 것 (grading_sheet.csv)
- answer_score   : 정답형 답변이 핵심 사실을 얼마나 충족하는지 (0, 0.5, 1 등 0~1)
- evidence_score : 실제 인용한 근거가 주장·모델·조건을 지지하는지 (0~1)
채점이 비어 있으면 Answer/Evidence Accuracy 는 "채점 대기"로 표시하고, 채점된 문항만으로 낸 임시값을 따로 보여준다.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import yaml

DONE = {"answered", "no_evidence"}
CHUNK_RE = re.compile(r"^(?P<doc>[^:]+):p(?P<page>\d+):")
SHEET_COLUMNS = [
    "question_id", "origin", "type", "target_models", "question", "expected_answer_points", "gold_evidence",
    "status", "answer", "cited_pages", "auto_citation_page_match", "auto_cross_doc_citation",
    "auto_answer_score", "answer_score", "evidence_score", "grader", "notes",
]


# ---------- 읽기 ----------

def read_jsonl(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def model_to_doc(sources_yaml: Path) -> dict[str, str]:
    """모델 → 그 제품군의 사용자 설명서. companion_of 가 있는 보조 문서(빠른 설정 가이드)는 건너뛴다."""
    docs = yaml.safe_load(Path(sources_yaml).read_text(encoding="utf-8"))["documents"]
    return {m: d["document_id"] for d in docs if not d.get("companion_of") for m in d.get("target_models", [])}


def chunk_page(chunk_id: str) -> tuple[str, int] | None:
    """chunk_id 규칙 `{document_id}:p{쪽:04d}:{순번}` 에서 (문서, 쪽)을 꺼낸다."""
    m = CHUNK_RE.match(chunk_id or "")
    return (m["doc"], int(m["page"])) if m else None


def gold_pages(question: dict) -> set[tuple[str, int]]:
    pages = set()
    for g in question.get("gold_evidence", []) or []:
        start = g.get("page_pdf")
        if not start:
            continue
        end = g.get("page_pdf_end") or start
        for p in range(int(start), int(end) + 1):
            pages.add((g["document_id"], p))
    return pages


def ranked_ids(retrieval: dict | None) -> list[str]:
    """최종 순위 목록. final_ranking(가산점 등 최종 보정 후)이 있으면 그것,
    없으면 재정렬(reranked) → 결합(fused) → vector → bm25 순."""
    final = (retrieval or {}).get("final_ranking") or []
    if final:
        return [c["chunk_id"] for c in sorted(final, key=lambda c: c.get("rank", 10**9))]
    cands = (retrieval or {}).get("candidates") or {}
    for stage in ("reranked", "fused", "vector", "bm25"):
        lst = cands.get(stage) or []
        if lst:
            return [c["chunk_id"] for c in sorted(lst, key=lambda c: c.get("rank", 10**9))]
    return list((retrieval or {}).get("final_context_ids") or [])


# ---------- 문항별 자동 판정 ----------

def hit_rank(question: dict, retrieval: dict | None, k: int) -> int | None:
    """정답 근거 쪽이 처음 나온 순위(1부터). 상위 k개 안에 없으면 None.

    검색 로그의 final_ranking 에 page_pdf/page_pdf_end 가 있으면 조각이 걸친 쪽 범위 전체로 판정하고,
    없으면 chunk_id 의 시작 쪽만 본다.
    """
    gold = gold_pages(question)
    spans = {c["chunk_id"]: c for c in (retrieval or {}).get("final_ranking") or [] if c.get("page_pdf")}
    for i, cid in enumerate(ranked_ids(retrieval)[:k], 1):
        doc_page = chunk_page(cid)
        if not doc_page:
            continue
        doc, start = doc_page
        end = spans[cid].get("page_pdf_end", start) if cid in spans else start
        if any((doc, p) in gold for p in range(start, end + 1)):
            return i
    return None


def cited_pages(answer: dict) -> list[tuple[str, int]]:
    out = []
    for c in answer.get("citations") or []:
        doc, page = c.get("document_id"), c.get("page_pdf")
        if (not doc or not page) and c.get("chunk_id"):
            parsed = chunk_page(c["chunk_id"])
            if parsed:
                doc, page = parsed
        if doc and page:
            out.append((doc, int(page)))
    return out


def cross_doc_citation(answer: dict, target_models: list[str], m2d: dict[str, str]) -> bool:
    """질문 모델의 매뉴얼이 아닌 문서를 인용했는지 (예: 잉크젯 모델 질문에 레이저 매뉴얼 인용).
    같은 제품군의 빠른 설정 가이드와 제품 브로슈어(2026-11-26, 내부·공식 ID)는 그 매뉴얼과 같은 문서로 본다."""
    from .models import companion_documents

    allowed = {m2d[m] for m in target_models if m in m2d}
    allowed |= {doc for manual in list(allowed) for doc in companion_documents().get(manual, ())}  # 같은 제품군 가이드
    docs = [doc for doc, _ in cited_pages(answer)]
    if not allowed or all(doc in allowed for doc in docs):
        return False
    # 다른 문서를 인용했을 때만 브로슈어 목록(configs/brochures.yaml)을 읽어 같은 제품군 브로슈어를 더한다.
    from .brochures import brochure_family, brochure_official_ids

    official = brochure_official_ids()
    allowed |= {doc for brochure, manual in brochure_family().items() if manual in allowed
                for doc in (brochure, official[brochure])}
    return any(doc not in allowed for doc in docs)


def auto_answer_score(question: dict, answer: dict | None) -> float | None:
    """사람 채점 없이 정할 수 있는 점수. 정할 수 없으면 None (= 사람이 채점)."""
    if answer is None or answer.get("status") not in DONE:
        return 0.0  # 누락·오류·시간 초과는 0
    if question.get("type") == "no_evidence":
        return 1.0 if answer["status"] == "no_evidence" else 0.0
    if answer["status"] == "no_evidence":
        return 0.0  # 정답형을 거부 = 오답
    return None


# ---------- 통계 ----------

def percentile(values: list[float], p: float) -> float | None:
    """선형 보간 백분위 (numpy 기본 방식과 같음)."""
    if not values:
        return None
    s = sorted(values)
    pos = (len(s) - 1) * p / 100
    lo, hi = int(pos), min(int(pos) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (pos - lo), 1)


def _ratio(num: float, den: int) -> float | None:
    return round(num / den, 4) if den else None


def latency_stats(records: list[dict]) -> dict:
    lat = [r["latency_ms_total"] for r in records if r.get("status") in DONE]
    return {"n_completed": len(lat),
            "mean_ms": round(sum(lat) / len(lat), 1) if lat else None,
            "p50_ms": percentile(lat, 50), "p95_ms": percentile(lat, 95)}


def usage_stats(records: list[dict]) -> dict:
    n = len(records)
    tin = sum(r["tokens"]["input"] for r in records)
    tout = sum(r["tokens"]["output"] for r in records)
    unknown_cost = [r["question_id"] for r in records if r.get("cost") is None]
    est = sum(1 for r in records if r["tokens"].get("measured") is False)
    total_cost = sum(r["cost"] for r in records if r.get("cost") is not None)
    currencies = sorted({r["cost_currency"] for r in records if r.get("cost_currency")})
    # 질의 임베딩 호출은 공식 usage 합계와 따로 센다. 기록 필드가 없는 옛 실행은 0이 아니라 None(미기록)이다.
    embedding = [c for r in records for c in r.get("embedding_calls") or []]
    embedding_recorded = bool(records) and all("embedding_calls" in r for r in records)
    failed_recorded = bool(records) and all("failed_calls" in r for r in records)
    return {
        "input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout,
        "avg_input_tokens": _ratio(tin, n), "avg_output_tokens": _ratio(tout, n), "avg_total_tokens": _ratio(tin + tout, n),
        "questions_with_estimated_tokens": est,
        "total_cost": round(total_cost, 6) if not unknown_cost else None,
        "cost_per_question": _ratio(total_cost, n) if not unknown_cost else None,
        "cost_currency": ",".join(currencies) or None,
        "cost_unknown_questions": unknown_cost,
        "embedding_calls": len(embedding) if embedding_recorded else None,
        "embedding_input_tokens": sum(c["input_tokens"] for c in embedding if type(c.get("input_tokens")) is int)
        if embedding_recorded else None,
        "embedding_calls_without_usage": sum(1 for c in embedding if type(c.get("input_tokens")) is not int)
        if embedding_recorded else None,
        # usage 를 받지 못한 생성 호출 수. 토큰 합계에는 들어가지 않는다. 옛 실행은 None(미기록).
        "failed_generation_calls": sum(len(r["failed_calls"]) for r in records) if failed_recorded else None,
        "questions_with_failed_calls": [r["question_id"] for r in records if r.get("failed_calls")]
        if failed_recorded else None,
    }


# ---------- 채점표 ----------

def load_grades(path: Path) -> dict[str, dict]:
    path = Path(path)
    if not path.exists():
        return {}
    grades = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            g = {}
            for key in ("answer_score", "evidence_score"):
                v = (row.get(key) or "").strip()
                if v:
                    x = float(v)
                    if not 0 <= x <= 1:
                        raise ValueError(f"{row['question_id']} {key}={v}: 0~1 사이 값이어야 합니다")
                    g[key] = x
            grades[row["question_id"]] = g
    return grades


def write_grading_sheet(path: Path, questions: list[dict], answers: dict[str, dict], m2d: dict[str, str]) -> None:
    """사람이 채점할 표를 만든다. 엑셀에서 한글이 깨지지 않게 UTF-8 BOM으로 저장한다."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        w.writeheader()
        for q in questions:
            a = answers.get(q["question_id"])
            cited = cited_pages(a) if a else []
            gold = gold_pages(q)
            auto = auto_answer_score(q, a)
            w.writerow({
                "question_id": q["question_id"], "origin": q.get("origin"), "type": q.get("type"),
                "target_models": "/".join(q.get("target_models", [])), "question": q.get("question"),
                "expected_answer_points": " | ".join(q.get("expected_answer_points", [])),
                "gold_evidence": " ".join(f"{d}:p{p}" for d, p in sorted(gold)),
                "status": a["status"] if a else "missing",
                "answer": (a or {}).get("answer") or "",
                "cited_pages": " ".join(f"{d}:p{p}" for d, p in cited),
                "auto_citation_page_match": int(any(c in gold for c in cited)) if gold else "",
                "auto_cross_doc_citation": int(cross_doc_citation(a, q.get("target_models", []), m2d)) if a else "",
                "auto_answer_score": "" if auto is None else auto,
                "answer_score": "", "evidence_score": "", "grader": "", "notes": "",
            })


# ---------- 전체 계산 ----------

def compute(questions: list[dict], answers: list[dict], retrievals: list[dict], grades: dict[str, dict],
            m2d: dict[str, str], k: int = 5, timeout_s: float = 60) -> dict:
    a_by = {a["question_id"]: a for a in answers}
    r_by = {r["question_id"]: r for r in retrievals}

    rows = []
    for q in questions:
        qid = q["question_id"]
        a, r, g = a_by.get(qid), r_by.get(qid), grades.get(qid, {})
        answerable = q.get("type") != "no_evidence"
        auto = auto_answer_score(q, a)
        if auto is None:            # 정답형에 답한 경우: 사람 채점 필요
            ans = g.get("answer_score")
        elif not answerable:        # 근거 없음 유형: 자동 판정, 사람이 고쳐 쓸 수 있음
            ans = g.get("answer_score", auto)
        else:                       # 오류·시간 초과·부당 거부: 0으로 고정
            ans = auto
        evid = None
        if answerable and a and a.get("status") == "answered":
            evid = g.get("evidence_score")
        rank = hit_rank(q, r, k) if answerable and gold_pages(q) else None
        rows.append({
            "question_id": qid, "origin": q.get("origin"), "type": q.get("type"), "answerable": answerable,
            "status": a["status"] if a else "missing",
            "answer_score": ans, "evidence_score": evid,
            "evidence_applicable": bool(answerable and a and a.get("status") == "answered"),
            "has_gold": bool(gold_pages(q)), "hit_rank": rank,
            "cited_pages": [f"{d}:p{p}" for d, p in cited_pages(a)] if a else [],
            "cross_doc_citation": cross_doc_citation(a, q.get("target_models", []), m2d) if a else False,
            "unjust_refusal": bool(answerable and a and a.get("status") == "no_evidence"),
            "answered_without_citation": bool(a and a.get("status") == "answered" and not a.get("citations")),
            "latency_ms_total": a["latency_ms_total"] if a else None,
            "attempts": a["attempts"] if a else 0,
        })

    def summarize(sel: list[dict]) -> dict:
        n = len(sel)
        recs = [a_by[x["question_id"]] for x in sel if x["question_id"] in a_by]
        ans_scores = [x["answer_score"] for x in sel]
        graded = [s for s in ans_scores if s is not None]
        ev_rows = [x for x in sel if x["evidence_applicable"]]
        ev_graded = [x["evidence_score"] for x in ev_rows if x["evidence_score"] is not None]
        hit_rows = [x for x in sel if x["answerable"] and x["has_gold"]]
        noev = [x for x in sel if not x["answerable"]]
        answerable = [x for x in sel if x["answerable"]]
        statuses: dict[str, int] = {}
        for x in sel:
            statuses[x["status"]] = statuses.get(x["status"], 0) + 1
        done = sum(1 for x in sel if x["status"] in DONE)
        timeouts = sum(1 for a in recs if a.get("timed_out"))
        return {
            "n_questions": n, "n_attempted": len(recs),
            "status_counts": statuses,
            "answer_accuracy": _ratio(sum(ans_scores), n) if graded and len(graded) == n else None,
            "answer_accuracy_pending": n - len(graded),
            "answer_accuracy_graded_only": _ratio(sum(graded), len(graded)),
            "evidence_accuracy": _ratio(sum(ev_graded), len(ev_rows)) if ev_rows and len(ev_graded) == len(ev_rows) else None,
            "evidence_accuracy_pending": len(ev_rows) - len(ev_graded),
            "evidence_accuracy_denominator": len(ev_rows),
            f"hit_at_{k}": _ratio(sum(1 for x in hit_rows if x["hit_rank"]), len(hit_rows)),
            f"hit_at_{k}_denominator": len(hit_rows),
            "answerable_without_gold": sum(1 for x in answerable if not x["has_gold"]),
            "abstention_accuracy": _ratio(
                sum(1 for x in answerable if x["status"] == "answered") + sum(1 for x in noev if x["status"] == "no_evidence"), n),
            "no_evidence_refusal_rate": _ratio(sum(1 for x in noev if x["status"] == "no_evidence"), len(noev)),
            "no_evidence_answer_rate": _ratio(sum(1 for x in noev if x["status"] == "answered"), len(noev)),
            "no_evidence_denominator": len(noev),
            "unjust_refusals": sum(1 for x in sel if x["unjust_refusal"]),
            "answered_without_citation_rate": _ratio(sum(1 for x in sel if x["answered_without_citation"]), n),
            "cross_doc_citations": sum(1 for x in sel if x["cross_doc_citation"]),
            "latency": latency_stats(recs),
            "errors": sum(v for s, v in statuses.items() if s.endswith("_error")),
            "timeouts": timeouts,
            "retries": sum(max(a.get("attempts", 1) - 1, 0) for a in recs),
            "success_rate": _ratio(done, len(recs)),
            "timeout_rate": _ratio(timeouts, len(recs)),
            "usage": usage_stats(recs),
            "cache": {
                "hit": {"n": sum(1 for a in recs if a.get("cache_hit")),
                        "latency": latency_stats([a for a in recs if a.get("cache_hit")]),
                        "usage": usage_stats([a for a in recs if a.get("cache_hit")])},
                "miss": {"n": sum(1 for a in recs if not a.get("cache_hit")),
                         "latency": latency_stats([a for a in recs if not a.get("cache_hit")]),
                         "usage": usage_stats([a for a in recs if not a.get("cache_hit")])},
            },
        }

    groups = {"all": rows}
    for origin in sorted({x["origin"] or "unknown" for x in rows}):
        groups[origin] = [x for x in rows if (x["origin"] or "unknown") == origin]
    return {"k": k, "timeout_s": timeout_s, "groups": {name: summarize(sel) for name, sel in groups.items()},
            "per_question": rows}


# ---------- 보고서 ----------

def _fmt(v, pct=False):
    if v is None:
        return "—"
    return f"{v * 100:.1f}%" if pct else str(v)


def format_report(metrics: dict, meta: dict) -> str:
    """원문·답변 문장 없이 지표와 chunk/쪽 정보만 담은 보고서 (reports/ 에 커밋 가능)."""
    k = metrics["k"]
    lines = [f"# 평가 결과 — {meta.get('run_id')}", "",
             f"- 파이프라인: `{meta.get('pipeline')}` / 설정 해시 `{meta.get('config_hash')}`",
             f"- git: `{(meta.get('git') or {}).get('commit')}` (작업 트리 변경 있음: {(meta.get('git') or {}).get('dirty')})",
             f"- 질문 파일: `{meta.get('questions_path')}` (sha256 `{str(meta.get('questions_sha256'))[:12]}…`, 미검증 제외 {meta.get('skipped_unverified')}건)",
             f"- 실행: {meta.get('started_at')} ~ {meta.get('finished_at')}, 제한 {metrics['timeout_s']}초",
             "", "`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.", ""]
    for name, s in metrics["groups"].items():
        u, lat = s["usage"], s["latency"]
        lines += [f"## 그룹: {name} (문항 {s['n_questions']}, 시도 {s['n_attempted']})", "",
                  "| 지표 | 값 | 분모·비고 |", "| --- | --- | --- |",
                  f"| Answer Accuracy | {_fmt(s['answer_accuracy'], True)} | 전체 {s['n_questions']} / 채점 대기 {s['answer_accuracy_pending']} (채점분 임시값 {_fmt(s['answer_accuracy_graded_only'], True)}) |",
                  f"| Evidence Accuracy | {_fmt(s['evidence_accuracy'], True)} | 거부 제외 정답형 {s['evidence_accuracy_denominator']} / 채점 대기 {s['evidence_accuracy_pending']} |",
                  f"| Hit@{k} | {_fmt(s[f'hit_at_{k}'], True)} | 정답 근거가 있는 정답형 {s[f'hit_at_{k}_denominator']} (정답 근거 미기재 {s['answerable_without_gold']}) |",
                  f"| Abstention Accuracy | {_fmt(s['abstention_accuracy'], True)} | 전체 {s['n_questions']} |",
                  f"| 근거 없음 거부율 | {_fmt(s['no_evidence_refusal_rate'], True)} | 근거 없음 {s['no_evidence_denominator']} |",
                  f"| 근거 없음 문항 오응답률 | {_fmt(s['no_evidence_answer_rate'], True)} | 근거 없음 {s['no_evidence_denominator']} |",
                  f"| 부당 거부 | {s['unjust_refusals']} | 정답형인데 거부 |",
                  f"| 근거 없이 답한 비율 | {_fmt(s['answered_without_citation_rate'], True)} | 인용 0개 답변 |",
                  f"| 다른 매뉴얼 인용 | {s['cross_doc_citations']} | 질문 모델의 매뉴얼이 아닌 문서 인용 |",
                  f"| 지연 평균 / P50 / P95 | {_fmt(lat['mean_ms'])} / {_fmt(lat['p50_ms'])} / {_fmt(lat['p95_ms'])} ms | 완료 응답 n={lat['n_completed']} |",
                  f"| 오류 / 시간 초과 / 재시도 | {s['errors']} / {s['timeouts']} / {s['retries']} | 상태: {s['status_counts']} |",
                  f"| 성공률 / 시간 초과율 | {_fmt(s['success_rate'], True)} / {_fmt(s['timeout_rate'], True)} | 시도 {s['n_attempted']} |",
                  f"| 토큰 입력 / 출력 / 합계 | {u['input_tokens']} / {u['output_tokens']} / {u['total_tokens']} | 문항 평균 합계 {_fmt(u['avg_total_tokens'])}, 추정치 포함 문항 {u['questions_with_estimated_tokens']} |",
                  f"| 문항당 비용 | {_fmt(u['cost_per_question'])} {u['cost_currency'] or ''} | 비용 미산정 문항 {len(u['cost_unknown_questions'])} |",
                  (f"| 질의 임베딩 호출 / 입력 토큰 | {u['embedding_calls']} / {u['embedding_input_tokens']} | "
                   f"공식 usage 합계에는 넣지 않음, usage 없는 호출 {u['embedding_calls_without_usage']} |"
                   if u.get("embedding_calls") is not None else "| 질의 임베딩 호출 / 입력 토큰 | 미기록 | 이 실행의 answers.jsonl 에 embedding_calls 없음 |"),
                  (f"| usage 없는 생성 호출 | {u['failed_generation_calls']} | 토큰 합계에 넣지 않음, 문항 {', '.join(u['questions_with_failed_calls']) or '없음'} |"
                   if u.get("failed_generation_calls") is not None else "| usage 없는 생성 호출 | 미기록 | 이 실행의 answers.jsonl 에 failed_calls 없음 |"),
                  f"| 캐시 적중 / 미적중 | {s['cache']['hit']['n']} / {s['cache']['miss']['n']} | P95 적중 {_fmt(s['cache']['hit']['latency']['p95_ms'])} ms, 미적중 {_fmt(s['cache']['miss']['latency']['p95_ms'])} ms |",
                  ""]
    lines += ["## 문항별", "", f"| question_id | origin | type | status | Hit 순위(≤{k}) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for x in metrics["per_question"]:
        lines.append(f"| {x['question_id']} | {x['origin']} | {x['type']} | {x['status']} | {_fmt(x['hit_rank'])} | "
                     f"{' '.join(x['cited_pages']) or '—'} | {_fmt(x['answer_score'])} | {_fmt(x['evidence_score'])} | "
                     f"{'예' if x['cross_doc_citation'] else ''} | {_fmt(x['latency_ms_total'])} | {x['attempts']} |")
    return "\n".join(lines) + "\n"
