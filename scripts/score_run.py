"""runs/<run_id>/ 의 원본 로그로 지표를 계산한다.

예:
    python scripts/score_run.py runs/1123_B_rrf60

만드는 파일
- runs/<run_id>/grading_sheet.csv   사람이 채점할 표 (답변 문장 포함 → Git 제외 폴더). 이미 있으면 덮어쓰지 않는다.
- runs/<run_id>/metrics.json        전체 지표
- reports/<run_id>.md               원문·답변 문장 없는 요약 보고서 (커밋 가능)
- reports/<run_id>.metrics.json     같은 지표의 JSON (커밋 가능)

사람 채점 방법: grading_sheet.csv 를 엑셀로 열어 answer_score·evidence_score 칸에 0~1 (보통 0, 0.5, 1)을 적고
UTF-8 CSV로 저장한 뒤 이 명령을 다시 실행한다. auto_answer_score 가 있는 줄은 자동 채점이라 비워 둬도 된다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag import metrics as M  # noqa: E402
from brag.runner import load_questions  # noqa: E402




def validate_ids(rows, label, expected=None, require_all=False):
    ids = [row["question_id"] for row in rows]

    if len(ids) != len(set(ids)):
        raise ValueError(f"{label}: duplicate question IDs")

    if expected is not None:
        unexpected = set(ids) - set(expected)
        if unexpected:
            raise ValueError(f"{label}: unexpected IDs {sorted(unexpected)}")

        missing = set(expected) - set(ids)
        if require_all and missing:
            raise ValueError(f"{label}: missing IDs {sorted(missing)}")


def validate_question_hash(path, meta):
    expected = meta.get("questions_sha256")
    if not expected:
        raise ValueError("Missing original questions SHA256")

    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("Question file SHA256 mismatch")



def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--questions", type=Path, help="질문 파일 (기본: run_meta.json 에 기록된 파일)")
    ap.add_argument("--regrade-sheet", action="store_true", help="grading_sheet.csv 를 새로 만듦 (기존 채점 내용 삭제됨)")
    ap.add_argument("--no-report", action="store_true", help="reports/ 에 보고서를 쓰지 않음")
    args = ap.parse_args()

    run_dir = args.run_dir if args.run_dir.is_absolute() else ROOT / args.run_dir
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    qpath = args.questions or ROOT / meta["questions_path"]
    try:
        validate_question_hash(qpath, meta)

        questions, _ = load_questions(qpath, include_unverified=True)
        answers = M.read_jsonl(run_dir / "answers.jsonl")
        retrievals = M.read_jsonl(run_dir / "retrieval.jsonl")

        expected = meta["question_ids"]
        validate_ids(
            [{"question_id": qid} for qid in expected],
            "run metadata",
        )
        validate_ids(questions, "question file")
        validate_ids(answers, "answer log", expected)
        validate_ids(retrievals, "retrieval log", expected)

    except (ValueError, OSError, KeyError) as exc:
        print(f"Integrity validation failed: {exc}")
        return 1
    # 채점 대상 = 실행기가 실행하려던 질문(run_meta.question_ids). 실행 중 멈춰 기록이 없는 질문은 'missing'으로 0점.
    by_id = {q["question_id"]: q for q in questions}
    missing_q = [i for i in meta["question_ids"] if i not in by_id]
    if missing_q:
        print(f"오류: 질문 파일에 없는 question_id {missing_q} — 실행 후 질문 파일이 바뀌었습니다.")
        return 1
    questions = [by_id[i] for i in meta["question_ids"]]

    m2d = M.model_to_doc(ROOT / "configs" / "sources.yaml")
    sheet = run_dir / "grading_sheet.csv"
    if args.regrade_sheet or not sheet.exists():
        M.write_grading_sheet(sheet, questions, {a["question_id"]: a for a in answers}, m2d)
        print(f"채점표 생성: {sheet.relative_to(ROOT)}")
    try:
        with sheet.open(encoding="utf-8-sig", newline="") as f:
            validate_ids(
                list(csv.DictReader(f)),
                "grading sheet",
                expected,
                require_all=True,
            )
    except (ValueError, OSError, KeyError) as exc:
        print(f"Integrity validation failed: {exc}")
        return 1

    grades = M.load_grades(sheet)

    eval_cfg = meta.get("eval_config", {})
    k = eval_cfg.get("hit_k", 5)
    res = M.compute(questions, answers, retrievals, grades, m2d, k=k, timeout_s=eval_cfg.get("timeout_s", 60))
    (run_dir / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    s = res["groups"]["all"]
    pct = lambda v: "채점 대기" if v is None else f"{v * 100:.1f}%"  # noqa: E731
    print(f"[{meta['run_id']}] 문항 {s['n_questions']} / 상태 {s['status_counts']}")
    print(f"  Answer Accuracy   {pct(s['answer_accuracy'])} (채점 대기 {s['answer_accuracy_pending']})")
    print(f"  Evidence Accuracy {pct(s['evidence_accuracy'])} (채점 대기 {s['evidence_accuracy_pending']})")
    hit = s[f"hit_at_{k}"]
    print(f"  Hit@{k}             {'해당 없음(정답 근거 쪽이 있는 정답형 질문 없음)' if hit is None else pct(hit)} "
          f"(분모 {s[f'hit_at_{k}_denominator']})")
    print(f"  P95 지연          {s['latency']['p95_ms']} ms (완료 n={s['latency']['n_completed']})")
    print(f"  성공률 {pct(s['success_rate'])} / 시간 초과율 {pct(s['timeout_rate'])} / 재시도 {s['retries']}")

    if not args.no_report:
        rep_dir = ROOT / "reports"
        rep_dir.mkdir(exist_ok=True)
        (rep_dir / f"{meta['run_id']}.md").write_text(M.format_report(res, meta), encoding="utf-8")
        (rep_dir / f"{meta['run_id']}.metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"보고서: reports/{meta['run_id']}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
