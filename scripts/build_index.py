"""검색 모델을 내려받고 조각 벡터 색인을 미리 만든다 (처음 한 번, 또는 조각을 다시 만든 뒤).

    python scripts/build_index.py

- 임베딩 모델(BAAI/bge-m3, 약 2.3GB)과 재정렬 모델(BAAI/bge-reranker-v2-m3, 약 2.3GB)을 Hugging Face 에서 받는다.
  받은 모델은 사용자 폴더의 Hugging Face 캐시에 저장된다 (저장소에 들어가지 않음).
- 조각 벡터는 indexes/ 에 저장된다 (Git 제외). 조각 파일이 바뀌면 파일 이름의 해시가 달라져 새로 만든다.
- 필요 패키지: PyTorch + sentence-transformers (README "검색 모델 설치" 참고).
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["BRAG_RETRIEVER"] = "hybrid_rerank"  # 모든 단계를 불러오도록

from brag import answer  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        import torch
        print(f"PyTorch {torch.__version__}, GPU 사용 가능: {torch.cuda.is_available()}"
              + (f" ({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else " → CPU로 실행 (느림)"))
    except ImportError:
        print("PyTorch 가 없습니다. README 의 '검색 모델 설치'를 먼저 하세요.")
        return 1
    t0 = time.perf_counter()
    times = answer.warmup()
    print(f"완료 ({time.perf_counter() - t0:.0f}초): {times}")
    vec = answer._vector()
    print(f"조각 벡터: {vec.matrix.shape[0]}개 x {vec.matrix.shape[1]}차원, 저장본 사용: {vec.from_cache}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
