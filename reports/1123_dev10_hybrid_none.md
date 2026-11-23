# 평가 결과 — 1123_dev10_hybrid_none

- 파이프라인: `brag.answer:answer` / 설정 해시 `9b50b06048f4`
- git: `65ded07b86631864f19fbecc41275efebe5678be` (작업 트리 변경 있음: True)
- ⚠️ **PR #11 개선 전 기준선 (역사적 기록)**: 내부 `brag.answer` 경로 결과이며 **공식 API 결과가 아니다**. 커밋되지 않은 변경(작업 트리 변경 있음: True)과 PyMuPDF 2.1 조각에서 실행했고, 질문 ID는 당시 소문자(`dev-01`)였다. 공식 API 개선 결과는 `reports/1123_public_dev_api_v2.md` (2026-11-23 양성용 리뷰 반영)
- 질문 파일: `eval/dev_questions.jsonl` (sha256 `2c29b4f3a720…`, 미검증 제외 0건)
- 실행: 2026-11-23T14:31:02+09:00 ~ 2026-11-23T14:31:02+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 10, 시도 10)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 10 / 채점 대기 8 (채점분 임시값 0.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 8 / 채점 대기 8 |
| Hit@5 | 62.5% | 정답 근거가 있는 정답형 8 (정답 근거 미기재 0) |
| Abstention Accuracy | 80.0% | 전체 10 |
| 근거 없음 거부율 | 0.0% | 근거 없음 2 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 21.5 / 21.4 / 23.9 ms | 완료 응답 n=10 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 10} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 10 |
| 토큰 입력 / 출력 / 합계 | 0 / 0 / 0 | 문항 평균 합계 0.0, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0  | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 10 | P95 적중 — ms, 미적중 23.9 ms |

## 그룹: public_dev (문항 10, 시도 10)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | — | 전체 10 / 채점 대기 8 (채점분 임시값 0.0%) |
| Evidence Accuracy | — | 거부 제외 정답형 8 / 채점 대기 8 |
| Hit@5 | 62.5% | 정답 근거가 있는 정답형 8 (정답 근거 미기재 0) |
| Abstention Accuracy | 80.0% | 전체 10 |
| 근거 없음 거부율 | 0.0% | 근거 없음 2 |
| 부당 거부 | 0 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 21.5 / 21.4 / 23.9 ms | 완료 응답 n=10 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 10} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 10 |
| 토큰 입력 / 출력 / 합계 | 0 / 0 / 0 | 문항 평균 합계 0.0, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0  | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 10 | P95 적중 — ms, 미적중 23.9 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev-01 | public_dev | spec | answered | — | inkjet_ko:p388 inkjet_ko:p461 inkjet_ko:p28 | — | — |  | 24.2 | 1 |
| dev-02 | public_dev | spec | answered | — | laser_ko:p79 laser_ko:p448 laser_ko:p449 | — | — |  | 21.4 | 1 |
| dev-03 | public_dev | spec | answered | 1 | laser_ko:p622 laser_ko:p622 laser_ko:p622 | — | — |  | 19.7 | 1 |
| dev-04 | public_dev | spec | answered | 1 | laser_ko:p624 laser_ko:p624 laser_ko:p534 | — | — |  | 20.3 | 1 |
| dev-05 | public_dev | spec | answered | 1 | laser_ko:p622 laser_ko:p568 laser_ko:p624 | — | — |  | 22.8 | 1 |
| dev-06 | public_dev | model_diff | answered | — | laser_ko:p572 laser_ko:p581 laser_ko:p590 | — | — |  | 23.6 | 1 |
| dev-07 | public_dev | model_diff | answered | 1 | laser_ko:p623 laser_ko:p630 laser_ko:p630 | — | — |  | 19.4 | 1 |
| dev-08 | public_dev | complex | answered | 1 | laser_ko:p625 laser_ko:p625 laser_ko:p449 | — | — |  | 22.2 | 1 |
| dev-09 | public_dev | no_evidence | answered | — | inkjet_ko:p417 inkjet_ko:p418 inkjet_ko:p413 | 0.0 | — |  | 21.5 | 1 |
| dev-10 | public_dev | no_evidence | answered | — | laser_ko:p630 laser_ko:p630 laser_ko:p630 | 0.0 | — |  | 20.0 | 1 |
