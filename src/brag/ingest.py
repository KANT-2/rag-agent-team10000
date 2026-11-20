"""PDF → 검색용 조각(청크) + 적용 모델.  담당: 안중섭 (임시)

입력: configs/sources.yaml 의 문서 2개 (data/raw/*.pdf)
출력: data/processed/chunks.jsonl (Git 제외). 한 줄 = 조각 1개, 형식은 docs/data_contract.md 2절.
실행: python scripts/build_chunks.py   (2단계에서 추가 예정)

구현 순서 (docs/data_contract.md 0절의 PDF 조사 결과 참고)
1. 쪽마다 텍스트와 인쇄 쪽 번호(page.get_label())를 뽑는다.
2. `Home > …` 브레드크럼과 제목으로 절을 나눈다. 절이 여러 쪽에 걸치면 이어 붙인다.
3. 제목 아래 `관련 모델:` 줄(다음 줄로 이어질 수 있음)을 읽어 대상 모델만 남긴다.
4. 절 안의 모델 그룹 소제목, 모델별 값 나열(`• DCP-T730DW/... 값`)을 모델 단위로 나눈다.
5. 표는 행 단위 + 헤더 반복 + 각주 연결.
6. 판단하지 못한 조각은 models_source="unresolved" 로 표시한다(전 모델 적용으로 단정하지 않음).
"""
from __future__ import annotations

from pathlib import Path


def extract_pages(pdf_path: Path) -> list[dict]:
    """쪽별 원문. [{"page_pdf": 1, "page_label": "C1", "text": "..."}]"""
    raise NotImplementedError("2단계(PDF → 조각 v0)에서 구현")


def build_chunks(doc: dict) -> list[dict]:
    """configs/sources.yaml 의 문서 1개를 조각 목록으로 만든다 (docs/data_contract.md 2절 형식)."""
    raise NotImplementedError("2단계(PDF → 조각 v0)에서 구현")
