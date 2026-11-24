# 평가 결과 — 1123_official_extended_c04_chungman

- 파이프라인: `brag.official_pipeline:answer` / 설정 해시 `82dbefdac119`
- git: `c0d027ae3c98fde79b15b9faa1831e08c4e2e67a` (작업 트리 변경 있음: False)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T18:21:23+09:00 ~ 2026-11-23T18:23:38+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 81.0% | 전체 50 / 채점 대기 0 (채점분 임시값 81.0%) |
| Evidence Accuracy | 95.1% | 거부 제외 정답형 41 / 채점 대기 0 |
| Hit@5 | 91.1% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 92.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 4 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2688.0 / 2510.2 / 4472.4 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 41, 'no_evidence': 9} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 71498 / 5176 / 76674 | 문항 평균 합계 1533.48, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 4472.4 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 81.0% | 전체 50 / 채점 대기 0 (채점분 임시값 81.0%) |
| Evidence Accuracy | 95.1% | 거부 제외 정답형 41 / 채점 대기 0 |
| Hit@5 | 91.1% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 92.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 4 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2688.0 / 2510.2 / 4472.4 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 41, 'no_evidence': 9} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 71498 / 5176 / 76674 | 문항 평균 합계 1533.48, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 4472.4 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | 1.0 | 1.0 |  | 3583.9 | 1 |
| ext-spec-002 | extended | spec | answered | 4 | inkjet_ko:p464 | 1.0 | 1.0 |  | 2686.2 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 | 1.0 | 1.0 |  | 2347.0 | 1 |
| ext-spec-004 | extended | spec | answered | 1 | laser_ko:p625 laser_ko:p625 laser_ko:p625 | 1.0 | 1.0 |  | 2089.7 | 1 |
| ext-spec-005 | extended | spec | no_evidence | — | — | 0.0 | — |  | 2943.3 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | 1.0 | 1.0 |  | 2967.8 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | 0.5 | 1.0 |  | 3276.9 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 | 0.5 | 1.0 |  | 2624.2 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 | 1.0 | 1.0 |  | 2770.6 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | 1.0 | 1.0 |  | 2484.3 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p64 | 1.0 | 1.0 |  | 2418.8 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 1 | inkjet_ko:p61 inkjet_ko:p47 | 1.0 | 1.0 |  | 4592.1 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 inkjet_ko:p101 | 1.0 | 1.0 |  | 2375.2 | 1 |
| ext-model_diff-004 | extended | model_diff | answered | 3 | laser_ko:p627 | 1.0 | 1.0 |  | 2746.4 | 1 |
| ext-model_diff-005 | extended | model_diff | no_evidence | 5 | — | 0.0 | — |  | 2343.9 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 | 1.0 | 1.0 |  | 2536.1 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 | 0.5 | 1.0 |  | 3604.0 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 | 1.0 | 1.0 |  | 2354.1 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 3331.3 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1688.5 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2256.8 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2163.1 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 2 | laser_ko:p99 laser_ko:p611 | 1.0 | 1.0 |  | 4424.6 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 3 | inkjet_ko:p61 inkjet_ko:p61 inkjet_ko:p47 inkjet_ko:p459 | 0.0 | 0.5 |  | 2614.1 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 | 0.5 | 1.0 |  | 2304.6 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2093.6 | 1 |
| ext-spec-007 | extended | spec | no_evidence | — | — | 0.0 | — |  | 2137.9 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 1639.8 | 1 |
| ext-spec-009 | extended | spec | no_evidence | — | inkjet_ko:p64 | 0.0 | — |  | 1886.4 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 1767.6 | 1 |
| ext-spec-011 | extended | spec | answered | 1 | laser_ko:p623 | 1.0 | 1.0 |  | 1839.9 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 | 1.0 | 1.0 |  | 4703.9 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 2717.6 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p172 laser_ko:p481 | 1.0 | 1.0 |  | 2464.5 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 | 1.0 | 1.0 |  | 2640.4 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | 1.0 | 1.0 |  | 2582.7 | 1 |
| ext-howto-009 | extended | howto | answered | 1 | laser_ko:p553 laser_ko:p568 | 0.0 | 1.0 |  | 4511.6 | 1 |
| ext-howto-010 | extended | howto | answered | 3 | inkjet_ko:p398 inkjet_ko:p397 | 0.5 | 1.0 |  | 2281.9 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 laser_ko:p443 | 1.0 | 1.0 |  | 2437.2 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 5 | laser_ko:p391 | 1.0 | 0.5 |  | 4091.2 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 1 | laser_ko:p136 | 1.0 | 0.5 |  | 2066.6 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p433 | 1.0 | 0.5 |  | 2116.0 | 1 |
| ext-complex-005 | extended | complex | answered | 1 | laser_ko:p626 laser_ko:p626 | 1.0 | 1.0 |  | 3037.8 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 | 1.0 | 1.0 |  | 3136.6 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 | 1.0 | 1.0 |  | 2574.7 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 | 1.0 | 1.0 |  | 2869.7 | 1 |
| ext-complex-009 | extended | complex | answered | 4 | inkjet_ko:p459 inkjet_ko:p459 inkjet_ko:p61 | 0.5 | 1.0 |  | 2350.9 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 | 0.5 | 1.0 |  | 2887.6 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 1961.1 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2074.7 | 1 |
