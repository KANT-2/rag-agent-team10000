# 평가 결과 — 1123_C_gen_gpt-6-luna_p2

- 파이프라인: `brag.answer:answer` / 설정 해시 `d93a58418026`
- git: `7f1b26cbf0d75e9b365a9a5ede9defd4c5bbdc86` (작업 트리 변경 있음: True)
- ⚠️ **역사적 실험 기록**: 실행 당시 커밋되지 않은 변경(작업 트리 변경 있음: True)과 PyMuPDF 2.1 조각(4,212개)으로 실행했다. 같은 커밋으로 완전히 재현할 수 없다. 팀 기준(PyMuPDF 1.26.7, 깨끗한 커밋) 재실행 결과는 `reports/1123_gen_model_compare.md` 참고 (2026-11-23 양성용 리뷰 반영)
- 질문 파일: `eval/extended_questions.jsonl` (sha256 `8d9fa53bd9f8…`, 미검증 제외 0건)
- 실행: 2026-11-23T13:53:39+09:00 ~ 2026-11-23T13:55:46+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 88.0% | 전체 50 / 채점 대기 0 (채점분 임시값 88.0%) |
| Evidence Accuracy | 96.6% | 거부 제외 정답형 44 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 98.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 1 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2529.6 / 2328.4 / 3740.7 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 44, 'no_evidence': 6} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 77415 / 4746 / 82161 | 문항 평균 합계 1643.22, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3740.7 ms |

## 그룹: extended (문항 50, 시도 50)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 88.0% | 전체 50 / 채점 대기 0 (채점분 임시값 88.0%) |
| Evidence Accuracy | 96.6% | 거부 제외 정답형 44 / 채점 대기 0 |
| Hit@5 | 93.3% | 정답 근거가 있는 정답형 45 (정답 근거 미기재 0) |
| Abstention Accuracy | 98.0% | 전체 50 |
| 근거 없음 거부율 | 100.0% | 근거 없음 5 |
| 부당 거부 | 1 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2529.6 / 2328.4 / 3740.7 ms | 완료 응답 n=50 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 44, 'no_evidence': 6} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 50 |
| 토큰 입력 / 출력 / 합계 | 77415 / 4746 / 82161 | 문항 평균 합계 1643.22, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 50 | P95 적중 — ms, 미적중 3740.7 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ext-spec-001 | extended | spec | answered | — | inkjet_ko:p195 inkjet_ko:p192 | 1.0 | 1.0 |  | 3473.7 | 1 |
| ext-spec-002 | extended | spec | answered | 1 | inkjet_ko:p464 | 1.0 | 1.0 |  | 2621.5 | 1 |
| ext-spec-003 | extended | spec | answered | 1 | laser_ko:p52 | 1.0 | 1.0 |  | 2533.6 | 1 |
| ext-spec-004 | extended | spec | answered | 2 | laser_ko:p625 | 0.5 | 1.0 |  | 3077.1 | 1 |
| ext-spec-005 | extended | spec | answered | — | laser_ko:p514 | 1.0 | 1.0 |  | 2643.6 | 1 |
| ext-howto-001 | extended | howto | answered | 1 | inkjet_ko:p297 | 1.0 | 1.0 |  | 3026.9 | 1 |
| ext-howto-002 | extended | howto | answered | 1 | laser_ko:p443 | 0.5 | 1.0 |  | 2152.2 | 1 |
| ext-howto-003 | extended | howto | answered | 1 | inkjet_ko:p379 inkjet_ko:p398 inkjet_ko:p379 | 0.5 | 1.0 |  | 5072.8 | 1 |
| ext-howto-004 | extended | howto | answered | 1 | laser_ko:p143 | 1.0 | 1.0 |  | 2328.4 | 1 |
| ext-howto-005 | extended | howto | answered | 1 | laser_ko:p444 laser_ko:p444 | 1.0 | 1.0 |  | 2255.1 | 1 |
| ext-model_diff-001 | extended | model_diff | answered | 1 | inkjet_ko:p458 | 0.0 | 0.0 |  | 4131.5 | 1 |
| ext-model_diff-002 | extended | model_diff | answered | 2 | inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 2000.0 | 1 |
| ext-model_diff-003 | extended | model_diff | answered | 1 | inkjet_ko:p97 inkjet_ko:p101 | 0.5 | 1.0 |  | 2269.2 | 1 |
| ext-model_diff-004 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 2282.4 | 1 |
| ext-model_diff-005 | extended | model_diff | answered | 3 | laser_ko:p99 laser_ko:p102 | 1.0 | 1.0 |  | 2333.3 | 1 |
| ext-complex-001 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 2771.3 | 1 |
| ext-complex-002 | extended | complex | answered | 1 | laser_ko:p630 laser_ko:p630 laser_ko:p630 | 0.5 | 0.5 |  | 3959.1 | 1 |
| ext-complex-003 | extended | complex | answered | 1 | inkjet_ko:p64 inkjet_ko:p459 | 1.0 | 1.0 |  | 1971.3 | 1 |
| ext-complex-004 | extended | complex | answered | 1 | inkjet_ko:p459 inkjet_ko:p61 | 1.0 | 1.0 |  | 2101.2 | 1 |
| ext-no_evidence-001 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2152.7 | 1 |
| ext-no_evidence-002 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2129.2 | 1 |
| ext-no_evidence-003 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2820.7 | 1 |
| ext-mswap-001 | extended | model_diff | answered | 3 | laser_ko:p99 | 1.0 | 1.0 |  | 2662.7 | 1 |
| ext-mswap-002 | extended | model_diff | answered | 4 | inkjet_ko:p459 inkjet_ko:p61 inkjet_ko:p61 inkjet_ko:p47 | 0.5 | 1.0 |  | 2566.9 | 1 |
| ext-mswap-003 | extended | howto | answered | 1 | laser_ko:p446 | 0.5 | 1.0 |  | 2065.9 | 1 |
| ext-spec-006 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2202.4 | 1 |
| ext-spec-007 | extended | spec | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2282.3 | 1 |
| ext-spec-008 | extended | spec | answered | 1 | inkjet_ko:p458 | 1.0 | 1.0 |  | 2263.7 | 1 |
| ext-spec-009 | extended | spec | answered | 2 | inkjet_ko:p458 inkjet_ko:p64 | 1.0 | 1.0 |  | 2186.2 | 1 |
| ext-spec-010 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 1836.0 | 1 |
| ext-spec-011 | extended | spec | answered | 2 | laser_ko:p623 | 1.0 | 1.0 |  | 1973.6 | 1 |
| ext-spec-012 | extended | spec | answered | 1 | inkjet_ko:p458 inkjet_ko:p459 | 1.0 | 1.0 |  | 2117.6 | 1 |
| ext-spec-013 | extended | spec | answered | 1 | laser_ko:p626 | 1.0 | 1.0 |  | 2738.4 | 1 |
| ext-howto-006 | extended | howto | answered | 1 | laser_ko:p172 laser_ko:p235 | 1.0 | 1.0 |  | 2562.6 | 1 |
| ext-howto-007 | extended | howto | answered | 1 | inkjet_ko:p298 | 1.0 | 1.0 |  | 2804.2 | 1 |
| ext-howto-008 | extended | howto | answered | 1 | laser_ko:p445 | 1.0 | 1.0 |  | 2403.9 | 1 |
| ext-howto-009 | extended | howto | answered | 4 | laser_ko:p568 laser_ko:p553 | 1.0 | 1.0 |  | 2992.6 | 1 |
| ext-howto-010 | extended | howto | answered | 1 | inkjet_ko:p397 inkjet_ko:p398 | 0.5 | 1.0 |  | 2655.1 | 1 |
| ext-howto-011 | extended | howto | answered | 1 | laser_ko:p443 | 1.0 | 1.0 |  | 2001.2 | 1 |
| ext-model_diff-006 | extended | model_diff | answered | 4 | laser_ko:p21 laser_ko:p628 | 1.0 | 1.0 |  | 3224.5 | 1 |
| ext-model_diff-007 | extended | model_diff | answered | 5 | laser_ko:p136 | 1.0 | 1.0 |  | 2113.8 | 1 |
| ext-model_diff-008 | extended | model_diff | answered | 1 | inkjet_ko:p462 inkjet_ko:p433 | 1.0 | 1.0 |  | 2342.1 | 1 |
| ext-complex-005 | extended | complex | answered | 2 | laser_ko:p626 laser_ko:p626 | 1.0 | 1.0 |  | 2721.5 | 1 |
| ext-complex-006 | extended | complex | answered | 1 | inkjet_ko:p460 | 1.0 | 1.0 |  | 2169.3 | 1 |
| ext-complex-007 | extended | complex | answered | 1 | laser_ko:p627 laser_ko:p627 | 1.0 | 1.0 |  | 2380.5 | 1 |
| ext-complex-008 | extended | complex | answered | 1 | laser_ko:p623 | 1.0 | 1.0 |  | 2277.4 | 1 |
| ext-complex-009 | extended | complex | answered | 1 | inkjet_ko:p61 inkjet_ko:p61 | 1.0 | 1.0 |  | 2097.7 | 1 |
| ext-complex-010 | extended | complex | answered | 1 | laser_ko:p622 | 1.0 | 1.0 |  | 2212.6 | 1 |
| ext-no_evidence-004 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2328.3 | 1 |
| ext-no_evidence-005 | extended | no_evidence | no_evidence | — | — | 1.0 | — |  | 2192.3 | 1 |
