# 평가 결과 — 1123_C_luna_cache_cold

- 파이프라인: `brag.answer:answer` / 설정 해시 `33633742e242`
- git: `7f1b26cbf0d75e9b365a9a5ede9defd4c5bbdc86` (작업 트리 변경 있음: True)
- ⚠️ **역사적 실험 기록**: 실행 당시 커밋되지 않은 변경(작업 트리 변경 있음: True)과 PyMuPDF 2.1 조각(4,212개)으로 실행했다. 같은 커밋으로 완전히 재현할 수 없다. 팀 기준(PyMuPDF 1.26.7, 깨끗한 커밋) 재실행 결과는 `reports/1123_gen_model_compare.md` 참고 (2026-11-23 양성용 리뷰 반영)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T13:57:33+09:00 ~ 2026-11-23T13:59:37+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 50 / 채점 대기 43 (채점분 임시값 71.4%) |
| Evidence Accuracy | — | 거부 제외 정답형 43 / 채점 대기 43 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 96.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2483.2 / 2380.1 / 3152.5 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 72715 / 4331 / 77046 | 문항 평균 합계 1540.92, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3152.5 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 50 / 채점 대기 43 (채점분 임시값 71.4%) |
| Evidence Accuracy | — | 거부 제외 정답형 43 / 채점 대기 43 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 96.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2483.2 / 2380.1 / 3152.5 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 72715 / 4331 / 77046 | 문항 평균 합계 1540.92, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3152.5 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | — | — |  | 2806.5 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 | — | — |  | 2602.3 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 | — | — |  | 2288.1 | 1 |
| ext-spec-004 | extended | spec | answered | 2 | laser_ko:p625 | — | — |  | 2198.0 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p514 | — | — |  | 2622.3 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | — | — |  | 3005.5 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | — | — |  | 2337.5 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p379 | — | — |  | 2899.3 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 | — | — |  | 3269.9 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | — | — |  | 2382.2 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p64 | — | — |  | 2200.9 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 | — | — |  | 2588.6 | 1 |
| ext-model_diff-003 | extended | model_diff | no_evidence | 1 | — | 0.0 | — |  | 2447.6 | 1 |
| ext-model_diff-004 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 2268.1 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p99 laser_ko:p102 | — | — |  | 2060.6 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | — | — |  | 2775.3 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 | — | — |  | 4204.4 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 inkjet_ko:p459 | — | — |  | 2272.4 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 | — | — |  | 2803.7 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2037.7 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2338.7 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | inkjet_ko:p464 | 1.0 | — |  | 2246.6 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 3 | laser_ko:p99 | — | — |  | 2616.9 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 4 | inkjet_ko:p459 inkjet_ko:p47 | — | — |  | 2530.4 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 | — | — |  | 2306.4 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | — | — |  | 2215.8 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 | — | — |  | 2157.7 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | — | — |  | 2235.5 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p458 inkjet_ko:p64 | — | — |  | 2036.5 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 | — | — |  | 2560.9 | 1 |
| ext-spec-011 | extended | spec | answered | 2 | laser_ko:p623 | — | — |  | 2054.2 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 | — | — |  | 2348.7 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | — | — |  | 1847.7 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p172 laser_ko:p235 | — | — |  | 2536.5 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 | — | — |  | 2625.6 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | — | — |  | 2254.0 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p568 laser_ko:p553 | — | — |  | 3009.1 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 | — | — |  | 2686.3 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 | — | — |  | 2430.6 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p21 laser_ko:p628 | — | — |  | 2345.7 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 laser_ko:p136 | — | — |  | 2499.4 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p433 | — | — |  | 3500.8 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p626 laser_ko:p626 | — | — |  | 2617.2 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 | — | — |  | 1791.4 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | — | — |  | 2304.7 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 | — | — |  | 2378.0 | 1 |
| ext-complex-009 | extended | complex | answered | 1 | inkjet_ko:p61 inkjet_ko:p61 | — | — |  | 2215.2 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 | — | — |  | 2422.8 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2196.6 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2779.9 | 1 |
