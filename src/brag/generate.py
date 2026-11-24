"""답변 생성: 검색된 근거로만 답하고, 쓴 근거 번호와 상태(답변/근거 없음)를 돌려준다.  담당: 장충만 (임시)

생성기 종류 (configs/generation.yaml 의 generator, 또는 환경변수 BRAG_GENERATOR)
- none       : 생성 안 함 → 검색 근거만 돌려줌
- extractive : 모델 없이 1위 근거에서 질문과 가장 겹치는 문장을 뽑는 기준점 (오프라인, 비용 0)
- claude     : Claude API (Anthropic 공식 Python SDK). allow_external_api: true 일 때만 매뉴얼 내용을 외부로 보낸다.

모든 LLM 생성기는 같은 build_prompt() 를 쓴다 → "같은 근거·같은 프롬프트"로 모델을 비교할 수 있다(발제문 요구).
프롬프트 원칙
- 근거에 있는 내용만 (Lost in the Middle: 관련 높은 근거를 맨 앞에, 근거는 3~5개)
- 근거마다 적용 모델을 보여 주고, 질문 모델이 빠진 근거는 "그 모델에서는 해당 없음"의 근거로 쓰게 함
- 정답형 질문을 거부하면 오답이므로, 근거가 일부라도 답이 되면 답하게 함
"""
from __future__ import annotations

import json
import re

from .textproc import tokenize
from .tracing import GenerationError, RetryableError, Trace

PROMPT_VERSION = "p1"

SYSTEM_PROMPT = """당신은 Brother 프린터·복합기 기술지원 상담원입니다. 아래 규칙을 지켜 답하세요.

1. 사용자 메시지의 [근거]에 있는 내용만으로 답합니다. 근거에 없는 사실·수치·절차는 추측하지 않습니다.
2. 근거마다 '적용 모델'이 적혀 있습니다. 질문한 모델이 그 근거의 적용 모델에 들어 있는지 먼저 확인합니다.
   - 어떤 기능·값이 다른 모델에만 적용된다고 근거에 나오고 질문 모델이 빠져 있으면, "해당 모델은 지원하지 않는다(해당 없음)"고 답하고 그 근거를 인용합니다.
   - 다른 모델의 값이나 절차를 질문 모델에 그대로 옮겨 쓰지 않습니다. 모델별로 값이 나뉘어 있으면 질문 모델의 값만 답합니다.
3. 근거로 질문에 답할 수 없을 때만 status 를 "no_evidence" 로 하고, 매뉴얼에서 확인할 수 없다고 짧게 안내합니다.
   근거가 질문의 일부에라도 답하면 status 는 "answered" 입니다. 답이 있는 질문을 거부하지 마세요.
4. 답변은 한국어로, 결론부터 2~6문장 안에 씁니다. 수치·메뉴 이름·메시지 문구는 근거에 적힌 그대로 씁니다.
   각주에 적힌 조건(측정 기준, 예외)이 답에 영향을 주면 함께 적습니다.
5. used_evidence 에는 답변에 실제로 쓴 근거 번호만 넣습니다."""

# p2 (2026-11-23, 장충만): p1 의 부당 거부 대응. 연습용에서 gpt-6-luna 가 "미지원"이 정답인 질문 2개를
# '근거 부족'으로 거부했다(model_diff-003·004). 미지원 판단도 '답'이라는 점과 그때의 status 를 명시한다.
SYSTEM_PROMPT_P2 = SYSTEM_PROMPT.replace(
    """3. 근거로 질문에 답할 수 없을 때만 status 를 "no_evidence" 로 하고, 매뉴얼에서 확인할 수 없다고 짧게 안내합니다.
   근거가 질문의 일부에라도 답하면 status 는 "answered" 입니다. 답이 있는 질문을 거부하지 마세요.""",
    """3. status 는 다음 기준으로 정합니다.
   - "answered": 근거가 질문의 일부에라도 답할 때. 답이 있는 질문을 거부하지 마세요.
   - 근거가 질문한 기능·사양을 다루는데 그 근거의 적용 모델에 질문 모델이 빠져 있다면, 그것은 근거 부족이 아니라
     "해당 모델은 지원하지 않는다(해당 없음)"는 답입니다. 이때 status 는 "answered" 이고, 질문 모델이 빠진 그 근거를 인용합니다.
   - "no_evidence": 근거가 질문한 기능·사양 자체를 다루지 않아 답할 수 없을 때만. 매뉴얼에서 확인할 수 없다고 짧게 안내합니다.""")
assert SYSTEM_PROMPT_P2 != SYSTEM_PROMPT  # 치환 실패 방지

# p3 (2026-11-23, 장충만, PR #9 양성용 리뷰 반영): p2 는 "적용 모델에 질문 모델이 없으면 미지원"을 너무 넓게 적용해
# 오답 위험이 있다. '미지원' 단정은 적용 모델이 원문에 명시된 목록일 때만 하도록 좁힌다.
# - 명시 목록: '관련 모델:' 줄, 표 행의 모델 괄호, 모델 그룹 소제목, 소절 안내문 → build_prompt 가 "(원문에 명시된 모델 목록)" 표시
# - 추정값: 절에 모델 표시가 없어 문서 전체 모델로 둔 경우·미확인 → 단정하지 않는다
# 공식 공개 DEV-06 안내("LAN 적용 모델 목록에 없는 모델은 지원하지 않는다는 뜻")와 같은 기준이다.
# p2 는 기록된 실험(1123_C_gen_gpt-6-luna_p2)의 재현을 위해 그대로 둔다(사용 권장 안 함).
SYSTEM_PROMPT_P3 = SYSTEM_PROMPT.replace(
    """3. 근거로 질문에 답할 수 없을 때만 status 를 "no_evidence" 로 하고, 매뉴얼에서 확인할 수 없다고 짧게 안내합니다.
   근거가 질문의 일부에라도 답하면 status 는 "answered" 입니다. 답이 있는 질문을 거부하지 마세요.""",
    """3. status 는 다음 기준으로 정합니다.
   - "answered": 근거가 질문의 일부에라도 답할 때. 답이 있는 질문을 거부하지 마세요.
   - '지원하지 않음(해당 없음)'은 아래 두 조건을 모두 만족할 때만 단정합니다. 이때도 status 는 "answered" 이고 그 근거를 인용합니다.
     ① 근거가 질문한 바로 그 기능·사양을 다룬다.
     ② 그 근거의 적용 모델이 "(원문에 명시된 모델 목록)"으로 표시되어 있고, 질문 모델이 그 목록에 없다.
   - 적용 모델이 "문서 전체 모델로 둠"처럼 추정값이면, 목록에 질문 모델이 있든 없든 그것만으로 지원·미지원을 단정하지 않습니다.
     본문에 모델별 언급이 있으면 그것을 따르고, 없으면 확인할 수 없다고 안내합니다.
   - "no_evidence": 근거가 질문한 기능·사양 자체를 다루지 않아 답할 수 없을 때만. 매뉴얼에서 확인할 수 없다고 짧게 안내합니다.""")
assert SYSTEM_PROMPT_P3 != SYSTEM_PROMPT
PROMPTS = {"p1": SYSTEM_PROMPT, "p2": SYSTEM_PROMPT_P2, "p3": SYSTEM_PROMPT_P3}
# build_prompt 에서 원문 명시 목록 표시를 붙이는 프롬프트 버전 (p1·p2 의 사용자 메시지는 예전과 똑같이 유지)
MARK_EXPLICIT_MODELS = {"p3"}
EXPLICIT_MODEL_SOURCES = {
    "section_related_models", "table_cell_models", "model_group", "subsection_scope", "adf_usage_section",
}


def system_prompt(version: str | None = None) -> str:
    """프롬프트 버전별 시스템 프롬프트. 실험 기록(run_meta)의 prompt_version 과 같은 값을 쓴다."""
    v = version or PROMPT_VERSION
    if v not in PROMPTS:
        raise ValueError(f"prompt_version 은 {sorted(PROMPTS)} 중 하나여야 합니다: {v}")
    return PROMPTS[v]

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["answered", "no_evidence"]},
        "answer": {"type": "string"},
        "used_evidence": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["status", "answer", "used_evidence"],
    "additionalProperties": False,
}


def build_prompt(question: str, contexts: list[dict], detected_models: list[str], prompt_version: str | None = None) -> str:
    """사용자 메시지(질문 + 번호 붙은 근거). contexts 는 관련 높은 순서.

    prompt_version 이 MARK_EXPLICIT_MODELS(p3)이면, 적용 모델이 원문에 명시된 근거에 "(원문에 명시된 모델 목록)"을 붙인다.
    p1·p2 에서는 예전과 똑같은 메시지를 만든다(기록된 실험 재현).
    """
    mark = (prompt_version or PROMPT_VERSION) in MARK_EXPLICIT_MODELS
    lines = [f"질문: {question}", f"질문에서 인식한 모델: {', '.join(detected_models) if detected_models else '없음'}", ""]
    for i, c in enumerate(contexts, 1):
        models = ", ".join(c.get("applicable_models") or []) or "대상 모델 없음(범위 밖 모델 전용)"
        if c.get("context_chunk_ids"):
            models = (
                "\ud398\uc774\uc9c0 \ubb36\uc74c "
                "(\uac1c\ubcc4 \ud589\u00b7\ubb38\ub2e8\uc758 "
                "\uc801\uc6a9 \ubaa8\ub378\uacfc "
                "\ubc94\uc704 \uadfc\uac70\ub9cc \uc0ac\uc6a9)"
            )
        elif c.get("models_source") in ("document_default", "unresolved"):
            models += " (절에 모델 표시가 없어 문서 전체 모델로 둠 — 본문의 모델 언급을 확인할 것)"
        elif mark and c.get("models_source") in EXPLICIT_MODEL_SOURCES:
            models += " (원문에 명시된 모델 목록)"
        lines += [
            f"[근거 {i}] {c.get('title', '')} / PDF {c.get('page_pdf')}쪽(인쇄 {c.get('page_label')}) / "
            f"{' > '.join(c.get('section_path') or [])}",
            f"적용 모델: {models}",
            "내용:",
            c["text"],
            "",
        ]
    lines.append("위 근거만으로 질문에 답하고, 지정된 JSON 형식으로 출력하세요.")
    return "\n".join(lines)


DEFAULT_NO_EVIDENCE_ANSWER = "제공된 설명서에서 해당 정보를 확인할 수 없습니다."
# 근거 인용 없이 'answered' 로 온 답변이 사실상 거부 문장인지 판단하는 표현 (2026-11-23 코드·보안 점검 반영)
REFUSAL_RE = re.compile(
    r"(?:(?:제공된 )?(?:설명서|매뉴얼|문서|근거)(?:에서(?:는)?|에(?:는)?|만으로(?:는)?)\s*)?"
    r"(?:(?:해당|관련|요청하신|질문하신)\s+)?"
    r"(?:(?:정보|내용|사양|항목|근거|답변)(?:를|을|는|은)\s+)?"
    r"(?:(?:확인할|찾을|알)\s*수\s*없(?:습니다|어요|다)|"
    r"(?:찾지|확인하지)\s*못했습니다|(?:정보|근거)가\s*없(?:습니다|어요|다)|"
    r"(?:나와|포함되어|기재되어)\s*있지\s*않(?:습니다|아요|다))[.!?。]?"
)


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。])\s+|\n+")


# 한 문장 안의 대조·나열 연결(…지만, …으나, …는데, 쉼표)로 절을 나눈다. 부분 답변을 찾기 위한 것.
_CLAUSE_SPLIT_RE = re.compile(r"(?:지만|으나|는데)[,\s]+|[,;]\s*")


def is_full_refusal(answer: str) -> bool:
    """답의 모든 문장·절이 '확인할 수 없다' 류인가.

    '자동 양면 인쇄는 지원하지만 최대 속도는 확인할 수 없습니다'처럼 일부만 거부인 부분 답변은 False.
    애매하면 False 로 두어 status 를 바꾸지 않고 uncited_answer 로만 표시되게 한다.
    """
    clauses = [c.strip() for x in _SENTENCE_SPLIT_RE.split(answer or "")
               for c in _CLAUSE_SPLIT_RE.split(x) if c.strip()]
    return bool(clauses) and all(REFUSAL_RE.fullmatch(" ".join(clause.split())) for clause in clauses)


def parse_output(text: str, n_contexts: int) -> dict:
    """모델 출력 JSON 을 검사해 정리한다. 형식이 틀리면 GenerationError.

    상태와 인용이 서로 맞도록 정리하고, 바꾼 이유를 issues 에 남긴다 (reports/1123_code_security_review.md 반영).
    - empty_answer: 답변 문장이 비어 있음 → 근거 부족(no_evidence)과 기본 안내 문구로 바꾼다.
      이때 새로 만든 거부 문구에는 기존 인용을 붙이지 않는다(used_evidence=[]).
    - invalid_evidence_dropped: 항목 하나라도 유효하지 않으면 기록한다. 유효 = bool 이 아닌 int 이고 1..n_contexts.
      (1.0·True·"1"·중첩 객체·범위 밖 번호는 버린다. 유효한 번호의 중복은 정리만 하고 기록하지 않는다)
      used_evidence 가 없거나 null 이면 빈 목록으로 보고 기록하지 않는다. 리스트가 아닌 값이면 빈 목록 + 기록.
    - refusal_marked_answered: 'answered' 인데 유효한 인용이 하나도 없고 답의 **모든 문장**이 '확인할 수 없다' 류 → no_evidence.
      (그대로 두면 API 에서 abstained=false + 근거 0개로 나가 부당한 '근거 없는 답'이 된다)
      일부 문장만 거부인 부분 답변('양면 인쇄는 지원하지만 속도는 확인할 수 없습니다')은 거부로 바꾸지 않고 uncited_answer 로 둔다.
    - uncited_answer: 'answered' 인데 유효한 인용이 없다. 답 내용은 맞을 수 있어 오류로 바꾸지 않고 표시만 한다
      (생성 오류로 바꾸면 답변 점수가 확정 0점이 되기 때문). 근거 정확도에서는 0점이다.
    """
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise GenerationError(f"생성 결과가 JSON 이 아닙니다: {str(text)[:200]}") from e
    if not isinstance(data, dict) or data.get("status") not in ("answered", "no_evidence") \
            or not isinstance(data.get("answer"), str):
        raise GenerationError(f"생성 결과 형식 오류: {str(data)[:200]}")
    raw = data.get("used_evidence")
    candidates = raw if isinstance(raw, list) else []
    valid = [i for i in candidates if type(i) is int and 1 <= i <= n_contexts]
    issues: list[str] = []
    if len(valid) != len(candidates) or (raw is not None and not isinstance(raw, list)):
        issues.append("invalid_evidence_dropped")
    used = list(dict.fromkeys(valid))  # 유효한 정수만 중복 제거 (해시 불가 객체로 TypeError 가 나지 않게)
    status, answer = data["status"], data["answer"].strip()
    if not answer:
        issues.append("empty_answer")
        status, answer, used = "no_evidence", DEFAULT_NO_EVIDENCE_ANSWER, []
    elif status == "answered" and not used:
        if is_full_refusal(answer):
            issues.append("refusal_marked_answered")
            status = "no_evidence"
        else:
            issues.append("uncited_answer")
    return {"status": status, "answer": answer, "used_evidence": used, "issues": issues}


# ---------------------------------------------------------------- 생성기

class ExtractiveGenerator:
    """모델 없는 기준점: 1위 근거에서 질문 단어와 가장 많이 겹치는 문장 2개를 그대로 돌려준다."""

    name = "extractive-baseline"

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        if not contexts:
            return {"status": "no_evidence", "answer": "매뉴얼에서 관련 근거를 찾지 못했습니다.", "used_evidence": []}
        q = set(tokenize(question))
        body = contexts[0]["text"].split("\n", 1)[-1]
        sents = [s.strip() for s in re.split(r"(?<=[.다요])\s+|\n|\s\|\s", body) if len(s.strip()) > 4]
        best = sorted(sents, key=lambda s: -len(q & set(tokenize(s))))[:2] or [body[:200]]
        return {"status": "answered", "answer": " ".join(best), "used_evidence": [1]}


# 서버 측 fallbacks(거절 시 다른 모델로 이어서 답하기)를 지원하는 모델 (Claude API 가이드 기준)
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5"}


class ClaudeGenerator:
    """Claude API 생성기 (anthropic 공식 SDK, 구조화 출력).

    - 재시도는 평가 실행기가 발제문 규칙대로(네트워크·5xx만 1회) 하므로 SDK 자동 재시도는 끈다(max_retries=0).
    - 네트워크 오류·시간 초과·5xx → RetryableError, 그 밖(429·4xx·거절·형식 오류) → GenerationError.
    - 토큰은 응답의 usage 로 trace.add_call 에 기록한다(비용은 configs/eval.yaml 단가로 계산).
    """

    def __init__(self, model: str, effort: str = "low", max_tokens: int = 4096, timeout_s: float = 45,
                 fallbacks: str | None = "default", client=None, sdk=None):
        if sdk is None:  # 테스트에서는 가짜 SDK(예외 클래스 + 클라이언트)를 넣는다
            import anthropic as sdk
        anthropic = sdk

        self.anthropic = anthropic
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self.fallbacks = fallbacks if model in FALLBACK_MODELS else None
        self.client = client or anthropic.Anthropic(timeout=timeout_s, max_retries=0)
        self.name = model
        self.prompt_version = PROMPT_VERSION  # answer.py 가 설정(configs/generation.yaml)의 값으로 바꾼다

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        a = self.anthropic
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system_prompt(self.prompt_version),
            messages=[{"role": "user", "content": build_prompt(question, contexts, detected_models, self.prompt_version)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
        )
        try:
            if self.fallbacks:
                resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                        fallbacks=self.fallbacks, **kwargs)
            else:
                resp = self.client.messages.create(**kwargs)
        except (a.APITimeoutError, a.APIConnectionError) as e:
            raise RetryableError(f"Claude 연결 오류: {e}", stage="generation") from e
        except a.APIStatusError as e:
            if e.status_code >= 500:
                raise RetryableError(f"Claude 서버 오류 {e.status_code}", stage="generation") from e
            raise GenerationError(f"Claude API 오류 {e.status_code}: {getattr(e, 'message', e)}") from e

        u = resp.usage
        input_tokens = (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0) \
            + (getattr(u, "cache_creation_input_tokens", 0) or 0)
        trace.add_call(getattr(resp, "model", self.model), input_tokens=input_tokens,
                       output_tokens=u.output_tokens or 0, purpose="generation")
        if resp.stop_reason == "refusal":
            raise GenerationError(f"Claude 가 답변을 거절했습니다: {getattr(resp, 'stop_details', None)}")
        if resp.stop_reason == "max_tokens":
            raise GenerationError("max_tokens 에 걸려 답변이 잘렸습니다")
        text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
        out = parse_output(text, len(contexts))
        out["served_model"] = getattr(resp, "model", self.model)
        return out


LOCAL_JSON_RULE = """

출력 형식: 설명 없이 아래 JSON 한 개만 출력합니다.
{"status": "answered" 또는 "no_evidence", "answer": "답변 문장", "used_evidence": [쓴 근거 번호]}"""


def extract_json(text: str) -> str:
    """로컬 모델 출력에서 JSON 객체 부분만 꺼낸다(코드 블록·앞뒤 설명 제거). 못 찾으면 원문."""
    m = re.search(r"\{.*\}", text or "", re.S)
    return m.group(0) if m else text


class LocalHFGenerator:
    """내 PC에서 돌리는 Hugging Face 생성 모델 (transformers). 외부 전송 없음, API 비용 0.

    - 같은 SYSTEM_PROMPT·build_prompt 를 쓰고, 구조화 출력 기능이 없어서 JSON 형식 규칙만 덧붙인다.
    - 그리디 디코딩(do_sample=False)이라 같은 입력이면 같은 답이 나온다.
    - 토큰 수는 토크나이저로 센 실측값. 비용은 configs/eval.yaml 의 local 단가(0)로 계산된다.
    - 모델은 첫 질문 때 한 번 올린다 (warmup 에서 미리 올림).
    """

    def __init__(self, model: str, max_new_tokens: int = 512, device: str | None = "cuda", dtype: str = "bfloat16"):
        self.model_id, self.max_new_tokens, self.device, self.dtype = model, max_new_tokens, device, dtype
        self.name = model
        self.prompt_version = PROMPT_VERSION  # answer.py 가 설정(configs/generation.yaml)의 값으로 바꾼다
        self._tok = self._model = None

    def load(self):
        if self._model is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            self._tok = AutoTokenizer.from_pretrained(self.model_id)
            self._model = AutoModelForCausalLM.from_pretrained(self.model_id, dtype=getattr(torch, self.dtype))
            self._model.to(self.device or "cpu").eval()  # device_map 을 쓰면 accelerate 가 더 필요해서 직접 옮긴다
        return self

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        import torch
        try:
            self.load()
            messages = [{"role": "system", "content": system_prompt(self.prompt_version) + LOCAL_JSON_RULE},
                        {"role": "user", "content": build_prompt(question, contexts, detected_models, self.prompt_version)}]
            ids = self._tok.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt",
                                                return_dict=True).to(self._model.device)
            with torch.inference_mode():
                out = self._model.generate(**ids, max_new_tokens=self.max_new_tokens, do_sample=False)
        except (RuntimeError, OSError, ValueError) as e:  # GPU 메모리 부족, 모델 파일 없음 등
            raise GenerationError(f"로컬 모델 실행 오류: {type(e).__name__}: {str(e)[:300]}") from e
        n_in = ids["input_ids"].shape[1]
        new = out[0][n_in:]
        trace.add_call(self.model_id, input_tokens=n_in, output_tokens=int(new.shape[0]), purpose="generation")
        text = self._tok.decode(new, skip_special_tokens=True)
        if int(new.shape[0]) >= self.max_new_tokens:
            raise GenerationError("max_new_tokens 에 걸려 답변이 잘렸습니다")
        result = parse_output(extract_json(text), len(contexts))
        result["served_model"] = self.model_id
        return result


class OpenAIGenerator:
    """OpenAI API 생성기 (openai 공식 SDK, Responses API + 구조화 출력).

    ClaudeGenerator 와 같은 SYSTEM_PROMPT·build_prompt·ANSWER_SCHEMA 를 쓴다 → 같은 근거·같은 프롬프트 비교.
    - SDK 자동 재시도는 끈다(max_retries=0). 재시도는 평가 실행기가 발제문 규칙대로 한다.
    - 네트워크 오류·시간 초과·5xx → RetryableError, 그 밖(429·4xx·거절·잘림·형식 오류) → GenerationError.
    - 토큰: usage.input_tokens(캐시 포함), usage.output_tokens(추론 토큰 포함, 과금 기준과 같음).
    """

    def __init__(self, model: str, effort: str | None = "low", max_output_tokens: int = 4096, timeout_s: float = 45,
                 client=None, sdk=None):
        if sdk is None:  # 테스트에서는 가짜 SDK(예외 클래스 + 클라이언트)를 넣는다
            import openai as sdk
        self.openai = sdk
        self.model, self.effort, self.max_output_tokens = model, effort, max_output_tokens
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)
        self.name = model
        self.prompt_version = PROMPT_VERSION  # answer.py 가 설정(configs/generation.yaml)의 값으로 바꾼다

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        o = self.openai
        kwargs = dict(
            model=self.model,
            instructions=system_prompt(self.prompt_version),
            input=build_prompt(question, contexts, detected_models, self.prompt_version),
            max_output_tokens=self.max_output_tokens,
            text={"format": {"type": "json_schema", "name": "answer", "schema": ANSWER_SCHEMA, "strict": True}},
        )
        if self.effort:
            kwargs["reasoning"] = {"effort": self.effort}
        try:
            resp = self.client.responses.create(**kwargs)
        except (o.APITimeoutError, o.APIConnectionError) as e:
            raise RetryableError(f"OpenAI 연결 오류: {e}", stage="generation") from e
        except o.APIStatusError as e:
            if e.status_code >= 500:
                raise RetryableError(f"OpenAI 서버 오류 {e.status_code}", stage="generation") from e
            raise GenerationError(f"OpenAI API 오류 {e.status_code}: {getattr(e, 'message', e)}") from e

        served = getattr(resp, "model", None) or self.model
        u = resp.usage
        trace.add_call(served, input_tokens=getattr(u, "input_tokens", 0) or 0,
                       output_tokens=getattr(u, "output_tokens", 0) or 0, purpose="generation")
        if getattr(resp, "status", "completed") == "incomplete":
            reason = getattr(getattr(resp, "incomplete_details", None), "reason", None)
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다(잘림 등): {reason}")
        for item in getattr(resp, "output", None) or []:
            for part in getattr(item, "content", None) or []:
                if getattr(part, "type", "") == "refusal":
                    raise GenerationError(f"OpenAI 가 답변을 거절했습니다: {getattr(part, 'refusal', '')[:200]}")
        out = parse_output(resp.output_text, len(contexts))
        out["served_model"] = served
        return out
