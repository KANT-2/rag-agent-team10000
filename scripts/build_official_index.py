"""공식 text-embedding-3-small 조각 색인을 미리 만든다 (indexes/, Git 제외)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env", override=False)

from brag.official_pipeline import _use_brochures, _vector, _vector_all, warmup  # noqa: E402


def main() -> int:
    start = time.perf_counter()
    times = warmup()
    vector = _vector()
    print(f"완료: {vector.matrix.shape[0]}개 x {vector.matrix.shape[1]}차원, "
          f"저장본 사용={vector.from_cache}, {time.perf_counter() - start:.1f}초")
    if _use_brochures():
        # 제품 브로슈어(2026-11-26, retrieval.include_brochure_documents): 처음 한 번만 브로슈어 조각을 임베딩해 따로 저장한다.
        merged = _vector_all()
        print(f"브로슈어 포함: {merged.matrix.shape[0]}개, 저장본 사용={merged.from_cache}")
    print(f"단계별 시간: {times}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
