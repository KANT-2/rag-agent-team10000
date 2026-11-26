"""생성 호출로 보내는 프롬프트의 모델명 약어 압축(실험 A, 2026-11-26).

프린터 모델명(DCP-T830DW 등)은 영문·숫자·하이픈이라 여러 토큰으로 쪼개지고, 근거마다 '[적용 모델: …]' 표시에서 반복된다.
모델 사전([모델 사전] M1=DCP-T830DW …)을 한 번 쓰고, 보내는 근거의 '메타데이터'(적용 모델 표시·모델 목록에 없음 안내)에서만
약어를 쓴다. 질문 줄·질문 모델 줄은 정식 이름 그대로다. 근거 본문은 model_alias_body 를 켤 때만 바꾼다(확대 시험용).
사용자에게 돌려주는 답변은 expand_aliases() 로 정식 이름으로 되돌린다(모델이 약어를 그대로 써도 정식 이름이 남게 하는 안전망).
끄면(옵션 없음) 이 모듈은 불리지 않아 보내는 글자가 지금과 같다.
"""
from __future__ import annotations

import re

MODEL_CODE = re.compile(r"(?:DCP|MFC|HL)-[A-Z]\d{3,5}[A-Z0-9]*", re.IGNORECASE)
# 메타데이터: '[적용 모델: …]'·'[범위 S1 시작: … / 적용 모델: …]'·'[설정표 대상 모델: …; …]' 대괄호 안, 줄 전체 '적용 모델: …',
# 모델 목록에 없음 안내 줄(근거 번호로 시작하는 줄 전체).
META_SPANS = re.compile(
    r"\[[^\]\n]*(?:적용 모델|설정표 대상 모델): [^\]\n]*\]"
    r"|^적용 모델: .*$"
    r"|^\[근거 \d+\] 검색된 원문 행·소절의 모델 목록에 없음: .*$", re.MULTILINE)
ALIAS = re.compile(r"(?<![A-Za-z0-9])M(\d{1,2})(?![A-Za-z0-9])")
MIN_COUNT = 3   # 사전 한 줄(약 9토큰)이 본전이 되려면 모델명(약 6토큰)을 약어(약 2토큰)로 세 번 이상 바꿔야 한다
ALIAS_NOTE = ("[모델 사전] 근거의 M1·M2 같은 약어는 아래 모델입니다. answer와 topic에는 약어 대신 정식 모델명을 쓰세요.")


def _canonical(code: str) -> str:
    return code.upper()


def alias_prompt(prompt: str, keep: str, *, body: bool = False, min_count: int = MIN_COUNT) -> tuple[str, dict[str, str]]:
    """prompt 에서 keep(질문 줄·질문 모델 줄까지의 앞부분)을 뺀 나머지의 모델명을 약어로 바꾼다.
    돌려주는 값: (새 프롬프트, {약어: 정식 이름}). 바꿀 모델이 없으면 (prompt, {})."""
    if not prompt.startswith(keep):
        return prompt, {}
    rest = prompt[len(keep):]
    spans = [(m.start(), m.end()) for m in META_SPANS.finditer(rest)] if not body else [(0, len(rest))]
    counts: dict[str, int] = {}
    for a, b in spans:
        for m in MODEL_CODE.finditer(rest, a, b):
            counts[_canonical(m[0])] = counts.get(_canonical(m[0]), 0) + 1
    asked = {_canonical(m[0]) for m in MODEL_CODE.finditer(keep)}   # 질문한 모델이 M1, M2 … 앞쪽 번호를 받는다
    chosen = [code for code, n in sorted(counts.items(), key=lambda kv: (kv[0] not in asked, -kv[1], kv[0])) if n >= min_count]
    if not chosen:
        return prompt, {}
    names = {code: f"M{i}" for i, code in enumerate(chosen, 1)}
    # 글에 이미 M1 같은 낱말이 있으면 약어가 겹치므로 쓰지 않는다
    if ALIAS.search(rest):
        return prompt, {}

    def swap(text: str) -> str:
        return MODEL_CODE.sub(lambda m: names.get(_canonical(m[0]), m[0]), text)

    if body:
        out = swap(rest)
    else:
        pieces, last = [], 0
        for a, b in spans:
            pieces.append(rest[last:a])
            pieces.append(swap(rest[a:b]))
            last = b
        pieces.append(rest[last:])
        out = "".join(pieces)
    table = " ".join(f"{alias}={code}" for code, alias in names.items())
    return f"{keep}\n{ALIAS_NOTE}\n[모델 사전] {table}{out}", {alias: code for code, alias in names.items()}


def expand_aliases(text: str, mapping: dict[str, str]) -> str:
    """답변 속 약어(M1 등)를 정식 이름으로 되돌린다. 사전에 없는 M숫자는 그대로 둔다."""
    if not mapping or not text:
        return text
    return ALIAS.sub(lambda m: mapping.get(m[0], m[0]), text)
