"""답변 캐시 (발제문 최적화 항목: 캐싱).  담당: 장충만

같은 질문을 같은 설정으로 다시 받으면 검색·생성을 건너뛰고 저장한 답을 돌려준다.
- 키 = 정규화한 질문 + 검색·생성 설정 전체(설정 해시와 같은 내용) + 생성기 spec + 프롬프트 버전
  → 설정·모델·프롬프트가 하나라도 다르면 다른 키다 (작업지시서 4.3-6: 캐시 키에 설정·모델·프롬프트 버전).
- 정상 결과(answered / no_evidence)만 저장한다. 오류·시간 초과는 예외라서 저장되지 않는다.
- 파일(JSONL)에 덧붙여 저장해서 프로그램을 다시 켜도 남는다. 기본 위치 .cache/ (Git 제외: 답변·원문 포함)
- A/B/C 비교 실험에서는 끈다(기본값 꺼짐). 켜려면 configs/generation.yaml cache.enabled 또는 BRAG_CACHE=1.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path


def normalize_question(text: str) -> str:
    """공백 차이만 무시한다. 모델명·오류 코드 대소문자 등 의미가 있을 수 있는 차이는 그대로 둔다."""
    return re.sub(r"\s+", " ", text or "").strip()


def cache_key(question: str, config: dict, generator_spec: str, prompt_version: str) -> str:
    payload = {"q": normalize_question(question), "config": config, "generator": generator_spec,
               "prompt_version": prompt_version}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class AnswerCache:
    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._mem: dict[str, dict] = {}
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._mem[rec["key"]] = rec

    def __len__(self) -> int:
        return len(self._mem)

    def get(self, key: str) -> dict | None:
        with self._lock:
            return self._mem.get(key)

    def put(self, key: str, result: dict, retrieval: dict | None) -> None:
        if result.get("status") not in ("answered", "no_evidence"):
            return
        rec = {"key": key, "result": result, "retrieval": retrieval}
        with self._lock:
            self._mem[key] = rec
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
