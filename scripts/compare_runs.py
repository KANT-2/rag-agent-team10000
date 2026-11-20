"""여러 실행 결과(예: A Vector / B Hybrid / C 재정렬, 생성 모델 2개)를 한 표로 비교한다.

예:
    python scripts/compare_runs.py runs/1123_A runs/1123_B runs/1123_C
    python scripts/compare_runs.py runs/1123_C_modelX runs/1123_C_modelY --group public_dev

먼저 각 실행에 score_run.py 를 돌려 metrics.json 을 만들어야 한다.
공정한 비교를 위해 같은 질문 파일(sha256)인지 확인하고, 다르면 경고한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pct(v):
    return "—" if v is None else f"{v * 100:.1f}%"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dirs", nargs="+", type=Path)
    ap.add_argument("--group", default="all", help="all / public_dev / extended (기본 all)")
    args = ap.parse_args()

    rows, qhashes = [], set()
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
        qhashes.add(meta.get("questions_sha256"))
        k = m["k"]
        rows.append([meta["run_id"], meta["pipeline"], meta["config_hash"], pct(s["answer_accuracy"]),
                     pct(s["evidence_accuracy"]), pct(s[f"hit_at_{k}"]), str(s["latency"]["p95_ms"]),
                     str(s["usage"]["avg_total_tokens"]), str(s["usage"]["cost_per_question"]),
                     pct(s["success_rate"]), str(s["n_questions"])])

    head = ["run_id", "pipeline", "설정", "AnswerAcc", "EvidenceAcc", f"Hit@{k}", "P95 ms", "평균 토큰", "문항당 비용", "성공률", "문항"]
    print("| " + " | ".join(head) + " |")
    print("| " + " | ".join("---" for _ in head) + " |")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    if len(qhashes) > 1:
        print("\n경고: 실행마다 질문 파일이 다릅니다 (sha256 불일치). 같은 질문으로 비교해야 공정합니다.")
    print("\n'—' = 값 없음 또는 사람 채점 대기")
    return 0


if __name__ == "__main__":
    sys.exit(main())
