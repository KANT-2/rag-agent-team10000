"""RAG League 공식 OpenAI 생성·임베딩 모델 어댑터.

생성 토큰은 Responses API가 반환한 usage만 Trace에 기록한다. 글자 수나
토크나이저로 추정하지 않는다. 임베딩 토큰은 리그 v2 응답의 생성 토큰 합계에
포함하지 않는다.
"""
from __future__ import annotations

from .country_scope import mask_country_rows, masked_row_lines

import json
import re
from typing import Iterable

from .brochures import is_brochure
from .generate import (
    ANSWER_SCHEMA, DEFAULT_NO_EVIDENCE_ANSWER, EXPLICIT_MODEL_SOURCES, build_prompt, parse_output,
)
from .request_budget import request_timeout_kwargs
from .models import document_for, primary_document
from .support_scope import LABEL_MARKS_RE, explicit_feature_scope
from .tracing import GenerationError, RateLimitedError, RetrievalError, RetryableError, Trace


RETRYABLE_HTTP_STATUS = {500, 502, 503, 504}
# 질의 임베딩만(2026-11-27): 요청 한도 초과(429)도 5xx 처럼 일시 장애로 본다. OpenAIEmbedder 가 RetryableError 로 올려
# retrieve() 가 한 번 다시 부르고, 그래도 실패하면 키워드 검색으로 이어 간다. 생성은 위 집합 그대로다(429 는 GenerationError).
EMBEDDING_RETRYABLE_HTTP_STATUS = RETRYABLE_HTTP_STATUS | {429}
ERROR_CODE = re.compile(r"[a-z0-9_]{1,40}")


def http_error_reason(exc) -> str:
    """HTTP 오류로 실패한 호출의 기록 사유(trace·logs/usage_calls.jsonl 의 reason). 'HTTP <상태 코드>' 이고, 429 일 때만
    SDK 예외의 짧은 기계 코드(exc.code, 예: rate_limit_exceeded·insufficient_quota)를 괄호로 붙인다:
    'HTTP 429 (rate_limit_exceeded)'. 코드는 소문자·숫자·밑줄 1~40자일 때만 쓴다. 오류 메시지 본문과 헤더는 키나 조직 ID 가
    섞일 수 있어 기록하지 않는다."""
    reason = f"HTTP {exc.status_code}"
    code = getattr(exc, "code", None)
    if exc.status_code == 429 and isinstance(code, str) and ERROR_CODE.fullmatch(code):
        reason += f" ({code})"
    return reason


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
4. 질문에 필요한 정보만 답합니다. 요청한 동작과 측정 항목을 표 제목·행 이름과 대조하고, 급지 가능 길이와 실제 스캔 길이처럼 다른 수치를 구분합니다. 답변은 실제 결론이나 첫 조치로 시작합니다. 메뉴 경로를 설명할 때는 원문에 있는 첫 진입 메뉴나 버튼부터 마지막 대상 메뉴와 실행 버튼까지 순서대로 표시합니다. 조작 대상과 방향이 모호하면 확인되는 동작까지만 안내합니다.
5. 답은 짧게 쓰되 질문에 직접 필요한 핵심은 빠뜨리지 않습니다: 절차는 근거에 있는 모든 단계와 누르는 버튼·선택 항목(예: a/b 버튼, [예]/[아니요])을 순서대로, 값에는 붙은 조건·각주·예외를, 여러 모델을 물으면 각 모델의 값이나 지원 여부(미지원 포함)를 모두 적습니다. 근거가 다음 쪽으로 이어지면 이어지는 단계까지 포함합니다.
6. 질문이 일상 표현이거나 모델명이 없어도 [근거]에서 질문이 뜻하는 기능·항목을 찾아 답합니다. 모델명이 없으면 근거의 적용 모델을 보고 모든 대상 모델에 같으면 하나로, 모델마다 다르면 모델별로 나눠 답합니다. 모델명이 없다는 이유만으로 "no_evidence"로 답하지 않습니다. 여러 근거 중 질문에 직접 맞는 근거만 used_evidence에 넣습니다."""

# 고정 오답 분석(2026-11-24): 같은 이름·비슷한 값의 다른 항목을 고르는 오류가 대부분이었다.
DISAMBIGUATION_RULES = """
8. 같은 이름의 설정이나 비슷한 값이 여러 근거에 있으면 질문의 사용 위치(제품 제어판, 컴퓨터 소프트웨어·드라이버, 웹 기반 관리, 모바일 앱), 동작(송신·수신·스캔·급지·인쇄), 모드·상황이 근거의 절 경로·표 제목과 일치하는 근거만 씁니다. 급지 가능 길이와 스캔 길이, 작동과 보관처럼 측정 대상이 다른 값은 질문의 동작어와 같은 항목을 고릅니다. 일치하는 근거가 없으면 다른 위치의 내용을 섞어 답하지 않습니다.
9. 모델명이 없는 질문에서 기능의 적용 모델 목록이 있으면 목록에 있는 대상 모델과 같은 설명서의 목록에 없는 대상 모델을 나눠 밝힙니다.
[답 예시 5 — 같은 이름 구분] 질문: 번호를 다시 입력하라는 확인창은 어떤 설정에서 나옵니까? [근거 1] Home > 팩스 > 제어판 설정 > [다이얼 제한] … [근거 2] Home > PC-FAX > Windows > 주소록 > [다이얼 제한] 확인란: 키보드로 입력한 번호를 다시 입력하게 합니다.
좋은 답: 컴퓨터의 PC-FAX 화면에서 [다이얼 제한] 확인란을 선택하면, 키보드로 입력한 번호를 다시 입력하라는 확인창이 나옵니다. (질문의 '키보드로 입력'·'확인창'은 컴퓨터 화면이라 근거 2만 쓴다)"""

# 실험 11(2026-11-24) 채택: 고정 오답 평균 0.25→0.38(2회 모두 상승), 맞던 문항 유지 → 기본 프롬프트에 포함.
OFFICIAL_SYSTEM_PROMPT = OFFICIAL_SYSTEM_PROMPT + DISAMBIGUATION_RULES

MANUAL_FACT_SYSTEM_PROMPT = (
    "Brother 설명서의 근거로 질문에 답합니다. 초안이 근거와 일치하면 해당 문장만 "
    '반환하고 status는 "answered", used_evidence는 [1]로 설정합니다. '
    '원문으로 확인할 수 없으면 "no_evidence"와 빈 근거를 반환합니다.'
)
ANSWER_ITEMS_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                **ANSWER_SCHEMA,
                "properties": {"topic": {"type": "string"}, **ANSWER_SCHEMA["properties"]},
                "required": ["topic", *ANSWER_SCHEMA["required"]],
            },
        },
    },
    "required": ["items"],
    "additionalProperties": False,
}
ANSWER_ITEMS_INSTRUCTIONS = """
질문을 독립적으로 답할 수 있는 요청 항목으로 나눠 각각 items에 기록합니다. 단일 요청은 항목 하나입니다.
topic에는 무엇을 요청했는지만 짧게 적습니다. 요청에 직접 답하는 원문 근거가 있으면 해당 사실이나 메뉴를 answer에 쓰고
status를 "answered"로 지정하며, 바로 그 사실의 근거 번호를 used_evidence에 넣습니다.
같은 페이지에 있더라도 조건이나 각주는 그 항목의 행·단계에 직접 붙어 있을 때만 씁니다.
answer에는 해당 항목에 대한 근거 확인 사실만 쓰며, 다른 항목의 내용이나 확인 불가를 반복하지 않습니다.
실제값에 관한 근거가 없으면 확인 방법이나 기본값을 대신 쓰지 말고 그 항목의 status를 "no_evidence"로,
answer는 빈 문자열로, used_evidence는 빈 목록으로 둡니다. 모델·조건·범위가 원문에 없으면 해당 항목에 추정하지 않습니다.
원문으로 미지원이 확정되면 미지원도 답입니다. 어떤 항목을 답할 수 없어도 다른 항목의 사실과 근거를 모두 기록합니다."""


def _parse_answer_items(text: str, n_contexts: int) -> dict:
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise GenerationError("공식 항목별 답변이 JSON이 아닙니다.") from exc
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        raise GenerationError("공식 항목별 답변 목록이 비어 있거나 형식이 잘못되었습니다.")

    answered, unavailable, used_evidence, issues = [], [], [], []
    for item in items:
        if (not isinstance(item, dict) or item.get("status") not in ("answered", "no_evidence")
                or not isinstance(item.get("topic"), str) or not isinstance(item.get("answer"), str)
                or not isinstance(item.get("used_evidence"), list)):
            raise GenerationError("공식 항목별 답변 형식이 잘못되었습니다.")
        references = [i for i in item["used_evidence"] if type(i) is int and 1 <= i <= n_contexts]
        if len(references) != len(item["used_evidence"]):
            issues.append("invalid_evidence_dropped")
        answer = TRAILING_REFERENCE.sub("", item["answer"]).strip()
        topic = " ".join(item["topic"].split())
        if item["status"] == "answered" and answer and references:
            # 같은 짧은 답이어도 각 모델·요청과의 연결이 최종 답변에 남아야 한다.
            if len(items) > 1 and topic and topic.casefold() not in answer.casefold():
                answer = f"{topic} — {answer}"
            answered.append(answer)
            used_evidence.extend(references)
        else:
            if item["status"] == "answered":
                issues.append("uncited_or_empty_item_omitted")
            if topic:
                unavailable.append(f"'{topic}'에 관한 정보는 제공된 설명서에서 확인할 수 없습니다.")
    return {
        "status": "answered" if answered else "no_evidence",
        "answer": "\n".join(dict.fromkeys([*answered, *unavailable])) if answered else DEFAULT_NO_EVIDENCE_ANSWER,
        "used_evidence": list(dict.fromkeys(used_evidence)),
        "issues": list(dict.fromkeys(issues)),
        "item_count": len(items),
        "unavailable_items": list(dict.fromkeys(unavailable)),
    }


def _compact_prompt(question: str, contexts: list[dict], detected_models: list[str], *,
                    short_headers: bool = False) -> str:
    """Keep source text and numbered references, with shared page guidance once.

    short_headers(토큰 절약 A안): [근거 n] 머리의 절 경로 마지막 단계는, 근거 글의 첫 줄(조각 제목)이 같은 낱말로
    시작하면 뺀다. 뺀 말은 바로 다음 줄에 그대로 있다.
    """
    models = ", ".join(detected_models) if detected_models else "없음"
    lines = [f"질문: {question}", f"질문 모델: {models}"]
    if any(context.get("context_chunk_ids") for context in contexts):
        lines.append("페이지 묶음은 개별 행·문단의 적용 모델과 범위 근거만 사용합니다.")
    document_labels = {"laser_ko": "레이저", "inkjet_ko": "잉크젯",
                       "laser_qsg_ko": "레이저 빠른 설정 가이드", "inkjet_qsg_ko": "잉크젯 빠른 설정 가이드",
                       "laser_bro_ko": "레이저 브로슈어", "inkjet_bro_ko": "잉크젯 브로슈어"}   # 브로슈어: 2026-11-26
    for number, context in enumerate(contexts, 1):
        parts = (context.get("section_path") or [])[-2:]   # 절 경로는 마지막 두 단계만
        if short_headers and parts:
            first_line = (context.get("text") or "").split("\n", 1)[0]
            if first_line == parts[-1] or first_line.startswith(parts[-1] + " "):
                parts = parts[:-1]
        path = " > ".join(parts)
        doc = context.get("document_id") or ""
        header = f"[근거 {number}] {document_labels.get(doc, doc)} PDF {context.get('page_pdf')} {path}"
        lines.append(header.rstrip() if short_headers else header)
        if not context.get("context_chunk_ids"):
            scope = ", ".join(context.get("applicable_models") or []) or "대상 모델 없음(범위 밖 모델 전용)"
            if is_brochure(context):   # 청크 그대로 보내는 브로슈어 근거(2026-11-26): 모델을 제한하지 않는다
                scope += " (브로슈어 기재 모델, 다른 모델 미지원 근거 아님)"
            elif context.get("models_source") in {"document_default", "unresolved"}:
                scope += " (문서 기본 범위, 본문 모델 언급 확인)"
            elif context.get("models_source") in EXPLICIT_MODEL_SOURCES:
                scope += " (원문에 명시된 모델 목록)"
            lines.append(f"적용 모델: {scope}")
        lines.extend([context["text"], ""])
    lines.append("위 근거로만 지정된 JSON 형식으로 답하세요.")
    return "\n".join(lines)


def build_official_prompt(
    question: str, contexts: list[dict], detected_models: list[str], *, compact: bool = False,
    short_headers: bool = False, scope_crossref: bool = False,
) -> str:
    scope = []
    # scope_crossref(2026-11-26, generation.budget_prompt.scope_crossref): 한 근거의 모델 목록에 없는 모델이 다른 근거의
    # 명시 모델 목록에는 있으면 그 근거 번호를 알려 준다. 비교 질문에서 모델마다 다른 행(예: 수동 급지 슬롯 vs
    # 다용도 용지함)을 쓸 때 '목록에 없음'을 '미지원'으로 읽는 오답을 줄인다. 끄면 지금과 같은 글자.
    explicit = {number: explicit_feature_scope(context) for number, context in enumerate(contexts, 1)}
    for number, context in enumerate(contexts, 1):
        models = explicit[number]
        if models is None:
            continue
        # 다른 설명서(잉크젯↔레이저)의 절은 그 모델에 대해 아무것도 말하지 않는다. 같은 설명서 모델만 비교한다.
        # 빠른 설정 가이드는 같은 제품군 설명서로 본다(가이드 단계의 모델 목록도 그 제품군 모델에 대한 말이다).
        document = primary_document(context.get("document_id"))
        missing = [model for model in detected_models
                   if model not in models and (document is None or document_for(model) in {None, document})]
        if missing:
            cells = list((context.get("cells") or {}).values())
            title = next(iter(cells), None) or context.get("section_title")
            if context.get("scope_patch") == "feature_note":
                # 각주로 좁힌 행(retrieval.context_feature_note_scope)의 첫 칸은 여러 행의 묶음 이름일 수 있어, 값 칸을 뺀
                # 행 이름 칸을 모두(각주 번호 뺌) 쓴다. 그 행만 빠졌다는 뜻이 되게 한다.
                title = " | ".join(LABEL_MARKS_RE.sub("", cell).strip() for cell in cells[:-1] if cell) or title
            label = f" (행·절: {title})" if title else ""
            note = f"[근거 {number}] 검색된 원문 행·소절의 모델 목록에 없음: {', '.join(missing)}{label}"
            if scope_crossref:
                refs = []
                for model in missing:
                    others = [str(other) for other, found in explicit.items()
                              if other != number and found and model in found]
                    if others:
                        refs.append(f"{model}이(가) 명시된 다른 근거: {', '.join(others)}(질문 기능과 같은 행·절일 때만 그 근거를 씀)")
                if refs:
                    note += " — " + "; ".join(refs)
            scope.append(note)
    if compact:
        prompt = _compact_prompt(question, contexts, detected_models, short_headers=short_headers)
    else:
        prompt = build_prompt(question, contexts, detected_models, prompt_version="p3")
    if scope:
        prompt += "\n\n모델별 정보 (질문한 기능과 같은 행·소절에만 적용)\n" + "\n".join(scope)
    return prompt


BUDGET_SYSTEM_PROMPT = """Brother 설명서 기술지원. 한국어로 질문에서 요청한 사실만 답하세요.
질문의 모델·기능·동작·조건을 원문 행·단계와 맞추세요. 적용 모델 제한은 그 행·소절에만 적용합니다. 별도 제한이 없는 문서 공통 사양은 대상 기종에도 적용됩니다. 명시적 기능 범위에서 제외된 모델은 그 근거를 써서 미지원으로 답하세요.
절차에는 필요한 선택·확정 단계까지 포함하세요. 비교 답변의 answer에 각 모델명과 해당 값·지원 여부를 명시하세요. 여러 모델의 값이 같아도 어떤 모델들에 적용되는지 쓰세요.
허용·권장·기본 사양과 실제 설치·사용·운송 기록을 구분하세요. 매뉴얼 수치로 실제값을 대신 추정하지 마세요.
질문 기능을 다룬 근거가 [범위 근거: 원문 명시]이고 그 [적용 모델]에 질문 모델이 없으면, "그 모델은 해당 기능을 지원하지 않음"이 답입니다(answered, 그 근거 번호). 질문이 그 모델에 없는 기능을 전제하면 전제가 맞지 않다고 답하고 그 모델용 절차를 만들지 마세요. 적용 모델이 문서 기본값·미확인뿐이면 그것만으로 미지원을 단정하지 마세요. no_evidence는 질문 주제를 다룬 근거 자체가 없을 때만 씁니다."""

BUDGET_ITEM_INSTRUCTIONS = """
독립 요청마다 topic, status, answer, used_evidence를 반환하세요. 실제로 답하거나 미지원이 확인되면 answered와 직접 근거 번호를 쓰세요. 같은 근거로 여러 항목을 답할 수 있습니다.
근거 없는 항목은 no_evidence, 빈 answer, 빈 used_evidence로 기록하세요. 다른 항목에 근거가 있으면 해당 항목은 모두 답하세요. 본문에 인용 번호를 넣지 마세요."""

# 근거 없이 부르는 생성 호출(범위 밖 모델·실제 IP·공유기 암호 거부, 검색 결과 없음)은 answer() 가 정해진 거부 문장을 쓰고
# 출력은 버린다. generation.budget_prompt.minimal_no_context 를 켜면 이 한 줄만 보낸다(토큰 절약 A안).
NO_CONTEXT_SYSTEM_PROMPT = '근거가 없습니다. status는 "no_evidence", answer는 빈 문자열, used_evidence는 []로 반환하세요.'
# 답 빠짐 줄이기(2026-11-26 실험, generation.budget_prompt.complete_answers). 11/25 실제 API 실측에서 개발용 112문항의
# 반쪽 점수 대부분은 근거(검사어 포함)가 프롬프트에 있는데도 값의 조건·각주, 미지원일 때의 대체 방법, 둘째 요청을
# 빠뜨린 답이었다. 예전 공식 프롬프트 5번 규칙(값에 붙은 조건·각주·예외)을 budget 프롬프트에 한 줄로 되살린다.
BUDGET_COMPLETE_RULE = (
    "\n값에 붙은 조건·각주·측정 기준·권장 사항, 절차의 시작 전 확인과 실패 시 조치도 쓰고, 미지원이면 근거의 "
    "지원 모델·대체 방법도 쓰세요. 여러 요청은 모두 답하세요.")
# 제품 브로슈어 근거(2026-11-26, retrieval.include_brochure_documents)를 보낼 때만 budget 지시에 더하는 규칙.
# 실제 API로 시험하지 않은 문안이다(제안). 브로슈어 근거가 없는 요청에는 붙지 않으므로 끄면 지금과 같은 글자다.
BUDGET_BROCHURE_RULE = (
    "\n브로슈어 근거(머리에 '브로슈어')는 제품 소개 자료입니다. 질문이 브로슈어·카탈로그를 지정하면 브로슈어 값을 답하세요. "
    "지정하지 않았는데 설명서와 브로슈어 값이 다르면 설명서 값을 먼저 쓰고 '브로슈어 표기: …'를 덧붙이세요(같으면 한 번만). "
    "값에 붙은 '최대'·'약'·'~까지'와 각주의 측정 조건은 빼거나 바꾸지 말고 함께 쓰세요. 표의 모델 열 값이 소개 문구보다 "
    "우선합니다. 브로슈어 표에 모델이 없다는 것만으로 미지원이라고 하지 마세요.")
# '-' 칸 규칙(2026-11-27, generation.budget_prompt.brochure_dash_rule, 기본 꺼짐, 시험 중): 브로슈어 사양표의 칸이 '-'이면
# 그 모델에 그 기능이 없다고 답하게 한다. 표에 행 자체가 없는 경우는 단정하지 않는다(기존 규칙 그대로).
BUDGET_BROCHURE_DASH_RULE = (
    "\n브로슈어 사양표에서 질문 모델의 칸 값이 '-'이면 그 모델에는 그 기능이 없다는 뜻이므로 "
    "'해당 기능 없음(표에 -)'이라고 쓰세요. 표에 그 항목의 행 자체가 없으면 이 규칙을 쓰지 마세요.")
# generation.budget_prompt 의 키(모두 false 면 지금과 같은 글자를 보낸다).

BUDGET_PROMPT_OPTIONS = ("short_headers", "minimal_no_context", "complete_answers", "scope_crossref",
                         "brochure_dash_rule", "country_scope_filter")


class OpenAIEmbedder:
    """text-embedding-3-small 배치 임베더. 반환 벡터는 float32 numpy 배열이다."""

    # 출력 정규화를 바꾸면 벡터를 재사용하지 않도록 이 버전도 바꾼다.
    normalization = "l2-float32-v1"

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

    def __call__(self, texts: list[str], *, timeout: float | None = None, trace: Trace | None = None):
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
                if trace is not None:
                    trace.add_embedding_call(self.model, None, None, reason=f"연결·시간 초과: {type(exc).__name__}")
                raise RetryableError(f"OpenAI 임베딩 연결 오류: {exc}", stage="retrieval") from exc
            except self.sdk.APIStatusError as exc:
                if trace is not None:
                    trace.add_embedding_call(self.model, None, None, getattr(exc, "request_id", None),
                                             reason=http_error_reason(exc))
                if exc.status_code in EMBEDDING_RETRYABLE_HTTP_STATUS:
                    # 5xx 와 요청 한도 초과(429)는 일시 장애로 올린다. 그 밖의 4xx(잘못된 키·요청)는 RetrievalError 그대로다.
                    # 429 는 RetryableError 의 하위 클래스 RateLimitedError 다: 검색 안에서는 같게 다루고, 평가 실행기만
                    # 답 전체를 다시 하지 않는다(tracing.RateLimitedError).
                    if exc.status_code == 429:
                        raise RateLimitedError(f"OpenAI 임베딩 요청 한도 초과 {exc.status_code}", stage="retrieval") from exc
                    raise RetryableError(f"OpenAI 임베딩 서버 오류 {exc.status_code}", stage="retrieval") from exc
                raise RetrievalError(f"OpenAI 임베딩 API 오류 {exc.status_code}") from exc
            if trace is not None:
                usage = getattr(response, "usage", None)
                prompt_tokens = getattr(usage, "prompt_tokens", None)
                total_tokens = getattr(usage, "total_tokens", None)
                request_id = getattr(response, "_request_id", None)
                trace.add_embedding_call(
                    self.model,
                    prompt_tokens if type(prompt_tokens) is int else None,
                    total_tokens if type(total_tokens) is int else None,
                    request_id if isinstance(request_id, str) else None,
                    reason=None if type(total_tokens) is int else "응답에 usage 없음",
                )
            ordered = sorted(response.data, key=lambda item: item.index)
            rows.extend(item.embedding for item in ordered)
        matrix = np.asarray(rows, dtype="float32")
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.maximum(norms, 1e-12)


class OpenAIResponseGenerator:
    """gpt-6-luna Responses API 구조화 출력 생성기."""

    def __init__(self, model: str, reasoning_effort: str = "low", max_output_tokens: int = 1200,
                 timeout_s: float = 45, client=None, sdk=None, service_tier: str | None = None,
                 temperature: float | None = None, *, compact_context: bool = False,
                 budget_context: bool = False, prompt_options: dict | None = None):
        if sdk is None:
            import openai as sdk
        self.sdk = sdk
        self.model = self.name = model
        self.reasoning_effort = reasoning_effort
        self.max_output_tokens = max_output_tokens
        self.service_tier = service_tier  # None 이면 API 기본(standard). 'priority' 는 지연·단가가 다르다
        # temperature 는 reasoning_effort 가 none 일 때만 API가 받는다(2026-11-24 확인). 0 이면 답의 흔들림을 줄인다.
        self.temperature = temperature
        self.compact_context = compact_context
        self.budget_context = budget_context
        unknown = set(prompt_options or {}) - set(BUDGET_PROMPT_OPTIONS)
        if unknown:
            raise ValueError(f"generation.budget_prompt 에 없는 키: {sorted(unknown)}")
        # generation.budget_prompt(토큰 절약 A안)는 budget 프롬프트에서만 쓴다.
        self.prompt_options = dict(prompt_options or {}) if budget_context else {}
        self.timeout_s = timeout_s
        self.client = client or sdk.OpenAI(timeout=timeout_s, max_retries=0)

    def generate(self, question: str, contexts: list[dict], detected_models: list[str], trace: Trace) -> dict:
        prepared = contexts[0].get("prepared_answer") if len(contexts) == 1 else None
        item_output = bool(contexts) and not prepared
        masked_rows = {}
        if prepared:
            context = contexts[0]
            prompt = f"질문: {question}\n[근거 1] {context['text']}\n답변 초안: {prepared}"
            instructions = MANUAL_FACT_SYSTEM_PROMPT
        else:
            prompt_contexts = contexts
            if self.budget_context and self.prompt_options.get("country_scope_filter"):
                prompt_contexts = mask_country_rows(question, contexts, detected_models)
                for i, (before, after) in enumerate(zip(contexts, prompt_contexts), 1):
                    lines = masked_row_lines(before, after)
                    if lines:
                        masked_rows[i] = lines
            prompt = build_official_prompt(question, prompt_contexts, detected_models, compact=self.compact_context,
                                           short_headers=bool(self.prompt_options.get("short_headers")),
                                           scope_crossref=bool(self.prompt_options.get("scope_crossref")))
            system = BUDGET_SYSTEM_PROMPT if self.budget_context else OFFICIAL_SYSTEM_PROMPT
            if self.budget_context and contexts and self.prompt_options.get("complete_answers"):
                system += BUDGET_COMPLETE_RULE   # 근거 없는 거부 호출에는 붙이지 않는다(출력을 쓰지 않음)
            if self.budget_context and any(is_brochure(context) for context in contexts):
                system += BUDGET_BROCHURE_RULE   # 브로슈어 근거를 보낼 때만(2026-11-26)
                if self.prompt_options.get("brochure_dash_rule"):
                    system += BUDGET_BROCHURE_DASH_RULE
            items = BUDGET_ITEM_INSTRUCTIONS if self.budget_context else ANSWER_ITEMS_INSTRUCTIONS
            instructions = system + (items if item_output else "")
            if not contexts and self.prompt_options.get("minimal_no_context"):
                instructions = NO_CONTEXT_SYSTEM_PROMPT   # 출력은 answer() 가 버리고 정해진 거부 문장을 쓴다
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
                **({"service_tier": self.service_tier} if self.service_tier else {}),
                **({"temperature": self.temperature} if self.temperature is not None else {}),
                timeout=timeout,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "brother_rag_answer_items" if item_output else "brother_rag_answer",
                        "strict": True,
                        "schema": ANSWER_ITEMS_SCHEMA if item_output else ANSWER_SCHEMA,
                    }
                },
            )
        except (self.sdk.APITimeoutError, self.sdk.APIConnectionError) as exc:
            trace.add_failed_call(self.model, f"연결·시간 초과: {type(exc).__name__}")
            raise RetryableError(f"OpenAI 생성 연결 오류: {exc}", stage="generation") from exc
        except self.sdk.APIStatusError as exc:
            # 기록 사유만 429 에 짧은 코드를 붙인다(2026-11-27). 오류 종류는 그대로다(429 는 아래 GenerationError).
            trace.add_failed_call(self.model, http_error_reason(exc), getattr(exc, "request_id", None))
            if exc.status_code in RETRYABLE_HTTP_STATUS:
                raise RetryableError(f"OpenAI 생성 서버 오류 {exc.status_code}", stage="generation") from exc
            raise GenerationError(f"OpenAI 생성 API 오류 {exc.status_code}") from exc

        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "input_tokens", None)
        output_tokens = getattr(usage, "output_tokens", None)
        http_request_id = getattr(response, "_request_id", None)
        if not isinstance(http_request_id, str):
            http_request_id = None
        if type(input_tokens) is not int or input_tokens <= 0 or type(output_tokens) is not int or output_tokens < 0:
            trace.add_failed_call(self.model, "응답에 유효한 usage 없음", http_request_id)
            raise GenerationError("OpenAI 응답에 유효한 입력·출력 사용량이 없습니다.")
        served_model = getattr(response, "model", self.model)
        response_id = getattr(response, "id", None)
        trace.add_call(served_model, input_tokens, output_tokens, purpose="generation", measured=True,
                       request_id=http_request_id, response_id=response_id if isinstance(response_id, str) else None)

        if getattr(response, "status", "completed") != "completed":
            raise GenerationError(f"OpenAI 응답이 완료되지 않았습니다: {getattr(response, 'status', None)}")
        output_text = getattr(response, "output_text", "")
        if not output_text:
            raise GenerationError("OpenAI 응답에 출력 텍스트가 없습니다(거절 또는 불완전 응답 가능)")
        parsed = (_parse_answer_items(output_text, len(contexts)) if item_output
                  else parse_output(output_text, len(contexts)))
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
        if masked_rows:
            # Internal metadata: original rows actually masked, in prompt numbering.
            parsed["country_scope_masked_evidence"] = list(masked_rows)
            parsed["country_scope_masked_rows"] = masked_rows
        return parsed
