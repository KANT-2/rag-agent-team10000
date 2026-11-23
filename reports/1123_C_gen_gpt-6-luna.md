# 평가 결과 — 1123_C_gen_gpt-6-luna

- 파이프라인: `brag.answer:answer` / 설정 해시 `4a88f5818133`
- git: `4100c578bf12be9168716abdc7bf623c5c4eda17` (작업 트리 변경 있음: True)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T13:03:55+09:00 ~ 2026-11-23T13:06:05+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 87.0% | 전체 50 / 채점 대기 0 (채점분 임시값 87.0%) |
| Evidence Accuracy | 95.3% | 거부 제외 정답형 43 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 96.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2603.0 / 2397.2 / 3559.5 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 72715 / 4450 / 77165 | 문항 평균 합계 1543.3, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3559.5 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 87.0% | 전체 50 / 채점 대기 0 (채점분 임시값 87.0%) |
| Evidence Accuracy | 95.3% | 거부 제외 정답형 43 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 96.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2603.0 / 2397.2 / 3559.5 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 72715 / 4450 / 77165 | 문항 평균 합계 1543.3, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3559.5 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | 1.0 | 1.0 |  | 3379.7 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 | 1.0 | 1.0 |  | 2690.2 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 | 1.0 | 1.0 |  | 2301.8 | 1 |
| ext-spec-004 | extended | spec | answered | 2 | laser_ko:p625 | 0.5 | 1.0 |  | 2920.2 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p514 | 1.0 | 1.0 |  | 2564.5 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | 1.0 | 1.0 |  | 3131.1 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | 0.5 | 1.0 |  | 2312.4 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p379 | 0.5 | 1.0 |  | 3149.9 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 | 1.0 | 1.0 |  | 3412.5 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | 1.0 | 1.0 |  | 2989.3 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p458 | 0.0 | 0.0 |  | 5045.1 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 2337.2 | 1 |
| ext-model_diff-003 | extended | model_diff | no_evidence | 1 | — | 0.0 | — |  | 2425.5 | 1 |
| ext-model_diff-004 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 2020.0 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p99 laser_ko:p102 | 1.0 | 1.0 |  | 2425.4 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 2365.5 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 | 0.5 | 0.5 |  | 2409.8 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 | 1.0 | 1.0 |  | 3531.6 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 2656.8 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2106.9 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2047.2 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | inkjet_ko:p464 | 1.0 | — |  | 3140.5 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 3 | laser_ko:p99 | 1.0 | 1.0 |  | 3686.4 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 4 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p47 | 0.5 | 0.5 |  | 3109.3 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 | 0.5 | 1.0 |  | 2750.5 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 1890.8 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2308.3 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 1802.9 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p458 inkjet_ko:p64 | 1.0 | 1.0 |  | 2170.5 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 2384.6 | 1 |
| ext-spec-011 | extended | spec | answered | 2 | laser_ko:p623 | 1.0 | 1.0 |  | 2138.1 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 | 1.0 | 1.0 |  | 2024.9 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 2256.8 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p173 laser_ko:p172 laser_ko:p235 | 1.0 | 1.0 |  | 3582.3 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 | 1.0 | 1.0 |  | 2371.3 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | 1.0 | 1.0 |  | 2356.2 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p568 laser_ko:p553 | 1.0 | 1.0 |  | 3190.3 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 | 0.5 | 1.0 |  | 2362.9 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 | 1.0 | 1.0 |  | 2807.4 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p21 laser_ko:p628 | 1.0 | 1.0 |  | 2700.5 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 | 1.0 | 1.0 |  | 2263.7 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p433 | 1.0 | 1.0 |  | 2018.7 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p626 laser_ko:p626 | 1.0 | 1.0 |  | 2553.1 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 | 1.0 | 1.0 |  | 2077.2 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 2752.6 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 | 1.0 | 1.0 |  | 2491.0 | 1 |
| ext-complex-009 | extended | complex | answered | 1 | inkjet_ko:p61 inkjet_ko:p61 | 1.0 | 1.0 |  | 2133.2 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2167.9 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2143.2 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2292.8 | 1 |
