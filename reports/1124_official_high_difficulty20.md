# 평가 결과 — 1124_official_high_difficulty20

- 파이프라인: `brag.official_pipeline:answer` / 설정 해시 `cafb99a5ddd7`
- git: `f95dd4151480d7fe7ef3b0bfd053151b592d1963` (작업 트리 변경 있음: True)
- 질문 파일: `eval/high_difficulty_questions_1124.jsonl` (sha256 `b2b3fdabb107…`, 미검증 제외 0건)
- 실행: 2026-11-24T12:29:27+09:00 ~ 2026-11-24T12:30:38+09:00, 제한 60초

`—` 는 값이 없거나 사람 채점이 끝나지 않았다는 뜻이다.

## 그룹: all (문항 20, 시도 20)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 77.5% | 전체 20 / 채점 대기 0 (채점분 임시값 77.5%) |
| Evidence Accuracy | 88.9% | 거부 제외 정답형 18 / 채점 대기 0 |
| Hit@5 | 95.0% | 정답 근거가 있는 정답형 20 (정답 근거 미기재 0) |
| Abstention Accuracy | 90.0% | 전체 20 |
| 근거 없음 거부율 | — | 근거 없음 0 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 3554.2 / 3304.7 / 5324.6 ms | 완료 응답 n=20 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 18, 'no_evidence': 2} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 20 |
| 토큰 입력 / 출력 / 합계 | 91691 / 2897 / 94588 | 문항 평균 합계 4729.4, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0005 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 20 | P95 적중 — ms, 미적중 5324.6 ms |

## 그룹: extended (문항 20, 시도 20)

| 지표 | 값 | 분모·비고 |
| --- | --- | --- |
| Answer Accuracy | 77.5% | 전체 20 / 채점 대기 0 (채점분 임시값 77.5%) |
| Evidence Accuracy | 88.9% | 거부 제외 정답형 18 / 채점 대기 0 |
| Hit@5 | 95.0% | 정답 근거가 있는 정답형 20 (정답 근거 미기재 0) |
| Abstention Accuracy | 90.0% | 전체 20 |
| 근거 없음 거부율 | — | 근거 없음 0 |
| 부당 거부 | 2 | 정답형인데 거부 |
| 근거 없이 답한 비율 | 0.0% | 인용 0개 답변 |
| 다른 매뉴얼 인용 | 0 | 질문 모델의 매뉴얼이 아닌 문서 인용 |
| 지연 평균 / P50 / P95 | 3554.2 / 3304.7 / 5324.6 ms | 완료 응답 n=20 |
| 오류 / 시간 초과 / 재시도 | 0 / 0 / 0 | 상태: {'answered': 18, 'no_evidence': 2} |
| 성공률 / 시간 초과율 | 100.0% / 0.0% | 시도 20 |
| 토큰 입력 / 출력 / 합계 | 91691 / 2897 / 94588 | 문항 평균 합계 4729.4, 추정치 포함 문항 0 |
| 문항당 비용 | 0.0005 USD | 비용 미산정 문항 0 |
| 캐시 적중 / 미적중 | 0 / 20 | P95 적중 — ms, 미적중 5324.6 ms |

## 문항별

| question_id | origin | type | status | Hit 순위(≤5) | 인용 쪽 | 답변점수 | 근거점수 | 다른 매뉴얼 | 지연 ms | 시도 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hd-multi-001 | extended | complex | answered | 2 | laser_ko:p262 inkjet_ko:p226 | 1.0 | 1.0 |  | 6446.8 | 1 |
| hd-multi-002 | extended | model_diff | answered | 1 | laser_ko:p626 laser_ko:p627 | 1.0 | 1.0 |  | 2685.9 | 1 |
| hd-multi-003 | extended | complex | answered | 1 | laser_ko:p626 | 0.5 | 0.5 |  | 2995.8 | 1 |
| hd-multi-004 | extended | complex | answered | 1 | inkjet_ko:p224 laser_ko:p260 | 1.0 | 1.0 |  | 2995.4 | 1 |
| hd-condition-001 | extended | complex | answered | 5 | inkjet_ko:p462 inkjet_ko:p75 | 0.5 | 0.5 |  | 2882.2 | 1 |
| hd-condition-002 | extended | complex | answered | 4 | laser_ko:p625 | 1.0 | 1.0 |  | 3952.9 | 1 |
| hd-condition-003 | extended | complex | answered | 1 | inkjet_ko:p461 inkjet_ko:p99 | 1.0 | 1.0 |  | 2641.9 | 1 |
| hd-condition-004 | extended | howto | answered | 2 | inkjet_ko:p124 | 1.0 | 1.0 |  | 5265.5 | 1 |
| hd-false-001 | extended | model_diff | answered | 2 | laser_ko:p587 laser_ko:p191 | 1.0 | 1.0 |  | 3455.2 | 1 |
| hd-false-002 | extended | model_diff | no_evidence | 3 | laser_ko:p386 laser_ko:p388 laser_ko:p385 laser_ko:p387 | 0.0 | — |  | 3067.7 | 1 |
| hd-false-003 | extended | model_diff | no_evidence | — | — | 0.0 | — |  | 3491.5 | 1 |
| hd-false-004 | extended | model_diff | answered | 2 | laser_ko:p629 laser_ko:p260 | 1.0 | 1.0 |  | 2968.8 | 1 |
| hd-procedure-001 | extended | howto | answered | 1 | laser_ko:p46 | 0.5 | 0.5 |  | 3507.1 | 1 |
| hd-procedure-002 | extended | howto | answered | 2 | laser_ko:p194 laser_ko:p557 | 1.0 | 1.0 |  | 4184.5 | 1 |
| hd-procedure-003 | extended | howto | answered | 2 | inkjet_ko:p128 inkjet_ko:p129 | 0.5 | 0.5 |  | 3883.8 | 1 |
| hd-procedure-004 | extended | howto | answered | 1 | inkjet_ko:p180 | 1.0 | 1.0 |  | 3247.5 | 1 |
| hd-partial-001 | extended | complex | answered | 1 | inkjet_ko:p461 | 1.0 | 1.0 |  | 3259.9 | 1 |
| hd-partial-002 | extended | complex | answered | 1 | laser_ko:p387 | 1.0 | 1.0 |  | 3032.6 | 1 |
| hd-partial-003 | extended | complex | answered | 1 | inkjet_ko:p181 | 1.0 | 1.0 |  | 3349.5 | 1 |
| hd-partial-004 | extended | complex | answered | 1 | laser_ko:p204 laser_ko:p203 | 0.5 | 1.0 |  | 3770.3 | 1 |

## 수동 채점 기준과 실패 유형

- 답변·근거 점수는 `expected_answer_points`와 원본 PDF를 대조해 0, 0.5, 1로 채점했다. `no_evidence` 상태인 정답형 문항은 현 채점기 규칙상 0점으로 고정된다.
- 검색 누락 2건: `hd-multi-003`은 레이저 p626만 검색 컨텍스트에 들어와 잉크젯 p460의 170페이지·MMR 조건을 놓쳤다. `hd-false-003`은 정답 쪽 p118·p461이 상위 5개에 들지 않아 자동 양면 스캔의 잘못된 전제를 구체적으로 교정하지 못했다.
- 연속 페이지 누락 2건: `hd-procedure-001`은 p46까지만 들어와 p47의 드라이버 용지 크기·종류와 마무리 일부를 놓쳤다. `hd-procedure-003`은 p128·p129는 인용했지만 p130의 스캔 프로필 설정을 포함하지 못했다.
- 생성 단계 부분 누락 3건: `hd-condition-001`은 핵심 제한은 맞췄지만 커버·말린 용지 조건을 생략했다. `hd-partial-004`는 기본 코드와 3자리 형식은 맞췄지만 고정 `*`와 금지 코드 조건을 생략했다. `hd-multi-003`도 검색된 레이저 근거 범위에서는 정확했으나 질문 전체를 충족하지 못했다.
- 상태 분류 1건: `hd-false-002`는 MFC-L2805DW가 적용 모델이 아니라는 교정 자체는 정확하고 관련 쪽도 인용했지만 `no_evidence` 상태여서 채점기상 부당 거부로 집계됐다. 잘못된 전제 교정과 완전한 근거 없음 거부를 상태 수준에서 구분할 필요가 있다.
- `hd-condition-002`는 정답 쪽 자동 일치가 0이지만, 실제 인용 p625에 A4·60~105 g/m² 조건이 있어 사람 근거 점수는 1로 판정했다.

## 실행 식별자와 범위

- 질문 원문과 생성 답변은 Git 제외 경로 `runs/1124_official_high_difficulty20/`에만 있다.
- 데이터: 4,068청크, 청커 0.4, 청크 SHA-256 `a5ad7e7b3b93b5a1d345e5028d56c34c2ca355cea0ce8c8d9407e54dea6e49f7`.
- 임베딩 색인 SHA-256 `84e1483eeffa42b230f8575cbf48658a079afede3262fea4b319a49d6d0fc762`.
- 신규 PDF 2종은 공식 document_id와 통합 상태가 설정·매니페스트에서 확인되지 않아 포함하지 않았다.
