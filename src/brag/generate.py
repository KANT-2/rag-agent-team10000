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


def build_prompt(question: str, contexts: list[dict], detected_models: list[str]) -> str:
    """사용자 메시지(질문 + 번호 붙은 근거). contexts 는 관련 높은 순서."""
    lines = [f"질문: {question}", f"질문에서 인식한 모델: {', '.join(detected_models) if detected_models else '없음'}", ""]
    for i, c in enumerate(contexts, 1):
        models = ", ".join(c.get("applicable_models") or []) or "대상 모델 없음(범위 밖 모델 전용)"
        if c.get("models_source") in ("document_default", "unresolved"):
            models += " (절에 모델 표시가 없어 문서 전체 모델로 둠 — 본문의 모델 언급을 확인할 것)"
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


def parse_output(text: str, n_contexts: int) -> dict:
    """모델 출력 JSON 을 검사해 정리한다. 형식이 틀리면 GenerationError."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise GenerationError(f"생성 결과가 JSON 이 아닙니다: {str(text)[:200]}") from e
    if data.get("status") not in ("answered", "no_evidence") or not isinstance(data.get("answer"), str):
        raise GenerationError(f"생성 결과 형식 오류: {str(data)[:200]}")
    used = [i for i in data.get("used_evidence") or [] if isinstance(i, int) and 1 <= i <= n_contexts]
    return {"status": data["status"], "answer": data["answer"].strip(), "used_evidence": list(dict.fromkeys(used))}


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

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        a = self.anthropic
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_prompt(question, contexts, detected_models)}],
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
