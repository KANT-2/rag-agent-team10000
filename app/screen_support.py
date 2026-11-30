"""Local screen helpers. No model, index, or network calls."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

SCORES = {"채점 대기": None, "정답 · 1점": 1.0, "부분 정답 · 0.5점": 0.5, "오답 · 0점": 0.0}


def now_kst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def normalize_question(value: str) -> str:
    return " ".join(value.split())


def validate_body(body: object) -> bool:
    """Reject malformed successes before they crash the current screen or a batch."""
    if not isinstance(body, dict):
        return False
    if not isinstance(body.get("answer"), str) or not body["answer"].strip():
        return False
    if type(body.get("abstained")) is not bool:
        return False
    if not isinstance(body.get("evidence"), list) or not isinstance(body.get("retrieved_chunk_ids"), list):
        return False
    if any(not isinstance(x, str) for x in body["retrieved_chunk_ids"]):
        return False
    for item in body["evidence"]:
        if not isinstance(item, dict) or not isinstance(item.get("document_id"), str):
            return False
        page = item.get("pdf_page")
        if page is not None and (type(page) is not int or page < 1):
            return False
    usage = body.get("usage")
    return isinstance(usage, dict) and all(
        type(usage.get(k)) is int and usage[k] >= 0
        for k in ("input_tokens", "output_tokens", "total_tokens")
    )


def readable_answer(answer: str) -> str:
    """Only add paragraph breaks to long unformatted prose; never summarize facts."""
    answer = answer.strip()
    if "\n" in answer or len(answer) < 180 or re.search(r"(\*\*|`|\|)", answer):
        return answer
    sentences = re.split(r"(?<=[.!?。])\s+(?=\S)", answer)
    return "\n\n".join(" ".join(sentences[i:i + 2]) for i in range(0, len(sentences), 2))


def pdf_link(url: str | None, page: int | None = None) -> str | None:
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
        return urlunsplit(parts._replace(fragment=f"page={page}" if page else parts.fragment))
    except ValueError:
        return None


def parse_gold(text: str, aliases: dict[str, str], documents: dict[str, str]) -> list[tuple[str, int]]:
    pages = set()
    for token in re.split(r"[\n;,]+", text):
        if not token.strip():
            continue
        match = re.fullmatch(r"\s*([A-Za-z0-9_-]+)\s*:\s*([1-9]\d*)\s*", token)
        if not match:
            raise ValueError("정답 페이지는 문서 ID:페이지 형식으로 입력해 주세요. 예: inkjet_ko:118")
        doc = aliases.get(match[1], match[1])
        if doc not in documents:
            raise ValueError("등록된 문서 ID를 사용해 주세요. 예: inkjet_ko, laser_ko")
        pages.add((doc, int(match[2])))
    return sorted(pages)


def reference_checks(answer: str, evidence: list[dict], points: list[str], gold: list[tuple[str, int]]) -> dict:
    normalized = normalize_question(answer).casefold()
    clean = list(dict.fromkeys(normalize_question(p) for p in points if p.strip()))
    point_rows = [{"기대 항목": p, "문구 확인": "포함" if p.casefold() in normalized else "미발견"} for p in clean]
    cited = {(e["document_id"], e.get("pdf_page")) for e in evidence}
    unique_gold = set(map(tuple, gold))
    return {
        "points": point_rows,
        "literal_ratio": sum(r["문구 확인"] == "포함" for r in point_rows) / len(point_rows) if point_rows else None,
        "page_hits": len(unique_gold & cited) if unique_gold else None,
        "page_total": len(unique_gold),
    }


def result_fingerprint(record: dict) -> str:
    text = json.dumps({k: record.get(k) for k in ("request_id", "question", "body", "error")},
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record_folder(root: Path, request_id: str) -> Path:
    if not re.fullmatch(r"screen-[a-zA-Z0-9_-]{1,100}", request_id):
        raise ValueError("Invalid local request id")
    base = (root / "runs" / "screen_questions").resolve()
    folder = (base / request_id).resolve()
    if not folder.is_relative_to(base):
        raise ValueError("Invalid result path")
    return folder


def atomic_json(path: Path, value: dict) -> None:
    from uuid import uuid4
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with tmp.open("x", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            import os
            os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def save_result(root: Path, record: dict) -> Path:
    folder = record_folder(root, record["request_id"])
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "result.json"
    atomic_json(target, record)
    return target


def save_review(root: Path, record: dict, answer_score: float | None, evidence_score: float | None,
                notes: str, points: str, gold_text: str) -> dict:
    for score in (answer_score, evidence_score):
        if score is not None and (type(score) not in (int, float) or not math.isfinite(score) or score not in (0, .5, 1)):
            raise ValueError("Invalid manual score")
    review = {"reviewed_at": now_kst(), "method": "user_manual", "answer_score": answer_score,
              "evidence_score": evidence_score, "notes": notes, "expected_points": points,
              "gold_text": gold_text, "result_sha256": result_fingerprint(record)}
    folder = record_folder(root, record["request_id"])
    folder.mkdir(parents=True, exist_ok=True)
    # Each review is kept separately. Historical grades and answers are never overwritten.
    from uuid import uuid4
    atomic_json(folder / f"review_{uuid4().hex}.json", review)
    return review
