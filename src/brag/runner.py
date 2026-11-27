"""평가 실행기: 질문마다 파이프라인을 호출하고, 60초 제한·1회 재시도를 적용해 원본 로그를 남긴다.

출력 (runs/<run_id>/, Git 제외):
- answers.jsonl    질문별 상태·답변·인용·지연·토큰·비용·재시도 횟수
- retrieval.jsonl  질문별 검색 후보·순위·점수 (파이프라인이 trace.retrieval 에 넣은 값)
- run_meta.json    실행 조건(설정 해시, 질문 파일 해시, git 커밋, 시작·종료 시각)

실패·시간 초과도 지우지 않고 그대로 기록한다.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import platform
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .tracing import DeadlineExceeded, GenerationError, RateLimitedError, RetrievalError, RetryableError, Trace

KST = timezone(timedelta(hours=9))
DONE_STATUSES = {"answered", "no_evidence"}


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_questions(path: Path, include_unverified: bool = False) -> tuple[list[dict], int]:
    """질문 파일을 읽는다. verified=false 인 질문은 기본적으로 제외하고, 제외한 수를 함께 돌려준다."""
    questions, skipped = [], 0
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            q = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}:{n} JSON 형식 오류: {e}") from e
        if q.get("verified") is False and not include_unverified:
            skipped += 1
            continue
        questions.append(q)
    ids = [q["question_id"] for q in questions]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"question_id 중복: {sorted(dup)}")
    return questions, skipped


def load_pipeline(spec: str) -> Callable:
    """'패키지.모듈:함수' 형식의 문자열로 파이프라인 함수를 불러온다. 예: brag.demo_pipeline:answer"""
    module_name, _, func_name = spec.partition(":")
    if not func_name:
        raise ValueError("파이프라인은 '모듈:함수' 형식으로 지정하세요. 예: brag.demo_pipeline:answer")
    return getattr(importlib.import_module(module_name), func_name)


def call_cost(call: dict, prices: dict) -> tuple[float | None, str | None]:
    """호출 1회의 비용. 파이프라인이 준 값이 있으면 그대로, 없으면 configs/eval.yaml 단가로 계산."""
    if call.get("cost_usd") is not None:
        return float(call["cost_usd"]), "USD"
    p = (prices or {}).get(call.get("model"))
    if not p:
        return None, None
    cost = call["input_tokens"] * p["input_per_1m"] / 1e6 + call["output_tokens"] * p["output_per_1m"] / 1e6
    return cost, p.get("currency")


def _run_with_deadline(fn: Callable, question: dict, trace: Trace, timeout_s: float):
    """fn 을 별도 스레드에서 실행하고 timeout_s 까지만 기다린다.

    시간이 지나면 ('timeout', None)을 돌려준다. 파이썬은 스레드를 강제로 멈출 수 없어서
    그 스레드는 뒤에서 끝날 때까지 돌지만(daemon), 결과는 무시하고 시간 초과로 기록한다.
    """
    box: dict = {}

    def target():
        try:
            box["result"] = fn(question, trace)
        except BaseException as e:  # noqa: BLE001 - 모든 실패를 기록해야 한다
            box["error"] = e

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout=max(timeout_s, 0))
    if th.is_alive():
        return "timeout", None
    if "error" in box:
        return "error", box["error"]
    return "ok", box.get("result")


def run_one(fn: Callable, question: dict, timeout_s: float = 60, max_retries: int = 1,
            prices: dict | None = None) -> tuple[dict, dict]:
    """질문 1개 실행. (answers 레코드, retrieval 레코드)를 돌려준다."""
    t0 = time.monotonic()
    trace = Trace(deadline=t0 + timeout_s)
    attempts, status, result, error = 0, None, None, None

    while True:
        attempts += 1
        remaining = timeout_s - (time.monotonic() - t0)
        if remaining <= 0:
            status = "timeout"
            break
        outcome, value = _run_with_deadline(fn, question, trace, remaining)
        if outcome == "timeout":
            status = "timeout"
            break
        if outcome == "ok":
            if not isinstance(value, dict) or value.get("status") not in DONE_STATUSES:
                status = "pipeline_error"
                error = {"type": "InvalidResult",
                         "message": "파이프라인 반환값은 status가 'answered' 또는 'no_evidence'인 dict여야 합니다"}
            else:
                status, result = value["status"], value
            break
        # outcome == "error"
        e = value
        error = {"type": type(e).__name__, "message": str(e)[:500]}
        if isinstance(e, DeadlineExceeded):
            status = "timeout"
        elif isinstance(e, RetryableError):
            # 임베딩 요청 한도 초과(429, RateLimitedError)로는 답 전체를 다시 하지 않는다(발제문: 네트워크·5xx 오류만 1회).
            if (not isinstance(e, RateLimitedError) and attempts <= max_retries
                    and (timeout_s - (time.monotonic() - t0)) > 0):
                continue  # 1회 재시도 (시간·토큰은 계속 누적)
            status = getattr(e, "stage", "generation") + "_error"
        elif isinstance(e, RetrievalError):
            status = "retrieval_error"
        elif isinstance(e, GenerationError):
            status = "generation_error"
        else:
            status = "pipeline_error"
        break

    elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
    snap = trace.snapshot()
    calls = snap["calls"]
    costs = [call_cost(c, prices or {}) for c in calls]
    for c, (cost, cur) in zip(calls, costs):
        c["cost"], c["cost_currency"] = cost, cur
    known = [c for c, _ in costs if c is not None]
    currencies = {cur for _, cur in costs if cur}
    in_tok = sum(c["input_tokens"] for c in calls)
    out_tok = sum(c["output_tokens"] for c in calls)

    result = result or {}
    answer_rec = {
        "question_id": question["question_id"],
        "origin": question.get("origin"),
        "type": question.get("type"),
        "target_models": question.get("target_models", []),
        "status": status,
        "answer": result.get("answer"),
        "citations": result.get("citations", []),
        "error": error,
        "attempts": attempts,
        "latency_ms_total": elapsed_ms,
        "timed_out": status == "timeout" or elapsed_ms > timeout_s * 1000,
        "tokens": {"input": in_tok, "output": out_tok, "total": in_tok + out_tok,
                   "measured": all(c["measured"] for c in calls) if calls else None},
        "cost": sum(known) if calls and len(known) == len(calls) else (0.0 if not calls else None),
        "cost_currency": ",".join(sorted(currencies)) or None,
        "calls": calls,
        # 질의 임베딩 호출(과금). 공식 usage(tokens·cost)는 생성 호출만 합산하므로 따로 남긴다.
        "embedding_calls": snap["embedding_calls"],
        # usage 를 받지 못한 생성 호출(연결 오류·시간 초과·HTTP 오류·usage 누락). 0으로 보지 않고 사유를 남긴다(공지 11/25).
        "failed_calls": snap["failed_calls"],
        "cache_hit": bool(snap["cache_hit"]),
        "query_original": question.get("question"),
        "query_used": snap["query_used"] or question.get("question"),
        "meta": result.get("meta", {}),
    }
    retrieval_rec = {"question_id": question["question_id"], **(snap["retrieval"] or {})}
    return answer_rec, retrieval_rec


def git_state(root: Path) -> dict:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout.strip())
        return {"commit": commit or None, "dirty": dirty}
    except OSError:
        return {"commit": None, "dirty": None}


def config_hash(obj: dict) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:12]



def run_config_hash(pipeline_spec, pipeline_config, eval_cfg, extra_meta=None):
    identity = {
        "pipeline": pipeline_spec,
        "pipeline_config": pipeline_config or {},
        "eval": {
            k: eval_cfg.get(k)
            for k in ("timeout_s", "max_retries")
        },
    }

    data = (extra_meta or {}).get("data_identity")
    if data is not None:
        identity["data_identity"] = data

    return config_hash(identity)


def run_questions(fn: Callable, pipeline_spec: str, questions: list[dict], out_dir: Path,
                  eval_cfg: dict, pipeline_config: dict | None = None, extra_meta: dict | None = None,
                  progress: Callable[[str], None] = print) -> dict:
    """질문 목록 전체를 실행하고 runs/<run_id>/ 에 기록한다. 한 질문마다 바로 파일에 추가하므로 중간에 멈춰도 기록이 남는다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ans_path, ret_path = out_dir / "answers.jsonl", out_dir / "retrieval.jsonl"
    if ans_path.exists() or ret_path.exists():
        raise FileExistsError(f"{out_dir} 에 이미 실행 기록이 있습니다. 다른 --run-id 를 쓰세요.")

    meta = {
        "run_id": out_dir.name,
        "pipeline": pipeline_spec,
        "pipeline_config": pipeline_config or {},
        "eval_config": {k: eval_cfg.get(k) for k in ("timeout_s", "max_retries", "hit_k")},
        "config_hash": run_config_hash(
            pipeline_spec, pipeline_config, eval_cfg, extra_meta
        ),
        "started_at": now_kst(),
        "python": platform.python_version(),
        "n_questions": len(questions),
        "question_ids": [q["question_id"] for q in questions],  # 채점 대상 = 실행하려던 질문 전체
        **(extra_meta or {}),
    }
    (out_dir / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(ans_path, "a", encoding="utf-8") as fa, open(ret_path, "a", encoding="utf-8") as fr:
        for i, q in enumerate(questions, 1):
            a, r = run_one(fn, q, eval_cfg.get("timeout_s", 60), eval_cfg.get("max_retries", 1), eval_cfg.get("prices"))
            a["run_id"] = r["run_id"] = meta["run_id"]
            a["config_hash"] = r["config_hash"] = meta["config_hash"]
            fa.write(json.dumps(a, ensure_ascii=False) + "\n"); fa.flush()
            fr.write(json.dumps(r, ensure_ascii=False) + "\n"); fr.flush()
            progress(f"[{i}/{len(questions)}] {q['question_id']}: {a['status']} "
                     f"{a['latency_ms_total']:.0f}ms 시도 {a['attempts']}회")

    meta["finished_at"] = now_kst()
    (out_dir / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
