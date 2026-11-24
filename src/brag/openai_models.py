"""RAG League 공식 OpenAI 생성·임베딩 모델 어댑터.

생성 토큰은 Responses API가 반환한 usage만 Trace에 기록한다. 글자 수나
토크나이저로 추정하지 않는다. 임베딩 토큰은 리그 v2 응답의 생성 토큰 합계에
포함하지 않는다.
"""
from __future__ import annotations

import re
from typing import Iterable

from .generate import ANSWER_SCHEMA, DEFAULT_NO_EVIDENCE_ANSWER, build_prompt, parse_output
from .request_budget import request_timeout_kwargs
from .support_scope import explicit_feature_scope
from .tracing import GenerationError, RetrievalError, RetryableError, Trace


RETRYABLE_HTTP_STATUS = {500, 502, 503, 504}
TRAILING_REFERENCE = re.compile(
    r"[ \t]*(?:\[근거\s+\d+(?:\s*[,·]\s*\d+)*\]|\(근거\s+\d+(?:\s*[,·]\s*\d+)*\)|【\d+】)"
    r"(?=[ \t]*(?:[.,!?。]|$))", re.MULTILINE,
)
IMMEDIATE_REQUEST = re.compile(r"(?:바로|즉시|곧바로)[^?？\n]{0,40}(?:[아어해]도\s*되|할\s*수\s*있)")
WAIT_BEFORE_ACTION = re.compile(
    r"\d+\s*(?:초|분|시간)(?:\s*(?:정도|이상))?\s*(?:"
    r"(?:기다린|대기한|경과)\s*(?:뒤|후|다음)|기다렸다가|대기했다가|지나면|후에?)"
)
LEADING_YES = re.compile(r"^(?:네|예)[.,]\s*")

OFFICIAL_SYSTEM_PROMPT = """당신은 Brother 프린터·복합기 기술지원 상담원입니다.
1. [근거]에 있는 사실만 한국어로 답합니다. 행 앞의 [적용 모델]이나 셀의 괄호 속 모델 제한은 그 행에만 적용합니다. [범위 근거: 문서 기본값]·[범위 근거: 미확인]과 [설정표 대상 모델]은 개별 기능 지원 목록이 아닙니다.
2. 질문한 기능과 일치하고 [범위 근거: 원문 명시]인 적용 모델 목록이 있으면 비교하는 모든 기종의 포함 여부로 지원·미지원을 확정합니다. 목록에서 빠진 모델은 미지원입니다. 조건이 붙은 설정 메뉴나 운영 체제 요구 사항만으로 지원을 판단하지 않습니다. 미지원 기능의 메뉴도 사용할 수 없다고 설명합니다.
3. 요청한 항목을 하나라도 실제로 답했거나 미지원이 확인되면 "answered"입니다. 대체 방법과 원래 기능의 지원 여부에는 각각 근거를 연결합니다. 실시간 기기 설정값이나 사용자 기록은 매뉴얼의 기본값·확인 방법과 구별합니다. 요청한 정보가 모두 확인되지 않으면 관련 안내나 확인 방법은 생략하고 "no_evidence"와 빈 used_evidence를 반환합니다. 근거 번호는 used_evidence에만 넣습니다.
4. 질문에 필요한 정보만 답합니다. 요청한 동작과 측정 항목을 표 제목·행 이름과 대조하고, 급지 가능 길이와 실제 스캔 길이처럼 다른 수치를 구분합니다. 답변은 실제 결론이나 첫 조치로 시작합니다. 메뉴 경로를 설명할 때는 원문에 있는 첫 진입 메뉴나 버튼부터 마지막 대상 메뉴와 실행 버튼까지 순서대로 표시합니다. 조작 대상과 방향이 모호하면 확인되는 동작까지만 안내합니다."""
MANUAL_FACT_SYSTEM_PROMPT = (
    "Brother 설명서의 근거로 질문에 답합니다. 초안이 근거와 일치하면 해당 문장만 "
    '반환하고 status는 "answered", used_evidence는 [1]로 설정합니다. '
    '원문으로 확인할 수 없으면 "no_evidence"와 빈 근거를 반환합니다.'
)


def build_official_prompt(question: str, contexts: list[dict], detected_models: list[str]) -> str:
    scope = []
    confirmed = []
    for number, context in enumerate(contexts, 1):
        if context.get("confirmed_fact"):
            confirmed.append(f"[근거 {number}] {context['confirmed_fact']}")
        models = explicit_feature_scope(context)
        if models is None:
            continue
        missing = [model for model in detected_models if model not in models]
        if missing:
            title = next(iter((context.get("cells") or {}).values()), None) or context.get("section_title")
            label = f" (행·절: {title})" if title else ""
            scope.append(f"[근거 {number}] 검색된 원문 행·소절의 모델 목록에 없음: {', '.join(missing)}{label}")
    prompt = build_prompt(question, contexts, detected_models, prompt_version="p3")
    if scope:
        prompt += "\n\n모델별 정보 (질문한 기능과 같은 행·소절에만 적용)\n" + "\n".join(scope)
    if confirmed:
        prompt += ("\n\n표에서 확인한 질문 항목과 근거를 포함하고 나머지 요청에도 답하세요.\n"
                   + "\n".join(confirmed))
    return prompt


class OpenAIEmbedder:
    """text-embedding-3-small 배치 임베더. 반환 벡터는 float32 numpy 배열이다."""

    def __init__(self, model: str, batch_size: int = 128, timeout_s: float = 45, client=None, sdk=None):
        if sdk is None:
            import openai as sdk
        self.sdk = sdk
        self.model = model
        self.batch_size = batch_size
        self.timeout_s = timeout_s
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)

    def _batch(self, texts: list[str]) -> Iterable[list[str]]:
        for start in range(0, len(texts), self.batch_size):
            yield texts[start:start + self.batch_size]

    def __call__(self, texts: list[str], *, timeout: float | None = None):
        import numpy as np

        if not texts:
            return np.empty((0, 0), dtype="float32")
        rows: list[list[float]] = []
        for batch in self._batch(texts):
            limit = min(self.timeout_s, timeout) if timeout is not None else self.timeout_s
            options = request_timeout_kwargs(limit)
            if timeout is not None and not options:
                options = {"timeout": limit}
            try:
                response = self.client.embeddings.create(
                    model=self.model,
                    input=batch,
                    encoding_format="float",
                    **options,
                )
            except (self.sdk.APITimeoutError, self.sdk.APIConnectionError) as exc:
                raise RetryableError(f"OpenAI 임베딩 연결 오류: {exc}", stage="retrieval") from exc
            except self.sdk.APIStatusError as exc:
                if exc.status_code in RETRYABLE_HTTP_STATUS:
                    raise RetryableError(f"OpenAI 임베딩 서버 오류 {exc.status_code}", stage="retrieval") from exc
                raise RetrievalError(f"OpenAI 임베딩 API 오류 {exc.status_code}") from exc
            ordered = sorted(response.data, key=lambda item: item.index)
            rows.extend(item.embedding for item in ordered)
        matrix = np.asarray(rows, dtype="float32")
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.maximum(norms, 1e-12)


class OpenAIResponseGenerator:
    """gpt-6-luna Responses API 구조화 출력 생성기."""

    def __init__(self, model: str, reasoning_effort: str = "low", max_output_tokens: int = 1200,
                 timeout_s: float = 45, client=None, sdk=None):
        if sdk is None:
            import openai as sdk
        self.sdk = sdk
        self.model = self.name = model
        self.reasoning_effort = reasoning_effort
        self.max_output_tokens = max_output_tokens
        self.timeout_s = timeout_s
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        prepared = contexts[0].get("prepared_answer") if len(contexts) == 1 else None
        if prepared:
            context = contexts[0]
            prompt = f"질문: {question}\n[근거 1] {context['text']}\n답변 초안: {prepared}"
            instructions = MANUAL_FACT_SYSTEM_PROMPT
        else:
            prompt = build_official_prompt(question, contexts, detected_models)
            instructions = OFFICIAL_SYSTEM_PROMPT
        timeout = trace.call_timeout(self.timeout_s)
        timeout = request_timeout_kwargs(timeout).get("timeout", timeout)
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=instructions,
                input=prompt,
                reasoning={"effort": self.reasoning_effort},
                max_output_tokens=self.max_output_tokens,
                store=False,
                timeout=timeout,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "brother_rag_answer",
                        "strict": True,
                        "schema": ANSWER_SCHEMA,
                    }
                },
            )
        except (self.sdk.APITimeoutError, self.sdk.APIConnectionError) as exc:
            raise RetryableError(f"OpenAI 생성 연결 오류: {exc}", stage="generation") from exc
        except self.sdk.APIStatusError as exc:
            if exc.status_code in RETRYABLE_HTTP_STATUS:
                raise RetryableError(f"OpenAI 생성 서버 오류 {exc.status_code}", stage="generation") from exc
            raise GenerationError(f"OpenAI 생성 API 오류 {exc.status_code}") from exc

        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "input_tokens", None)
        output_tokens = getattr(usage, "output_tokens", None)
        if type(input_tokens) is not int or input_tokens <= 0 or type(output_tokens) is not int or output_tokens < 0:
            raise GenerationError("OpenAI 응답에 유효한 입력·출력 사용량이 없습니다.")
        served_model = getattr(response, "model", self.model)
        trace.add_call(served_model, input_tokens, output_tokens, purpose="generation", measured=True)

        if getattr(response, "status", "completed") != "completed":
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다: {getattr(response, 'status', None)}")
        output_text = getattr(response, "output_text", "")
        if not output_text:
            raise GenerationError("OpenAI 응답에 출력 텍스트가 없습니다(거절 또는 불완전 응답 가능)")
        parsed = parse_output(output_text, len(contexts))
        answer = TRAILING_REFERENCE.sub("", parsed["answer"]).strip()
        if (parsed["status"] == "answered" and IMMEDIATE_REQUEST.search(question)
                and WAIT_BEFORE_ACTION.search(answer) and not re.search(r"[?？]\s*\S", question)):
            answer = LEADING_YES.sub("", answer)
        if not answer:
            parsed.update(status="no_evidence", answer=DEFAULT_NO_EVIDENCE_ANSWER, used_evidence=[])
            parsed["issues"].append("inline_evidence_only")
        else:
            parsed["answer"] = answer
        parsed["served_model"] = served_model
        return parsed
