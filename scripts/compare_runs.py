"""여러 실행 결과(예: A Vector / B Hybrid / C 재정렬, 생성 모델 2개)를 한 표로 비교한다.

예:
    python scripts/compare_runs.py runs/1123_A runs/1123_B runs/1123_C
    python scripts/compare_runs.py runs/1123_C_modelX runs/1123_C_modelY --group public_dev

먼저 각 실행에 score_run.py 를 돌려 metrics.json 을 만들어야 한다.
공정한 비교를 위해 다음을 확인하고, 다르면 경고한다.
- 같은 질문 파일인지 (sha256)
- 실제로 실행한 문항이 같은지 (run_meta.json 의 question_ids). 같은 파일이라도 --limit 등으로
  일부만 돌렸으면 문항이 달라서 점수를 나란히 비교하면 안 된다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pct(v):
    return "—" if v is None else f"{v * 100:.1f}%"


def composite(answer_accuracy: float | None, evidence_accuracy: float | None) -> str:
    if answer_accuracy is None or evidence_accuracy is None:
        return "—"
    return f"{100 * (0.70 * answer_accuracy + 0.30 * evidence_accuracy):.2f}"


def question_warnings(metas: list[dict]) -> list[str]:
    """실행 기록(run_meta)들이 같은 질문으로 돌았는지 확인해 경고 문장 목록을 돌려준다. 문제없으면 []."""
    out = []
    if len({m.get("questions_sha256") for m in metas}) > 1:
        out.append("실행마다 질문 파일이 다릅니다 (sha256 불일치). 같은 질문으로 비교해야 공정합니다.")
    no_ids = [m.get("run_id", "?") for m in metas if not m.get("question_ids")]
    if no_ids:
        out.append(f"문항 목록(question_ids)이 기록되지 않은 실행이 있어 문항 대조를 못 했습니다: {', '.join(no_ids)}")
    with_ids = [m for m in metas if m.get("question_ids")]
    if len(with_ids) < 2:
        return out
    base = with_ids[0]
    base_ids = list(base["question_ids"])
    for m in with_ids[1:]:
        ids = list(m["question_ids"])
        if ids == base_ids:
            continue
        ids_set, base_set = set(ids), set(base_ids)
        only_base = [q for q in base_ids if q not in ids_set]
        only_this = [q for q in ids if q not in base_set]
        if only_base or only_this:
            msg = (f"{m.get('run_id')} 는 {base.get('run_id')} 와 실행한 문항이 다릅니다 "
                   f"({len(ids)}개 vs {len(base_ids)}개).")
            if only_base:
                msg += f" {base.get('run_id')}에만 있음: {', '.join(only_base[:5])}{' …' if len(only_base) > 5 else ''}."
            if only_this:
                msg += f" {m.get('run_id')}에만 있음: {', '.join(only_this[:5])}{' …' if len(only_this) > 5 else ''}."
            out.append(msg + " 점수를 나란히 비교하면 안 됩니다.")
        else:
            out.append(f"{m.get('run_id')} 는 {base.get('run_id')} 와 문항은 같지만 실행 순서가 다릅니다.")
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dirs", nargs="+", type=Path)
    ap.add_argument("--group", default="all", help="all / public_dev / extended (기본 all)")
    args = ap.parse_args()

    rows, metas = [], []
    for d in args.run_dirs:
        d = d if d.is_absolute() else ROOT / d
        meta = json.loads((d / "run_meta.json").read_text(encoding="utf-8"))
        mpath = d / "metrics.json"
        if not mpath.exists():
            print(f"{d.name}: metrics.json 없음 → 먼저 python scripts/score_run.py {d.relative_to(ROOT)}")
            return 1
        m = json.loads(mpath.read_text(encoding="utf-8"))
        s = m["groups"].get(args.group)
        if s is None:
            print(f"{d.name}: 그룹 '{args.group}' 없음 (있는 그룹: {list(m['groups'])})")
            return 1
        metas.append(meta)
        k = m["k"]
        answer, evidence = s["answer_accuracy"], s["evidence_accuracy"]
        rows.append([meta["run_id"], meta["pipeline"], meta["config_hash"], composite(answer, evidence),
                     pct(answer), pct(evidence), pct(s[f"hit_at_{k}"]), pct(s.get("abstention_accuracy")),
                     pct(s.get("no_evidence_answer_rate")),
                     str(s["latency"]["p95_ms"]),
                     str(s["usage"]["avg_total_tokens"]), str(s["usage"]["cost_per_question"]),
                     pct(s["success_rate"]), str(s["n_questions"])])

    head = ["run_id", "pipeline", "설정", "Composite", "AnswerAcc", "EvidenceAcc", f"Hit@{k}", "Abstention", "근거 없음 오응답",
            "P95 ms", "평균 토큰", "문항당 비용", "성공률", "문항"]
    print("| " + " | ".join(head) + " |")
    print("| " + " | ".join("---" for _ in head) + " |")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    for w in question_warnings(metas):
        print(f"\n경고: {w}")
    print("\n'—' = 값 없음 또는 사람 채점 대기")
    return 0


if __name__ == "__main__":
    sys.exit(main())
