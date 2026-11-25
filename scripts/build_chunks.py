"""PDF를 조각(청크)으로 만든다: 사용자 설명서 2종 + 빠른 설정 가이드 2종.

    python scripts/build_chunks.py                     # 설명서 + (PDF와 manifest 기록이 있으면) 빠른 설정 가이드
    python scripts/build_chunks.py --manuals-only      # 설명서만 (data/processed/chunks.jsonl)
    python scripts/build_chunks.py --companions-only   # 빠른 설정 가이드만 (data/processed/companion_chunks.jsonl)

기본 실행은 예전처럼 설명서 조각을 만든다. 가이드 PDF가 아직 없으면 가이드는 건너뛰고 그렇게 알린다(종료 코드 0).
가이드 PDF가 있는데 팀 manifest 와 다르거나 기록이 없으면 건너뛰지 않고 멈춘다(종료 코드 1).

1. data/raw/ 의 PDF가 팀 manifest 와 같은 파일인지(sha256) 먼저 확인한다. 다르면 멈춘다.
2. src/brag/ingest.py 규칙으로 조각을 만든다 (Git 제외, 원문 포함).
   - 설명서(companion_of 없음) → data/processed/chunks.jsonl
   - 빠른 설정 가이드(companion_of 있음) → data/processed/companion_chunks.jsonl
   두 파일을 나눈 이유: 설명서 조각 파일과 그 임베딩 저장본(파일 해시로 찾음)을 그대로 두고 가이드만 더하기 위해서다.
3. 통계(조각 수, 종류별, 적용 모델 출처별)를 chunk_stats.json / companion_chunk_stats.json 과 화면에 출력한다.
설정: configs/ingest.yaml
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.ingest import build_chunks, build_guide_chunks  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def input_problems(docs: list[dict], manifest: dict) -> list[tuple[str, str]]:
    """조각을 만들 수 없는 이유 목록 [(종류, 설명)]. 종류: absent(PDF 없음) / invalid(기록 없음·해시 다름). 비면 모두 준비됨."""
    problems = []
    for d in docs:
        doc_id = d["document_id"]
        pdf = ROOT / d["local_path"]
        if not pdf.exists():
            problems.append(("absent", f"[{doc_id}] PDF 없음 → 먼저 python scripts/fetch_sources.py"))
        elif doc_id not in manifest:
            problems.append(("invalid", f"[{doc_id}] 팀 manifest 에 기록이 없습니다 → 데이터 담당에게 알리세요 "
                                        "(기록은 python scripts/fetch_sources.py --update-manifest)"))
        elif sha256(pdf) != manifest[doc_id]["sha256"]:
            problems.append(("invalid", f"[{doc_id}] PDF 해시가 팀 manifest 와 다릅니다 → python scripts/fetch_sources.py --verify 로 확인"))
    return problems


def missing_inputs(docs: list[dict], manifest: dict) -> list[str]:
    return [text for _, text in input_problems(docs, manifest)]


def build_group(docs: list[dict], manifest: dict, cfg: dict, *, companions: bool) -> tuple[list[dict], dict] | None:
    """문서 묶음(설명서 또는 가이드)의 조각과 통계. 입력이 준비되지 않았으면 이유를 출력하고 None."""
    problems = missing_inputs(docs, manifest)
    if problems:
        print("\n".join(problems))
        return None
    version = cfg["companion_chunker_version"] if companions else cfg["chunker_version"]
    all_chunks, report = [], {"chunker_version": version, "documents": {}}
    for d in docs:
        doc_id = d["document_id"]
        t0 = time.perf_counter()
        if companions:
            chunks, stats = build_guide_chunks(d, manifest[doc_id], cfg["companion_max_chars"], version, ROOT)
        else:
            chunks, stats = build_chunks(d, manifest[doc_id], cfg["max_chars"], cfg["min_chars"], version, ROOT)
        stats["seconds"] = round(time.perf_counter() - t0, 1)
        stats["chunk_types"] = dict(Counter(c["chunk_type"] for c in chunks))
        stats["models_source"] = dict(Counter(c["models_source"] for c in chunks))
        stats["out_of_scope_only"] = sum(1 for c in chunks if c.get("excluded_reason"))
        lens = sorted(len(c["text"]) for c in chunks)
        stats["text_len_p50_max"] = [lens[len(lens) // 2], lens[-1]] if lens else []
        report["documents"][doc_id] = stats
        all_chunks.extend(chunks)
        print(f"[{doc_id}] 절 {stats['sections']}개, 조각 {stats['chunks']}개, 표 {stats['tables']}개, "
              f"{stats['seconds']}초")
        print(f"    종류 {stats['chunk_types']}")
        print(f"    적용 모델 출처 {stats['models_source']} / 범위 밖 모델 전용 {stats['out_of_scope_only']}")
    ids = [c["chunk_id"] for c in all_chunks]
    if len(ids) != len(set(ids)):
        print("오류: chunk_id 중복")
        return None
    return all_chunks, report


def save(chunks: list[dict], report: dict, output: str, stats_output: str, newline: str | None = None) -> None:
    """newline=None 은 운영체제 기본 줄바꿈이다(설명서 조각: 기존 그대로 — 파일 해시가 임베딩 저장본 이름이라 바꾸지 않는다).
    가이드 조각은 newline="\n" 으로 저장해 Windows 와 Linux 에서 파일 해시가 같다."""
    out = ROOT / output
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline=newline) as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (ROOT / stats_output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {output} ({len(chunks)}개) — Git 에 올리지 않습니다")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--manuals-only", action="store_true", help="사용자 설명서만 다시 만든다 (가이드 PDF 불필요)")
    only.add_argument("--companions-only", action="store_true",
                      help="빠른 설정 가이드만 만든다 (설명서 조각 파일과 임베딩 저장본은 건드리지 않음)")
    args = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "configs" / "ingest.yaml").read_text(encoding="utf-8"))
    docs = yaml.safe_load((ROOT / "configs" / "sources.yaml").read_text(encoding="utf-8"))["documents"]
    manifest = json.loads((ROOT / "data" / "manifest" / "sources_manifest.json").read_text(encoding="utf-8"))["documents"]
    manuals = [d for d in docs if not d.get("companion_of")]
    companions = [d for d in docs if d.get("companion_of")]

    # 설명서 파일과 가이드 파일은 따로 저장되고 따로 검색 색인이 만들어진다(파일 해시가 각자의 임베딩 저장본 이름).
    if not args.companions_only:
        built = build_group(manuals, manifest, cfg, companions=False)
        if built is None:
            return 1
        save(*built, cfg["output"], cfg["stats_output"])
    if args.manuals_only or not companions:
        return 0
    problems = input_problems(companions, manifest)
    if not args.companions_only and problems:
        if any(kind == "invalid" for kind, _ in problems):   # 있는 파일이 팀 기록과 다르면 조용히 넘어가지 않는다
            print("빠른 설정 가이드 조각을 만들지 못했습니다(아래 이유). 예전 companion_chunks.jsonl 은 그대로입니다.")
            print("\n".join(text for _, text in problems))
            return 1
        print("빠른 설정 가이드는 건너뜁니다(아래 이유). 가이드만 만들려면: python scripts/build_chunks.py --companions-only")
        print("\n".join(text for _, text in problems))
        return 0
    built = build_group(companions, manifest, cfg, companions=True)
    if built is None:
        return 1
    save(*built, cfg["companion_output"], cfg["companion_stats_output"], newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
