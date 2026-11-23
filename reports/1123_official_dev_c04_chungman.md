# 평가 결과 — 1123_official_dev_c04_chungman

- 파이프라인: `brag.official_pipeline:answer` / 설정 해시 `82dbefdac119`
- git: `0f0d0f78831fc38062ca745cfe4c06eb535351ba` (작업 트리 변경 있음: False)
- 질문 파일: `eval/dev_questions.jsonl` (sha256 `f57ab597a7ac…`, 미검증 제외 0건)
- 실행: 2026-11-23T18:16:56+09:00 ~ 2026-11-23T18:17:21+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 10, 시도 10)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 10 / 채점 대기 8 (채점분 임시값 100.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 8 / 채점 대기 8 |
| Hit@5 | 100.0% | 정답 근거가 있는 정답형 8 (정답 근거 미기재 0) |
| Abstention Accuracy | 100.0% | 전체 10 |
| 근거 없음 거부율 | 100.0% | 근거 없음 2 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2480.7 / 2430.2 / 3244.5 ms | 완료 응답 n=10 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 8, 'no_evidence': 2} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 10 |
| 토큰 입력 / 출력 / 합계 | 14274 / 650 / 14924 | 문항 평균 합계 1492.4, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 10 | P95 적중 — ms, 미적중 3244.5 ms |

## 그룹: public_dev (문항 10, 시도 10)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 10 / 채점 대기 8 (채점분 임시값 100.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 8 / 채점 대기 8 |
| Hit@5 | 100.0% | 정답 근거가 있는 정답형 8 (정답 근거 미기재 0) |
| Abstention Accuracy | 100.0% | 전체 10 |
| 근거 없음 거부율 | 100.0% | 근거 없음 2 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 2480.7 / 2430.2 / 3244.5 ms | 완료 응답 n=10 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 8, 'no_evidence': 2} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 10 |
| 토큰 입력 / 출력 / 합계 | 14274 / 650 / 14924 | 문항 평균 합계 1492.4, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0002 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 10 | P95 적중 — ms, 미적중 3244.5 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DEV-01 | public_dev | spec | answered | 2 | inkjet_ko:p456 | — | — |  | 3391.1 | 1 |
| DEV-02 | public_dev | spec | answered | 1 | laser_ko:p622 | — | — |  | 1952.8 | 1 |
| DEV-03 | public_dev | spec | answered | 1 | laser_ko:p622 | — | — |  | 1699.2 | 1 |
| DEV-04 | public_dev | spec | answered | 1 | laser_ko:p624 | — | — |  | 2583.3 | 1 |
| DEV-05 | public_dev | spec | answered | 1 | laser_ko:p622 | — | — |  | 2218.7 | 1 |
| DEV-06 | public_dev | model_diff | answered | 1 | laser_ko:p627 | — | — |  | 3065.3 | 1 |
| DEV-07 | public_dev | model_diff | answered | 1 | laser_ko:p623 | — | — |  | 2277.2 | 1 |
| DEV-08 | public_dev | multi_constraint | answered | 1 | laser_ko:p625 laser_ko:p625 | — | — |  | 3004.5 | 1 |
| DEV-09 | public_dev | no_evidence | no_evidence | — | — | 1.0 | — |  | 1912.0 | 1 |
| DEV-10 | public_dev | no_evidence | no_evidence | — | — | 1.0 | — |  | 2703.0 | 1 |
