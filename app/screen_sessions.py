"""Disk-backed conversation sessions layered over immutable question records.

The session files contain only metadata and request IDs. Existing result/review files are
never rewritten during migration, so an older dashboard can still read them unchanged.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from app.screen_support import atomic_json, normalize_question, now_kst


SCHEMA_VERSION = 1
SESSION_ID = re.compile(r"session-[a-f0-9]{32}")


def _base(root: Path) -> Path:
    return Path(root).resolve() / "runs" / "screen_sessions"


def _folder(root: Path, session_id: str) -> Path:
    if not SESSION_ID.fullmatch(session_id):
        raise ValueError("Invalid session id")
    base = _base(root).resolve()
    folder = (base / session_id).resolve()
    if not folder.is_relative_to(base):
        raise ValueError("Invalid session path")
    return folder


def _read(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _valid(value: dict | None, folder_name: str) -> bool:
    return bool(
        value
        and value.get("schema_version") == SCHEMA_VERSION
        and value.get("session_id") == folder_name
        and SESSION_ID.fullmatch(folder_name)
        and isinstance(value.get("title"), str)
        and value["title"].strip()
        and isinstance(value.get("request_ids"), list)
        and len(value["request_ids"]) == len(set(value["request_ids"]))
        and all(isinstance(rid, str) and rid.startswith("screen-") for rid in value["request_ids"])
        and type(value.get("pinned")) is bool
        and type(value.get("archived")) is bool
    )


def save_session(root: Path, session: dict) -> None:
    if not _valid(session, session.get("session_id", "")):
        raise ValueError("Invalid session metadata")
    folder = _folder(root, session["session_id"])
    atomic_json(folder / "session.json", session)


def create_session(root: Path, title: str = "새 대화", *, origin: str = "new",
                   request_ids: list[str] | None = None, archived: bool = False) -> dict:
    timestamp = now_kst()
    session = {
        "schema_version": SCHEMA_VERSION,
        "session_id": f"session-{uuid4().hex}",
        "title": title.strip()[:80] or "새 대화",
        "auto_title": title.strip() in ("", "새 대화"),
        "created_at": timestamp,
        "updated_at": timestamp,
        "request_ids": list(dict.fromkeys(request_ids or [])),
        "pinned": False,
        "archived": bool(archived),
        "origin": origin,
    }
    if archived:
        session["archived_at"] = timestamp
    save_session(root, session)
    return session


def auto_title(question: str) -> str:
    value = normalize_question(question)
    return value if len(value) <= 34 else value[:33].rstrip() + "…"


def load_sessions(root: Path, records: list[dict] | None = None, *, migrate: bool = True) -> tuple[list[dict], int]:
    base = _base(root)
    sessions, skipped = [], 0
    for path in sorted(base.glob("session-*/session.json")):
        if path.is_symlink() or path.parent.is_symlink():
            skipped += 1
            continue
        value = _read(path)
        if not _valid(value, path.parent.name):
            skipped += 1
            continue
        sessions.append(value)
    if migrate and records is not None:
        sessions.extend(_migrate_unassigned(root, records, sessions))
    # Pinned first; within a group, newest first.
    sessions.sort(key=lambda s: str(s.get("updated_at") or ""), reverse=True)
    sessions.sort(key=lambda s: not s["pinned"])
    return sessions, skipped


def _write_migration_manifest(root: Path, records: list[dict]) -> None:
    target = _base(root) / "migration_v1.json"
    if target.exists():
        return
    rows = []
    for record in records:
        rid = record.get("request_id")
        path = Path(root).resolve() / "runs" / "screen_questions" / str(rid) / "result.json"
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            digest = None
        rows.append({"request_id": rid, "result_sha256": digest, "was_archived": bool(record.get("archived"))})
    atomic_json(target, {"schema_version": SCHEMA_VERSION, "created_at": now_kst(),
                         "note": "기존 질문 파일은 수정하지 않음", "records": rows})


def _migrate_unassigned(root: Path, records: list[dict], sessions: list[dict]) -> list[dict]:
    assigned = {rid for session in sessions for rid in session["request_ids"]}
    orphaned = [record for record in records if record.get("request_id") not in assigned]
    if not orphaned:
        return []
    _write_migration_manifest(root, records)
    created = []
    first_migration = not sessions
    active = [r["request_id"] for r in orphaned if not r.get("archived")]
    archived = [r["request_id"] for r in orphaned if r.get("archived")]
    if active:
        title = "기존 질문 기록" if first_migration else "복구된 질문"
        created.append(create_session(root, title, origin="legacy_migration" if first_migration else "orphan_recovery",
                                      request_ids=active))
    if archived:
        created.append(create_session(root, "이전 보관 기록", origin="legacy_migration",
                                      request_ids=archived, archived=True))
    return created


def get_session(root: Path, session_id: str) -> dict:
    value = _read(_folder(root, session_id) / "session.json")
    if not _valid(value, session_id):
        raise ValueError("Session not found or corrupt")
    return value


def add_record(root: Path, session_id: str, record: dict) -> dict:
    session = get_session(root, session_id)
    rid = record["request_id"]
    if rid not in session["request_ids"]:
        session["request_ids"].append(rid)
    if session.get("auto_title") and len(session["request_ids"]) == 1:
        session["title"] = auto_title(record.get("question", "")) or "새 대화"
    session["updated_at"] = record.get("created_at") or now_kst()
    save_session(root, session)
    return session


def rename_session(root: Path, session_id: str, title: str) -> dict:
    title = normalize_question(title)
    if not title:
        raise ValueError("대화 이름을 입력해 주세요.")
    session = get_session(root, session_id)
    session.update(title=title[:80], auto_title=False, updated_at=now_kst())
    save_session(root, session)
    return session


def set_pinned(root: Path, session_id: str, pinned: bool) -> dict:
    session = get_session(root, session_id)
    session.update(pinned=bool(pinned), updated_at=now_kst())
    save_session(root, session)
    return session


def set_archived(root: Path, session_id: str, archived: bool) -> dict:
    session = get_session(root, session_id)
    session["archived"] = bool(archived)
    session["updated_at"] = now_kst()
    if archived:
        session["archived_at"] = session["updated_at"]
        session["pinned"] = False
    else:
        session.pop("archived_at", None)
    save_session(root, session)
    return session


def records_for(session: dict, records: list[dict]) -> list[dict]:
    by_id = {record["request_id"]: record for record in records}
    return [by_id[rid] for rid in session["request_ids"] if rid in by_id]


def search_sessions(sessions: list[dict], records: list[dict], query: str, view: str) -> list[dict]:
    query = normalize_question(query).casefold()
    questions = {record["request_id"]: record.get("question", "").casefold() for record in records}
    result = []
    for session in sessions:
        if view == "진행 중" and session["archived"]:
            continue
        if view == "보관됨" and not session["archived"]:
            continue
        haystack = " ".join([session["title"].casefold(), *(questions.get(rid, "") for rid in session["request_ids"])])
        if query and query not in haystack:
            continue
        result.append(session)
    return result


def condition_summary(records: list[dict]) -> dict:
    models, embeddings, pipelines = set(), set(), set()
    for record in records:
        usage = ((record.get("body") or {}).get("usage") or {})
        models.add(usage.get("model") or "미확인")
        embeddings.add(usage.get("embedding_model") or "미확인")
        pipelines.add(record.get("pipeline_version") or usage.get("pipeline_version") or "미확인")
    compact = lambda values: next(iter(values)) if len(values) == 1 else ("혼합" if values else "미확인")
    return {"generation_model": compact(models), "embedding_model": compact(embeddings),
            "pipeline_version": compact(pipelines)}
