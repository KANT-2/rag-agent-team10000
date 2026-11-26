"""BM25용 한국어 토큰화 (추가 설치 없음, 순수 파이썬).

2026-11-20: 형태소 분석기 Kiwi(kiwipiepy)는 조영우 PC에서 Windows 응용 프로그램 제어 정책이
DLL 로드를 차단해 쓸 수 없었다. 그래서 설치 없이 어디서나 도는 방식을 기본으로 한다.

규칙
- 모델명은 한 토큰으로 유지하고, 줄인 형태도 함께 넣는다: "DCP-T830DW" → dcp-t830dw, t830dw, t830
- 영문·숫자 단어는 통째로 (소문자): "Wi-Fi" → wi-fi, wi, fi / "ADF" → adf / "355.6mm" → 355.6mm
- 한글 단어는 2글자씩 겹쳐 자른다(bigram): "용지함이" → 용지, 지함, 함이   (한 글자 단어는 그대로)
  조사·어미가 붙어도 앞부분 bigram이 겹쳐서 찾을 수 있다.
- 대괄호 메시지 "[드럼 교체]" 안의 말도 위 규칙으로 토큰이 된다.

2026-11-23 추가 (공식 경로에서 bm25_query_normalize 로 켠다. 조각 색인은 위 규칙 그대로)
- query_tokens(): 질문 쪽에서만 쓰는 토큰화. 질문 틀(얼마입니까·있나요·어떻게 하나요)과 조사·어미 bigram
  (예: "양면으로"의 '면으', "송신할"의 '신할')을 뺀다. 조각 색인은 그대로이므로 남은 bigram은 언제나
  같은 단어의 색인 bigram의 일부다(빼기만 하고 새 불일치를 만들지 않는다).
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


def _alnum_tokens(w: str) -> list[str]:
    lw = w.lower()
    parts = re.split(r"[\-/]", lw)
    return [lw] + ([p for p in parts if p] if len(parts) > 1 else [])


def _bigrams(w: str) -> list[str]:
    return [w] if len(w) == 1 else [w[i:i + 2] for i in range(len(w) - 1)]


def tokenize(text: str) -> list[str]:
    text = text or ""
    tokens = model_tokens(text)
    rest = MODEL_RE.sub(" ", text)
    for w in WORD_RE.findall(rest):
        if "가" <= w[0] <= "힣":
            tokens += _bigrams(w)
        else:
            tokens += _alnum_tokens(w)
    return tokens


# ---------------------------------------------------------------- 질문 쪽 정규화 (2026-11-23)
# 목록은 일반 한국어 문법(의문사, 질문·요청 어미, 조사)으로 미리 정했다. 평가 질문에서 뽑은 목록이 아니다.
_Q_STOP_RE = re.compile(
    r"^(?:얼마|얼마나|얼마큼|무엇|무슨|어떤|어떻게|어떠|어디|언제|왜|누가|누구|몇|어느|어떡)"
    r"(?:입니까|인가요|인가|인지|이나요|이에요|예요|이죠|일까요|입니다|이고|이며|나|의|을|를|은|는|이|가|에|에서|로|으로"
    r"|까지|부터|정도|쯤|해야|하나요|하면|해서|게|든|이든)?$"
)
_Q_STOP_EOJEOL = set("""
입니까 인가요 있나요 없나요 되나요 하나요 합니까 됩니까 있습니까 없습니까 있을까요 될까요 할까요 있어요 돼요 해요
있는지 되는지 하는지 인지 궁금합니다 궁금해요 알려 알려주세요 주세요 주십시오 설명해 설명해주세요
해야 해야하나요 해야합니까 싶어요 싶습니다 싶은데 정도 정도인가요 얼마입니까 무엇입니까 뭔가요 뭐예요 뭐죠
각각 모두 또는 그리고 좀
있고 있는 있으면 있으며 없는 없고 되는 되고 되면 된 될 하는 하고 하면 해서 하려면 할 한
""".split())
_Q_SUFFIXES = sorted(set("""
에서는 에서도 에서의 에서 에게는 에게 에는 에도 에의 에 으로는 으로도 으로 로는 로도 로
까지는 까지도 까지 부터는 부터 보다는 보다 처럼 마다 이라도 이나 이랑 라도 랑
은 는 이 가 을 를 의 와 과 도 만 나
하려면 하려고 려면 하면 하고 해서 해도 하는 하나요 합니까 할까요 할 한 하게 게 했는데 하였는데
되려면 되면 되고 돼서 되어 되는 되나요 됩니까 될까요 될 된
있는 있나요 있습니까 있을까요 있고 있으면 없는 없나요 없습니까 없으면
인가요 입니까 이고 이며 인지 이나요 이죠 일까요
나요 까요 니까 습니까 세요 죠 지요 어요 아요 해요
""".split()), key=len, reverse=True)
_Q_SUFFIX_SET = set(_Q_SUFFIXES)
_Q_STOP_SINGLE = set("수 몇 때 것 거 등 및 좀 한 할 된 될 되 하 있 없 산 는 은 이 가 을 를 의 에 로 와 과 도 만 나 고 게".split())


def query_stem(word: str, vocab: set[str] | None = None) -> str | None:
    """한글 어절의 끝 조사·어미를 가장 긴 것부터 하나 뗀다. 기능어뿐이면 None.

    한 글자만 남는 경우: 그 글자가 기능어(하·되·있·수 …)면 None, 두 글자 이상 어미 뒤면(개까지 → 개) 그 글자,
    한 글자 조사 뒤면 단어를 그대로 둔다(길이·속도·온도·무게를 지키기 위해).
    vocab(설명서에 나오는 한글 단어 집합)을 주면, 한 글자 조사를 뗀 결과가 설명서에 단어로 한 번도 없을 때
    떼지 않는다(해상도 → '해상', 와이파이 → '와이파' 방지).
    """
    for s in _Q_SUFFIXES:
        if word.endswith(s) and len(word) > len(s):
            st = word[: -len(s)]
            if len(st) >= 2:
                if len(s) == 1 and vocab is not None and st not in vocab:
                    return word
                return st
            if st in _Q_STOP_SINGLE:
                return None
            return st if len(s) >= 2 else word
    return None if word in _Q_STOP_SINGLE else word


def hangul_words(texts) -> set[str]:
    """조각 글에 나오는 한글 단어(연속된 한글) 집합. query_tokens(vocab=...)에 쓴다."""
    return {w for t in texts for w in re.findall(r"[가-힣]+", t or "")}


def query_tokens(text: str, vocab: set[str] | None = None) -> list[str]:
    """BM25 질의 토큰(질문에 나온 순서, 같은 토큰은 한 번). tokenize()에서 질문 틀·조사·어미 bigram만 뺀다.

    모델명 토큰과 영문·숫자 토큰은 tokenize()와 같다. 남는 한글 bigram은 언제나 같은 단어의 색인 bigram의 일부다.
    """
    text = text or ""
    out = list(model_tokens(text))
    rest = MODEL_RE.sub(" ", text)
    for w in WORD_RE.findall(rest):
        if "가" <= w[0] <= "힣":
            if w in _Q_STOP_EOJEOL or w in _Q_SUFFIX_SET or _Q_STOP_RE.match(w):
                continue  # 질문 틀, 또는 영문·기호 뒤에 홀로 남은 조사("%까지", "LCD에서")
            st = query_stem(w, vocab)
            if st is None or st in _Q_STOP_EOJEOL:
                continue
            out += _bigrams(st)
        else:
            out += _alnum_tokens(w)
    return list(dict.fromkeys(out))


def query_words(text: str, vocab: set[str] | None = None) -> list[str]:
    """질문의 내용어(나온 순서). 한글 어절은 질문 틀을 빼고 조사·어미를 뗀 단어, 영문·숫자 단어는 소문자. 모델명은 뺀다.

    query_tokens() 와 같은 규칙이고 bigram 으로 자르기 전 단어를 돌려준다(표 행 제목과 단어 단위로 맞출 때 쓴다).
    """
    out = []
    for w in WORD_RE.findall(MODEL_RE.sub(" ", text or "")):
        if "가" <= w[0] <= "힣":
            if w in _Q_STOP_EOJEOL or w in _Q_SUFFIX_SET or _Q_STOP_RE.match(w):
                continue
            st = query_stem(w, vocab)
            if st is None or st in _Q_STOP_EOJEOL:
                continue
            out.append(st)
        else:
            out.append(w.lower())
    return out


# ---------------------------------------------------------------- 질문이 묶어 옮긴 이름 (2026-11-26)
# 대괄호·따옴표 안의 말은 질문이 화면 표시·메뉴·옵션 이름을 그대로 옮긴 것이다. query_words() 는 이것도 조사·어미를 떼어
# 줄이므로('[팩스만]' → '팩스') 그 이름의 표 행을 가려내지 못한다(F25-14). 그래서 이 말은 떼지 않고 통째로 쓴다.
QUOTED_RE = re.compile(r"\[([^\[\]\n]{1,40})\]|'([^'\n]{1,40})'|\"([^\"\n]{1,40})\"|「([^」\n]{1,40})」"
                       r"|‘([^’\n]{1,40})’|“([^”\n]{1,40})”")


def quoted_terms(text: str) -> list[str]:
    """질문에서 대괄호·따옴표로 묶은 말(나온 순서, 같은 말은 한 번). 소문자로 바꾸고, 이어진 공백은 한 칸으로 줄이고,
    끝 마침표를 뗀다. 공백을 빼고 두 글자 미만이면 버린다. 설명서 글과 맞추는 방법은 context_builder.matching_page_chunks.

    예: "수신 모드를 팩스 전용([팩스만])으로 바꾸려면" → ['팩스만'].
    """
    out = []
    for m in QUOTED_RE.finditer(text or ""):
        term = " ".join(next(g for g in m.groups() if g is not None).split()).casefold().rstrip(".").strip()
        if len(term.replace(" ", "")) >= 2:
            out.append(term)
    return list(dict.fromkeys(out))
