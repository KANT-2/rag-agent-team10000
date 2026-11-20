"""BM25용 한국어 토큰화 (추가 설치 없음, 순수 파이썬).

2026-11-20: 형태소 분석기 Kiwi(kiwipiepy)는 조영우 PC에서 Windows 응용 프로그램 제어 정책이
DLL 로드를 차단해 쓸 수 없었다. 그래서 설치 없이 어디서나 도는 방식을 기본으로 한다.

규칙
- 모델명은 한 토큰으로 유지하고, 줄인 형태도 함께 넣는다: "DCP-T830DW" → dcp-t830dw, t830dw, t830
- 영문·숫자 단어는 통째로 (소문자): "Wi-Fi" → wi-fi, wi, fi / "ADF" → adf / "355.6mm" → 355.6mm
- 한글 단어는 2글자씩 겹쳐 자른다(bigram): "용지함이" → 용지, 지함, 함이   (한 글자 단어는 그대로)
  조사·어미가 붙어도 앞부분 bigram이 겹쳐서 찾을 수 있다.
- 대괄호 메시지 "[드럼 교체]" 안의 말도 위 규칙으로 토큰이 된다.
"""
from __future__ import annotations

import re

MODEL_RE = re.compile(r"(?:DCP|MFC|HL)[\s\-_]*([TL])[\s\-_]*(\d{3,4})([A-Z]{0,4})", re.I)
WORD_RE = re.compile(r"[가-힣]+|[A-Za-z0-9][A-Za-z0-9.\-/]*[A-Za-z0-9]|[A-Za-z0-9]")


def model_tokens(text: str) -> list[str]:
    out = []
    for m in MODEL_RE.finditer(text or ""):
        full = m.group(0).upper().replace(" ", "").replace("_", "-")
        letter, digits, suffix = m[1].lower(), m[2], (m[3] or "").lower()
        out += [full.lower(), f"{letter}{digits}{suffix}", f"{letter}{digits}"]
    return out


def tokenize(text: str) -> list[str]:
    text = text or ""
    tokens = model_tokens(text)
    rest = MODEL_RE.sub(" ", text)
    for w in WORD_RE.findall(rest):
        if "가" <= w[0] <= "힣":
            tokens += [w] if len(w) == 1 else [w[i:i + 2] for i in range(len(w) - 1)]
        else:
            lw = w.lower()
            tokens.append(lw)
            parts = re.split(r"[\-/]", lw)
            if len(parts) > 1:
                tokens += [p for p in parts if p]
    return tokens
