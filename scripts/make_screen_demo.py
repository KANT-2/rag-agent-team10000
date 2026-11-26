"""정적 데모 화면용 예시 데이터를 만든다 (web/demo/examples.js).

로컬 평가 기록(runs/<run_id>/answers.jsonl)에서 고른 문항의 질문·답변·인용 쪽·토큰만 뽑는다.
설명서 원문, 청크, 평가 정답은 넣지 않는다. 결과 파일에는 모델이 만든 짧은 답변만 들어간다.

    python scripts/make_screen_demo.py runs/<run_id> --out web/demo/examples.js
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTION_FILES = ["eval/dev_questions.jsonl", "eval/extended_questions.jsonl"]
PICK = [  # (문항 ID, 화면에 쓸 분류)
    ("ext-spec-006", "정답형 · 사양 조회"),
    ("ext-model_diff-006", "미지원 기능 질문"),
    ("ext-mswap-001", "미지원 기능 질문"),
    ("ext-complex-001", "두 기종 비교"),
    ("ext-howto-005", "절차 질문"),
    ("ext-no_evidence-001", "근거 없는 질문"),
]
DOC_NAME = {"MAN-INKJET-CVT830": "잉크젯 사용자 설명서", "MAN-LASER-CVL2508": "흑백 레이저 사용자 설명서"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir")
    parser.add_argument("--out", default="web/demo/examples.js")
    args = parser.parse_args()

    questions = {}
    for name in QUESTION_FILES:
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                questions[row["question_id"]] = row["question"]
    answers = {}
    for line in (Path(args.run_dir) / "answers.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            answers[row["question_id"]] = row

    examples = []
    for question_id, kind in PICK:
        row = answers[question_id]
        pages = list(dict.fromkeys((c["document_id"], c.get("pdf_page")) for c in row.get("citations") or []))
        examples.append({
            "kind": kind,
            "question": questions[question_id],
            "abstained": row["status"] == "no_evidence",
            "answer": row["answer"],
            "evidence": [{"document": DOC_NAME.get(doc, doc), "page": page} for doc, page in pages[:5]],
            "latency_ms": round(row["latency_ms_total"]),
            "input_tokens": row["tokens"]["input"],
            "output_tokens": row["tokens"]["output"],
        })
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("window.DEMO_EXAMPLES = " + json.dumps(examples, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")
    print(f"저장: {out} ({len(examples)}개)")


if __name__ == "__main__":
    main()
