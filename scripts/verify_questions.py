"""내부 평가 질문의 정답 근거를 PDF 원문과 대조한다 (질문을 고치거나 추가한 뒤 실행).

    python scripts/verify_questions.py
    python scripts/verify_questions.py --questions eval/extended_questions.jsonl --checks eval/extended_questions.checks.json

확인하는 것
1. 정답 쪽(gold_evidence)의 쪽 번호가 PDF 범위 안이고, 적어 둔 인쇄 쪽 번호(page_label)가 실제와 같은지
2. checks 파일의 핵심 사실 문자열(terms)이 정답 쪽 원문에 모두 있는지 (공백 무시)
3. not_on: "안 된다" 질문에서 그 쪽에 해당 모델명이 없어야 하는 경우
4. absent: 근거 없음 질문의 관련 단어가 두 PDF 어디에도 없는지 (목차 이전 쪽 제외)
5. 질문 문장에서 인식한 모델(brag.models)이 target_models 와 같은지
종료 코드: 0 = 모두 통과, 1 = 하나라도 실패
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.models import detect_models  # noqa: E402


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", type=Path, default=ROOT / "eval" / "extended_questions.jsonl")
    ap.add_argument("--checks", type=Path, default=ROOT / "eval" / "extended_questions.checks.json")
    args = ap.parse_args()

    qs = [json.loads(l) for l in args.questions.read_text(encoding="utf-8").splitlines() if l.strip()]
    checks = json.loads(args.checks.read_text(encoding="utf-8"))
    pages = {}
    for d in ("inkjet_ko", "laser_ko"):
        pdf_path = ROOT / "data" / "raw" / f"{d}.pdf"
        if not pdf_path.exists():
            print(f"{pdf_path} 없음 → 먼저 python scripts/fetch_sources.py")
            return 1
        pdf = pymupdf.open(pdf_path)
        pages[d] = [(norm(p.get_text()), p.get_label()) for p in pdf]

    ok = bad = 0
    for q in qs:
        qid, c, errs = q["question_id"], checks.get(q["question_id"]), []
        if c is None:
            errs.append("checks 파일에 항목 없음")
            c = {}
        for g in q["gold_evidence"]:
            d, p = g["document_id"], g["page_pdf"]
            if not 1 <= p <= len(pages[d]):
                errs.append(f"쪽 범위 밖 {d} p{p}")
                continue
            if g.get("page_label") and g["page_label"] != pages[d][p - 1][1]:
                errs.append(f"인쇄 쪽 번호 불일치 {d} p{p}: {g['page_label']} != {pages[d][p - 1][1]}")
        text = "".join(pages[g["document_id"]][g["page_pdf"] - 1][0] for g in q["gold_evidence"]
                       if 1 <= g["page_pdf"] <= len(pages[g["document_id"]]))
        errs += [f"원문에 없음: {t}" for t in c.get("terms", []) if norm(t) not in text]
        errs += [f"{m}이(가) {d} p{p}에 있음(없어야 함)" for d, p, m in c.get("not_on", []) if m in pages[d][p - 1][0]]
        for t in c.get("absent", []):
            hits = [f"{d}:p{i + 1}" for d in pages for i, (tx, _) in enumerate(pages[d]) if i >= 7 and norm(t) in tx]
            if hits:
                errs.append(f"근거 없음 질문인데 '{t}'가 {hits[:5]}에 있음")
        found = detect_models(q["question"])["targets"]
        if found != q["target_models"]:
            errs.append(f"모델 인식 {found} != target_models {q['target_models']}")
        if errs:
            bad += 1
            print(f"[실패] {qid}: " + " | ".join(errs))
        else:
            ok += 1
    print(f"통과 {ok} / 실패 {bad} / 전체 {len(qs)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
