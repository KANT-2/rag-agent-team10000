"""공식 경로 응답 정리 (2026-11-23 제안, 생성·인용·거부 점검).

생성 모델이 돌려준 {status, answer, used_evidence} 를 점수 손실이 없는 모양으로 맞춘다.
LLM 을 다시 부르지 않는 결정 규칙만 둔다(호출 쪽: official_pipeline.answer).

규칙 (위에서부터)
1. status=no_evidence → 인용하지 않는다(used=[]). 거부 응답에 근거 쪽을 붙이지 않는다.
2. status=answered 인데 답변 글이 비었다 → no_evidence(기본 안내 문구), reason="empty_answer".
3. status=answered, 유효한 인용 번호가 없고, 답변이 '확인할 수 없다'류 거절 문장뿐이다 → no_evidence
   (예전에는 abstained=false 로 나가 근거 없음 문항의 거부 점수를 잃었다).
4. status=answered, 유효한 인용 번호가 없다 → 답변 글을 가장 잘 뒷받침하는 근거(수치·영문·드문 한글 bigram 겹침)를 인용한다.
   겹침이 하나도 없으면 1번 근거. (Evidence Accuracy 는 인용이 비면 0 이다.)
5. status=answered, 인용이 있다 → 모델이 고른 인용은 그대로 두고(순서도 유지) augment 에 따라 근거 1개만 덧붙일 수 있다.
   - "unsupported"(기본): 인용한 근거가 답변의 수치·영문·드문 낱말을 하나도 담고 있지 않을 때만(겹침 0) 가장 잘
     뒷받침하는 근거(겹침 2.0 이상)를 덧붙인다. 모델이 값을 근거 3에서 가져오고 근거 1을 적은 경우를 메운다.
   - "stronger": 인용한 근거보다 더 잘 뒷받침하는 근거가 있으면 덧붙인다(더 자주 덧붙고, 정답 쪽이 아닌 쪽도 붙는다).
   - "off"/False: 덧붙이지 않는다.

실측 근거(모의 실험, LLM 없음, 2becc9a 쪽 단위 근거): exp_v2_citation.py / exp_v2_augment_modes.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textproc import tokenize

DEFAULT_NO_EVIDENCE = "제공된 설명서에서 해당 정보를 확인할 수 없습니다."

# ---------------------------------------------------------------- 거절 문장 판별
# 프롬프트 규칙 3 이 "매뉴얼에서 확인할 수 없다고 짧게 안내"하게 하므로 거절 문장은 대개 아래 셋 중 하나를 쓴다.
#   R1 '확인/찾/알 … 수 없다·어렵다·되지 않는다'   R2 '정보·내용·자료가 없다·부족하다'
#   R3 '설명서·근거·자료에(는/서는) … 나와/기재/수록/언급/명시/포함 … 있지 않다'
# '목록에 포함되어 있지 않다'처럼 미지원을 말하는 문장은 R3 에 걸리지 않게 앞말(설명서·근거…)을 요구한다.
_REFUSAL_RES = (
    re.compile(r"(확인|찾을|찾지|알)\S{0,3}\s?(수\s?없|수가\s?없|어렵|되지\s?않)"),
    re.compile(r"(정보|내용|자료|기록)(가|이|는|도)?\s?(없|부족|나와\s?있지\s?않|포함(되어|돼)\s?있지\s?않|제공되지\s?않)"),
    re.compile(r"(설명서|매뉴얼|근거|자료|문서)(에는|에서는|에서|에|상)(\s?\S+){0,3}?\s?"
               r"(나와|기재|수록|언급|명시|포함)(되어|돼)?\s?있지\s?않"),
)
# 미지원·불가처럼 '답'이 되는 부정 표현. 이것이 있으면 거절로 보지 않는다(예: "HL-L2464DW는 유선 LAN을 지원하지 않습니다").
_CLAIM_RE = re.compile(
    r"지원(하지|되지)\s?않|(사용|이용|연결|인쇄|스캔|복사|송신|수신|전송|저장|넣을|설정)(할)?\s?수\s?없|불가"
    r"|해당(하지|되지)\s?않|해당\s?없|탑재(되어|돼)\s?있지\s?않|없는\s?모델"
)
# 'ADF가 없습니다'(미지원 주장)와 '정보가 없습니다'(거절)를 가른다
_ABSENT_RE = re.compile(r"([A-Za-z가-힣\-]+?)(이|가|은|는)\s?없(습니다|다|어|으며|고|음)")
_NOT_FEATURE = {"정보", "내용", "자료", "기록", "근거", "언급", "설명", "답", "답변", "수", "방법", "안내"}
_MODEL_RE = re.compile(r"(?:DCP|MFC|HL)[\s\-_]*[A-Z]?[\s\-_]*\d{3,4}[A-Z]{0,4}", re.I)


def looks_like_refusal(answer: str, max_len: int = 300) -> bool:
    """답변이 '설명서에서 확인할 수 없다'는 거절뿐인지. 수치·미지원 주장·긴 절차가 있으면 False."""
    text = (answer or "").strip()
    if not text:
        return True
    if len(text) > max_len or not any(r.search(text) for r in _REFUSAL_RES):
        return False
    rest = _MODEL_RE.sub(" ", text)
    if re.search(r"\d", rest):          # 값이 있으면 부분 답변이다
        return False
    if _CLAIM_RE.search(rest):          # '지원하지 않는다'는 답이다
        return False
    if any(m.group(1).split()[-1] not in _NOT_FEATURE for m in _ABSENT_RE.finditer(rest)):
        return False                     # 'ADF가 없습니다' 같은 기능 부재 주장
    return True


# ---------------------------------------------------------------- 답변 글 ↔ 근거 겹침
_HAS_DIGIT = re.compile(r"\d")
_LATIN = re.compile(r"[a-z]")
# 답변 틀에만 나오는 bigram(가능/불가/해당/지원/모델/있습니다 …)은 근거 위치를 알려 주지 않는다
_FRAME = set("가능 불가 해당 지원 모델 경우 있습 습니 니다 없습 합니 됩니 입니 대상 상모 확인 설명 명서 근거 다만 또는 그리고".split())


def key_tokens(answer: str, question: str, idf: dict | None = None, idf_min: float = 1.5) -> dict[str, float]:
    """답변에만 있는(질문에 없는) 토큰 → 가중치. 수치 2.0, 영문(메뉴·코드·모델) 1.5, 한글 1.0, idf 로 보정."""
    q = set(tokenize(question))
    out: dict[str, float] = {}
    for t in tokenize(answer):
        if t in q or t in out or t in _FRAME:
            continue
        w = 2.0 if _HAS_DIGIT.search(t) else 1.5 if _LATIN.search(t) else 1.0
        if idf is not None:
            v = idf.get(t)
            if v is None:
                continue                     # 설명서에 없는 토큰은 위치를 알려 주지 않는다
            if not _HAS_DIGIT.search(t) and v < idf_min:
                continue                     # 아주 흔한 토큰
            w *= min(v, 6.0) / 3.0
        out[t] = w
    return out


def support_scores(answer: str, question: str, contexts: list[dict], idf: dict | None = None) -> list[float]:
    keys = key_tokens(answer, question, idf)
    if not keys:
        return [0.0] * len(contexts)
    scores = []
    for c in contexts:
        toks = set(tokenize(c.get("text") or ""))
        scores.append(round(sum(w for t, w in keys.items() if t in toks), 4))
    return scores


def best_supporting(answer: str, question: str, contexts: list[dict], idf: dict | None = None) -> int | None:
    """답변을 가장 잘 뒷받침하는 근거 번호(1부터). 겹침이 없으면 None. 동점이면 검색 순위가 높은 쪽."""
    s = support_scores(answer, question, contexts, idf)
    if not s or max(s) <= 0:
        return None
    return s.index(max(s)) + 1


def stronger_support(answer: str, question: str, contexts: list[dict], cited: list[int], idf: dict | None = None,
                     min_score: float = 2.0) -> int | None:
    """인용하지 않은 근거 중, 인용한 어떤 근거보다도 답변 겹침 점수가 높고 min_score 이상인 것 1개(가장 높은 것)."""
    s = support_scores(answer, question, contexts, idf)
    base = max((s[i - 1] for i in cited), default=0.0)
    cands = [(v, -i, i) for i, v in enumerate(s, 1) if i not in cited and v > base and v >= min_score]
    return max(cands)[2] if cands else None


# ---------------------------------------------------------------- 최종 정리
@dataclass
class Finalized:
    status: str
    answer: str
    used: list[int]
    reason: str | None = None                       # 바꾼 이유(로그용): 아래 REASONS 중 하나
    notes: list[str] = field(default_factory=list)


REASONS = ("no_evidence_uncited", "empty_answer", "refusal_text", "fallback_citation", "augmented_citation")


AUGMENT_MODES = ("off", "unsupported", "stronger")


def _augment_mode(augment) -> str:
    if augment is True:
        return "stronger"
    if augment in (False, None, "", "false", "off"):
        return "off"
    if augment not in AUGMENT_MODES:
        raise ValueError(f"citation_augment 값은 {AUGMENT_MODES} 중 하나여야 합니다: {augment!r}")
    return augment


def finalize(generated: dict, contexts: list[dict], question: str, idf: dict | None = None,
             augment: bool | str = "unsupported") -> Finalized:
    status = generated.get("status")
    answer = (generated.get("answer") or "").strip()
    used = [i for i in generated.get("used_evidence") or [] if isinstance(i, int) and 1 <= i <= len(contexts)]
    used = list(dict.fromkeys(used))

    if status == "no_evidence":
        return Finalized("no_evidence", answer or DEFAULT_NO_EVIDENCE, [],
                         "no_evidence_uncited" if used else None)
    if not answer:
        return Finalized("no_evidence", DEFAULT_NO_EVIDENCE, [], "empty_answer")
    if not contexts:
        # 근거 없이 '답변'했다면 근거가 없으므로 거부로 둔다(공식 경로에서 근거 없는 답은 환각이다).
        return Finalized("no_evidence", answer if looks_like_refusal(answer) else DEFAULT_NO_EVIDENCE, [],
                         "refusal_text")
    if not used:
        if looks_like_refusal(answer):
            return Finalized("no_evidence", answer, [], "refusal_text")
        best = best_supporting(answer, question, contexts, idf) or 1
        return Finalized("answered", answer, [best], "fallback_citation")
    mode = _augment_mode(augment)
    if mode != "off":
        extra = stronger_support(answer, question, contexts, used, idf)
        if extra is not None and mode == "unsupported":
            scores = support_scores(answer, question, contexts, idf)
            if max(scores[i - 1] for i in used) > 0:
                extra = None                 # 모델이 고른 근거도 답변과 겹친다: 그대로 둔다
        if extra is not None:
            return Finalized("answered", answer, used + [extra], "augmented_citation")
    return Finalized("answered", answer, used)


def dedupe_citations(citations: list[dict]) -> list[dict]:
    """같은 (문서, PDF 쪽) 인용은 한 번만. 순서는 유지."""
    seen, out = set(), []
    for c in citations:
        key = (c.get("document_id"), c.get("pdf_page"))
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out
