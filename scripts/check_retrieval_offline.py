"""API 키 없이 공식 경로(brag.official_pipeline)의 검색·근거 단계를 점검한다.

벡터 채널은 빈 결과로 바꾸고(= 공식 하이브리드의 BM25 쪽), 생성기는 받은 근거만 기록하는 가짜로 바꾼다.
그래서 답변·근거 정확도, 거부, 지연은 재지 못한다. 그건 키가 있는 PC에서
`python scripts/run_eval.py --questions eval/dev_questions.jsonl --pipeline brag.official_pipeline:answer` 로 잰다.
2026-11-23 실측: 이 점검의 문항별 Hit@5 적중 여부는 팀이 키로 잰 공식 하이브리드(main 53a04c8)와
DEV+extended 53문항 중 50문항이 같았다.

지표(정답 근거가 있는 문항만, 쪽 단위)
- Hit@1, Hit@5: retrieved_chunk_ids 순서(최종 순위)에서 정답 쪽이 처음 나온 순위. 공식 Hit@5와 같은 기준(청크 시작 쪽).
- 근거에 정답 쪽: 생성 모델에 실제로 넘긴 근거(쪽 묶음이면 묶인 청크 전부)에 정답 쪽이 하나라도 있는가.
- 근거에 정답 용어: eval/*.checks.json 의 terms 가 넘긴 근거 글에 모두 있는가(공백 무시).
- 프롬프트 글자 수: 시스템 + 사용자 메시지 글자 수(토큰 아님).

예 (저장소 루트):
    python scripts/check_retrieval_offline.py
    python scripts/check_retrieval_offline.py --formal      # 질문 끝을 공식 공개 질문 말투(~입니까?)로 바꿔서
    # 설정 A/B (PowerShell): $env:BRAG_OFFICIAL_RETRIEVAL='{"context_mode":"chunk","context_k":4}'
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.generate import build_prompt  # noqa: E402
from brag.metrics import chunk_page, gold_pages  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.openai_models import OFFICIAL_SYSTEM_PROMPT  # noqa: E402
from brag.tracing import Trace  # noqa: E402

SETS = {"dev": "dev_questions", "extended": "extended_questions", "heldout": "heldout_questions"}
# 공개 DEV 질문은 모두 '~입니까?' 꼴이다. 직접 만든 확장 질문의 '~나요?' 꼴을 그 말투로 바꿔 말투 민감도를 본다.
FORMAL = [(r"있나요\?", "있습니까?"), (r"없나요\?", "없습니까?"), (r"되나요\?", "됩니까?"), (r"하나요\?", "합니까?"),
          (r"인가요\?", "입니까?"), (r"알려 주세요\.?", "알려 주십시오."), (r"할까요\?", "합니까?"), (r"나요\?", "습니까?")]


class NoVector:
    def search_many(self, queries, k=50, doc_ids=None, timeout=None):
        return [[] for _ in queries]

    def search(self, query, models=None, k=50, doc_ids=None):  # 이전 커밋(질의별 호출)과 비교할 때
        return []


class RecordingGenerator:
    contexts: list[dict] = []

    def generate(self, question, contexts, detected_models, trace):
        self.contexts = contexts
        return {"status": "no_evidence", "answer": "", "used_evidence": [], "served_model": "offline"}


def squash(text: str) -> str:
    return re.sub(r"[\s|]+", "", text or "")


def check(q: dict, checks: dict, by_id: dict) -> dict:
    gen = RecordingGenerator()
    trace = Trace()
    with mock.patch.object(op, "_vector", return_value=NoVector()), \
            mock.patch.object(op, "_generator", return_value=gen):
        op.answer({"question": q["question"], "question_id": q["question_id"]}, trace)
    user = build_prompt(q["question"], gen.contexts, detect_models(q["question"])["targets"])
    row = {"qid": q["question_id"], "chars": len(OFFICIAL_SYSTEM_PROMPT) + len(user)}
    gold = gold_pages(q)
    if q.get("type") == "no_evidence" or not gold:
        return row | {"answerable": False}
    ranked = [item["chunk_id"] for item in (trace.retrieval or {}).get("final_ranking", [])]
    rank = next((i for i, cid in enumerate(ranked, 1) if chunk_page(cid) in gold), None)
    sent = set()
    for c in gen.contexts:
        for cid in c.get("context_chunk_ids") or [c["chunk_id"]]:
            m = by_id[cid]
            sent |= {(m["document_id"], p) for p in range(int(m["page_pdf"]), int(m.get("page_pdf_end") or m["page_pdf"]) + 1)}
    text = squash("\n".join(c["text"] for c in gen.contexts))
    terms = checks.get(q["question_id"], {}).get("terms") or []
    return row | {"answerable": True, "rank": rank, "ctx_gold": bool(sent & gold),
                  "terms": all(squash(t) in text for t in terms) if terms else None}


def summary(name: str, rows: list[dict]) -> str:
    ans = [r for r in rows if r["answerable"]]
    hit = lambda k: sum(1 for r in ans if r["rank"] and r["rank"] <= k)  # noqa: E731
    tv = [r["terms"] for r in ans if r["terms"] is not None]
    chars = statistics.mean(r["chars"] for r in rows) if rows else 0
    return (f"| {name} | {len(ans)} | {hit(1)} | {hit(5)} | {sum(r['ctx_gold'] for r in ans)} | "
            f"{sum(tv)}/{len(tv)} | {chars:,.0f} |")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--formal", action="store_true", help="질문 끝 '~나요?'를 '~습니까?' 꼴로 바꿔서 점검")
    args = ap.parse_args()
    _, by_id = op._chunks()
    override = getattr(op, "RETRIEVAL_OVERRIDE", None)
    print(f"설정 덮어쓰기: {override or '없음'} / 말투 변환: {'예' if args.formal else '아니오'}\n")
    print("| 세트 | 정답형 | Hit@1 | Hit@5 | 근거에 정답 쪽 | 근거에 정답 용어 | 프롬프트 글자(평균) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    every, misses = [], []
    for name, stem in SETS.items():
        checks_path = ROOT / "eval" / f"{stem}.checks.json"
        checks = json.loads(checks_path.read_text(encoding="utf-8")) if checks_path.exists() else {}
        rows = []
        for line in (ROOT / "eval" / f"{stem}.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            q = json.loads(line)
            if args.formal:
                for a, b in FORMAL:
                    q["question"] = re.sub(a, b, q["question"])
            rows.append(check(q, checks, by_id))
        print(summary(name, rows))
        every += rows
        misses += [f"{r['qid']}({r['rank'] or '-'})" for r in rows if r["answerable"] and not (r["rank"] and r["rank"] <= 5)]
    print(summary("전체", every))
    print(f"\nHit@5 놓친 문항: {', '.join(misses) or '없음'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
