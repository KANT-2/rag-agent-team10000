"""PDF 2종을 조각(청크)으로 만든다.

    python scripts/build_chunks.py

1. data/raw/ 의 PDF가 팀 manifest 와 같은 파일인지(sha256) 먼저 확인한다. 다르면 멈춘다.
2. src/brag/ingest.py 규칙으로 조각을 만들어 data/processed/chunks.jsonl 에 쓴다 (Git 제외, 원문 포함).
3. 통계(조각 수, 종류별, 적용 모델 출처별)를 data/processed/chunk_stats.json 과 화면에 출력한다.
설정: configs/ingest.yaml
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.ingest import build_chunks  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    cfg = yaml.safe_load((ROOT / "configs" / "ingest.yaml").read_text(encoding="utf-8"))
    docs = yaml.safe_load((ROOT / "configs" / "sources.yaml").read_text(encoding="utf-8"))["documents"]
    manifest = json.loads((ROOT / "data" / "manifest" / "sources_manifest.json").read_text(encoding="utf-8"))["documents"]

    all_chunks, report = [], {"chunker_version": cfg["chunker_version"], "documents": {}}
    for d in docs:
        pdf = ROOT / d["local_path"]
        if not pdf.exists():
            print(f"[{d['document_id']}] PDF 없음 → 먼저 python scripts/fetch_sources.py")
            return 1
        if sha256(pdf) != manifest[d["document_id"]]["sha256"]:
            print(f"[{d['document_id']}] PDF 해시가 팀 manifest 와 다릅니다 → python scripts/fetch_sources.py --verify 로 확인")
            return 1
        t0 = time.perf_counter()
        chunks, stats = build_chunks(d, manifest[d["document_id"]], cfg["max_chars"], cfg["min_chars"], cfg["chunker_version"], ROOT)
        stats["seconds"] = round(time.perf_counter() - t0, 1)
        stats["chunk_types"] = dict(Counter(c["chunk_type"] for c in chunks))
        stats["models_source"] = dict(Counter(c["models_source"] for c in chunks))
        stats["out_of_scope_only"] = sum(1 for c in chunks if c.get("excluded_reason"))
        lens = sorted(len(c["text"]) for c in chunks)
        stats["text_len_p50_max"] = [lens[len(lens) // 2], lens[-1]] if lens else []
        report["documents"][d["document_id"]] = stats
        all_chunks.extend(chunks)
        print(f"[{d['document_id']}] 절 {stats['sections']}개, 조각 {stats['chunks']}개, 표 {stats['tables']}개, "
              f"{stats['seconds']}초")
        print(f"    종류 {stats['chunk_types']}")
        print(f"    적용 모델 출처 {stats['models_source']} / 범위 밖 모델 전용 {stats['out_of_scope_only']}")

    ids = [c["chunk_id"] for c in all_chunks]
    if len(ids) != len(set(ids)):
        print("오류: chunk_id 중복")
        return 1
    out = ROOT / cfg["output"]
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (ROOT / cfg["stats_output"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {cfg['output']} ({len(all_chunks)}개) — Git 에 올리지 않습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
