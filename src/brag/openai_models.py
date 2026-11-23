"""RAG League 공식 OpenAI 생성·임베딩 모델 어댑터.

생성 토큰은 Responses API가 반환한 usage만 Trace에 기록한다. 글자 수나
토크나이저로 추정하지 않는다. 임베딩 토큰은 리그 v2 응답의 생성 토큰 합계에
포함하지 않는다.
"""
from __future__ import annotations

from typing import Iterable

from .generate import ANSWER_SCHEMA, SYSTEM_PROMPT, build_prompt, parse_output
from .tracing import GenerationError, RetrievalError, RetryableError, Trace


# 2026-11-23 제안(생성 점검): 공식 경로에서만 p1 규칙 4·5 를 바꾸고, 규칙 번호 중복(5가 두 번)을 고친다.
# - 4: 질문 유형별 '빠짐없는 답'. 팀 채점(Claude 초안) 내부 50문항 p1 실행에서 잃은 6.5점 중 3.5점이 불완전 답변(0.5점)
#   7건(절차 4, 복합 1, 모델 구분 1, 사양 1)이었고, 팀 '미지원' 정답 요점 13개 중 10개가 '지원하는 대상 모델'도 요구한다.
# - 5: Evidence 채점은 누락·오인용이 0점이므로 답에 쓴 값이 적힌 근거를 빠짐없이, 쓰지 않은 근거는 빼고 적게 한다.
# 내부 경로(p1·p2·p3, brag.generate)의 메시지는 바꾸지 않는다. 실제 gpt-6-luna 비교는 미실행(키 있는 PC에서 A/B 필요).
_P1_RULE4 = """4. 답변은 한국어로, 결론부터 2~6문장 안에 씁니다. 수치·메뉴 이름·메시지 문구는 근거에 적힌 그대로 씁니다.
   각주에 적힌 조건(측정 기준, 예외)이 답에 영향을 주면 함께 적습니다."""
_OFFICIAL_RULE4 = """4. 답변은 한국어로, 결론부터 씁니다. 수치·메뉴 이름·메시지 문구는 근거에 적힌 그대로 씁니다.
   각주에 적힌 조건(측정 기준, 예외)이 답에 영향을 주면 함께 적습니다.
   - 값을 묻는 질문은 2~4문장으로 답합니다. 여러 모델·여러 항목(각각, 비교, A와 B)을 물으면 모델·항목마다 값을 따로 적습니다.
   - 방법·설정·오류 조치를 묻는 질문은 근거에 나온 단계를 빠짐없이 순서대로 번호를 붙여 적습니다(문장 수 제한 없음).
     원인이나 조치가 여러 개면 모두 적습니다.
   - 지원하지 않는다고 답할 때는 근거의 적용 모델 목록에서 그 기능을 지원하는 대상 모델도 함께 적습니다."""
_P1_RULE5 = """5. used_evidence 에는 답변에 실제로 쓴 근거 번호만 넣습니다."""
_OFFICIAL_RULE5 = """5. used_evidence 에는 답변에 쓴 수치·절차·모델 목록이 적힌 근거 번호를 빠짐없이 넣고, 쓰지 않은 근거 번호는 넣지 않습니다."""
assert _P1_RULE4 in SYSTEM_PROMPT and _P1_RULE5 in SYSTEM_PROMPT
# 7번(2026-11-23): context_mode=page 근거(쪽 단위 묶음, src/brag/context_builder.py)의 줄별 적용 모델 표시 설명.
OFFICIAL_SYSTEM_PROMPT = SYSTEM_PROMPT.replace(_P1_RULE4, _OFFICIAL_RULE4).replace(_P1_RULE5, _OFFICIAL_RULE5) + """

6. 모델별 기능 지원 여부를 비교할 때는 다음 우선순위를 지킵니다.
   - 적용 모델이 명시된 사양표를 가장 우선합니다('적용 모델' 줄에 '문서 전체 모델로 둠' 표시가 없으면 원문에 명시된 목록입니다).
     기능 행의 적용 모델 목록에 질문 모델이 빠져 있으면 그 모델은 해당 기능을 지원하지 않는 것으로 판단합니다.
   - '네트워크 기능이 있는 모델의 경우'처럼 조건이 붙은 설정 메뉴는 그 모델의 기능 지원을 확정하는 근거가 아닙니다.
   - 설정 메뉴와 모델별 사양표가 충돌하면 모델별 사양표를 따릅니다.

7. 근거 하나에 같은 PDF 쪽의 여러 행·문단이 함께 들어 있을 수 있습니다.
   - 줄 앞에 [적용 모델: …] 표시가 있으면 그 줄은 표시된 모델에만 해당합니다. 그 줄에서는 근거 머리의 '적용 모델'보다 이 표시를 따릅니다.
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
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)

    def _batch(self, texts: list[str]) -> Iterable[list[str]]:
        for start in range(0, len(texts), self.batch_size):
            yield texts[start:start + self.batch_size]

    def __call__(self, texts: list[str], timeout: float | None = None):
        """timeout: 이번 호출의 시간 제한(초). 생략하면 클라이언트 기본값(timeout_s)."""
        import numpy as np

        if not texts:
            return np.empty((0, 0), dtype="float32")
        per_call = {"timeout": timeout} if timeout is not None else {}
        rows: list[list[float]] = []
        for batch in self._batch(texts):
            try:
                response = self.client.embeddings.create(
                    model=self.model,
                    input=batch,
                    encoding_format="float",
                    **per_call,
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

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace,
                 timeout: float | None = None) -> dict:
        """timeout: 이번 호출의 시간 제한(초). 공식 서버는 요청 마감까지 남은 시간으로 줄여서 넘긴다."""
        per_call = {"timeout": timeout} if timeout is not None else {}
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=OFFICIAL_SYSTEM_PROMPT,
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
                **per_call,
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

        # 잘린 응답(incomplete)을 다시 묻지 않는다: 규칙상 재시도는 네트워크·5xx 1회뿐이다. 대신 한도(max_output_tokens,
        # 추론 토큰 포함)를 configs/official.yaml 에서 넉넉히 둔다. 잘린 이유는 로그용으로 오류 문장에 남긴다.
        status = getattr(response, "status", "completed")
        if status != "completed":
            reason = getattr(getattr(response, "incomplete_details", None), "reason", None)
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다: {status} ({reason})")
        output_text = getattr(response, "output_text", "")
        if not output_text:
            raise GenerationError("OpenAI 응답에 출력 텍스트가 없습니다(거절 또는 불완전 응답 가능)")
        parsed = parse_output(output_text, len(contexts))
        parsed["served_model"] = served_model
        return parsed
