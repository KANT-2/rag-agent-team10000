# 평가 결과 — 1123_C_luna_cache_cold_clean

- 파이프라인: `brag.answer:answer` / 설정 해시 `ff0cede12dcc`
- git: `b03380952b833b888eb91075601149af4f7562dd` (작업 트리 변경 있음: False)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T16:08:50+09:00 ~ 2026-11-23T16:11:03+09:00, 제한 60초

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
| 지연 평균 / P50 / P95 | 2668.7 / 2582.3 / 3715.8 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 69638 / 4385 / 74023 | 문항 평균 합계 1480.46, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3715.8 ms |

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
| 지연 평균 / P50 / P95 | 2668.7 / 2582.3 / 3715.8 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 43, 'no_evidence': 7} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 69638 / 4385 / 74023 | 문항 평균 합계 1480.46, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3715.8 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | — | — |  | 4293.0 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 | — | — |  | 2523.7 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 | — | — |  | 2370.0 | 1 |
| ext-spec-004 | extended | spec | answered | 1 | laser_ko:p625 | — | — |  | 2362.1 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p514 | — | — |  | 2648.6 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | — | — |  | 3208.8 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | — | — |  | 2810.7 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p379 | — | — |  | 3188.3 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 | — | — |  | 3118.9 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | — | — |  | 2698.6 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p148 inkjet_ko:p458 | — | — |  | 3991.5 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 | — | — |  | 2686.7 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 inkjet_ko:p99 inkjet_ko:p101 | — | — |  | 2434.8 | 1 |
| ext-model_diff-004 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 2175.6 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p99 laser_ko:p102 | — | — |  | 2642.2 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | — | — |  | 3378.9 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 | — | — |  | 2552.4 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 | — | — |  | 2435.6 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 | — | — |  | 2834.0 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2050.3 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2073.1 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2325.1 | 1 |
| ext-mswap-001 | extended | model_diff | no_evidence | 3 | laser_ko:p99 | 0.0 | — |  | 2505.3 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p47 | — | — |  | 2737.0 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 | — | — |  | 2451.1 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | — | — |  | 2403.1 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 | — | — |  | 2529.4 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | — | — |  | 2101.4 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p458 | — | — |  | 2032.0 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 | — | — |  | 2388.9 | 1 |
| ext-spec-011 | extended | spec | answered | 1 | laser_ko:p623 | — | — |  | 2490.3 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p425 inkjet_ko:p459 inkjet_ko:p425 | — | — |  | 2191.4 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | — | — |  | 2300.2 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p172 laser_ko:p235 | — | — |  | 2526.3 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 | — | — |  | 2648.4 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | — | — |  | 2607.1 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p568 laser_ko:p553 | — | — |  | 2870.2 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 | — | — |  | 2697.0 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 | — | — |  | 3033.2 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p21 laser_ko:p628 | — | — |  | 2631.8 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 laser_ko:p136 laser_ko:p135 | — | — |  | 2557.6 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p462 inkjet_ko:p433 | — | — |  | 2796.4 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p626 laser_ko:p626 | — | — |  | 2671.1 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 | — | — |  | 2254.9 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 | — | — |  | 2890.0 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 | — | — |  | 3028.5 | 1 |
| ext-complex-009 | extended | complex | answered | 3 | inkjet_ko:p61 inkjet_ko:p61 | — | — |  | 2074.8 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 | — | — |  | 2758.4 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2241.4 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 4213.7 | 1 |
