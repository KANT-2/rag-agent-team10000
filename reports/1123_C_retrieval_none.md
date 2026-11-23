# 평가 결과 — 1123_C_retrieval_none

- 파이프라인: `brag.answer:answer` / 설정 해시 `76299099cdda`
- git: `4100c578bf12be9168716abdc7bf623c5c4eda17` (작업 트리 변경 있음: True)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T13:03:26+09:00 ~ 2026-11-23T13:03:38+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 50 / 채점 대기 45 (채점분 임시값 0.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 45 / 채점 대기 45 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 90.0% | 전체 50 |
| 근거 없음 거부율 | 0.0% | 근거 없음 5 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 237.3 / 253.9 / 279.9 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 50} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 0 / 0 / 0 | 문항 평균 합계 0.0, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0  | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 279.9 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 50 / 채점 대기 45 (채점분 임시값 0.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 45 / 채점 대기 45 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 90.0% | 전체 50 |
| 근거 없음 거부율 | 0.0% | 근거 없음 5 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 237.3 / 253.9 / 279.9 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 50} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 0 / 0 / 0 | 문항 평균 합계 0.0, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0  | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 279.9 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 inkjet_ko:p166 | — | — |  | 276.6 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 inkjet_ko:p299 inkjet_ko:p439 | — | — |  | 248.4 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 laser_ko:p52 laser_ko:p624 | — | — |  | 260.7 | 1 |
| ext-spec-004 | extended | spec | answered | 2 | laser_ko:p445 laser_ko:p625 laser_ko:p39 | — | — |  | 261.9 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p443 laser_ko:p514 laser_ko:p528 | — | — |  | 254.9 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 inkjet_ko:p297 inkjet_ko:p298 | — | — |  | 290.9 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 laser_ko:p446 | — | — |  | 265.4 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p379 | — | — |  | 259.1 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 laser_ko:p145 laser_ko:p132 | — | — |  | 279.5 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 laser_ko:p445 | — | — |  | 176.4 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p64 inkjet_ko:p64 inkjet_ko:p458 | — | — |  | 263.1 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 | — | — |  | 253.4 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 inkjet_ko:p99 inkjet_ko:p101 | — | — |  | 205.6 | 1 |
| ext-model_diff-004 | extended | model_diff | answered | — | laser_ko:p495 laser_ko:p286 laser_ko:p298 | — | — |  | 203.6 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p611 laser_ko:p611 laser_ko:p99 | — | — |  | 153.5 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 laser_ko:p627 | — | — |  | 265.4 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 | — | — |  | 242.0 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 inkjet_ko:p459 inkjet_ko:p64 | — | — |  | 191.4 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 | — | — |  | 280.2 | 1 |
| ext-no_evidence-001 | extended | no_evidence | answered | — | inkjet_ko:p413 inkjet_ko:p398 inkjet_ko:p298 | 0.0 | — |  | 256.4 | 1 |
| ext-no_evidence-002 | extended | no_evidence | answered | — | laser_ko:p627 laser_ko:p627 laser_ko:p626 | 0.0 | — |  | 261.4 | 1 |
| ext-no_evidence-003 | extended | no_evidence | answered | — | inkjet_ko:p464 inkjet_ko:p372 inkjet_ko:p299 | 0.0 | — |  | 254.4 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 3 | laser_ko:p611 laser_ko:p611 laser_ko:p99 | — | — |  | 156.0 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 4 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 | — | — |  | 246.5 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 laser_ko:p443 laser_ko:p446 | — | — |  | 263.7 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 laser_ko:p622 laser_ko:p443 | — | — |  | 266.1 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 laser_ko:p627 laser_ko:p544 | — | — |  | 226.1 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 inkjet_ko:p457 | — | — |  | 187.4 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p64 inkjet_ko:p458 inkjet_ko:p64 | — | — |  | 190.4 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 laser_ko:p626 laser_ko:p554 | — | — |  | 238.3 | 1 |
| ext-spec-011 | extended | spec | answered | 2 | laser_ko:p630 laser_ko:p623 laser_ko:p630 | — | — |  | 255.6 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 inkjet_ko:p425 | — | — |  | 178.9 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 laser_ko:p143 laser_ko:p146 | — | — |  | 255.8 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p173 laser_ko:p172 laser_ko:p235 | — | — |  | 208.8 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p255 | — | — |  | 249.0 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 laser_ko:p445 laser_ko:p444 | — | — |  | 242.8 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p554 laser_ko:p445 laser_ko:p568 | — | — |  | 239.7 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 inkjet_ko:p153 | — | — |  | 260.2 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 laser_ko:p443 | — | — |  | 208.6 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p591 laser_ko:p387 laser_ko:p21 | — | — |  | 235.4 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 laser_ko:p135 laser_ko:p136 | — | — |  | 178.8 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p462 inkjet_ko:p258 inkjet_ko:p250 | — | — |  | 236.9 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p158 laser_ko:p626 laser_ko:p626 | — | — |  | 274.8 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 inkjet_ko:p461 inkjet_ko:p157 | — | — |  | 184.4 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 laser_ko:p627 | — | — |  | 267.9 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 laser_ko:p622 laser_ko:p622 | — | — |  | 263.2 | 1 |
| ext-complex-009 | extended | complex | answered | 1 | inkjet_ko:p61 inkjet_ko:p459 inkjet_ko:p459 | — | — |  | 274.4 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 laser_ko:p16 laser_ko:p554 | — | — |  | 290.1 | 1 |
| ext-no_evidence-004 | extended | no_evidence | answered | — | laser_ko:p289 laser_ko:p289 laser_ko:p289 | 0.0 | — |  | 116.7 | 1 |
| ext-no_evidence-005 | extended | no_evidence | answered | — | laser_ko:p230 laser_ko:p557 laser_ko:p444 | 0.0 | — |  | 262.8 | 1 |
