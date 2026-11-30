"""Local disk-backed dashboard history; never calls the RAG or judging API."""
from pathlib import Path
import json
import os
import re
from app.screen_support import atomic_json, record_folder, result_fingerprint, validate_body


def storage_root(root):
    # An explicit override allows isolated local UI tests.
    return Path(os.environ.get("BRAG_SCREEN_HISTORY_ROOT") or root)


def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def _latest(folder, pattern, record, date_key):
    candidates = []
    for p in folder.glob(pattern):
        if p.is_symlink():
            continue
        obj = _read(p)
        if not obj or obj.get("result_sha256") != result_fingerprint(record):
            continue
        if any(obj.get(k) is not None and (type(obj[k]) not in (int, float) or obj[k] not in (0, .5, 1))
               for k in ("answer_score", "evidence_score")):
            continue
        try:
            candidates.append((str(obj.get(date_key) or ""), p.stat().st_mtime_ns, p.name, obj))
        except OSError:
            continue
    return max(candidates, key=lambda x: x[:3])[3] if candidates else {}


def load_questions(root, include_archived=False):
    base = storage_root(root) / "runs/screen_questions"
    records, reviews, judgments = [], {}, {}
    skipped = 0
    for p in sorted(base.glob("screen-*/result.json")):
        if p.is_symlink() or p.parent.is_symlink():
            skipped += 1
            continue
        rid = p.parent.name
        try:
            folder = record_folder(storage_root(root), rid)
        except ValueError:
            skipped += 1
            continue
        archived = (folder / "archived.json").exists()
        if archived and not include_archived:
            continue
        record = _read(p)
        if (not record or record.get("request_id") != rid or not isinstance(record.get("question"), str)
                or not (validate_body(record.get("body")) or (isinstance(record.get("error"), str) and not record.get("body")))):
            skipped += 1
            continue
        ref = record.get("reference") or {}
        if not isinstance(ref, dict) or not isinstance(ref.get("gold", []), list) or any(
            not isinstance(g, (list, tuple)) or len(g) != 2 or not isinstance(g[0], str)
            or type(g[1]) is not int or g[1] < 1 for g in ref.get("gold", [])
        ) or any(not isinstance(ref.get(k, ""), str) for k in ("points", "gold_text")):
            skipped += 1
            continue
        record = dict(record, archived=archived)
        records.append(record)
        reviews[rid] = _latest(folder, "review_*.json", record, "reviewed_at")
        judgments[rid] = _latest(folder, "ai_judgment_*.json", record, "judged_at")
    records.sort(key=lambda r: (str(r.get("created_at") or ""), r["request_id"]))
    return records, {k:v for k,v in reviews.items() if v}, {k:v for k,v in judgments.items() if v}, skipped


def archive_questions(root, records):
    for record in records:
        folder = record_folder(storage_root(root), record["request_id"])
        # Only archive already saved records; never remove a result or review.
        if (folder / "result.json").is_file():
            atomic_json(folder / "archived.json", {"archived": True})


def model_scope(record):
    usage = ((record or {}).get("body") or {}).get("usage") or {}
    return (usage.get("model") or "미확인", usage.get("embedding_model") or "미확인")


def match_reference(question, references):
    references = references or {}
    if question in references:
        return references[question], "exact"
    # Permit only the numbered label copied from this UI, not semantic matching.
    match = re.fullmatch(r"[0-9]{1,4}\s*·\s*(.+)", question)
    if match and match[1] in references:
        return references[match[1]], "numbered_copy"
    return None, None


def save_batch(root, run):
    rid = run["batch_id"]
    if not re.fullmatch(r"batch-[a-f0-9]{32}", rid):
        raise ValueError("Invalid batch id")
    base = (storage_root(root) / "runs/screen_batches").resolve()
    folder = (base / rid).resolve()
    if not folder.is_relative_to(base):
        raise ValueError("Invalid batch path")
    atomic_json(folder / "result.json", run)


def load_batches(root):
    runs = []
    for p in (storage_root(root) / "runs/screen_batches").glob("batch-*/result.json"):
        if p.is_symlink() or p.parent.is_symlink():
            continue
        value = _read(p)
        if (value and value.get("batch_id") == p.parent.name and isinstance(value.get("rows"), list)
                and value["rows"] and all(isinstance(r, dict) and {"상태", "자동 확인", "근거 쪽", "인용", "응답(초)", "입력 토큰", "출력 토큰"} <= r.keys() for r in value["rows"])):
            runs.append(value)
    return sorted(runs, key=lambda r: (str(r.get("started_at") or ""), r["batch_id"]), reverse=True)


def score_text(value):
    return f"{value:.0%}" if type(value) in (int, float) and value in (0, .5, 1) else "미측정"


def score_display(record, review, ai, key):
    score = review.get(key)
    if score is not None:
        return score_text(score), "사용자 직접 채점"
    if ai.get("state") == "graded" and ai.get(key) is not None:
        basis = "AI 보조 채점 · 비공식"
        if ai.get("basis") == "cited_sources":
            basis += " · 인용 원문 한정"
        return score_text(ai[key]), basis
    if not record:
        return "—", "응답 후 표시"
    if not record.get("body"):
        return "평가 불가", "요청 처리 실패"
    if ai.get("state") == "error":
        return "채점 실패", "상세 사유 확인"
    if ai.get("state") in ("graded", "unavailable"):
        return "평가 불가", "원문 또는 정답 기준 부족"
    if record.get("ai_enabled") is False:
        return "채점 OFF", "직접 채점 가능"
    return "미채점", "채점 기록 없음"
