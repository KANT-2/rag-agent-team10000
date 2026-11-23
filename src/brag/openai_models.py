"""RAG League 공식 OpenAI 생성·임베딩 모델 어댑터.

생성 토큰은 Responses API가 반환한 usage만 Trace에 기록한다. 글자 수나
토크나이저로 추정하지 않는다. 임베딩 토큰은 리그 v2 응답의 생성 토큰 합계에
포함하지 않는다.
"""
from __future__ import annotations

from typing import Iterable

from .generate import ANSWER_SCHEMA, SYSTEM_PROMPT, build_prompt, parse_output
from .tracing import GenerationError, RetrievalError, RetryableError, Trace


class OpenAIEmbedder:
    """text-embedding-3-small 배치 임베더. 반환 벡터는 float32 numpy 배열이다."""

    def __init__(self, model: str, batch_size: int = 128, timeout_s: float = 45, client=None, sdk=None):
        if sdk is None:
            import openai as sdk
        self.sdk = sdk
        self.model = model
        self.batch_size = batch_size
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
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=SYSTEM_PROMPT,
                input=build_prompt(question, contexts, detected_models),
                reasoning={"effort": self.reasoning_effort},
                max_output_tokens=self.max_output_tokens,
                store=False,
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

        usage = response.usage
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        served_model = getattr(response, "model", self.model)
        trace.add_call(served_model, input_tokens, output_tokens, purpose="generation", measured=True)

        if getattr(response, "status", "completed") != "completed":
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다: {getattr(response, 'status', None)}")
        output_text = getattr(response, "output_text", "")
        if not output_text:
            raise GenerationError("OpenAI 응답에 출력 텍스트가 없습니다(거절 또는 불완전 응답 가능)")
        parsed = parse_output(output_text, len(contexts))
        parsed["served_model"] = served_model
        return parsed
