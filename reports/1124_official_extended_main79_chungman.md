# 평가 결과 — 1124_official_extended_main79_chungman

- 파이프라인: `brag.official_pipeline:answer` / 설정 해시 `60d458f6e1d1`
- git: `79baed98df9188bf5b48f0a6fd07e90cb0bfa5da` (작업 트리 변경 있음: True)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-24T16:46:58+09:00 ~ 2026-11-24T16:48:45+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 96.0% | 전체 50 / 채점 대기 0 (채점분 임시값 96.0%) |
| Evidence Accuracy | 100.0% | 거부 제외 정답형 44 / 채점 대기 0 |
| Hit@5 | 100.0% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 98.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 근거 없음 문항 오응답률 | 0.0% | 근거 없음 5 |
| 부당 거부 | 1 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2146.9 / 2085.5 / 3144.7 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 44, 'no_evidence': 6} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 146392 / 5152 / 151544 | 문항 평균 합계 3030.88, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0003 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3144.7 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 96.0% | 전체 50 / 채점 대기 0 (채점분 임시값 96.0%) |
| Evidence Accuracy | 100.0% | 거부 제외 정답형 44 / 채점 대기 0 |
| Hit@5 | 100.0% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 98.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 근거 없음 문항 오응답률 | 0.0% | 근거 없음 5 |
| 부당 거부 | 1 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2146.9 / 2085.5 / 3144.7 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 44, 'no_evidence': 6} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 146392 / 5152 / 151544 | 문항 평균 합계 3030.88, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0003 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3144.7 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | 1 | inkjet_ko:p460 inkjet_ko:p195 inkjet_ko:p192 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 | 1.0 | 1.0 |  | 3375.0 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 inkjet_ko:p464 inkjet_ko:p464 inkjet_ko:p464 | 1.0 | 1.0 |  | 1984.0 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 laser_ko:p52 laser_ko:p52 laser_ko:p52 laser_ko:p52 | 1.0 | 1.0 |  | 2172.0 | 1 |
| ext-spec-004 | extended | spec | answered | 1 | laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 laser_ko:p625 | 1.0 | 1.0 |  | 1781.0 | 1 |
| ext-spec-005 | extended | spec | answered | 1 | laser_ko:p631 laser_ko:p631 laser_ko:p631 laser_ko:p631 laser_ko:p631 | 1.0 | 1.0 |  | 1812.0 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 inkjet_ko:p298 inkjet_ko:p297 inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p298 | 1.0 | 1.0 |  | 2953.0 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p515 laser_ko:p443 laser_ko:p443 laser_ko:p443 laser_ko:p443 laser_ko:p443 laser_ko:p515 laser_ko:p515 laser_ko:p515 | 1.0 | 1.0 |  | 2954.0 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 | 0.5 | 1.0 |  | 2750.0 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 laser_ko:p143 | 1.0 | 1.0 |  | 2625.0 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 laser_ko:p444 laser_ko:p444 laser_ko:p444 | 1.0 | 1.0 |  | 2093.0 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 inkjet_ko:p64 inkjet_ko:p145 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p64 inkjet_ko:p64 inkjet_ko:p64 inkjet_ko:p145 | 1.0 | 1.0 |  | 2110.0 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 1 | inkjet_ko:p61 inkjet_ko:p47 inkjet_ko:p61 | 1.0 | 1.0 |  | 2687.0 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 | 1.0 | 1.0 |  | 2328.0 | 1 |
| ext-model_diff-004 | extended | model_diff | answered | 1 | laser_ko:p627 | 1.0 | 1.0 |  | 3016.0 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 4 | laser_ko:p102 laser_ko:p99 laser_ko:p102 laser_ko:p102 | 1.0 | 1.0 |  | 2125.0 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 2391.0 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 laser_ko:p630 | 1.0 | 1.0 |  | 2375.0 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p64 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p64 inkjet_ko:p64 inkjet_ko:p64 inkjet_ko:p64 | 1.0 | 1.0 |  | 1750.0 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p47 inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 2078.0 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1250.0 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1188.0 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1703.0 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 3 | laser_ko:p99 | 1.0 | 1.0 |  | 2828.0 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 2 | inkjet_ko:p44 | 0.5 | 1.0 |  | 1781.0 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 laser_ko:p515 laser_ko:p446 laser_ko:p446 laser_ko:p446 laser_ko:p446 laser_ko:p446 laser_ko:p515 laser_ko:p515 laser_ko:p515 | 1.0 | 1.0 |  | 2125.0 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 1438.0 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 | 1.0 | 1.0 |  | 1828.0 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 1641.0 | 1 |
| ext-spec-009 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 | 1.0 | 1.0 |  | 1375.0 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p625 | 1.0 | 1.0 |  | 2000.0 | 1 |
| ext-spec-011 | extended | spec | answered | 1 | laser_ko:p623 | 1.0 | 1.0 |  | 1968.0 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p458 inkjet_ko:p459 | 1.0 | 1.0 |  | 1672.0 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 | 1.0 | 1.0 |  | 1672.0 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p172 laser_ko:p173 laser_ko:p172 laser_ko:p172 laser_ko:p173 | 1.0 | 1.0 |  | 2203.0 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p298 inkjet_ko:p298 | 1.0 | 1.0 |  | 2656.0 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 laser_ko:p445 laser_ko:p445 laser_ko:p445 | 1.0 | 1.0 |  | 1750.0 | 1 |
| ext-howto-009 | extended | howto | answered | 1 | laser_ko:p553 laser_ko:p553 laser_ko:p553 | 1.0 | 1.0 |  | 2969.0 | 1 |
| ext-howto-010 | extended | howto | answered | 4 | inkjet_ko:p398 inkjet_ko:p397 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p398 inkjet_ko:p397 | 1.0 | 1.0 |  | 3250.0 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p520 laser_ko:p443 laser_ko:p443 laser_ko:p443 laser_ko:p443 | 1.0 | 1.0 |  | 2266.0 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 1 | laser_ko:p628 laser_ko:p628 | 1.0 | 1.0 |  | 2328.0 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 1 | laser_ko:p626 laser_ko:p136 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p136 | 1.0 | 1.0 |  | 2203.0 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p462 | 1.0 | 1.0 |  | 1563.0 | 1 |
| ext-complex-005 | extended | complex | answered | 1 | laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p626 laser_ko:p625 | 1.0 | 1.0 |  | 2110.0 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 inkjet_ko:p460 | 1.0 | 1.0 |  | 1968.0 | 1 |
| ext-complex-007 | extended | complex | no_evidence | 1 | — | 0.0 | — |  | 4078.0 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 laser_ko:p623 laser_ko:p623 laser_ko:p623 laser_ko:p623 | 1.0 | 1.0 |  | 1922.0 | 1 |
| ext-complex-009 | extended | complex | answered | 2 | inkjet_ko:p61 inkjet_ko:p61 | 1.0 | 1.0 |  | 2063.0 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 laser_ko:p622 | 1.0 | 1.0 |  | 1829.0 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1296.0 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1063.0 | 1 |
