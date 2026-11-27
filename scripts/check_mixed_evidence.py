"""저장 벡터만 사용해 두 근거 보완의 끔/켬을 비교한다. 실제 생성·임베딩 호출은 금지한다."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from brag import official_pipeline as op
from brag.incremental_index import atomic_json, file_hash
from brag.openai_models import OpenAIEmbedder, OpenAIResponseGenerator


def validate_sent(result: dict, trace) -> tuple[list[dict], int]:
    """생성 직전 기록과 반환 근거·인용 출처의 일치를 검사한다."""
    sent = result.get("sent_contexts", {})
    expected = [op._sent_context_ids(number, context) for number, context in sent.items()]
    if trace.retrieval is None or trace.retrieval.get("generation_context_chunk_ids", [])[-1:] != [expected]:
        raise AssertionError("실제 전달 ID와 생성 직전 추적 기록 불일치")
    for number, context in sent.items():
        cited = set(context.get("citation_chunk_ids") or [context["chunk_id"]])
        if not set(op._sent_context_ids(number, context)["chunk_ids"]) <= cited:
            raise AssertionError("전달 근거의 인용 출처 누락")
    return list(sent.values()), sum(len(c.get("text", "")) for c in sent.values())


def summarize(baseline: dict, candidate: dict) -> dict:
    def side(report):
        return {r["question_id"]: r for r in report["per_question"]
                if r["stage"] == "official_context" and r["side"] == "after"}
    before, after = side(baseline), side(candidate)
    if not before or before.keys() != after.keys():
        raise ValueError("비교 문항 누락")
    result = {
        "questions": len(before),
        "changed_questions": [qid for qid in before
                              if before[qid]["sent_sha256"] != after[qid]["sent_sha256"]],
        "hit_regressions": [qid for qid in before if before[qid]["hit_at_k"] is True
                            and after[qid]["hit_at_k"] is not True],
        "required_group_regressions": [qid for qid in before
                                       if before[qid]["context_evidence"]["all_required_evidence_at_k"] is True
                                       and after[qid]["context_evidence"]["all_required_evidence_at_k"] is not True],
    }
    for group in ("existing", "brochure", "additional30", "mixed8", "all"):
        result[group] = {}
        for name, source in (("baseline", before), ("candidate", after)):
            rows = [r for r in source.values() if group == "all" or r["group"] == group
                    or group == "mixed8" and r["group"] == "additional30" and r["type"] == "mixed"]
            result[group][name] = {
                "questions": len(rows), "hit_labeled": sum(r["hit_at_k"] is not None for r in rows),
                "hit": sum(r["hit_at_k"] is True for r in rows),
                "required_labeled": sum(r["context_evidence"]["all_required_evidence_at_k"] is not None for r in rows),
                "all_required": (sum(r["context_evidence"]["all_required_evidence_at_k"] is True for r in rows)
                                 if any(r["context_evidence"]["all_required_evidence_at_k"] is not None for r in rows) else None),
                "sent_chars": sum(r["sent_chars"] for r in rows),
            }
    return result


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/mixed_evidence.yaml")
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("retrieval_validation", ROOT / "scripts/validate_retrieval.py")
    validation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validation)
    config = validation.read_yaml(args.config)
    keys = {"context_brochure_min_hits", "context_same_page_procedure_chars"}
    if set(config["retrieval"]) != keys:
        raise ValueError("두 근거 보완 설정만 비교할 수 있습니다")
    op._validate_retrieval_config({**op.CONFIG["retrieval"], **config["retrieval"]})
    validation_config = validation.read_yaml(config["validation_config"])
    path = ROOT / config["output_dir"] / ("comparison_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".json")
    original = op._generate_grounded
    reports = {}
    raw = {}
    report = {"status": "running", "started_at": datetime.now(timezone.utc).isoformat(),
              "config_sha256": file_hash(ROOT / args.config), "effective_configs": {},
              "code_hashes": {p: file_hash(ROOT / p) for p in (
                  "src/brag/context_evidence.py", "src/brag/official_pipeline.py", "src/brag/context_builder.py",
                  "scripts/check_mixed_evidence.py", "scripts/validate_retrieval.py")},
              "reports": reports, "sent_contexts": raw}
    def forbidden(*args, **kwargs):
        raise AssertionError("이 검증은 외부 API를 호출할 수 없습니다")
    try:
        for name, settings in (("baseline", {key: 0 for key in keys}), ("candidate", config["retrieval"])):
            captured = {}
            def record(question, contexts, models, trace):
                result = original(question, contexts, models, trace)
                sent, chars = validate_sent(result, trace)
                fingerprint = hashlib.sha256(question.encode("utf-8")).hexdigest()
                captured[fingerprint, op._use_brochures()] = (sent, chars)
                return result
            with ExitStack() as stack, patch.dict(op.CONFIG["retrieval"], settings), \
                    patch.object(op, "_generate_grounded", side_effect=record), \
                    patch.object(OpenAIEmbedder, "__init__", side_effect=forbidden), \
                    patch.object(OpenAIEmbedder, "__call__", side_effect=forbidden), \
                    patch.object(OpenAIResponseGenerator, "generate", side_effect=forbidden):
                if hasattr(op, "_vector_brochures"):
                    # tail 경로도 동일한 저장 벡터를 문서 필터로 검색한다. 새 공급자는 만들지 않는다.
                    stack.enter_context(patch.object(op, "_vector_brochures", side_effect=lambda: op._vector_all()))
                report["effective_configs"][name] = json.loads(json.dumps(op.CONFIG))
                result = validation.compare(validation_config, False)
            if result.get("status") != "complete":
                raise RuntimeError("캐시가 부족하거나 전체 비교 미완료")
            questions = {q["question_id"]: q for source in result["question_files"]
                         for q in map(json.loads, (ROOT / source["path"]).read_text(encoding="utf-8").splitlines())}
            raw[name] = {}
            for row in result["per_question"]:
                if row["stage"] != "official_context":
                    continue
                fingerprint = hashlib.sha256(questions[row["question_id"]]["question"].encode("utf-8")).hexdigest()
                sent, row["sent_chars"] = captured[fingerprint, row["side"] == "after"]
                encoded = json.dumps(sent, ensure_ascii=False, sort_keys=True).encode("utf-8")
                row["sent_sha256"] = hashlib.sha256(encoded).hexdigest()
                raw[name][row["question_id"] + ":" + row["side"]] = sent
            reports[name] = result
            atomic_json(path, report)
        report["summary"] = summarize(reports["baseline"], reports["candidate"])
        report["status"] = "complete"
        report["api_calls"] = {"embedding": 0, "generation": 0}
    except Exception as exc:
        report["status"] = "error"
        report["error_type"] = type(exc).__name__
        raise
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(path, report)
        print(json.dumps({"path": str(path.relative_to(ROOT)), "status": report["status"],
                          "summary": report.get("summary")}, ensure_ascii=False))
    return int(bool(report["summary"]["hit_regressions"] or report["summary"]["required_group_regressions"]))


if __name__ == "__main__":
    raise SystemExit(main())
