"""질문 → 검색 → 답변의 진입점 answer(question, trace).  담당: 장충만 (임시)

평가 실행기와 화면이 모두 이 함수를 부른다.
    python scripts/run_eval.py --questions <파일> --pipeline brag.answer:answer
함수 모양과 오류 규칙은 src/brag/tracing.py 맨 위 설명을 따른다.

지금 구현된 것
- 질문에서 모델명 인식 (brag.models)
- 범위 밖 모델만 물으면 근거 없음으로 안내
- 검색·생성이 아직 없으면 RetrievalError 를 내서 평가에서 'retrieval_error'로 기록되게 함

구현할 것
- 검색 연결 (brag.retrieval): 질문 모델의 문서·적용 모델로 거르기, A/B/C 선택
- 생성 연결: 근거 3~5개, 관련 높은 것을 맨 앞에(Lost in the Middle), 실제 받은 근거만 인용
- 근거 부족 판단(정답형 거부는 오답이므로 너무 엄격하지 않게), 캐싱 또는 쿼리 리라이트
"""
from __future__ import annotations

from .models import detect_models
from .tracing import RetrievalError, Trace

CONFIG = {"retriever": "none", "generator": "none", "prompt_version": "none"}  # 실험 설정 (로그에 해시로 남음)


def answer(question: dict, trace: Trace) -> dict:
    text = question["question"]
    found = detect_models(text)   # 평가 정답의 target_models 는 쓰지 않는다 (실제 사용자는 질문 문장만 준다)

    if found["out_of_scope"] and not found["targets"]:
        return {
            "status": "no_evidence",
            "answer": (f"{', '.join(found['out_of_scope'])}은(는) 이 프로젝트의 대상 모델이 아니어서 답할 수 없습니다. "
                       "대상 모델: 잉크젯 DCP-T530DW/T730DW/T830DW/T835DW, MFC-T930DW, "
                       "레이저 HL-L2464DW, DCP-L2605DW/L2640DW, MFC-L2805DW/L2885DW."),
            "citations": [],
            "meta": {"detected_models": found, **CONFIG},
        }

    # TODO(검색 담당): retrieval 연결 후 trace.retrieval 에 후보·순위·점수를 넣는다.
    # TODO(생성 담당): 생성 연결 후 trace.add_call(...) 로 토큰을 기록하고 답변·인용을 돌려준다.
    raise RetrievalError("검색기가 아직 연결되지 않았습니다 (src/brag/answer.py TODO)")
