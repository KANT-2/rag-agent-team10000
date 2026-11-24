"""RAG League 공식 OpenAI 생성·임베딩 모델 어댑터.

생성 토큰은 Responses API가 반환한 usage만 Trace에 기록한다. 글자 수나
토크나이저로 추정하지 않는다. 임베딩 토큰은 리그 v2 응답의 생성 토큰 합계에
포함하지 않는다.
"""
from __future__ import annotations

from typing import Iterable

from .generate import ANSWER_SCHEMA, SYSTEM_PROMPT, build_prompt, parse_output
from .request_budget import request_timeout_kwargs
from .tracing import GenerationError, RetrievalError, RetryableError, Trace


# 6번(2026-11-23): context_mode=page 근거(쪽 단위 묶음, src/brag/context_builder.py)의 줄별 적용 모델 표시 설명.
OFFICIAL_SYSTEM_PROMPT = SYSTEM_PROMPT + """

5. 모델별 기능 지원 여부를 비교할 때는 다음 우선순위를 지킵니다.
   - 적용 모델이 명시된 사양표를 가장 우선합니다. 기능 행의 적용 모델 목록에 질문 모델이 빠져 있으면 그 모델은 해당 기능을 지원하지 않는 것으로 판단합니다.
   - '네트워크 기능이 있는 모델의 경우'처럼 조건이 붙은 설정 메뉴는 그 모델의 기능 지원을 확정하는 근거가 아닙니다.
   - 설정 메뉴와 모델별 사양표가 충돌하면 모델별 사양표를 따릅니다.

6. 근거 하나에 같은 PDF 쪽의 여러 행·문단이 함께 들어 있을 수 있습니다.
   - 줄 앞에 [적용 모델: …] 표시가 있으면 그 줄은 표시된 모델에만 해당합니다. 그 줄에서는 근거 머리의 '적용 모델'보다 이 표시를 따릅니다.
   - [범위 근거: 원문 명시 (...)]가 붙은 줄만 모델 지원·미지원의 확정 근거로 사용할 수 있습니다.
   - [범위 근거: 문서 기본값 (...)] 또는 [범위 근거: 미확인 (...)]은 검색 편의를 위한 범위이며, 그 목록에 질문 모델이 있거나 없다는 이유만으로 지원·미지원을 단정하지 않습니다.
   - [설정표 대상 모델: …; 개별 기능 지원 목록 아님]은 설정 화면의 대상 범위일 뿐, 표 안의 각 기능 지원을 확정하는 목록이 아닙니다.
   - "(PDF N쪽에서 이어지는 표의 안내)"로 시작하는 줄은 앞쪽에서 이어지는 표의 적용 범위 안내입니다.
"""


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

    def __call__(self, texts: list[str]):
        import numpy as np

        if not texts:
            return np.empty((0, 0), dtype="float32")
        rows: list[list[float]] = []
        for batch in self._batch(texts):
            try:
                response = self.client.embeddings.create(
                    model=self.model,
                    input=batch,
                    encoding_format="float",
                    **request_timeout_kwargs(self.timeout_s),
                )
            except (self.sdk.APITimeoutError, self.sdk.APIConnectionError) as exc:
                raise RetryableError(f"OpenAI 임베딩 연결 오류: {exc}", stage="retrieval") from exc
            except self.sdk.APIStatusError as exc:
                if exc.status_code >= 500:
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
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=OFFICIAL_SYSTEM_PROMPT,
                input=build_prompt(question, contexts, detected_models),
                reasoning={"effort": self.reasoning_effort},
                max_output_tokens=self.max_output_tokens,
                store=False,
                **request_timeout_kwargs(self.timeout_s),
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
            if exc.status_code >= 500:
                raise RetryableError(f"OpenAI 생성 서버 오류 {exc.status_code}", stage="generation") from exc
            raise GenerationError(f"OpenAI 생성 API 오류 {exc.status_code}") from exc

        usage = getattr(response, "usage", None)
        if usage is None:
            raise GenerationError("OpenAI response usage is missing")

        input_tokens = getattr(usage, "input_tokens", None)
        output_tokens = getattr(usage, "output_tokens", None)

        for name, value in (
            ("input_tokens", input_tokens),
            ("output_tokens", output_tokens),
        ):
            if type(value) is not int or value < 0:
                raise GenerationError(f"Invalid OpenAI usage: {name}")

        served_model = getattr(response, "model", None)
        if not isinstance(served_model, str) or not served_model.strip():
            raise GenerationError("OpenAI response model is missing")

        trace.add_call(served_model, input_tokens, output_tokens, purpose="generation", measured=True)

        if getattr(response, "status", "completed") != "completed":
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다: {getattr(response, 'status', None)}")
        output_text = getattr(response, "output_text", "")
        if not output_text:
            raise GenerationError("OpenAI 응답에 출력 텍스트가 없습니다(거절 또는 불완전 응답 가능)")
        parsed = parse_output(output_text, len(contexts))
        parsed["served_model"] = served_model
        return parsed
