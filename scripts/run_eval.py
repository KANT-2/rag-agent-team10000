"""평가 질문을 파이프라인에 넣어 실행하고 원본 로그를 runs/<run_id>/ 에 남긴다.

예 (저장소 루트, 가상환경 켠 상태):
    python scripts/run_eval.py --questions eval/questions.example.jsonl
    python scripts/run_eval.py --questions eval/dev_questions.jsonl --pipeline brag.answer:answer --run-id 1123_B_rrf60

- --pipeline 은 '모듈:함수'. 함수 모양은 src/brag/tracing.py 맨 위 설명을 따른다.
- verified=false 인 질문(사람이 정답을 확인하지 않은 질문)은 기본적으로 빠진다. --include-unverified 로 포함.
- 제한 시간·재시도는 configs/eval.yaml (기본 60초, 1회). 시험할 때만 --timeout 으로 바꾸고, 바꾼 값은 run_meta.json 에 남는다.
다음 단계: python scripts/score_run.py runs/<run_id>
"""
from __future__ import annotations

import argparse
import json
import hashlib
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.runner import git_state, load_pipeline, load_questions, run_questions, sha256_file  # noqa: E402



def collect_data_identity(chunks_path, index_path):
    raw = chunks_path.read_bytes()
    rows = [
        json.loads(line)
        for line in raw.decode("utf-8-sig").splitlines()
        if line.strip()
    ]

    if not rows:
        raise ValueError("No chunks available for evaluation")

    return {
        "chunks_sha256": hashlib.sha256(raw).hexdigest(),
        "chunk_count": len(rows),
        "chunker_versions": sorted({
            str(row.get("chunker_version", "unknown"))
            for row in rows
        }),
        "document_ids": sorted({
            row["document_id"] for row in rows
        }),
        "index_file": index_path.name,
        "index_sha256": sha256_file(index_path),
    }


def official_data_identity(mod) -> dict:
    """공식 경로(brag.official_pipeline) 실행의 데이터 기록: 설명서 청크·색인 해시. 빠른 설정 가이드·제품 브로슈어를 함께
    검색한 실행은 그 청크·색인도 companions·brochures 로 남긴다(설정 해시에 반영, 브로슈어는 2026-11-26).
    브로슈어를 켠 실행은 configs/brochures.yaml 의 search 값(question_terms 뺌)도 brochures.search 로 남긴다(2026-11-27,
    merge·tail_*·asked_model_cells 를 바꾸면 설정 해시가 바뀐다). 끈 실행에는 brochures 키가 없다(해시가 전과 같다)."""
    data_identity = collect_data_identity(mod.CHUNKS_PATH, mod._vector_cache_path())
    if mod._use_companions():
        data_identity["companions"] = collect_data_identity(
            mod.COMPANION_CHUNKS_PATH, mod._vector_cache_path(mod.COMPANION_CHUNKS_PATH)
        )
    if mod._use_brochures():
        data_identity["brochures"] = collect_data_identity(
            mod.BROCHURE_CHUNKS_PATH, mod._vector_cache_path(mod.BROCHURE_CHUNKS_PATH)
        )
        data_identity["brochures"]["search"] = mod.brochure_search_identity()
    return data_identity


def main() -> int:
    # 공식 API와 동일하게 로컬 .env를 읽되 기존 환경변수를 우선한다.
    load_dotenv(ROOT / ".env", override=False)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", required=True, type=Path, help="질문 JSONL 파일")
    ap.add_argument("--pipeline", default="brag.demo_pipeline:answer", help="'모듈:함수' (기본: 데모)")
    ap.add_argument("--run-id", help="결과 폴더 이름 (기본: 날짜시각_파이프라인)")
    ap.add_argument("--include-unverified", action="store_true", help="verified=false 질문도 포함")
    ap.add_argument("--limit", type=int, help="앞에서 N개만 실행 (빠른 확인용)")
    ap.add_argument("--timeout", type=float, help="시험용: 제한 시간(초) 바꾸기. 공식 비교 실험에서는 쓰지 않는다")
    args = ap.parse_args()

    eval_cfg = yaml.safe_load((ROOT / "configs" / "eval.yaml").read_text(encoding="utf-8")) or {}
    overrides = {}
    if args.timeout is not None:
        overrides["timeout_s"] = eval_cfg["timeout_s"] = args.timeout
        print(f"주의: 제한 시간을 {args.timeout}초로 바꿨습니다 (공식 기준 60초). run_meta.json 에 기록됩니다.")

    questions, skipped = load_questions(args.questions, args.include_unverified)
    if args.limit:
        questions = questions[: args.limit]
    if not questions:
        print("실행할 질문이 없습니다. (verified=false 질문만 있다면 --include-unverified 를 쓰거나 먼저 검증하세요)")
        return 1
    if skipped:
        print(f"verified=false 질문 {skipped}개는 제외했습니다.")

    fn = load_pipeline(args.pipeline)
    # 파이프라인에 warmup() 이 있으면 먼저 부른다: 모델·색인 로딩은 서비스 시작 때 한 번이라 질문별 지연에서 뺀다.
    warm = None
    mod = sys.modules[fn.__module__]
    official = args.pipeline == "brag.official_pipeline:answer"
    chunks_before = sha256_file(mod.CHUNKS_PATH) if official else None
    data_identity = None
    if hasattr(mod, "warmup"):
        print("워밍업(모델·색인 불러오기) 중…")
        t0 = time.perf_counter()
        warm = mod.warmup() or {}
        warm["total_ms"] = round((time.perf_counter() - t0) * 1000)
        print(f"워밍업 완료: {warm}")
    if official:
        data_identity = official_data_identity(mod)
        if data_identity["chunks_sha256"] != chunks_before:
            raise RuntimeError("Chunks changed during warmup")

        print(f"Data identity: {data_identity}")

    short = args.pipeline.split(":")[0].split(".")[-1]
    run_id = args.run_id or f"{datetime.now():%m%d_%H%M%S}_{short}"
    out_dir = ROOT / "runs" / run_id
    if (out_dir / "answers.jsonl").exists():
        print(f"runs/{run_id} 에 이미 실행 기록이 있습니다. 기록을 지우지 않도록 다른 --run-id 를 쓰세요.")
        return 1
    meta = run_questions(
        fn, args.pipeline, questions, out_dir, eval_cfg,
        pipeline_config=getattr(sys.modules[fn.__module__], "CONFIG", None),
        extra_meta={"questions_path": str(args.questions).replace("\\", "/"),
                    "questions_sha256": sha256_file(args.questions),
                    "skipped_unverified": skipped, "limit": args.limit, "overrides": overrides, "git": git_state(ROOT), "warmup": warm,
                    "data_identity": data_identity},
    )
    print(f"완료: {out_dir.relative_to(ROOT)}  (설정 해시 {meta['config_hash']})")
    print(f"다음: python scripts/score_run.py runs/{run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
