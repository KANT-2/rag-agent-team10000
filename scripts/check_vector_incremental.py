"""생성·BM25·RRF·재정렬 없이, 같은 질문 벡터로 4종/6종 의미 검색을 비교한다."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

import numpy as np
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.incremental_index import atomic_json, build_shard, cache_path, file_hash  # noqa: E402
from brag.metrics import gold_pages  # noqa: E402
from brag.models import detect_models, documents_for  # noqa: E402
from brag.openai_models import OpenAIEmbedder  # noqa: E402
from brag.query_embedding_cache import QueryEmbeddingCache  # noqa: E402
from brag.retrieval import VectorRetriever  # noqa: E402
from brag.tracing import Trace  # noqa: E402


def page_set(hits: list[dict], by_id: dict) -> set[tuple[str, int]]:
    return {(by_id[h["chunk_id"]]["document_id"], page)
            for h in hits for page in range(by_id[h["chunk_id"]]["page_pdf"],
                                             by_id[h["chunk_id"]].get("page_pdf_end", by_id[h["chunk_id"]]["page_pdf"]) + 1)}


def metrics(question: dict, hits: list[dict], by_id: dict, k: int) -> dict:
    gold = gold_pages(question)
    first = next((i for i in range(1, min(k, len(hits)) + 1)
                  if page_set(hits[i - 1:i], by_id) & gold), None)
    found = page_set(hits, by_id)
    return {"has_gold": bool(gold), "hit_at_k": first is not None, "reciprocal_rank_at_k": 1 / first if first else 0,
            "labeled_page_recall": len(found & gold) / len(gold) if gold else None,
            "all_labeled_documents_in_candidates": {d for d, _ in gold} <= {d for d, _ in found} if gold else None}


def run(config: dict, config_path: Path, trace: Trace) -> dict:
    embedding = config["embedding"]
    cache_dir = ROOT / config["cache_dir"]
    # 모든 색인이 유효한지 먼저 확인한다. 없으면 질의 임베딩 API도 호출하지 않는다.
    shards = [build_shard(ROOT / s["chunks"], cache_dir, embedding, check_only=True) for s in config["shards"]]
    if any(s["status"] != "reused" for s in shards):
        return {"status": "blocked_missing_index", "shards": shards, "questions_executed": 0}
    from brag import official_pipeline as op
    from brag.brochures import brochures_for

    op.CONFIG["retrieval"]["include_companion_documents"] = True
    op.CONFIG["retrieval"]["include_brochure_documents"] = True
    parts = []
    def forbidden(_):
        raise RuntimeError("질의 비교 전에 저장본을 새로 생성하면 안 됩니다.")
    for name, loader in (("manuals", op._main_chunks), ("guides", op._companion_chunks), ("brochures", op._brochure_chunks)):
        spec = next(s for s in config["shards"] if s["name"] == name)
        source = ROOT / spec["chunks"]
        parts.append(VectorRetriever(loader(), forbidden, cache_path(cache_dir, embedding["model"], file_hash(source))))
    base = VectorRetriever.merged(parts[:2])
    expanded = VectorRetriever.merged(parts)
    by_id = {c["chunk_id"]: c for c in expanded.chunks}
    questions, question_meta = [], []
    for spec in config["regression"]["questions"]:
        path = ROOT / spec["path"]
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        questions.extend((q, spec["group"]) for q in records)
        question_meta.append({"path": spec["path"], "sha256": file_hash(path), "count": len(records), "group": spec["group"]})
    if len({q["question_id"] for q, _ in questions}) != len(questions):
        raise ValueError("개발 질문 ID가 중복됩니다.")
    provider = OpenAIEmbedder(embedding["model"], batch_size=embedding["batch_size"], timeout_s=embedding["timeout_s"])
    query_cache = QueryEmbeddingCache(ROOT / config["regression"]["query_cache"], embedding["model"],
                                      embedding["dimensions"], embedding["normalization"])
    vectors = query_cache.encode([q["question"] for q, _ in questions], provider, trace=trace,
                                  timeout=embedding["timeout_s"])
    rows = []
    k = config["regression"]["hit_k"]
    candidates = config["regression"]["candidates_k"]
    for (q, group), vector in zip(questions, vectors):
        detected = detect_models(q["question"])
        documents = documents_for(detected["targets"])
        base_documents = op.search_document_filter(documents, True)
        extra_documents = brochures_for(detected["targets"], q["question"])
        all_documents = list(dict.fromkeys(base_documents + extra_documents)) if base_documents else []
        allowed = set(detected["targets"])
        drop = {c["chunk_id"] for c in parts[2].chunks if allowed and allowed.isdisjoint(c.get("applicable_models") or ())}
        # 모델이 없는 질문도 브로슈어를 지정하지 않으면 기존 4종 범위에서 찾는다.
        if not extra_documents:
            all_documents = base_documents or sorted({c["document_id"] for c in base.chunks})
        started = time.perf_counter()
        before = base._rank(vector, candidates, base_documents)
        base_ms = (time.perf_counter() - started) * 1000
        started = time.perf_counter()
        after = [h for h in expanded._rank(vector, candidates + len(drop), all_documents) if h["chunk_id"] not in drop][:candidates]
        for rank, h in enumerate(after, 1):
            h["rank"] = rank
        expanded_ms = (time.perf_counter() - started) * 1000
        before_m, after_m = metrics(q, before, by_id, k), metrics(q, after, by_id, k)
        rows.append({"question_id": q["question_id"], "group": group,
                     "before": before_m | {"ranking": before, "search_ms": base_ms},
                     "after": after_m | {"ranking": after, "search_ms": expanded_ms}})
    groups = {}
    for group in sorted({r["group"] for r in rows}):
        selected = [r for r in rows if r["group"] == group and r["before"]["has_gold"]]
        groups[group] = {"answerable_labeled_count": len(selected)}
        for side in ("before", "after"):
            groups[group][side] = {
                "hit_at_k_count": sum(r[side]["hit_at_k"] for r in selected),
                "mrr_at_k": float(np.mean([r[side]["reciprocal_rank_at_k"] for r in selected])) if selected else None,
                "all_labeled_documents_count": sum(r[side]["all_labeled_documents_in_candidates"] for r in selected),
                "p95_search_ms": float(np.percentile([r[side]["search_ms"] for r in rows if r["group"] == group], 95))}
    return {"status": "complete", "questions_executed": len(rows), "question_files": question_meta,
            "shards": shards, "groups": groups, "per_question": rows,
            "existing_hit_regressions": [r["question_id"] for r in rows if r["group"] == "existing"
                                         and r["before"]["hit_at_k"] and not r["after"]["hit_at_k"]],
            "notes": ["벡터 검색 단독·원 질문만 사용. 생성/BM25/RRF/재정렬 미호출.",
                      "정답 쪽 대체 관계·6종에 따른 근거 없음 라벨은 별도 검토 필요. 정확도 점수가 아님.",
                      "검색 시간은 준비된 메모리 검색만 포함. 질의 임베딩 호출 시간은 포함하지 않음."]}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/incremental_index.yaml")
    args = parser.parse_args()
    path = ROOT / args.config
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8")
    trace = Trace()
    started = time.perf_counter()
    report = {"format": "incremental-vector-check-v1", "config_sha256": file_hash(path),
              "retrieval_settings": config["regression"],
              "started_at": datetime.now(timezone.utc).isoformat(),
              "config_hashes": {str(p.relative_to(ROOT)): file_hash(p) for p in sorted((ROOT / "configs").glob("*.yaml"))}}
    try:
        report.update(run(config, path, trace))
    except Exception as exc:
        report.update(status="error", error_type=type(exc).__name__,
                      cause_type=type(exc.__cause__).__name__ if exc.__cause__ else None,
                      questions_executed=None)
    report["embedding_calls"] = trace.embedding_calls
    report["elapsed_s"] = round(time.perf_counter() - started, 3)
    output = ROOT / config["regression"]["report"]
    attempt = output.with_name(output.stem + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".json")
    atomic_json(attempt, report)
    atomic_json(output, report)
    print(json.dumps({"status": report["status"], "questions_executed": report["questions_executed"],
                      "groups": report.get("groups"), "report": str(attempt.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
