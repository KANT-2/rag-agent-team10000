# 평가 결과 — 1123_C_gen_qwen25-3b

- 파이프라인: `brag.answer:answer` / 설정 해시 `32c7efebeca8`
- git: `4100c578bf12be9168716abdc7bf623c5c4eda17` (작업 트리 변경 있음: True)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T13:44:06+09:00 ~ 2026-11-23T13:47:14+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 54.0% | 전체 50 / 채점 대기 0 (채점분 임시값 54.0%) |
| Evidence Accuracy | 67.4% | 거부 제외 정답형 43 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 88.0% | 전체 50 |
| 근거 없음 거부율 | 20.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 3762.1 / 3459.5 / 6426.9 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 47, 'no_evidence': 3} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 85765 / 4215 / 89980 | 문항 평균 합계 1799.6, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 6426.9 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 54.0% | 전체 50 / 채점 대기 0 (채점분 임시값 54.0%) |
| Evidence Accuracy | 67.4% | 거부 제외 정답형 43 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 88.0% | 전체 50 |
| 근거 없음 거부율 | 20.0% | 근거 없음 5 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 3762.1 / 3459.5 / 6426.9 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 47, 'no_evidence': 3} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 85765 / 4215 / 89980 | 문항 평균 합계 1799.6, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 6426.9 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | 1.0 | 1.0 |  | 4291.7 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 inkjet_ko:p299 inkjet_ko:p439 inkjet_ko:p299 | 1.0 | 1.0 |  | 5572.0 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 laser_ko:p624 | 1.0 | 1.0 |  | 2450.4 | 1 |
| ext-spec-004 | extended | spec | answered | 2 | laser_ko:p625 laser_ko:p39 | 0.0 | 0.0 |  | 3290.3 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p443 laser_ko:p514 | 1.0 | 1.0 |  | 2991.2 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | 1.0 | 1.0 |  | 8837.0 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | 0.5 | 1.0 |  | 3449.0 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p379 inkjet_ko:p398 | 0.5 | 0.5 |  | 7206.1 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 laser_ko:p145 | 0.5 | 0.5 |  | 6128.0 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | 1.0 | 1.0 |  | 3992.3 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p458 | 0.0 | 0.0 |  | 3699.4 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 inkjet_ko:p61 | 1.0 | 1.0 |  | 3704.5 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 inkjet_ko:p99 | 0.0 | 0.0 |  | 4419.0 | 1 |
| ext-model_diff-004 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 2104.2 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p611 laser_ko:p611 laser_ko:p99 laser_ko:p102 | 0.0 | 0.5 |  | 3398.1 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 0.5 | 0.5 |  | 3988.0 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 laser_ko:p630 | 0.0 | 0.0 |  | 4241.9 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 inkjet_ko:p459 inkjet_ko:p64 | 0.5 | 1.0 |  | 3386.1 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 inkjet_ko:p61 | 0.5 | 0.5 |  | 4382.3 | 1 |
| ext-no_evidence-001 | extended | no_evidence | answered | — | inkjet_ko:p413 | 0.0 | — |  | 2171.8 | 1 |
| ext-no_evidence-002 | extended | no_evidence | answered | — | laser_ko:p627 laser_ko:p627 laser_ko:p626 laser_ko:p626 | 0.0 | — |  | 2927.5 | 1 |
| ext-no_evidence-003 | extended | no_evidence | answered | — | inkjet_ko:p464 | 0.0 | — |  | 3611.7 | 1 |
| ext-mswap-001 | extended | model_diff | no_evidence | 3 | — | 0.0 | — |  | 1658.7 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 4 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 inkjet_ko:p47 | 0.0 | 0.0 |  | 5456.1 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 laser_ko:p443 | 0.5 | 1.0 |  | 3039.5 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2434.4 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 | 0.0 | 0.5 |  | 4215.0 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 2457.4 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p64 inkjet_ko:p458 | 1.0 | 1.0 |  | 2455.2 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 laser_ko:p626 | 1.0 | 1.0 |  | 2989.2 | 1 |
| ext-spec-011 | extended | spec | answered | 2 | laser_ko:p623 | 1.0 | 1.0 |  | 2633.1 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 2486.0 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 2311.1 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p173 laser_ko:p172 laser_ko:p235 laser_ko:p481 | 1.0 | 1.0 |  | 5472.3 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p297 | 1.0 | 1.0 |  | 6671.5 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | 0.0 | 0.0 |  | 3195.2 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p554 laser_ko:p568 laser_ko:p553 | 0.5 | 1.0 |  | 5010.2 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 | 0.5 | 1.0 |  | 4774.9 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 | 1.0 | 0.5 |  | 3438.4 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p591 laser_ko:p21 | 0.5 | 0.5 |  | 2946.4 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 laser_ko:p135 laser_ko:p136 laser_ko:p136 | 1.0 | 1.0 |  | 4333.5 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p462 inkjet_ko:p433 | 0.0 | 0.0 |  | 2134.0 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p158 laser_ko:p626 laser_ko:p626 laser_ko:p554 | 0.0 | 0.0 |  | 3568.9 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 inkjet_ko:p461 | 0.0 | 0.0 |  | 3443.5 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 4833.3 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 laser_ko:p622 | 0.5 | 0.5 |  | 4409.4 | 1 |
| ext-complex-009 | extended | complex | answered | 1 | inkjet_ko:p61 inkjet_ko:p459 inkjet_ko:p459 | 0.5 | 0.5 |  | 3470.0 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 laser_ko:p554 | 1.0 | 1.0 |  | 3695.3 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1699.7 | 1 |
| ext-no_evidence-005 | extended | no_evidence | answered | — | laser_ko:p230 | 0.0 | — |  | 2628.9 | 1 |
