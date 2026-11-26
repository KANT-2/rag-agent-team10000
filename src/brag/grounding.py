"""근거 대조 검사(grounding check, 1단계: 표시만 한다).

답에 쓴 수치가 인용한 근거 글에 실제로 있는지 글자로 확인한다. LLM 을 다시 부르지 않으므로 토큰이 늘지 않는다.
1단계는 답과 인용을 바꾸지 않고 문제를 `meta.answer_issues` 에 남기기만 한다(설정 `grounding.check`, 기본 꺼짐).

남기는 표시(숫자마다 하나, 최대 `MAX_FLAGS`개):
- `grounding:number_not_in_citation:<수>` — 인용한 근거에는 없지만 모델이 읽은 다른 근거에는 있다(인용 누락 가능성).
- `grounding:number_not_in_evidence:<수>` — 모델이 읽은 어느 근거에도 없다(지어냈거나 계산한 값일 수 있음).

한계(실측하지 않은 설계 가정): 한 자리 정수는 순서·단계 번호와 구별이 어려워 검사하지 않는다. 질문에 이미 나온 수와
모델명 속 숫자는 검사하지 않는다. 단위 환산·계산한 값은 근거에 글자로 없어 표시될 수 있다.
"""
from __future__ import annotations

import re
from typing import Iterable

from .models import strip_models

MAX_FLAGS = 5
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
LIST_MARKER = re.compile(r"(?m)^\s*\d{1,2}[.)]\s+")


def _normalize(number: str) -> str:
    number = number.replace(",", "").rstrip(".")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return number


def numbers_in(text: str) -> set[str]:
    """글에 나온 수(천 단위 쉼표 제거, 끝의 0 정리)."""
    return {_normalize(m) for m in NUMBER.findall(THOUSANDS.sub("", text or ""))}


def answer_numbers(answer: str, question: str) -> list[str]:
    """검사할 수: 답에 나온 두 자리 이상 수(소수·쉼표 허용). 질문에 있는 수, 모델명 속 숫자, 목록 번호는 뺀다."""
    body = LIST_MARKER.sub("", strip_models(answer or ""))
    asked = numbers_in(question)
    out: list[str] = []
    for value in (_normalize(m) for m in NUMBER.findall(THOUSANDS.sub("", body))):
        if len(value) < 2 and "." not in value:
            continue
        if value in asked or value in out:
            continue
        out.append(value)
    return out


def check_answer(answer: str, question: str, cited_texts: Iterable[str], read_texts: Iterable[str]) -> list[str]:
    """답의 수를 근거와 대조해 `issues` 에 붙일 표시 목록을 돌려준다. 문제가 없으면 빈 목록."""
    in_citation = set().union(*(numbers_in(t) for t in cited_texts)) if cited_texts else set()
    in_read = set().union(*(numbers_in(t) for t in read_texts)) if read_texts else set()
    flags: list[str] = []
    for value in answer_numbers(answer, question):
        if value in in_citation:
            continue
        kind = "number_not_in_citation" if value in in_read else "number_not_in_evidence"
        flags.append(f"grounding:{kind}:{value}")
        if len(flags) >= MAX_FLAGS:
            break
    return flags
