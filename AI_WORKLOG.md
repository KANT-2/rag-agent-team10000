# 만팀 RAG 프로젝트 협업 기록

## 프로젝트 정보

- 과제: Brother 프린터·복합기 기술지원 RAG Agent 정확도 경진대회
- 팀: 만팀 — 안중섭, 조영우, 양성용, 장충만
- 팀 저장소: https://github.com/KANT-2/rag-agent-team10000
- 사용자 로컬 작업 폴더: `C:\dev\rag-teamwork`
- 제출일: 2026-11-27
- 조영우 부재: **11/21(토)~11/24(화)**, 11/25(수) 복귀 예정(2026-11-20 조영우 알림으로 시작일을 11/23에서 11/21로 변경, 복귀일은 기존 계획 기준). 팀원들이 독립적으로 진행할 수 있게 결정과 실행 방법을 기록한다.

## 협업 방식

Claude와 Codex는 작업 전에 이 파일과 저장소의 현재 상태, 기존 지침을 확인한다. 같은 파일을 동시에 수정하기 전에 담당 범위를 조율하고 다른 사람이 진행 중인 변경을 덮어쓰지 않는다. 작업이 끝나면 날짜, 담당자, 변경 파일, 검증 결과, 남은 문제와 다음 작업을 아래에 추가한다. 미확인 사항과 실험 결과를 구분해 적는다. 팀이 합의하지 않은 제안은 확정 사항으로 표시하지 않는다.

## 과제 핵심 요구사항

- 한국어 Brother 공통 PDF 2종, 지정 모델 10개를 대상으로 문서 출처와 모델 적용 범위를 추적한다. 표·각주·페이지 경계를 확인한다.
- Vector, BM25 기반 Hybrid, Hybrid + Re-ranking을 비교하고 검색 후보·순위·점수·청크 ID를 기록한다.
- 실제 검색 근거의 제목과 페이지 또는 절을 인용하고 근거 부족, 검색 오류, 생성 오류를 구분한다.
- 캐싱 또는 쿼리 리라이트를 하나 이상 구현해 효과를 측정한다. 같은 검색 결과와 프롬프트로 생성 모델 2개 이상을 비교한다.
- 공개 개발 질문 10개로 실험하고 정확도, 근거, 속도, 토큰, 비용과 실패를 기록한다. 비공개 평가 중 인터넷 검색과 질문별 수동 보정은 금지된다.
- Streamlit 또는 웹/API, README, 의존성·재실행 방법, 실험 기록과 팀원 검증 자료를 준비한다.
- 원문과 재배포가 허가되지 않은 정제 결과·색인은 저장소에 올리지 않고, 공식 URL과 해시 및 재현 절차를 기록한다. API 키와 비공개 평가 자료를 커밋하지 않는다.

## 자료와 잠정 기술 방향

- 잉크젯 PDF: https://support.brother.com/g/s/id/htmldoc/mfc/cv_dcpt830dw/kor/PDF/PDF.pdf
- 레이저 PDF: https://support.brother.com/g/s/id/htmldoc/mfc/cv_dcpl2508dw/kor/PDF/PDF.pdf
- 발제문: https://app.notion.com/p/teamsparta/3-Brother-RAG-Agent-41d2dc3ef51480288d60e850c0d02beb
- 제안: BGE-M3 dense 검색과 BM25를 RRF로 결합하고 재정렬을 실험한다. 모델·하드웨어·비용·실제 정확도는 확인 전이다. BM25 필수 요건을 유지한다.
- ColPali는 표 추출 실패가 확인되는 경우 비교할 선택 후보다. 우선 표와 각주가 원문 및 모델과 일치하는지 측정한다.
- 공개 개발 10문항 및 허용 모델·예산은 확보 여부 미확인. 팀과 확인한다.

## 현재 상태 스냅샷 (최종 갱신: 2026-11-27, Claude·안중섭·조영우 요청)

작업할 때마다 이 절을 최신 상태로 고친다. 세부 내역은 아래 "작업 기록"에 남긴다.

- 2026-11-27 Claude·안중섭: PR #55 브로슈어 켬(tail + append + 질문 모델 칸만)을 실제 API로 쟀다(5차 `79fb038` #55만, 6차 `565037a` #55 + #56, 2회 중 낮은 점수, AI 채점). 6차는 끔 대비 직접 만든 브로슈어 36문항 54.4 → 90.4, 설명서 7세트 평균 81.5 → 81.1, 문항당 토큰 브로슈어 36문항 +16%·설명서 세트 +0.3~4.9%다. 같은 답을 채점 세션만 바꿔 다시 채점하면 7세트 평균이 최대 1.3점 움직인다. 이 기록과 후속 수정(테스트, 브로슈어 search 값을 설정 해시에, 칸 거르기 가드)은 브랜치 `fix/1127-brochure-followups`(13:25 KST에 `main` `e60418d` 위로 옮겨 PR 로 올림, 머지 안 함)에 있고, 오프라인 실측으로 생성 요청은 `565037a` 와 같다. 옮긴 뒤 전체 단위 테스트 625개 통과, 오프라인 생성 요청은 `e60418d` 와 499/499 같다(실측).

- 2026-11-27 11:40 KST Claude·안중섭: 브랜치 `fix/1127-embedding-retry`(13:25 KST에 `main` `e60418d` 위로 옮겨 PR 로 올림, 머지 안 함)는 질의 임베딩이 연결 오류·시간 초과·5xx 로 실패하면 0.5초 뒤 한 번 더 부른다(`embedding.query_retries: 1`, `query_retry_delay_s: 0.5`). 4xx·인증·429 는 다시 부르지 않고, 두 번 다 실패하면 그 전처럼 키워드 검색으로 이어 간다. 첫 호출이 성공하면 요청은 그대로다(오프라인 159문항 생성 요청 159/159 같음, 실측). 리뷰 반영 `7ef8385`: 다시 부른 호출이 API 오류가 아닌 예외(응답 형식 오류 등)로 실패해도 질문 오류로 끝내지 않고 키워드 검색으로 이어 간다. 단위 테스트 632개 통과, `e60418d` 위로 옮긴 뒤 634개 통과(실측). 실제 API 미실행.
- 2026-11-27 10:20 KST Claude·안중섭: PR #55(`feat/1127-brochure-on`) 리뷰 반영. 브로슈어 켬의 기본 합치기 방식을 `configs/brochures.yaml`의 `search.merge: tail` + `tail_mode: append`로 바꿨다(설명서 검색·순위·근거·근거 고르기는 끈 때와 같고, 브로슈어 근거를 최대 2개 뒤에 붙임). 보내는 브로슈어 표 행에서 질문 모델이 없는 모델 칸을 뺀다(`search.asked_model_cells: true`). 오프라인 실측(API 호출 없음): 스위치를 끈 요청은 main 코드와 같다(869번 질문 실행, 차이 0). 켠 상태의 설명서 정답 쪽 보냄은 530/596으로 끈 때와 같고(빠짐 0), 직접 만든 브로슈어 36문항의 브로슈어 정답 쪽 보냄은 43/44, 입력 글자는 +9.4%(브로슈어로 보내는 질문만 +19.2%)다. 이번 head 의 실제 API는 아직 재지 않았다. 안중섭 요청(10:04)에 따라 문제가 없으면 재리뷰 없이 머지한다. 머지 뒤 PC 공식 서버를 새 `main`으로 다시 켜야 제출 코드와 같아진다.
- 2026-11-27 Claude·조영우: 브랜치 `perf/1127-token-display-trim`에서 토큰 절약 ①(근거 표시만 줄이는 기존 스위치 4개)을 `configs/official.yaml`에서 켠다. 실제 API 116문항×2회 블라인드 채점에서 토큰 −5.2%, 답변 점수 87.1→88.8(p=0.39, 유의한 차이를 검출하지 못함)이었다. 질문은 개발 평가 116문항(H26-01~10 등 이전 설정 선택에 쓴 문항 포함)이다. 근거 양을 줄인 ②(−10.0%)는 85.8로 내려가 쓰지 않는다. 상세 `reports/1127_token_display_trim.md`.
- 2026-11-27 Claude·조영우: PR #54 머지 뒤 main `7a25853`(브로슈어 끔)은 2차 제출 `a3a23e3`과 생성 요청이 428/428 같다. 테스트 576개는 브로슈어 파일이 있을 때도 없을 때도 통과한다. #55를 켜면 브로슈어 조각이 검색 후보를 차지해, 설명서 쪽 안에서 고르는 행이 바뀐다(novel-1124-03 정답 행이 빠짐, 바뀐 156문항 중 126문항에서 설명서 근거 줄이 바뀜). 같은 행에 다른 대상 모델 값 칸이 들어가는 줄도 62줄 있다. 상세는 PR #55 댓글.
- 2026-11-27 Claude·조영우: PR #42 사용 이력 확인. H26-01~10(브로슈어 없는 10문항)은 11/26~27 실험 묶음 '처음 보는 55·116문항'에 들어가 #45·#49·추론 설정·토큰 ① 결정에 쓰였으므로 독립 시험에서 뺀다. H26-11~30(브로슈어 20개)은 아무 실험에도 쓰지 않았다(실측: 실험 질문 파일 대조). 그중 H26-23~30은 개발용 B26 문항의 표현 변형이라, 후보 고정 뒤 독립 확인 집계는 **H26-11~22(12개)**로 하고 변형 8개는 따로 본다.
- 2026-11-26 Codex·조영우 요청: Day-5 공식 PDF 6종 시험용 30문항을 정리했다. 짝 10, 복수 문서 12, 표현 변형 8. 후보 고정 후 한 번만 사용한다.
- 2026-11-27 08:25 KST Claude·안중섭: 브랜치 `feat/1127-brochure-on`(PR #54 다음에 합침)이 제품 브로슈어 스위치 `retrieval.include_brochure_documents`를 `true`로 켠다. 실제 API 실측(`8457ee5` 끔/켬 각 2회, 끔·켬 같은 채점 세션, AI 채점): 직접 만든 브로슈어 36문항 54.4 → 88.0, 설명서 6세트 평균 −0.5(우연 범위 안), 문항당 토큰 차이 1% 안. **이 `main`을 받은 PC는 `data/processed/brochure_chunks.jsonl`(SHA-256 `6544de73…c667`)이 없으면 서버가 시작하지 않는다**: `python scripts/build_brochure_chunks.py --download` → 해시 확인 → `python scripts/build_official_index.py`. 단위 테스트는 브로슈어 파일이 있어도 없어도 573개 통과(실측).
- 2026-11-26 21:52 KST Claude·안중섭(워크플로 요청): 로컬 브랜치 `feat/1126-brochure-integration`에 제품 브로슈어 검색 통합을 넣었다(위 19:28 줄의 문제 1~8 해결). 스위치 `retrieval.include_brochure_documents` 기본값 `false` = `a3a23e3`과 같은 요청(오프라인 869번 질문 실행의 요청·순위·인용 해시 차이 0, 실측), 단위 테스트 573개 통과(실측). 켠 상태 오프라인 BM25 실측: 직접 만든 브로슈어 질문 36개에서 생성에 보낸 브로슈어 정답 쪽 0/44 → 37/44, 공개 세트는 설명서 정답 쪽이 빠진 문항 3개·새로 든 문항 3개. 실제 API 미측정이라 켜지 않는다. 푸시·PR 안 함.
- 2026-11-26 19:28 KST Claude·안중섭(워크플로 요청): 로컬 브랜치 `feat/1126-brochure-integration` = `main`(`a3a23e3`) + 브로슈어 조각 브랜치(`e83dcac`) 병합(`5f9d0ff`). 브로슈어 재빌드 2회 모두 158개·SHA-256 `6544de73…ac667`(앞선 재빌드와 같음), 단위 테스트 545개 통과(실측). 공식 경로는 아직 브로슈어 청크를 읽지 않고, 그대로 넣으면 공식 문서 ID·각주·`cells` 읽기·쪽 이어짐에서 문제가 생긴다(작업 기록 맨 아래 1~8, 코드 미변경). 푸시·PR 안 함.
- 2026-11-26 Codex·Claude·양성용: 브랜치 `codex/day4-query-embedding-cache`(`ee690a2` 위)에 질문 임베딩 파일 캐시를 넣었다. 설정 `retrieval.query_embedding_cache` 기본값 `false`라 끄면 지금과 같은 요청(같은 저장 벡터·가짜 생성기로 공개 18문항 18/18, 실측). 켜고 재시작하면 임베딩 호출 18→0, 생성 호출은 18 그대로. 인용 페이지 일치는 끔·켬 모두 17/18이라 재현성 개선은 이 표본에서 관측되지 않았다. 2차 후보 결정 전 `main` 병합 보류. 상세 `reports/1126_query_embedding_cache_validation.md`.
- 2026-11-26 11:02 KST Codex·안중섭: PR #43에서 제목과 본문 모두 질문 토큰이 겹치지 않는 추가 근거를 거른다. 기존 평가 217문항의 생성 요청은 변경 0건, 전체 테스트 515개 통과. PR #44와는 로컬 통합본에서 세 파일 충돌을 해결하고 테스트 528개 통과.
- 2026-11-26 10:28 KST Claude·안중섭: 브랜치 `feat/1126-v6-coverage`(V6) = `fix/1126-coverage` 위에서 근거 수 늘리기 A안을 `configs/official.yaml` 에서 켠다(`context_budget_extra: 2`, `context_budget_extra_chars: 150`, 실측한 `7502b0f` 와 같은 요청). 실제 API 한 채점 세션(2회 중 낮은 점수, V5 → V6): 처음 보는 추론형 30 80.6 → 83.0, 추론형 B 30 64.1 → 70.0, 어려운 15 69.0 → 66.6, 어려운 15 B 62.0 → 66.7, 개발용 112 92.7 → 93.0. 문항별로는 어려운 4세트 오름 11·내림 7이라 이득은 작다. 토큰은 어려운 문항 약 +10%, 개발용 +2.1%. 1차 제출이 기록되기 전에는 병합하지 않는다. 병합하면 PC 공식 서버를 새 `main` 커밋으로 다시 켜야 제출 코드와 같아진다.
- 2026-11-26 09:57 KST Claude·안중섭: 브랜치 `fix/1126-coverage` = V5(`d3bb385`) + 근거 수 늘리기 A안 스위치 3개(`fix/1126-cov-a`) + 검토 반영(더하는 근거에서, 적용 모델이 원문에 명시됐는데 질문 모델이 하나도 없는 후보는 건너뜀). 공식 설정은 끈 그대로라 V5 와 같은 글자를 보낸다(오프라인 19줄 바뀐 요청 0, 테스트 513개 통과). 켠 값(`context_budget_extra: 2`, `context_budget_extra_chars: 150`)은 시험 브랜치 `test/1126-coverage-on`(병합하지 않음, 가드가 든 새 끝 커밋)에만 있다. 오프라인 실측(가드 뒤): 보낸 근거의 정답 쪽 비율(실제 근거 순서 / BM25 순서) reason30 68.2 → 75.3 / 64.7 → 71.8, 개발용 112 97.0 → 97.7 / 92.4 → 92.4, 입력 글자 어려운 세트 +10.8~14.8%, 개발용 112 +2.8~3.4%. 공개 세트에서 더한 근거가 만든 새 '모델 목록에 없음' 줄 32 → 6. 실제 API 미실행 — 한 채점 세션 A/B 로 확인하기 전에는 켜지 않는다.
- 2026-11-26 10:10 KST Claude·안중섭(양성용 리뷰 P1): 브랜치 `fix/1126-footnote-ids`(`3cc100c` 위). 표 행 뒤에 같은 쪽 다른 청크에서 더한 각주 줄의 출처 청크 ID를 보낸 근거 기록(`generation_context_chunk_ids`, 표 직답 경로는 `context_chunk_ids`)과 같은 근거의 보조 인용에 넣는다. 모델 입력은 그대로(오프라인 1,049 문항-실행 요청 해시 바뀜 0), 공식 evidence 도 그대로(같은 쪽이라 중복 제거됨). 테스트 511개 통과. 자세한 내용은 작업 기록 맨 아래.
- 2026-11-26 06:55 KST Claude·안중섭: 브랜치 `fix/1126-v5` 는 `fix/1126-accuracy`(V4) 위에 좁은 정확도 스위치 6개를 더 켠다(V5: '…참조' 절·상위 관련 모델 절 따라가기, 모델 전용 절, 조건별 표의 같은 행, 각주로 좁힌 행 범위, 모델 묶음 절차 뒷부분, 같은 소제목 먼저). 실제 API 한 채점 세션(2회 중 낮은 점수): V5 스위치가 요청을 바꾼 11문항 중 5개 오름·내림 0, 개발용 112 91.6 → 92.2, 함정 31 96.8 → 100.0. 처음 보는 세트(reason30b·max15)는 요청이 바뀌지 않아 V4와 같다. 토큰 +0.1%. 병합 뒤 PC 공식 서버를 새 `main` 커밋으로 다시 켜야 제출 코드와 같아진다.
- 2026-11-26 03:55 KST Claude·안중섭: 브랜치 `fix/1126-accuracy` 가 정확도 스위치 6개(표 칸 열 이름, 쪽 넘김 행, 묶은 이름, 답 빠짐 줄이기, 표 칸 각주 번호 2개)를 `configs/official.yaml` 에서 켠다. 실제 API 실측(한 채점 세션, 2회 실행 중 낮은 점수): fresh30 87.2 → 91.9, 개발용 112 91.1 → 93.1, 함정 31 90.8 → 97.3, 처음 보는 추론형 30 71.2 → 77.7 (`main` 과 같은 글자 → 켬). 다만 새로 만든 처음 보는 추론형 30문항 B에서는 68.3 → 67.1 로 차이가 없었다. 토큰 약 +3%(fresh30 3,054 → 3,158). 병합 뒤 PC 공식 서버를 새 `main` 커밋으로 다시 켜야 제출 코드와 같아진다. A안(토큰 절약 4개)은 그대로 끔.
- 2026-11-25 23:47 KST Claude·안중섭: 토큰 절약 A안 스위치 4개 추가, 기본값 끔 = `b037af1`과 같은 프롬프트(오프라인 실측), 실제 API 미실행. 브랜치 `perf/1126-token-diet-a`, 자세한 내용은 작업 기록 맨 아래.
- 2026-11-25 18:25 KST Claude·안중섭: 공식 답변 경로가 빠른 설정 가이드 2종도 함께 검색한다(`retrieval.include_companion_documents: true`, PR #33). **`main`을 받은 PC는 `data/processed/companion_chunks.jsonl`이 없으면 공식 서버가 시작할 때 멈춘다** — README "빠른 설정 가이드 2종"의 두 줄을 한 번 실행한다. 실제 API 실측(처음 보는 30문항 2회 실행, 문항별 낮은 점수, AI 채점): 가이드 끔 59.9 → 켬 76.2, 어제 제출 코드 `d7d794c`는 60.5. PR #31(`59f41d2`)도 같은 날 병합됐다. 단위 테스트 367개 통과. 공식 제출과 서버 재시작은 안중섭이 진행한다.

- 2026-11-24 Codex·안중섭: 제출 후보 `perf/1124-budget-grounded`의 기본 생성 프로필을 `budget`으로 설정했다. 기존·신규 100문항 각각 두 회차에서 답변 97.50~99.00%, 토큰 절감 52.92~53.45%, 단위 테스트 266개 통과를 확인했다.

- 2026-11-24 ChatGPT·양성용: PR #24 리뷰와 재검토에서 확인한 복합 질문, 불명확한 표 연결 방식, 단일 팩스 작업의 중복 명칭 판정을 보완했다. 전체 테스트 248/248 통과, 오프라인 Hit@5 89/89와 생성 근거 정답 페이지 89/89 유지. 재검토 후 추가 차단 이슈는 없으며, 공식 모델 재평가는 미실행이다.
- 2026-11-24 ChatGPT·양성용: main `79baed9` 기준 기능 지원 범위 판별 결함 3종을 별도 브랜치에서 수정했다. 전체 테스트 241/241 통과, 오프라인 Hit@5 89/89 유지, 기존 강제 미지원 판정 비교 83건에서 변경 0건. 공식 모델 재평가와 PR 병합은 미실행이다.

- 2026-11-24 13:31 KST 브랜치 `feat/1124-official-api-eval`: 원격 `main`의 PR #19·#20·#22 통합 상태를 로컬 고난도 평가·리뷰 보완과 병합했다. 전체 테스트 **228개 통과**, 비용 없는 오프라인 검색은 정답형 89문항 Hit@5 **89/89**, 생성 근거에 정답 쪽 **89/89**. Portal 작업은 미실행이다.
- PR #20은 변경 요청 리뷰가 남은 상태로 병합되었다. 리뷰 지적 중 모델명 단위 오탐, 실제 근거 출처, 범위 출처 구분, 설정값·Windows 인코딩·요청 시간 제한을 현재 로컬 통합에서 보완했다. PR #21은 PR #22까지 반영해 충돌을 해소한 뒤 2026-11-24 13:31 KST에 병합했다.
- 기존 32문항 재시험의 실측 만점(Composite/Answer/Evidence/Abstention 100%, False Answer 0/8, P95 3.87초)은 원격 통합 기록을 보존했다. 이번 통합 뒤에는 비용 절감을 위해 공식 모델을 다시 호출하지 않았다.
- 별도 고난도 20문항은 기존 공식 PDF 2종 원문 대조 20/20, 기존 100문항과 동일 문구 0건이다. 공식 파이프라인 1회 실측 Answer 77.5%, Evidence 88.9%, Hit@5 95.0%, P95 5.32초. [보고서](reports/1124_official_high_difficulty20.md)
- 2026-11-23 20:40 KST 브랜치 `perf/1123-official-retrieval-context`(Claude, 안중섭 요청): 공식 경로 검색·근거 개선. 키 없이 잰 BM25 쪽 정답형 89문항 Hit@5 73→88, 생성에 넘긴 근거에 정답 쪽 70→88. 공식 하이브리드·생성 재측정은 미실행. [오프라인 실측 보고서](reports/1123_official_retrieval_context_offline.md)
- 2026-11-23 18:28 KST 코드 점검 기준은 PR #16까지 병합한 `af22f06`이다. 안중섭 PC에서 v0.4 청크 4,068개, 전체 테스트 113개 통과, 해당 청크의 공식 색인 미생성을 확인했다. 기존 제출·포털 기록은 각 실행 시점의 결과다. [보안·구조·공식 규격 점검](reports/1123_code_security_review.md)

- 저장소: PR #1~#8과 #11이 `main`에 병합됐다. 공개 DEV 개선과 Portal Preflight 기록까지 반영된 기준 커밋은 `e5f6380`이다.
- 현재 담당: 안중섭(데이터), 양성용(검색·공식 API 통합), 장충만(생성·화면), 조영우(평가·재현·통합). 최신 작업은 `docs/START_HERE.md`를 따른다.
- 자료: 공식 PDF 2종 SHA-256 일치. 원문은 `data/raw/`에만 두고 Git에 올리지 않는다.
- 데이터: 청커 v0.3·규약 v0.4, PyMuPDF 1.26.7에서 청크 4,068개. 팩스 18개·USB 8개 청크의 적용 모델을 MFC-T930DW로 제한했고 다음 소절에서 해제됨을 확인했다.
- 검색: BM25/A/B/C와 쿼리 리라이트가 동작한다. 공식 API 경로는 사양 표 행 제목 신호를 추가해 공개 DEV 정답 청크 Hit@5 8/8을 로컬에서 확인했다.
- 생성: `gpt-6-luna`와 로컬 Qwen2.5-3B를 같은 근거·프롬프트로 비교했다. 내부 50문항 초안은 Luna Answer 87.0%·Evidence 95.3%·P95 3.56초, Qwen Answer 54.0%·Evidence 67.4%·P95 6.43초다. 정확도는 사람 채점 확인 전이다.
- 화면: Streamlit에서 생성 모델별 답변·근거·적용 모델·토큰·비용을 비교할 수 있다.
- 공식 API v2: 공개 DEV 10문항 로컬 실호출에서 Answer 10/10, Evidence 8/8, Abstention 2/2, P95 2.63초였다. 임시 외부 Endpoint를 등록했고 Portal Preflight 전체 PASS를 확인했다. 공식 제출은 미실행이다.
- 협업: PR #5~#8·#11이 병합됐다. PR #9·#10은 최신 `main`과 충돌하며 변경 요청 리뷰를 남겼다. 초기 PR #1~#4는 리뷰 없이 병합된 기록을 그대로 보존한다.
- 검증: 최신 `main` + API v2 결합 상태 전체 테스트 결과는 이 작업 기록 맨 아래에 남긴다.
- 미확인: 전체 DEV 예산, ADF 사양 행 적용 범위, 고정 Endpoint 운영 여부, 사람 채점 완료 지표.
- 금지: PDF·청크·임베딩·색인·`.env`·API 키·비공개 문항은 커밋하지 않는다. 포털 작업은 명시 승인 뒤에만 수행한다.

## 조영우 부재 중 인수인계 (11/21 토 ~ 11/24 화, 11/25 수 복귀 예정)

**준비된 것 (11/20 조영우·Claude)**
- 평가 실행기 `scripts/run_eval.py`
  - 문항당 60초 제한, 네트워크·5xx만 1회 재시도
  - 상태를 구분해 기록한다: 답변 / 근거 없음 / 검색 오류 / 생성 오류 / 파이프라인 오류 / 시간 초과
- 채점기 `scripts/score_run.py`
  - 발제문 지표와 분모로 계산한다: Answer/Evidence Accuracy, Hit@5, Abstention, 평균·P50·P95 지연, 토큰, 비용, 성공률·시간 초과율, 캐시 적중/미적중
  - 공식(`public_dev`)과 내부(`extended`) 질문을 따로 집계한다.
  - 사람 채점표 `grading_sheet.csv`를 만든다.
- 비교표 `scripts/compare_runs.py`: A/B/C 실행이나 생성 모델 2개를 한 표로 비교한다.
- 파이프라인 연결 약속: `src/brag/tracing.py` 맨 위 설명. 함수 하나 `answer(question, trace)`만 만들면 된다.
- 내부 검증 질문 50개: `eval/extended_questions.jsonl`(읽기용 `eval/extended_questions.md`). PR #2를 병합하면 `main`에 들어온다.
- PDF → 조각(PR #1), BM25 검색과 `answer()` 연결(PR #2): 화면에서 질문하면 실제 근거 페이지가 나온다. 생성 모델은 아직 없다.

**부재 중 팀원이 할 일** (2026-11-20 오후 갱신: A/B/C 검색 연결과 생성 코드는 이미 `main`에 있다)
0. **모두**: `docs/START_HERE.md` 2절대로 설치·재실행하고 결과를 이 파일에 남긴다. 그다음 4절의 자기 Claude 요청문으로 작업한다.
1. **데이터(안중섭)**: 조각 원문 대조 표본 20개, "이 기능은 X에서 사용할 수 있습니다" 문장 처리.
2. **검색(양성용)**: 풀링 판정 규칙, 재정렬 후보 수·결합 방식 비교(연습용으로만).
3. **생성·화면(장충만)**: 외부 API 전송 정책·예산을 강사님께 확인 → 허용되면 생성 모델 2개 비교(`BRAG_REPLAY_RUN`), 화면 다듬기.
4. **누구든**: 공개 개발 질문 10개를 받으면 `eval/dev_questions.jsonl`에 넣는다. 형식은 `docs/data_contract.md` 5절, `origin: "public_dev"`로 한다.
4. **실험 이름 규칙(제안)**: `--run-id 1123_A_vector`, `1123_B_rrf60`, `1123_C_rerank` 식으로 날짜_구성_설정. 같은 질문 파일로 돌린다.
5. 실행 후 `reports/<run_id>.md`(원문 없음)를 커밋하고, 결과 요약을 이 파일에 남긴다.
6. 결정이 필요하면 `docs/plan_and_roles.md` 3절 규칙을 따른다. 그래도 판단이 어려우면 팀 회의에서 정한 결정 담당자가 정한다.

**조영우 복귀 후(11/25)**: 쌓인 `runs/`·`reports/`로 실패 분석(검색 누락·다른 모델 인용·부당 거부)과 개선 전후 비교를 한다.

## 작업 기록

### 2026-11-20 — Codex

- 과제 및 평가 기준을 검토하고 팀 노션을 기본 서식으로 생성했다. 팀 페이지는 AX2반의 11/19~11/27 RAG 프로젝트 구역에 배치했다.
- PDF 링크와 RRF, BGE-M3, ColPali, Lost in the Middle 관련 논문을 확인했다. 위 기술 방향은 실험 전 제안이다.
- 이 기록을 작성한 환경에서는 `C:\dev\rag-teamwork`의 Git 상태 확인이 권한 거부로 실패했다. 실제 로컬 폴더와 GitHub 연결, 기존 작업물 및 팀의 최신 결정은 확인되지 않았다.
- 다음 작업: Claude가 로컬 상태와 팀 저장소를 먼저 확인하고 이 기록을 프로젝트 안에 배치한 뒤, 팀원 작업과 충돌하지 않는 범위에서 개발 준비를 진행한다.

### 2026-11-20 — Claude (조영우 요청)

**확인한 상태 (실측)**
- `C:\dev\rag-teamwork`: 비어 있었음, Git 저장소 아니었음.
- 팀 GitHub `KANT-2/rag-agent-team10000`: 비공개, `isEmpty: true`, 브랜치·이슈·PR 0개. gh 로그인 계정 `cyw0927`은 ADMIN 권한. collaborator 목록에 25명이 있어 팀원 4명의 계정은 구분하지 못함.
- 합칠 기존 협업 기록 없음 → Codex 기록 원본을 `AI_WORKLOG.md`로 복사(원본은 그대로, SHA-256 일치 확인).
- 공식 PDF URL HEAD 요청: 둘 다 200 OK. 잉크젯 8,739,442 B(Last-Modified 2024-12-11), 레이저 6,680,155 B(Last-Modified 2023-10-26). **PDF 다운로드는 하지 않음.**
- `support.brother.com/robots.txt`의 `User-agent: *` 규칙에 PDF 경로 금지 없음.
- 조영우 PC: Python 3.12.10, RTX 5060 Laptop 8GB, RAM 31GB. 설치된 패키지: pymupdf, kiwipiepy, streamlit, pyyaml, python-dotenv. 미설치: torch, FlagEmbedding, sentence-transformers, BM25 라이브러리, openai, anthropic. Ollama 없음. API 키 환경변수(OPENAI/ANTHROPIC/GOOGLE 등) 없음.
- 공유받은 논문 6편(BM25, RRF, BGE-M3, monoBERT 재정렬, Lost in the Middle, ColPali)에서 핵심 내용 확인 → `docs/research_notes.md`.
- 조영우가 발제문 전문을 대화로 공유함. 요약을 `docs/requirements_checklist.md`에 반영(전문은 저장소에 넣지 않음).

**작업 내용과 변경 파일** (모두 새 파일, 커밋 전)
- `git init -b main`, `origin` 추가.
- `AI_WORKLOG.md`(이 파일, 상태 스냅샷 절 추가), `AGENTS.md`(공통 규칙), `CLAUDE.md`(AGENTS.md 불러옴), `README.md`
- `.gitignore`(PDF·정제 결과·색인·.env·eval/private·runs 제외), `.env.example`, `requirements.txt`(최소 의존성)
- `configs/sources.yaml`(PDF 2종 URL·대상 모델), `scripts/fetch_sources.py`(다운로드·SHA-256·쪽수·manifest 기록)
- `docs/requirements_checklist.md`, `docs/plan_and_roles.md`(역할·일정 **제안**), `docs/data_contract.md`(청크·로그·평가 형식 초안), `docs/research_notes.md`
- `eval/README.md`, `eval/questions.example.jsonl`(형식 예시, 가짜 질문)

**실행한 검증과 결과**
- `python -m py_compile scripts/fetch_sources.py` → 성공.
- `python scripts/fetch_sources.py --check-only` → 두 URL 모두 200, 종료 코드 0. (다운로드 경로·해시 계산 경로는 **미실행**: 다운로드 승인 전)
- `eval/questions.example.jsonl` JSON 파싱 → 성공.
- `git check-ignore`: `data/raw/*.pdf`, `.env`, `eval/private/`, `indexes/`, `runs/`, `*.pdf` 무시됨 / `.env.example`, `data/manifest/sources_manifest.json`은 커밋 대상 확인.

**미해결 문제**
- 공개 개발 질문 10개, 생성 모델·예산·키, 외부 API로 매뉴얼 내용 전송 허용 여부 미확인.
- 역할 분담·브랜치 규칙은 팀 합의 전.
- RTX 5060(Blackwell)은 CUDA 12.8 이상용 PyTorch 빌드가 필요할 것으로 예상 — 설치해서 확인해야 함.
- Brother 매뉴얼에 절별 "관련 모델" 표기·모델 한정 각주가 실제로 어떤 형태인지 PDF를 열어 확인해야 함(데이터 규약의 전제).
- (해결) 초기 커밋·푸시: 다음 기록에서 `2afd3ba`로 푸시 완료.

**다음 담당자가 이어서 할 일**
1. (완료) 초기 커밋·푸시(`2afd3ba`) → 팀원들이 clone.
2. (팀) `docs/plan_and_roles.md` 역할 확정, 공개 질문·모델·예산 확인 후 `docs/requirements_checklist.md` 1절 갱신.
3. (데이터 담당 또는 Codex) `python scripts/fetch_sources.py`로 PDF 수집 → manifest 커밋 → 쪽수 466/633 대조 → 표·각주·"관련 모델" 표기 표본 조사 후 `docs/data_contract.md` v0.2.
4. (평가 담당) 평가 실행기·지표 스크립트 뼈대(60초 제한, 1회 재시도, P50/P95).

### 2026-11-20 — Claude (조영우 요청: PDF 다운로드, main에 커밋·푸시)

**작업 내용과 변경 파일**
- `python scripts/fetch_sources.py` 실행 → `data/raw/inkjet_ko.pdf`, `data/raw/laser_ko.pdf` 저장(커밋 안 함), `data/manifest/sources_manifest.json` 생성(커밋).
- PDF 구조 조사(PyMuPDF, 조사용 임시 스크립트는 저장소 밖) → `docs/data_contract.md` 0절 추가.
- `docs/requirements_checklist.md` 1번 항목 완료 표시, 이 파일의 상태 스냅샷 갱신.
- 초기 설정 전체를 `main`에 커밋하고 `origin`에 푸시.
- 조영우는 "그건 깃에도 올려"라고 요청했으나, PDF 원문은 발제문·팀 규칙상 커밋 금지라서 **해시·URL·크기·수집 일시가 담긴 manifest만 커밋**했다.

**실행한 검증과 결과 (실측)**
- 다운로드: 종료 코드 0. 크기가 서버 Content-Length와 일치(경고 없음).
  - inkjet_ko: SHA-256 `8887de50224f50958ce4652873feb1761904176854e3f70517e6710a9d401287`, 8,739,442 B, 466쪽
  - laser_ko: SHA-256 `b53fe97856ebb4cf5c7c1a1f0c21893452bd70337363a4e16e4f5b64e0992280`, 6,680,155 B, 633쪽
- `--verify` 모드 재실행: 같은 해시, 종료 코드 0.
- 구조 조사 결과(표지 모델, `관련 모델:` 줄 126/226쪽, 이미지 쪽 0, 인쇄 쪽 번호 차이)는 `docs/data_contract.md` 0절 참고.

**미해결 문제**
- "ADF 모델", "무선 모델", "특정 모델"처럼 기능으로 한정한 표현 → 기능별 모델 표가 필요(미작성).
- `관련 모델:` 목록의 줄바꿈, 절 안의 모델별 값 나열 처리 규칙은 파서에서 구현·검증 필요.
- PyMuPDF 표 탐지 정확도(행·각주 연결)는 표본 대조 전이라 미확인.
- 공개 개발 질문, 생성 모델·예산은 여전히 미확인.

**다음 담당자가 이어서 할 일**
1. (팀원 전원) `git clone` → README 빠른 시작대로 PDF를 받아 **해시가 위 값과 같은지** 확인.
2. (데이터 담당 / Codex) 파서 v0.1: 브레드크럼·제목·`관련 모델:` 추출 → 청크 생성 → 표본 20개를 원문과 대조.
3. (데이터 담당) 기능→모델 표(ADF·팩스·무선·터치스크린 등)를 사양 절에서 작성.

### 2026-11-20 — Claude (조영우 요청: 작업지시서 검증)

**작업 내용**
- Codex가 작성한 `TEAM_TASK_GUIDE.md`를 다음 자료와 대조했다.
  - 공식 발제문(조영우 공유), 저장소 상태
  - `README.md`, `AI_WORKLOG.md`, `docs/data_contract.md`, `docs/plan_and_roles.md`, `docs/requirements_checklist.md`
  - 로컬 PDF 실측
- 검증·수정본을 `docs/TEAM_TASK_GUIDE.md`에 저장했다. 원본 2개(Codex 폴더, Downloads)는 sha256 `08A0D0EC…24AF`로 동일하며 수정하지 않았다.
- 자세한 발견 사항과 수정 내용은 `docs/TEAM_TASK_GUIDE.md` 맨 아래 "검증 기록" 표에 있다. 요약은 다음과 같다.
  - **필수 누락 보완**
    - 메타데이터 document_type·version·collected_at
    - 범위 밖 모델 제외
    - Abstention, P50/P95, 성공률·시간 초과율, 비용 기준
    - 시간 초과 상태
    - 모든 팀원 PR·리뷰 참여
  - **잘못된 설명 수정**: Hit@5 분모는 정답형 문항이다.
  - **역할 중복 정리**: 생성 모델 비교는 장충만이 실행하고, 조영우가 같은 채점 기준으로 검증한다.
  - **일정 의존 관계 보완**
    - 조영우의 부재 전 산출물(채점 스크립트·내부 질문)을 명시했다.
    - 담당별 일정표와 넘김 시점을 추가했다.
  - **기록 충돌 정리**: 공식 기록은 `AI_WORKLOG.md`와 PR로 통일하고, 개인 일지는 선택으로 했다.
  - **초보자 보조**: 시작 명령과 용어 풀이를 추가했다.
- **Claude 이전 문서의 오류 수정**: `docs/requirements_checklist.md`, `docs/research_notes.md`에 "45%/45문항"으로 잘못 적혀 있었다. 유사 제품 20 + 복합 조건 20 = **40**이 맞다.
- **데이터 규약 v0.2** (`docs/data_contract.md`)
  - "`관련 모델:` 줄이 없으면 전 모델 적용" 규칙을 철회했다.
  - `unresolved`, `inline_model_list`, `capability_map` 값을 추가했다.
- `docs/plan_and_roles.md`: 역할 표에 작업지시서의 임시 담당을 반영하고 작업지시서 링크를 추가했다.
- `README.md`: 문서 목록에 작업지시서를 추가했다.

**변경 파일**
- 새 파일: `docs/TEAM_TASK_GUIDE.md`
- 수정: `docs/data_contract.md`, `docs/requirements_checklist.md`, `docs/research_notes.md`, `docs/plan_and_roles.md`, `README.md`, `AI_WORKLOG.md`

**실행한 검증과 결과 (실측)**
- `git fetch`, `gh pr list`, `gh issue list`: 원격은 `main`의 `2afd3ba` 하나뿐이고 다른 팀원의 브랜치·PR·이슈는 없었다. 로컬 작업 트리도 깨끗했다.
- PDF 쪽 단위 분석(PyMuPDF + 정규식, 임시 스크립트는 저장소 밖)
  - `Home >`으로 시작하는 쪽: 잉크젯 311쪽, 레이저 437쪽
  - 그중 `관련 모델:` 줄이 있는 쪽: 126 / 226쪽
  - 그 목록이 다음 줄로 이어지는 쪽: 3 / 165쪽
  - 이 줄이 없는데 본문에 모델명이 있는 쪽: 58 / 53쪽
  - 이 줄이 없는데 기능 한정 표현이 있는 쪽: 13 / 24쪽
- 쪽 단위 집계라서 절 단위로는 원문 대조가 필요하다(미실행).

**미해결 문제**
- 작업지시서의 역할·일정은 팀 합의 전이다.
- 주말 작업 여부에 따라 5절 일정이 달라진다.
- `unresolved` 조각을 검색에서 어떻게 다룰지는 팀 회의 안건이다.
- 공개 질문, 생성 모델·예산, 외부 전송 허용은 여전히 미확인이다.
- (해결) 이번 변경은 `17010db`로 커밋해 팀 GitHub `main`에 푸시 완료했다.

**다음 담당자가 이어서 할 일**
1. (조영우) 팀 회의에서 `docs/TEAM_TASK_GUIDE.md` 7절 안건을 정한다.
2. (안중섭) 작업지시서 4.1을 시작한다. 예시 조각 20개를 가능하면 11/20에 양성용에게 넘긴다.
3. (조영우) 부재 전에 채점 스크립트 뼈대와 내부 검증 질문을 준비한다(작업지시서 4.4).

### 2026-11-20 — Claude (조영우 요청: Codex README 수정안 반영, `--verify` 동작 점검)

**작업 전 확인 (실측)**
- `git fetch` 결과 원격은 `17010db` 하나뿐이고 다른 팀원의 변경은 없었다. 로컬 작업 트리도 깨끗했다.
- README 수정안 원본 2개(Codex 폴더, Downloads)는 sha256 `6AF3D3BE…`로 같았다. 원본은 수정하지 않았다.

**`--verify` 동작 점검 (실측, 저장소 사본에서 시험)**
- 기존 스크립트에서 PDF 사본 끝에 1바이트를 붙인 뒤 `--verify`를 실행했다.
  - manifest의 팀 기준 해시가 손상된 파일의 해시로 **덮어써졌다**(sha256, size_bytes, updated_at 변경).
  - 종료 코드는 0(성공)이었다. 크기 경고만 출력됐다.
  - 즉 팀원이 `--verify`를 실행해도 원본과 비교할 수 없고, 바뀐 manifest를 커밋하면 팀 기준값이 망가질 위험이 있었다.
- Codex 수정안은 이 위험을 "manifest의 해시를 따로 확인"하라는 안내로 우회했다. 이번에는 스크립트를 고쳐서 원인을 없앴다.

**작업 내용과 변경 파일**
- `scripts/fetch_sources.py`
  - 기본 실행과 `--verify`는 커밋된 manifest와 **비교만** 한다. 결과는 `[일치]`/`[불일치]`이고, 불일치면 종료 코드 1이다. 비교 대상은 sha256·크기·쪽수다.
  - manifest는 다음 두 경우에만 기록한다.
    - 해당 문서가 manifest에 아직 없을 때(최초 수집)
    - `--update-manifest`를 명시했을 때
  - 기존 PDF가 있으면 다시 받지 않는다. `--force`로만 다시 받는다.
  - `--check-only`: 서버 크기·수정일이 팀 기록과 다르면 "주의"를 출력한다.
  - Windows 콘솔(cp949)에서 출력 오류가 나지 않게 특수 기호를 빼고, 출력 오류 대비를 추가했다.
- `README.md`: Codex 수정안을 바탕으로 실제 상태에 맞게 다시 썼다.
  - 상태: "PDF 준비됨"을 "수집 스크립트·출처 기록 준비, PDF는 각자 받음"으로 고쳤다.
  - 프로그램 설명을 **계획**으로 표시하고, 시간 초과 상태를 추가했다.
  - 명령별 동작과 파일 변경 여부 표를 추가했다.
  - PDF 확인 방법을 추가했다.
    - 스크립트 `--verify`
    - 스크립트 없이 쓰는 `Get-FileHash` 비교 명령
    - 팀 기준값 표
    - manifest가 실수로 바뀌었을 때 `git restore`로 되돌리는 방법
  - 폴더 표: 있는 폴더와 **계획** 폴더를 구분했다(`src/brag/`, `data/processed/`, `indexes/`, `runs/`, `reports/`).
    - 빈 폴더는 Git이 기록하지 않고 담당자의 구조 결정을 앞지를 수 있어서, 폴더를 미리 만들지 않았다.
  - `Activate.ps1` 실행 정책 오류 대처 방법과 `git pull` 안내를 추가했다.
- `docs/TEAM_TASK_GUIDE.md`: 0절 시작 명령에 `--verify`와 결과 읽는 법을 추가했다. 4.1-1을 같은 방식으로 수정했다.
- `AI_WORKLOG.md`: 상태 스냅샷의 "푸시 전" 문구를 바로잡고(17010db는 푸시됨), 이 기록을 추가했다.

**실행한 검증과 결과 (실측)**
- **README 처음 시작하기 절차 재현**: 저장소 사본에서 새 가상환경을 만들어 실행했다.
  - `py -3.12 -m venv`, `python -m pip install -r requirements.txt` → 설치 성공. `pip list` 기준 pymupdf 2.1, PyYAML 6.0.3.
- **새 스크립트 동작 시험** (사본에서, 실제 저장소의 manifest와는 별개)

  | 경우 | 결과 | 종료 코드 | manifest 변경 |
  | --- | --- | --- | --- |
  | A. PDF 없이 `--verify` | "먼저 받으세요" | 1 | 없음 |
  | B. 정상 PDF로 `--verify` | 2건 `[일치]` | 0 | 없음 |
  | C. 손상 PDF로 `--verify` | `[불일치]`, sha256·크기 차이 표시 | 1 | 없음 |
  | D. 손상 PDF가 있는 상태에서 기본 실행 | 다운로드 없이 `[불일치]` | 1 | 없음 |
  | E. `--force` | 2건 다시 받은 뒤 `[일치]` | 0 | 없음 |
  | F. `--check-only` | 서버 정보 출력 | 0 | 없음 |
  | G. `--verify --update-manifest` | 기록함(크기 경고 출력) | 0 | 있음(의도대로) |
  | H. manifest에서 문서 하나를 지운 상태 | 그 문서만 "최초 기록" | — | 있음(의도대로) |
  | I. `--check-only --update-manifest` | 거부 | 2 | 없음 |

- **실제 프로젝트에서 `--verify`**: 2건 `[일치]`, 종료 코드 0. `git status`에서 manifest 변경 없음.
- **README의 `Get-FileHash` 비교 명령**: 정상 PDF는 2건 "일치", 손상 사본은 "불일치"로 나왔다.
- `python -m py_compile scripts/fetch_sources.py`: 성공.

**미해결 문제**
- `requirements.txt`는 아직 하한(`>=`)만 있고 버전을 고정하지 않았다. 최종 제출 전에 고정이 필요하다.
- 다른 팀원 PC에서의 실행은 미확인이다.
- (해결) 이번 변경은 `aacbf6f`로 커밋해 팀 GitHub `main`에 푸시 완료했다.

**다음 담당자가 이어서 할 일**
1. (팀원 전원) `git pull` 후 README의 "처음 시작하기"를 실행하고, `--verify` 결과(`[일치]` 여부)를 이 파일에 남긴다. 이것이 팀원 재실행 증빙의 첫 기록이 된다.

### 2026-11-20 — Codex

- GitHub `main`에서 기존 폴더와 README를 확인했습니다. `src/brag/README.md`와 `reports/README.md`를 추가하고 루트 README의 폴더 표를 갱신했습니다.
- GitHub에서 두 디렉터리와 README 링크가 표시되는 것을 확인했습니다. Python 기능 구현과 테스트는 이후 작업입니다.

### 2026-11-20 — Claude (조영우 요청: 부재가 11/21부터로 앞당겨져 주말 할 일을 오늘 처리)

- 병합 메모: 이 작업 중 Codex가 `main`에 4개 커밋(`7f17782`~`8267c52`: `src/brag/README.md`, `reports/README.md`, README 폴더 표, 이 파일의 Codex 기록)을 먼저 올렸다. Claude 커밋을 그 위에 rebase했다.
  - README는 Codex의 "폴더 구조" 표 형식을 유지하고, 평가 도구·`tests/`를 반영해 칸을 갱신했다.
  - `src/brag/README.md`에 이미 있는 평가 모듈 행을 추가했다.
  - 강제 푸시는 하지 않았다.

**작업 내용과 변경 파일**
- 부재 일정 반영: `AI_WORKLOG.md`(프로젝트 정보, 인수인계 절 추가), `docs/TEAM_TASK_GUIDE.md`(전제, 4.4, 5절 일정표, 7절), `docs/plan_and_roles.md`(1~3절).
  - 기존 11/23~24를 **11/21~24**로 고쳤다. 복귀일 11/25는 기존 계획 기준이며 조영우 확인이 필요하다.
- 평가 도구 (새 파일)
  - `src/brag/tracing.py`: 파이프라인 함수 약속(`answer(question, trace)`), `Trace`, `RetryableError`·`RetrievalError`·`GenerationError`
  - `src/brag/runner.py`: 60초 제한(재시도 포함), RetryableError만 1회 재시도, 상태 구분, 토큰·비용 누적, 질문마다 즉시 기록, `verified:false` 질문 자동 제외, 설정 해시·질문 파일 해시·git 커밋 기록
  - `src/brag/metrics.py`: 발제문 지표와 분모, 공식/내부 그룹 분리, 캐시 적중/미적중 분리, 다른 매뉴얼 인용·부당 거부·근거 없이 답한 비율, 사람 채점표 입출력, 원문 없는 보고서
  - `src/brag/demo_pipeline.py`: 실행기 시험용 가짜 파이프라인(PDF·정답을 보지 않음)
  - `scripts/run_eval.py`, `scripts/score_run.py`, `scripts/compare_runs.py`, `configs/eval.yaml`
  - `tests/test_eval.py`: 단위 테스트 16개
- 내부 검증 질문 후보 (Claude가 보조 에이전트에게 맡겨 작성): `eval/extended_questions.candidates.jsonl`(25문항), `eval/extended_questions.candidates.md`(검증 체크리스트)
  - 유형: spec 5, howto 6, model_diff 7, complex 4, no_evidence 3. 이 중 3문항은 모델명만 바꾼 변형(`ext-mswap-*`)이다.
  - 문서: 잉크젯 12, 레이저 13
  - **모두 `verified: false`(사람 검증 전)**
- 문서
  - `docs/data_contract.md` 4절: 실제 로그 형식, `pipeline_error` 상태, `cost`/`cost_currency`, Hit@k 계산 기준
  - `eval/README.md`: 후보 검증 방법, 평가 실행 방법
  - `README.md`: 평가 실행 절, 폴더 표 갱신

**실행한 검증과 결과 (실측)**
- `python -m unittest discover -s tests -v` → **16개 모두 통과**(0.5초). 확인한 항목:
  - 백분위 계산
  - Hit@5 순위와 분모(정답 근거가 있는 정답형만)
  - Answer Accuracy 분모(전체 문항, 누락·시간 초과 0점)
  - Evidence 분모(거부 제외 정답형)
  - Abstention, 부당 거부, 다른 매뉴얼 인용
  - 비용 미산정 처리, 공식/내부 그룹 분리
  - 재시도 1회 제한(토큰 누적), 재시도 대상 외 오류는 재시도 안 함
  - 잘못된 반환값, 시간 초과 시 3초를 기다리지 않고 끊음
- 데모 파이프라인 전체 흐름
  - 첫 시도 실패를 흉내 냄 → `시도 2회` 후 answered
  - `--timeout 1.5`와 4초 지연 → `timeout`(1504ms), 성공률 50%·시간 초과율 50%
  - 채점표에 점수를 넣고 다시 채점 → Answer Accuracy 100%(근거 없음 자동 1점 포함), Evidence 0%
  - `compare_runs.py` 표가 출력됐다.
  - 같은 run-id로 다시 실행하면 기록을 지우지 않고 거부했다.
  - 데모 결과 폴더는 커밋하지 않도록 삭제했다.
- 질문 후보 검증
  - 에이전트의 검증 스크립트: 25행, ID 중복 없음, 쪽 범위·대상 모델·필수 필드 이상 없음(`ERRORS: none`)
  - 인쇄 쪽 번호가 `page.get_label()`과 일치했다.
  - Claude가 2문항을 원문 텍스트로 직접 대조했다.
    - `ext-model_diff-004`: 레이저 PDF 627쪽(인쇄 620) LAN 행 목록이 `DCP-L2605DW/DCP-L2640DW/HL-L2480DW/…`로 시작하고 HL-L2464DW가 없다.
    - `ext-model_diff-001`: 잉크젯 64쪽(인쇄 58) ADF 절 `관련 모델`에 DCP-T530DW가 없다.
  - 나머지 23문항은 사람 검증 전이다.

**PDF에서 새로 확인된 점 (질문 작성 중 에이전트 관찰, 데이터 담당 참고)**
- 레이저 일부 절은 `관련 모델`에 **범위 밖 모델만** 있다(예: 범용 인쇄, LDAP 인증, 인쇄 로그 저장, 수신 팩스 네트워크 전달). 대상 모델에는 없는 기능이다.
- 레이저 오류 메시지 표·드럼 재설정 등은 `관련 모델:` 줄 없이 **모델 그룹 소제목**으로 절차를 나눈다. 청킹할 때 이 소제목으로 나눠야 다른 모델 절차가 섞이지 않는다.
- ID 카드 복사(레이저 143쪽) 모델 그룹에 프린터인 HL-L2464DW가 들어 있다. 조작부 유형 기준 묶음이라 복사 기능 근거로 쓰면 오답이 될 수 있다.
- 사양표가 모델별 기능을 가른다.
  - 레이저: HL-L2464DW는 유선 LAN·ADF·에뮬레이션 목록에 없다. 대상 중 자동 양면 스캔·NFC는 MFC-L2885DW만 있다.
  - 잉크젯: 유선 LAN은 T830DW/T835DW/MFC-T930DW만 있다. DCP-T530DW에는 ADF가 없다.

**미해결 문제**
- 질문 후보 25개의 사람 검증. 특히 다음 4문항은 해석이 필요하다.
  - `ext-model_diff-004`: 사양표만 근거다.
  - `ext-complex-002`: 한국을 '기타 국가'로 본 해석이다.
  - `ext-complex-004`: 각주 번역 문구가 본문과 다르게 읽힌다.
  - `ext-mswap-003`: 아이콘 이름이 그림에만 있다.
- 시간 초과가 나도 파이썬은 스레드를 강제로 멈출 수 없다. 시간 초과된 파이프라인은 뒤에서 끝날 때까지 돌 수 있다(결과는 무시하고 timeout으로 기록). API 호출에 각자 타임아웃을 거는 것을 권장한다.
- Answer/Evidence Accuracy는 사람 채점(또는 나중에 LLM 판정)이 필요하다. 지금은 채점표 방식이다.
- 단가(`configs/eval.yaml` `prices`)가 비어 있어 비용은 "미산정"으로 나온다.
- 실제 파이프라인으로는 아직 실행하지 않았다.
- 이번 변경은 PR 리뷰 없이 `main`에 바로 커밋·푸시했다(조영우 결정: 팀원 부재). 팀원이 코드를 검토하고 의견을 이 파일이나 GitHub 이슈로 남겨 주면 좋다.

**다음 담당자가 이어서 할 일**
1. (완료 2026-11-20 — 조영우 요청으로 Claude가 원문 대조 검증. 아래 "내부 질문 50개" 기록 참고) 질문 후보를 검증하고 `verified: true`로 바꾼다.
2. (팀원) 위 "조영우 부재 중 인수인계" 절을 따른다.

### 2026-11-20 — Claude (조영우 요청: 폴더 구조 정리 1단계 — 코드 뼈대)

**작업 내용과 변경 파일**
- 폴더 구조는 Codex가 `src/brag/README.md`에 정한 파일 이름(`ingest.py`, `retrieval.py`, `answer.py`)을 따랐다. 화면은 `app/`에 두었다.
- **새 파일**
  - `src/brag/models.py` (**구현**): 질문 속 모델명 인식과 표기 통일.
    - 인식하는 표기: 전체/줄임/띄어쓰기/조사 붙음(예: `T830에서`), DW/DWXL 구분
    - 범위 밖 모델과 알 수 없는 모델명을 따로 구분한다.
    - 모델이 어느 PDF에 있는지 알려준다.
  - `src/brag/retrieval.py`
    - **구현**: `rrf_fuse`(k=60, 중복 제거, 검색기별 원래 순위 보존), `filter_by_models`(질문 모델과 겹치는 조각만 남김, unresolved·document_default는 기본으로 남김)
    - **뼈대**: BM25 / Vector / Reranker 클래스
  - `src/brag/ingest.py` (**뼈대**): 함수 이름과 구현 순서 메모. 2단계에서 구현한다.
  - `src/brag/answer.py`: 진입점 `answer(question, trace)`.
    - **구현**: 모델 인식. 범위 밖 모델만 물으면 `no_evidence`로 안내한다. 평가 정답의 `target_models`는 쓰지 않고 질문 문장만 쓴다.
    - **TODO**: 검색·생성 연결. 연결 전에는 `RetrievalError`를 내서 평가에 `retrieval_error`로 기록된다.
  - `app/streamlit_app.py`: 평가 실행기와 같은 `run_one`을 써서 60초·재시도·상태 구분이 평가와 같다.
    - 표시: 인식 모델, 답변, 근거 표, 지연·시도·토큰·비용, 검색 후보
  - 테스트: `tests/test_models.py`(9), `tests/test_pipeline_skeleton.py`(5), `tests/test_app.py`(3, 브라우저 없이 Streamlit AppTest)
- **수정**
  - `configs/sources.yaml`
    - 문서별 `out_of_scope_models` 추가(표지 확인 결과)
    - 문서 제목을 표지 실제 제목 "온라인 사용자 설명서"로 수정
  - `requirements.txt`: `streamlit>=1.64` 추가
  - `README.md`: 폴더 표에 `app/` 추가
  - `src/brag/README.md`: 파일별 담당·상태 표

**실행한 검증과 결과 (실측)**
- `python -m unittest discover -s tests` → **33개 모두 통과**(기존 16 + 새 17).
- 내부 질문 후보 25문항의 질문 문장에 `detect_models`를 돌려, 기록된 `target_models`와 **25/25 일치**했다.
- 브라우저로 Streamlit 화면을 직접 확인했다(로컬 8501 포트).
  - 데모 파이프라인에 "T830에 다용도 용지함이 있나요?" 입력 → 인식 모델 DCP-T830DW, "처리 상태: 정상 답변", 토큰 800/60이 표시됐다.
  - 실제 파이프라인에 "DCP-T735DW 잉크 충전 방법" 입력 → "범위 밖 모델: DCP-T735DW", "근거 부족" 상태와 대상 모델 안내가 나왔다.
  - 처음에는 모델명이 좁은 칸에서 잘려 보였다("DCP-T83…"). 텍스트 줄로 바꿔 고쳤다.
  - 범위 밖 모델일 때 "모델명 없이 전체 검색"으로 잘못 보이던 문구도 고쳤다.

**미해결 문제**
- 범위 밖 모델 질문을 `no_evidence`로 처리하는 것은 제안이다. 발제문의 "범위 밖 모델은 응답 대상 제외"를 근거로 했다. 팀 확인이 필요하다.
- 검색기 3종·생성·PDF 조각은 아직 없다(2·3단계).
- 이번 변경은 조영우 승인으로 `main`에 바로 커밋·푸시했다.

**다음 담당자가 이어서 할 일**
1. (Claude, 오늘) 2단계 PDF → 조각 v0 (`ingest.py`, `scripts/build_chunks.py`). 안중섭 리뷰용 브랜치 + PR로 올린다.
2. (Claude, 오늘) 3단계 BM25 기본형 + 검증된 질문으로 첫 Hit@5를 측정한다.

### 2026-11-20 — Claude (조영우 요청: 2단계 PDF → 조각 v0.1, 브랜치 `feat/ingest-v0`)

**작업 내용과 변경 파일** (안중섭 담당 영역이라 브랜치 + PR로 올리고 리뷰를 요청)
- `src/brag/ingest.py` 구현 (v0.1)
  - 절 나누기: 쪽 맨 위 `Home >` 경로와 14.5pt 제목. 두 줄 경로·제목도 처리한다.
  - `관련 모델:` 읽기: 두 줄 이어짐을 처리한다.
  - 표지·목차는 건너뛴다.
- 모델 그룹 소제목(모델 목록만 있는 큰 글자)은 그 아래 내용에 그룹 모델을 붙인다.
  - `>>` 바로가기 줄과 그 이어진 줄은 뺀다.
- 표: PyMuPDF `find_tables`로 행 하나를 조각 하나로 만든다.
  - 머리글을 반복해 붙이고, 병합된 빈 칸은 위 행 값으로 채운다.
  - `uu 관련 정보` 링크는 뺀다.
  - 행에 `(A/B/C)` 모델 목록이 정확히 하나면 그 모델 전용(`table_cell_models`)으로 본다.
- 각주: 숫자 줄과 같은 높이·오른쪽 문장을 **바로 위 표**에 연결한다. 두 줄 각주도 처리한다. 그림 속 번호(콜아웃)는 버린다.
- 본문: 글머리 기호 합치기, 한글 줄바꿈 잇기, 문단 경계에서 약 900자로 자르기, 80자 미만 조각은 앞 조각에 붙인다.
- `scripts/build_chunks.py`: PDF 해시를 manifest와 대조한 뒤 조각과 통계를 만든다. 결과는 `data/processed/`로 Git 제외다.
- `configs/ingest.yaml`: max_chars 900, min_chars 80, chunker_version 0.1
- `tests/test_ingest.py` 18개
  - 도우미 규칙 11개는 PDF 없이 돈다.
  - 실제 조각 회귀 7개는 `chunks.jsonl`이 있을 때만 돈다.
- `docs/data_contract.md` v0.3(실제 출력 형식, 적용 모델 규칙 표), `src/brag/retrieval.py`(필터 주의 문구), `src/brag/README.md`, `README.md`(조각 만들기 절)

**실행한 검증과 결과 (실측)**
- `python scripts/build_chunks.py`
  - 잉크젯: 절 311개, 조각 1,411개(본문 533·표 행 878), 표 166개, 약 10초
  - 레이저: 절 437개, 조각 2,565개(본문 809·표 행 1,756), 표 312개, 약 11초
  - chunk_id 중복 없음
- 절 수(311/437)는 앞서 센 "`Home >`로 시작하는 쪽" 수와 같다.
- 원문 대조(Claude가 쪽별 원문 줄과 비교)
  - 잉크젯 47·64·459쪽, 레이저 442·627쪽을 비교했다.
  - 처음 결과에서 버그 4가지를 찾아 고쳤다.
    - 같은 쪽 두 표의 각주가 섞임
    - 각주 번호 `1 2`·`1:` 형태를 못 찾음
    - 두 줄 각주가 끊김
    - 그림 속 번호가 각주로 잡힘
  - 사양표 `(모델 목록)` 행 규칙을 추가했다.
- **내부 질문 후보 25개의 정답 근거 쪽 35곳 모두에 조각이 있다.**
- 적용 모델 판정이 질문의 기대와 맞았다.
  - "안 된다" 질문 5종은 근거 조각이 그 모델을 **제외**했다.
    - T530 ADF(64쪽)
    - T835 USB 사진 인쇄(97쪽)
    - L2605 FTP 스캔(99쪽)
    - T730 다용도 용지함(47쪽)
    - HL-L2464DW 유선 LAN(627쪽 LAN 행)
  - "된다" 질문은 근거 조각이 그 모델을 **포함**했다.
    - 드럼 재설정 쪽(515)은 버튼 모델 그룹과 터치스크린 그룹이 각각 맞게 나뉘었다.
- `python -m unittest discover -s tests` → **51개 모두 통과**

**발견한 설계 문제 (검색·답변 담당 필독)**
- "X 모델에서 ○○ 되나요?" 질문은 **X가 빠진 조각이 '안 된다'의 근거**다. `filter_by_models`로 엄격히 거르면 이 근거가 사라진다.
- 모델 일치는 가산점으로 쓰고, 생성 단계에 조각의 `applicable_models`를 보여 주는 방식을 권장한다(실험 전 제안).

**미해결 문제**
- 쪽 경계에서 잘린 표 칸 일부가 다음 행으로 넘어가는 경우가 있다(예: 잉크젯 459쪽 수동 급지 슬롯 행).
- 모델별 값 나열(`• (A) 값 • (B) 값`)은 나누지 않았다. `unresolved` + `mentioned_models`로 둔다.
- 그림 속 글자(아이콘 이름)는 추출되지 않는다.
- 원문 대조는 5쪽만 직접 했다. 안중섭의 표본 20개 대조가 필요하다.
- PR 리뷰·병합 전이다.

**다음 담당자가 이어서 할 일**
1. (안중섭) PR 리뷰: 표본 쪽을 PDF와 대조하고 위 한계 중 우선순위를 정한 뒤 병합한다.
2. (양성용) `chunks.jsonl`로 BM25·Vector 색인을 만든다. 필터 대신 모델 가산점을 시험한다.
3. (Claude, 오늘) 3단계 BM25 기본형과 첫 Hit@5를 측정한다.

### 2026-11-20 — Claude (조영우 요청: 3단계 BM25 기본형 + 첫 Hit@5, 브랜치 `feat/bm25-baseline`)

브랜치는 `feat/ingest-v0` 위에서 이어서 만들었다(PR #1의 조각이 필요). PR #2는 PR #1 위에 쌓인 PR이다.

**작업 내용과 변경 파일**
- `src/brag/textproc.py` (새 파일): BM25 토큰화
  - 모델명은 통째로 + 줄인 형태(t830dw, t830)도 함께 넣는다.
  - 영문·숫자 단어는 통째로, 한글은 2글자 bigram으로 자른다.
  - 추가 설치가 필요 없다.
- `src/brag/retrieval.py`
  - `BM25Retriever`: Robertson BM25, k1=1.2, b=0.75, Lucene식 idf, PDF 제한 지원
  - `boost_by_models`: 거르지 않고 가산점만 준다. 원래 순위를 남긴다.
  - `load_chunks`
- `src/brag/answer.py`: 모델 인식 → 질문 모델의 PDF만 검색 → BM25 → (가산점) → 근거 반환
  - 생성 모델이 없으므로 `[생성 모델 미연결]` 표시와 근거 3개를 돌려준다.
  - 검색 로그 `final_ranking`에 조각 쪽 범위를 남긴다.
  - 설정 해시에 `chunks_sha256`·`chunker_version`을 넣는다.
- `configs/retrieval.yaml` (새 파일): 환경변수로 바꿔 실험한다. `BRAG_ROUTE`, `BRAG_MODEL_BOOST` 등
- `src/brag/metrics.py`
  - Hit@k가 `final_ranking`을 우선 쓴다.
  - 여러 쪽에 걸친 조각은 쪽 범위로 판정한다.
- `src/brag/ingest.py` v0.2: 절 안 소제목(예: "팩스 사양")을 조각 머리와 `subsection`에 붙인다. `configs/ingest.yaml`의 chunker_version은 0.2다.
- 테스트: 토큰화 1, BM25 2, Hit 쪽 범위 1을 추가했다. 검색 연결 후 동작에 맞게 기존 테스트 2개를 고쳤다.
- 문서: `docs/data_contract.md`(subsection, final_ranking), `docs/TEAM_TASK_GUIDE.md` 4.2(Kiwi 불가), `src/brag/README.md`, `README.md`(검색해 보기)

**환경 문제 (실측)**
- `kiwipiepy`는 설치돼 있었지만 import 시 "응용 프로그램 제어 정책에서 이 파일을 차단"(DLL 로드 차단)으로 실패했다.
- 보안 설정은 바꾸지 않았다. 설치가 필요 없는 bigram 방식으로 대신했다.

**실행한 검증과 결과 (실측, 내부 질문 후보 25개 — 사람 검증 전이라 임시값)**
- 분모는 정답 근거가 있는 정답형 22문항이다.

| 실행 | 조각 | 설정 | Hit@5 | P95 | 다른 매뉴얼 인용 |
| --- | --- | --- | --- | --- | --- |
| 1120_bm25_plain | v0.1 | BM25만 | 86.4% (19/22) | 3.1 ms | **5건** |
| 1120_bm25_route | v0.1 | + PDF 제한 | 86.4% | 2.4 ms | 0건 |
| 1120_bm25_route_boost03 | v0.1 | + 모델 가산점 0.3 | **81.8%** | 3.0 ms | 0건 |
| 1120_v02_bm25_route | v0.2 | + PDF 제한 | 86.4% | 3.6 ms | 0건 |
| 1120_v02_default | v0.2 | 기본값(PDF 제한, 가산점 0) | 86.4% | 2.6 ms | 0건 |

- **PDF 제한**: Hit@5는 같다. 다른 매뉴얼 인용이 5 → 0건이 되어 기본값으로 켰다.
- **모델 가산점 0.3**: v0.1에서 "안 된다" 질문 2개가 나빠졌다.
  - `ext-model_diff-001`(T530 ADF): 1위 → 2위
  - `ext-mswap-002`(T730 다용도 용지함): 2위 → 5위 밖
  - 근거 조각에서 그 모델이 빠져 있어서 밀렸다. 2단계에서 예상한 위험이 실측으로 확인됐다. 기본값을 0으로 했다.
- **남은 놓침 3개**
  - `ext-model_diff-002`(T830 다용도 용지함): 상위 5개(61쪽 용지함 용량, 459쪽 사양)도 실제로 답이 되는 근거다. 정답 근거가 47쪽 하나만 적혀 있어 놓침으로 처리됐다. **사람 검증 때 대체 정답 쪽을 추가해야 한다.**
  - `ext-spec-004`(L2605 기본 용지함): "용지함"이 반복되는 오류 표 행이 위로 왔다. 정답은 20위다. 재정렬(C) 후보다.
  - `ext-spec-001`(T930 팩스 주소록): v0.1에서는 상위 50개 밖이었다. v0.2(소제목 붙임) 후 30위로 올랐다. 재정렬 후보다.
- 첫 질문 지연 약 180 ms(조각 4,066개 색인 생성 포함), 이후 약 2~4 ms
- `python -m unittest discover -s tests` → **55개 모두 통과**

**미해결 문제**
- 위 수치는 사람 검증 전 질문 기준이다. 평가 실행기는 기본적으로 미검증 질문을 빼므로 `--include-unverified`로 측정했다.
- Answer Accuracy는 생성 모델이 없어 측정할 수 없다.
- 조각 개선 아이디어(안중섭 참고): 팩스 사양 절의 "이 기능은 MFC-T930DW/MFC-T935DW에서 사용할 수 있습니다" 같은 문장도 모델 한정 표시로 쓸 수 있다.
- PR #1·#2 모두 병합 전이다.

**다음 담당자가 이어서 할 일**
1. (완료, 아래 기록) 내부 질문 검증. 놓침 사례처럼 **같은 답을 주는 다른 쪽**이 있으면 `gold_evidence`에 추가한다.
2. (양성용) Vector 검색 + `rrf_fuse`로 Hybrid(B), 재정렬(C)을 만든다. 위 놓침 2개(spec-004, spec-001)가 재정렬로 올라오는지 본다. 같은 질문 파일로 `compare_runs.py`를 실행한다.
3. (장충만) `answer.py`의 TODO 자리에 생성 모델을 연결한다. 프롬프트에 각 근거의 `applicable_models`를 넣는다.

### 2026-11-20 — Claude (조영우 요청: "체크리스트 대신 직접 문제를 만들어라" → 내부 질문 50개 작성·검증, 브랜치 `feat/bm25-baseline`)

**작업 내용과 변경 파일**
- 기존 후보 25개를 PDF 원문과 대조해 고쳤다.
  - `ext-complex-004`
    - 사양 각주3("Letter/A4 크기 **이상** 1매만")과 본문이 충돌했다.
    - 61쪽 용지함 용량 표가 "80(A4/Letter 이하) / 1(A4/Letter **보다 큰** 용지)"로 명시해서 이것을 기준으로 정답을 바꿨다.
    - 61쪽을 정답 쪽에 추가했다.
  - `ext-model_diff-001`: 원문에 없는 추론 문장("스캐너 유리 사용")을 정답 요점에서 뺐다.
  - `ext-model_diff-002`: 같은 답을 주는 61쪽 용지함 용량 표를 대체 정답 쪽으로 추가했다.
  - `ext-mswap-003`: 그림이라 추출되지 않는 아이콘을 표현만 고쳤다.
  - `ext-complex-002`: 해석 근거를 메모했다(한국=기타 국가 → TN2560/TN2560XL).
- 새 질문 25개를 Claude가 원문에서 사실을 찾아 직접 작성했다.
  - 사양 8: 메모리, LCD, 무게, ADF 매수, 팩스 메모리, 소음, 첫 복사 시간
  - 사용법 6: 수신 모드, Wi-Fi Direct 오류, 토너 부족, 토너 교체 계속 설정, 노즐 확인, 코로나 와이어
  - 유사 제품 구분 3: NFC, 자동 양면 복사, 잉크젯 유선 LAN
  - 복합 6: 팩스 메모리·동보 비교, 복사 해상도 비교, 양면 속도 + 무선 각주, 절전 전력 비교, 봉투·광택지 매수 + 각주, 한국판 LCD
  - 근거 없음 2: 출시일, 고객센터 전화번호
- **총 50개**: 사양 13, 사용법 12, 구분 10, 복합 10, 근거 없음 5. 발제문 25:25:20:20:10과 같은 비율이다. 대상 모델 10개를 모두 포함한다.
- 새 파일
  - `eval/extended_questions.jsonl`
  - `eval/extended_questions.md`(읽기용 표)
  - `eval/extended_questions.checks.json`(원문 대조 기준: 짧은 사실 문자열)
  - `scripts/verify_questions.py`(대조 스크립트)
  - `tests/test_questions.py`(형식·비율·모델 인식 5개)
- 삭제: `eval/extended_questions.candidates.jsonl`·`.md`(내용은 위 파일로 옮김)
- 수정: `eval/README.md`, 이 파일의 상태 스냅샷·인수인계

**검증 방식과 한계**
- `verified: true` + `verified_by: "claude (PDF 원문 텍스트 대조, 2026-11-20)"`로 표시했다. **사람 검증이 아니라 Claude의 원문 대조 검증**이다.
- 대조 기준
  - 정답 쪽에 핵심 사실 문자열이 실제로 있는지
  - "안 된다" 질문은 그 쪽에 해당 모델명이 없는지
  - 근거 없음 질문은 관련 단어가 두 PDF에서 0건인지("Bluetooth"는 상표 고지·간섭 안내에 나와서 근거 없음 후보에서 제외했다)
  - 인쇄 쪽 번호
  - 질문 문장의 모델 인식
- 근거 없음 검색어 조정: "080-"·"080-9"가 용지 두께·무게 숫자(예: "0.08 - 0.15mm", "10 80 - 95gsm")와 우연히 겹쳐 오탐이 났다. 그래서 1588/1544/1577 형식과 "고객센터 전화"로 바꿨다.

**실행한 검증과 결과 (실측)**
- `python scripts/verify_questions.py` → **통과 50 / 실패 0**
- 정답 쪽 64곳 모두 조각에 포함된다(조각 v0.2).
- 질문 문장 모델 인식 50/50
- `python -m unittest discover -s tests` → **60개 모두 통과**
- Hit@5 (검증된 50문항, 정답형 45문항 분모)

| 실행 | 설정 | Hit@5 | P95 | 다른 매뉴얼 인용 |
| --- | --- | --- | --- | --- |
| 1120_q50_bm25_plain | BM25만 | 84.4% (38/45) | 4.0 ms | **9건** |
| 1120_q50_bm25_route | + PDF 제한 (기본값) | 84.4% | 2.4 ms | 0건 |
| 1120_q50_bm25_route_boost03 | + 모델 가산점 0.3 | 84.4% | 2.8 ms | 0건 |

- 가산점 0.3은 총점은 같다. 하지만 "안 된다" 질문의 근거 순위를 떨어뜨린다(`ext-model_diff-001` 1→2위, `ext-mswap-002` 1→5위). 기본값 0을 유지한다.
- **놓친 7문항 중 6개가 사양표 행 사실**이다.
  - spec-001 팩스 주소록, spec-004 용지함 용량, spec-007 LCD, spec-009 ADF 매수, model_diff-006 NFC, model_diff-007 자동 양면 복사
  - 나머지 1개는 howto-009(토너 교체 계속 설정)다.
  - BM25가 짧은 표 행에 약하다는 뜻이다. Vector·재정렬(B/C)의 개선 목표로 삼는다.

**미해결 문제**
- 사람 검증은 하지 않았다. 팀원이 `eval/extended_questions.md`의 "확인 메모" 문항부터 PDF를 열어 보면 좋다.
- 잉크젯 18 : 레이저 27로 레이저 쪽이 많다. MFC-T930DW·DCP-T835DW 질문은 각 2개뿐이다.
- 질문 파일은 PR #2 브랜치에 있다. PR #1 → #2 순으로 병합해야 `main`에 들어간다.

**다음 담당자가 이어서 할 일**
1. (안중섭 → 양성용) PR #1, PR #2를 리뷰하고 병합한다. #2는 #1 병합 후 대상 브랜치를 `main`으로 바꾼다.
2. (완료, 아래 기록) 같은 50문항으로 Hybrid(B)·재정렬(C)을 만들고 `compare_runs.py`로 위 표와 비교한다. 목표는 사양표 놓침 6개다.
3. (누구든) 공개 개발 질문 10개를 받으면 `eval/dev_questions.jsonl`(`origin: public_dev`)에 넣고 같은 방식으로 실행한다.

### 2026-11-20 — Claude (조영우 요청: "하이브리드 검색이랑 재정렬도 해봐", "기다리는 동안 생성 모델 연결도 해봐", 브랜치 `feat/hybrid-rerank-gen`)

**설치·다운로드 (조영우 승인, 실측)**
- `.venv`를 새로 만들었다(Python 3.12). 설치한 것: `torch 2.11.0+cu128`(download.pytorch.org), `sentence-transformers 6.3.0`, `anthropic 2.11.0`
- `torch.cuda.is_available()`이 True다(RTX 5060 Laptop, CUDA 12.8). Windows 정책 차단은 없었다(Kiwi와 달리).
- Hugging Face에서 모델 2개를 받았다(사용자 캐시, 저장소 밖).
  - `BAAI/bge-m3`
  - `BAAI/bge-reranker-v2-m3`
  - 속도는 초당 약 4.5MB, 총 약 15분 걸렸다.
  - 심볼릭 링크 미지원 경고가 나왔지만 동작에는 문제가 없다.
- 조각 벡터 4,066×1024를 `indexes/vec_BAAI_bge-m3_<조각해시>.npy`(16.6MB, Git 제외)에 저장했다.

**작업 내용과 변경 파일**
- `src/brag/retrieval.py`
  - `VectorRetriever`: BGE-M3 dense, fp16 GPU, 정규화 내적, PDF 제한, 조각 해시별 캐시
  - `Reranker`: cross-encoder, rank_before 기록
  - `load_st_encoder` / `load_st_cross_encoder`: 모델 함수를 주입하는 구조라 테스트는 가짜 모델로 돈다.
- `src/brag/answer.py`
  - 검색 구성 4가지(`bm25`/`vector`/`hybrid`/`hybrid_rerank`). 단계별 후보·순위·점수·지연을 검색 로그에 남긴다.
  - `warmup()`: 모델 로딩을 질문별 지연에서 뺀다.
  - 생성 연결과 `BRAG_REPLAY_RUN`(같은 근거로 생성 모델 비교)을 추가했다.
  - 실제로 쓰지 않는 단계의 설정은 설정 해시에서 뺀다.
- `src/brag/generate.py`(새 파일)
  - 공통 프롬프트 `build_prompt`: 근거마다 적용 모델을 표시하고, 모델이 빠진 근거는 "미지원"의 근거로 쓰게 한다. 정답형 거부를 막는 지시도 넣었다.
  - JSON 스키마 구조화 출력(status/answer/used_evidence)
  - `ExtractiveGenerator`: 모델 없는 기준점
  - `ClaudeGenerator`: 공식 SDK, effort low, 지원 모델만 서버 측 fallbacks, SDK 자동 재시도 끔. 네트워크·시간 초과·5xx는 RetryableError, 그 밖·거절·잘림·형식 오류는 GenerationError. usage로 토큰을 기록한다.
- `configs/generation.yaml`(새 파일): generator 기본 none, **allow_external_api 기본 false**, context_k 4, claude 기본 `claude-opus-5-5` effort low
- `configs/retrieval.yaml`: vector·hybrid·rerank 설정, `rerank.final: rrf_with_hybrid`
- `configs/eval.yaml`: Claude 3개 모델·extractive 단가. Claude API 가이드 가격표(2026-11-03 캐시) 기준이라 공식 페이지로 재확인이 필요하다.
- `scripts/run_eval.py`: 파이프라인의 `warmup()`을 먼저 부르고 run_meta에 기록한다.
- `scripts/build_index.py`(새 파일), `requirements-ml.txt`(새 파일)
- 테스트: `tests/test_generate.py` 7개(가짜 SDK), `tests/test_pipeline_skeleton.py`에 Vector·재정렬·Hybrid 3개(가짜 모델)를 추가했다.
- 문서: `README.md`(검색 구성 표·측정 결과·설치, 답변 생성), `src/brag/README.md`

**실행한 검증과 결과 (실측, 내부 질문 50개, 정답형 45 분모)**

| 실행 | 구성 | Hit@5 | P95 | 워밍업 |
| --- | --- | --- | --- | --- |
| 1120_q50_bm25_route | BM25 | 84.4% (38) | 2.4 ms | 0.2 s |
| 1120_q50_A_vector | A Vector | 82.2% (37) | 21.2 ms | 13.5 s |
| 1120_q50_B_hybrid | B Hybrid RRF | 84.4% (38) | 20.4 ms | 10.3 s |
| 1120_q50_C_rerank30 | C 재정렬만(상위 30) | 86.7% (39) | 433.2 ms | 18.8 s |
| 1120_q50_C_rerank30_rrf | **C 재정렬 + B 순위 RRF** | **91.1% (41)** | 434.4 ms | 19.7 s |

- **BM25와 Vector는 서로 다른 질문에 강하다.**
  - BM25: 모델명·관련 모델 절(유사 제품 구분)
  - Vector: 사양표 행. BM25가 놓친 7개 중 6개를 찾았다.
  - 둘 중 하나라도 맞힌 문항은 44/45다.
- **재정렬기**: 사양표 질문은 올렸지만, "안 된다" 질문의 근거(그 모델이 빠진 절)는 낮췄다(`ext-model_diff-003`·`005`, `ext-mswap-001`이 5위 밖). 앞선 모델 가산점과 같은 약점이다.
- 저장된 후보로 결합 방식 5가지를 모델 재실행 없이 다시 계산했다.
  - 재정렬 순위와 B 순위를 RRF로 다시 합친 방식이 91.1%로 가장 좋았다.
  - 실제 재실행에서도 91.1%가 재현됐다.
  - 내부 50문항으로 고른 값이라 과적합 가능성이 있어 설정 파일에 그대로 적었다.
- 정답 근거는 45문항 모두 재정렬 입력(B 상위 30) 안에 있었다.
- **남은 놓침 4개**
  - spec-001 팩스 주소록
  - spec-005 HL-L2464DW 드럼 수명
  - model_diff-004 HL-L2464DW 유선 LAN
  - model_diff-006 MFC-L2805DW NFC
- 생성 실측
  - `extractive`로 50문항 전부 answered, Hit@5 84.4%(BM25)
  - `BRAG_REPLAY_RUN` 재사용 실행은 검색 모델을 올리지 않고 같은 근거로 돌았다.
  - `claude`는 `allow_external_api=false`라서 외부 호출 없이 generation_error로 기록됐다(의도대로).
- `python -m unittest discover -s tests` → 전역 Python(모델 없음)과 `.venv` 모두 **70개 통과**

**미해결 문제**
- **Claude 생성은 실제로 한 번도 호출하지 않았다.** 다음이 먼저 필요하다.
  - 수업 정책(외부 전송)·예산 확인 → `allow_external_api: true`
  - API 키 설정(각자 `.env`/`ant auth login`, 커밋 금지)
  - 실제 응답 형식·지연·비용은 미확인이다.
- `extractive`는 근거 없음 질문도 모두 answered라서 거부 판정이 없다(기준점일 뿐이다).
- (해결, 아래 기록) 기본 `retriever`는 설치가 필요 없는 `bm25`로 뒀다. 최종 제출 구성은 `hybrid_rerank`를 권장한다(모델 설치 필요).
- C의 P95 434 ms는 문항당 60초 제한에 비해 작다. 다만 생성 모델 지연이 더해지면 다시 측정해야 한다.
- 다른 팀원 PC(GPU 없음 등)에서의 속도는 미확인이다.

**다음 담당자가 이어서 할 일**
1. (팀) 외부 API 전송 허용 여부·예산·쓸 생성 모델을 확인한다. 허용되면 `allow_external_api: true`로 바꾸고 생성 모델 2개를 비교한다.
   - 1단계: C 구성 검색 실행을 저장한다.
   - 2단계: `BRAG_REPLAY_RUN`으로 `BRAG_GEN_MODEL`만 바꿔 실행한다.
2. (양성용) PR #3 검색 부분을 리뷰한다. 남은 놓침 4개를 분석하고, 재정렬 후보 수(30)·결합 방식을 공개 질문으로 다시 확인한다.
3. (장충만) PR #3 생성 부분을 리뷰한다. 프롬프트, 근거 부족 기준(정답형 거부 주의), 캐싱 또는 쿼리 리라이트(필수 1개)를 맡는다.

### 2026-11-20 — Claude (조영우 결정: "C를 기본 검색 구성으로", 브랜치 `feat/hybrid-rerank-gen`)

**작업 내용과 변경 파일**
- `configs/retrieval.yaml`: `retriever: hybrid_rerank`(C)를 기본값으로 바꿨다. 결정 근거와 모델 없는 PC 안내를 주석으로 남겼다.
- `src/brag/answer.py`
  - `MISSING_MODELS_HELP` 안내 문구: "README 검색 모델 설치, 또는 `BRAG_RETRIEVER=bm25`"
  - 모델 미설치 시 `warmup()`이 멈추지 않고 `retrieval_warning`을 남긴다. 질문은 `retrieval_error`와 안내 문구로 기록된다.
- `app/streamlit_app.py`
  - 앱 시작 때 `st.cache_resource`로 모델을 한 번만 올린다. 첫 질문이 느려지지 않는다.
  - 사이드바에 현재 검색·생성 구성과 경고를 표시한다.
- 테스트
  - `tests/test_pipeline_skeleton.py`·`tests/test_app.py`의 통합 테스트는 빠르게 돌도록 `BRAG_RETRIEVER=bm25`로 실행한다.
  - 기본값(C, rrf_with_hybrid, PDF 제한, 가산점 0)과 안내 문구를 확인하는 테스트 1개를 추가했다.
- `README.md`: 검색 구성 표에서 C를 기본값으로 표시하고, 모델 없는 PC 실행 방법을 적었다.

**실행한 검증과 결과 (실측)**
- `python -m unittest discover -s tests` → 전역 Python(모델 없음), `.venv` 모두 **71개 통과**
- 전역 Python(모델 없음)에서 기본 C로 실행했다.
  - `warmup()`이 멈추지 않고 `retrieval_warning`을 남겼다.
  - 질문은 `retrieval_error` + 안내 문구로 기록됐다.
- `.venv` + 브라우저로 Streamlit 화면을 직접 확인했다.
  - 사이드바에 "검색: C. Hybrid + 재정렬 · 생성: none"이 표시됐다.
  - "DCP-T530DW에서 ADF로 여러 장을 한 번에 스캔할 수 있나요?" → 495 ms, 상태 "정상 답변"
  - 근거 표에 잉크젯 64쪽(ADF 절, T530 제외)과 459쪽(사양)이 나왔다. 둘 다 이 질문의 정답 쪽이다.

**미해결 문제**
- 모델이 없는 팀원 PC에서는 기본 설정으로 검색 오류가 난다. README대로 모델을 설치하거나 `BRAG_RETRIEVER=bm25`로 실행한다.
- 생성 모델(Claude)은 여전히 꺼져 있다(외부 전송 정책 확인 전).

### 2026-11-20 — Claude (조영우 요청: "검색 모델 이게 최선이야?" → 시험용 문제 만들기 + model-aware 개선, 브랜치 `feat/model-aware-rewrite`)

**진행 방식 (과적합 방지)**
1. 시험용 질문 40개를 먼저 만들고 **설정 조정 전에 커밋**했다(`b84e692`, 15:02).
2. 개선안은 연습용 50문항으로만 비교했다.
3. 고른 설정을 **커밋으로 고정**했다(`8702367`, 15:06).
4. 시험용 40문항을 **한 번만** 채점했다. 모든 구성을 같은 시험용으로 채점했지만, 선택은 이미 고정된 뒤다.

**작업 내용과 변경 파일**
- 시험용 질문 40개
  - 파일: `eval/heldout_questions.jsonl`·`.checks.json`·`.md`, `origin: heldout`
  - 구성: 사양 10, 사용법 10, 구분 8, 복합 8, 근거 없음 4. 문서별로는 잉크젯 17, 레이저 19다.
  - 연습용과 겹치지 않는 사실로 만들었다. 연습용에서 적었던 MFC-T930DW를 10문항으로 보강했다.
  - `verify_questions.py`로 원문을 대조해 40/40 통과했다.
  - 근거 없음 검색어 "탄소"·"배출량"은 "탄소 용지"·드럼 "출력 배출량"과 겹쳐 오탐이 났다. 그래서 "탄소 배출"·"온실가스"로 바꿨다.
- `tests/test_questions.py`: 두 파일 모두 형식·비율·모델 인식을 검사하고, 연습/시험 질문 문장 중복을 금지한다.
- `src/brag/models.py` `strip_models()`: 질문에서 모델명과 뒤 조사를 지운다. 예: "HL-L2464DW에 유선 LAN 있나요?" → "유선 LAN 있나요?"
- `src/brag/answer.py` 쿼리 리라이트
  - 원 질문과 리라이트 질문을 BM25·Vector 각각으로 검색해 RRF로 결합한다.
  - 재정렬은 원 질문으로 한다.
  - 모델명은 PDF 제한·생성에 그대로 쓴다.
  - 검색 로그에 `query_rewrite`(원·변환 질의, 유지한 모델)를 남긴다.
- `src/brag/retrieval.py`: `passage_text`와 재정렬 `passage_models` 옵션(재정렬 입력에 "[적용 모델: …]")을 추가했다.
- `configs/retrieval.yaml`: `query_rewrite.strip_models: true`(기본 켬), `rerank.passage_models: false`. 근거 수치를 주석으로 남겼다.
- 테스트 3개를 추가했다(strip_models, passage_models, 리라이트 로그·PDF 제한 유지). 전체 72개 통과.
- 문서: `README.md` 측정 표(연습용·시험용), `eval/README.md`

**실행한 검증과 결과 (실측)**
- 연습용 50문항(정답형 45) 튜닝

| 구성 | Hit@5 | P95 |
| --- | --- | --- |
| BM25 / + 리라이트 | 84.4% / 86.7% | 2 / 4 ms |
| C / + 리라이트 / + 적용 모델 입력 / + 둘 다 | 91.1% / **93.3%** / 88.9% / 93.3% | 434 / 437 / 464 / 500 ms |

- 리라이트로 `ext-model_diff-006`(L2805 NFC)이 놓침에서 4위로 회복됐고, 9문항의 순위가 올랐다. 2문항은 순위가 내렸지만 상위 5 안에 남았다.
- 시험용 40문항(정답형 36), 한 번 채점

| 구성 | Hit@5 | 유형별 (구분 / 사양 / 복합 / 사용법) |
| --- | --- | --- |
| BM25 | 58.3% | 1/8, 5/10, 6/8, 9/10 |
| BM25 + 리라이트 | 63.9% | — |
| A Vector | 72.2% | 6/8, 6/10, 5/8, 9/10 |
| B Hybrid | **77.8%** | 5/8, 7/10, 7/8, 9/10 |
| C (리라이트 없음) | 75.0% | 5/8, 7/10, 6/8, 9/10 |
| **C + 리라이트 (기본값)** | 75.0% | 4/8, **9/10**, 5/8, 9/10 |

**해석**
- **연습용 점수(84~93%)는 과대평가였다.** 시험용에서 58~78%로 내려갔다. 연습용을 보며 설정과 결합 방식을 고른 효과(과적합)다.
- 시험용에서 B와 C의 차이는 1문항이다(오차 범위). 연습용과 시험용을 합치면 C + 리라이트가 69/81(85.2%), B가 66/81(81.5%)이라서 기본값 C를 유지한다. 지연은 C가 약 420 ms 더 길다.
- **시험용 놓침 중 상당수는 정답 근거를 좁게 적은 탓이다.** 정답 쪽을 사양표 한 곳만 적었는데, 검색은 같은 답을 주는 다른 절을 찾았다.
  - `ho-model_diff-001`: "수신 모드 개요" 176·177쪽도 관련 모델이 MFC 전용
  - `ho-model_diff-005`: 118쪽 "스캔한 데이터를 USB 플래시 드라이브에 저장"
  - `ho-model_diff-006`: 185·215쪽 PC-FAX 절
  - `ho-complex-005`: 52쪽 "지원되는 문서 크기"
  - **채점 결과를 본 뒤 정답을 고치면 공정하지 않아서 점수는 엄격 채점 그대로 두었다.**
- 진짜 놓침으로 보이는 문항
  - `ho-spec-002`: L2805 주소록 200은 사양표에만 있다.
  - `ho-model_diff-008`: L2640 자동 양면 인쇄
  - `ho-complex-001`: 두꺼운 용지 양면
  - `ho-complex-007`: 복사 99매·25~400%
  - `ho-howto-001`: VoIP. 결합 후보에서는 4위였지만 재정렬 뒤 밀렸다.

**미해결 문제**
- 정답 근거 목록이 좁아서 Hit@5가 실제보다 낮게 나올 수 있다(연습용·시험용 모두).
  - 개선 방법: 모든 구성의 상위 결과를 모아 사람이 내용으로 판정하는 **풀링 판정**을 한다. 그 뒤 판정 결과를 모든 구성에 똑같이 적용한다.
  - 이때도 판정 규칙을 먼저 정하고 기록해야 한다.
- 재정렬기는 시험용에서 B보다 나아지지 않았다. 재정렬 모델 교체(한국어 특화 등)나 후보 수 조정은 새 데이터로 다시 검증해야 한다.
- 공개 개발 질문 10개는 아직 없다. 받으면 같은 방식으로 실행한다.

**다음 담당자가 이어서 할 일**
1. (팀) 시험용·연습용 정답 근거의 풀링 판정 규칙을 정한다. 예: "같은 모델의 같은 사실을 담은 절이면 정답 쪽으로 인정"
2. (양성용) 재정렬 단계 개선을 실험한다(시험용 놓침 사례 참고). 새 시험 문제는 다시 따로 만든다.
3. (장충만) 생성 연결 후 Answer Accuracy를 측정한다. 검색 순위가 다소 밀려도, 생성 모델이 관련 모델 줄을 보고 답할 수 있는지 확인한다.

### 2026-11-20 — Claude (조영우 요청: "깃에 올릴거 올리고 클로드도 좀 하라고해. 아직 사람들 아무것도 안했어")

**작업 내용**
- PR #1 → #2 → #3 → #4를 순서대로 `main`에 병합했다. 쌓여 있던 PR의 기준 브랜치를 `main`으로 바꾼 뒤 병합했다. 병합 커밋은 `73f4dcf`, `0c1de51`, `b2ad363`, `a8b34fc`이다.
  - **리뷰 없이 병합**했다(조영우 결정, 팀원 부재). 협업 점수용 팀원별 PR·리뷰는 아직 0건이다.
- `docs/START_HERE.md` 새로 작성. 팀원이 가장 먼저 읽을 문서다.
  - 현재 되는 것, 공통 설치·재실행 명령, 작업 규칙
  - 사람별 할 일과 **복사해서 Claude에 붙여 넣는 요청문**(안중섭 데이터, 양성용 검색, 장충만 생성·화면)
- `docs/requirements_checklist.md`: 병합 후 상태로 갱신. 16번(팀원별 PR·리뷰)을 ⚠로 표시했다.
- `README.md` 맨 위 "현재 상태"를 실제 상태로 고치고 START_HERE 링크를 넣었다. 이전 문구는 "파싱·검색 없음"으로 낡아 있었다.
- `docs/TEAM_TASK_GUIDE.md` 맨 위에 "지금 할 일은 START_HERE를 본다"는 안내를 넣었다.
- 이 파일의 스냅샷과 부재 중 할 일을 병합 후 상태로 고쳤다.

**검증 (실측)**
- `main`을 받은 뒤 `python -m unittest discover -s tests`: 전역 Python, `.venv` 모두 72개 통과.
- 요청문에 적은 스크립트 옵션(`run_eval.py --questions/--pipeline`, `score_run.py`, `fetch_sources.py --verify`)이 실제 코드에 있는지 확인했다.
- 팀원 PC에서 START_HERE 설치 명령을 돌려 본 적은 없다(미실행).

**미해결 문제**
- 팀원 재실행 0건, 팀원 PR·리뷰 0건. 협업 점수에 바로 걸린다.
- 외부 API 전송 정책·예산이 아직 확인되지 않아 Claude 생성과 모델 2개 비교를 못 했다.

**다음 담당자가 이어서 할 일**
- 모두: START_HERE 2절 재실행 → 이 파일에 결과 기록 → 4절 요청문으로 각자 브랜치 작업 → PR → 다른 사람 PR 리뷰 1개 이상.

### 2026-11-20 — Claude (조영우 요청: RAG 리그 저장소 소유권 증명 파일 올리기)

- 리그 등록 화면의 안내대로 `.rag-league/ownership-proof.txt`(두 줄: 버전 표시 + 일회용 확인 코드)를 `main`에 커밋·푸시했다(`8c1ad8c`, 15:24).
- 확인 코드는 조영우가 보낸 화면 캡처에서 옮겨 적었다. 캡처에서는 소문자 l과 대문자 I가 비슷해 보여 틀릴 수 있다. 등록이 실패하면 화면의 텍스트를 복사해 붙여 넣거나 "GitHub에서 파일 만들기" 링크(내용 자동 입력)로 다시 올린다.
- 첫 시도(`8c1ad8c`)는 "증명 파일 값이 확인 코드와 맞지 않습니다"로 실패했다. 새 확인 코드를 받아 파일을 바꾼 뒤(`d5b7c29`, 15:26) **등록 성공**(조영우 화면 확인, 2026-11-20 15:27:11). 상태 "연결됨", 기본 branch `main`, Private 예.
- 증명 파일은 그대로 둔다. 리그가 나중에 다시 확인할 수 있는지 모르므로, 지워도 되는지는 리그 안내를 확인한 다음 정한다.

### 2026-11-20 — Codex (조영우 요청) · 검색 및 평가 리뷰

**작업 내용과 변경 파일**

- `AI_WORKLOG.md`: PR #1~#4 병합 이후의 구현 상태와 다음 실험에 대한 의견을 기록했다. 검토 기준은 로컬에 저장된 `origin/main`의 `bc7abf4`다.
- PDF 파싱, 모델별 검색, 근거 페이지 표시, 평가 실행까지 이어지는 흐름이 구현됐다. 연습용으로 설정을 고르고 별도 시험용 문제에서 점수가 떨어진 결과까지 공개한 점이 좋다.

**검증 결과**

- Codex 실측: 단위 테스트 72개 통과. 실제 매뉴얼에 BM25 질문 2건을 보내 잉크젯과 레이저 질문에서 각각 해당 문서의 근거가 반환되는 것을 확인했다. 생성기는 끈 상태였다.
- 선행 실험 기록: 별도 시험용 정답형 36문항에서 B(Hybrid)는 Hit@5 28/36(77.8%), C(재정렬 + 질문 변형, 현재 기본값)는 27/36(75.0%)였다. 기록된 검색 P95는 B 19~20ms, C 416~437ms다. C의 연습용 93.3%에는 설정을 고르는 데 쓴 문항의 영향이 있으므로, 연습용과 시험용을 합산한 점수만으로 C를 기본값으로 둘 근거는 약하다. 별도 시험의 한 문항 차이만으로 B의 우위도 확정하기 어렵다.

**미해결 문제**

- 실제 답변·인용 정확도와 전체 응답 시간은 미측정이다. 생성 모델 2종 비교, 공식 개발 질문 10개 확보, 팀원 PC 재실행과 PR 리뷰가 남아 있다.
- 시험용 채점표가 같은 사실을 뒷받침하는 다른 페이지를 놓칠 수 있다. 현재 비교 도구는 파일 해시만 대조해 같은 파일에서 문항 일부만 실행한 경우를 걸러내지 못한다. 문항 ID·순서 대조 수정은 별도 로컬 브랜치의 `0444044`에 있다.
- `C:\dev\rag-teamwork`에서 Git 작업 폴더 접근이 거부됐고 GitHub 조회도 실패했다. 검토 기록은 별도 로컬 체크아웃의 `docs/codex-rag-evaluation-review` 브랜치에 남긴다.

**다음 담당자가 이어서 할 일 (제안)**

1. B와 C를 같은 문항 ID·순서, 생성 모델, 프롬프트로 실행한다. 답변 정확도 → 근거 정확도 → 전체 P95 순으로 기본 구성을 판단한다. 공식 개발 문항이 확보되면 같은 절차로 검증한다.
2. 판정 기준을 먼저 정한다. 동일 모델의 동일 사실을 뒷받침하는 페이지라면 유효 근거로 인정하고, 모든 방식의 상위 결과를 모아 같은 기준으로 판정한다. 기존 시험 점수는 별도 기록으로 보존한다.
3. 검색 방식 비교를 마친 뒤 동일 근거·동일 프롬프트로 허용된 생성 모델 2종을 비교한다. 팀원 재실행 결과와 PR 리뷰를 이 파일에 남긴다.

### 2026-11-20 — Codex (안중섭 요청) · PDF 청크 원문 대조와 모델 범위 보강

- `feat/data-model-scope`에서 잉크젯·레이저 PDF 청크 각각 10건을 원문과 대조했다. 청크 ID, 쪽 번호, 판정은 [원문 대조표](docs/ingest_sample_check.md)에 기록했다.
- `src/brag/ingest.py`와 `configs/ingest.yaml`에 청커 v0.3을 반영했다. 소제목 바로 아래에 기능 지원 모델이 명시되면 해당 소절의 본문과 표 행에 범위를 적용한다. 잉크젯 PDF 460·461쪽의 팩스·USB 사양에서 과제 대상 모델은 MFC-T930DW다. `docs/data_contract.md`에 새 판정 출처를 기록하고, `tests/test_ingest.py`에서 모델 교집합과 다음 소제목 경계를 검증했다.
- 안중섭 PC에서 재실행했다. Windows의 가상환경 실행기가 차단돼 Python 3.12.15 인터프리터와 프로젝트 전용 의존성 경로를 사용했다. PyMuPDF 2.1로 파싱할 때 이 PC에서 시간이 오래 걸려, 전후 실험에는 동일한 PyMuPDF 1.26.7을 사용했다. PC는 Intel Core Ultra 9 275HX, RTX 5060 Laptop 8GB, RAM 31GB다.
- `scripts/fetch_sources.py --verify`에서 공식 PDF 2종의 SHA-256·크기·쪽수가 팀 manifest와 일치했다. 기준 `4961769`와 작업 브랜치에서 `scripts/build_chunks.py`로 각각 4,068개를 생성했다. 모든 청크의 ID·본문·순서가 동일했고, 26개에서 적용 모델과 판정 출처를 바로잡았다. `python -m unittest discover -s tests` 74개 통과.
- BM25와 쿼리 리라이트를 고정하고 `scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.answer:answer`와 `score_run.py`를 두 버전에 실행했다. 연습용 50문항 중 정답형 Hit@5는 39/45(86.7%)로 동일했고, 50문항 모두 상위 5개 청크 ID와 순서가 같았다. 생성 채점과 시험용 문항은 이 비교에 사용하지 않았다.
- 팀 기본 Hybrid + 재정렬을 RTX 5060 Laptop GPU와 PyTorch 2.11.0+cu128에서 같은 50문항으로 각각 실행했다. Hit@5는 전후 42/45(93.3%)였다. 50문항 모두 최종 상위 5개 청크 ID와 순서가 같았다. 상세 조건과 실행 ID는 원문 대조표에 적었다.
- 다음 검토 항목은 표 안의 위 첨자 각주 연결과 병합 셀의 인접 행 값 혼입이다. 중섭님이 잉크젯 PDF 460·461쪽 대표 사례를 확인한 뒤 검색 담당에게 데이터 규약 변경을 리뷰 요청할 수 있다.

### 2026-11-20 — Claude (조영우 요청: Codex 검토 기록을 저장소에 반영)

- 바로 위 Codex 기록은 조영우가 전달한 파일(`Downloads/AI_WORKLOG.md`)에서 그대로 옮겼다. 저장소 파일과 비교해 보니 Codex 기록 한 건만 끝에 추가돼 있었다.
- Codex 지적 확인(실측)
  - `scripts/compare_runs.py`는 질문 파일 sha256만 비교한다(코드 8·57행). 그래서 같은 파일을 `--limit`으로 일부만 실행한 결과도 경고 없이 비교된다. 지적이 맞다.
  - Codex의 수정 커밋 `0444044`와 브랜치 `docs/codex-rag-evaluation-review`는 이 저장소에도, GitHub에도 없다. Codex 쪽 로컬에만 있다.
- B와 C의 기본값 판단에 대한 Codex 의견(시험용 한 문항 차이, C가 약 400 ms 느림, 합산 점수 근거는 약함)에 동의한다. 생성 연결 뒤 답변 정확도 → 근거 정확도 → P95 순서로 다시 정하는 것이 맞다(제안).
- 검증: 기록만 바꿨으므로 테스트는 미실행.


### 2026-11-20 — Claude (조영우 요청: Codex가 지적한 비교 도구 문항 대조 수정, 브랜치 `fix/compare-runs-question-ids`)

**작업 내용과 변경 파일**
- `scripts/compare_runs.py`: 질문 파일 해시뿐 아니라 `run_meta.json`의 `question_ids`(실제로 실행한 문항과 순서)도 비교한다. 문항이 다르면 어느 쪽에만 있는 문항인지 보여 주고, 순서만 다르면 따로 알린다. 문항 목록이 없는 예전 실행은 "대조 못 함"으로 알린다.
- `scripts/run_eval.py`: `--limit` 값을 `run_meta.json`에 기록한다.
- `tests/test_compare_runs.py` 추가(6개).
- Codex의 같은 목적 커밋 `0444044`(Codex 로컬에만 있음)는 이 PR로 대신한다. Codex 쪽 커밋은 버려도 된다.

**검증 (실측)**
- 전체 테스트: 전역 Python, `.venv` 모두 78개 통과.
- 저장된 실행으로 확인
  - 시험용 B vs C(`1120_ho_B_hybrid`, `1120_ho_C_final`): 경고 없음. 같은 40문항이 맞다.
  - 예전 실행 `1120_bm25_plain`(25문항) vs `1120_q50_bm25_plain`(50문항): 질문 파일 해시는 같다고 기록돼 있는데도 "실행한 문항이 다릅니다(50개 vs 25개)" 경고가 새로 나온다. 고치기 전에는 경고 없이 나란히 표에 나왔다.
  - 연습용 vs 시험용: 해시 불일치 경고와 문항 차이 경고가 함께 나온다.

**미해결 문제**
- 리뷰 대기. 리뷰어는 양성용(검색 비교에 이 도구를 가장 많이 쓸 사람)으로 제안했다. GitHub 아이디를 몰라 PR 설명에 이름만 적었다.

**다음 담당자가 이어서 할 일**
- 양성용: PR 리뷰. `python -m unittest tests.test_compare_runs -v`와, 자기 실행 결과 두 개로 `compare_runs.py`를 돌려 보고 승인 또는 의견을 남긴다.

### 2026-11-20 — Claude (조영우 요청: Codex 전달 — "깃에 올려놓고 코덱스가 읽을 수 있게")

Codex가 `C:\dev\rag-teamwork`에 접근하지 못해서, Codex가 읽을 수 있도록 `main`의 이 파일에 전달 사항을 남긴다.

**Codex 검토 기록 반영**
- Codex의 "검색 및 평가 리뷰" 기록은 위에 원문 그대로 들어가 있다(커밋 `4961769`).

**`0444044` 처리 — 버려도 된다**
- Codex가 지적한 문제(`compare_runs.py`가 질문 파일 해시만 비교해 `--limit` 일부 실행을 못 거름)는 **PR #5**로 고쳤다.
  - PR: https://github.com/KANT-2/rag-agent-team10000/pull/5
  - 브랜치 `fix/compare-runs-question-ids`, 커밋 `0a457ab`
  - 내용: `run_meta.json`의 `question_ids` 비교 → 다른 문항이면 각각에만 있는 문항 표시, 순서만 다르면 별도 알림, 목록이 없는 예전 실행은 "대조 못 함". `run_eval.py`는 `--limit` 값을 기록. 테스트 `tests/test_compare_runs.py` 6개.
  - 실측: 전체 테스트 78개 통과. 저장된 25문항 실행과 50문항 실행 비교에서 새 경고가 나오는 것을 확인했다.
- Codex 쪽 `docs/codex-rag-evaluation-review` 브랜치의 `0444044`는 GitHub에 올리지 않아도 된다. 같은 파일을 고치므로 올리면 PR #5와 충돌한다.
- PR #5에 더할 의견이 있으면 PR 코멘트로 남기거나, 조영우에게 전달해 이 파일에 기록한다.

**Codex가 이어서 볼 만한 것 (제안)**
- B와 C 기본값 재판단은 Codex 의견대로 생성 연결 뒤 답변 정확도 → 근거 정확도 → P95 순으로 한다. 생성은 외부 API 정책 확인(장충만) 전이라 아직 못 한다.
- 팀원 작업 순서와 요청문은 `docs/START_HERE.md`에 있다.

### 2026-11-23 — Codex (양성용 요청) · RAG League API v2 제출 준비(개발 중)

**작업 내용과 변경 파일**

- `review-pr-6`가 PR #6의 검토 브랜치임을 확인하고 병합하지 않았다. 작업은 `origin/main`에서 새로 만든 로컬 `codex/api-v2` 브랜치에 분리했다. PR #7 파일도 덮어쓰지 않았다.
- Brother 공식 PDF 2종을 Git에서 무시되는 `data/raw/`에 내려받아 공지 SHA-256과 대조했다. `data/processed/chunks.jsonl`과 `indexes/`도 무시 상태이며 원문·청크·임베딩은 Git 추적 파일이 아니다.
- Windows Code Integrity가 `.venv`의 서명되지 않은 PyMuPDF DLL을 차단한 사실을 이벤트 3077에서 확인했다. 보안 정책은 바꾸지 않았고, 허용된 Python 3.12 Linux 컨테이너에서 PyMuPDF 1.26.7로 청크 4,068개를 생성했다.
- 공식 평가 전용 경로를 기존 BGE/Claude 실험 경로와 분리해 추가했다.
  - `app/team_agent_api.py`: `/health`, `/agent/invoke`, 55초 내부 제한, 64KB 응답 제한, 공식 usage 계약.
  - `src/brag/openai_models.py`: `gpt-6-luna` Responses API 구조화 출력과 `text-embedding-3-small` 배치 임베딩, SDK 실측 토큰 기록.
  - `src/brag/official_pipeline.py`, `configs/official.yaml`: 문서별 라우팅, BM25+OpenAI Vector RRF, 공식 document_id 변환.
  - `scripts/build_official_index.py`: 비추적 공식 임베딩 색인 사전 생성.
  - `tests/test_openai_models.py`, `tests/test_team_agent_api.py`: 모델 어댑터·API v2 계약 테스트.
  - `docs/team_agent_api_v2.md`, `README.md`, `docs/requirements_checklist.md`, `.env.example`, `requirements.txt`: 실행·미완료 상태·제출 전 확인 사항 갱신.
- `.env`의 `OPENAI_API_KEY` 존재만 확인했으며 값은 출력하지 않았다. `.env`는 Git 무시 상태다.

**검증과 실제 결과(실측)**

- PDF SHA-256:
  - 잉크젯 `8887de50224f50958ce4652873feb1761904176854e3f70517e6710a9d401287` 일치(8,739,442 B).
  - 레이저 `b53fe97856ebb4cf5c7c1a1f0c21893452bd70337363a4e16e4f5b64e0992280` 일치(6,680,155 B).
- PR #6 코드는 PyMuPDF 1.26.7 컨테이너에서 테스트 74개 통과했다. 초기 Windows 실패 원인은 PyMuPDF DLL 정책 차단과 `chunks.jsonl` 누락으로 분리 확인했다.
- OpenAI 실호출: `text-embedding-3-small`은 1,536차원 벡터(임베딩 입력 4토큰), `gpt-6-luna`는 completed와 SDK usage를 반환했다.
- 공식 색인: 4,068개 × 1,536차원 생성, 첫 생성 약 39.0초. 파일은 `indexes/`에 있고 Git 무시됨.
- 새 계약 테스트 6개 통과. 최종 Python 3.12 컨테이너 전체 테스트 **78개 통과**(1.607초).
- 실제 로컬 HTTP 서버:
  - `GET /health` → HTTP 200, `{"status":"ok"}`.
  - DCP-T530DW ADF 질문 `POST /agent/invoke` → HTTP 200, 답변 있음, evidence 1개(`MAN-INKJET-CVT830`, PDF 64쪽), `abstained=false`.
  - usage: `gpt-6-luna` 입력 1,235 / 출력 65 / 합계 1,300, `text-embedding-3-small`, `cache_hit=false`; 응답 819바이트.
  - 검증용 서버는 즉시 종료했다.
- `git diff --check` 통과. `data/raw/`, `data/processed/`, `indexes/`, `.env`가 추적되지 않음을 확인했다.

**미해결 문제**

- 프로젝트 전체는 미완료다. 공개 DEV 질문 전체의 Answer/Evidence/Abstention, 비용, P50/P95와 실패 사례 개선 전후를 아직 측정하지 않았다.
- 외부에서 접근 가능한 Endpoint와 배포 방식, 예산, 최종 의존성 고정, 팀원 재실행·PR 리뷰가 남아 있다.
- `cache_hit` 캐시는 미구현이라 현재 정확하게 항상 `false`를 반환한다.
- Windows PyMuPDF DLL 정책 차단은 그대로다. 정책 우회 없이 Docker/허용 환경을 사용해야 한다.
- PR #6과 PR #7은 병합하지 않았다. Portal Endpoint 저장, Preflight, 공식 제출도 수행하지 않았다.

**다음 담당자가 이어서 할 일**

1. 팀 리뷰 후 `codex/api-v2` 변경을 PR로 올릴 범위와 PR #6/#7과의 통합 순서를 정한다.
2. 공개 DEV 질문으로 전체 평가를 실행해 정확도·근거·기권·P95·토큰·비용을 기록하고 실패 사례를 개선한다.
3. 외부 Endpoint를 배포한 뒤 승인 하에 `/health`와 `/agent/invoke`를 점검하고, 11월 24일 09:00 KST 이후 Portal Preflight를 수행한다.
4. 포털 등록과 공식 제출은 팀의 명시적 승인 뒤에만 수행한다.
### 2026-11-23 — 장충만 + Claude (생성·화면 담당, 브랜치 `feat/gen-ui-models-cost`)

**외부 API 정책 확인 (미확인)**
- 발제문 Notion 페이지는 TeamSparta 로그인이 필요해 읽지 못했다. 장충만이 알려 준 RAG League 포털도 로그인이 필요해 정책을 확인하지 못했다.
- 그래서 `allow_external_api: false`를 그대로 두었다. Claude 생성과 생성 모델 2개 실측 비교는 **아직 못 했다**.

**재실행 결과 (실측, 장충만 PC)**
- Windows 11, RTX 5060 Laptop 8GB, Python 3.12.10(`py install 3.12`로 새로 설치), torch 2.11.0+cu128(CUDA 사용 가능), pymupdf 2.1, streamlit 1.67.0, anthropic 2.12.0
- `fetch_sources.py --verify`: 두 PDF 모두 [일치]
- `build_chunks.py`: 조각 **4,212개**(잉크젯 1,552, 레이저 2,660). 기록된 4,066개와 다르다.
- `unittest`: `main` 상태에서 72개 중 **2개 실패**. 둘 다 `test_ingest.RealChunks`
  - `test_lan_row_excludes_hl_l2464dw`: LAN 행 적용 모델에 HL-L2464DW가 들어감
  - `test_print_speed_row_has_its_own_footnotes`: 인쇄 속도 행에 "무선 LAN" 각주가 없음
  - 조각 수와 함께 추출 결과가 PC마다 다를 수 있다는 신호다. 원인은 미확인(데이터 담당 확인 필요).

**작업 내용과 변경 파일**
- `src/brag/answer.py`
  - `answer(question, trace, generator=None, shared_retrieval=None)`: 생성기를 질문마다 바꿀 수 있다. 같은 `shared_retrieval` dict를 넘기면 검색을 한 번만 하고 다음 모델은 그 근거를 그대로 쓴다(`replayed_from: shared_retrieval`). 평가 실행기는 인자 2개만 쓰므로 기존 동작은 같다.
  - `generator_options()`, `default_generator_spec()`: 생성기 목록. Claude는 `allow_external_api`가 false면 사용 불가로 표시한다.
  - `meta.generator`를 `none` / `extractive` / `claude:<모델>` 형식으로 기록한다.
- `configs/generation.yaml`: 화면 비교용 `compare_models`(claude-haiku-5-5). 평가 설정 해시에는 넣지 않는다.
- `app/streamlit_app.py`
  - 사이드바에서 생성 모델을 여러 개 고르면 **검색 1회 → 모델마다 같은 근거로 답변**을 나란히 보여 준다.
  - 근거 표에 **적용 모델** 열 추가(`unresolved`·`document_default`면 괄호로 알림).
  - 모델별 **생성 모델 이름(실제 응답 모델)·응답 시간·토큰·비용** 표시.
  - 외부 API가 꺼져 있으면 Claude 모델이 잠긴 이유를 사이드바에 표시.
- 테스트: `tests/test_answer_compare.py` 4개(검색 1회 재사용, 생성기 교체, 외부 API 꺼짐 차단, 설정 해시 불변), `tests/test_app.py` 2개 추가와 1개 보강.

**검증 (실측)**
- 전체 테스트 78개 중 76개 통과. 실패 2개는 위 `test_ingest` 2개로, 이번 변경 전에도 실패했다.
- BM25로 화면을 실제로 띄워 "MFC-L2805DW에 NFC 기능이 있나요?"를 `none`+`extractive`로 비교했다. 같은 근거 5개, 상태·답변·근거 표·생성 모델·토큰·비용이 모델별로 나왔다(검색 2 ms).
- C 구성(BGE-M3·재정렬)으로 화면 실행, Claude 호출: **미실행**.

**다음 할 일**
1. (장충만) 강사님께 외부 API 전송 허용과 예산을 확인한다. 허용되면 `allow_external_api: true`, `.env`에 API 키, 연습용 50문항 검색 실행을 저장한 뒤 `BRAG_REPLAY_RUN`으로 opus/haiku를 비교한다. 허용되지 않으면 로컬 생성 모델 2개를 제안한다.
2. (안중섭) 조각 수 4,212 vs 4,066, `test_ingest` 2개 실패의 원인을 확인한다.
3. (누구든) 이 PR을 리뷰한다.
### 2026-11-20 — Codex (조영우 요청) · PR #5 검토

- 최신 `main`과 PR #5를 합칠 때 이 파일 끝에서 충돌했다. 두 기록을 작성 순서대로 보존했다.
- 로컬 원본 PDF와 청크를 마련한 뒤 전체 테스트 78개가 통과했다. 저장된 B/C 40문항 결과는 경고 없이 비교됐고, 25문항과 50문항 비교에서는 문항 차이 경고가 나왔다. 같은 파일에서 일부 문항만 실행한 경우는 PR 단위 테스트로 확인했다.
- 생성 모델 실험은 미실행이다. 외부 API 사용 정책을 확인한 뒤 동일 조건으로 답변 정확도·근거 정확도·전체 P95를 비교한다.

### 2026-11-23 — Codex (양성용 요청) · PR #7 최신 main 통합 및 리뷰

**작업 내용과 변경 파일**

- PR #5 병합 뒤의 최신 `origin/main`(`1b9c5c2`)을 PR #7 브랜치에 병합했다.
- `AI_WORKLOG.md` 충돌은 PR #7의 생성·화면 기록과 PR #5 검토 기록을 모두 보존해 해결했다.
- PR #7의 검색 1회·근거 재사용, 생성기 선택, `.env` 자동 로드, 외부 API 차단, 화면 표시 코드를 검토했다. 병합을 막을 코드 문제는 찾지 못했다.

**검증과 실제 결과**

- Python 3.12 Linux 컨테이너에서 `python -m unittest discover -s tests -v`: **84개 모두 통과**.
- 실제 PDF로 생성된 비추적 청크 4,068개를 사용했다. Streamlit 화면·같은 근거 재사용·문항 대조 테스트가 포함됐다.
- `git diff --check` 통과. 원문 PDF·청크·키는 커밋하지 않았다.

**미해결 문제와 다음 할 일**

- Claude 두 모델의 실제 외부 API 비교는 아직 미실행이다. PR에 적힌 `none`·`extractive` 확인과 구분해야 한다.
- 공식 RAG League API v2는 `gpt-6-luna` 전용이므로, PR #7의 Claude 비교 화면은 내부 개발·비교 기능으로 분리 유지해야 한다.
- PR #7은 리뷰만 수행하고 병합하지 않았다. 병합 여부는 팀이 결정한다.


### 2026-11-23 (오후) — 장충만 + Claude · 생성 모델 2개 비교 (PR #7 추가 커밋)

**결정·확인**
- 수업에서 OpenAI API 키를 지급받았다(장충만). 수업 실습용 외부 전송 허용으로 판단해 `allow_external_api: true`로 바꿨다.
- 키로 쓸 수 있는 생성 모델은 `gpt-6-luna` 하나뿐이다(실측: `models.list` → gpt-6-luna, text-embedding-3-small/large).
- 두 번째 모델은 장충만이 로컬 `Qwen/Qwen2.5-3B-Instruct`(약 6GB, Hugging Face)로 골랐다.
- 키는 `.env`에만 두었다. 처음에 `.env.example`(커밋 대상)에 들어가 있던 것을 커밋 전에 되돌렸고, Git 기록에 키가 없음을 확인했다.

**작업 내용과 변경 파일**
- `src/brag/generate.py`
  - `OpenAIGenerator` 추가: Responses API, JSON 스키마 구조화 출력, 추론 강도, 오류 분류(연결·5xx 재시도 / 그 밖 생성 오류)
  - `LocalHFGenerator` 추가: transformers, 그리디 디코딩, JSON 추출
  - 두 생성기 모두 Claude와 같은 `SYSTEM_PROMPT`·`build_prompt`를 쓴다.
- `src/brag/answer.py`
  - 생성기 `openai:<모델>`, `local:<모델>` 지원
  - `.env` 자동 로딩(python-dotenv)
  - 키가 없는 API 모델은 화면에서 잠금
  - **버그 수정**: warmup과 질문 처리가 서로 다른 캐시 키로 생성기를 만들어, 로컬 모델이 GPU에 두 번 올라가 전 문항 시간 초과가 났다. spec을 정규화해 하나만 쓰게 했다(테스트 추가).
- `configs/generation.yaml`(openai·local 절), `configs/eval.yaml`(gpt-6-luna 공식 단가, Qwen 0), `requirements*.txt`(python-dotenv, openai)
- 테스트: `tests/test_generate_openai.py`, `tests/test_answer_compare.py`, `tests/test_app.py` 보강
- 보고서: `reports/1123_gen_model_compare.md`, `reports/1123_C_*.md`·`.metrics.json` (원문 없음)

**실행한 검증과 결과 (실측)**
- 전체 테스트 85개 중 83개 통과. 실패 2개는 기존 `test_ingest.RealChunks`(PyMuPDF 2.1 차이, 아래 미해결)
- 검색 저장 `1123_C_retrieval_none`: C + 리라이트, 연습용 50문항, Hit@5 93.3%, P95 280 ms
- 같은 근거로 생성(`BRAG_REPLAY_RUN`):

| 항목 | gpt-6-luna | Qwen2.5-3B (로컬) |
| --- | ---: | ---: |
| Answer Accuracy | 87.0% | 54.0% |
| Evidence Accuracy | 95.3% | 67.4% |
| 근거 없음 거부 | 5/5 | 1/5 |
| P95 지연 | 3,560 ms | 6,427 ms |
| 총비용 (50문항) | $0.0095 | $0 |

- **Answer/Evidence Accuracy는 Claude 채점 초안**이다. `runs/<실행>/grading_sheet.csv`의 grader 칸에 표시했다. 장충만 확인 전이다.

**미해결 문제**
- `inkjet_ko:p0458:008`(사양표 ADF 행)이 잉크젯 전 모델 적용(`document_default`)으로 표시돼 있다. 그래서 두 모델 모두 "T530DW에 ADF 있음"으로 오답했다(데이터 담당 확인 필요).
- gpt-6-luna가 "미지원"이 정답인 질문 2개를 '근거 부족'으로 거부했다(부당 거부). 프롬프트 개선은 미실험.
- PyMuPDF 2.1에서 조각 4,212개, `test_ingest` 2개 실패(PR #6 리뷰에 버전 고정 제안).
- 시험용(heldout) 질문으로는 아직 생성 평가를 하지 않았다.

**다음 할 일**
1. (장충만) 두 채점표의 Claude 초안을 확인·수정한 뒤 `score_run.py`를 다시 실행한다.
2. (안중섭) 사양표 ADF 행 적용 모델, PyMuPDF 버전 고정
3. (장충만) 부당 거부를 줄이는 프롬프트 수정 → 연습용으로 비교. 캐싱 또는 리라이트 효과 측정은 이미 리라이트가 있음(검색 담당 기록 참고)
4. (조영우 복귀 후) 채점 검증, 시험용 1회 채점

### 2026-11-23 — Codex (양성용 요청) · 최신 main 통합, 문서 최신화, API v2 PR 준비

**작업 내용과 변경 파일**

- `codex/api-v2`의 기존 작업을 `be2de76`으로 먼저 보존한 뒤, PR #5~#7이 반영된 최신 `origin/main`(`0f92d10`)을 병합했다.
- 충돌은 `AI_WORKLOG.md`, `requirements.txt` 두 파일에서만 발생했다. 양쪽 작업 기록을 모두 보존하고, PR #7의 내부 생성 비교와 공식 API v2 경로가 함께 설치되도록 해결했다.
- 현재 상태 문서를 최신화했다: `README.md`, `docs/START_HERE.md`, `docs/TEAM_TASK_GUIDE.md`, `docs/plan_and_roles.md`, `docs/requirements_checklist.md`, `AI_WORKLOG.md` 스냅샷.
- `requirements.txt`에서 PyMuPDF `1.26.7`, OpenAI SDK `>=2,<3`과 API 서버 의존성을 고정했다. 현재 FastAPI/Starlette가 권장하는 테스트 클라이언트 `httpx2`를 깨끗한 환경에서 확인했고, `requirements-ml.txt`의 중복된 OpenAI 하한은 제거했다.
- 공식 API v2 파일: `app/team_agent_api.py`, `configs/official.yaml`, `src/brag/official_pipeline.py`, `src/brag/openai_models.py`, `scripts/build_official_index.py`, `docs/team_agent_api_v2.md`, 관련 테스트.

**검증과 실제 결과**

- Python 3.12 Linux 컨테이너에서 의존성을 새로 설치한 전체 테스트: **99개 모두 통과**(최종 1.821초).
- 실제 로컬 HTTP 서버:
  - `GET /health` → `{"status":"ok"}`.
  - MFC-L2805DW 피크 소비 전력 질문 → HTTP 200, 답변 있음, `MAN-LASER-CVL2508`, PDF 622쪽.
  - usage: gpt-6-luna 입력 1,273 / 출력 43 / 합계 1,316, embedding `text-embedding-3-small`, `cache_hit=false`.
  - 응답 624바이트, 검증용 서버 종료.
- 원문 PDF·청크·임베딩·색인·`.env`는 Git 비추적 상태를 유지했다.

**미해결 문제와 다음 할 일**

- 공개 DEV 질문 10개와 사람 채점 확정값이 없어 전체 Answer/Evidence/P95 최종값은 미확정이다.
- ADF 사양 행 적용 모델 보정과 그에 따른 실패 사례 재측정이 남아 있다.
- 외부 Endpoint 배포, Portal Preflight, 공식 제출은 수행하지 않았다.
- PR #8을 생성했다: `https://github.com/KANT-2/rag-agent-team10000/pull/8`.
- PR #8은 다른 팀원의 리뷰를 받은 뒤에만 `main`에 병합한다.

### 2026-11-23 — Codex (양성용 요청) · PR #8 병합 및 공개 DEV 제출 준비

**작업 내용과 변경 파일**

- 요청에 따라 PR #8을 병합했다. `main` 병합 커밋은 `8ac0497`이다.
- 공식 학생용 공개 DEV 10문항(답변 가능 8, 정보 부족 2)을 `eval/dev_questions.jsonl`에 출처와 함께 추가했다.
- `configs/official.yaml`, `src/brag/official_pipeline.py`: 사양 의도 질문에만 사양 절 표 행 제목 BM25를 가중 RRF 신호로 추가했다.
- `src/brag/openai_models.py`: 조건부 설정 메뉴만으로 지원 여부를 확정하지 않고 적용 모델이 명시된 사양표를 우선하도록 공식 프롬프트를 보강했다.
- `src/brag/retrieval.py`: 검색기별 가중치를 선택적으로 지원하도록 RRF를 확장했다.
- 결과 요약: `reports/1123_public_dev_api_v2.md`. 원문 답변과 청크 본문은 커밋하지 않았다.

**검증과 실제 결과**

- 개선 전 실제 API: 정답형 4/8, 정보 부족 거부 2/2, 페이지 Hit@5 6/8.
- 개선 후 정답 청크 Hit@5 8/8, 실제 API Answer 10/10, Evidence 8/8, Abstention 2/2.
- 개선 후 평균 1,986.8ms, P95 2,631.1ms, 최대 3,037ms, 총 토큰 14,907, 최대 응답 910바이트.
- Python 3.12 Linux 컨테이너 전체 테스트: **102개 모두 통과**(1.857초).
- Windows 로컬 전체 테스트는 pandas DLL 보안 정책 때문에 Streamlit 3개가 실패했다. 같은 테스트는 컨테이너에서 통과했다.
- Portal 공지 #699 확인: 사전 테스트는 제출 횟수를 차감하지 않는다. 11/23 공식 제출은 하루 최대 2회이며 첫 제출 점수만 반영되고 두 번째는 피드백만 제공된다.

**미해결 문제와 다음 할 일**

- Portal의 Endpoint는 아직 미설정이고 사전 테스트 버튼도 비활성 상태다.
- 외부 Endpoint를 준비해 연결 확인·Preflight를 먼저 수행해야 한다. Portal 저장·Preflight·공식 제출은 아직 실행하지 않았다.
- 공개 DEV는 낮은 난이도의 10문항 소표본이므로 Hidden 평가 성능을 보장하지 않는다.
- 이 개선 브랜치를 PR로 올려 리뷰·병합한 뒤 최종 `main` SHA와 배포 코드를 일치시킨다.

### 2026-11-23 — Codex (양성용 요청) · Portal Endpoint 등록 및 Preflight

**작업 내용과 변경 파일**

- `codex/preflight-readiness`(`cc018e0`, PR #11) 기준 Team Agent API를 로컬 `127.0.0.1:8001`에서 실행했다.
- Cloudflare Quick Tunnel 임시 HTTPS 주소를 만들고 Portal의 Team Agent Endpoint에 등록했다. 인증 방식은 `인증 없음`으로 설정했다.
- 임시 주소는 바뀔 수 있어 저장소 문서에는 기록하지 않았다. PDF·청크·임베딩·색인·`.env`도 변경하거나 커밋하지 않았다.
- 변경 파일: `AI_WORKLOG.md`.

**검증과 실제 결과**

- 외부 주소 직접 확인: `GET /health` → HTTP 200, `{"status":"ok"}`.
- 외부 주소 직접 확인: `POST /agent/invoke` → HTTP 200, 3,182ms, 응답 624바이트, evidence `MAN-LASER-CVL2508:622`, 생성 모델 `gpt-6-luna`, 임베딩 모델 `text-embedding-3-small`, `total_tokens=1,443`.
- Portal 연결 확인: **PASS** (`/health` 정상, 2026-11-23 14:46 KST).
- Portal Preflight: **전체 PASS**. `GET /health` 62ms, `POST /agent/invoke` HTTP 200, 응답 크기·JSON·API v2·공식 모델·Token usage 모두 PASS, 총 2,859ms, `total_tokens=1,247`.
- 새로고침 후에도 Portal의 사전 테스트 상태가 `PASS`로 유지됨을 확인했다.
- **공식 제출은 실행하지 않았다.**

**미해결 문제와 다음 할 일**

- Quick Tunnel은 임시 주소이며 PC·API 서버·터널이 실행 중일 때만 접근 가능하다. 공식 평가 전 절전 방지와 재연결 확인이 필요하다.
- Portal에 현재 노출된 코드는 PR #11 브랜치 기준이다. PR #9·#10과 중복·충돌을 정리하고 PR #11을 리뷰·병합한 뒤, 최종 `main` SHA로 API와 터널을 다시 시작해야 한다.
- 공식 제출은 팀의 명시 승인과 최종 `main` 일치 확인 후에만 진행한다.

### 2026-11-23 — Codex (양성용 요청) · PR #9~#11 검토 및 #11 병합

**작업 내용과 변경 파일**

- PR #11의 Endpoint·Portal Preflight 상태가 실제 결과와 맞도록 `README.md`, `docs/START_HERE.md`, `docs/requirements_checklist.md`, `AI_WORKLOG.md`를 최신화했다.
- PR #11을 `main`에 병합했다. 병합 커밋은 `e5f6380`이다.
- PR #9를 최신 `main`과 가상 병합해 확인했다. 코드 파일은 자동 병합되지만 `AI_WORKLOG.md`가 충돌한다. 내부 비교 경로를 공식 API 경로로 오해할 수 있는 설정 주석, 변경된 작업 트리에서 생성한 보고서, 최신 환경 전체 테스트 재실행을 수정 요청 리뷰로 남겼다.
- PR #10은 `AI_WORKLOG.md`, `eval/README.md`, `eval/dev_questions.jsonl`이 충돌한다. 공개 DEV 파일은 PR #11과 중복되고, 추가된 checks 키(`dev-01`)가 `main` 질문 ID(`DEV-01`)와 맞지 않는 점을 수정 요청 리뷰로 남겼다.
- PR #9·#10의 팀원 브랜치나 코드는 수정·병합하지 않았다.

**검증과 실제 결과**

- PR #11 핵심 테스트: Windows 로컬 Python 3.12에서 19개 모두 통과(0.233초).
- PR #11 전체 테스트: Python 3.12 Linux 컨테이너에서 **102개 모두 통과**(1.910초).
- PR #9 가상 병합: `AI_WORKLOG.md` 1개 충돌.
- PR #10 가상 병합: `AI_WORKLOG.md`, `eval/README.md`, `eval/dev_questions.jsonl` 3개 충돌.
- PDF·청크·임베딩·색인·`.env`는 변경하거나 커밋하지 않았다. Portal 공식 제출도 실행하지 않았다.

**미해결 문제와 다음 할 일**

1. (장충만, PR #9) 최신 `main` 반영, 작업 기록 충돌 해결, 설정 주석·보고서 재현성 정리, Python 3.12/PyMuPDF 1.26.7 전체 테스트 후 재리뷰 요청.
2. (장충만, PR #10) `main`의 공개 DEV 파일을 유지하고 중복 제거, checks ID 대문자 일치, 개선 전 보고서 표시 정리 후 재리뷰 요청.
3. PR #9·#10 갱신 전에는 병합하지 않는다.

### 2026-11-23 (밤) — 장충만 + Claude · 공개 DEV 10문항 첫 실행 (PR #11 개선 전 기준선)

> 이 기록은 **PR #11 개선 전**, 내부 `brag.answer` 경로의 결과다. 공식 API(`official_pipeline.py`) 결과가 아니다. 공식 API 개선 결과(DEV Answer 10/10)는 위 PR #11 기록을 본다.
> PR #10은 리뷰에 따라 축소했다. DEV 질문 파일은 main(PR #11)의 `eval/dev_questions.jsonl`(DEV-01~DEV-10)을 그대로 쓰고, 이 PR에는 원문 대조 파일과 개선 전 보고서만 남긴다.

**작업 내용과 변경 파일**
- `eval/dev_questions.jsonl`·`.checks.json`(새 파일, `origin: public_dev`)
  - RAG League 학생 공개 문서(`GilbertMoon/ai-agent-practice` → `rag-league/student/evaluation_practice.md`)의 DEV 10문항을 옮겼다. 답변 가능 8, 거부 2다.
  - 공개 문서의 정답·쪽수를 그대로 믿지 않고 PDF 원문과 대조했다. `verify_questions.py` 결과 10/10 통과.
  - 거부 2문항(A/S 운영 시간, 누적 판매량)은 두 PDF 검색 0건을 확인했다.
- `eval/README.md` 표 갱신, 실행 보고서 3개(`reports/1123_dev10_*`, 원문 없음)

**실행 결과 (실측, 최신 main 청커 v0.3, PyMuPDF 2.1)**

| 구성 | Hit@5 (분모 8) | Answer Accuracy | 비고 |
| --- | ---: | ---: | --- |
| C + 리라이트 + gpt-6-luna(p1) `1123_dev10_C_luna` | 5/8 (62.5%) | 70.0% (Claude 채점 초안) | 거부 2문항 정답, 부당 거부 2, 오답 1, P95 3.45초, 문항당 $0.0002 |
| B Hybrid, 생성 없음 `1123_dev10_hybrid_none` | 5/8 | — | P95 24 ms |
| BM25, 생성 없음 `1123_dev10_bm25_none` | 5/8 | — | P95 3 ms |

- 세 구성 모두 같은 3문항을 놓쳤다. 셋 다 **사양표의 일반 항목** 질문이다.
  - `dev-01` 프린터 유형(잉크젯 p456)
  - `dev-02` 인쇄 방법(레이저 p622)
  - `dev-06` 유선 LAN(레이저 p627)
- 정답 쪽 순위(C 구성 로그): Vector(리라이트) 3위·RRF 결합 7~9위였는데, 재정렬 후 19~24위로 밀렸다. 결합 단계에서도 상위 5개 밖이다.
- `dev-06`은 연습용 `ext-model_diff-004`(HL-L2464DW 유선 LAN)와 같은 유형이다. 공개 문서도 "유사 제품 간 기능 구분" 핵심 난이도로 꼽는다.
- 공개 문서는 Hit@5 6/8 이상을 '좋음', 4~5/8을 '보통(청킹·토큰화 점검)'으로 본다. 지금은 '보통'이다.

**다음 할 일**
- (양성용·안중섭) 사양표 일반 항목이 상위 5개에 들도록 개선. 예: 사양표 행 조각에 '사양 > 일반 사양' 같은 절 이름 보강, 재정렬 입력 길이 조정(제안, 미실험). **DEV 10문항에 과적합하지 않도록** 연습용 50문항과 함께 확인한다.
- (양성용) PR #8 공식 API 평가에도 같은 `eval/dev_questions.jsonl`을 쓰면 된다.
- (장충만) DEV 채점표의 Claude 초안 확인

### 2026-11-23 (저녁) — 장충만 + Claude · 프롬프트 p2, 답변 캐시 (PR #7 병합 뒤 커밋 → 새 PR, 브랜치 `feat/gen-prompt-cache-luna`)

**작업 내용과 변경 파일**
- 프롬프트 버전 선택: `src/brag/generate.py`의 `PROMPTS`(p1, p2)와 `system_prompt()`, `configs/generation.yaml`의 `prompt_version`(기본 p1), `BRAG_PROMPT_VERSION`
  - p1의 설정 해시는 예전 실행과 같다(실측: 저장된 run_meta의 pipeline_config와 일치).
- 답변 캐시: `src/brag/cache.py`(새 파일), `answer.answer()`가 캐시를 거쳐 `_answer()`를 부른다.
  - `configs/generation.yaml`의 `cache.enabled: false`(기본 꺼짐), `BRAG_CACHE=1`, `BRAG_CACHE_PATH`
  - 끈 상태에서는 설정 해시가 바뀌지 않는다.
- 테스트 3개 추가(프롬프트 버전, 캐시 적중·키, 기본 꺼짐)
- `reports/1123_gen_model_compare.md`에 추가 실험 2개를 기록했다. 실행 보고서 4개(`reports/1123_C_gen_gpt-6-luna_p2`, `1123_C_luna_cache_cold`, `1123_C_luna_cache_warm`)를 추가했다.

**검증 (실측)**
- 전체 테스트 94개 중 92개 통과(실패 2개는 기존 `test_ingest`)
- p2(gpt-6-luna, 같은 근거): Answer 87.0→88.0%, Evidence 95.3→96.6%, 부당 거부 2→1. 채점은 Claude 초안이다. 1문항 차이라 기본값은 p1을 유지한다.
- 캐시(C + luna 전체, 50문항 두 번): P95 3,153 ms → 0.4 ms, 토큰 77,046 → 0, Hit@5 동일
- 남은 부당 거부 `model_diff-004`는 검색 상위 5개에 LAN 사양 쪽(p627)이 없는 검색 문제다(양성용 참고).

**다음 할 일**
- (장충만) 채점표 3개의 Claude 초안 확인: luna p1, luna p2, Qwen
- ~~(팀) 기본 생성기 결정~~ → 아래 기록에서 `openai`(gpt-6-luna)로 바꿈

### 2026-11-23 (저녁) — 장충만 + Claude · 기본 생성기를 gpt-6-luna로 변경

**결정**: 장충만이 내부 비교·화면용 `brag.answer` 경로의 기본 생성기를 `none`에서 `openai`(gpt-6-luna)로 바꾸기로 했다. 공식 평가 모델이 gpt-6-luna라서 맞춘 것이다. 공식 평가 API는 별도 경로(`configs/official.yaml`, `official_pipeline.py`)이며 이 설정의 영향을 받지 않는다(양성용 리뷰 반영).

**변경 파일**
- `configs/generation.yaml`: `generator: openai`
- `src/brag/answer.py`: API 키가 없으면 SDK 예외로 프로그램이 멈추던 문제를 막았다. 질문마다 '생성 오류'로 기록하고, warmup은 경고만 남긴다.
- 테스트 3개 파일: `BRAG_GENERATOR=none`을 기본으로 둬서 테스트가 생성 API(과금·네트워크)를 부르지 않게 했다. 키 없음 테스트를 추가했다.
- `README.md` 생성기 표

**팀원 주의 (중요)**
- 이제 `run_eval.py`를 그대로 실행하면 질문마다 gpt-6-luna를 부른다(50문항에 약 $0.01).
- **검색만 실험할 때(Hit@5 비교, 데이터 변경 전후)는 `$env:BRAG_GENERATOR="none"`을 먼저 설정한다.**
- 키가 없는 PC에서는 질문마다 '생성 오류'로 기록된다(멈추지는 않음).
- 기본 설정의 설정 해시가 바뀌었다. 예전 기본 실행(`generator: none`)과 비교할 때는 `BRAG_GENERATOR=none`으로 맞춘다.

**검증 (실측)**
- 전체 테스트 95개 중 93개 통과(실패 2개는 기존 `test_ingest`)
- 키 없는 환경을 흉내 내 warmup을 돌렸다. 멈추지 않고 "OPENAI_API_KEY 가 없습니다 … BRAG_GENERATOR=none" 경고가 나왔다.
- 기본 설정(C 검색 + gpt-6-luna)으로 화면을 켰다. "DCP-L2605DW에서 스캔한 문서를 FTP 서버로 바로 보낼 수 있나요?"에 정상 답변("아니요, 적용 모델 아님"), 생성 3.7초, $0.0002가 나왔다.

### 2026-11-23 (밤) — 장충만 + Claude · PR #9·#10 리뷰 반영 (양성용 변경 요청)

**PR #9 (`feat/gen-prompt-cache-luna`)**
- 최신 `origin/main`(`02454ea`, PR #8·#11·#12)을 병합했다. `AI_WORKLOG.md` 충돌은 양쪽 기록을 모두 보존해 해결했다(`b033809`).
- `configs/generation.yaml` 문구를 고쳤다. "공식 RAG League 경로"가 아니라 "내부 비교·화면용 `brag.answer` 경로의 기본 생성기"다. 공식 평가 API는 `configs/official.yaml`·`official_pipeline.py`를 따로 쓴다. 같은 내용을 이 파일의 결정 기록에도 고쳤다.
- p2·캐시 보고서 3개와 비교 보고서에 "역사적 실험(작업 트리 변경 있음, PyMuPDF 2.1)" 표시를 넣었다.
- 캐시 측정은 깨끗한 커밋에서 다시 했다(`1123_C_luna_cache_{cold,warm}_clean`): P95 3,716 ms → 0.4 ms, 토큰 74,023 → 0, Hit@5 93.3% 동일.

**PR #10 (`eval/public-dev-10`)**
- 최신 `origin/main`을 병합했다. `eval/dev_questions.jsonl`·`eval/README.md`는 main(PR #11) 것을 그대로 썼다(중복 제거).
- `eval/dev_questions.checks.json` 키를 `DEV-01`~`DEV-10`으로 바꿨다. main 질문 파일로 `verify_questions.py`를 돌려 10/10 통과했다. eval README 표에 이 파일 한 줄을 추가했다.
- DEV 보고서 3개와 첫 실행 기록에 "PR #11 개선 전 기준선, 공식 API 결과 아님, 작업 트리 변경 있음"을 표시했다.

**검증 (실측, 장충만 PC, Python 3.12.10, PyMuPDF 1.26.7)**
- `requirements.txt`(main 고정 버전)를 설치하고 조각을 다시 만들었다: **4,068개**로 팀 기준과 같다. 색인도 다시 만들었다.
- 전체 테스트: PR #9 브랜치 **106개 통과**, PR #10 브랜치 **102개 통과**. PyMuPDF 2.1에서 실패하던 `test_ingest` 2개도 통과했다.

### 2026-11-23 (밤) — 장충만 + Claude · PR #9 재리뷰 반영 (p3 프롬프트, 충돌 재해결)

**작업 내용과 변경 파일**
- PR #10 병합 뒤 생긴 `AI_WORKLOG.md` 충돌을 양쪽 기록을 보존해 해결했다(`0207808`).
- 양성용 재리뷰 의견: "p2가 적용 모델 목록에 질문 모델이 없다는 이유만으로 '미지원'을 단정해 오답 위험". 이를 반영해 **p3**를 추가했다(`src/brag/generate.py`).
  - '미지원' 단정 조건: ① 근거가 바로 그 기능·사양을 다루고 ② 적용 모델이 **원문에 명시된 목록**(관련 모델 줄·표 행 괄호·모델 그룹·소절 안내)이며 질문 모델이 그 목록에 없을 때만.
  - 적용 모델이 추정값(`document_default`·`unresolved`)이면 목록만으로 지원·미지원을 단정하지 않는다.
  - p3일 때만 `build_prompt`가 명시 목록 근거에 "(원문에 명시된 모델 목록)"을 붙인다. p1·p2 메시지는 예전과 똑같다.
  - 이 기준은 공식 공개 DEV-06 안내("LAN 적용 모델 목록에 없는 모델은 지원하지 않는다는 뜻")와 같다.
- p2는 기록된 실험(`1123_C_gen_gpt-6-luna_p2`)의 재현을 위해 남기되, `configs/generation.yaml`에 "사용 권장 안 함"을 적었다. 기본값은 p1 그대로다.
- 테스트 4개 추가(`tests/test_generate_openai.py`): p3 규칙 문구, 명시 출처에만 표시, p1·p2 메시지 불변, 생성기가 p3 표시를 실제로 보냄

**검증 (실측)**
- 전체 테스트 **110개 통과**(Python 3.12.10, PyMuPDF 1.26.7)
- p1 기본 설정은 깨끗한 캐시 실행(`1123_C_luna_cache_cold_clean`)의 설정과 같다(설정 해시 불변).
- p3의 정확도 실험은 **미실행**이다(사람 채점 필요). 연습용 50문항 비교는 후속 과제다.

### 2026-11-23 — Codex (안중섭 요청) · 잉크젯 ADF 사양의 모델 범위 보강

**작업 내용과 변경 파일**

- 최신 `main`(`02454ea`)에서 `feat/data-adf-model-scope` 브랜치를 만들었다.
- `src/brag/ingest.py`에서 모델 목록이 없는 일반 사양의 ADF 행에 같은 PDF의 ADF 사용 절의 관련 모델을 적용한다. 잉크젯 PDF 458쪽의 ADF 행(`inkjet_ko:p0458:008`)에 PDF 64쪽의 모델 범위를 적용했다. PDF 624쪽 레이저 ADF 행의 명시적 모델 목록은 우선 적용된다.
- `configs/ingest.yaml`의 청커 버전을 0.4로 올렸다. `docs/data_contract.md`에 모델 범위 출처를 기록하는 필드를, `tests/test_ingest.py`에 원문 대조 회귀 테스트를 추가했다.

**검증과 실제 결과**

- 매니페스트 기준 PDF 2종 해시·쪽수가 일치했다. 변경 전 회귀 테스트에서 잉크젯 ADF 행에 DCP-T530DW가 포함된 문제가 재현됐다.
- PyMuPDF 1.26.7로 청크 4,068개를 재생성했다. ID·본문·순서가 모두 일치했다. 버전 필드를 제외하면 잉크젯 ADF 행 1개의 적용 모델과 출처만 바뀌었다.
- Python 3.12 전체 테스트 103개가 통과했다. 확장 개발 질문 50개에서 BM25 상위 5개 후보의 ID와 순서가 전후 일치했고 Hit@5는 86.7%(39/45)였다. 생성기에 전달하는 근거에서 ADF 행의 적용 모델에 DCP-T530DW가 빠졌음을 확인했다.

**미해결 문제와 다음 할 일**

- 공식 모델을 통한 답변 생성, 공식 색인 준비 및 배포 검증은 미실행이다. PR 검토와 병합 후 새 청크를 읽는 환경에서 ADF 지원 여부를 재측정한다.

**PR 등록**

- `git pull --ff-only origin main`으로 로컬 `main`이 `02454ea`와 일치함을 확인했다. 작업 브랜치에서 전체 테스트 103개를 다시 통과한 뒤 [PR #13](https://github.com/KANT-2/rag-agent-team10000/pull/13)을 등록했다. GitHub에서 병합 충돌이 없음을 확인했다.

### 2026-11-23 — Codex (안중섭 요청) · PR #13 최신 main 통합 및 리뷰 반영

- 양성용 리뷰에 따라 `main`을 `f0626d3`(PR #9·#10·#14 포함)까지 갱신해 작업 브랜치에 병합하고 `AI_WORKLOG.md` 충돌을 양쪽 기록을 보존해 해결했다.
- `src/brag/generate.py`에서 `adf_usage_section`을 `p3`의 원문 명시 목록 출처로 처리한다. `tests/test_generate_openai.py`에서 `p3`만 표시하는지 검증하며, 수정 전 `p3`에서 실패하고 수정 후 통과했다.
- PDF 2종의 해시·쪽수를 확인한 뒤 PyMuPDF 1.26.7로 청크 4,068개를 재생성했다. 기존 ID·본문·순서가 모두 일치하고 버전을 제외한 데이터 변경은 잉크젯 ADF 행 1개의 적용 모델과 출처뿐이다. 생성 프롬프트에서 DCP-T530DW 제외, DCP-T730DW 포함 및 `p3`의 원문 명시 표시를 확인했다.
- Python 3.12 통합 테스트 **112개 통과**. 확장 질문 50개의 BM25 상위 5개 근거와 순서가 기존과 같고 Hit@5는 86.7%(39/45)였다. 별도로 평가 실행기 테스트 6개를 통과했다.
- 다음은 PR #13 재리뷰·병합과 공식 API에서 지원·미지원 답변을 확인하는 일이다. 공식 모델 실호출과 Portal 검증은 미실행이다.

### 2026-11-23 — 양성용 + ChatGPT · 공식 RAG DEV 10·extended 50 로컬 검증 기준선

**작업 기록 (실측, 로컬 작업 결과 보고)**
- Brother PDF 2종 매니페스트 해시·크기·쪽수 확인, 청크 4,068개·임베딩 벡터 (4068, 1536), 청크 해시 기반 캐시 일치 확인.
- 공식 API v2의 한국어 답변·페이지·토큰·PR #14 공식 청크 ID 반환 확인. 기존 서버와 구분해 로컬 18001번 포트로 최신 동작 시험.
- 로컬 `brag.official_pipeline:answer` 경로로 DEV 10문항과 extended 50문항 평가. 설정 해시 `82dbefdac119`.
- **DEV 10:** Hit@5 8/8 (100%), P95 3286.8ms, answered 8/no_evidence 2, 오류·시간 초과·재시도 없음.
- **extended 50:** Hit@5 41/45 (91.1%), P95 3497.7ms, answered 42/no_evidence 8, 오류·시간 초과·재시도 없음.
- Answer/Evidence Accuracy는 **사람 채점 미실시(채점 대기)**. 부당 거절 의심 3문항과 검색·근거 선택 문제를 분류했다.
- 상세 원문·로컬 로그는 Git 제외. 수치·원인 가설·한계는 [공식 품질 기준선 보고서](reports/1123_official_quality_baseline.md)에 정리했다.

**버전·미해결 문제**
- 본 측정의 로컬 청크 버전은 **0.3**이며 PR #13 병합 후 `main`의 청커 0.4로 재평가한 결과는 **아님**. 최신 청크와 공식 임베딩 캐시 재생성 여부 및 비용 확인이 필요하다.
- `ext-spec-005/007/009` 검색 누락, `ext-model_diff-005` 5위 근거의 4개 컨텍스트 제한, `ext-howto-009` 모델별 조작법 선택 문제를 우선 확인한다.
- 검색 알고리즘 개선 및 성능 향상은 **미구현·미측정**. 다른 팀원 변경과 충돌하지 않도록 별도 PR과 전후 비교가 필요하다.

### 2026-11-23 — 양성용 + ChatGPT · 로컬 공식 평가 실행 시 .env 자동 로드 누락 수정

**확인된 재현 사례**
- 로컬 `python scripts/run_eval.py --questions ... --pipeline brag.official_pipeline:answer` 실행에서 공식 임베딩 워밍업 중 `openai.OpenAIError: Missing credentials`가 발생했다.
- 같은 `.env`를 `python-dotenv`로 먼저 읽으면 1문항과 10/50문항 평가가 실행됐다. 공식 API 서버는 기존부터 `.env`를 자동 로드한다.

**변경 파일**
- `scripts/run_eval.py`: 평가 전 `load_dotenv(ROOT / ".env", override=False)` 실행. 기존 환경변수 우선, 키 값 출력·기록 금지.
- `tests/test_run_eval_env.py`: 네트워크 없이 `.env` 로드 선행 및 `override=False` 확인용 회귀 테스트 추가.

**검증**
- 로컬 기존 오류 재현 및 수동 우회 성공: 사용자 PC에서 **실측**.
- 수정 이후 전체/단위 테스트: **미실행**(GitHub 연결에서 파일만 수정, 로컬 런타임 없음).
- GitHub Actions: 저장소 `.github/workflows` 경로 부재로 자동 테스트 실행을 확인할 수 없음.
- 검색 알고리즘, 공식 API, 청크, 임베딩 및 성능 수치: **변경 없음**.

**다음 작업**
- PR 리뷰 전 `python -m unittest discover -s tests -v`를 실제 로컬 또는 CI에서 실행해 결과 기록.
- 공식 평가 1문항을 직접 `run_eval.py`로 실행하여 인증 오류 재발 여부 확인(추가 API 비용 발생 가능).

### 2026-11-23 (밤) — 장충만 + Claude · 공식 경로 평가 재실행 (PR #15 교차 검증)

**작업 내용과 변경 파일**
- 양성용 PR #15(공식 파이프라인 DEV 10·extended 50 기준선, 청커 0.3)를 다른 팀원 PC와 최신 데이터(청커 0.4, `main` `0f0d0f7`)로 다시 실행했다.
- `scripts/build_official_index.py`로 공식 임베딩을 새로 만든 뒤(4068×1536, 42초), `run_eval.py`·`score_run.py`로 평가했다.
- 변경 파일: `reports/1123_official_rerun_chungman.md`(비교·해석), 실행 보고서 `reports/1123_official_{dev,extended}_c04_chungman.md`·`.metrics.json`(원문 없음), 이 기록

**검증 (실측)**
- DEV 10: Hit@5 **8/8**, answered 8 / no_evidence 2, P95 3,244.5 ms → PR #15와 같음
- extended 50(깨끗한 커밋): Hit@5 **41/45**, answered 41 / no_evidence 9, P95 4,472.4 ms
  - 이전 실행(커밋 전 보고서 파일이 있었음)은 42 / 8, P95 3,663.1 ms
- 놓친 문항 4개(`ext-spec-001/005/007/009`)는 PR #15와 같았다. 검색은 완전히 재현됐다.
- 생성은 실행마다 조금 달랐다. `ext-model_diff-005`는 정답 근거가 5위라 `context_k: 4`로 잘리고, 그래서 답이 바뀐다.
- 오류·시간 초과·재시도 0. 단위 테스트는 같은 `main`에서 112개 통과(앞 기록과 같음).

**미해결 문제**
- 공식 경로 설정 해시에 청크 버전이 빠져 있다(0.3과 0.4가 같은 해시).
- `run_eval.py`로 공식 경로를 돌리면 `.env`를 읽지 않았다. 키를 환경 변수로 넣고 실행해서 우회했다. → **PR #16(양성용)으로 해결됨**(`af22f06` 병합).
- 두 가지 모두 PR #15 리뷰 코멘트에 적었다. 설정 해시의 청크 버전 문제는 아직 남아 있다.

**다음 할 일**
- (양성용) `context_k`/`final_k` 차이와 사양 질문 판정 단어를 실험으로 비교한다. 과적합에 주의한다.
- (장충만) 채점표 사람 확인

### 2026-11-23 — Codex (안중섭 요청) · 최신 main 전체 코드·보안 점검

- PR #15·#16 병합을 받아 로컬 `main`을 `af22f06`으로 최신화했다. [점검 보고서](reports/1123_code_security_review.md)와 이 기록을 작성했다.
- Python 3.12에서 전체 테스트 113개 통과. 기존 PDF 2종 해시·쪽수 일치, v0.4 청크 4,068개의 고유 ID 확인. 로컬 BM25 검색의 Hit@5는 공개 DEV 4/8, 확장셋 39/45였다.
- 모의 SDK로 토큰 사용량 누락이 0 실측으로 통과하는 문제와 빈 답변·인용이 정상 응답으로 표시되는 문제를 확인했다. 모델 인식과 빈 적용 모델 301개를 검사해 레이저 79쪽 청크 1개의 제외 사유 누락을 확인했다.
- Git 추적 파일 99개의 대표 키 패턴·제한 경로 검사에서 일치 0건. PyPI 릴리스와 로컬 패키지·버전 조합 92개를 대조해 CPU/GPU 실험 환경에서 영향 버전인 패키지 5종을 확인했다.
- 다음 작업은 공식 사용량·시간 제한과 외부 호출 보호 보완, 데이터 제외 사유 수정, 복수 문서 라우팅·문서별 청킹 검증이다. 이 PC의 최신 청크에 해당하는 공식 색인은 없었다. 공식 모델 신규 호출과 배포 서버·Portal 검증은 미실행이다.

### 2026-11-23 (밤) — 장충만 + Claude · 코드·보안 점검 3번(생성) 처리: 빈 답·잘못된 인용, 근거 4개 vs 5개

**작업 내용과 변경 파일** (점검 보고서 `reports/1123_code_security_review.md`의 장충만 담당 항목)
- `src/brag/generate.py` `parse_output`: 상태와 인용이 서로 맞도록 정리하고, 이유를 `issues`에 남긴다.
  - 빈 답 → no_evidence + 기본 문구
  - 범위 밖 근거 번호 → 버리고 기록
  - 인용 0개인 "확인할 수 없다" 류 answered → no_evidence
  - 그 밖의 인용 없는 답 → 표시만(`uncited_answer`)
- `src/brag/official_pipeline.py`·`src/brag/answer.py`: meta에 `answer_issues` 기록. 공식 경로는 `context_k`도 기록한다.
- `app/team_agent_api.py`: 빈 답은 `abstained=true`로 보낸다.
- `src/brag/official_pipeline.py`: 실험용 `BRAG_OFFICIAL_CONTEXT_K` 환경 변수(1~final_k). 기본값 4는 그대로다.
- 테스트 8개 추가(`tests/test_generate_openai.py`, `tests/test_team_agent_api.py`), 기존 `tests/test_generate.py` 기대값 1곳을 새 `issues` 필드에 맞게 고쳤다.
- 보고서: `reports/1123_gen_answer_validation_context_k.md`

**검증 (실측)**
- 전체 테스트 **121개 통과**(Python 3.12.10, PyMuPDF 1.26.7, 청커 0.4)
- FTP·ADF 6문항 × 3회, 근거 4개 vs 5개(공식 경로, 깨끗한 커밋)
  - 답변 점수(Claude 판정): k=4 **10/18**, k=5 **15/18**
  - FTP `ext-model_diff-005`(정답 근거 5위): k=4 0/3 → k=5 3/3
  - `ext-spec-009`는 검색 누락이라 둘 다 0/3
  - 지연 평균 2,657 → 2,814 ms, 토큰 평균 1,377 → 1,530

**미해결 문제**
- 6문항 소표본이라 기본값은 바꾸지 않았다. `context_k`는 공식 설정이라 양성용과 합의가 필요하다.
- `ext-spec-009`(p458 ADF 매수)는 검색 상위 5개 밖에 있다(검색 과제).

**다음 할 일**
- (양성용·장충만) DEV 10 + extended 50 전체로 k=4/5를 비교해 `context_k`를 정한다.
- (장충만) 채점표 사람 확인

### 2026-11-24 — Claude (요청: 장충만) — PR #19 리뷰(양성용, 변경 요청) 반영

**작업 내용**
- `src/brag/generate.py::parse_output`
  - 근거 번호는 항목마다 먼저 검사한다(유효 = bool 이 아닌 int, 1..근거 수). 유효한 정수만 중복 제거한다. 그래서 `[1, {}]`, `[1, []]`도 TypeError가 나지 않는다.
  - `[1, True]`, `[1, 1.0]`, 리스트가 아닌 값(예: `"1"`)은 `invalid_evidence_dropped`로 기록한다. 정책: `used_evidence`가 없거나 null이면 빈 목록이고 기록하지 않는다. 유효한 번호의 중복은 정리만 하고 기록하지 않는다.
  - 빈 답을 기본 거부 문구로 바꿀 때 기존 인용을 지운다(`used_evidence=[]`). 명시적 `no_evidence`의 부정 근거 인용은 그대로 둔다.
  - 부분 거부 구분: 인용 없는 `answered`는 **모든 문장·절**이 '확인할 수 없다' 류일 때만 `no_evidence`로 바꾼다(`is_full_refusal`). "양면 인쇄는 지원하지만 속도는 확인할 수 없습니다" 같은 부분 답변은 `answered` + `uncited_answer`로 둔다. 절은 '…지만/…으나/…는데'와 쉼표로 나눈다. 애매하면 바꾸지 않는 쪽이다.
- `app/team_agent_api.py`: 빈 답 방어 경로도 같은 정책이다. 기본 거부 문구 + `abstained=true` + `evidence=[]`.
- 테스트 7개 추가·1개 보강: 중첩 객체/배열, bool/float 혼합, 비리스트·누락·null, 빈 답+인용(생성·API), 부분 거부+인용 없음, 여러 문장 전체 거부

**검증 (실측)**
- 전체 테스트 **128개 통과**(Python 3.12.10, 기준 main `53a04c8`)
- API 호출 실험: 미실행(이번 변경은 예외 입력 처리라 단위 테스트로 확인)

**미해결 문제**
- `BRAG_OFFICIAL_CONTEXT_K`(이 PR)와 `BRAG_OFFICIAL_RETRIEVAL`(PR #20)이 겹친다. 양성용 제안대로 #19 병합 후 #20을 맞출 때 `BRAG_OFFICIAL_RETRIEVAL` 하나로 일원화하고, `answer_issues`·실제 `context_k` meta는 유지한다.
- "목록에 없어, 확인할 수 없습니다"처럼 쉼표가 있는 거부는 이제 `uncited_answer`(answered)로 남는다. 보수적인 선택이다.

**다음 할 일**
- (양성용) PR #19 재리뷰 → 병합
- (안중섭·장충만) PR #20을 최신 main에 맞춰 충돌 정리
- (장충만) `1123_official_extended_c04_chungman` 50문항 채점 초안과 실패 유형 공유

### 2026-11-23 (밤) — Claude (안중섭 요청) · 공식 경로 검색·근거 개선 (브랜치 `perf/1123-official-retrieval-context`)

**작업 내용과 변경 파일** (자세한 표: [오프라인 실측 보고서](reports/1123_official_retrieval_context_offline.md))
- `src/brag/context_builder.py`(새 파일): 같은 쪽 청크는 쪽마다 하나만 상위에 두는 쪽 분산, 같은 쪽의 행·안내문·각주를 묶는 쪽 단위 근거(줄별 `[적용 모델: …]` 표시, 앞쪽 표 범위 안내 포함).
- `src/brag/official_pipeline.py`: 쪽 분산·쪽 단위 근거 연결, 사양 행 제목 신호를 절차 질문이 아니면 켬(절차 질문 게이트), 질문 쪽 토큰 정규화, 두 질의 임베딩 한 번에 호출, 대상 모델 없이 미등록·범위 밖 모델명만 있으면 검색 없이 거부, 실험용 `BRAG_OFFICIAL_RETRIEVAL`(JSON, 없는 키는 오류, 쓰면 경고 로그).
- `configs/official.yaml`: `context_k` 4→5, `max_chunks_per_page: 1`, `context_mode: page` 외 근거 설정, `spec_label_default_weight: 2.0`, `spec_label_procedure_weight: 0.0`, `spec_procedure_patterns`, `spec_rows_only: true`, `spec_section_markers`에 `부록 비품` 추가, `bm25_query_normalize: true`.
- `src/brag/textproc.py`(`query_tokens`), `src/brag/retrieval.py`(BM25 `query_tokenizer`, `VectorRetriever.search_many`), `src/brag/models.py`(접미사 정확 대조, 다른 시리즈·시리즈 문자 없는 표기 unknown, 붙은 조사·구분 기호 정리 — 코드 점검 "중간 · 모델 인식"), `src/brag/openai_models.py`(공식 프롬프트 6번 규칙: 줄별 적용 모델 표시 설명).
- `scripts/check_retrieval_offline.py`(새 파일): 키 없이 공식 경로의 검색·근거만 1초 안에 점검(벡터 끔, 생성 가짜). `--formal`은 질문 끝을 공개 DEV 말투로 바꿔 점검.
- 테스트: `tests/test_context_builder.py`, `tests/test_lexical_bm25.py`(새 파일), `tests/test_models.py`, `tests/test_official_pipeline.py`. 문서: `docs/team_agent_api_v2.md`, `src/brag/README.md`, 보고서 `reports/1123_official_retrieval_context_offline.md`.
- 건드리지 않은 파일: `src/brag/ingest.py`, `configs/ingest.yaml`, `docs/data_contract.md`, `src/brag/generate.py`(PR #19와 겹치지 않게), `app/team_agent_api.py`.

**검증**
- 실측(이 PC, 키 없음, 청커 0.4 청크 4,068개): 전체 테스트 **138개 통과**. `scripts/check_retrieval_offline.py` 기준 정답형 89문항 Hit@1 59→75, Hit@5 73→88, 생성에 넘긴 근거에 정답 쪽 70→88, 정답 용어 44→66, 공개 DEV 말투로 바꾼 질문 Hit@5 71→88. 기능 하나씩 끈 비교와 시험했지만 넣지 않은 것(다른 모델 전용 조각 감점, 사양 가중치 3.0, rrf_k 등)은 보고서에 있다.
- 실측: 같은 코드에서 main과 같은 검색 설정(`BRAG_OFFICIAL_RETRIEVAL`, 보고서의 A/B 값)으로 main의 Hit@1·Hit@5·놓친 문항을 그대로 재현했다.
- **미실행**: OpenAI 벡터를 포함한 공식 하이브리드, `gpt-6-luna` 답변·근거 정확도, 근거 없음 거부율, P95. 이 PC에 키가 없다.

**미해결 문제**
- 프롬프트 글자 수가 평균 약 2.3배(2,444→5,731자). 입력 토큰과 지연 증가를 실측해야 한다.
- 근거 없음 질문의 근거에도 사양 표가 더 붙는다(사양 절 근거 평균 1.18→1.73개). 거부율 확인 필요.
- PR #19(장충만)와 `src/brag/official_pipeline.py`(import, `answer()`의 meta)·`AI_WORKLOG.md`에서 충돌한다. 먼저 병합되는 쪽에 맞춰 다른 쪽을 갱신한다.
- heldout 36문항은 이번 점검 중 여러 번 들여다봐서 완전한 보류 세트가 아니다.

**다음 할 일 — GPT(Codex) 인수인계 (안중섭 PC에서 이어서 마무리·푸시)**
1. 받기: `git fetch origin` → `git switch perf/1123-official-retrieval-context` (PR #20). `git status`가 깨끗한지 먼저 본다.
2. 키 없이 확인(1분 안): `python -m unittest discover -s tests` → 138개 통과, `python scripts/check_retrieval_offline.py` → 전체 줄이 Hit@1 75 / Hit@5 88 / 근거에 정답 쪽 88이면 이 기록과 같다. 다르면 청크가 다른 것이다(`data/processed/chunks.jsonl` SHA-256 앞 16자 `e67a610a5490b778`, 청커 0.4).
3. 키로 실측(`.env`의 `OPENAI_API_KEY`, 약 120회 호출): 보고서 "재는 방법"의 명령대로 DEV 10·extended 50을 이 브랜치 설정과 main 같은 설정(A/B)으로 돌리고, `score_run.py`를 두 실행 모두에 돌린 뒤 `compare_runs.py`로 비교한다. 답변 점수, 근거 없음 거부율·부당 거부, 입력 토큰, P95를 `reports/`에 원문 없이 남긴다.
4. 결과가 나쁘면 `BRAG_OFFICIAL_RETRIEVAL`로 기능을 하나씩 꺼서(보고서 "하나씩 끈 비교"의 값) 원인을 찾고, 코드가 아니라 `configs/official.yaml` 값만 조정한다. 문항별 보정은 하지 않는다.
5. PR #19가 먼저 병합되면 `git merge origin/main`으로 받는다(이미 올린 커밋은 rebase·force-push 하지 않는다). 충돌은 두 파일뿐이다(2026-11-23 미리 합쳐 보고 확인, 아래대로 합치면 테스트 146개 통과·오프라인 수치 그대로).
   - `src/brag/official_pipeline.py` import: 이 PR 쪽(`json`·`logging`·`os`·`re`)을 남긴다. `os`는 한 번만.
   - 그 아래 환경 변수: 이 PR의 `BRAG_OFFICIAL_RETRIEVAL` 블록 다음에 #19의 `BRAG_OFFICIAL_CONTEXT_K` 블록을 둔다(둘 다 남김). `answer()`의 meta(`answer_issues`, `context_k`)는 자동으로 합쳐진다.
   - `AI_WORKLOG.md`: 두 기록을 시간 순서로 모두 남긴다(#19 기록 → 이 기록).
   - 합친 뒤 2번 확인을 다시 하고 푸시한다.
6. 운영 서버에서는 `BRAG_OFFICIAL_RETRIEVAL`을 비운다. 서버 로그에 "BRAG_OFFICIAL_RETRIEVAL 로 검색 설정을 덮어썼습니다" 경고가 보이면 덮어쓴 상태다.
7. 병합은 리뷰(양성용·장충만) 승인 뒤에 한다. Portal 등록·Preflight·공식 제출은 팀의 명시 승인 없이는 하지 않는다.
8. 별도 제안(이 PR에 넣지 않음): 브랜치 `proposal/1123-robustness-citation`(이 브랜치 위에 쌓은 커밋들) — 공식 API 시간 제한·네트워크·5xx 1회 재시도·임베딩 실패 시 BM25로 계속, 응답 정리(거부엔 근거 없음, 인용 없는 답엔 뒷받침 근거, 스냅샷 모델명 허용), 공식 프롬프트 보완. 가짜 API·모의 실측만 있다. 설명은 그 브랜치의 `reports/1123_robustness_citation_proposal.md`와 작업 기록. 이 PR(#20)을 먼저 끝내고, 담당자(양성용·장충만) 검토로 받을지 정한다.

### 2026-11-23 (밤) — Codex (안중섭 요청) · PR #20 인수인계 재검증

- 원격 `perf/1123-official-retrieval-context`의 `1c0cf8f`를 별도 작업 트리에서 받았다. [재검증 결과](reports/1123_official_retrieval_context_offline.md)와 작업 기록을 남겼다.
- Python 3.12에서 테스트 138개 통과. 청커 0.4 청크 4,068개를 사용했다. CRLF를 LF로 맞춘 청크 해시가 인수인계와 일치했다.
- 이전 검색 설정 대비 전체 89문항의 Hit@1 59→75, Hit@5 73→88, 생성에 전달된 정답 쪽 70→88을 재현했다. 질문 말투 변환 상태에서 Hit@5는 88/89였다. 비교 실행의 설정 덮어쓰기는 실행한 PowerShell 프로세스에만 적용했다.
- 이 PC에 공식 모델 키가 없어 하이브리드 A/B 평가, 답변·근거 채점, 토큰·P95 측정은 미실행이다. 키가 설정된 팀원 환경에서 DEV 10·extended 50을 양쪽 설정으로 평가한 뒤 수치를 비교한다.
- 확인 시점에 PR #19는 열려 있어 통합 단계는 대기 중이다. PR #20은 양성용·장충만 리뷰 대기 상태다. 운영 서버 설정은 별도 확인이 필요하며, 별도 제안 브랜치는 담당자가 검토한다.

### 2026-11-24 — Codex (안중섭 요청) · 전체 로컬 통합 및 리더보드 기준 벤치마크

- 로컬 `main`을 `53a04c8`에 맞췄다. `test/1124-local-integration`에 PR #19의 생성 검증, #20의 검색 개선, 중섭님 데이터 변경을 통합했다. 인수인계대로 공식 검색 설정과 두 PR 작업 기록을 모두 보존했다.
- 원본 PDF 2종 해시·바이트 수·쪽수가 매니페스트와 일치했다. v0.5 청크 4,068개를 재생성해 이전 파일과 전수 비교했다. ID·본문·순서가 일치했고 버전 필드 이외에는 레이저 79쪽 청크 한 건의 `excluded_reason`만 추가됐다. 빈 모델 목록 301건에 모두 제외 사유가 있다. 합성 PDF로 청크 0개 오류도 확인했다.
- `src/brag/official_pipeline.py`에서 같은 모델의 번호 매긴 단계에 질문의 메뉴명이 있는 경우 설정 방법 검색에 가산했다. 인접 증상 표와 다른 기종의 방법은 일반 순위에 남는다. 회귀 테스트에서 수정 전 실패, 수정 후 통과를 확인했다.
- 전체 테스트 149개 통과. 오프라인 Hit@5와 생성에게 전달한 정답 페이지는 모두 88/89→89/89였다. 문장 말투 변환 후에도 Hit@5 89/89였다. 가산을 끄면 누락이 다시 나타났다. [오프라인 비교표](reports/1123_official_retrieval_context_offline.md)
- 비교 도구에 Answer 70%, Evidence 30% 기준 Composite와 Abstention을 표시한다. 데모로 실행기→채점기→비교 도구를 확인했다. 제안 브랜치는 별도 작업 트리에서 테스트 185개 통과, Hit@5 88/89를 확인했다.
- 이 PC에 공식 API 키가 없어 실제 하이브리드·생성·채점과 Portal 검증은 미실행이다. 키가 확보되면 같은 청크와 공개 문항으로 A/B 비교하고 생성 정확도, 거부, 응답 시간, 사용량을 기록한다.

### 2026-11-24 — Codex (안중섭 요청) · 공식 응답 정확도·시간 예산 보완

- 부분 답변과 확인된 미지원 답변을 보존하고, 잘못된 근거 번호·거부 인용·중복 페이지를 처리했다. 공식 프롬프트는 모델 범위 출처와 필수 답변 조건을 포함하면서 이전보다 압축했다. SDK 사용량이 빠진 응답은 0토큰 성공으로 기록하지 않는다.
- 공식 API와 평가기에 질문별 공통 마감을 전달한다. 질문 임베딩의 대기 상한은 12초이며 일시적 장애 때 BM25 근거가 있으면 그 경로로 이어 간다. 생성에는 남은 시간을 넘긴다. 로컬 평가 비교표에 근거 없음 문항 오응답률을 추가했다.
- 수정 전 부분 답변 오판정, 근거 번호 형식 오류, 사용량 누락 재현. 수정 후 테스트 158개 통과. 새 프롬프트에서 오프라인 Hit@5·생성에 전달된 정답 쪽은 각각 89/89를 유지했다. 평균 프롬프트는 5,730→5,210자였다.
- 1/500 축척 모의 임베딩 타임아웃의 API 응답을 각 12회 비교했다. 상한 45초 설정에서 P95 98.0 ms, 12초 설정에서 28.6 ms였다. [실측 조건과 한계](reports/1123_official_retrieval_context_offline.md)
- 공식 모델 실호출과 운영 점수 검증은 미실행이다. 프로젝트 API 키를 설정한 평가 환경에서 공개 DEV·확장 질문의 답과 근거를 채점하고 실제 P95·토큰을 확인한다.


### 2026-11-24 — Codex (안중섭 요청) · 공식 HTTP 정확도·지연시간 반복 검증

- [1시간 벤치마크 보고서](reports/1124_official_http_benchmark.md)에 고정 문항, 점수표, 실패 재현, 조치별 확인 결과와 실측 조건을 기록했다.
- 기존 100문항에서 main 대비 최고 Answer 78.0→98.5%, Evidence 89.16→100%, Hit@5 77/89→89/89를 기록했다. 해당 버전은 `183b057`이다. 30문항 교차 실행의 P95는 5,471.3→3,410.7ms였다.
- 신규 24문항은 `470d840`과 `dfbca07`의 재시험에서 모두 만점이었다. 기존 100문항 전체 만점은 미확인 상태다. 원래 근거 없음으로 분류된 문항 1개는 잉크젯 PDF 375쪽에서 정답이 확인됐다.
- 모델·지역별 표 행, 오류 뒤에 이어지는 절차, 복합 질문별 근거, 제외된 기능과 대체 방법에 대한 인용, 직접 일치하는 사양값과 실제 기기 정보의 거부 처리를 보강했다. 최종 `078de2b`에서 단위 테스트 172개 통과, 인쇄 방식 정답과 PDF 622쪽 인용을 HTTP로 확인했다.
- 추가 Quick Setup Guide 2종의 9쪽을 확인했다. 기존 사용설명서 파서에서 새 가이드의 절 추출 수는 0개였다. 이번 로컬 평가는 기존 매뉴얼 2종과 동일한 색인으로 실행했다.

### 2026-11-24 — Codex (안중섭 요청) · 입력 토큰 절감과 별도 32문항 평가

- 사양의 모델·조건·값이 원문에서 확인되는 경우에만 짧은 답변 틀을 사용한다. 기본 검색은 같은 소절의 문단, 모델 적용 범위와 필수 각주를 우선한다. `manual_facts.py`, `context_builder.py`, `official_pipeline.py`, `openai_models.py`, `configs/official.yaml`과 관련 회귀 테스트를 변경했다.
- 신규 [32문항](eval/additional_questions_1124.jsonl)을 최초 실행 전에 고정했다. 로컬 `/agent/invoke`의 `gpt-6-luna` 실측 Answer는 92.19% → 98.44% → 100%였다. 최종 Evidence 24/24, Hit@5 24/24, Abstention 32/32, False Answer 0/8, P95 3,866.4 ms, 입력 73,077개와 출력 2,067개다. 오류·타임아웃·재시도 0건이며 단위 테스트 185개가 통과했다.
- 직전 리비전 `9dc3d94`에서 기존 100문항의 입력은 278,144개에서 240,177개로 13.65% 줄었다. 기존 기준표 Answer는 98.5%였고, 잉크젯 PDF 375쪽의 정답 확인을 별도 반영한 값은 99.5%였다. 두꺼운 용지의 배지 경로 조건이 일부 응답에서 빠지는 문제는 남아 있다.
- [비교 보고서](reports/1124_template_token_benchmark.md)에 최초 점수, 재시험, 채점 분모와 실행 리비전을 기록했다. 팀원이 교차 채점할 때는 누락된 배지용지함 조건과 정답표의 근거 없음 표시부터 확인하면 된다. 공식 Portal 평가와 순위는 미실행이다.

### 2026-11-24 — Codex (양성용 요청) · 고난도 20문항 및 최신 main 통합·PR 리뷰 보완

**작업 내용과 변경 파일**

- 기존 100문항과 별도로 `eval/high_difficulty_questions_1124.jsonl`과 `.checks.json`을 만들고 `eval/README.md`에 등록했다. 다중 페이지·모델, 조건부 사양, 잘못된 전제, 복합 절차, 부분 근거·거부 각 4문항이며 기존 공식 PDF 2종만 사용했다. 신규 PDF 2종은 공식 ID·통합 상태가 확인되지 않아 제외했다.
- `reports/1124_official_high_difficulty20.md`와 `.metrics.json`에 공식 1회 실행 결과와 실패 유형을 기록했다.
- 원격 `main`의 PR #19·#20 통합 커밋 `e76a8e8`을 현재 브랜치에 병합하고 충돌을 해소했다. PR #20 리뷰의 모델명 단위 오탐, 페이지 묶음의 원본 evidence, 명시/기본/미확인 모델 범위, 검색 설정값과 Windows subprocess 인코딩을 보완했다.
- `src/brag/openai_models.py`에서 병합 중 분리되어 있던 요청 범위 시간 예산과 `Trace` 시간 예산을 함께 적용했다. `configs/official.yaml`, `docs/team_agent_api_v2.md`, 관련 테스트를 실제 동작에 맞췄다.
- 기존 미추적 보고서와 PDF·청크·색인은 수정하지 않았다. 운영 서버와 터널을 재시작하지 않았다.

**검증과 실제 결과**

- 고난도 질문 원본 대조: **20/20 통과**. 기존 100문항과 정규화 동일 문항 0건, 최고 유사도 0.500.
- 고난도 20문항 공식 `brag.official_pipeline:answer` **1회**: Answer 77.5%, Evidence 88.9%, Hit@5 19/20(95.0%), P95 5,324.6ms, 오류·타임아웃·재시도 0. 입력 91,691·출력 2,897·합계 94,588토큰, 실측 비용 $0.010618.
- 최신 통합 후 집중 테스트 56개 통과. 전체 단위 테스트는 첫 실행에서 요청 시간 제한 3개 실패를 확인해 병합 불일치를 수정했고, PR #22 통합 후 **228개 전부 통과**했다.
- `scripts/check_retrieval_offline.py`: 정답형 89문항 Hit@1 78/89, Hit@5 **89/89**, 생성 근거에 정답 쪽 **89/89**, 정답 용어 67/89. 외부 API 호출 없음.
- 팀원의 별도 32문항 최종 실측(Composite/Answer/Evidence/Abstention 100%, False Answer 0/8, P95 3,866.4ms, 입력 73,077·출력 2,067)은 원격 통합 기록과 보고서에서 확인했다. 현재 보완 뒤 공식 모델 재실행은 비용 절감을 위해 **미실행**이다.

**미해결 문제와 다음 할 일**

- PR #20은 변경 요청 리뷰가 남아 있는데도 병합되었다. 현재 로컬 브랜치에는 해당 필수 지적 보완이 있으나 아직 원격에 push하지 않았다.
- PR #21은 PR #22까지 반영해 충돌을 해결하고 병합했다. 문서 내용은 PR #20 이전 실행(`context_k: 4`)의 사람 확인 채점 기록으로 명시되어 있다.
- 현재 보완이 32문항 최종 실측을 유지하는지는 공식 모델 재실행 전까지 미확인이다. 제출 직전 승인된 한 번의 최소 재시험으로 확인한다.
- 현재 작업 브랜치 push·통합 PR 생성, Portal Preflight·공식 제출은 이 시점에 미실행이다.

### 2026-11-24 — 장충만 (Claude 정리) · extended 50 채점 사람 확인

- PR #20 이전 실행(`context_k: 4`, 청커 0.4)의 채점 초안을 장충만이 확인했고 점수 변경 없이 승인했다.
- 확정 지표는 Answer Accuracy 81.0%, Evidence Accuracy 95.1%, 부당 거부 4, 근거 없이 답변 0이다. 상세 실패 유형은 `reports/1124_official_extended_grading_chungman.md`에 기록했다.
- PR #22까지 반영해 작업 기록 충돌을 양쪽 모두 보존한 뒤 PR #21을 병합했다. 현재 PR #20 반영 결과와 직접 비교하려면 같은 50문항을 동일 기준으로 다시 실행·채점해야 한다.

### 2026-11-24 — Codex (안중섭 요청) · 실제 IP값 질문 분류와 메뉴 경로 보완

- PR #20 병합 후 재시험에서 현재 IP 주소값만 묻는 질문은 근거 없음으로 처리하도록 보완했다. 초기값·조회 방법·복합 질문의 검색 경로는 유지한다.
- 팩스 전송 답변에서 첫 메뉴가 빠진 사례를 반영해, 원문의 첫 메뉴·버튼부터 마지막 메뉴·실행 버튼까지 포함하도록 생성 지침을 보완했다.
- 코드 `099bd84`에서 단위 테스트 195개 통과. 고정 32문항을 실제 로컬 `gpt-6-luna` HTTP 경로로 실행해 Answer·Evidence·Hit@5·Abstention 100%, False Answer 0/8, P95 3,024.7ms, 입력 71,185개·출력 2,145개를 기록했다. 오류·타임아웃·재시도는 0건이다.
- 이 결과는 고정 로컬 32문항 재시험이며 새로운 평가의 첫 점수와 운영 Portal 결과는 별도 검증이 필요하다.

### 2026-11-24 — Codex (양성용 요청) · PR #21 병합 및 공식 평가 보완 PR 생성

- PR #21 전용 작업 공간에서 최신 `main`(PR #22 포함)을 병합하고 `AI_WORKLOG.md`의 양쪽 기록을 모두 보존해 충돌을 해결했다. 원격 브랜치를 갱신한 뒤 PR #21을 merge commit `8b970e1`로 병합했다.
- 현재 작업 브랜치에도 PR #21·#22를 모두 반영했다. 로컬 `main`과 `origin/main`은 `8b970e1`로 일치한다.
- `feat/1124-official-api-eval`을 원격에 push하고 PR #23 `fix: 공식 평가 근거 출처와 고난도 검증 보완`을 만들었다. 확인 시점에 CLEAN/MERGEABLE 상태다.
- 코드 통합 후 전체 단위 테스트 **228개 통과**. PR #21 이후 변경은 문서 기록뿐이라 테스트를 반복하지 않았다.
- 기존 미추적 보고서, 운영 서버 8001, Cloudflare 터널은 건드리지 않았다. Portal Preflight와 공식 제출은 미실행이다.

### 2026-11-24 — ChatGPT (양성용 요청) · PR #23 P1/P2 리뷰 보완

**작업 내용과 변경 파일**

- 작업 브랜치: `feat/1124-official-api-eval`
- 작업 시작 기준: main `8b970e1`, PR HEAD `a37f050`.
- PR #23의 미해결 P1/P2 리뷰 2건을 확인하고 수정했다.
- `docs/data_contract.md`: 데이터 규약 v0.6으로 갱신하고 `final_context_ids`, `context_chunk_ids`, `citation_chunk_ids`의 자료형, 의미, 저장 위치 및 원본 페이지 추적 관계를 문서화했다.
- `src/brag/official_pipeline.py`: 선택된 모든 근거의 앵커 청크를 먼저 수집하고 이후 보조 청크를 추가하도록 수정했다. 기존 공식 API의 문서별 페이지 중복 제거와 최대 5개 페이지 제한을 유지한다.
- `tests/test_team_agent_api.py`: 인용 우선순위 회귀 테스트 5개를 추가했다.

**검증과 실제 결과**

- 공식 API 집중 테스트: 15/15 통과 (0.29초).
- 전체 테스트: 233/233 통과, 서브 테스트 46개 통과 (3.60초).
- 주요 근거 5개 보존, 남은 인용 자리 활용, 동일 페이지 중복 제거, 서로 다른 PDF의 동일 페이지 구분, 앞 페이지 모델 적용 범위 추적, 빈 답변 및 근거 없음 처리를 검증했다.
- 기존 API 응답 계약 테스트를 모두 통과했다.
- `git diff --check` 통과 및 변경 사항 검수 완료.

**작업 보호 및 미해결 사항**

- 기존 미추적 보고서 14개는 수정하지 않았다.
- PDF 원문, 청크, 색인, 평가 데이터, API 키 및 운영 설정은 변경하지 않았다.
- 운영 서버와 Cloudflare 터널을 변경하거나 재시작하지 않았다.
- 주요 앵커가 5개 페이지를 모두 차지하면 추가 보조 페이지는 공식 응답에서 제외될 수 있다. 해당 원본 청크는 내부 추적 정보에 보존된다. 모든 필수 근거의 외부 인용 충분성까지 보장하는 것은 아니다.
- 유료 API 호출 및 공식 평가 재제출은 미실행이다. 기존 3차 공식 평가 결과는 변경 후 성능 측정값으로 간주하지 않는다.
- 다음 단계: 변경 파일만 커밋하고 기존 PR #23에 Push한 후 리뷰 해결 여부 및 병합 가능 상태를 확인한다.
- main 병합은 별도 최종 승인 후 진행한다.

### 2026-11-24 — ChatGPT (양성용 요청) · 기능 지원 범위 오판 수정

**작업 내용과 변경 파일**

- 기준 커밋: main `79baed9` (PR #23 병합).
- 작업 브랜치: `fix/1124-feature-scope-matching`.
- `src/brag/support_scope.py`: 사용 매체, 연결 방식, 작업 대상, 운영체제의 세부 조건을 비교하도록 수정했다.
- 복합 작업 및 모호한 질문을 단일 기능의 미지원 근거로 강제 판정하지 않도록 보완했다.
- 표 항목 기반 기능 판별에도 세부 조건 검사를 적용했다.
- `tests/test_support_scope_regression.py`: 회귀 테스트 8개를 추가했다.

**발견된 결함과 원인**

- USB 케이블 인쇄와 USB 메모리 직접 인쇄를 동일 기능으로 판단했다.
- 복합 작업 질문에서 일부 작업의 미지원 근거로 전체 답변을 덮어썼다.
- 표 항목 판별에서 유선·무선 등의 세부 조건을 검사하지 않았다.

**검증과 실제 결과**

- 신규 회귀 테스트 8개 중 결함 재현 사례 5개의 수정 전 실패와 수정 후 통과를 확인했다.
- 기능 지원 범위 집중 테스트: 11/11 통과.
- 전체 단위 테스트: 233개에서 241개로 증가, 241/241 통과 (2.705초).
- 실제 청크 기반 공식 파이프라인의 오프라인 검사에서 잘못된 강제 미지원 판정 3건을 제거하고 정상 판정 1건을 유지했다.
- 오프라인 검색: 정답형 89문항, Hit@1 78/89, Hit@5 89/89, 생성 근거 내 정답 페이지 89/89, 정답 용어 67/89, 평균 프롬프트 5,317자. 수정 전과 동일하다.
- 기존 평가 질문의 기능 판별 함수 호출 83건을 비교했다. 강제 미지원 판정은 수정 전후 각각 4건이며 변경된 판정은 0건이다.
- 기준 청크 SHA-256:
  `A5AD7E7B3B93B5A1D345E5028D56C34C2CA355CEA0CE8C8D9407E54DEA6E49F7`

**작업 보호 및 미해결 사항**

- 기존 미추적 보고서 14개를 보존했다.
- PDF, 청크, 색인, 평가 데이터, 생성 프롬프트 및 검색 가중치는 변경하지 않았다.
- 유료 API 호출, 운영 서버 변경, 터널 재시작 및 공식 평가 제출은 미실행이다.
- 오프라인 검사는 벡터 검색과 생성 모델을 모의 객체로 대체했다. 실제 최종 답변 정확도 및 운영 성능은 미확인이다.
- 규칙 기반 기능 판별의 미등록 표현 및 복잡한 복합 질문은 추가 검증 대상이다.
- 다음 단계: 변경 파일 검수, 커밋, PR 생성 및 팀원 리뷰.
- main 병합은 별도 최종 승인 후 진행한다.

### 2026-11-24 — ChatGPT (양성용 요청) · PR #24 리뷰 지적 보완

**작업 내용과 변경 파일**

- 작업 브랜치: `fix/1124-feature-scope-matching`, 시작 기준 PR HEAD `c0c1a2c`.
- `src/brag/support_scope.py`: `FTP 스캔과 SMB 스캔`처럼 서로 다른 기능 코드가 연결된 복합 질문을 강제 미지원 판정에서 제외했다.
- 같은 파일에서 질문에 요청된 유선·무선 연결 방식이 근거에 명시되지 않으면 표의 모델 목록만으로 미지원을 단정하지 않도록 했다.
- `팩스 송신`과 `팩스 수신`을 각각 하나의 작업 의도로 정규화했다. `PC-FAX로 팩스 송신`은 기존처럼 정확한 미지원 판정을 유지하고, 송신과 수신을 함께 묻는 경우는 강제 판정을 건너뛴다.
- `tests/test_support_scope.py`, `tests/test_support_scope_regression.py`: 리뷰 재현 입력과 변형을 포함한 회귀 테스트 5개를 추가하고, 연결 방식이 명시된 표만 강제 판정하도록 기존 테스트를 보완했다.

**검증과 실제 결과**

- 기능 범위 집중 테스트: 16/16 통과.
- 프로젝트 가상환경(`.venv`) 전체 테스트: 246/246 통과 (2.684초).
- 시스템 Python으로 첫 실행한 전체 테스트는 `pyyaml`, `numpy`, `pymupdf`, `fastapi` 등 의존성이 없어 모듈 수집 16개가 중단됐다. 코드 실패가 아니며, 의존성이 설치된 저장소 `.venv`로 재실행해 전체 통과를 확인했다.
- `scripts/check_retrieval_offline.py`: 정답형 89문항 Hit@1 78/89, Hit@5 89/89, 생성 근거 내 정답 페이지 89/89, 정답 용어 67/89, 평균 프롬프트 5,317자로 기존 결과를 유지했다.
- `git diff --check` 통과. 유료 API 호출과 공식 모델 최종 답변 재평가는 미실행이다.

**작업 보호·미해결 문제·다음 작업**

- 기존 미추적 평가 보고서 14개, PDF·청크·색인·운영 서버는 수정하지 않았다.
- 다음 단계는 PR #24의 별도 팀원 재검토이다. `main` 병합과 공식 평가 제출은 진행하지 않는다.

### 2026-11-24 — ChatGPT (양성용 요청) · PR #24 재검토

**재검토 결과와 추가 수정**

- PR HEAD `8664318`의 전체 diff와 `official_pipeline.answer()`의 강제 답변 덮어쓰기 경로를 다시 검토했다.
- `FTP 스캔하고 SMB 스캔`과 `FTP랑 SMB로 스캔`은 연결어 목록에 없어 여전히 FTP 미지원 답변으로 강제될 수 있음을 실제 입력으로 재현했다.
- `src/brag/support_scope.py`: 연결어를 열거하는 대신, 질문에서 요청 모델 코드를 제외한 기능 코드가 둘 이상이면 단일 근거로 강제 미지원 판정을 하지 않도록 단순화했다.
- `tests/test_support_scope_regression.py`: `하고` 변형과 질문에 모델명이 함께 있어도 단일 FTP 기능 판정을 유지하는 회귀 테스트 2개를 추가했다.
- 수정 후 남은 차단 이슈는 발견하지 못했다.

**검증과 실제 결과**

- 기능 범위 집중 테스트: 18/18 통과.
- 전체 테스트: 248/248 통과 (2.646초).
- 오프라인 검색: Hit@1 78/89, Hit@5 89/89, 생성 근거 내 정답 페이지 89/89, 정답 용어 67/89, 평균 프롬프트 5,317자.
- `git diff --check` 통과. 유료 API 호출·공식 모델 재평가는 미실행이다.

**리뷰·병합 주의**

- 현재 GitHub 계정 `dydtlsrl`은 PR 작성자와 동일하므로 이 재검토를 별도 팀원의 GitHub 승인으로 계산하지 않는다.
- 양성용의 명시적 요청에 따라 최신 수정과 재검토 결과를 PR #24에 기록한 뒤 `main`으로 병합한다. 기존 미추적 보고서 14개는 병합 대상에서 제외한다.


### 2026-11-24 — Codex (안중섭 요청) · 검증된 15쪽 RAG 설정 통합

- 기존 100문항 로컬 평가에서 Answer 99.50%, Evidence 100%, Hit@5 90/90을 기록한 코드와 15쪽 설정을 최신 main에 옮겼다.
- 부분 답변·항목별 근거, 모델·표 행 적용 범위, 검색 및 컨텍스트 보완을 반영했다. PR #23의 인용 앵커 우선과 PR #24의 모델 범위 검증도 유지했다.
- 통합 코드 단위 테스트 259개 통과. 같은 100문항 HTTP 재실행에서 응답 90건, 전체 보류 10건, Hit@5 90/90, P95 2,190.9ms, 토큰 857,823개였다. 오류·시간 초과·재시도 0건. 재실행에서는 상태와 검색 지표를 대조했다.
- 토큰 절약은 새 질문을 쓰는 별도 로컬 비교로 검증한다.

### 2026-11-24 — Codex (안중섭 요청) · 토큰 절반 목표 검증

- PR #26 이후의 질문별 근거량 설정을 비교 기준으로 삼았다. 분리한 로컬 작업 트리에서 `runs/half_token_trials/prototype.py`에 압축 프롬프트와 4~8쪽 근거 제한을 적용해 실험했다.
- 기존 100문항과 새로 작성해 출처를 검토한 100문항을 각각 두 번 실행했다. 공식 생성 모델과 로컬 HTTP 경로를 사용했으며 400건 응답을 받았다. 응답 캐시 적중, 오류, 시간 초과, 재시도는 0건이었다. 신규 100문항의 기준선도 별도로 실행했다.
- 기존 기준의 Answer 99.00%, Evidence 98.89%, 674,730토큰에 비해 1회는 95.00%, 94.38%, 337,494토큰, 2회는 94.50%, 94.94%, 337,376토큰이었다.
- 신규 기준의 Answer 94.00%, Evidence 94.89%, 654,931토큰에 비해 1회는 93.00%, 92.61%, 323,226토큰, 2회는 92.50%, 92.61%, 324,165토큰이었다.
- 주요 회귀는 생성 컨텍스트에서 양면 복사 근거를 누락한 문항, 보관 허용 습도를 실제 운송 습도로 답한 문항, 수치가 어떤 모델에 속하는지 생략한 문항이다. 제출 후보 채택을 보류했다. 문항별 결과와 P95는 `runs/half_token_trials/half_token_results.md`에 기록했다.
- 이어서 좁힌 근거를 사용할 때 표 행의 모델 라벨과 복합 질문의 각 항목을 보존하고, 제품 사양과 실제 사용값을 구분하는 검증 경로를 시험한다.

### 2026-11-24 — Codex (안중섭 요청) · 제출 커밋 고정

- 토큰 절반 후보와 구분해서 GitHub `main`의 PR #26 병합 커밋 `5dec442d083977dd81fcf6a740dbe4ae26676dc2`를 제출용으로 고정했다. 원격 `submission/1124-validated-main`을 같은 커밋에 만들고 SHA 일치를 확인했다.
- 별도 작업 트리에서 이 커밋을 변경 없이 실행했다. 단위 테스트 259개 통과, 로컬 API v2 응답 규격 공개 DEV 10/10, 근거 페이지 7/8, 근거 없음 보류 2/2였다. P95 2,380.4ms, 최대 응답 1,015바이트였다.
- 공개 DEV 피크 소비 전력 문항은 로컬에서 잘못 보류했다. 보관 온도, 저소음 전력, 유선 LAN 지원 모델의 답은 질문 내용을 충족했으나 세 문항의 자동 키워드 검사에서 표현 또는 세부 규격이 빠져 실패로 표시됐다. 원본 응답은 `codex-submission-main-1124/runs/submission_ready/public_dev_smoke.json`에 있다.
- 등록된 외부 주소의 `/health`와 `/agent/invoke`는 HTTP 200이었다. 외부 서버가 실행 중인 Git 커밋 확인과 Portal Preflight는 남아 있다. 서버 담당자와 실행 SHA를 대조한 뒤 승인된 절차로 제출을 진행한다.

### 2026-11-24 — Codex (안중섭 요청) · 절반 토큰과 답변 95% 기준 검증

- 생성 프로필 `budget`을 기본값으로 지정했다. 검색 상위 근거에 질문과 맞는 절의 시작 쪽을 포함하고, 비교 답변은 각 모델에 수치와 근거를 연결한다. 실제 사용·운송 기록은 매뉴얼의 허용 범위와 구분한다.
- 프린터 해상도, 절전 전력과 표준 메모리는 모델·표 행·조건이 명확할 때 근거를 직접 연결한다. 변경 범위는 공식 생성 프로필, 표 사양 처리, 관련 테스트와 API 실행 안내다.
- 기존 개발 100문항 1회는 Answer 98.50%, Evidence 98.31%, P95 2,200.3ms, 317,458토큰이었다. 2회는 99.00%, 98.33%, 2,048.5ms, 317,636토큰이었다. 비교 기준 674,730토큰 대비 각각 52.95%, 52.92% 줄었다.
- 별도로 만든 100문항 1회는 Answer 97.50%, Evidence 97.22%, P95 2,195.6ms, 304,989토큰이었다. 2회는 97.50%, 97.22%, 2,081.9ms, 304,885토큰이었다. 비교 기준 654,931토큰 대비 각각 53.43%, 53.45% 줄었다.
- API v2의 400건 요청은 오류·재시도·시간 초과·응답 캐시 적중 0건이었다. 단위 테스트 266개를 통과했다. 기존 두 묶음에서 발견한 실패 유형을 보완한 회귀 평가이며 결과표는 `runs/half_token_trials/fix_results.md`에 저장했다.
- 제출 후보 커밋의 팀원 리뷰 후 `main`과 운영 서버 SHA를 일치시키고, 팀 승인 뒤 Portal 사전 테스트를 진행한다.

### 2026-11-25 — Claude (조영우 요청) · 제출 후보 `5dec442` vs `d7d794c` 비교 실측

**작업 내용과 변경 파일**
- `reports/1125_submission_candidate_compare.md` 추가. 같은 청크·색인으로 두 커밋을 120문항(기존 100 + 고난도 20)에 1회씩 실행하고, 답을 커밋을 가린 채 채점했다.
- 조영우 PC 최신화: `requirements.txt` 설치, 청크·공식 색인 재생성. PyMuPDF 1.26.7은 Windows 애플리케이션 제어 정책이 DLL을 차단해 2.1을 사용했다(보안 설정 변경 없음). 청크 4,212개.

**검증 (실측)**
- 전체 테스트 266개 중 264개 통과. 실패 2개는 PyMuPDF 2.1의 레이저 627쪽 차이(기존에 알려진 문제).
- Answer(블라인드 Claude 채점, 사람 확인 전): main(budget) 85.8% vs 5dec442 92.9%. model_diff 25문항 16.0 vs 23.0. 정답형 거부 10 vs 3.
- P95 2,410.8 vs 2,719.6 ms, 토큰 348,819 vs 979,495. 오류·시간 초과·재시도 0.
- budget이 기능 미지원·잘못된 전제 7문항을 "확인할 수 없습니다"로 거부: 3회 실행 모두 같음. `context_profile: standard`로 바꾸면 6/7 복구.
- 비용: 임베딩 색인과 생성 호출 합계 약 0.1달러 이하(추정, 단가표 기준).

**미해결 문제**
- 이 PC 청크가 팀 기준과 달라 절대 점수는 다를 수 있다. 팀 기준 환경에서 7문항 재확인 필요.
- 채점은 AI 초안이다. 차이 난 14문항은 사람이 확인하면 좋다. `ho-spec-009` 정답 요점 수치 재확인 필요.

**다음 할 일 (제안)**
- 팀이 제출 설정을 정한다: `standard`(정확도 우선) 또는 budget 수정 후 재검증.
- 정한 커밋과 운영 서버 SHA를 맞춘 뒤 Portal 사전 테스트.

### 2026-11-25 — Claude (조영우 요청) · 표현 바꾼 질문 118개로 budget·standard·adaptive 비교

**작업 내용과 변경 파일**
- `scripts/make_variations_1125.py`, `eval/variation_questions_1125.jsonl`(118문항, `origin: variation`), `eval/README.md` 등록
- `reports/1125_submission_candidate_compare.md`에 "추가 실험" 절 추가
- 방법 근거: Penha et al. 2022(ECIR, doi:10.1007/978-3-030-99736-6_27). 조영우가 논문 PDF(arXiv 2111.13057v3)를 제공했다.

**검증 (실측)**
- 변형 자동 검사: 모델 인식이 원본과 모두 같음. 별도 에이전트의 뜻 보존 검사에서 116 통과, 애매 2개 수정, 원본 정답 오류 1문항(`ho-no_evidence-004`)의 변형 2개 제외
- 블라인드 AI 채점 Answer: standard 94.1%, adaptive 91.5%, budget 88.6%. 정답형 거부 2 / 2 / 6
- 토큰: budget 35.1만, adaptive 73.6만, standard 97.7만. P95: 3.43 / 4.91 / 3.53초. 오류·시간 초과·재시도 0
- 원본 → 변형 점수 하락 없음(standard 93.2% → 94.1%, budget 87.3% → 88.6%)
- 전체 테스트 266개 중 264개 통과(PyMuPDF 2.1의 알려진 2건)
- 비용: 3회 실행 약 0.2~0.4달러(추정, 단가표 기준)

**미해결 문제**
- 채점은 AI 초안이라 사람 확인이 필요하다. 문항마다 실행 편차가 있어 2~3점 차이는 우연일 수 있다.
- `ho-spec-009`, `ho-no_evidence-004`의 원본 정답 재확인이 필요하다.

**다음 할 일 (제안)**
- 팀이 제출 설정을 standard로 정하면 `configs/official.yaml` 한 줄 변경 PR → 리뷰 → 운영 서버 SHA 확인 → Portal 사전 테스트

### 2026-11-25 — Claude (조영우 요청) · PR #29 "standard 권장" 철회 (토큰 감점 공지 반영)

- RAG League 공지(11/25 Day-3부터): 최종 점수 = 기본 점수(답변 70% + 근거 30%) + 토큰 조정점수. 다른 팀 대표 제출 토큰 중앙값보다 많이 쓰면 −15 × log₂(T/M), 하한 없음. 비공개 평가 1회 = 30문항(우리 팀 Q&A 답변).
- standard(문항당 약 8,300토큰)는 budget(약 3,000토큰)보다 정확도가 약 5%p 높지만, 중앙값이 문항당 약 7,500토큰보다 낮으면 최종 점수가 더 낮다(추정). **제출 설정은 main의 budget 유지**로 정정한다.
- 이 PC 청크를 PyMuPDF 1.28.2로 다시 만들었다(4,066개, 테스트 266/266 통과). 2.1은 표의 하이픈·소수점을 깨뜨려 측정에 오류가 있었다. 1.28.2 데이터로 핵심 7문항 재확인: budget 5/7 거부, standard 1/7 거부(같은 방향).
- 다음: budget의 미지원 질문 거부를 토큰을 늘리지 않고 고친다.

### 2026-11-25 — Claude (조영우 요청) · PR #29 탐색용 표시 (양성용 변경 요청 반영)

- `reports/1125_submission_candidate_compare.md`, `eval/README.md`: 표현 바꾼 118문항은 시험용(heldout)에서 만든 변형이라 독립 개발 세트가 아니다. 결과를 **탐색용**으로 표시하고 설정 선택 근거에서 제외했다. standard 권장은 이미 철회했다(토큰 감점).
- 검증: 문서만 변경, 테스트 미실행.
### 2026-11-25 — Claude (조영우 요청) · budget 프롬프트 범위 규칙 보완 + 호출 로그 (브랜치 `fix/1125-answer-guards`)

**작업 내용과 변경 파일**
- `src/brag/openai_models.py`: budget 프롬프트에 원문 명시 적용 모델 미지원·잘못된 전제 규칙 추가
- `src/brag/tracing.py`, `src/brag/openai_models.py`, `app/team_agent_api.py`, `.gitignore`: 호출별 공급자 요청 ID·시각·사용량을 `logs/usage_calls.jsonl`에 원문 없이 기록(실패 요청 포함), `logs/` Git 제외
- `tests/test_openai_models.py`, `tests/test_team_agent_api.py`: 규칙·로그 테스트
- `docs/START_HERE.md`: Windows에서 PyMuPDF 1.28.2 사용 가능, 2.1 금지 안내
- `reports/1125_budget_scope_prompt.md`: 수정 전후 238문항 비교

**검증 (실측)**
- 전체 테스트 268개 통과(PyMuPDF 1.28.2 청크)
- 238문항 블라인드 AI 채점 Answer: 88.0% → 93.9%. model_diff 66.7% → 94.1%. 정답형 거부 22 → 6. 근거 없음 문항 거부 17/17 유지
- 토큰 문항 평균 2,854 → 2,987(+4.6%). 오류·시간 초과 0

**미해결 문제**
- `hd-false-003` 유형(설명서에 언급이 없는 기능 전제)은 여전히 거부한다. 답변 규칙을 더 넓히면 근거 없음 문항 오답 위험이 있어 보류했다.
- 근거 없음 거부 경로의 생성 호출(약 400토큰)은 API의 "정상 응답에는 실제 usage 필요" 규칙 때문에 그대로 두었다. 운영진에 0토큰 보고가 허용되는지 Q&A로 확인할 수 있다(제안).
- 채점은 AI 초안이고, 원본 정답 오류 2건(`ho-no_evidence-004`, `ho-spec-009`)은 팀이 PDF로 확인해야 한다.

**다음 할 일**
- 팀원 리뷰 후 병합 → 운영 서버를 병합 커밋으로 재시작 → Portal 사전 테스트 → 제출
- 하루에 토큰이 많은 설정(standard)은 제출하지 않는다. 대표 제출이 기본 점수 최고 제출이라 그 토큰으로 감점된다.

### 2026-11-25 — Claude (조영우 요청) · PR #30 보완 (Codex 검증, 장충만·양성용 리뷰 반영)

**작업 내용과 변경 파일**
- `src/brag/openai_models.py`: 다른 설명서 절로 "모델 목록에 없음"을 표시하지 않게 수정(PC-FAX 오답, Codex 지적). 테스트 `CrossManualScopeSummary`
- `src/brag/tracing.py`, `src/brag/openai_models.py`, `app/team_agent_api.py`: HTTP 요청 ID·응답 ID 기록, usage 없는 실패 호출 사유 기록, 동시 기록 잠금. `tests/test_team_agent_api.py`: 모듈 전체 임시 로그 경로, 동시 기록 테스트
- `eval/heldout_questions.jsonl`·`.checks.json`·`.md`: 정답 2건 정정(`ho-no_evidence-004` → spec, `ho-spec-009` 353.6/355.6 모두 인정). PDF 원문 확인
- `reports/1125_budget_scope_prompt.md`: 평가셋 오염 주의, 보완 내역

**검증 (실측)**
- 전체 테스트 270개 통과. PR #28과 합친 상태 277개 통과(`AI_WORKLOG.md`만 충돌, 양쪽 보존)
- PC-FAX 문항 3회 모두 정답. 55문항 점검: 정답형 거부 3(`hd-false-003`류), 근거 없음 오답 0(정정 라벨 기준)
- 실제 API 경로 1회: 로그에 `req_…`, `resp_…`, 시각, 토큰 기록 확인
- `verify_questions.py` 시험용 40/40 통과

**미해결 문제**
- PR #28의 `grounded` 프로필은 토큰이 약 2배라 토큰 조정점수에서 손해일 수 있다. 팀 결정이 필요하다.
- 238문항 수치는 시험용 오염으로 탐색용이다(양성용 리뷰).

### 2026-11-25 — Claude (조영우 요청) · PR #30 양성용 재리뷰 반영 (호출 로그 누락 2건)

**작업 내용과 변경 파일**
- `app/team_agent_api.py`: 사용량 로그를 작업 스레드가 끝날 때 기록 → 504 뒤에 스레드가 한 호출도 남김. 임베딩 호출 행(`kind: embedding`) 추가
- `src/brag/tracing.py`, `src/brag/openai_models.py`, `src/brag/official_pipeline.py`: 질의 임베딩 호출의 요청 ID·usage·실패 사유를 Trace 에 기록(공식 usage 합계에는 넣지 않음)
- `docs/data_contract.md` 6절: 로그 범위·필드
- 테스트: `UsageLogAfterTimeout`(50ms 제한·200ms 작업에서 504 뒤 기록 확인), `EmbeddingUsageRecord`
- PR #29 보고서: 하단 standard 권장 문장을 "당시 판단, 철회"로 표시(양성용 재검토)

**검증 (실측)**
- 전체 테스트 273개 통과(2회)
- 참고: `tests/test_lexical_bm25.py`의 `test_weight_from_config`는 청크 데이터가 있을 때 단독 실행하면 실패한다. 원래 main `d7d794c`에서도 같아 이번 변경과 무관하다(전체 실행에서는 통과).

**미해결 문제**
- PR #28 포함 여부는 팀 결정. 장충만 의견: 오늘 제출에는 넣지 않음(토큰 약 1.9배).

### 2026-11-25 — Claude (안중섭 요청) · 생성 모델이 거부한 단일 사양 질문 구제 (브랜치 `fix/1125-refused-spec-row`, PR #30 위)

**배경 (실측)**
- 후보 B(main + PR #30, `3d7184c`) PC 실제 API 2회 실행에서 공개 문항 DEV-03("MFC-L2805DW의 피크 소비 전력")을 2회 모두 `no_evidence`로 거부했다. 검색은 정답 쪽(laser_ko p622)을 1위로 찾았고, 프롬프트에 `소비 전력 (평균) | 피크 | 약 920 W` 행이 들어 있었다. 생성 모델(reasoning none) 스스로 거부한 것이다(입력 1,364토큰, 출력 45토큰). main `d7d794c`도 같다.

**작업 내용과 변경 파일**
- `src/brag/official_pipeline.py`
  - `_refused_spec_row()`: 생성 모델이 거부한 단일 모델·단일 요청 사양 질문을, 사양표 행 하나와 양방향으로 정확히 맞을 때만 그 행 값으로 답한다(`issues: spec_row_restored`, 생성 호출 추가 없음). 조건: 행 제목 단어가 모두 질문에 있음 / 질문 내용어가 모두 행 제목·괄호 조건·소절 이름에 있음 / 행이 질문 모델에 적용됨 / 값이 하나로 정해짐 / 그 행의 쪽이 검색된 근거에 있음.
  - 같은 문서 사양표 전체에서 행을 겨룬다. 가장 잘 맞는 행의 값을 정할 수 없으면(쪽이 넘어가며 값이 잘린 행 등) 덜 맞는 행으로 내려가지 않는다. 다른 행의 머리 칸만 가진 행, 적용 모델이 '미확인'인데 값 칸에 모델별 나열이 없는 행은 쓰지 않는다.
  - 머리말이 기능을 다른 계열로 제한한 소절("이 기능은 MFC 모델에서 사용할 수 있습니다")의 행은 그 계열 모델에만 쓴다(`_family_limited_subtables`).
  - 기존 `_direct_specification()`에도 같은 범위 검사를 넣었다: 적용 모델 '미확인' 행, 다른 계열 전용 소절의 행, 질문이 행 제목·소절 이름에 없는 조건을 더 말한 경우는 값을 되살리지 않는다. 수정 전 코드는 생성 모델이 "DCP-L2640DW의 팩스 인쇄 너비"를 거부하면 팩스 사양 값(최대 207.4 mm)을 답했다(아래 점검 T07).
- `src/brag/textproc.py`: `query_words()` (`query_tokens()`와 같은 규칙, bigram 전 단어)
- `tests/test_official_pipeline.py`: `RefusedSpecificationRow` 11개, `DirectSpecificationScope` 2개, `QueryWords` 1개 (값은 시험용 가짜 수치)
- `eval/spec_row_rescue_probe_1125.jsonl`, `eval/README.md`: 점검 질문 31개(함정 13, 단일 사양 조회 18). 청크 원문으로만 대조해 `verified: false`

**검증**
- 실측: 전체 단위 테스트 287개 통과
- 실측(오프라인, 키 없음, BM25만, 생성 모델이 모든 질문을 거부하도록 가짜로 둔 최악 조건): 로컬 172문항(dev 10, extended 50, additional 32, hard 20, holdout60. heldout 40은 쓰지 않음) 중 결과가 바뀐 것은 DEV-03(약 920 W)과 DEV-05(25 °C에서 약 270 W) 2개뿐이고, 둘 다 정답 값과 정답 쪽(p622) 인용이다. 나머지 154개는 거부 그대로, 결정적으로 답하던 16개는 그대로.
- 실측(같은 조건, 점검 질문 31개): 수정 전 PR #30 코드는 함정 1개 오답(T07), 조회 1개 정답. 수정 후 함정 13개 모두 거부(오답 0), 조회 5개 정답(L05·L06·L12·L13·L18), 13개 거부.
- 실제 API: 이 기록을 쓸 때는 미실행. 이후 실측 결과는 아래 "PR #31 리뷰 반영" 기록에 있다.

**미해결 문제**
- 레이저 설명서의 복사·스캐너·문서 크기 사양표는 표 안에서 모델을 제한하지 않아 문서 기본값(전 대상 모델)이 적용된다. 구제 경로도 그 적용 범위를 그대로 따른다.
- 행 제목이 여러 단이면(예: '문서 크기 | 스캐너 유리 폭', '온도 | 작동 시 | 대기') 질문에 위 단 단어가 없을 때 구제하지 않는다. 일부러 보수적으로 두었다.
- 모델이 정상 답한 질문은 이 경로를 타지 않는다. 오답을 고치는 기능이 아니라 거부만 되살린다.

**다음 할 일**
- PC에서 실제 API로 DEV-10 2회 실행해 DEV-03이 답변되고 다른 문항이 그대로인지 확인한다.
- PR #30이 병합되면 이 PR의 기준 브랜치를 main으로 바꾼다.

### 2026-11-25 — Claude (안중섭 요청) · PR #31 리뷰 반영: 조건어('최대'·'평균'·'모드')를 일반어로 버리던 구제 경로 수정

**배경 (실측 재현)**
- 리뷰(변경 요청, 생성 API 없이 결정론적 경로 점검): 실제 청크에서 `MFC-L2805DW의 최대 인쇄 소비 전력은 얼마입니까?`, `MFC-L2805DW의 인쇄 소비 전력은 최대 얼마입니까?`를 `_refused_spec_row()`에 넣고 근거를 laser_ko 622쪽으로 주면 평균 인쇄 행 `laser_ko:p0622:007`의 `25 °C에서 약 470 W`를 답했다. '최대'가 `ROW_GENERIC_WORDS`에 있어 질문의 조건을 버렸기 때문이다. 같은 방법으로 재현했다.

**작업 내용과 변경 파일**
- `src/brag/official_pipeline.py`
  - '최대'·'평균'·'모드'를 `ROW_GENERIC_WORDS`에서 빼고 `ROW_CONDITION_WORDS`(최대·최소·평균·모드)로 따로 뒀다.
  - `_row_covers()`: 질문 단어는 행 제목·괄호·소절 이름에 있어야 한다. 조건어는 그 행의 값 칸이 같은 말을 쓸 때('최대 150매')도 맞는다. '모드'는 질문이 붙인 모드 이름이 행 제목에 있으면 맞는다('절전 모드' ↔ 행 '절전', '최대 절전 모드' ↔ 행 '최대 절전').
  - `_refused_spec_row()`와 `_direct_specification()` 둘 다 이 검사를 쓴다. 정확한 조건의 행이 없으면 구제하지 않고 생성 모델의 거부를 그대로 둔다.
- `tests/test_official_pipeline.py`: 리뷰의 두 표현 회귀 테스트, 값 칸의 조건어, 모드 이름, 직접 사양 경로의 조건어 (4개 추가, 값은 시험용 가짜 수치)

**검증**
- 실측: 전체 단위 테스트 291개 통과 (`.venv`, unittest)
- 실측(결정론적, 키 없음, 실제 청크, 두 설명서의 모든 쪽을 검색 근거로 준 최악 조건): 공개 개발 질문 중 단일 모델 질문 127개(dev 8, extended 45, additional 27, hard 16, probe 31. heldout은 쓰지 않음)와 조건어 표현 29개. 수정 전후로 바뀐 결과 7건은 모두 '구제 → 거부 유지'다: 리뷰의 두 표현(평균 인쇄 470 W), '최대 복사 소비 전력'(평균 복사 480 W를 답했음), '팩스 인쇄 너비는 최대 얼마'·'평균 팩스 인쇄 너비'(값 칸에 '최대'가 없는 행, 두 경로 모두). DEV-02·DEV-03·DEV-05, probe L05·L06·L12·L13·L18, novel-1124-01 구제와 '절전 모드'·'최대 절전 모드'·'대기 모드' 구제는 그대로다.
- 실측(PC 실제 API, 수정 전 커밋 `80ca449`, 공개 DEV 10문항 2회, AI 채점이라 사람 확인 전): 1회 98.1 / 2회 98.1(오늘 규칙 최종 추정 98.3), 답할 수 있는데 거부 0/0, 20요청 모두 첫 시도 응답, DEV-03 두 번 모두 '약 920 W'. 같은 채점 세션에서 main은 87.4 / 87.4. 남은 감점은 DEV-06 근거 점수 절반.
- 이번 수정 후 실제 API: 미실행. 바뀐 결과가 모두 '구제하지 않음' 쪽이라 DEV 10문항의 구제 결과(DEV-03·DEV-05)는 결정론적 점검에서 그대로다.

**미해결 문제**
- '인쇄 모드 소비 전력'처럼 모드 이름이 일반 동작 이름이면 '인쇄' 행과 '인쇄 (저소음 모드)' 행이 같은 점수가 되어 구제하지 않는다(수정 전에도 같음, 오답은 아님).

**다음 할 일**
- 리뷰어 재확인 후 PR #30, #31 순서로 병합(팀 승인 필요).
### 2026-11-25 — Codex (안중섭 요청) · PR #31 코드 점검과 모델별 근거 보존

**작업 내용과 적용 범위**

- 로컬 브랜치 `fix/1125-claude-codex-integrated`에 Claude의 PR #31 최신 `2304fad`와 아래 수정 사항을 통합했다. 실제 HTTP로 검증한 코드는 `35accd5`다.
- `src/brag/official_pipeline.py`: 표에서 보류를 복원할 때 질문의 숫자·부정 조건을 지킨다. 최대·평균·모드는 같은 모델의 값에서 확인한다. `restored_spec_chunk_id`를 기록하고 실제 값을 가져온 행을 인용한다. 실제 피크 전력 값의 원본은 `laser_ko:p0622:006`이다.
- `src/brag/official_pipeline.py`, `src/brag/context_builder.py`: 입력 근거를 줄일 때 두 설명서에서 같은 사양표를 보존하고, 한 표에서 요청한 여러 행을 함께 전달한다. 한 기능에 속한 두 항목이 같은 표에 있으면 다른 기능의 동명 행이 답에 섞이지 않게 한다. 같은 페이지에 모델별 본문이 있으면 질문한 모델의 본문을 선택한다.
- `src/brag/openai_models.py`: 한 답변에 같은 짧은 문구가 반복되어도 항목과 모델의 연결을 보존한다. 답이 확인된 항목과 확인 불가 항목을 기존 방식대로 응답에 담는다.
- 코드 검토는 요구사항과 저장소 계약을 별도로 대조했다. 조건 및 기종 혼동, 원본 행을 놓치는 인용에 대한 회귀 테스트를 추가했다.

**검증 방법**

- 전체 단위 테스트 302개 통과. 실제 설명서로 `laser_ko:p0622:007`만 모델 근거로 주는 경우에도 복원한 920 W의 인용이 `laser_ko:p0622:006`인지 확인했다.
- 실제 `gpt-6-luna` 및 Team Agent v2 로컬 HTTP. 평가 질문, 청크, 설정을 버전별로 고정했다. 답변·인용이 같은 출력을 그룹으로 묶고 원문과 함께 버전 익명 채점했다. 0.5 부분점수를 포함했다.
- 실험 로그와 평가 문항은 작업 트리의 `runs/assist/`에 있다. 원문을 포함하는 파일은 Git에서 제외했다.

| 최종 코드 `35accd5` | 문항 수 | 답변 정확도 | 만점 문항 | 근거 정확도 | Hit@5 | 보류 판단 | 근거 없는 답변 | P95 | 토큰 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 공개 DEV | 10 | 100% | 10 | 100% | 8/8 | 10/10 | 0/2 | 2,585 ms | 15,036 |
| 고난도 | 20 | 82.5% | 14 | 94.74% | 19/20 | 19/20 | 해당 없음 | 3,721 ms | 77,031 |
| 새 진단 | 10 | 100% | 10 | 100% | 7/7 | 10/10 | 0/3 | 2,889 ms | 31,786 |
| 합계 | 40 | 91.25% | 34 | 97.06% | 34/35 | 39/40 | 0/5 | 3,673 ms | 123,853 |

- 40개 정상 응답, 재시도·시간 초과 0. 같은 익명 채점에서 두 범위 수정 전 통합 코드 `d1edc6e`는 답변 90.0%, 근거 95.59%, 124,498토큰, P95 2,956 ms였다. 실행 시간과 채점에는 회차별 변동이 있다. 포털 점수와 직접 비교할 수 없다.

**재현이 확인된 변화**

- `hd-multi-003`: 검색한 잉크젯 팩스 사양 460쪽이 압축 중 빠졌다. 유지한 뒤 레이저 두 모델에 더해 잉크젯 170페이지 및 MMR 조건까지 답했다.
- `hd-partial-001`: USB 사양에서 사진 형식만 전달되던 문제를 고쳤다. 스캔의 컬러·회색조 JPEG/PDF와 흑백 TIFF/PDF를 답했고, 실제 최대 용량은 보류했다.
- `assist-fresh-10`: 팩스 인쇄 207.4 mm와 일반 스캐너 210 mm를 혼동했다. 프롬프트 문장만 추가한 실험 `72d5ee0`에서도 반복됐다. 팩스 범위의 두 행을 남기자 팩스 스캔 208 mm를 답했다. 팩스와 일반 스캔을 명시적으로 나눠 묻는 경우 두 쪽을 보존한다.
- `hd-partial-004`: 같은 204쪽에서 MFC-L2885DW 본문이 MFC-L2805DW 본문을 가렸다. 질문 모델의 본문을 전달한 뒤 허용 문자 0~9, *, #까지 답했다.

**남은 문제와 다음 검증**

- 고난도 `hd-false-003`은 자동 양면 스캔 전제에 대한 불확실성과 설명서가 확인하는 USB 저장을 함께 답해야 하는데 전체를 보류했다. `hd-condition-001`은 절차 조건, `hd-partial-004`는 원격 코드의 `*51/#51` 제약을 빠뜨렸다.
- `hd-partial-003`은 질문의 고정 비율과 작동 방식에 답했지만 채점표가 메뉴 경로까지 요구해 감점했다. 질문이 명시적으로 요구하는 항목과 참고 정보를 구분해 채점 기준을 다시 확인할 수 있다. 위 표는 초벌 채점을 그대로 보고했다.
- `runs/assist/assist_pr31_coverage_summary.json`은 이전 단계의 고난도 20문항과 평가에 따로 둔 60문항 비교다. `runs/assist/assist_final_exact_summary.json`은 최종 코드로 다시 실행한 공개 DEV 10·고난도 20·새 진단 10문항 비교다. 새 진단 문항 중 한 건은 범위 수정에 사용했으므로 일반화 검증에는 별도의 문항 묶음을 사용해야 한다.
- 포털의 공식 평가는 미실행이다. 빠른 설정 가이드 색인이 통합되면 검증한 코드 버전과 데이터 해시를 고정하고 같은 테스트를 다시 실행한다.

### 2026-11-25 — Claude (안중섭 요청) · PR #31 대상 브랜치를 `main` 으로 변경하고 최신 `main` 병합

- 이유: PR #31 은 PR #30 브랜치(`fix/1125-answer-guards`) 위에 쌓여 있었는데 PR #30 이 15:32 에 `main` 에 병합됐다. 그대로 두면 PR #31 을 병합해도 `main` 이 아니라 이미 병합이 끝난 브랜치로 들어간다
- 한 일: PR #31 의 대상 브랜치를 `main` 으로 바꾸고 `origin/main`(`9594a9a`)을 이 브랜치에 병합했다. 충돌은 `eval/README.md` 표의 한 줄뿐이었고 두 줄(`variation_questions_1125.jsonl`, `spec_row_rescue_probe_1125.jsonl`)을 모두 남겼다. 코드 충돌은 없다. 승인받은 커밋 `2304fad` 의 내용은 바꾸지 않았다
- 검증(실측): `python -m unittest discover -s tests` → 291개 통과
- 미실행: 실제 API 호출
- 다음 담당자: 병합은 팀 결정이다. PR #32(초안)는 이 브랜치 위에 쌓여 있으므로 이 병합 커밋을 그대로 받으면 된다
### 2026-11-25 — Claude (안중섭 요청) · 빠른 설정 가이드 2종 조각 만들기 (브랜치 `feat/1125-qsg-documents`, PR #30 위)

배경: 11/24 공식 제출에서 근거 Hit@5 가 69% 였다. 공식 문서 4종 가운데 빠른 설정 가이드 2종(`QSG-INKJET-CVT830` 7쪽, `QSG-LASER-CVL2480` 2쪽)을 색인하지 않은 것이 원인 중 하나다.

**작업 내용과 변경 파일**
- `src/brag/ingest.py`: 가이드 전용 조각기 `build_guide_chunks`(읽는 순서 `columns`/`bands`, 단계 제목, 모델 그룹, "참고" 묶기, 흐름도 줄)
- `src/brag/guide_symbols.py`(새 파일): 글자가 아니라 그림으로 인쇄된 기호 읽기. 버튼 화살표 `▲▼◀▶`, 본문 속 단계 번호(색 네모 안 흰 숫자), 아이콘 자리 `(아이콘)`, 흐름 화살표
- `scripts/build_chunks.py`: 가이드는 `data/processed/companion_chunks.jsonl` 로 따로 저장. 가이드 PDF 가 없으면 건너뛰고(종료 0), 있는데 팀 기록과 다르거나 기록이 없으면 멈춤(종료 1)
- `scripts/fetch_sources.py`: `--only`, 공지 해시·크기 대조, `--verify` 는 어떤 경우에도 manifest 를 쓰지 않음, 가이드 PDF 가 없는 PC 에서도 `--verify` 통과
- `configs/sources.yaml`(가이드 2종, `layout`), `data/manifest/sources_manifest.json`(가이드 2종 해시·크기·쪽수), `configs/official.yaml`(`retrieval.include_companion_documents: false`)
- `docs/data_contract.md` v0.7(2.1절 가이드 조각), `README.md`(가이드 받기·만들기)
- 테스트: `tests/test_guide_chunks.py`(28개, PyMuPDF 로 그린 가짜 PDF), `tests/test_companion_pipeline.py`(14개, 설정을 켠 경로와 끈 경로)

**검증 (실측, 클라우드 Linux · PyMuPDF 1.26.7)**
- 전체 테스트 328개 통과 (커밋 `51f1561` 메시지에는 314개로 잘못 적었다. 다시 세어 정정)
- 설명서 조각 `chunks.jsonl` 은 이 브랜치 코드로 다시 만들어도 그대로다(4,068개, sha256 `ca928be9…99ea`). 설정을 끈 기본 상태에서는 가이드 파일을 읽지 않는다(테스트로 확인)
- 가이드 조각 50개(잉크젯 34, 레이저 16), sha256 `5d048a5d…6ff3`
- 기호: 버튼 화살표 15곳의 방향을 쪽 그림과 눈으로 대조해 모두 일치. 본문 속 단계 번호 5곳(7, 8) 일치. 레이저 2쪽 문제 해결 흐름도 2줄을 `칸 → 칸 → 칸` 으로 읽음
- 가이드 PDF 2종의 해시·크기는 공지 #714 값과 일치(안중섭 PC 에서 받은 파일)

**미실행**
- 설정을 켰을 때의 정확도·토큰·응답 시간(실제 API). 그래서 기본값은 `false` 로 두었다
- Windows 에서 만든 가이드 조각이 위 해시와 같은지(PyMuPDF 버전·운영체제 차이)

**미해결 문제**
- 아이콘이 무슨 그림인지(홈, 무선 등)와 그림 속 글자는 읽지 못한다. 그림만 있는 하위 단계(2-A, 2-B)는 제목만 남는다
- manifest 의 가이드 `server` 값이 비어 있다. 클라우드에서 `download.brother.com` 에 접속할 수 없어 서버 정보(Last-Modified 등)를 받지 못했다. 데이터 담당 PC 에서 `python scripts/fetch_sources.py --check-only --only inkjet_qsg_ko laser_qsg_ko` 로 확인이 필요하다
- 가이드 2종에는 스캔·팩스·사양 내용이 없다(설정 절차만). 설명서 근거가 필요한 질문의 정확도는 가이드로 오르지 않는다

**다음 할 일**
- Codex: PC 에서 `python scripts/build_chunks.py --companions-only` 를 돌려 조각 수(50)와 sha256 을 비교. 다르면 어느 조각이 다른지 기록
- 설정을 켠 쪽과 끈 쪽을 같은 질문 묶음으로 두 번씩 실행해 정확도·근거·토큰·응답 시간 비교 → 팀이 켤지 결정

### 2026-11-25 — Claude (안중섭 요청) · 가이드를 켠 경로 코드 점검 반영 3건 (브랜치 `feat/1125-qsg-documents`)

**작업 내용과 변경 파일**
- `src/brag/models.py`(`primary_document`), `src/brag/openai_models.py`: 가이드 근거에는 "모델 목록에 없음" 안내가 한 번도 붙지 않던 문제 수정. 가이드의 `document_id` 가 설명서와 달라 "다른 설명서"로 취급됐다. 가이드는 같은 제품군 설명서로 보고 비교한다
- `src/brag/context_builder.py`: 가이드 단계가 다음 쪽으로 이어질 때, 이어 붙는 조각의 적용 모델이 근거 조각과 다르면 `[적용 모델: …]` 표시를 붙인다. 설명서 조각은 기존 그대로(설명서에도 같은 형태가 있으나 바꾸려면 따로 측정해야 한다)
- `scripts/verify_questions.py`: 설명서 2종만 열던 것을 `configs/sources.yaml` 의 문서 전부로 바꿈. 정답 쪽이 가이드인 질문도 검증하고, 근거 없음 단어를 가이드에서도 찾는다(가이드 PDF 가 없으면 설명서만 확인하고 알림)
- 테스트 4개 추가: `tests/test_openai_models.py`, `tests/test_context_builder.py`(`ContinuationScope`), `tests/test_models.py`

**검증 (실측)**
- 전체 테스트 332개 통과
- `verify_questions.py`: 확장 50/50, 별도 40/40, 고난도 20/20 통과(가이드 PDF 가 있는 상태)
- 설정을 끈 기본 상태에서는 가이드 근거가 없어 세 수정 모두 동작이 바뀌지 않는다(코드 경로상. 실제 API 비교는 미실행)

**미해결 문제**
- 설명서에서도 다음 쪽으로 이어 붙는 조각에 적용 모델 표시가 없다(쪽을 넘는 절 223개 중 60개, 코드 점검 실측). 답변에 주는 영향은 미실행

### 2026-11-25 — Claude (안중섭 요청) · 가이드 조각을 인쇄본과 한 쪽씩 대조, 결함 2건 수정 (브랜치 `feat/1125-qsg-documents`)

**작업 내용과 변경 파일**
- 가이드 9쪽(잉크젯 7, 레이저 2)을 쪽마다 확대 그림(타일)으로 만들어 조각 50개와 한 쪽씩 대조했다(쪽마다 점검 에이전트 1개, 지적은 내가 원문 좌표로 다시 확인)
- 결함 1 (잉크젯 7쪽, 레이저 2쪽): 문장 속 버튼 그림이 `(아이콘)` 으로만 남아 "무엇을 누르는지" 답할 수 없었다 → `src/brag/guide_symbols.py` 에 모양 대조(`KNOWN_ICONS`, 16×16 격자) 추가. 문장 속 아이콘 3개를 `▼(Wi-Fi)`, `홈(아이콘)`, `Wi-Fi(아이콘)` 으로 읽는다. 모양이 확실히 같을 때만(일치도 0.9 이상, 2등과 차이 0.15 이상) 이름을 붙이고 아니면 `(아이콘)` 그대로다
- 결함 2 (레이저 2쪽): 쪽 맨 아래 색 띠의 문장("자세한 제품 정보 및 사양은 … 온라인 사용자 설명서를 참조하십시오")이 쪽 번호 자리(높이 95% 아래)라서 통째로 빠져 있었다 → `src/brag/ingest.py`: 아래쪽 흰 글자 한글 문장은 남기고 `안내` 절의 제 조각으로 낸다. 잉크젯 7쪽의 같은 문장은 13단계 조각 끝에 붙어 있었는데 같은 규칙으로 분리했다
- `docs/data_contract.md` 2.1절(아이콘 이름, 쪽 아래쪽 규칙, 조각 수), `README.md`(조각 수)
- 테스트 7개 추가: `tests/test_guide_chunks.py` 의 `KnownIcons`(5개), `ClosingBand`(2개)

**검증 (실측, 클라우드 Linux)**
- 전체 테스트 339개 통과
- 가이드 조각 52개(잉크젯 35, 레이저 17), sha256 `3ac517e6…85ec`, 58,703바이트. 이전 50개와 비교해 바뀐 것은 5곳뿐이다: 아이콘 문장 3줄(`inkjet_qsg_ko:p0007:002`, `laser_qsg_ko:p0002:002`, `laser_qsg_ko:p0002:009`), 맺음 안내 분리 1곳(`inkjet_qsg_ko:p0007:003` → `:004`), 새 조각 1개(`laser_qsg_ko:p0002:011`)
- 가이드 2종의 아이콘 후보 88개 가운데 이름이 붙은 것은 위 3개뿐이다(다른 그림과의 일치도 0.85 이하)
- 쪽 대조에서 결함이 없던 쪽: 잉크젯 3·4·5·6쪽. 버튼 화살표 방향과 단계 번호는 9쪽 모두 인쇄와 일치

**고치지 않은 것 (낮음, 답이 틀릴 정도는 아님)**
- 그림만 있는 하위 단계 2-A·2-B 는 내용이 없다(알려진 한계 그대로)
- `inkjet_qsg_ko:p0007:001` 문자 목록의 줄바꿈 자리 한 곳에 띄어쓰기가 들어간다(PDF 글자 층에 띄어쓰기가 있음)
- 레이저 1쪽 구성품 목록의 굵은 항목 이름과 설명이 한 줄로 붙는다. 레이저 2쪽의 한 줄짜리 흐름(7단계 위, 8단계 끝)은 `→` 없이 줄바꿈으로만 이어진다
- 표지 조각의 `models_source` 가 `unresolved` 다(공식 프롬프트에서는 `document_default` 와 같은 문구라 답변 영향 없음: `src/brag/openai_models.py` 156행)

**미실행**
- Windows 에서 만든 조각 파일이 위 해시와 같은지(아이콘 모양 대조는 그림을 그려서 비교하므로 다시 확인이 필요하다). 이전 50개 파일은 PC 와 클라우드가 바이트까지 같았다
- 설정을 켰을 때의 실제 API 정확도(새 30문항으로 PC 에서 실행 예정)

### 2026-11-25 — Claude (안중섭 요청) · 처음 보는 30문항 묶음 (`eval/fresh30_1125_questions.jsonl`, 브랜치 `feat/1125-qsg-documents`)

목적: 어제 "내부 점수는 높은데 공식 점수는 낮은" 차이가 있었다. 지금까지 쓴 문항은 모두 설정을 고치면서 본 문항이라, 한 번도 보지 않은 문항으로 후보를 재야 한다. 공식 문서 4종(설명서 2 + 빠른 설정 가이드 2)을 모두 쓴다.

**작업 내용과 변경 파일**
- `eval/fresh30_1125_questions.jsonl`(30문항, `origin: fresh_1125`), `eval/fresh30_1125_questions.checks.json`, `eval/README.md`
- 만든 방법: 문서별 작성 에이전트 4개가 후보 38개를 쓰고(기존 질문 파일과 겹치지 않게), 다른 검증 에이전트가 PDF 원문·쪽 그림으로 반박을 시도해 30개를 남겼다(그대로 20, 고친 것 10, 뺀 것 8 — 뺀 이유는 사실 오류가 아니라 답이 둘이 되거나 유형·모델이 겹쳐서). 마지막에 내가 정답 쪽의 핵심 문자열을 다시 대조했다
- 구성: 사양 8, 모델 구분 8, 복합 조건 2, 사용 방법 8, 근거 없음 4. 대상 모델 10종 모두 3~5문항. 정답 쪽이 설명서만 15, 가이드·설명서 둘 다 6, 가이드만 5(`F25-17`, `F25-20`, `F25-21`, `F25-24`, `F25-26`)
- 일부러 넣은 어려운 형태: 표의 값이 다음 쪽으로 넘어가는 행(`F25-09`), 각주가 값을 한정하는 행(`F25-01`, `F25-11`), 같은 단계가 다음 쪽으로 이어지는 가이드 절차(`F25-19`), 표에 행은 있는데 값이 없는 근거 없음(`F25-08`: "인쇄 속도" 행이 웹 사이트를 보라고만 함, `F25-16`: 인쇄 속도는 있고 복사 속도는 없음)

**검증 (실측)**
- `python scripts/verify_questions.py --questions eval/fresh30_1125_questions.jsonl --checks eval/fresh30_1125_questions.checks.json` → 통과 30 / 실패 0 (쪽 범위, 인쇄 쪽 번호, 핵심 문자열, 근거 없음 단어, 모델 인식)

**미실행**
- 이 문항으로 한 실제 API 실행(가이드 끔 2회, 켬 2회). PC 에서 실행 예정이며 결과는 다음 기록에 적는다

**주의**
- 이 30문항은 결과를 본 뒤부터는 "처음 보는 문항"이 아니다. 이 문항에 맞춰 설정을 고치면 같은 문항으로 다시 잰 점수는 참고용이다

**정정 (같은 날, 실제 API 실행 전)**
- 처음 올린 파일(커밋 `82af2cb`)은 검증 에이전트의 마지막 수정 2건이 빠진 상태였다. 내가 검증이 끝나기 전에 저장된 중간 파일로 묶었기 때문이다. 검증 기록과 다시 대조해 고쳤다
- `F25-20`(유선 LAN 케이블과 포함 여부): 정답 쪽에서 `inkjet_ko` 462쪽을 뺐다. 그 쪽에는 케이블 범주만 있고 "포함되지 않음"이 없어 답의 절반만 뒷받침한다. 정답 쪽은 `inkjet_qsg_ko` 1쪽 하나다(그래서 위 구성이 둘 다 7 → 6, 가이드만 4 → 5 로 바뀜)
- `F25-23`: 확인 기록(`verify_note`)만 더 자세한 마지막 판으로 바꿨다. 질문·정답·근거는 그대로다
- 나머지 28문항은 검증 기록과 글자까지 같다. 질문 문장과 정답 요점은 30문항 모두 바뀌지 않았다. 다시 실행한 `verify_questions.py` → 통과 30 / 실패 0

### 2026-11-25 — Claude (안중섭 요청) · 가이드 브랜치에 최신 `main` 병합 (PR #30·#29 병합 반영)

- 한 일: `origin/main`(`9594a9a`)을 `feat/1125-qsg-documents` 에 병합했다. 충돌은 `eval/README.md` 표의 한 줄뿐이었고 두 줄(`variation_questions_1125.jsonl`, `fresh30_1125_questions.jsonl`)을 모두 남겼다. 코드 충돌은 없다
- 검증(실측): `python -m unittest discover -s tests` → 339개 통과, `scripts/verify_questions.py`(새 30문항) → 통과 30 / 실패 0
- 미실행: 실제 API 호출

### 2026-11-25 — Claude (안중섭 요청) · 가이드 근거에 질문한 모델용 조작 순서만 남기기 (브랜치 `feat/1125-qsg-documents`)

목적: 코드 점검(다른 검증 에이전트)에서 나온 문제다. 잉크젯 가이드는 한 단계 안에서 DCP 묶음과 MFC 묶음의 조작이 다른데(6·8·10·11·12·13단계), 가이드를 켰을 때 질문 모델이 아닌 묶음의 조각이 근거로 가는 경우가 있었다. 예: 'MFC-T930DW 수동 무선 연결' 질문에 6쪽 묶음이 DCP 전용 1단계와 7쪽의 DCP 전용 2~4단계만 보내고, 7쪽에 있는 MFC-T930DW용 조각은 어느 근거에도 없었다. 프롬프트의 '적용 모델에 질문 모델이 없으면 미지원' 규칙과 만나면 잘못 답할 수 있다.

**작업 내용과 변경 파일**
- `src/brag/context_builder.py`: `PageIndex.variants`(문서·단계별 모델 묶음 조각), `asked_model_variants()`, `build_page_contexts(..., variant_models=)`, `continuation_chunks(..., targets=)`. 질문 모델이 없는 묶음의 조각을 같은 단계의 질문 모델용 묶음 조각으로 바꾼다(같은 쪽이면 그 자리에, 다른 쪽이면 그 쪽이 근거가 됨). 다음 쪽 이어 붙이기는 다른 모델 묶음을 건너뛴다
- `src/brag/official_pipeline.py`: `_contexts(final, by_id, targets)`. 가이드 스위치가 켜져 있을 때만 질문 모델을 넘긴다(꺼져 있으면 기존과 완전히 같다)
- `tests/test_context_builder.py`(`GuideModelVariants` 7개), `tests/test_official_pipeline.py`(스위치 켬/끔 1개), `docs/data_contract.md` 2.1
- 바꾸지 않는 경우: 설명서 조각, 질문에 모델이 없을 때, 두 묶음의 모델을 모두 물을 때, 질문 모델용 묶음이 없는 단계(예: MFC 전용 9단계 — '해당 없음'의 근거로 남긴다)

**검증 (실측, 생성 API 호출 없음)**
- `python -m unittest discover -s tests` → 347개 통과(339 + 새 8)
- 오프라인 차분(실제 조각·BM25, 임베딩은 대체, 생성기는 가짜): 평가 질문 파일 7개(dev·extended·additional·고난도·새 30·변형 118·heldout — heldout 은 결과가 바뀌는지만 보고 설정을 고르는 데 쓰지 않음) 300문항 + 가이드 단계 제목으로 만든 252문항(21단계 × 모델 5종과 모델 없음 × 문장 틀 2개) = 552문항. 스위치 끔: 근거·프롬프트가 바뀐 문항 0/552. 스위치 켬: 72문항이 바뀌었고 모두 '다른 모델 묶음 조각이 빠짐'이다(평가 질문 8개는 프롬프트가 150~360자 짧아짐, 추가된 조각 없음). 다른 모델 묶음 조각이 근거에 든 문항 72 → 0
- 위 예시 질문: 수정 전 1번 근거에 DCP 조작만 → 수정 후 공통 안내 + 7쪽의 MFC-T930DW 조작 1~4단계

**미실행**
- 실제 API 호출(가이드 켠 쪽의 답변 정확도). 임베딩이 대체라 실제 검색 순위는 다를 수 있다

### 2026-11-25 — Claude (안중섭 요청) · 실제 API 2회 실행 비교 뒤 가이드 검색 기본값을 켬 (PR #33, 브랜치 `feat/1125-qsg-documents`)

- 요청: "31번 병합해서 바로 제출할 수 있도록 준비"(17:42 KST) → PR #31 을 `main` 에 병합(`59f41d2`, 17:50 KST). 실측 표를 본 뒤 "안내서 색인 적용된 버전으로 1차 제출 한번 해보제 머지해줘"(18:05 KST) → 이 변경.
- 실측 환경: 안중섭 PC 가 Windows 스마트 앱 컨트롤로 `.venv` 의 python 실행을 막아(15:55 KST 부터, 우회하지 않음) 실제 API 시험은 Claude 클라우드 환경에서 실행했다. 안중섭 PC 의 설명서 조각 파일(sha256 `137ad9fc…`, 4,068개)과 그 임베딩 저장본을 그대로 쓰고, 가이드 조각은 후보 코드로 다시 만들어 해시를 확인했다(`3ac517e6…`, 52개, PyMuPDF 1.26.7). 서버 HTTP 경로(`/agent/invoke`), `budget` 프로필, 문항당 1회 시도.
- 질문: `eval/fresh30_1125_questions.jsonl` 30문항(답할 수 있는 26: 설명서 15, 가이드·설명서 6, 가이드만 5 / 근거 없음 4). 버전마다 2회 실행하고 공지 #729 대로 문항별 낮은 점수로 기본 점수(0.7×답변 + 0.3×근거)를 냈다. 채점은 AI 채점(blind judge)이고 사람 확인 전이다.
- 결과(실측, 17:40~17:49 KST, 호출 340건 모두 1회 시도로 응답, 401·403·429·시간 초과 0건):

| 버전 | 답변 %(1회/2회) | 근거 %(1회/2회) | 기본(낮은 쪽) | 답 가능 문항 거부 | 근거 없음에 답함 | Hit@5 | 문항당 토큰 | P95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 어제 제출 `d7d794c` (가이드 없음) | 61.7 / 61.7 | 57.7 / 57.7 | 60.5 | 8 / 8 | 0 / 0 | 19/26 | 3,089 / 3,092 | 1,909 / 1,867 |
| `main` `9594a9a` (가이드 없음) | 66.7 / 66.7 | 59.6 / 59.6 | 64.6 | 7 / 7 | 0 / 0 | 19/26 | 3,225 / 3,227 | 1,621 / 1,656 |
| `78d6c13` (= `main` + PR #31 + 가이드 코드), 끔 | 60.0 / 66.7 | 59.6 / 59.6 | 59.9 | 8 / 7 | 1 / 0 | 19/26 | 3,229 / 3,226 | 2,244 / 1,973 |
| `78d6c13`, 켬 | 76.7 / 78.3 | 75.0 / 76.9 | 76.2 | 3 / 2 | 0 / 0 | 26/26 | 3,202 / 3,204 | 1,589 / 1,978 |

  - 종류별 답변 %(끔 → 켬): 설명서 15문항 73.3 → 70.0, 가이드·설명서 6문항 66.7/83.3 → 83.3, 가이드만 5문항 0 → 70.0/80.0, 근거 없음 4문항 75.0/100 → 100.
  - Codex 40문항(설명서 35 + 근거 없음 5), 켬 1회: 답변 82.5, 근거 87.1, 거부 1, 문항당 토큰 3,100, P95 2,394 ms. 같은 채점에서 Codex 통합본 `35accd5`(미공개, 가이드 없음)는 90.0 / 92.9.
  - 지연은 클라우드에서 잰 값이라 안중섭 PC 서버와 다를 수 있다.
- 관찰: 가이드를 끈 세 버전의 차이는 1~2문항이라 같은 수준이다. 가이드에서만 답이 나오는 5문항은 끈 버전에서 전부 거부됐다. 어제 공식 평가(26문항 중 7문항 거부, Hit@5 69%)와 같은 모습이다. 설명서 문항은 켰을 때 한 문항(F25-13)이 0.5점 낮았다.
- 변경 파일: `configs/official.yaml`(`retrieval.include_companion_documents: true`), `src/brag/official_pipeline.py`(켠 상태에서 가이드 조각 파일이 없으면 만드는 방법을 알려 주며 멈춤), `tests/test_companion_pipeline.py`(기본값 테스트를 켜짐으로 갱신, 끄기·파일 없음 테스트 추가), `tests/test_official_pipeline.py`(임베딩 호출 수 테스트가 가이드 파일 유무에 영향받지 않게 함), `README.md`, `docs/data_contract.md`, 이 파일.
- 검증(실측): 단위 테스트 367개 통과 — 조각 파일 둘 다 있을 때, 설명서 조각만 있을 때 모두. 조각 파일이 하나도 없는 체크아웃은 `main` 과 같은 5건(`test_app` 3, `test_pipeline_skeleton` 1, `test_official_pipeline` 1)이 실패하며 이 변경과 무관하다. 기본값을 켠 커밋 자체의 실제 API 실행은 미실행(위 "켬" 줄은 환경 변수로 켠 `78d6c13` 의 값이고, 검색 설정은 같다).
- 주의: `fresh30` 은 결과를 본 뒤라 더는 "처음 보는" 문항이 아니다. 이 문항에 맞춘 수정은 다른 새 문항으로 확인해야 한다.
- 미해결(켬 기준 만점이 아닌 문항): 표의 칸·행 혼동 F25-09·F25-11, 각주의 모델 제한 누락 F25-04, 부당 거부 F25-14·F25-27, 답 일부 누락 F25-20·F25-24, 모델별 연결 누락 F25-05·F25-13. 두 실행 사이에 검색 순위가 달라진 문항이 있다(F25-08·F25-24·F25-28).
- 다음: 공식 제출은 안중섭이 포털에서 진행한다(제출 커밋 = 실행 코드, 안중섭 PC 서버를 새 커밋으로 다시 시작해야 함). Codex 통합 수정과 합친 시험 버전은 같은 시험에서 81.4 였다 — PR 로 올릴지는 안중섭·팀이 정한다.

### 2026-11-25 — Claude (조영우 요청) · budget 근거 압축 실험 (브랜치 `perf/1125-context-pruning`, PR #31 위)

- 변경: budget 압축 프롬프트의 범위 표시 축약·절 경로 2단계(`openai_models.py`), 순위별 청크 가지치기 `prune_page_context`(`context_builder.py`, `official_pipeline.py`), 설정 `context_prune_from_rank: 1`, 테스트 3개. 보고서 `reports/1125_context_pruning.md`
- 실측(개발용 112, 시험용 미사용, 블라인드 AI 채점): 토큰 2,854 → 2,514(−11.9%), 답변 97.8% → 96.4%(차이 문항은 재실행에서 편차로 확인), P95 3.72 → 3.40초. 전체 테스트 290개 통과
- 판단(제안): 리그 환산 ±1~1.5점으로 효과가 작다. 오늘 제출에는 넣지 않는다.
- 추가(같은 브랜치): 표 직답 우선 `spec_row_first: true`. 개발용 112문항 중 2문항만 해당, 실측 DEV-03 1,377→255토큰, DEV-05 1,605→303토큰(모두 정답). 전체 절감 약 1%로 작다.

### 2026-11-25 — Claude (조영우 요청) · PR #32 최신 main(#33) 반영, 근거 줄이기 정답 손실 수정, 질문과 맞는 청크 더 넣기 (v4)

- 변경 파일: `src/brag/context_builder.py`(`prune_page_context` 각주·열 이름 행 보존, 가이드 쪽 줄이지 않음, 이어짐의 적용 모델 표시 유지 / `matching_page_chunks` 새로 추가), `src/brag/official_pipeline.py`(`context_match_chars`), `src/brag/openai_models.py`(짧은 범위 표시 되돌림, 절 경로 2단계만 유지), `configs/official.yaml`(`context_match_chars: 250`), 테스트
- 정정: 위 기록의 "차이 문항은 재실행에서 편차로 확인"은 틀렸다. 가지치기 버전을 다시 돌려 보니 `ext-spec-005`(각주에만 있던 15,000페이지를 잘라 냄)와 `ext-spec-013`(문서 기본값 표시를 지워 앞 행의 모델 제한이 이어지는 것처럼 읽힘)은 가지치기·짧은 표시 때문이었다. 둘 다 고쳤다
- 되돌린 것: 짧은 범위 표시(`[명시]`/`[미확인]`/`[공통]`). F25-06에서 각주 `[미확인]`을 적용 안 되는 것으로 읽어 오답(1mm → 3mm). 범위 표시는 `main`과 같다
- 실측(실제 API, 142문항 = 개발용 112 + fresh30, 버전마다 2회, 블라인드 AI 채점, 공지 기준 문항별 낮은 점수): `main` `15e0fac` 대비 v4(이 브랜치 `c9f61ce` + PR #35) 토큰 2,921 → 2,753(−5.8%), 답 가능 거부 3 → 3, 기본 88.6 → 89.3, 최종 추정(0.9×기본+0.1×재현성 추정) 89.1 → 90.1. 개발용 112는 91.2 → 90.9, fresh30은 81.2 → 87.0
- 주의: AI 채점(사람 확인 전). v4의 새 답은 따로 채점했다. fresh30은 결과를 본 문항이다. 재현성 점수는 공식 계산식이 공개되지 않아 추정이다. 이 브랜치만(PR #35 없이)의 실제 API 실행은 미실행
- 검증: 단위 테스트 374개 통과(이 브랜치), PR #35와 합친 상태 376개 통과(PyMuPDF 1.28.2 조각 4,066개 환경). 팀 기준 환경(1.26.7)은 장충만 확인이 d24e0fb 기준 294개 통과까지이고, 최신 커밋은 미실행
- 미해결: F25-14·F25-27(근거를 찾고도 거부), hd-false-003, 일부 문항의 덧붙는 정보 누락(ext-mswap-001, hd-procedure-003)
- 다음: PR #35 병합 후 팀 기준 환경 테스트(장충만), 서버 교체·2차 제출(안중섭)

### 2026-11-25 — Claude (조영우 요청) · PR #32 리뷰 지적 반영: 근거 줄이기 뒤 인용을 실제로 보낸 청크에서 만들기 (브랜치 `fix/1125-pruned-citations`)

- 경위: PR #32를 병합할 때 양성용의 변경 요청(CHANGES_REQUESTED, 06:45 UTC)이 남아 있는 것을 확인하지 않았다(Claude 실수). 지적 3건 중 인용 불일치와 보고서 정정을 이 브랜치에서 고친다.
- 변경: `src/brag/official_pipeline.py` — `citation_contexts()` 추가. budget 경로는 생성 호출에 실제로 보낸 묶음을 `sent_contexts`로 돌려주고, 생성 모델이 쓴 답의 인용은 그 묶음의 청크에서만 만든다. 코드가 원래 근거에서 찾아 만든 답(사양 행 구제, 범위 제외, 직접 사양, 표 사실, 부분 사실)은 원래 묶음을 쓴다. 추적 로그에 `generation_context_chunk_ids`(생성 호출별 실제 전달 청크) 추가. 테스트 2개(`tests/test_official_pipeline.py`). `reports/1125_context_pruning.md`의 "실행 편차" 판단 정정
- 검증(실측): 단위 테스트 376개 통과. 실제 API DEV 10문항 1회: 답변 8 / 거부 2, 답변 8개 모두 인용 쪽이 정답 쪽과 일치(자동 대조, 답 내용은 눈으로 확인)
- 미실행: 142문항 재측정, 팀 기준 환경(PyMuPDF 1.26.7)
- 남은 지적: `spec_row_first: true` 기본 켜짐. v4 142문항 × 2회 측정에는 켜진 상태로 포함됐지만 단독 평가는 없다 — 끌지 팀 결정 필요

### 2026-11-25 — Claude (안중섭 요청) · B안(Codex 통합 수정 + 가이드)에 최신 `main` 병합 (`2486d05` PR #32, `2fb8c8c` PR #35·#36; 브랜치 `feat/1125-codex-fixes-qsg`)

- 내용: 안중섭 요청("우리 것도 올려서 main에 병합")으로 B안 브랜치에 `main` 을 두 번 병합했다. 충돌 3곳을 합쳤다.
  - 표 직답 우선(PR #32 `_spec_row_match`, 행 청크 반환)과 B안의 거부 구제(원본 행 ID로 인용): `_refused_spec_row` 는 `_spec_row_match` 결과에서 행 청크 대신 그 ID를 돌려준다. 행 매칭 규칙은 B안 쪽(질문 모델의 값으로 조건어 확인, 부정 질문 제외)을 두 경로가 함께 쓴다.
  - 인용(PR #36 `citation_contexts`): 생성 모델이 쓴 답은 실제로 보낸 묶음에서, 사양 행 구제는 B안대로 값을 가져온 원본 행에서 인용한다.
  - `docs/data_contract.md`: `restored_spec_chunk_id` 와 `generation_context_chunk_ids` 두 줄을 모두 둔다.
- 수정(병합 점검에서 찾음): B안의 같은 쪽 모델 조각 바꾸기(`_same_page_model_variant`)가 빠른 설정 가이드 조각까지 바꿔 PR #33의 가이드 모델별 단계 선택을 막았다(잉크젯 가이드 13단계에서 DCP 모델 질문이 6쪽 1단계를 잃음). 가이드 조각은 건드리지 않게 했다.
- 테스트: B안의 구제 인용 테스트가 표 직답 우선의 확인 호출을 흉내 내지 않아 실제 API를 부르던 것을 고침(확인 호출이 확인하지 않은 경우). 표 직답 우선 인용 테스트 1개, 가이드 조각 테스트 1개 추가.
- 변경 파일(병합 외): `src/brag/official_pipeline.py`, `tests/test_official_pipeline.py`, `docs/data_contract.md`, `AI_WORKLOG.md`
- 검증(실측): 단위 테스트 391개 통과(클라우드, PyMuPDF 1.26.7).
- 실측(실제 API, 클라우드, 처음 보는 30문항 × 2회, 가이드 켬, 블라인드 AI 채점 한 세션, 공지 기준 문항별 낮은 점수, 2026-11-25 19:41~19:45):

| 버전 | 답변 % (1회/2회) | 근거 % | 기본 | 답 가능 거부 | 근거 없음에 답함 | 문항당 토큰 | P95 ms |
|---|---|---|---:|---|---|---|---|
| 이 브랜치 `00fc186` | 85.0 / 85.0 | 80.8 / 80.8 | 83.7 | 2 / 2 | 0 / 0 | 3,053 / 3,051 | 2,026 / 1,951 |
| `main` `2fb8c8c` | 85.0 / 86.7 | 82.7 / 86.5 | 83.1 | 2 / 2 | 0 / 0 | 3,049 / 3,051 | 1,755 / 1,840 |

  - 같은 세션에서 다시 채점한 앞선 실행은 세션마다 2점 안팎 움직였다(`2486d05` 82.6 → 83.1, B안 `0fd425b` 81.4 → 79.1). 두 버전의 차이는 채점 흔들림 안이다.
  - 문항별: F25-05(두 모델 각각의 대응 연결)는 이 브랜치가 두 번 다 맞혔고 `main` 은 2회차가 0.5. F25-17 은 두 버전이 같은 쪽(가이드 3쪽)을 인용했는데 채점이 이 브랜치만 근거 0.5를 줬다(쪽 일치로는 같다). 두 버전 공통 미해결: F25-04, F25-09, F25-14, F25-20, F25-27.
  - 결과: `/mnt/project-files/rag-agent-team10000/day3/cloud_results/day3_bmain_summary.md`(프로젝트 공유 폴더, 커밋하지 않음).
- 알려진 문제(B안, 미수정): 표 행 이름 칸의 각주 숫자가 필수 단어로 남는 경우, 같은 표의 형제 행이 질문한 행을 밀어내는 경우(`context_builder.py` `named_table_rows` 부근).
- 다음: 실측이 `main` 보다 낮지 않으면 PR 로 올려 `main` 에 병합(안중섭 요청, 병합 뒤 리뷰 부탁). 안중섭 PC 서버를 병합 커밋으로 다시 시작한 뒤 2차 제출.

### 2026-11-25 — Claude (안중섭 요청) · B안 병합 뒤 점검: 표 행 이름의 각주 번호가 필수 단어가 되던 문제 수정 (브랜치 `fix/1125-row-footnote-digits`)

- 문제(점검에서 재현): B안이 숫자도 단어로 보게 바꾸면서(`ROW_WORD`), 행 이름 가운데나 한글 뒤에 붙은 각주 번호('다용도 용지함 2 (DCP-…)'의 2 = 주2)가 필수 단어가 됐다. 그 행이 빠지고 더 넓은 행이 남아, 실제 자료에서 'MFC-T930DW의 용지 입력 다용도용지함 최대 용지용량' 질문에 표준 용지함 값(최대 150매, `inkjet_ko:p0459:010`)을 골랐다(병합 전 `main` 은 고르지 않음). 표 직답 우선과 거부 구제 두 경로에 다 해당한다. 각주 번호가 행 이름에 남는 행은 실제 자료에서 30개쯤이다(다용도 용지함, ADF 길이, 운영 체제 행 등).
- 수정: `_row_label_cells` 가 행 제목 칸에서 그 행의 각주(주N)와 같은 번호의 한 자리 숫자를 뺀다. 그 행에 같은 번호 각주가 없으면 숫자는 행 이름('용지함 2')으로 남는다.
- 변경 파일: `src/brag/official_pipeline.py`, `tests/test_official_pipeline.py`(테스트 2개), `AI_WORKLOG.md`
- 검증(실측): 단위 테스트 393개 통과, 새 테스트 2개는 수정 전 코드에서 실패. 오프라인 대조(실제 조각 자료, 행 매칭 함수만, API 없음): `eval/*.jsonl` + fresh30 의 단일 모델 질문 286개(정답 쪽을 근거로)에서 `2fb8c8c`, `4c7b761`, 이 수정이 모두 같은 결과(8개 매칭, 차이 0). 위 다용도 용지함 질문은 `4c7b761` 만 150매를 고르고, 이 수정과 `2fb8c8c` 는 고르지 않는다. 실제 API 재실행: 미실행(우리 질문 묶음에서 행 매칭 결과가 바뀐 문항이 없음).
- 미해결: 복합 질문에서 형제 행이 질문한 행을 밀어내는 경우(`named_table_rows`), 비교 질문에서 다른 소절의 같은 이름 행을 빼는 규칙이 필요한 행까지 뺄 수 있는 경우(`_exclude_competing_spec_rows`, 낮음).

### 2026-11-25 — Claude (안중섭 요청) · 토큰 절약 A안: 표시만 줄이는 스위치 4개, 기본값 끔 (브랜치 perf/1126-token-diet-a, b037af1 위)

- 내용: 안중섭 요청(토큰은 문항당 2,000개 목표, 정확도는 올리기)으로 설계·오프라인 검증한 A·B·C안 가운데 A안만 넣었다. budget 프로필에서만 쓰는 스위치 4개이고, `configs/official.yaml` 기본값은 모두 끔(지금과 같은 글자)이다. 보내는 근거의 선택·순서·본문은 바꾸지 않고 표시 글자만 줄인다.
  - `retrieval.context_scope_source_names: true` — false 면 `[범위 근거: …]` 표시의 괄호 속 영어 출처 이름(예: `table_cell_models`)을 뺀다. 한국어 표시 낱말은 남는다.
  - `retrieval.context_tag_runs: "off"` — `"neutral"` 이면 모델을 제한하지 않는 표시(문서 기본값·미확인·설정표 대상 모델)는 같은 제목 아래 바로 앞 조각과 같으면 다시 쓰지 않는다. 원문 명시 `[적용 모델]` 같은 제한 표시는 조각마다 쓰고, 제목이 바뀌면 처음부터 다시 쓴다.
  - `generation.budget_prompt.short_headers: false` — true 면 `[근거 n]` 머리의 절 경로 마지막 단계를, 바로 다음 줄(조각 제목)이 같은 낱말로 시작할 때만 뺀다.
  - `generation.budget_prompt.minimal_no_context: false` — true 면 근거 없이 부르는 거부 호출(출력은 `answer()` 가 버린다)에 한 줄 지시만 보낸다.
- 변경 파일: `configs/official.yaml`, `src/brag/context_builder.py`, `src/brag/official_pipeline.py`, `src/brag/openai_models.py`, `tests/test_token_diet.py`(새 파일, 테스트 18개), `AI_WORKLOG.md`
- 검증(실측, 오프라인, 실제 API 호출 없음 — 가짜 생성 클라이언트, BM25 검색만, API 키 없음, 2026-11-25 23:42~23:44 KST):
  - 단위 테스트 411개 통과.
  - 스위치 끔 vs `b037af1`: 재생 4종, 생성 호출 1,683개(질문 333개 × 가짜 답 3종 = 호출 340/333/340, 그리고 fresh30 강제 근거 순서 670가지). 지시문·입력·출력 형식(schema)·근거 청크 ID·인용 청크 ID·답 모두 차이 0, 실행 1,669건의 상태·인용·추적 ID도 차이 0. 설정 전체 해시(`config_sha`)만 새 키 때문에 다르다.
  - A안 켬(4개 모두 켠 복사본, 같은 재생 4종): 검사 문제 없음(근거·인용 청크 ID 바뀜 0, 제한 표시 숨김 0), 확인 단어 손실 0(513/513). 음성 대조(제한 표시까지 숨긴 복사본)는 호출 206개에서 잡혔다.
- 추정(tokest = 지시문+입력 추정치, 출력 형식 제외, 실제 API 토큰 아님): 문항당 161.3 줄어든다(자연 순서 재생 333문항; 출처 이름 58.7, 표시 한 번만 58.0, 짧은 머리 43.7, 근거 없음 호출 0.9). fresh30 강제 순서 670회 평균 171.6. 실제 API 효과는 미실행. A안만으로는 문항당 2,000개 목표에 못 미친다.
- 미해결: 영어 출처 이름이 생성 모델에게 범위 단서였을 수 있다. '미확인' 표시 뒤 표시 없는 조각을 '문서 기본값'으로 읽을 수 있다(A안에는 "다음 표시까지 적용" 규칙 문장이 없다). 과거 실패 2건의 정답 쪽에서 중립 표시가 숨겨진다: F25-06(잉크젯 p67, 3개), ext-spec-013(레이저 p626, 4개). B안 'all'(이어지는 쪽 조각이 원문 명시 표시를 물려받음)과 C안(정답 쪽 손실)은 계속 채택하지 않는다.
- 다음: 어느 스위치든 켜기 전에 실제 API 로 비교한다(fresh30 × 2회씩, 끔과 켬을 같은 채점 세션에서).

### 2026-11-26 — Claude (안중섭 요청) · 정확도 일반 수정: 표 칸 위치·쪽 넘김 행·묶은 이름·답 빠짐 줄이기 스위치 4개, 기본값 끔 + 처음 보는 추론형 30문항 (브랜치 `fix/1126-accuracy`, `965ef1a` 위)

- 배경(실측, 실제 API, 클라우드, 한 채점 세션, 가이드 켬, 문항별 두 번 중 낮은 점수, 2026-11-26 00:11 KST 끝): A안 4개를 켠 `e1c47e8` 과 끈 `965ef1a`(= `main` 과 같은 글자) 비교.

| 문항 묶음 | A안 끔 기본 | A안 켬 기본 | 문항당 토큰(끔 → 켬) |
|---|---:|---:|---|
| fresh30 (처음 보는 30) | 87.8 | 82.6 | 3,055 → 2,869 |
| 개발용 112 | 89.6 | 89.6 | 2,666 → 2,515 |
| 함정·사양행 31 | 88.1 | 96.8 | 1,866 → 1,769 |

  - 문항별로 7개 낮아지고 11개 높아졌다(같은 빌드도 두 번 실행 사이에 10점까지 움직인다). F25-06(표 값에 붙은 각주)은 A안 켬에서 두 번 다 깎였다(앞선 표시 줄이기 시도 `52fa650` 과 같은 문항). 그래서 A안은 켜지 않는다.
- 원인(실측, 실제 API 실행의 근거 순서로 프롬프트를 오프라인 재구성): `main` 이 아직 틀리는 문항의 원인.
  - 표 행 줄이 빈 칸을 빼고 같은 값을 한 번만 써서 머리글 행과 칸 위치가 어긋난다(F25-04 Legal 복사, F25-11 여백). 청크 `cells` 에는 칸이 다 있다.
  - 쪽이 바뀌며 끊긴 표 행: 앞쪽 행 끝에 값 없는 모델 묶음, 그 값은 다음 쪽 첫 행(F25-09 소비 전력 490 W).
  - 근거 다섯 개 고르기가 bigram 으로 세어 가이드 쪽 케이블 참고가 빠지는 순서가 있다(F25-20, F25-27).
  - 근거 더하기가 '[팩스만]'을 '팩스'로 줄여 묻는 표 행을 못 더한다(F25-14, 두 번 다 거부 0점).
- 내용(스위치 4개, `configs/official.yaml` 기본값은 모두 끔 = 지금과 같은 글자):
  - `retrieval.context_table_cells: "text"` — `"cells"` 는 표 행 줄을 칸으로 다시 쓴다(칸 위치 유지, 가운데 빈 칸은 빈 자리, 같은 값도 칸마다). `"labeled"` 는 그 위에 머리글 행을 알아낸 표(칸 넷·열 이름 셋 이상, 설정 메뉴 표·합친 칸 행 제외)의 짧은 값 칸에 '열 이름: 값'을 쓴다. 근거를 고르고 줄인 뒤 보낼 글에만 쓴다(청크·순서·인용 그대로).
  - `retrieval.context_row_continuation: false` — true 면 끊긴 행 앞에 "(PDF n쪽 '행 이름' 행에서 이어짐)", 앞쪽 행 뒤에 "(PDF n쪽으로 이어짐)"을 쓰고, 앞쪽 행 끝의 값 없는 모델 묶음('• (A/B)')을 이어지는 값 앞에 다시 쓴다. 첫 칸이 비었거나 앞 행 첫 칸과 같을 때만 이어진 행으로 본다(검토에서 좁힘).
  - `retrieval.context_match_literals: false` — true 면 근거 더하기에서 질문이 대괄호·따옴표로 묶은 이름을 조사를 떼지 않고 통째로 찾는다. 지금 더하는 청크는 그대로 두고, 그 이름 덕분에만 맞는 청크를 남은 글자 수(250자) 안에서 더하기만 한다(검토에서 고침: 처음 안은 켜면 지금 더하던 청크가 빠질 수 있었다).
  - `generation.budget_prompt.complete_answers: false` — true 면 근거가 있는 budget 생성 호출의 지시문에 한 줄(값의 조건·각주·측정 기준, 절차의 시작 전 확인과 실패 시 조치, 미지원이면 지원 모델·대체 방법, 여러 요청 모두 답하기)을 더한다. 근거 없는 거부 호출에는 붙이지 않는다.
- 버린 안(검토에서 탈락, 커밋하지 않음): 근거 고르기를 낱말 단위 IDF 로 세기. F25-20·F25-27 은 고쳤지만, 후보 15개 안에서 IDF 를 매기면 주제어가 거의 1로 눌리고 우연히 한 후보에만 나온 활용형('보낼', '선택해야')이 선택을 정해, 바뀐 근거를 직접 읽은 확실한 손해가 16건(이득 약 10건)이었다. 정답 쪽 지표로는 1건만 보여 지표가 손해를 가렸다.
- 새 질문: `eval/reason30_1126_questions.jsonl`(`eval/README.md` 표에 한 줄). 처음 보는 추론형 30문항.
- 변경 파일: `configs/official.yaml`, `src/brag/context_builder.py`, `src/brag/official_pipeline.py`, `src/brag/openai_models.py`, `src/brag/textproc.py`, `tests/test_fix26_tablecells.py`(18개), `tests/test_fix26_rowmatch.py`(15개), `tests/test_fix26_complete.py`(4개), `tests/test_token_diet.py`(스위치 고정 1줄), `eval/reason30_1126_questions.jsonl`, `eval/README.md`, `AI_WORKLOG.md`
- 검증(실측, 오프라인, 실제 API 호출 없음 — 가짜 생성 클라이언트, BM25 검색만):
  - 단위 테스트 448개 통과: 기본값(끔), V1(표 칸 labeled + 행 이어짐 + 묶은 이름 켬), V2(V1 + 답 빠짐 줄이기), V3(V2 + A안 4개) 네 설정 모두.
  - 끔 vs `965ef1a`: 재생 4종(333문항 × 가짜 답 3종, fresh30 실제 API 근거 순서 73회)과 reason30 30문항에서 모든 요청 해시가 같다(바뀜 0, 설정 해시만 새 키 때문에 다름).
  - V1 vs `965ef1a`(333문항): 233문항의 표 행 줄만 바뀐다(F25-14 는 행 1개 추가). 표 칸 스위치만 켠 것과 묶은 이름만 켠 것의 합과 정확히 같다(서로 영향 없음). 보낸 정답 쪽 바뀜 0, 확인 문자열 −1(ext-complex-009: 두 값 사이에 열 이름이 들어가 붙은 문자열 검사가 안 맞는 측정 문제, 두 값 모두 프롬프트에 있음).
  - reason30(BM25만): 답할 수 있는 25문항 모두 정답 쪽을 하나 이상 보낸다(끔·V1·V3 같음). V1 은 14문항의 표 행 줄을 바꾼다. 바뀐 줄을 모두 읽었다: 열 이름·쪽 넘김 표시가 원문 칸과 맞고, 잘못 붙은 표시는 없다. 그림 조각 칸('| 1')과 빈 자리 몇 개가 잡음으로 남는다.
  - 목표 문항(프롬프트만 확인, 답 정확도는 미확인): F25-04 복사 열 값에 열 이름, F25-09 '490 W' 앞에 모델 묶음과 이어짐 표시, F25-11 같은 두 값 모두, F25-14 묻는 행(`laser_ko:p0206:015`) 추가.
- 추정(tokest = 지시문+입력 추정치, 실제 API 토큰 아님, 333문항 자연 순서 평균): V1 +13.2, V2 +66.5, V3 −94.8 (fresh30 실제 순서 73회: +27.2, +83.2, −96.4). reason30: 3,079 → V1 3,092, V2 3,148, V3 2,917.
- 미해결: 실제 API 정확도는 미측정. 근거 고르기(F25-20·F25-27 일부 순서에서 가이드 참고가 빠짐)는 안 고쳤다. 가로로 합친 칸은 ingest 가 합침 정보를 잃어 cells/labeled 에서 빈 자리로 보인다(레이저 p629 OS·인터페이스 표, 그 행에는 열 이름을 붙이지 않음). 묶은 이름 뽑기의 드문 경우(겹친 따옴표, 인치 표시)는 그대로다. F25-17(가이드 단계 범위), F25-05(실행마다 다른 모델 연결)도 그대로다.
- 다음: 실제 API 로 V0(`965ef1a`) · V1 · V2 · V3 를 fresh30 · 개발용 112 · 함정 31 · reason30 에서 2회씩 돌려 한 채점 세션에서 비교한다. 문항별 낮은 점수가 떨어지지 않는 스위치만 켠다.

### 2026-11-26 — Claude (안중섭 요청) · 표 칸 각주 번호 스위치 추가, 실제 API 확인 뒤 정확도 스위치 6개를 공식 설정에서 켬 (브랜치 `fix/1126-accuracy`)

- 각주 번호 스위치(`12713fc`, 기본값 끔 = 지금과 같은 글자):
  - `retrieval.context_footnote_marks` — 표 칸 값·이름 뒤에 한 칸 띄운 한 자리 숫자('3mm 2', 'Windows 10 Pro 4 5')를, 그 번호의 각주 줄('주2) …')이 보내는 근거의 같은 문서·절·소제목 청크에 있을 때만 '3mm (주2)'로 쓴다. 각주 줄이 없으면 숫자 그대로(값일 수 있다). 수량 낱말(최대·최소·약·x·in) 뒤 숫자, 커지지 않는 숫자 묶음, 'N in 1' 은 후보가 아니다. 청크·순서·인용은 그대로.
  - `retrieval.context_footnote_chars` — 0보다 크면 근거 쪽 표 행의 각주 번호 가운데 각주 줄이 근거에 없는 것을 같은 쪽·같은 표의 각주 줄로 행 뒤에 더한다(근거 묶음마다 이 글자 수까지, 같은 줄은 한 번).
  - 원인(실측, 실제 API 근거 순서로 프롬프트 재구성): 표 값 뒤 각주 숫자를 모델이 값의 일부로 읽거나 각주 조건을 놓쳤다(F25-06, F25-04, ext-complex-004·009, ext-spec-002).
  - 검증(실측, 오프라인): 끄면 재생 4종(333문항 × 3종, fresh30 실제 근거 순서 73회)이 모두 같다. 켜면 172/333 문항의 표 행 줄만 바뀌고 보낸 정답 쪽·상태·인용 변화 0, 토큰 +6(더하기 200자까지 +9)/문항. 바뀐 번호 114개를 PDF 쪽과 대조: 맞음 112, 틀림 0, 불분명 2(`laser_ko:p0623:007`·`:008`, 청크 만들기가 전원 행의 칸을 복사한 행). 테스트 470개 통과(끔, 켬, V1+켬, 더하기).
- 켠 설정(`configs/official.yaml`, 아래 실측의 V4와 같은 글자): `generation.budget_prompt.complete_answers: true`, `retrieval.context_match_literals: true`, `retrieval.context_table_cells: "labeled"`, `retrieval.context_row_continuation: true`, `retrieval.context_footnote_marks: true`, `retrieval.context_footnote_chars: 200`. A안 4개(`short_headers`, `minimal_no_context`, `context_tag_runs`, `context_scope_source_names`)는 끈 그대로.
- 실측(실제 API, 클라우드, 가이드 켬, 묶음마다 2회 실행, 문항별 두 번 중 낮은 점수, 한 채점 세션 2026-11-26 03:28 KST): V0 = `965ef1a`(`main` 과 같은 글자), V1 = 표 칸 labeled + 쪽 넘김 + 묶은 이름, V2 = V1 + 답 빠짐 줄이기, V4 = V2 + 각주 번호(이 브랜치 설정).

| 문항 묶음 | V0 | V1 | V2 | V4 | 문항당 토큰 V0 → V4 | V4 응답 P95 ms |
|---|---:|---:|---:|---:|---|---:|
| fresh30 (처음 보는 30) | 87.2 | 89.5 | 87.2 | **91.9** | 3,054 → 3,158 | 2,590 / 2,094 |
| 개발용 112 | 91.1 | 91.1 | 91.9 | **93.1** | 2,668 → 2,753 | 2,707 / 2,592 |
| 함정·사양행 31 | 90.8 | 95.8 | 96.3 | **97.3** | 1,864 → 1,937 | 1,875 / 1,661 |
| 처음 보는 추론형 30 (reason30) | 71.2 | 68.9 | 77.1 | **77.7** | 3,302 → 3,403 | 2,410 / 2,588 |

  - 문항별 V0 → V4: 오름 17, 내림 4. 오름: F25-09, F25-14, ext-spec-002, ext-spec-003, ext-howto-004, ext-model_diff-002, ext-model_diff-005, novel-1124-11, hd-partial-004, probe1125-T09, -T10, -T11, R26-11, R26-21, R26-22, R26-24, R26-28. 내림: F25-08(근거 없음 문항, 2회 중 1회만 그 회차 검색 순서가 바뀌어 '확인할 수 없음'을 답함 상태로 냄), ext-complex-004(2회 중 1회 A4에 '한 장씩' 각주를 잘못 붙임), R26-06, R26-10(2회 중 1회 일부 빠짐).
  - V2 → V4: F25-04·F25-06 0 → 1(각주 번호), R26-09 0.5 → 1.
  - 가장 느린 응답 5,170 ms(V4, 함정 31), 6초 넘는 응답 0.
  - 같은 실행도 채점 세션마다 움직인다(reason30 V0: 02:22 세션 65.3, 03:28 세션 71.2). 버전 비교는 한 세션 안에서만 한다.
  - 추가 실측(같은 조건, 04:23 KST 채점 세션): 새로 만든 처음 보는 추론형 30문항 B(`eval/reason30b_1126_questions.jsonl`)에서는 V0 68.3, V4 67.1 로 차이가 없다(문항별 오름 2: R26B-10, R26B-14 / 내림 2: R26B-02 한 회차가 다른 모델에도 된다고 답함, R26B-20 한 회차 거부). 문항당 토큰 3,930 → 4,031. 두 번 인용 쪽이 같은 문항 V0 26/30, V4 21/30. 즉 추론형에서의 이득은 reason30 의 +6.5 보다 작을 수 있다.
- 미해결: 답할 수 있는데 네 버전 모두 0점인 문항 F25-27, hd-false-003, R26-14(모두 거부), R26-17(거부하거나 '확인할 수 없음', 문자 입력 횟수 표가 근거에 안 들어옴). R26-27 은 네 버전 모두 문자 입력 횟수를 잘못 읽는다. 근거 없음 문항에 '확인할 수 없음'을 답함 상태로 내는 경우(F25-08 1회). 토큰 목표 2,000 은 미달(약 +3%).
- 다음: 병합 뒤 PC 공식 서버를 새 `main` 커밋으로 다시 켜고 확인한 다음 안중섭이 Preflight·제출. 추론형 오답 원인 분석과 새로 만든 처음 보는 추론형 30문항(reason30b)으로 다음 수정을 확인한다.

### 2026-11-26 — Claude (안중섭 요청) · 추론형 오답 원인 수정 스위치 7개(V5), 실제 API 확인 뒤 6개를 공식 설정에서 켬 + 처음 보는 어려운 15문항 (브랜치 `fix/1126-v5`, `2062e49` 위)

- 원인 분석(실측, 오프라인): V4 실제 API 근거 순서로 reason30·개발용 112·함정 31 의 남은 오답 요청을 다시 만들어 원인 13가지를 찾고, 반박 검토(처음 보는 158문항을 BM25 순서로 다시 만든 것 포함)에서 7개만 남겼다. 버린 것: 여러 질문 근거 늘리기(토큰이 늘고 5문항이 3,500 초과), 관련 모델 줄 원문 보이기(203문항 중 40개 요청이 바뀜), 가이드 모델 묶음 덧붙이기·답 빠짐 문구 좁히기·각주 본문 넣기(V4에서 고칠 문항 없음). 미룸: 조각 만들기가 표 칸 숫자를 각주로 바꾼 잉크젯 20쪽 한 행(`inkjet_ko:p0020:003`, 청크 다시 만들기·임베딩·팀 승인 필요).
- 스위치 7개(`56085e3`, 검토 반영 `0a60294`, 기본값 끔 = V4와 같은 글자):
  - `retrieval.context_follow_refs` — 고른 근거의 '…참조' 문장이 가리키는 절(제목 공백 뺀 4글자 이상, 절 경로 두 단계 이상), 또는 고른 근거의 상위 절 가운데 관련 모델 줄이 질문 모델을 빼는 절을 하나 더 넣는다(채움 자리 하나, 한도 그대로).
  - `retrieval.context_model_sections` — 단일 모델 질문(사양 질문 제외)에서 그 모델의 관련 모델 절·모델 묶음 절차가 근거에 없으면, 상위 근거와 같은 장에서 제목에 질문 낱말이 든 그 모델 전용 번호 절차 절 하나를 넣는다.
  - `retrieval.context_parallel_rows` — 같은 쪽·같은 절·같은 적용 모델에서 소제목만 다른 표(조건별 표)의 같은 행 이름 행을 앵커 행 바로 뒤에 넣는다(2개까지, 칸·채운 칸 셋 이상, 설정 메뉴 표 제외).
  - `retrieval.context_feature_note_scope` — 행 이름 칸이 각주 번호로 끝나고 그 행에 '주N) <기능> 모델(에)만 해당' 줄이 있으면, 그 행의 적용 모델을 같은 문서에서 제목에 그 기능 이름이 든 관련 모델 절들의 모델로 좁힌다(지금 자료에서는 `laser_ko:p0624:014`·`:015` 두 행). `docs/data_contract.md` 에 적었다.
  - `retrieval.context_group_tail_chars` — 절차 질문의 첫 근거에서, 보낸 모델 묶음 절차 조각 뒤에 이어지는 같은 쪽·절·모델 묶음 글 조각을 이 글자 수까지 더한다(설명서만).
  - `retrieval.context_match_tiebreak` — 근거 쪽에 더하는 청크의 점수가 같으면 근거에 이미 든 청크와 소제목·종류가 같은 것 먼저("subsection"). 기본 "position" = 지금 순서.
  - `retrieval.context_prereq_step` — 절 첫머리의 '…전에/먼저 …해야 합니다' 문장을 다음 번호 절차의 0단계로 한 번 더 쓴다. **끈 그대로**: 검토에서 자기 절차를 앞 단계로 가리키는 경우와 다른 모델의 절차 묶음에 붙는 경우가 나왔고, 효과를 오프라인으로 보일 수 없다.
- 검증(실측, 오프라인, API 호출 없음): 새 7개를 끄면 V4 와 같은 글자(V4 실제 근거 순서 203문항 × 2회, 처음 보는 158문항, 개발 333문항 × 가짜 답 3종 + fresh30 실제 근거 순서 73회, reason30b 30문항 × 2회 모두 바뀐 요청 0). 13개 모두 끄면 `main` 과 같은 글자. 6개를 켜면 바뀐 요청 12/203, 정답 쪽 늘어남 3(R26-01, R26-14, R26-17), 줄어듦 0, 상태 변화 0, 입력 글자 +0.15%. 처음 보는 reason30b 0/30, max15 0/15. 테스트 498개 통과(지금 설정, 13개 모두 끔, 6개 켬, 7개 켬). 구현 1회 → 독립 검토 3회(근거 고르기, 근거 내용, 범위·끔 같음·테스트) → 고침 1회(모델 묶음 절차가 이미 있으면 모델 전용 절을 넣지 않음 등).
- 켠 설정(`configs/official.yaml`, 아래 실측의 V5 `088f5f5` 와 같은 글자): `context_follow_refs: true`, `context_model_sections: true`, `context_parallel_rows: true`, `context_feature_note_scope: true`, `context_group_tail_chars: 600`, `context_match_tiebreak: "subsection"`. `context_prereq_step` 은 끔.
- 새 문항 세트 `eval/max15_1126_questions.jsonl`(처음 보는 어려운 15문항, 대상 10개 모델만). 작성·검증 에이전트가 만든 30개 가운데 대상 밖 모델을 묻는 15개는 뺐다(과제 범위 밖). reason30b 에도 대상 밖 모델만 묻는 문항이 2개 있다(R26B-10, R26B-25).
- 실측(실제 API, 클라우드, 가이드 켬, 2회 실행, 문항별 두 번 중 낮은 점수, 한 채점 세션 2026-11-26 06:35 KST. V0·V4 의 개발용·함정·reason30 은 03:28 의 실행을 이 세션에서 다시 채점. API 실패·재시도 0):

| 문항 묶음 | V0 (`main` 글자) | V4 (PR #39) | V5 (이 브랜치) | 문항당 토큰 V4 → V5 | V5 응답 P95 ms |
|---|---:|---:|---:|---|---:|
| 개발용 112 | 90.0 | 91.6 | **92.2** | 2,753 → 2,757 | 2,497 / 2,674 |
| 함정·사양행 31 | 90.8 | 96.8 | **100.0** | 1,938 → 1,947 | 1,612 / 1,602 |
| 처음 보는 추론형 30 (reason30) | 69.4 | **75.9** | 74.1 | 3,405 → 3,409 | 2,402 / 2,258 |
| 처음 보는 어려운 15 (max15, 새로) | 52.3 | 55.7 | 62.5 | 4,130 → 4,114 | 3,511 / 3,858 |

  - V5 스위치가 이 실행에서 요청을 바꾼 문항(실제 근거 순서로 다시 만들어 확인), V4 → V5: ext-howto-003 0.65 → 1, probe1125-T09 0.3 → 1, -T10 0.85 → 1, R26-10 0.5 → 1, R26-27 0.5 → 1. 같음: ext-spec-003·L11·L14·R26-09(모두 1), R26-01(0, 인쇄면 방향을 여전히 아래로 안내), R26-14(0, 여전히 거부), R26-17(0, 거부 대신 틀린 입력 횟수로 답함 — 위의 조각 만들기 오류를 고쳐야 한다). 내림 0.
  - 나머지 점수 차이는 요청 글자가 같은데 생긴 회차 차이다: 개발용 오름 4·내림 4, reason30 내림 2(R26-07 은 V4 1회차와 같은 근거 순서에서도 V5 두 회 모두 정렬 순서를 바꿔 답함, R26-11 한 회차 버튼 이름 틀림), max15 오름 2. max15 의 V4 → V5 +6.8 은 요청이 0/15 바뀌었으므로 V5 효과가 아니다. 15~30문항 묶음은 회차 차이만으로 몇 점씩 움직인다.
  - 처음 보는 세트에서 V4 와 V0: max15 52.3 → 55.7(문항별 오름 2, 내림 1), reason30b(04:23 세션) 68.3 → 67.1. V4·V5 의 이득은 주로 수정 동기가 된 문항 묶음에서 나오고, 처음 보는 세트에서는 거의 같다(나빠지지는 않음).
  - 5초 넘는 응답 0.
- 미해결: R26-01·R26-14(근거가 있어도 덫 답·거부), R26-17(조각 만들기 오류, 미룸), F25-27, hd-false-003. `context_prereq_step` 보완안은 검토 scratch 에만 있다(미적용). 토큰 목표 2,000 미달.
- 다음: 병합하면 PC 공식 서버를 새 `main` 커밋으로 다시 켜고 확인한 뒤 안중섭이 Preflight·제출. 대상 모델만 묻는 처음 보는 어려운 15문항을 더 만들어(진행 중) 11/27(MAXIMUM) 전에 확인한다.

### 2026-11-26 — Claude (조영우 요청) · 보낼 근거 수 한도 스위치 실험 (코드는 로컬 브랜치 `exp/1126-context-limits` 에만 있음, PR 아님)

- 변경: `retrieval.budget_context_limits`(키 multi·procedure·spec·other, 1~context_k 정수). 비우면 지금 값(8·6·4·5)이라 `main` 과 같은 동작. `configs/official.yaml` 에 `{}` 로 추가, 값 검사 추가. 테스트 498개 통과.
- 원인 분석(실측, 로컬 실제 API, V5 `3cc100c`, 처음 보는 55문항 = reason30b 30 + max15 15 + Codex heldout30 중 브로슈어 아닌 10, 2회): 남은 오답 22개 중 대부분이 반쪽 점수(답 일부 빠짐). 정답 쪽이 검색 15위 안에 있는데 보낸 근거 8개(절차 6개) 밖(9~14위)이라 빠진 경우가 많았다.
- 실측(블라인드 채점, Sonnet 채점 에이전트, 2회 중 낮은 점수, 새 답만 따로 채점해 채점 세션이 다를 수 있음):

| 설정 | 55문항 | reason30b | max15 | held10 | 문항당 토큰 |
|---|---:|---:|---:|---:|---:|
| V5 | 75.5 | 71.7 | 70.0 | 95.0 | 3,899 |
| L10 (multi 10·procedure 8) | 77.3 | 76.7 | 66.7 | 95.0 | 4,595 (+18%) |
| L12 (multi 12·procedure 10) | 80.0 | 78.3 | 70.0 | 100.0 | 5,286 (+36%) |

  - fresh30+reason30 토큰(채점 안 함): V5 3,172/3,413 → L10 3,574/3,981 (+13%/+17%).
  - 근거 1개당 입력 약 365토큰(회귀 추정). L12 에서 `context_match_chars` 를 120·0 으로 줄여도 5,162·5,046 토큰이라 토큰 유지가 안 된다.
  - Day-3 토큰 중앙값 193,260(2회 합), 우리 약 175k(+0.48). 토큰 +30% 면 중앙값 위로 올라가 −15×log₂(T/M) ≈ −4 로 추정(제안, 미검증) → 정확도 이득과 비슷해 순이득이 거의 없다.
- 미해결: 문항 수가 적어 ±3점 정도는 회차·채점 차이일 수 있다. 토큰 유지로 정확도를 올리는 다른 방법은 아직 없음.

### 2026-11-26 — Claude (조영우 요청) · 비교 질문의 '모델 목록에 없음' 표시에 다른 근거 번호 붙이기 스위치 (PR 브랜치 `fix/1126-scope-crossref`, 공식 설정에서 켬)

- 원인(실측, 오프라인 프롬프트 재구성): H26-04(DCP-T530DW 수동 급지 슬롯 vs DCP-T835DW 다용도 용지함)에서 근거 2(수동 급지 슬롯 행)에 붙은 "모델 목록에 없음: DCP-T835DW"를 모델이 '미지원'으로 읽고, 같은 답에서 80매라고도 써 모순. 두 행은 서로 다른 표(p459 사양표, p61 용지함 용량)라 '같은 표' 규칙으로는 못 잡는다.
- 변경: `generation.budget_prompt.scope_crossref`(끄면 지금과 같은 글자). 공식 설정에서 `true` 로 켰다. 켜면 한 근거의 목록에 없는 모델이 다른 근거의 명시 모델 목록에 있을 때 "— <모델>이(가) 명시된 다른 근거: N(질문 기능과 같은 행·절일 때만 그 근거를 씀)"을 붙인다. 실험용으로 `BRAG_OFFICIAL_GENERATION` 이 `budget_prompt` 의 키 일부만 덮어쓸 수 있게 했다. 테스트 1개 추가, 499개 통과.
- 영향(실측, 오프라인): 공개·확장·함정·처음 보는 문항 298개 중 프롬프트가 바뀐 문항 23개(8%).
- 실측(실제 API, 바뀐 23문항 × 끔·켬 × 2회, 같은 블라인드 채점 한 번, 2회 중 낮은 점수): 끔 82.6 → 켬 84.8. 바뀐 문항 H26-04 0 → 1(두 회 모두), ext-model_diff-002 1 → 0.5(한 회차 '한 번에 한 가지 크기만 적재' 누락, 표시와 무관한 회차 차이로 보임). 함정 문항(ext-model_diff-007, probe1125-T04 등) 변화 없음. 토큰 바뀐 문항 +2.5%(3,336 → 3,420), 전체로는 약 +0.2%(추정).
- 해석: 진짜 오류 하나를 고치지만 전체 효과는 작다(약 300문항 중 1문항).
- PR #43(V6 근거 더하기)과는 독립(프롬프트 끝 표시만 바꿈). 둘 다 켠 조합은 실측하지 않았다(미실행).
- 다음: 리뷰 1명 → 1차 제출(V5) 기록 뒤 병합 → PC 서버 pull·재시작 → 사전 테스트 → 2차 제출.
### 2026-11-26 — Claude (안중섭 요청, 양성용 리뷰 P1 반영) · 각주 출처 청크 ID를 보낸 근거 기록·인용에 넣음, 모델 입력은 그대로 (브랜치 `fix/1126-footnote-ids`, `3cc100c` 위)

- 배경(리뷰 P1, PR #40 병합 뒤): 공식 설정에서 켠 `retrieval.context_footnote_chars: 200` 은 표 행 뒤에 같은 쪽·같은 표의 다른 청크에서 각주 줄('주N) …')을 가져와 생성 모델에 보낸다. 그런데 그 청크 ID가 `context_chunk_ids`·`citation_chunk_ids`·trace 의 `generation_context_chunk_ids` 어디에도 없었다(합성 재현: 행 `laser_ko:p0100:004` 뒤의 '주2) 조건 나'는 `laser_ko:p0100:007` 의 글). 표 직답 확인 호출(`spec_row_first`)과 청크 글 그대로인 표 행 근거(표 사실)도 같은 함수(`table_row_text`)로 줄을 더하면서 행 ID만 남겼다.
- 내용(쉽게: "보낸 글의 주인 청크를 기록과 인용 목록에 적는다. 보내는 글은 한 글자도 안 바꾼다"):
  - `context_footnotes()` 는 예전과 같은 값((번호, 더할 각주 줄) 두 칸)을 돌려주되, 결과(`FootnoteNotes`, dict)의 `sources` 에 더한 줄마다 그 줄을 준 청크 ID를 같은 순서로 둔다.
  - `render_members()` 는 같은 각주 줄을 한 번만 쓰는 정리 뒤에 실제로 쓴 더한 줄의 출처만 모은다(`note_sources`). `footnote_sources()` 는 쓴 순서(행 → 줄)로 한 번씩, 행 자신·이미 근거 묶음에 든 청크는 뺀다.
  - `render_page_context()`: 다른 청크의 각주 줄을 실제로 썼을 때만 `footnote_chunk_ids` 를 붙이고 `citation_chunk_ids` 뒤에 그 ID를 더한다. 안 썼으면 키·값이 전과 똑같다. `context_chunk_ids` 와 글은 그대로다.
  - `table_row_text_with_sources()` 를 더했다(`table_row_text()` 는 글만 돌려준다). 표 사실 근거와 `spec_row_first` 가 쓴다. `spec_row_first` 는 출처가 있으면 `row_context` 의 `citation_chunk_ids`(행 다음)·`footnote_chunk_ids` 와 그 경로의 trace `context_chunk_ids`·`citation_chunk_ids`(`[[행, *출처]]`)에 넣는다. 확인 호출에 보내는 글은 그대로다.
  - `_generate_grounded()`: `generation_context_chunk_ids` 의 칸에 출처가 있으면 `chunk_ids` 뒤에 넣고 `footnote_chunk_ids` 를 따로 적는다. 없으면 전과 같은 모양이다(`_sent_context_ids`).
  - 인용 규칙(코드 주석, `docs/data_contract.md` 3.1, 테스트에 적음): 다른 청크에서 더한 각주 줄은 보낸 근거다 → (1) 보낸 근거 기록에 넣고 (2) 같은 근거의 보조 인용으로 쓸 수 있다. 출처는 늘 그 행과 같은 문서·PDF 쪽이고 그 행이 인용 목록에서 먼저 나오므로, 공식 응답 evidence(문서·쪽 중복 제거, 앞 5개)와 `evidence_first` 순위는 그대로다. 답변의 내부 `citations` 목록에만 같은 쪽 청크가 하나 더 붙는다.
- 변경 파일: `src/brag/context_builder.py`, `src/brag/official_pipeline.py`, `tests/test_fix26_fnids.py`(새로, 13개), `tests/test_fix26_fnmarks.py`('인용 목록 그대로'를 기대하던 2곳을 새 규칙으로), `docs/data_contract.md`(3.1), `AI_WORKLOG.md`
- 검증(실측, 오프라인, 실제 API 호출 없음):
  - 단위 테스트: 고치기 전 498개 통과 → 고친 뒤 511개 통과.
  - 새 테스트가 되돌림을 잡는지: 고친 곳 5군데(묶음 인용·trace 기록·표 직답·쓴 줄 모으기·같은 줄 정리)를 하나씩 되돌린 복사본에서 매번 1~7개가 실패했다.
  - 공식 응답 테스트는 `app/team_agent_api._build_response` 를 그대로 불러, 각주 출처 인용을 넣은 것과 뺀 것의 evidence(5쪽)가 같음을 확인했다(각주 근거가 첫 근거일 때·6번째라 한도 밖일 때). `_evidence_first` 도 같다.
  - 모델 입력 같음: `acc26/v6/cov_all.sh`(V5·V4 실제 API 실행 7묶음의 근거 순서 2회씩 + BM25만 쓴 자연 순서, 질문 파일 12개)로 26개 결과 파일·1,049 문항-실행의 요청 해시(instructions+input)를 비교: 바뀐 것 0. 기준 `base_v5` 는 고치기 전 `3cc100c` 복사본으로 새로 돌린 결과와 모든 칸이 같아(0/1,049) 그대로 기준으로 썼다. 보낸 정답 쪽 수 등 다른 칸도 바뀐 것 0.
  - 같은 실행에서 각주 출처가 붙는 근거: 50개(50 문항-실행, 고유 (문항, 행, 출처) 24개, 모두 쪽 묶음 경로). 표 사실 근거 경로 26회·표 직답 확인 호출 21회에는 출처가 붙은 경우가 0이었다. reason30b·max15·max15b 는 0. 출처가 다른 쪽인 경우 0, 이미 묶음에 있던 경우 0, 같은 줄 정리로 빠진 경우 0(말뭉치 전체에서 같은 쪽 두 표에 같은 각주 줄이 있는 쪽은 잉크젯 462쪽 하나). 실제 `_build_response` 로 각주 출처 인용을 넣고 뺀 evidence 비교 100회(전부 인용·그 근거만 인용) 다름 0, `_evidence_first` 다름 0.
  - 예(ID만): (R26-08, `inkjet_ko:p0461:014`, `inkjet_ko:p0461:015`), (ext-spec-002, `inkjet_ko:p0464:003`, `inkjet_ko:p0464:004`), (probe1125-L10, `laser_ko:p0625:007`, `laser_ko:p0625:012`). 세 쌍 모두 행 칸의 각주 번호와 출처 조각의 각주 줄 번호가 맞고 같은 쪽·같은 절·소제목이다.
- 미해결:
  - 다른 청크의 짧은 글을 행 줄에 쓰는 곳이 두 곳 더 있다(이번에 고치지 않음, 같은 실행 실측): 표 칸 열 이름(`context_table_cells: "labeled"`, 머리글 행 청크: 지금 자료에서는 모두 같은 쪽이지만 코드는 앞 3쪽까지 찾는다) — 근거 밖 머리글의 열 이름을 쓴 행 90회(고유 30행, 37 문항-실행, 모두 같은 쪽). 쪽 넘김 행 표시(`context_row_continuation`, 앞쪽 행의 행 이름·값 없는 모델 묶음) — 앞쪽 행이 근거 밖인 경우 216회(188 문항-실행, 고유 21쌍. 그 가운데 행 이름을 쓴 것 187회 = 161 문항-실행·고유 15쌍, 모델 묶음을 옮긴 것 62회). 앞쪽 행을 인용하면 공식 evidence 쪽이 바뀔 수 있어 팀이 따로 정해야 한다.
  - 표 직답 확인이 실패해 일반 경로로 넘어가면, 그 확인 호출에 보낸 행(과 각주 출처)은 trace 에 따로 남지 않는다(전부터 그랬다).
  - 실제 API 는 돌리지 않았다. 모델 입력이 같으므로 답은 바뀌지 않는다고 본다(추정). 내부 `citations` 와 채점표 `cited_pages` 에는 같은 쪽 청크가 하나 더 보일 수 있다.
- 다음: 양성용 재리뷰. 열 이름(같은 쪽 머리글)과 쪽 넘김 표시(앞쪽 행)의 출처 기록을 같은 규칙으로 넣을지 정한다.

### 2026-11-26 — Claude (워크플로 요청) · 근거 수 늘리기 A안: 긴 질문에서 한도 때문에 남긴 후보를 2개까지 더 보내는 스위치 3개, 기본값 끔 (브랜치 `fix/1126-cov-a`, `d3bb385` 위)

- 원인 분석(실측, 오프라인, 공개 세트만): 검색 순위에는 있는데 보내지 않은 정답 쪽은 질문이 길 때(모델명을 뺀 묻는 낱말 12개 이상) 몰려 있다. 제목·낱말 신호만으로는 어느 후보가 정답 쪽인지 잘 가려지지 않아(남긴 후보 가운데 정답 비율 약 1~12%), 긴 질문에만 개수를 조금 늘리는 쪽을 골랐다.
- 스위치 3개(`configs/official.yaml` `retrieval`, 기본값 = 지금과 같은 글자):
  - `context_budget_extra`(기본 0) — 0 보다 크면 긴 질문에서 근거 고르기(`_budget_context_indices`)가 한도 때문에 남긴 후보를 같은 낱말 채움 점수로 이어서 이 수까지 더 보낸다. 고른 근거는 빼거나 바꾸지 않고(번호·순서 그대로) 그 뒤에 붙인다.
  - `context_budget_extra_min_words`(기본 12) — 묻는 낱말 수 하한.
  - `context_budget_extra_chars`(기본 0) — 0 보다 크면 더한 근거만 중심 청크·범위 안내·각주·질문 낱말이 든 같은 쪽 청크로 이 글자 수 안에서 보낸다(`context_builder.trim_page_context`, 가이드 쪽은 그대로).
- 변경 파일: `src/brag/official_pipeline.py`(`_budget_fill_signals` 로 기존 계산을 그대로 떼어 냄, `_budget_extra_indices`, 설정 검사), `src/brag/context_builder.py`(`trim_page_context`), `configs/official.yaml`, `tests/test_cov26_budget_extra.py`(새 테스트 10개).
- 검증(실측, 오프라인, API 호출 없음):
  - 테스트: 끈 설정 `Ran 508 tests ... OK`, 켠 설정(`{"context_budget_extra": 2, "context_budget_extra_min_words": 12, "context_budget_extra_chars": 150}` 과 `…250}`) 모두 `Ran 508 tests ... OK`.
  - 끔 = 같은 글자: V5 기준(base_v5)과 비교해 19줄(세트 × 실제 근거 순서/BM25 순서) 모두 바뀐 요청 0, 글자 +0.0%.
  - 켬(위 값, 글자 150) 근거 쪽 보냄 비율(실제 근거 순서 / BM25 순서), 기준 → 켬, 입력 글자 증가: reason30 68.2 → 75.3 / 64.7 → 70.6(+13.2% / +11.8%), max15 69.8 → 74.1 / 62.1 → 69.0(+13.8% / +12.0%), max15b 68.9 → 68.9 / 68.9 → 73.3(+13.5% / +13.2%), reason30b 58.2 → 62.7 / 58.2 → 60.9(+13.9% / +15.0%), 개발용 112 97.0 → 97.7 / 92.4 → 92.4(+3.1% / +3.8%), 함정 31 그대로(+0.0%), fresh30 그대로(+1.5% / +1.1%), 어려운 20(BM25) 그대로(+13.4%), 변형 118(BM25) 87.5 → 88.9(+5.6%). 정답 쪽 줄어듦 0, 상태 변화 0(모든 줄).
  - 글자 250 은 보냄 비율이 같고 글자가 1~2%p 더 든다(reason30 +14.5% / +13.2%, reason30b +15.5% / +16.5%). 글자 1(중심 청크만)도 보냄 비율이 같고 reason30 +12.3% / +10.7%. 150 은 살펴본 도움 문항(R26-02·R26-15·R26-18)에서 필요한 청크를 250 과 똑같이 남기고 덜 맞는 청크 하나씩만 뺐다.
  - 다른 값도 쟀다(더 많이 늘리면 글자가 +18~35%): 3개·자르기 없음 reason30 77.6(+32.4%), 3개·글자 1 reason30 77.6(+18.1%), 3개·하한 14·글자 250 reason30 74.1(+17.9%).
  - 바뀐 요청 살펴보기(공개 세트 22개, 실제 근거 순서 1회차): 도움 5(R26-02, R26-15, R26-18, R26-26, hd-procedure-003 — 정답 쪽이 새로 들어감), 영향 없음 15, 약한 방해 2(R26-09, R26-24 — 비슷하지만 다른 기능의 절차·암호 쪽이 들어감).
- 미해결: 답 품질은 재지 않았다(API 미실행). 실제 근거 순서는 실제 실행이 인용한 쪽이 앞에 오는 순서라 켬 효과가 부풀 수 있다. 짧게 보낸 근거도 그 쪽을 보낸 것으로 세므로 필요한 청크가 잘렸을 수 있다. 다른 모델·같은 말 다른 뜻 쪽이 섞일 수 있다. 어려운 세트 입력 글자 +12~15%. 긴 질문 하한이 어려운 세트 문항 대부분에서 걸린다.
- 다음: 공식 설정은 끈 그대로 둔다. 켜려면 `{"context_budget_extra": 2, "context_budget_extra_min_words": 12, "context_budget_extra_chars": 150}` 을 reason30·max15·개발용 112 에서 실제 API 한 채점 세션 A/B(끔 vs 켬)로 점수·토큰을 먼저 확인한다(제안).

### 2026-11-26 — Claude (안중섭 요청) · 근거 수 늘리기 A안만 V5 위에 통합 + 검토 반영(질문 모델이 없는 원문 명시 범위 후보는 더하지 않음), 공식 설정은 끈 그대로 (브랜치 `fix/1126-coverage`, `d3bb385` 위) + 켠 시험 브랜치 `test/1126-coverage-on`(병합하지 않음)

- 결정(판정 검토 결과를 따름): 근거 수 늘리기 세 안(A `fix/1126-cov-a`, B `fix/1126-cov-b`, C `fix/1126-cov-c`) 가운데 A안만 넣는다. B안은 A안과 같은 단계(근거 고르기의 낱말 채움)를 바꾸므로 함께 쌓지 않고, C안은 A안 위에서 쟀을 때 더해지는 것이 없었다(판정 검토의 오프라인 실측, 이번에 다시 재지 않음). B·C 브랜치는 그대로 두고 넣지 않는다.
- 작업 내용 1 — 통합(`31867f2`): `fix/1126-cov-a` 의 커밋 2개(`c27b242` 코드·설정·테스트·기록, `8e6f446` 그 기록의 숫자를 글자 150 기준으로 고침)를 그대로 가져왔다. `fix/1126-cov-a` 가 `d3bb385`(V5, 지금 `fix/1126-v5`·`origin/fix/1126-v5` 끝) 바로 위라 빨리 감기(fast-forward)로 같은 커밋을 썼다. 충돌·손 병합은 없다. 스위치 3개의 뜻은 바로 위 A안 기록에 있다.
- 작업 내용 2 — 검토 반영(이 기록을 고친 커밋): 적대 검토가, 켠 값에서 더한 근거 약 5개 중 1개(공개 세트 310개 중 62개)는 적용 모델이 원문에 명시됐는데 질문 모델이 하나도 없는 쪽(다른 모델 전용 절차·설정표)이고 그중 정답 쪽은 0개라고 짚었다(검토 실측, 이번에 검토 도구를 다시 돌려 같은 숫자를 확인). 이런 쪽이 엉뚱한 모델의 절차와 새 '모델 목록에 없음' 줄의 주된 원인이었다. 근거 고르기에는 모델 범위 단계가 있는데, 더하기 단계(`_budget_extra_indices`)는 낱말 겹침만 보고 모델을 보지 않았다.
  - `src/brag/official_pipeline.py`: `_excludes_asked_models` 추가(근거 중심 청크의 범위 출처가 `EXPLICIT_MODEL_SOURCES` 이고 적용 모델에 질문 모델이 하나도 없으면 참). `_budget_extra_indices(question, contexts, selected, models)` 는 그런 후보를 빼고 남은 후보로 한도까지 채운다. `_generate_grounded` 가 질문 모델(`found["targets"]`)을 넘긴다. 질문 모델이 없거나 범위가 문서 기본값·미확인이면 거르지 않는다. 문항·쪽 번호와 상관없는 일반 규칙이다. 스위치를 끈 기본값(0)에서는 이 함수가 맨 앞에서 빈 목록을 돌려주므로 글자가 그대로다.
  - `configs/official.yaml`: `context_budget_extra` 주석에 위 규칙 한 줄(값은 그대로 0).
  - `tests/test_cov26_budget_extra.py`: 테스트 5개 추가(다른 모델 명시 범위 후보는 건너뛰고 2개를 채움 — 범위 출처 4가지, 같은 모델·문서 기본값 범위는 그대로 더함, 질문 모델 하나라도 범위에 있으면 그대로·질문 모델이 없으면 거르지 않음, `anchor_*` 키가 없으면 근거 자체 범위로 판단, 파이프라인에서 실제로 건너뜀). 가드를 빼고 돌리면 새 테스트 2개(하위 검사 5개)가 실패한다.
  - 공식 설정(`configs/official.yaml`)은 `context_budget_extra: 0`(끔), `context_budget_extra_min_words: 12`, `context_budget_extra_chars: 0` 그대로다. 그래서 이 브랜치의 공식 답변은 V5 와 같은 글자를 보낸다.
  - 시험 브랜치 `test/1126-coverage-on`: 가드가 든 이 브랜치 끝 위에 같은 설정 커밋(`configs/official.yaml` 의 `context_budget_extra` 0 → 2, `context_budget_extra_chars` 0 → 150 만, 주석 "(실제 API 비교용, 병합하지 않음)")을 다시 얹었다. 가드 전 끝(`826b8da`)은 버렸다(푸시한 적 없음).
- 검증(실측, 오프라인, API 호출 없음. 실제 API 미실행):
  - 테스트: `fix/1126-coverage` `Ran 513 tests ... OK`. 같은 브랜치에 켠 값을 `BRAG_OFFICIAL_RETRIEVAL='{"context_budget_extra": 2, "context_budget_extra_min_words": 12, "context_budget_extra_chars": 150}'` 로 줘도 `Ran 513 tests ... OK`. `test/1126-coverage-on` 은 513개 중 512개 통과, 실패 1개(`DefaultsAreOff.test_official_config_keeps_the_switch_off`)는 공식 설정이 끈 값인지 지키는 검사라 이 브랜치에서는 일부러 실패한다.
  - 끔 = 같은 글자(가드를 넣은 뒤 다시 잼): `cov_all.sh`(검토용 측정 도구, scratch)를 이 브랜치에 돌려 V5 기준(base_v5)과 비교했다. 19줄(세트 × 실제 근거 순서 r1·r2 / BM25 순서) 모두 바뀐 요청 0, 입력 글자 +0.0%. 문항×회차 기록 1,049개가 기준과 모두 같다.
  - 켠 값(가드 뒤 = `test/1126-coverage-on` 설정), 보낸 근거의 정답 쪽 비율(실제 근거 순서 / BM25 순서), 기준 → 켬, 괄호는 가드 전과 다를 때만: reason30 68.2 → 75.3 / 64.7 → 71.8(70.6), max15 69.8 → 74.1 / 62.1 → 69.0, max15b 68.9 → 71.1(68.9) / 68.9 → 73.3, reason30b 58.2 → 62.7 / 58.2 → 60.9, 개발용 112 97.0 → 97.7 / 92.4 → 92.4, 변형 118(BM25) 87.5 → 88.9, 함정 31·fresh30·어려운 20·heldout 40·extended 50·additional 32 그대로. 정답 쪽 줄어듦 0(모든 줄, 블라인드 포함). 이 구현은 검토가 scratch 에서 시험한 가드(g1)와 문항×회차 기록 1,049개가 모두 같다. `test/1126-coverage-on` 트리로 다시 잰 표도 같다.
  - 입력 글자(근거 글, 지시문 빼고) 증가, 가드 뒤(괄호 = 가드 전): reason30 +12.6% / +10.8%(+13.2 / +11.8), reason30b +13.2% / +14.8%(+13.9 / +15.0), max15 +13.6% / +11.9%(+13.8 / +12.0), max15b +13.8% / +12.3%(+13.5 / +13.2), 어려운 20 +11.5%(+13.4), 개발용 112 +2.8% / +3.4%(+3.1 / +3.8), fresh30 +0.9% / +1.1%(+1.5 / +1.1), 변형 118 +4.9%(+5.6), additional 32 +1.8%, 함정 31·heldout 40·extended 50 +0.0%.
  - 근거가 더 붙은 문항: reason30 19/30, reason30b 실제 근거 순서 회차마다 27/30(가드 전 28)·BM25 순서 28/30, max15 14/15, max15b 14/15, 어려운 20 14/20, 개발용 112 회차마다 16/112, fresh30 2/30, 변형 118 28/118, additional 32 2/32, 함정 31 0. 더한 근거 수는 reason30b 만 거르고 남은 후보가 모자라 회차마다 56 → 53개(BM25 순서 56 → 55개)이고, 나머지 세트는 가드 전과 같다(붙으면 2개). 한 문항에서 가장 많이 늘어난 글자는 세트마다 약 760~2,000자다(R26-21 +1,630 실제 근거 순서, var-hd-condition-004-1 +1,925 BM25 순서 등).
  - 공개 세트 해악 조사(검토 도구 xinspect·pdump·census 를 이 브랜치에 다시 돌림. 공개 세트만, 바뀐 요청 155 문항×회차, 더한 근거 310개): 다른 모델 명시 범위 쪽 62 → 0개, 정답 쪽 20 → 21개, 더한 근거가 만든 새 '모델 목록에 없음' 줄 32줄(16가지) → 6줄(2가지: R26-12, R26-21 — 둘 다 두 모델을 묻는 질문에서 한 모델만 빠진 행이라 검토도 해롭지 않다고 봄). 질문한 기능을 지원하지 않는다는 잘못된 답으로 이끌 수 있던 hd-condition-001(개발용 112·어려운 20, BM25 순서)의 줄은 없어졌다. 검토가 꼽은 약한 방해 5문항 가운데 R26-09·R26-17·hd-condition-004·hd-partial-003 에서는 다른 모델 명시 범위 쪽이 적어도 한 순서에서 빠졌고, R26-24 는 더한 근거가 그대로다(문서 기본값 범위). 대신 들어온 쪽(더한 근거가 바뀐 52 문항×회차)은 질문 모델이 든 범위이거나 문서 기본값·미확인 범위 쪽이다(새 정답 쪽 1개, R26-02 BM25 순서). 남은 약한 방해 수는 요청을 다시 다 읽지 않아 모른다(미확인).
- 지난 기록 정정(검토 지적을 실측으로 확인):
  - 바로 위 A안 기록의 '약한 방해 2'와 이 기록 처음 판의 '모델 목록에 없음' 횟수(판정 기록을 옮긴 것)는 적게 센 것이다. 가드 전 실측: 공개 세트 바뀐 요청 155 문항×회차에 새 줄 32줄(16가지)이 붙었고, 그중 hd-condition-001 의 줄은 질문 모델이 그 기능을 지원하지 않는다는 잘못된 답으로 이끌 수 있었다. 끝까지 읽은 요청에서 약한 방해는 적어도 5개다(R26-09, R26-17, R26-24, hd-partial-003, hd-condition-004, 검토 실측).
  - '상태 변화 0'은 안전의 근거가 아니다. 오프라인 가짜 응답은 늘 근거 없음(no_evidence)을 돌려주므로, 더한 근거가 붙은 문항×회차(가드 전 323개, 뒤 321개)는 모두 no_evidence 이고 상태가 바뀔 수 없다(실측).
  - '실제 근거 순서'도 V5 가 실제로 보낸 것을 그대로 재현하지 않는다. `evidence_first_ranking: true` 라 기록된 final_ranking 은 답이 인용한 쪽을 앞으로 옮긴 뒤의 순서이고(검토 실측: reason30 1회차에서 인용한 답 24개 모두 final_ranking 앞머리 = 인용 쪽 순서), 실제 실행은 generation_context_chunk_ids 를 남기지 않았다. 그래서 기준도 V5 가 실제로 보낸 것과 다를 수 있고, 두 순서 모두 대신 재는 값이다. 확인(실측): 공개 세트 실제 근거 순서에서 켬으로 새로 보낸 정답 쪽 14개(reason30·개발용 112, 두 회차 합) 가운데 실제 실행이 인용한 쪽은 0개라, 이 순서 때문에 부푼 이득은 아니다.
  - 글자 150 을 고를 때(A안 기록) 블라인드 세트 reason30b 숫자도 썼다(250 이면 reason30b +15.5% / +16.5%). 이번 가드의 채우는 방식(g1, 안 채우는 g2 대신)도 검토가 블라인드 숫자를 포함한 표로 견주어 고른 것이다(블라인드 문항 내용은 보지 않음). 그래서 블라인드 세트의 보냄 비율·글자 숫자는 더 이상 고르기와 무관한 값이 아니다. 가드 뒤 reason30b BM25 순서 글자는 +14.8%(가드 전 +15.0%)로 기준선 15%에 가깝다.
- 미해결(실제 API 로 아직 확인하지 않음):
  - 답 품질은 재지 않았다. 더한 근거 대부분은 정답 쪽이 아니다(공개 세트 310개 중 21개). A/B 에서 거부·부분 답·인용 정확도(정답 아닌 더한 근거를 인용하는지)와 5쪽 인용 한도를 본다.
  - 남은 새 '모델 목록에 없음' 6줄(R26-12, R26-21). 질문 모델 범위나 문서 기본값 범위인, 비슷하지만 다른 기능의 쪽(예: R26-24)은 이 가드로 걸러지지 않는다.
  - 규격 질문도 한도 4개를 넘겨 더한다(R26-13, F25-11 등. 가드가 R26-13 의 MFC 설정표는 뺐다). 규격 질문(`_is_spec_question`)에서 더하지 않는 안은 공개 세트에서 R26-15(정답 p441, 실제 근거 순서)·var-hd-condition-002-2(정답 p61)의 이득을 잃어 넣지 않았다(규격 질문의 더한 근거 48개 중 정답 쪽 3개, 실측). 제안으로 남긴다.
  - 링크 목록('•' 줄)만 있는 더한 근거가 공개 세트 310개 중 25개(정답 쪽 0)로 토큰만 쓴다. 빼는 안은 내용이 든 글머리 '•' 목록과 가려야 해서 넣지 않았다(제안).
  - 150자 자르기가 같은 쪽의 각주·범위 안내 덩어리를 뺀 더한 근거가 310개 중 9개다(정답 쪽 0. 예: 잉크젯 p459·p461(사양), 잉크젯 p64, 레이저 p578). 위험은 낮지만 알아 둔다.
  - 긴 질문 기준이 낱말 수(12개 이상)라 길기만 한 쉬운 질문에도 붙는다(개발용 112 회차마다 16문항, 주로 hd-*). A/B 에서 개발용 112 의 hd-* 점수를 본다.
  - B·C 안을 나중에 넣으면 `_validate_retrieval_config` 와 `configs/official.yaml` 의 같은 자리에서 충돌한다. 넣는다면 끔 = 같은 글자를 다시 증명한다.
- 다음(제안):
  - 공식 설정은 끈 그대로 둔다(이 브랜치는 병합해도 V5 와 같은 글자). 한 채점 세션 안에서 실제 API A/B(V5 = 이 브랜치 그대로 vs 켬)를 reason30·개발용 112·함정 31 에서 돌린다. 켠 쪽은 가드가 든 지금 설정이다: `fix/1126-coverage` 에 `BRAG_OFFICIAL_RETRIEVAL='{"context_budget_extra": 2, "context_budget_extra_min_words": 12, "context_budget_extra_chars": 150}'` 를 주는 쪽(테스트가 모두 통과해 사전 점검에 낫다), 또는 `test/1126-coverage-on` 새 끝 커밋(테스트 1개가 일부러 실패). 가드 전 설정(`826b8da`)은 쓰지 않는다.
  - A/B 통과 기준(점수와 함께 기록): 어려운 세트(reason30) 점수가 오르고 개발용 112·함정 31 이 내리지 않음, 인용 5쪽 한도를 넘는 답 0, 더한 근거(요청의 맨 뒤 근거)를 인용한 답 수와 그중 정답 쪽이 아닌 것, 거부·부분 답·'모델 목록에 없음' 때문에 '지원하지 않음'으로 답한 수, hd-* 점수, 토큰.
  - 켤 때 같이 고칠 문서: `docs/team_agent_api_v2.md` 의 '최대 4~8쪽' → 더한 근거까지 최대 10쪽, `docs/data_contract.md` 의 `generation_context_chunk_ids` 설명(더한 근거가 들어가고, `context_number` 가 오름차순이 아니며, 더한 근거는 짧게 잘린다).

### 2026-11-26 — Claude (안중섭 요청) · V6: 근거 수 늘리기 A안을 공식 설정에서 켬, 실제 API 한 채점 세션 결과 (브랜치 `feat/1126-v6-coverage`, `d78bfc8` 위)

- 작업: `configs/official.yaml` 의 `context_budget_extra` 0 → 2, `context_budget_extra_chars` 0 → 150 (`context_budget_extra_min_words` 12 그대로). 실제 API 로 잰 시험 커밋 `test/1126-coverage-on` `7502b0f` 와 같은 값이다. 설정을 끈 값으로 묶던 가드 테스트는 켠 값(2·12·150)을 확인하는 `OfficialConfig` 로 바꿨다(`tests/test_cov26_budget_extra.py`, 기본값 끔 확인 테스트는 그대로). 문서: `docs/team_agent_api_v2.md`(budget 프로필 설명), `docs/data_contract.md`(`generation_context_chunk_ids` 에 더한 근거의 번호와 청크 ID).
- 검증(실측):
  - 단위 테스트 `python -B -m unittest discover -s tests`: 513개 통과.
  - 오프라인(API 없음): `cov_all.sh` 기록 1,049개(prompt_sha·글자 수·근거 포함 전부)가 실측한 `7502b0f` 트리의 기록과 모두 같다. 곧 이 브랜치는 실측한 요청과 같은 글자를 보낸다.
  - 실제 API(클라우드, 2026-11-26 10:09~10:23 KST, 한 채점 세션, 문항마다 2회 실행 중 낮은 점수, AI 채점, 결과 `cloud_results/day3_fcov_summary.md`). V5 는 같은 세션에서 다시 채점한 앞선 실행이다(reason30b 는 V5 와 요청이 같은 V4 실행):

    | 세트 | V5 기본 | V6 기본 | 문항당 토큰 V5 → V6 | 답 가능 문항 거부(1회/2회) V5 → V6 | 두 번 인용 쪽 같음 V5 → V6 |
    |---|---:|---:|---:|---:|---:|
    | 처음 보는 추론형 30 (reason30) | 80.6 | 83.0 | 3,409 → 3,736 (+9.6%) | 1/1 → 0/0 | 24 → 24 |
    | 처음 보는 추론형 B 30 (reason30b, 블라인드) | 64.1 | 70.0 | 4,033 → 4,442 (+10.1%) | 3/3 → 2/3 | 21 → 20 |
    | 처음 보는 어려운 15 (max15, 블라인드) | 69.0 | 66.6 | 4,114 → 4,662 (+13.3%) | 0/0 → 0/0 | 11 → 9 |
    | 처음 보는 어려운 15 B (max15b, 블라인드) | 62.0 | 66.7 | 4,438 → 4,899 (+10.4%) | 0/0 → 0/0 | 10 → 9 |
    | 개발용 112 (dev112) | 92.7 | 93.0 | 2,757 → 2,814 (+2.1%) | 1/1 → 1/1 | 102 → 102 |

  - 문항별(2회 중 낮은 점수): 어려운 4세트 90문항에서 오름 11·내림 7, 모두 근거가 더해진 문항이다(토큰이 늘어난 문항 73개). 개발용 112는 근거가 더해진 17문항에서 오름 0·내림 2(hd-condition-001, hd-partial-004: 한 회차에서 조건 하나를 빠뜨림), 그 밖의 오름 3은 요청이 같은 문항의 회차 차이다. 블라인드 세트는 수만 셌다.
  - 공개 세트의 내림 원인: R26-09 한 회차에서 더한 쪽의 'ADF 권장'을 ADF 없는 모델 답에 덧붙임, R26-19 두 회차 모두 '처음 한 번만' 조건을 빠뜨림. 오름: R26-14 근거 없음 → 답함, R26-02·R26-22 빠졌던 차이를 답함.
  - 응답 시간: 모든 세트 P95 6초 아래. 5초 넘은 응답 1개(dev112 ext-model_diff-007 1회차 6,347 ms)는 요청이 V5 와 같은 문항이라 더한 근거 때문이 아니다. API 실패 0.
  - 같은 V5 답도 앞선 채점 세션과 점수가 달랐다(reason30 74.7 → 80.6, max15 60.2 → 69.0, max15b 71.3 → 62.0). 그래서 같은 세션 안에서만 비교했다.
- 미해결: 오름과 내림이 함께 있어 이득은 작다(어려운 4세트 평균 기본 약 +3점, 개발용 +0.3점). 더한 근거 때문에 조건 하나를 빠뜨리는 방해가 남아 있다. 토큰이 어려운 문항에서 약 +10% 늘어 문항당 2,000 목표와는 반대 방향이다. probe31 은 오프라인에서 요청이 0/31 바뀌어 실행하지 않았다.
- 다음: 1차 제출(V5 = 지금 `main`)이 기록된 뒤 2차 제출 후보로 병합할지 팀이 정한다(제안). 병합하면 PC 공식 서버를 새 `main` 커밋으로 다시 켜고, `revision.json` 의 `tested_head` 는 새 `main` HEAD 로 둔다(동작이 `7502b0f` 와 같음은 위 오프라인 기록 1,049개로 확인).

### 2026-11-26 — Codex (안중섭 요청) · PR #43 양성용 리뷰 반영

- 기존 가산 정책과 기본 선택 근거를 유지하고, V6의 추가 후보만 제목·본문 양쪽에 질문 토큰 겹침이 없을 때 제외한다. 원문에 명시된 대상 모델 범위 검사도 유지했다. 변경 파일은 official_pipeline.py, official.yaml, API 설명과 회귀 테스트다.
- 추가 테스트 두 개는 수정 전 실패, 수정 후 전체 515개 통과. 무관한 후보만 남으면 0개, 제목이나 본문에서 겹치는 후보만 남기며 한도를 강제로 채우지 않는 동작을 고정했다.
- 같은 팀 청크·색인에서 공식 질의 임베딩 466개를 한 번 배치로 만들고 두 버전에서 같은 Hybrid 검색 결과를 사용했다. 기존 217문항 전부 생성 요청 해시·근거 순서 및 ID·포함된 정답 쪽이 동일했다. 생성 API 재호출은 하지 않았고 정확도와 실제 토큰 개선을 주장하지 않는다. 지시문과 본문만 센 추정 입력은 수정 전후 3,083.49, 추가 근거를 끄면 2,913.42개였다.
- PR #44와의 로컬 통합본 e379138에서 AI_WORKLOG.md, data_contract.md, official_pipeline.py 충돌을 수동 해결했다. 두 변경을 같이 넣은 전체 테스트 528개 통과. 통합본은 로컬 검증에 사용했고 PR #43은 관련성 수정만 포함한다.

### 2026-11-26 — Codex (안중섭 요청) · PR #43 통합 재검토 및 병합 준비

- PR #43 head `4882e3b`의 질문 토큰 0겹침 후보 제외를 독립 재현하고 전체 단위 테스트 515개 통과를 확인했다. 기존 반례에서 추가 근거는 2개에서 0개로 바뀌었다.
- 이미 병합된 PR #44·#45의 `main`을 PR #43에 통합했다. `src/brag/official_pipeline.py`의 두 기능 import, `docs/data_contract.md`의 생성 근거 규약, 양쪽 `AI_WORKLOG.md` 기록을 모두 보존해 충돌 3곳을 해결했다.
- 통합본 전체 단위 테스트 529개 통과, Python 컴파일 통과, `git diff --check` 통과. 로컬 설명서 청크 4,068개와 빈 임시 빠른 설정 가이드 파일을 사용했다. 실제 가이드 청크·모델 API·공식 평가는 독립 재실행하지 않았다.
- 다음 담당자는 운영 서버의 코드 SHA와 실제 가이드 파일·색인, Preflight를 확인하고 통합된 세 기능의 공식 제출 효과를 측정한다.

### 2026-11-26 — Claude (장충만 요청, 조영우 2차 제출 후보 요청) · 근거 더하기 거르기 강화 `context_budget_extra_scope: all` (브랜치 `fix/1126-extra-scope-filter`, `9eb5f45` 위)

- 담당 범위: `src/brag/official_pipeline.py`(`_excludes_asked_models` 에 `require_all`, `_budget_extra_indices` 에서 읽기, 설정 값 검사), `configs/official.yaml`(`retrieval.context_budget_extra_scope`, **`all` 로 켬**), `tests/test_extra_scope.py`(새 파일), `tests/test_cov26_budget_extra.py`(헬퍼가 V6 시험이 쓰던 `any` 로 고정되게 한 줄). 프롬프트·생성·인용 코드는 바꾸지 않았다.
- 원인(실측): R26B-20 회귀는 #43(V6) 근거 더하기가 레이저 21쪽(제어판 개요, 적용 모델 MFC-L2885DW만)을 더해, 모델이 DCP-L2640DW를 '미지원'으로 결론 냈기 때문이다(근거 더하기를 끄면 3/3 해소, #45 scope_crossref 를 꺼도 3/3 재현). #43 의 거르기는 "명시된 적용 모델에 질문 모델이 하나도 없는 후보"만 건너뛰어, 질문 모델 중 일부만 빠진 절은 통과했다.
- 정확한 조건: 더할 후보의 중심 청크 적용 모델 출처가 원문 명시(`section_related_models`, `table_cell_models`, `model_group`, `subsection_scope`, `adf_usage_section`)일 때만 거른다(문서 기본값·미확인 범위는 거르지 않음). `any`(기존) = 질문 모델이 **하나도** 없으면 건너뜀. `all`(새) = 그 후보와 **같은 설명서(제품군)에 속한 질문 모델 중 하나라도** 범위에서 빠지면 건너뜀. 같은 설명서의 질문 모델이 없으면 `any` 와 같이 판단한다. 질문 모델이 없거나 한 모델이면 `all` 은 `any` 와 같다. 처음 만든 `all`(제품군 구분 없이 모든 질문 모델)은 잉크젯·레이저를 함께 묻는 질문(R26B-01, R26B-03)에서 잉크젯 근거(53쪽·417쪽)를 모두 빼 정답 요점을 잃게 해서 버렸다.
- 검증(실측): 전체 테스트 534개 통과(기존 529 + 새 5). 오프라인 요청 비교(생성 호출 없이, 질문 벡터를 저장해 재사용, 공개 개발 10·연습 50·추가 32·고난도 20·시험용 40·fresh30·reason30·reason30b·max15·함정 31, 모두 288문항): `any`(끔)와 `main`(`9eb5f45`) 코드가 보내는 근거가 288/288 같고, 같은 `main` 코드를 두 번 돌려도 288/288 같다. `all`(켬)이 `any` 와 다른 문항은 6개뿐: M26-01, M26-18(max15), R26-12, R26-21(reason30), R26B-20, R26B-21(reason30b). 공개 개발·연습·추가·고난도·시험용·fresh30·함정 세트는 0문항. 6개의 실제 API 2회(`any` vs `all`): 상태 모두 답변 12/12, 문항당 평균 토큰 4,924 → 4,733(−3.9%), R26B-20 은 '미지원' 결론이 사라지고 MFC-L2885DW 절차를 안내(세 번 더 확인 3/3). 개발용 112 + reason30b/30/max15 187문항 실제 API 1회(`any` vs `all`): 오류 0, 상태 변화는 근거가 같은데 생긴 흔들림 2건뿐.
- 한계·미해결: 정확도는 채점하지 않았다(블라인드 채점은 조영우 측 측정). 기대 이득은 작다(바뀌는 문항이 288개 중 6개, 확실한 개선은 R26B-20). 6개 중 R26-12·R26-21·M26-01·M26-18·R26B-21 은 근거가 바뀌었지만 답의 질이 오르내렸는지 읽어 보지 못했다. R26B-10 은 대상 밖 모델 문항이라 대상이 아니다. 설정 키가 늘어 설정 해시가 `main` 과 다르다.
- 다음: 조영우 측이 바뀐 6문항을 2회 실제 API로 돌려 같은 세션에서 블라인드 채점, 내림 0·토큰 증가 없음이면 성용 리뷰 → 머지 → 서버 pull·재시작·사전 테스트 → 2차 제출. 기준 미달이거나 18:00 을 넘기면 내일 Day-5 후보.

### 2026-11-25 — 장충만 (Claude 정리) · 화면 시안 B(3단 패널) 구현

**작업 내용 (브랜치 `feat/1125-screen-b`, 아직 push·PR 안 함)**
- `app/screen_b.py`: 공식 Team Agent API(`/agent/invoke`) 응답을 그대로 보여 주는 Streamlit 화면. 질문·예시 / 답변·근거 / 응답시간·토큰·비용추정 3단. API 키를 갖지 않고, 오류를 거부로 바꾸지 않는다. API 주소는 `BRAG_SCREEN_API`(기본 `127.0.0.1:8002`). 평가용 운영 서버(8001)는 쓰지 않는다.
- `web/demo/index.html`, `web/demo/examples.js`: 서버·키·원문이 없는 정적 예시 화면(미리 만든 질문 6개). `scripts/make_screen_demo.py`가 로컬 평가 기록에서 질문·답변·인용 쪽·토큰만 뽑아 만든다. 화면에 "예시이며 공식 점수가 아님"을 표시했고 `noindex`를 넣었다.
- 기존 `app/streamlit_app.py`(내부 파이프라인)는 건드리지 않았다. 서버·파이프라인 코드 변경 없음.

**검증과 실제 결과**
- 정적 화면: 로컬 http 서버로 열어 예시 클릭 시 답변·근거·측정값이 바뀌는 것 확인(데스크톱 폭 3단, 좁은 폭 1단).
- Streamlit: 별도 포트(8002)에 로컬 API를 띄워 "미지원 기능 질문" 예시를 실제 호출 — 정상 답변, 응답 3.3초, 토큰 2,480(입력 2,432·출력 48). 실호출은 1회.
- 테스트 코드는 추가하지 않았고 전체 단위 테스트는 이번에 재실행하지 않았다. 배포(Vercel)는 미실행.

**미해결·다음 할 일**
- 시안 C의 기종 적용 표는 API 응답에 없어 미구현(제출 이후 검토). 정적 예시는 개발 문항 기준이며 PR #30 이전 버전 실행 결과다.
- Vercel 배포는 정적 페이지(`web/demo`)만 대상으로 하고, 키·원문·평가 문항을 넣지 않는다. 접근 보호 여부는 미확인.

### 2026-11-26 — 장충만 (Claude 정리) · 화면에 [성능 분석] 탭 추가, 여러 문항 결과 아래에 성능 분석 함께 표시 (브랜치 `feat/1126-screen-b-pr`, `9eb5f45` 위)

- 변경 파일: `app/screen_b.py` 한 파일(11/25 화면 시안 B 커밋 3개와 함께 올림). 검색·생성 코드, 설정, 평가 코드는 건드리지 않았다.
- [성능 분석] 탭: `reports/*.metrics.json` 의 [all] 묶음을 그대로 읽어 카드(정답 정확도, 근거 정확도, Hit@5, Recall@5, Precision@5, MRR, 답변 거부 평가, 근거 없는데 답한 비율, P95)와 종합 성능 진단을 보여 준다. 이전 평가를 골라 증감(↑↓)을 붙일 수 있다. 값이 없는 지표(Recall@5·Precision@5·MRR 은 현재 평가 도구가 계산하지 않음, 채점 전 정답·근거 정확도)는 "측정 안 됨"·"채점 대기"로 비워 두고 추측하지 않는다. "화면 설계 예시 보기" 스위치를 켜면 가상 수치(화면 설계용, 화면에 "가상 평가 데이터"라고 표시)로 배치만 보여 준다.
- [여러 문항 한꺼번에] 탭: 결과 표 바로 아래에 "이번 실행의 성능 분석"을 함께 보여 준다. 표에서 바로 셀 수 있는 값(Hit@5=정답 쪽이 있는 문항만 센 참고값, 거부 평가, 부당 거부, 인용 없는 답, 오류, P95, 문항당 토큰)만 채우고 정답·근거 정확도는 채점이 필요해 '채점 대기'로 둔다.
- 검증: 이 컴퓨터에서 `streamlit.testing` 으로 화면 없이 렌더링해 예외 없음 확인(가상 예시, 실제 측정 파일, 이전 평가 비교, 가짜 결과 5건을 넣은 여러 문항 결과 화면에서 Hit@5 50%·근거 없는데 답한 비율 50% 등 표와 맞음). 실제 브라우저(크롬)에서는 이 컴퓨터의 화면 서버가 로딩 막대에서 멈춰 눈으로 확인하지 못했고, 실제 문항을 보내 본 시험은 하지 않았다. 사람이 열어 확인하는 것이 남아 있다.
- 한계: 화면은 서버(8002)에 떠 있는 코드가 만든 답을 그대로 보여 줄 뿐이며 정확도를 판단하지 않는다. 팀 코드(`main`)와는 독립이다.
- 다음: 사람이 화면에서 질문을 보내 확인. 머지는 오늘 22:00 이후.

### 2026-11-26 — Claude (장충만 요청) · 근거 대조 검사 1단계(표시만, 기본 꺼짐) (브랜치 `feat/1126-grounding-check-pr`, `9eb5f45` 위)

- 담당 범위: 새 파일 `src/brag/grounding.py`, `tests/test_grounding.py`, `configs/official.yaml` 의 `grounding.check`(기본 false), `src/brag/official_pipeline.py` 의 인용을 만든 직후 6줄(import 1줄 포함). 브로슈어 답변 규칙·근거 거르기 필터는 이 변경에 넣지 않았다.
- 하는 일: 답에 쓴 수치가 인용한 근거 글에 있는지 글자로 확인한다(LLM 호출 없음, 토큰 변화 없음). 답·인용·상태는 바꾸지 않고 `meta.answer_issues` 에만 `grounding:number_not_in_citation:<수>`(모델이 읽은 다른 근거에는 있음) 또는 `grounding:number_not_in_evidence:<수>`(어느 근거에도 없음)를 남긴다. 한 자리 정수·질문에 나온 수·모델명 속 숫자·목록 번호는 검사하지 않는다. 문항당 최대 5개.
- 검증(실측): `9eb5f45` 위에서 전체 테스트 539개 통과(기존 529 + 새 10; 꺼짐 = 키 없음과 응답이 같음, 켜도 답·인용·상태가 같고 표시만 추가됨, 배포 설정은 꺼짐). 켠 상태 DEV 10문항 실제 호출(`1126_grounding_on_dev10_9eb`): 답변 8·거부 2, 오류 0, 표시 0건. 앞서 `3cc100c` 위에서 켠 상태 개발용 112문항 1회(`1126_grounding_on_dev112`): 오류 0, 상태 112/112 가 같은 코드의 꺼진 실행(`1126_dev112_v5_r1`)과 같음, 문항당 토큰 2,754 vs 2,749, 인용 쪽 같은 문항 103/112(꺼진 두 실행 사이 105/112), 표시는 답변 96문항 중 1문항(ext-spec-002, 수치 24712·24711, 인용하지 않은 다른 근거에 있는 ISO 번호로 추정, 원문 대조는 안 함).
- 틀린 수를 잡는지 합성 시험(오프라인, API 호출 없음, 위 112문항 실행의 답 46개에서 수 하나를 바꿈, 시험 스크립트는 저장소에 넣지 않음): 원래 답 오탐 1/46. 근거 어디에도 없는 값으로 바꿈 46/46 표시. 같은 쪽 인용하지 않은 다른 청크의 수로 바꿈 41/41 표시. 인용한 청크 안의 다른 수로 바꿈(같은 표의 다른 칸) 0/37 표시(글자 대조의 원리상 한계).
- 한계·미해결: 합성 시험이지 실제 모델 오류가 아니다. 정확도 효과는 미측정. 단위 환산·계산한 값은 표시될 수 있다. 검사할 수가 있는 답은 답변 96문항 중 46개. 2단계(표시를 보고 고치거나 거부)는 만들지 않았다. 답할 수 있는 문항의 거부는 0점이므로 표시된 문항이 실제 오답인지 먼저 확인한 뒤 정한다. 설정 키가 늘어 설정 해시가 `main` 과 다르다(응답은 같음).
- 다음: 영우님 밤 측정(142×2)에서 켜서 `grounding:` 표시 건수와 표시된 문항의 실제 오답 여부를 확인. 머지는 오늘 22:00 이후, 스위치는 끈 채로.

### 2026-11-26 — Claude (안중섭 요청 · 코드 정리) · 안 쓰는 코드 정리, 모델 입력은 그대로 (브랜치 `chore/1126-code-cleanup`, `9eb5f45` 위, 11/26 15:20 중섭 요청으로 푸시·PR)

- 요청: "서버는 그대로 두고, 성능을 건드리지 않는 선에서 쓸데없는 코드를 쳐내 달라." '성능을 건드리지 않음'은 생성 요청 글자(모델 입력)·검색 순서·근거·인용·응답 모양이 모두 같고, 지연이 늘지 않으며, PC 서버의 색인·임베딩 캐시·청크 파일을 다시 만들 일이 없다는 뜻으로 잡았다. 앞 단계(조사 3갈래 + 반박 검토)를 통과한 항목만 지웠다.
- 바꾼 파일(16개 + 이 기록): 삭제 `src/brag/procedure_links.py`, `tests/test_procedure_links.py` / 수정 `src/brag/official_pipeline.py`, `src/brag/openai_models.py`, `src/brag/models.py`, `src/brag/retrieval.py`, `src/brag/ingest.py`, `configs/sources.yaml`(주석 한 줄), `scripts/score_run.py`, `scripts/run_eval.py`(도움말 한 줄), `.env.example`, `tests/test_openai_models.py`, `tests/test_models.py`, `tests/test_pipeline_skeleton.py`, `tests/test_companion_pipeline.py`, `tests/test_fix26_tablecells.py`. 코드는 6줄 추가·359줄 삭제. `app/team_agent_api.py`, `configs/official.yaml`, `data/`, `indexes/` 는 건드리지 않았다.
- 지운 것 1 — 공식 답변 경로 안에서, 돌아도 결과가 같은 코드:
  - `official_pipeline._evidence_first` 의 `item = item` 한 줄. 변수에 자기 자신을 넣을 뿐 아무 일도 하지 않는다.
  - `openai_models.build_official_prompt` 의 `confirmed_fact` 처리(`confirmed` 목록과 프롬프트 끝에 붙이던 문단)와 이것만 시험하던 테스트 1개. 이 값을 만드는 코드는 `bf67b78` 에서 생겼다가 같은 날 `fa7ad41`(2026-11-24)에서 없어졌고 청크 파일에도 0개라, 이 분기는 실행되지 않는다.
  - 실험용 환경 변수 `BRAG_OFFICIAL_PROMPT_VARIANT`(compose·fewshot)와 이것만 쓰던 `ANSWER_COMPOSITION_RULE`, `ANSWER_EXAMPLES`, `_PROMPT_VARIANTS`, `import os as _os`. 설정·스크립트·테스트·기록 어디에서도 켜지 않는다. 정리 전 `main` 에서 이 변수를 켜도 제출 프로필(budget)의 요청은 504문항 모두 같았다(실측. standard·adaptive 프로필에서는 462/504 가 달라졌다(budget 0/504)). 채택된 8·9번 규칙(`DISAMBIGUATION_RULES`)은 그대로다.
  - `models.documents_for` 의 `companions` 인자와 그 분기. 실제 호출 3곳(`answer.py` 1곳, `official_pipeline.py` 2곳)은 이 인자를 쓰지 않고, 가이드 문서 붙이기는 `official_pipeline.search_document_filter` 가 한다. 함수를 인자가 생기기 전(`f4d4a4f` 이전) 모양으로 되돌리고, 테스트 단언 2줄을 지우고, `configs/sources.yaml` 주석이 가리키는 곳을 `official_pipeline.search_document_filter` 로 고쳤다(YAML 주석은 읽을 때 무시되고 어떤 해시에도 들어가지 않는다).
- 지운 것 2 — 아무도 부르지 않는 모듈·함수:
  - `src/brag/procedure_links.py` 전체와 그 테스트 파일(테스트 7개). `f95dd41`(양성용, 2026-11-24)에서 생겨 공식 경로에 연결됐다가 같은 날 병합 `0e30fb3` 에서 연결이 빠진 뒤로 아무 곳에서도 import 하지 않는다. 같은 일(오류 메시지에 연결된 기종별 조작 절차)은 `related_procedure_k`·`_linked_procedures`(`91acd79`)가 하고 있다. 필요하면 `f95dd41` 에서 되살린다.
  - `retrieval.filter_by_models`, `UNSCOPED_SOURCES`, 모듈 설명 한 줄, 그 테스트 `ModelFilter`(1개). 뼈대 `927e2ff`(2026-11-20)부터 어느 파이프라인도 부르지 않았고, 팀은 엄격 필터 대신 가산점(`boost_by_models`, 그대로 둠)을 골랐다(이 파일 2026-11-20 기록. 그 기록 줄은 고치지 않음).
  - `ingest.extract_pages`(뼈대 `927e2ff` 부터 호출 0). 청크 만들기(`build_chunks`, `build_guide_chunks`)는 이 함수를 쓰지 않아 청크·chunk_id·색인과 상관없다.
- 지운 것 3 — 안 쓰는 import·틀린 안내: `scripts/score_run.py` 의 `import yaml`, `tests/test_companion_pipeline.py` 의 `BM25Retriever, VectorRetriever`, `tests/test_fix26_tablecells.py` 의 `import json`. `scripts/run_eval.py` 도움말 예시의 없는 모듈 `brag.pipeline:answer` → `brag.answer:answer`(README 와 같게, `--help` 글자만 바뀜). `.env.example` 의 `GOOGLE_API_KEY=`(읽는 코드가 없다).
- 일부러 남긴 것:
  - V6 코드(`context_budget_extra*`, `_budget_extra_indices`, `_excludes_asked_models`, 더한 근거 줄이기 함수, `tests/test_cov26_budget_extra.py`): 지금 켜져 쓰이는 코드다.
  - `configs/official.yaml` 의 기본값을 끈 스위치들: A/B 재현과 기록에 쓰므로 '안 쓰는 코드'로 보지 않았다.
  - `companion_documents()`(가이드 문서 연결에 계속 쓰임), `DISAMBIGUATION_RULES`, 지난 기록·보고서 속 옛 이름(날짜가 붙은 기록이라 고치지 않음).
  - GPT/Codex 로컬 브랜치가 고치는 곳(`official_pipeline.py` 의 `_validate_retrieval_config`·`_budget_context_indices`·`_budget_extra_indices`·`_generate_grounded`·`retrieve`·`answer`·`_model_section_context`·`_expansion_rules`·import 줄, `context_builder.py` 의 표·각주 함수, `BUDGET_SYSTEM_PROMPT`, `configs/official.yaml` retrieval 절)은 한 줄도 건드리지 않았다. 가장 가까운 곳은 `build_official_prompt` 끝이며, 지운 마지막 줄과 `BUDGET_SYSTEM_PROMPT` 첫 줄 사이에 바뀌지 않은 줄이 3줄 있다.
  - 서버(`app/team_agent_api.py`)와 PC 의 `start.py`·`revision.json` 은 요청대로 그대로 뒀다.
- 검증(실측, 오프라인, API 호출 없음):
  - 단위 테스트 `python -B -m unittest discover -s tests`: 정리 전 `Ran 529 tests ... OK` → 정리 후 `Ran 520 tests ... OK`, 건너뛴 테스트 0. 빠진 9개는 지운 코드만 시험하던 것이다: `test_procedure_links` 7개, `test_pipeline_skeleton.ModelFilter.test_filter` 1개, `test_openai_models` 의 `test_confirmed_subquestion_keeps_its_evidence_and_the_remaining_question` 1개. `test_models` 의 `test_companions_follow_their_manual` 은 남고 단언 2줄만 빠졌다.
  - 불러오기: `BRAG_SKIP_OFFICIAL_WARMUP=1` 로 `app.team_agent_api` import 성공. `brag` 모듈 18개와 `scripts/*.py` 10개도 모두 import 성공(실패 0)이고, `brag.procedure_links` 는 더는 불러오지 않는다. Streamlit 화면 테스트(`tests/test_app.py`) 5개, 공식 API 테스트(`tests/test_team_agent_api.py`) 19개 통과.
  - 모델 입력 같음 1 (`cov_all.sh`, 검토용 측정 도구): 문항×회차 기록 1,049개(실제 API 기록 순서 526 + BM25 순서 523, 블라인드 세트는 수만 셈)에서 19줄 모두 바뀐 요청 0, 입력 글자 +0.0%, 정답 쪽 늘어남/줄어듦 0/0, 상태 변화 0. 결과 파일 26개가 `main` `9eb5f45` 로 만든 기준(`base_main`)과 바이트까지 같다. 기준이 맞는지 보려고 정리 전 트리로 기준을 다시 만들어 견줬고, 그때도 바뀐 요청 0이었다.
  - 모델 입력 같음 2 (요청 전체 해시, 공개 세트 504문항 × budget·standard·adaptive 프로필): 생성 호출에 넘기는 값 전부(지시문·입력·출력 형식·옵션), 최종 답·인용, 검색 기록(`trace.retrieval`)이 세 프로필 모두 504/504 같다. 이 검사의 가짜 모델은 근거를 인용하므로, 위 한 줄을 지운 `_evidence_first` 도 502문항에서 실제로 돈다.
  - `scripts/check_retrieval_offline.py` 출력이 정리 전과 글자까지 같다(dev 8/8/8/8, extended 45/38/44/43, heldout 37/32/37/36, 전체 90/78/89/87, 정답 용어 58/90, 평균 프롬프트 5,750자, Hit@5 놓친 문항 ext-spec-007(11)).
  - 안 쓰는 import 검사(표준 라이브러리 AST 검사): 바꾼 파일에서 정리 전 4건(지운 3 파일의 import) → 정리 후 0건.
  - 충돌(`git merge-tree`, `main` 에 안 들어간 원격·로컬 브랜치 28개): 코드 변경만으로는 충돌 나는 파일 목록이 모든 브랜치에서 지금 `main` 과 같다. 새로 생긴 충돌 덩어리는, 내용이 이미 `main` 에 들어간(`git cherry` 로 확인) 옛 로컬 실험 브랜치 `fix/1126-tablecells` 의 `tests/test_fix26_tablecells.py` 3번째 줄 하나뿐이다. 열린 작업인 `origin/feat/1126-brochure-chunks`, `origin/eval/1126-heldout-mixed30`(PR #42)은 이 기록까지 넣은 커밋에서도 `AI_WORKLOG.md` 만 충돌한다(지금 `main` 과도 같은 충돌). 이 기록을 덧붙여서 `AI_WORKLOG.md` 충돌이 새로 생기는 곳은 기록 끝에 덧붙인 닫힌·로컬 브랜치 3개(`perf/1126-nctx-minimal`(PR #46 닫힘), 로컬 `test/1126-tok-hdr`, `test/1126-tok-src`)이고, 기록 순서만 맞추면 된다.
  - 실제 API 미실행 (모델 입력이 1,049개 모두 같아서 필요 없음).
- 미해결:
  - 중섭 PC 에만 있는 GPT/Codex 로컬 브랜치(`perf/1126-day4`, `fix/1126-codex-footnote-provenance`, `e379138`, `experiment/1125-compound-scope`)는 여기서 열 수 없어, 받은 함수 목록으로만 비켜 갔다. 특히 `perf/1126-day4` 의 `official_pipeline.py` import 줄 변경이 지운 모듈을 다시 부르면 rebase 뒤 import 오류가 난다. 병합 전에 PC 에서 `git grep -n -e procedure_links -e filter_by_models -e UNSCOPED_SOURCES -e extract_pages -e confirmed_fact -e ANSWER_EXAMPLES perf/1126-day4 fix/1126-codex-footnote-provenance e379138 experiment/1125-compound-scope -- src tests scripts app` 가 0건인지 확인한다(제안).
  - `BRAG_OFFICIAL_PROMPT_VARIANT` 를 손으로 켜서 standard·adaptive 프로필을 실험하던 사람이 있다면 이제는 아무 효과가 없다(되살리려면 `fa7ad41`).
  - 지난 기록·보고서의 테스트 개수(529 등)는 그때 상태의 숫자다. 이 브랜치부터는 520개다.
- 다음:
  - 1차 제출이 기록된 뒤에 병합한다. 열린 PR #42, 브로슈어 청크 브랜치(`feat/1126-brochure-chunks`), 장충만 님의 `feat/1126-grounding-check-pr`(11/26 12:30, 이 커밋 뒤에 올라옴)보다 마지막에 병합해 그쪽 작업을 막지 않는다. `feat/1126-grounding-check-pr` 와 합쳐도 코드는 충돌 없이 합쳐지고(합친 트리 테스트 530개 통과, 검토에서 실측) 충돌은 `AI_WORKLOG.md` 뿐이다. 그때 충돌은 `AI_WORKLOG.md` 기록 순서뿐이라 양쪽 기록을 모두 남기면 된다.
  - 11/26 15:15 기준 열린 PR #42·#47·#48·#49 와도 코드는 충돌 없이 합쳐지고 `AI_WORKLOG.md` 만 충돌한다. 지운 이름을 쓰는 곳은 네 PR 어디에도 없다(합친 트리에서 `git grep`, 실측). #49·#47 과 합친 트리의 테스트는 525개·530개 모두 통과했다(실측, `data/processed` 를 연결한 뒤. 연결 전에는 데이터가 필요한 6개만 실패).
  - 병합해도 모델 입력·검색·근거가 같아 PC 서버를 다시 켤 필요는 없다. 다른 일로 다시 켤 때는 늘 하던 대로 `revision.json` 의 `tested_head` 를 새 `main` HEAD 로 둔다.
  - PR 을 열면 본문에 원래 작성 커밋(`procedure_links` 는 양성용 `f95dd41`, `filter_by_models`·`extract_pages` 는 뼈대 `927e2ff`)과 git 기록에서 되살리는 방법을 적는다.

### 2026-11-26 — Codex → Claude (양성용 요청) · Day-4 질문 임베딩 캐시와 PR #49 리뷰

- 배경: 팀원 코멘트(같은 코드 2회 실행 때 288문항 중 3~6문항의 전달 근거가 달라짐, 질문 벡터를 저장해 재사용하면 288/288 일치 — 팀원 실측)를 받아 진행했다. Codex가 구현·실측을 마친 뒤 보고서 파일을 쓰다가 사용량 제한으로 멈췄고, Claude가 Codex 대화 기록에 남은 보고서 초안을 그대로 파일로 만들고 이후 단계를 이어서 했다.
- 변경 파일(브랜치 `codex/day4-query-embedding-cache`, 기준 `ee690a2`):
  - `src/brag/query_embedding_cache.py`(신규), `src/brag/official_pipeline.py`, `src/brag/openai_models.py`, `configs/official.yaml`(`retrieval.query_embedding_cache: false`), `docs/data_contract.md`, `tests/test_query_embedding_cache.py` — 커밋 `e461513`(Codex).
  - `reports/1126_query_embedding_cache_validation.md`, 이 기록 — Claude.
- 캐시 키: 임베딩 공급자에 실제로 보내는 문자열 + 모델 + 벡터 차원 + 정규화 버전의 SHA-256. 저장 위치 `indexes/query_embeddings.sqlite3`(Git 제외), 질문 원문은 저장하지 않는다. 적중한 임베딩은 호출 로그에 넣지 않고, 생성 호출·공식 usage는 기존대로 매번 기록한다.
- 검증과 실제 결과:
  - 288문항에는 비공개 시험 문항이 섞여 있어 쓰지 않고 공개 DEV 10 + 팀 개발 질문 8 = 18문항으로 재현했다(실측, Codex).
  - 끔 상태 요청 일치: `ee690a2` vs 후보 기본값, 같은 저장 벡터·가짜 생성기로 임베딩 입력·검색 순위·전달 근거·생성 요청 해시 18/18 일치.
  - 실제 API(최신 main 기준): 끔 2회 생성 요청 18/18 일치, 켬 최초↔재시작 18/18 일치. 재시작 후 임베딩 호출 18→0, 생성 호출 18 유지, 답변 캐시 표시 모두 `false`. 인용 페이지 집합 일치 끔 17/18, 켬 17/18. 답변 문자열 완전 일치 13/18, 11/18. Codex 예비 채점 답변 점수 회차 최솟값 끔·켬 모두 16/18(사람 확인 전).
  - #49 이전 기준(`3fddeec`)에서는 끔 2회 중 1문항(M26-18)의 생성 요청이 달랐다(17/18), 켬은 18/18.
  - PR #49: `any`가 `9eb5f45`와 같은 벡터로 18/18 요청 일치. `all`은 R26B-20의 잘못된 미지원 단정을 2/2→0/2로 줄였지만 DCP 모델 절차는 두 설정 모두 빠짐.
  - Claude 재확인: 작업 폴더에서 `pytest -q` 540 passed, 181 subtests passed. 저장된 `runs/` 결과로 `runs/day4_cache_report.py`(API 호출 없음)를 다시 돌려 보고서 표의 일치 수(17/18, 13/18, 11/18, 18/18)와 같음을 확인했다.
- 미해결:
  - 18문항이라 표본이 작다. 지연(P50 2.05→1.57초)은 이 실행의 관측치일 뿐이다.
  - 실험용 가이드 청크 52개·색인은 로컬에서만 만든 것이다(공식 설정 경로에는 미연결).
  - 팀원의 288문항 비교 스크립트는 받지 못했다.
- 다음:
  - 캐시 PR은 기본값 끈 상태로 리뷰만 받고, 2차 후보 결정 전에는 `main`에 병합하지 않는다. 이 표본 기준으로는 캐시를 켜는 것을 2차 제출 우선 후보로 추천하지 않는다(제안).
  - R26B-20에서 필요한 583쪽이 실제로 전달되는지 별도로 확인한다.

### 2026-11-26 — Claude (양성용 요청) · 캐시 작업 재검토와 DEV 10 공식 평가 재확인

- 재검토: `src/brag/query_embedding_cache.py`와 `official_pipeline.py` 연결부를 다시 읽었다. 끔이면 이전과 같은 코드 경로(`partial(vector.encode, ...)`)를 쓰고, 정규화(`OpenAIEmbedder`의 L2)와 캐시 키의 `normalization` 값이 맞으며, 읽기·쓰기 실패 때는 공급자 호출로 돌아가는 것을 확인했다. 고칠 결함은 찾지 못했다.
- 테스트(실측): `pytest -q` 540 passed, 181 subtests passed. `compileall src` 통과.
- 공식 평가 스크립트 재확인(실측, 실제 API): DEV 10문항, 끔 2회·켬 2회. 네 실행 모두 답변·근거 정확도와 Hit@5가 100%(Claude AI 초안 채점), 전달 근거·인용 페이지 10/10 일치. 임베딩 호출은 켬 재시작에서 10 → 0, 생성 호출 10 유지, 오류 0. 상세 표는 `reports/1126_query_embedding_cache_validation.md`.
- 첫 시도 4회(`1126_cache_*`)는 `run_eval.py`가 임베딩 호출을 저장하지 않아 캐시 효과가 보이지 않았다. 지우지 않고 작업 폴더 `runs/`에 남겼다. 실행용 래퍼로 임베딩 호출을 덧붙여 다시 돌린 4회(`1126_qcache_*`)를 메인 폴더 `runs/`에 복사해 대시보드에 띄웠다. 캐시 DB 이전 파일은 `runs/_cache_db_backup/`로 옮겼다.
- 미해결/다음: `run_eval.py`가 `embedding_calls`를 `answers.jsonl`에 남기도록 고치면 대시보드에서 바로 볼 수 있다(제안, 별도 PR). `score_run.py`가 만든 `reports/1126_cache_*.md`, `reports/1126_qcache_*.md`는 답변 원문이 들어 있을 수 있어 커밋하지 않았다.

### 2026-11-26 — Codex (안중섭 요청) · Day-5 브로슈어 청킹 준비

- PR #41 병합 후 `main`(`3cc100c`)에서 별도 브랜치 `feat/1126-brochure-chunks`로 준비했다. [공지 #735](https://unawarely-lubricatory-lanita.ngrok-free.dev/#/announcements/735)의 PDF 2종을 다운로드해 SHA-256 및 페이지 수를 검증했다.
- 잉크젯 6·7쪽과 레이저 5쪽의 표는 값 칸과 모델 머리글 칸의 x좌표를 대조해 합쳐진 칸을 매핑했다. 대상 4개 모델만 출력하며, 잉크젯 3쪽의 소개 4블록과 레이저 3쪽 홍보 문구는 렌더와 대조했다. 잉크젯 7쪽의 각주는 실제 원본인 6쪽 청크 ID로 연결한다.
- `scripts/build_brochure_chunks.py --download`로 브로슈어 전용 조각을 생성한다. `configs/brochures.yaml`에서 공식 ID·모델·원본을 정의하고 `docs/data_contract.md` 2.2절에서 인용과 각주 참조 규약을 명시했다. 원본과 조각은 Git에서 제외한다.
- 실측에서 잉크젯 105개, 레이저 52개로 총 157개 조각을 만들었다. 모델 열 중앙점 방식으로 사양값 167개를 독립 대조했다. 각주 참조 28개 중 잉크젯 7쪽에서 6쪽을 참조하는 10개를 포함해 전부 유효했다. PR #41의 브로슈어 근거 쪽 참조 24개가 생성 파일에 존재한다. 재빌드 SHA-256이 같고 단위 테스트 500개가 통과했다.
- 검색·답변 통합 및 Day-5 실호출 채점은 미실행이다. 검색 쪽에서는 별도 청크 파일과 `footnote_chunk_ids`를 읽고, 공식 인용에 `official_document_id`와 실제 `page_pdf`를 사용한다.
- 보조 검증으로 V5 단위 테스트 498개와 공개 DEV·기존 개발 질문 16개 실호출을 완료했다. F25-27의 답변 보류는 재현됐다. [#40 각주 출처 리뷰](https://github.com/KANT-2/rag-agent-team10000/pull/40#discussion_r4702476276)의 수정 후보는 별도 로컬 브랜치 `fix/1126-codex-footnote-provenance` 커밋 `0d05b93`에 있다. 수정 후보 단위 테스트 498개가 통과했다.

### 2026-11-26 — Codex (안중섭 요청) · Claude의 브로슈어 대조 후속

- 브로슈어 청커 0.2. 원문 그림과 대조해 잉크젯 표지의 제목·흑백/컬러 매수를 재배치하고, 5쪽은 제목과 본문을 네 블록으로 묶었다. 5쪽의 용지명 A5+/A6+는 그대로 보존하고 각주 링크에서 제외했다.
- 잉크젯에서 대상 밖 모델에만 붙은 6쪽 각주 iii·viii을 제외했다. 표 행 이름에 붙은 로마 숫자는 출력 텍스트에서 분리했다. 7쪽 잉크의 공통 칸은 대상 모델의 값·조건을 유지하고 대상 밖 모델 이름은 계속 제외한다.
- PyMuPDF 1.26.7에서 테스트 503개 통과. 조각 158개(잉크젯 106, 레이저 52), 사양표 123행·모델별 값 167개 및 기존 표의 각주 링크 일치, 각주 링크 총 28개(7→6쪽 10개), PR #41 브로슈어 근거 쪽 24개 확인.
- 동일 PDF로 로컬에서 두 번 생성한 JSONL SHA-256은 6544de73003836f2fe404151add1868dad411c155a02810d16314f4ee84ac667이다. 다음은 Claude의 코드 검토·클라우드 재빌드 해시 대조, 검색·답변 통합 담당자의 반영이다. 원문 PDF와 생성 데이터는 Git에서 제외한다.

### 2026-11-26 — Claude (워크플로 요청, 안중섭 스레드) · 브로슈어 조각 코드를 최신 `main` 위에 합치고 공식 경로가 읽는 필드와 대조 (로컬 브랜치 `feat/1126-brochure-integration`, `a3a23e3` 위, 푸시·PR 안 함)

- 한 일: `main`(`a3a23e3`)에서 새 로컬 브랜치를 만들고 `origin/feat/1126-brochure-chunks`(`e83dcac`)를 일반 병합했다(병합 커밋 `5f9d0ff`). 충돌은 `AI_WORKLOG.md` 끝 한 곳이다. `main` 기록을 그대로 두고 브로슈어 브랜치 기록 2건(둘 다 11/26)을 그 뒤에 붙였다. 두 부모의 기록 줄이 모두 남았는지 대조했다. `docs/data_contract.md`는 2.2절(브로슈어)과 `main`의 3절 변경이 자동으로 합쳐졌다. 검색·답변 코드는 바꾸지 않았다.
- 바꾼 파일(병합으로 들어온 것): `configs/brochures.yaml`, `scripts/build_brochure_chunks.py`, `src/brag/brochure_ingest.py`, `tests/test_brochure_ingest.py`, `docs/data_contract.md`, `AI_WORKLOG.md`(+ 이 기록).
- 데이터(커밋 안 함): 작업 폴더의 `data/processed/`를 실제 폴더로 만들고 `chunks.jsonl`·`companion_chunks.jsonl`은 다른 작업 폴더의 파일로 링크했다. 브로슈어 PDF 2종은 `configs/brochures.yaml`의 `local_path`(`data/raw/BRO-*.pdf`)에 링크했다(SHA-256이 설정값과 같음).
- 검증(실측, API 호출 없음):
  - `scripts/build_brochure_chunks.py` 2회(`--download` 없이): 두 번 모두 158개(잉크젯 106·레이저 52, 표 행 123, 각주 조각 17), `data/processed/brochure_chunks.jsonl` SHA-256 `6544de73003836f2fe404151add1868dad411c155a02810d16314f4ee84ac667`. 앞선 독립 재빌드와 위 Codex 기록의 값과 같다.
  - 단위 테스트 `python -B -m unittest discover -s tests`(격리 모드 `-I` 래퍼로 실행): `Ran 545 tests ... OK`, 건너뜀 0(브로슈어 테스트 5개 포함).
- 공식 경로와 필드 대조(코드 읽기 + 청크 파일 집계 + 오프라인 함수 호출 시험, 실측):
  - 같은 것: `chunk_id` 형식 `{document_id}:p{쪽:04d}:{순번:03d}`, 158개가 모두 다르고 설명서·가이드 ID와 겹침 0. `page_pdf`는 1부터 센 PDF 쪽(잉크젯 1·3~8쪽, 레이저 1~6쪽), `page_pdf_end`=`page_pdf`. `text` 첫 줄은 가이드와 같은 꼴(`브로슈어 > 절 [> 소절]`). `applicable_models`는 브로슈어 대상 모델 안에만 있고 빈 목록 0.
  - 다른 것(그대로 넣으면 생기는 일, 통합 단계에서 고칠 것):
    1. 공식 경로는 브로슈어 파일을 읽지 않는다(`_chunks()` = 설명서 + 가이드). 브로슈어를 넣는 곳(별도 파일·별도 임베딩 저장본)이 아직 없다.
    2. 공식 문서 ID는 `configs/sources.yaml`에서만 읽는다(`OFFICIAL_DOCUMENT_IDS`). 브로슈어 청크의 `official_document_id` 필드는 읽지 않는다. 시험: `_citation` KeyError, `team_agent_api._official_chunk_id` ValueError, `Evidence.document_id` 허용 목록(4개)에 `BRO-*`가 없어 ValidationError. 브로슈어 청크가 검색 결과에 하나라도 들면 공식 응답이 실패한다.
    3. 문서 연결: `documents_for`·`search_document_filter`·`primary_document`가 브로슈어 문서를 모른다. 모델을 말한 질문은 브로슈어를 검색하지 않는다. '모델 목록에 없음' 교차 표시·문서 균형은 브로슈어를 다른 제품군 문서로 본다.
    4. 각주: 공식 경로의 각주 처리(각주 번호 잇기·같은 쪽 각주 줄 더하기·근거 줄이기에서 각주 지키기)는 `주N)` 줄과 숫자 표시만 읽는다. 브로슈어 각주는 따로 된 청크(`각주 i: …`, 로마 숫자·`#`·`^`·`+`)이고 행은 `footnote_chunk_ids`로 가리킨다. `주N)` 꼴은 0/158. 각주 참조 28개 중 16개는 다른 쪽(7→6쪽 10개, 1·3·5→6쪽 6개)이고, 같은 쪽 12개도 각주 청크의 소절(`측정 조건 및 각주`)이 행과 달라 `context_keep_hit_groups`에서 빠진다. 시험(공식 설정 값으로 쪽 근거 만들기, 중심 = 각주를 가리키는 청크): 28개 중 근거에 들어간 것 0개.
    5. 이름 충돌: 공식 경로의 `footnote_chunk_ids`는 '근거 글에 더한 각주 줄의 출처'라는 근거 묶음 키다. 근거 묶음은 중심 청크를 복사하므로 브로슈어 행의 같은 이름 필드가 남는다. 시험: 7쪽 행 근거에서 글을 보내지 않은 6쪽 각주 청크가 `generation_context_chunk_ids`에 '보낸 근거'로 기록됐다.
    6. `cells` 모양: 공식 경로(표 직답·거부 구제·직접 사양·비교 행)는 '앞 칸 = 행 이름, 마지막 칸 = 값'으로 읽는다. 브로슈어는 `{"항목": 행 이름, 모델명: 값, …}`이다. 잉크젯 2모델 행 44개는 DCP-T830DW 값이 행 이름으로, MFC-T930DW 값이 값으로 읽힌다. 시험: DCP-T830DW 칸이 `-`인 팩스 행(이런 행 8개) 하나에서 `_spec_row_match`가 MFC-T930DW 값을 DCP-T830DW 값으로 돌려줬다(직접 만든 질문 3개 모두, 평가 질문 아님).
    7. 전체 청크 목록에 그냥 더하면 BM25 IDF·질의 정규화 어휘·사양 행 이름 목록(설명서+가이드 61개에 브로슈어 51개 추가)이 바뀌어 설명서 질문의 검색도 달라질 수 있다. `scripts/run_eval.py`의 데이터 기록(`data_identity`)에도 브로슈어 파일이 없다.
    8. `section_path`가 두 단계(`["브로슈어", "사양표"|"제품 소개"]`)뿐이라 쪽이 달라도 같은 절로 본다. 시험: 공식 설정(`context_continuation_chars: 400`)에서 잉크젯 6쪽 표(DCP-T730DW) 행을 중심으로 하면 7쪽의 다른 표(DCP-T830DW·MFC-T930DW) 청크 6개가 '같은 절이 이어짐'으로 붙었다(소개 3→4쪽도 3개).
  - 영향 작음: `page_label`은 PDF 쪽 그대로(공식 budget 경로는 읽지 않음), `version`은 SHA-256 앞 12자리(가이드와 같음, 공식 경로는 읽지 않음), 근거 머리의 문서 이름표(`document_labels`)에 브로슈어가 없어 내부 ID가 그대로 보인다.
- 미해결: 위 1~8은 코드를 바꾸지 않았다. `BRO-INKJET-T830`·`BRO-LASER-L2805`(`configs/brochures.yaml` 값)를 포털이 근거 ID로 받는지는 확인하지 않았다.
- 다음(제안): 기본 끔 스위치로 브로슈어 전용 로더·임베딩 저장본을 넣고, `brochures.yaml` 문서를 제품군·공식 ID·`Evidence` 허용 목록에 연결한다. 각주 청크를 `footnote_chunk_ids`로 따라가 함께 보내고 인용하며, 청크 필드 이름이 근거 묶음 키와 겹치지 않게 읽을 때 바꾼다. 2모델 행의 `cells` 읽기와 쪽 이어짐 판단(표·소개 블록 단위 절 경로)도 보정한다. 스위치를 끈 상태가 지금 `main`과 같은 요청인지 먼저 증명한다.

### 2026-11-26 — Claude (워크플로 요청, 안중섭 스레드) · 제품 브로슈어 검색 통합 (스위치 `retrieval.include_brochure_documents`, 기본 `false`, 로컬 브랜치 `feat/1126-brochure-integration`, 푸시·PR 안 함)

- 한 일: 바로 위 기록의 문제 1~8을 계획서(Step 1~10)대로 고쳤다. 스위치를 끄면(기본값) 새 코드 경로는 실행되지 않고 브로슈어 파일과 `configs/brochures.yaml`의 `search`도 열지 않는다. 켜면 브로슈어 모델(DCP-T730DW·DCP-T830DW·MFC-T930DW·MFC-L2805DW) 질문에서 브로슈어를 함께 검색한다.
  - 1·7 (읽기·색인): 새 로더 `_brochure_chunks()`는 켰을 때만 `data/processed/brochure_chunks.jsonl`을 연다. 벡터는 브로슈어 조각 파일 해시 이름의 별도 저장본이다. 설명서·가이드 색인(BM25, 사양 행 이름, 질의 정규화 어휘, 절·절차 색인)은 지금처럼 설명서+가이드로만 만들고, 브로슈어를 찾는 질문에만 전체 색인(`_bm25_all`·`_spec_bm25_all`·`_vector_all`)을 쓴다.
  - 2 (공식 ID): 켰을 때 로더가 `BRO-INKJET-T830`·`BRO-LASER-L2805`를 공식 ID 표에 더한다. API `Evidence.document_id` 허용 목록과 화면 문서 이름에도 넣었다. `models.official_document_ids()`는 그대로 4개다.
  - 3 (문서 연결): 새 모듈 `src/brag/brochures.py`(등록 정보·경로 규칙). 경로 규칙은 `configs/brochures.yaml`의 `search`(`question_terms: [브로슈어, 카탈로그]`, `routing: covered`)다. 문서 균형과 평가 지표('다른 매뉴얼 인용')는 브로슈어를 같은 제품군 설명서로 본다.
  - 4·5 (각주): 메모리에서 `footnote_chunk_ids`를 `note_chunk_ids`로, `models_source`를 `brochure_listed`로 바꿔 읽는다(파일은 그대로). 근거를 다 만든 뒤 각주 글 줄 `(각주, PDF 6쪽) …`을 붙이고, 각주 청크를 보낸 근거 기록과 인용에 넣는다. 그래서 7쪽 행 답이 6쪽도 인용한다.
  - 6 (`cells`): 표 직답·직접 사양·두 설명서 비교 키가 브로슈어 행을 건너뛴다. '브로슈어'·'카탈로그'를 말한 질문은 표 사실 찾기와 표 직답을 건너뛰고 생성 모델이 답한다.
  - 8 (쪽 이어짐): 브로슈어 근거에는 다음 쪽 이어짐·쪽 넘김 행·앞쪽 범위 안내·같은 쪽 추가 채움을 붙이지 않는다.
  - 더한 것: 질문 모델이 하나도 없는 브로슈어 청크는 검색 채널마다 `k + 뺄 개수`개를 찾은 뒤 빼고, 같은 쪽 채움에서도 뺀다. 프롬프트 머리 이름 '잉크젯 브로슈어'·'레이저 브로슈어', 범위 표시 `[브로슈어 기재 모델: …; 다른 모델 미지원 근거 아님]`, 브로슈어 근거를 보낼 때만 budget 지시에 붙는 규칙 한 단락(실제 API로 시험하지 않은 문안, 제안). warmup·`scripts/build_official_index.py`·`scripts/run_eval.py`(`data_identity.brochures`)도 켰을 때만 브로슈어를 다룬다.
- 커밋(작성자 Claude): `bc1a366`(등록 정보·로더), `2506dcc`(검색 경로·질문 모델 거르기), `c7eb64f`(근거 묶음 보호·각주), `68cc941`(프롬프트·API·도구), `2ec27ba`(테스트), 그리고 이 기록이 든 문서 커밋.
- 바꾼 파일: `src/brag/brochures.py`(새 파일), `src/brag/official_pipeline.py`, `src/brag/context_builder.py`, `src/brag/openai_models.py`, `src/brag/metrics.py`, `app/team_agent_api.py`, `app/screen_b.py`, `scripts/build_official_index.py`, `scripts/run_eval.py`, `configs/official.yaml`, `configs/brochures.yaml`, `tests/test_brochure_pipeline.py`(새 파일), `docs/data_contract.md`(2.2절·3절), `README.md`("제품 브로슈어 2종"), `AI_WORKLOG.md`.
- 검증(실측, API 호출 없음):
  - 단위 테스트 `python -B -m unittest discover -s tests`: `Ran 573 tests ... OK`(기존 545 + 새 28). 비교용 `a3a23e3`은 540개 통과.
  - 새 테스트가 정말 잡는지: 브로슈어 가드 20곳을 하나씩 되돌린 복사본 20개에서 새 테스트 파일을 돌렸다. 20개 모두 실패로 잡혔다.
  - 브로슈어 조각 재빌드: `search` 블록을 더한 뒤에도 158개, SHA-256 `6544de73…ac667` 그대로.
  - 끈 상태 = `a3a23e3`:
    - 계획서 5절 방식(BM25 순서와 실제 API 실행 로그의 순서 r1·r2, 결과 파일 17개, 질문 실행 869번): 프롬프트·생성 요청 전체·질의 임베딩 입력·순위·인용·상태·입력 글자 해시 차이 0.
    - 실제 생성기에 가짜 openai 모듈과 해시로 만든 가짜 벡터를 넣고 공개 질문 330개를 돌렸다. 생성 요청·검색 기록(시간 값 제외)·결과 JSON이 바이트 단위로 같다.
    - 두 경우 모두 브로슈어 파일을 열지 않았다. 도구 복사본에서는 비공개 세트 항목(reason30b·max15·max15b)을 지웠다(그 파일은 열지 않음).
    - 계획서(PLAN.md)·비교 도구·아래 브로슈어 개발 질문 36개는 Claude 세션의 임시 폴더에 있고 저장소에는 커밋하지 않았다. 결과는 ID·개수만 적는다.
  - 켠 상태(오프라인, BM25만, 가짜 생성기 — 벡터 효과와 답 품질은 실제 API로만 보인다):
    - 공개 9개 세트 463번 실행: 브로슈어를 찾은 질문 213, 요청이 바뀐 질문 213, 찾지 않았는데 바뀐 질문 0. 생성에 보낸 설명서 정답 쪽은 합계 530/596 → 530/596이다. 문항별로는 빠진 문항 3개(`novel-1124-23`, `ho-spec-009`, `R26-02`)와 새로 든 문항 3개(`ext-complex-004`, `var-hd-multi-001-2`, `var-hd-procedure-003-2`)가 있다. 빠진 원인은 브로슈어 근거가 budget 근거 자리 하나를 차지한 경우 2개, 순위가 밀린 경우 1개다. 입력 글자 −1.1%.
    - 직접 만든 브로슈어 개발 질문 36개(`bro26`, 비공개 세트 아님, 공식 ID를 내부 ID로 바꿔 비교): `covered`에서 35/36 문항이 브로슈어를 찾았다. 브로슈어 정답 쪽이 순위 5위 안 36/44, 생성에 보냄 37/44(끔 0/44)이고, 각주 질문 6/6이 각주 청크를 보냈다. 질문 모델이 아닌 브로슈어 청크가 기록에 나온 수 0. 설명서 정답 쪽은 20/27 → 19/27(`BRO-DEV-30`)이다. `mentioned`는 36문항 모두 '브로슈어'를 말하지 않아 끔과 같다.
    - 계획서 6절 기준(제안: 공개 세트에서 설명서 정답이 빠진 문항이 0~1개일 때만 `covered`)에는 3문항이라 못 미친다. BM25만의 결과다. 그래서 기본값 `false`를 유지한다.
- 계획서와 다르게 한 점:
  1. 공식 ID 합치기: 계획서는 import 때 항상 합치라고 했다. 그러면 끈 상태에서도 `configs/brochures.yaml`을 읽게 되어 "끄면 새 파일을 열지 않는다" 조건과 부딪힌다. 그래서 켰을 때 로더 안에서 합친다. API 허용 목록 테스트도 `official_document_ids()` + 브로슈어 ID와 비교한다.
  2. `_base_chunks()`는 캐시하지 않는다. 끄면 `_chunks()[0]` 객체를 그대로 돌려준다. 기존 테스트가 `op._chunks`를 바꿔 끼우는 방식과 맞추려고 했다.
  3. `retrieve()`는 같은 쪽에서 더한 후보(`page_hits`: 표 행 이름 맞추기, 조건별 같은 행 등)와 `context_anchor_id`에서도 뺄 청크를 지운다(추가).
  4. `build_page_contexts(drop_ids=…)`는 멤버를 고른 뒤 빼지 않는다. 고르기 전에 그 쪽 청크 목록에서 빼고, 앵커가 뺄 청크면 그 쪽을 건너뛴다. 글자 한도를 남은 청크에 쓰게 하려는 것이다.
  5. `attach_brochure_notes`에 `drop_ids`를 더해 질문 모델이 없는 각주는 붙이지 않는다.
  6. budget이 아닌 경로: 각주를 붙인 근거를 `sent_contexts`로 돌려줘 인용이 그 묶음에서 나오게 했다. 청크 모드 프롬프트의 범위 줄에도 브로슈어 표시를 넣었다.
  7. 경로 설정 확인 함수는 `search_settings()`(공개 이름)다. warmup이 이 함수로 경로 설정도 확인한다(`brochure_routing`).
  8. `scripts/run_eval.py`의 데이터 기록을 `official_data_identity()`로 묶어 테스트할 수 있게 했다. 끈 실행의 기록 내용과 순서는 같다.
  9. 테스트를 더했다. 평가 지표·문서 균형 테스트(16번)와 쪽 근거 `drop_ids` 단위 테스트다. 9번의 `_direct_specification` 대조 질문은 행 이름 전체('(vi)' 포함)를 말한다. 그래야 가드 없는 설명서 복사본이 값을 읽는다.
- 미해결:
  - 실제 API로 재지 않은 것: 브로슈어 규칙 문안, 켰을 때의 점수·토큰·지연.
  - 공식 ID `BRO-*`와 `retrieved_chunk_ids` 형식(`BRO-INKJET-T830#p7#25`)은 주최 측 확인 전이다.
  - 근거가 인용되면 답이 각주를 쓰지 않아도 각주 쪽이 함께 인용된다. evidence 5개 한도에서 한 자리를 쓸 수 있다.
  - BM25의 IDF·평균 길이와 질의 정규화 어휘(bm25_query_normalize)에는 뺀 청크가 들어 있다. 벡터는 정확히 같다.
  - budget이 아닌 프로필(standard·adaptive)에는 브로슈어 규칙이 없다. 보낸 근거 기록(`generation_context_chunk_ids`)도 원래 그 경로에는 없다.
  - `parallel_table_rows`(조건별 같은 이름 행)는 브로슈어에서 따로 막지 않았다. 같은 쪽에서 더한 행 가운데 뺄 청크는 지워진다.
  - `covered`는 공개 질문 실행의 절반 가까이(463번 중 213번)를 브로슈어로 보낸다. 오프라인 기준으로 설명서 정답 쪽이 빠진 문항이 3개 있다.
  - 검토자 참고: `configs/official.yaml`에 키 하나(`include_brochure_documents: false`)가 늘어서 평가 실행 기록의 설정 해시(`config_hash`)는 바뀐다. 동작이 같다는 것은 위 요청 해시 비교로 확인했다.
- 다음(제안):
  - 키가 있는 클라우드 실행기에서 계획서 6절 B를 한다. 끔·켬 각 2회(직접 만든 36문항, DEV 10, dev112 또는 브로슈어 모델 부분), HTTP 한 번이다. 그 뒤 팀원이 비공개 브로슈어 세트를 돌린다. 숫자가 좋으면 기본값을 바꾸는 한 줄 PR을 따로 낸다.
  - 설명서 정답이 밀려나면 `routing: mentioned`로 바꾸거나 브로슈어 근거 자리 수를 제한하는 방안을 검토한다.
  - PC 배포는 README "제품 브로슈어 2종"의 ①②③ 순서와 해시 확인 뒤 서버를 다시 시작한다(안중섭).

### 2026-11-27 — Claude (안중섭 요청) · 브로슈어 검색 통합 코드 검토 반영, PR 준비 (브랜치 `feat/1126-brochure-integration`, 스위치 기본 `false` 유지)

- 한 일: 바로 위 통합(`8457ee5`)을 다른 Claude가 따로 검토했다(11/26 밤, 결론 "꺼진 채로 내도 됨", 막을 문제·큰 문제 0, 작은 문제 3). 그중 2개를 고쳤다.
  1. `tests/test_brochure_pipeline.py`의 나쁜 파일 테스트 두 경우(옛 `official_document_id`, `document_type`)가 다른 이유(chunk_id 중복 검사)로 통과하던 것을 고쳤다. 같은 청크 자리를 바꾸고, 경우마다 그 검사의 메시지로 확인한다.
  2. `docs/data_contract.md`와 위 기록의 BM25 문장: 뺀 브로슈어 청크가 IDF·평균 길이뿐 아니라 질의 정규화 어휘(`bm25_query_normalize`)에도 들어 있다고 바로잡았다.
  - 고치지 않은 것(선택 사항): 같은 요청의 6쪽·7쪽 근거가 같은 각주를 가리키면 각주 글 줄이 두 번 나간다(검토 실측: 브로슈어로 보낸 201문항 중 2문항, 인용 중복은 없음). 실제 API 시험 중인 코드와 같게 두려고 이번에는 바꾸지 않았다.
  - 경로 기본값은 `routing: covered` 그대로 둔다. 스위치가 꺼져 있어 지금은 아무것도 바뀌지 않는다. 오프라인 검사(BM25만)는 `mentioned`를 권했지만, `mentioned`는 '브로슈어'라는 말이 없는 질문을 브로슈어로 보내지 않아 직접 만든 36문항이 모두 끔과 같아진다. 켤지·어느 경로로 켤지는 실제 API 결과로 정한다.
- 바꾼 파일: `tests/test_brochure_pipeline.py`, `docs/data_contract.md`, `AI_WORKLOG.md`.
- 검증(실측): 전체 단위 테스트 `Ran 573 tests ... OK`. 고친 테스트는 두 검사를 각각 끈 복사본에서 실패로 잡힌다(전에는 둘 다 통과). 코드(`src/`, `app/`, `configs/`)는 바꾸지 않았으므로 끈 상태 = `a3a23e3` 증명(869번 차이 0)은 그대로다.
- 실제 API(클라우드 실행기, `8457ee5` 끔·켬, 8개 세트 × 2회): 답 1,196개는 11/26 22:35~23:10에 실패 없이 끝났다. 채점은 dev112에서 채점 모델이 프롬프트 하나를 정책 이유로 거부해 멈췄다(11/27 아침 dev112를 뺀 세트로 다시 채점 중). 결과는 PR 대화에 붙인다.
- 미해결: 위 기록의 미해결 그대로(공식 ID `BRO-*` 주최 측 확인 전, 각주 인용이 evidence 자리를 쓸 수 있음, `covered`에서 오프라인 설명서 정답 쪽이 빠진 3문항).
- 다음: 실제 API 표로 켤지 정한다. 켜면 `configs/official.yaml`의 `retrieval.include_brochure_documents: true` 한 줄 PR을 따로 내고, PC에서 README "제품 브로슈어 2종" 순서(브로슈어 조각 만들기·해시 확인·서버 다시 시작)를 한다(안중섭).

### 2026-11-27 — Claude (안중섭 요청) · 제품 브로슈어 스위치 켜기 (`retrieval.include_brochure_documents: true`, 브랜치 `feat/1127-brochure-on`, PR #54 위)

- 한 일: 실제 API 4차 결과로 `configs/official.yaml`의 `retrieval.include_brochure_documents`를 `true`로 바꿨다. 어떤 질문에서 브로슈어를 찾을지는 `configs/brochures.yaml`의 `routing: covered` 그대로다. 실행 코드(`src/`, `app/`, `scripts/`)는 바꾸지 않았다. 그래서 켠 서버는 실제 API 4차에서 켬으로 돌린 `8457ee5`와 같은 코드·같은 설정으로 돈다(`8457ee5`와 다른 곳은 설정 파일의 스위치 줄과 주석뿐, `git diff --stat 8457ee5 -- src app configs scripts`로 확인).
- 실제 API 4차(실측). 클라우드 실행기에서 `8457ee5`를 끔·켬으로 각 2회 돌렸다. 점수는 문항마다 두 번 중 낮은 쪽으로 0.7×답변 + 0.3×근거이고, AI 채점이며, 끔·켬을 한 채점 세션(11/27 08:06 KST)에서 채점했다.

  | 세트 | 끔 | 켬 | 차이 | 답 가능한데 거부 끔→켬 | 문항당 토큰 끔→켬 |
  |---|---:|---:|---:|---:|---:|
  | 직접 만든 브로슈어 36 | 54.4 | 88.0 | +33.6 | 8 → 0 | 3,021 → 3,047 |
  | fresh30 | 90.7 | 88.4 | −2.3 | 1 → 1 | 3,179 → 3,152 |
  | reason30 | 81.8 | 80.6 | −1.2 | 0 → 0 | 3,726 → 3,710 |
  | probe31 | 100 | 100 | 0 | 0 → 0 | 1,949 → 1,949 |
  | reason30b (처음 보는 세트) | 74.7 | 74.1 | −0.6 | 2 → 2 | 4,456 → 4,474 |
  | max15 (처음 보는 세트) | 65.8 | 69.4 | +3.6 | 0 → 0 | 4,627 → 4,634 |
  | max15b (처음 보는 세트) | 66.5 | 64.2 | −2.3 | 0 → 0 | 4,867 → 4,878 |

  - 브로슈어 36문항 중 '브로슈어만' 9문항: 답변 5.6/11.1% → 94.4/94.4%. Hit@5 21/32 → 32/32. 답 1,196개 중 실패 0.
  - 설명서 6세트는 평균 −0.5점이다(회차 흔들림 ±1~2점 안). fresh30의 −2.3점은 모두 F25-08 한 문항이다. Day-4 기대 답은 '근거 없음'인데 켬에서는 브로슈어 값으로 답했다. dev112의 ext-no_evidence-005도 같은 경우다. 브로슈어가 들어온 지금은 두 기대 답을 사람이 다시 봐야 한다(제안).
  - 진짜로 나빠진 문항은 dev112의 novel-1124-03이다(끔은 답함, 켬은 2회 모두 거부). 브로슈어 근거가 설명서 근거 자리를 밀어낸 경우다. 설명서 근거는 끔과 같게 두고 브로슈어 근거만 뒤에 붙이는 보완안을 따로 만드는 중이다(로컬, 미측정).
  - dev112는 채점 모델이 프롬프트 하나를 정책 이유로 거부해서 채점하지 못했다. 답한 문항 수는 끔·켬 모두 96/112다(실측).
- 테스트 고침(무엇을 시험하는지는 그대로). 기본값이 켬이 되자, 가짜 설명서 청크로 설명서·가이드 경로만 보던 테스트가 실제 `data/processed/brochure_chunks.jsonl`을 읽었다. 파일이 있으면 가짜 색인에 실제 브로슈어 청크가 섞여 12개가 실패했고, 파일이 없으면 25개 넘게 오류가 났다(실측).
  - 그런 테스트 파일 10개는 모듈 전체에서 브로슈어 스위치를 끈다. `setUpModule`·`tearDownModule`로, `tests/test_team_agent_api.py`와 같은 방식이다. 브로슈어 경로는 `tests/test_brochure_pipeline.py`가 가짜 브로슈어 파일로 따로 시험한다.
  - `tests/test_companion_pipeline.py`의 Sandbox도 브로슈어 스위치를 끄고, 브로슈어 캐시까지 비운다.
  - `tests/test_brochure_pipeline.py`: 기본값 테스트를 '켬'으로 바꿨다. Sandbox는 앞선 테스트가 남긴 상태와 상관없이 설명서·가이드 공식 ID만 둔 채 시작한다.
  - `tests/test_official_pipeline.py`의 두 테스트는 앞선 테스트가 켠 상태로 읽어 둔 브로슈어 캐시도 비운다.
- 바꾼 파일: `configs/official.yaml`, `README.md`, `docs/data_contract.md`, `AI_WORKLOG.md`, 그리고 `tests/` 12개(`test_brochure_pipeline.py`, `test_companion_pipeline.py`, `test_official_pipeline.py`, `test_context_builder.py`, `test_cov26_budget_extra.py`, `test_fix26_fnids.py`, `test_fix26_fnmarks.py`, `test_fix26_rowmatch.py`, `test_fix26_tablecells.py`, `test_fix26_v5.py`, `test_grounding.py`, `test_token_diet.py`).
- 검증(실측, `python -B -m unittest discover -s tests`):
  - 브로슈어 파일이 있을 때: `Ran 573 tests ... OK`.
  - 브로슈어 파일이 없을 때: `Ran 573 tests ... OK`.
  - 데이터 파일이 하나도 없을 때: 실패 2·오류 4·건너뜀 11. 스위치를 끈 `ade601e`와 같은 목록이다.
- 고침(11/27 08:40 KST): README ② 줄의 SHA-256이 한 글자(`ADD1868`의 `D`) 빠진 63자였다. PC에서 해시를 대조하다가 찾았다. 64자 `6544DE73…AC667`로 고쳤다(클라우드 사본 `sha256sum`으로 다시 확인, 실측). 코드·테스트는 바뀌지 않았다.
- **PC에서 할 일(안중섭)**: 이 `main`으로 서버를 띄우기 전에 `data/processed/brochure_chunks.jsonl`을 만들거나 복사한다(SHA-256 `6544de73…c667`). 그다음 `python scripts/build_official_index.py`로 브로슈어 158조각을 임베딩한다. 파일이 없으면 서버가 시작하지 않는다(일부러 그렇게 만들었다). 팀원 PC도 서버나 평가를 돌리기 전에 같은 순서를 한다. 브로슈어 없이 돌려야 하면 스위치를 `false`로 둔다.
- 미해결:
  - 공식 ID `BRO-INKJET-T830`·`BRO-LASER-L2805`와 청크 ID 형식을 주최 측 공지 #735와 아직 대조하지 않았다.
  - F25-08·ext-no_evidence-005 기대 답을 다시 봐야 한다.
  - novel-1124-03 밀어내기는 보완안을 시험하기 전이다.
  - dev112 채점이 남았다.
- 다음: 이 PR은 PR #54 다음에 합친다. 합친 뒤 PC 서버를 새 `main`으로 바꾸고(8004에서 먼저 확인), 그다음 제출한다.
### 2026-11-26 — Claude (양성용 요청) · 평가 기록에 질의 임베딩 호출 남기기

- 배경: 질문 임베딩 캐시(PR #51)를 검증할 때 `scripts/run_eval.py`가 Trace의 `embedding_calls`를 `answers.jsonl`에 저장하지 않아, 캐시 효과(임베딩 호출 감소)가 평가 기록과 개인 분석 대시보드에 보이지 않았다.
- 변경 파일(브랜치 `fix/1126-eval-embedding-calls`, 기준 `ee690a2`):
  - `src/brag/runner.py`: `answers.jsonl` 레코드에 `embedding_calls`를 추가했다. `tokens`·`cost`·`calls`(공식 usage)는 그대로 생성 호출만 합산한다.
  - `src/brag/metrics.py`: `usage`에 `embedding_calls`·`embedding_input_tokens`·`embedding_calls_without_usage`를 더하고 보고서 표에 한 줄을 넣었다. 필드가 없는 옛 실행은 0이 아니라 `null`(미기록)로 둔다.
  - `tests/test_eval.py`: 테스트 2개를 추가했다(임베딩 호출 기록과 usage 분리, 옛 기록은 미기록).
  - `docs/data_contract.md`: 답변 로그 예시와 필드 설명.
- 검증과 실제 결과:
  - 전체 테스트(실측): 데이터 폴더 없이 6 failed, 520 passed. 같은 6개가 수정 전 `main`에서도 실패해, 데이터가 필요한 테스트임을 확인했다. `data/processed`·`indexes` 연결 후 537 passed, 181 subtests passed. `compileall src` 통과.
  - 실제 API(DEV 10, 래퍼 없음, `1126_evalemb_main`): 임베딩 호출 10 / 입력 토큰 607, 생성 호출 10, 공식 usage 합계 11,339(임베딩 미포함), 오류 0.
  - PR #51과 합친 임시 작업 폴더(실측): 테스트 542 passed. 캐시 켬(이미 저장된 벡터) DEV 10에서 임베딩 호출 0으로 기록됐다. 두 PR은 코드 충돌 없이 합쳐진다(`git apply` 통과). 임시 폴더는 삭제했다.
  - 개인 분석 대시보드(8767)에서 `1126_evalemb_main` 실행의 "생성 호출 기록 10 / 임베딩 호출 기록 10"이 래퍼 없이 표시되는 것을 확인했다.
- 미해결/다음:
  - (해결) Trace의 `failed_calls`도 같은 PR에서 남기도록 했다. 아래 기록 참고.
  - PR #51과 이 PR은 둘 다 `AI_WORKLOG.md` 끝에 기록을 더해서, 나중에 병합하는 쪽에서 기록 순서만 맞추면 된다.

### 2026-11-26 — Claude (양성용 요청) · 평가 기록에 usage 없는 생성 호출(`failed_calls`) 남기기

- 같은 브랜치 `fix/1126-eval-embedding-calls`(PR #52)에 이어서 했다. 공식 API 서버(`app/team_agent_api.py`)는 이미 실패 호출을 로그에 남기는데, 평가 실행기만 `failed_calls`를 버리고 있었다.
- 변경: `src/brag/runner.py`(`answers.jsonl`에 `failed_calls`), `src/brag/metrics.py`(`usage`에 `failed_generation_calls`·`questions_with_failed_calls`, 보고서 한 줄, 옛 실행은 `null`), `tests/test_eval.py`(테스트 1개), `docs/data_contract.md`.
- 검증(실측): 전체 테스트 538 passed, 181 subtests passed. `compileall src`, `git diff --check` 통과.
- 실제 코드 경로 확인(실측, 비용 없음): `OPENAI_BASE_URL`을 닫힌 로컬 포트로 두고 DEV 2문항을 `run_eval.py`로 실행했다(`runs/1126_failedcalls_offline`, Git 제외). 두 문항 모두 `generation_error`, 시도 2회이고, 문항마다 실패 생성 호출 2개(사유 `연결·시간 초과: APIConnectionError`)와 실패 임베딩 호출 2개가 기록됐다. 토큰 합계는 0이다. 일부러 실패시킨 실행이라 개인 분석 대시보드 폴더에는 복사하지 않았다.
- 다음: PR #52 리뷰. 병합 후 새 평가부터 두 필드가 남는다. 이전 실행 기록은 다시 만들지 않는다.
### 2026-11-26 — Codex (조영우 요청) · Day-5 PDF 6종 시험용 검증 30문항

- 변경 파일: `eval/heldout_mixed30_1126_questions.jsonl`, `eval/README.md`, `AI_WORKLOG.md`.
- 작성: 공식 PDF만 사용해 브로슈어 범위 밖 모델 10문항, 복수 문서 12문항, B26 표현 변형 8문항을 구성했다. 10개 대상 모델을 모두 포함했다. 브로슈어 2종을 공식 URL로 받고 SHA-256을 공지와 대조했다. 잉크젯 6·7쪽, 레이저 5쪽 표는 좌표와 머리글 열의 교차 범위 및 페이지 그림을 함께 대조했다.
- 독립 검증: 별도 검토가 PDF 원문·쪽 그림에서 모델 범위, 다른 조건 값, 질문의 모호성, 동일 문항을 반박 점검했다. 반박 단계 수정 10문항, 제외 0문항. 근거 없음 3문항은 PDF 6종에서 관련 용어와 모델 범위를 검색했다.
- 검증 실측: 30개 JSONL 파싱, 순서·필드·출처 ID·PDF 쪽·인쇄 쪽·변형 원문 ID·기존 질문과 정규화 완전일치 검사 통과. RAG·유료 API·채점·과거 `runs/` 열람은 미실행.
- 미해결: 공식 시스템 실행과 성적은 미검증. 표현 변형 8개는 연습용과 같은 사실에 기반하므로 신규 22개와 구분한다. 근거 없음 판정 범위는 지정된 PDF 6종으로 제한된다.
- 다음: 설정과 제출 후보를 고정한 뒤 이 세트를 한 번만 평가한다. 문항별 코드나 설정 보정에 사용하지 않는다.
### 2026-11-27 — Claude (조영우 요청) · PR #42 main 충돌 해결과 문항 사용 이력 기록

- 변경 파일: `AI_WORKLOG.md`(main 병합 충돌 해결, 두 쪽 기록 모두 보존), `eval/README.md`(사용 이력 표시).
- 사용 이력(실측): Claude 실험 질문 파일(`q116`·`unseen55`·`x23`·`x24`)과 대조했다. H26-01~10이 11/26~27 실험에 쓰였다(H26-04는 PR #45 전후 비교에도 쓰임). H26-11~30은 어떤 실험 묶음에도 없다.
- 결정: 독립 확인 집계는 H26-11~22(브로슈어+설명서·가이드 12문항)만 쓴다. H26-23~30(B26-01·02·04·06·07·08·12·16 표현 변형)은 표현 바꿈 견고성으로 따로 본다. H26-01~10은 개발용으로 본다. 브로슈어 보완(#55 후속)과 제출 후보를 고정하기 전에는 H26-11~30을 돌리지 않는다.

### 2026-11-27 — GPT (양성용 요청) · PR #55 설명서 근거 밀림 회귀 방어 후보

- 원인 검토: 브로슈어 ON에서 검색 후보 15쪽 및 budget 생성 근거 4~8개를 브로슈어가 차지하면 설명서·가이드의 필요한 근거가 빠질 수 있다. 특정 문항 novel-1124-03의 부당 거부는 기존 작성자 API 기록이며, 본 검토 환경에서 직접 재현한 수치는 아니다.
- 변경: 일반 질문에서 검색 상위 5위는 그대로 유지하고 이후 후보에 설명서·가이드 자리를 확보한다. budget 생성의 설명서 선택을 먼저 보존하고 겹치는 브로슈어를 최대 2개 뒤에 추가한다. 브로슈어를 직접 요구하는 질문은 기존 선택 순서를 보존한다. 설정 brochure_context_extra 추가.
- 수정 파일: src/brag/official_pipeline.py, configs/official.yaml, tests/test_brochure_pipeline.py, AI_WORKLOG.md.
- 검증: GitHub 정적 코드 검토 및 회귀 테스트 4개 작성. 전체 Python 테스트, 실제 API OFF/ON 비교, 운영 파일·해시·공식 ID 확인은 미실행이다. 이번 커밋을 실제 API 품질 개선 실측으로 해석하지 않는다.
- 미해결: 설명서 문항의 거부 해소 및 브로슈어 36문항·기존 6세트의 답변/근거 점수, Hit@5, P95, 호출 토큰 수를 동일 조건으로 재실행해야 한다. 운영 브로슈어 청크 및 공식 ID 확인 전에는 기본 ON 병합을 보류한다.

### 2026-11-27 — PR #55 회귀 테스트 독립성 보완 (양성용 요청)

- 사용자 실행 결과: `python -B -m unittest discover -s tests -p test_brochure_pipeline.py -v`에서 32개 중 31개 통과, 1개 오류. 새로 추가한 `test_actual_budget_generation_sends_manual_first_and_keeps_citation_numbers`가 실제 `data/processed/companion_chunks.jsonl`에 접근해 `FileNotFoundError` 발생.
- 조치: 해당 테스트에 `_chunks`와 `_brochure_drop_ids`의 가짜 데이터 주입을 추가해 테스트 환경이 운영 설명서·가이드·브로슈어 파일에 의존하지 않도록 수정. 운영 코드 변경 없음.
- 검증: 사용자 최초 31/32 결과 실측, 수정 이후 Python 재실행은 아직 미실행. 전체 테스트 및 실제 API 회귀 점수 검증은 계속 필요.

### 2026-11-27 — GPT (양성용 요청) · PR #55 전체 단위 테스트의 파일 의존성 격리

- 사용자 실행: `python -B -m unittest discover -s tests` 580건 중 579건 통과, 1건 오류. `test_official_pipeline.BudgetGeneration.test_keeps_a_relevant_section_lead_and_remaps_its_citation`에서 실제 `companion_chunks.jsonl` 파일 누락으로 FileNotFoundError 발생.
- 조치: 해당 테스트에 설명서 쪽 확장·렌더·브로슈어 각주 로딩을 끄는 테스트 한정 설정/모의를 추가. 테스트 본래 범위(절 선행 근거 선정 및 원본 인용 번호 매핑)는 유지. 운영 코드·전역 설정·파일 생성 없음.
- 검증: 기존 580건 중 579건 통과는 사용자 실측, 수정 커밋 재시험은 미실행. 실제 API 품질·운영 데이터 확인도 미실행. 병합 전에 다시 검증할 것.

### 2026-11-26 — Claude (워크플로 요청, 브로슈어 통합 후속) · 브로슈어 꼬리 병합 `search.merge: tail` (만들 때 기본 `unified`, 로컬 브랜치 `exp/1126-bro-tail`, `8457ee5` 위. 11/27 PR #55로 옮김, 아래 11/27 기록 참고)

- 한 일: 브로슈어를 켰을 때 찾은 브로슈어 근거를 설명서 근거와 합치는 두 번째 방식 `tail`을 만들었다. 커밋한 기본값 `merge: unified`는 `8457ee5` 그대로다.
  - `configs/brochures.yaml`의 `search`에 `merge`(unified/tail), `tail_k: 3`, `tail_contexts: 2`, `tail_mode: replace`(replace/append), `tail_min_words: 1`. `brochures.search_settings()`가 모든 키를 확인한다(모르는 키·틀린 값·`tail_contexts > tail_k` → 오류). 켰을 때만 읽으므로 켠 서버만 warmup에서 멈춘다.
  - `tail`: 브로슈어로 보내는 질문에서 설명서 검색·순위·근거 묶음·budget 근거 고르기는 끈 때와 똑같이 둔다. 브로슈어는 같은 질의로 브로슈어만의 색인(BM25·사양 행 제목 BM25는 IDF를 브로슈어에서만 셈, 벡터는 같은 저장본에 질의 벡터 재사용)에서 따로 찾아 앞 3쪽을 설명서 순위 뒤(16~18위, `brochure_tail: true`)에 붙인다. 생성에는 질문 낱말이 1개 이상 맞는 브로슈어 근거를 2개까지 설명서 근거 뒤에 보낸다. replace는 낱말 채움이 가장 나중에 고른 설명서 근거 자리를 쓰고(앞 세 근거·모델 근거·비교 짝·참조·모델 절·근거 수 늘리기는 안 뺌, 모자라면 더함), append와 다른 profile은 더한다. 각주·브로슈어 규칙·인용은 지금과 같다.
  - 정리: budget 경로의 줄이기·더하기·표시 묶음을 `_budget_selected()`로 뺐다(끈 경로도 이것을 부름). `_budget_context_indices()`에 낱말 채움 번호를 알려 주는 `fill` 인자를 더했다(돌려주는 값 그대로).
- 커밋(작성자 Claude): `53384a3`(설정 키·확인), `2658d14`(꼬리 검색·근거·생성), `4efc60a`(테스트), 그리고 이 기록이 든 문서 커밋.
- 바꾼 파일: `configs/brochures.yaml`, `src/brag/brochures.py`, `src/brag/official_pipeline.py`, `src/brag/context_builder.py`(범위 표시 머리 상수만, 출력 같음), `tests/test_brochure_tail.py`(새 파일), `docs/data_contract.md`(2.2절·3절), `README.md`("제품 브로슈어 2종" 한 줄), `AI_WORKLOG.md`.
- 검증(실측, API 호출 없음, BM25만 + 가짜 생성기. 도구·설계 메모는 Claude 세션 임시 폴더 `bro26/tail/`, 커밋 안 함. 비공개 세트는 열지 않았고 결과는 ID·개수만 적는다):
  - 단위 테스트 `python -B -m unittest discover -s tests`: `Ran 595 tests ... OK`(기존 573 + 새 22). 중간 커밋 `53384a3`·`2658d14`도 각각 573개 통과. 꼬리 코드를 하나씩 망가뜨린 복사본 13개(순위 다시 매김, 제품군 균형, 브로슈어 근거 줄이기 등)를 새 테스트 파일이 모두 실패로 잡았다.
  - 끔 = `8457ee5`: 결과 18개·질문 실행 905번(공개 4세트의 실제 API 로그 순서 r1·r2 + 자연 순서, 공개 9세트, 직접 만든 브로슈어 36문항)에서 프롬프트·요청 전체·질의 임베딩 입력·벡터 검색 인자·순위·인용·결과·기록·보낸 근거 해시 차이 0. 브로슈어 파일·설정을 열지 않았다.
  - 켬 + `merge: unified` = `8457ee5` 켬: 499번 차이 0.
  - 켬 + `merge: tail`(replace·append 각각) vs 끔: 브로슈어로 보내지 않은 251번은 모든 필드 차이 0. 보낸 248번(공개 213 + 개발 35)은 설명서 쪽(질의·후보·설명서 순위 항목·설명서 근거 묶음·코드 답 경로·상태·인용·보낸 설명서 근거·프롬프트 근거 글)이 248/248 같았다. append는 근거 번호·'모델별 정보' 꼬리말까지 같고, replace는 자리를 내준 근거만큼 번호가 당겨진다(46문항, 번호와 빠진 근거의 줄만 다름). 지시문은 브로슈어 규칙 한 단락만 더해졌다(241문항). 해시로 만든 가짜 벡터로도 설명서 쪽이 같고 질의 임베딩 계산은 499/499 같았다(꼬리 벡터 검색만 1번 더).
  - 지표(공개 9세트 463번, 끔 대비): 설명서·가이드 정답 쪽 보냄 unified 530/596(빠짐 4번·듦 4번), tail replace 522/596(빠짐 8번 = 6문항 `hd-condition-002`·`hd-partial-001`(각 두 세트)·`F25-18`·`ho-spec-009`·`var-hd-condition-002-1`·`var-hd-partial-001-1`), tail append 530/596(변화 0). 입력 글자 unified −1.05%, replace −3.89%, append +9.64%(브로슈어로 보낸 질문만 +19.6%). 브로슈어 근거를 보낸 문항 unified 114/213, tail 206/213.
  - 개발 36문항(끔 / unified / replace / append): 브로슈어 정답 쪽 보냄 0 / 37 / 43 / 43(44개 중), 순위 5위 안 0 / 36 / 0 / 0(꼬리는 16~18위), 각주 질문 6/6(켠 세 방식 모두), 설명서 정답 쪽 20 / 19 / 19 / 20(27개 중), 다른 모델 브로슈어 청크가 기록에 나온 수 0.
  - 브로슈어 BM25를 전체 색인(`_bm25_all`)에 문서 거르기로 바꾼 (a)안: 개발 36문항 지표 같음, 꼬리 쪽 목록은 248문항 중 101문항에서 다름. 메모리·시간이 덜 드는 브로슈어만의 색인을 남겼다.
- 미해결:
  - 실제 API로 재지 않았다(답 정확도·토큰·지연). 위 숫자는 오프라인 BM25만의 실측이고, 어느 방식이 좋은지는 제안 단계다.
  - 꼬리는 순위 16~18위라 순위 지표(Hit@5 등)는 답이 브로슈어 쪽을 인용해 `evidence_first_ranking`이 앞으로 올릴 때만 본다. `final_k + tail_k`가 20을 넘으면 API `retrieved_chunk_ids`(앞 20개)에서 꼬리가 잘린다(지금 18).
  - 꼬리 항목에는 설명서 항목의 같은 쪽 보강(표 행 이름 맞추기·조건별 같은 행·절차·값 찾기)과 질문 색인·절 제목 색인 채널을 쓰지 않는다.
  - replace는 budget에서만 쓴다. replace는 설명서 정답 쪽 6문항을 잃었다(오프라인).
  - '브로슈어'·'카탈로그'를 말한 질문은 `8457ee5` 규칙대로 코드 답 경로를 건너뛰어 끈 때와 답 경로가 다를 수 있다(공개·개발 세트에는 없었음). 설명서 검색이 아무것도 못 찾고 꼬리만 있으면 끈 때의 정해진 거부 대신 브로슈어 근거로 생성한다.
- 다음(제안):
  - 진행 중인 `8457ee5` unified 실제 API 측정과 같은 질문으로 `merge: tail`(append, replace)을 재서 비교한다. 브로슈어 정답 쪽은 append·replace가 같으니 설명서 정답 손실(replace)과 토큰(append)을 실제 점수로 저울질한다.
  - 기본값은 실제 API 측정 뒤 한 줄 PR로만 바꾼다.

### 2026-11-27 — Claude (안중섭 요청) · PR #55 리뷰 반영: 브로슈어 켬 기본을 꼬리 병합(tail + append)으로, 보내는 브로슈어 표 행에서 질문 모델 칸만 남기기 (브랜치 `feat/1127-brochure-on`, `d4f8bc8` 위)

- 배경: 양성용 님(REQUEST_CHANGES)과 조영우 님 쪽 Codex 리뷰. unified(`8457ee5`)는 11/27 실제 API 4차에서 novel-1124-03 을 켠 두 번 모두 거부했다(브로슈어 근거가 설명서 근거를 밀어냄). 리뷰 조건은 설명서 근거 밀림 해결(예: tail), 같은 질문으로 끔/켬 재측정, PC 자료·공식 ID 확인이었다. 안중섭 님은 10:04 KST 에 "문제 없으면 다시 리뷰 받지 말고 머지"라고 했다.
- 한 일:
  - 꼬리 병합 커밋 4개(위 11/26 꼬리 병합 기록)를 이 브랜치로 옮겼다. `official_pipeline.py` 에는 양성용 님의 `_preserve_manual_ranking`·`_brochure_safe_budget_indices`(`b5ba404`)를 그대로 두었고, 두 규칙은 `merge: unified` 일 때만 동작한다.
  - 기본값: `configs/brochures.yaml` 의 `search.merge: tail`, `tail_mode: append`(브로슈어 SEARCH_DEFAULTS 도 같음).
  - 새 스위치 `search.asked_model_cells: true`: 생성에 보내는 브로슈어 근거(각주 붙이기 뒤)의 표 행에서 질문 모델이 없는 모델 칸을 뺀다(`context_builder.keep_asked_model_cells`, `official_pipeline._brochure_send_contexts`, tail·unified 의 고르기·보내기 네 곳). 묶음 칸(`A / B: 값`)·모델 이름으로 시작하지 않는 칸·행 이름·각주 줄·설명서 근거는 그대로, 청크·인용 ID 그대로.
  - 테스트: `tests/test_brochure_cells.py` 9개 새로. `tests/test_brochure_tail.py` 는 새 기본값과 틀린 값. `tests/test_brochure_pipeline.py` 는 unified 를 확인하는 파일이라 Sandbox 에서 `merge` 만 unified 로 고정했고, 양성용 님 회귀 테스트(`d4f8bc8`)에는 unified 고정 한 줄만 더했다.
  - 문서: README "제품 브로슈어 2종", `docs/data_contract.md` 2.2절(unified 에만 있는 `b5ba404` 규칙, tail 기본값, 질문 모델 칸), `configs/official.yaml` 주석.
- 검증(실측, API 호출 없음, 결과 파일은 Git 밖 scratchpad):
  - 단위 테스트: 브로슈어 조각 파일이 있을 때 611개 OK, 없을 때 611개 OK.
  - 끔(스위치를 false 로 덮어씀) 요청이 main 코드(`78990c6`, `7a25853` 과 코드 같음)와 같다: 869번 질문 실행, 요청·순위·인용 해시 차이 0.
  - 켬 오프라인 BM25 실측(가짜 생성기, 허용 9세트 463번 + 직접 만든 브로슈어 36문항, 브로슈어로 보내는 질문 213번):

    | 방식 | 설명서 정답 쪽 보냄 (596개 중) | 끔 대비 빠짐 / 새로 듦 | 입력 글자 (끔 대비) | 브로슈어로 보내는 질문만 | 브로슈어 정답 쪽 보냄 (44개 중) |
    |---|---|---|---|---|---|
    | 끔 | 530 | – | 0 | 0 | 0 |
    | unified `8457ee5` | 530 | 4 / 4 | −1.05% | −2.1% | 37 |
    | unified + `b5ba404` (`6a47ab4`) | 535 | 1 / 6 | +5.44% | +11.1% | 42 |
    | tail + append, 칸 거르기 전 | 530 | 0 / 0 | +9.64% | +19.6% | 43 |
    | **이번 head** (tail + append + 칸 거르기) | **530** | **0 / 0** | **+9.44%** | **+19.2%** | **43** |

  - 같음 확인: 이번 head 의 끔 = 꼬리 브랜치의 끔(905번 실행, 기록한 모든 값 같음). 이번 head 에서 칸 거르기만 끈 것 = 11/26 꼬리 append(499번, 모든 값 같음) → 옮기기와 `b5ba404`·main(#52) 합치기가 tail 요청을 바꾸지 않았다.
  - 칸 거르기: 79번 실행에서 브로슈어 근거 글만 바뀌었다(바뀐 줄 216개, 뺀 칸 216개, 모두 '질문 모델이 없는 칸 빼기'와 정확히 같음, 행 이름·순서·질문 모델 칸 그대로). 보낸 브로슈어 표 행 가운데 질문하지 않은 모델 칸이 남은 줄 216 → 0.
  - novel-1124-03: 이번 head 는 설명서 근거 4개(622·623·624·444쪽)를 끈 때와 똑같이 보내고 브로슈어 2개를 뒤에 붙인다. unified `8457ee5` 는 444쪽 대신 브로슈어 5쪽을 보냈다. 오프라인은 BM25 만이라 실제 API 의 벡터 순위와 다를 수 있다.
- 미해결:
  - 이번 head 의 실제 API 는 미측정이다(정답률·토큰·지연). 오프라인 입력 글자로 보면 브로슈어로 보내는 질문의 토큰이 늘 수 있다.
  - unified + `b5ba404` 는 설명서 정답 쪽이 끈 때보다 5개 많고 글자가 덜 늘지만, 설명서 근거가 끈 때와 달라지는 문항이 있다(reason30 R26-02 빠짐). 실제 API 로 tail 과 함께 재 볼 만하다(제안).
  - 공식 ID 형식(`BRO-INKJET-T830`, `BRO-LASER-L2805`, `#p7#25`)을 대회 쪽이 받는지는 모른다.
  - F25-08·ext-no_evidence-005 의 기대 답(브로슈어가 들어오며 답할 수 있게 됨)은 장충만 님 확인이 필요하다.
- 다음: 머지 뒤 실제 API 5차(끔 / 새 main, 같은 채점 세션). PC 는 `cache\claude-submit-1127` 을 새 main 으로 옮기고 8004 확인 → 8003 교체 → `check_submission.ps1` → 사전 테스트 → 제출(안중섭).

### 2026-11-27 — Claude (조영우 요청) · 토큰 절약 ① 켜기 + 브로슈어 PR #54·#55 오프라인 검증

- 배경: 11/26 1차(#57) 토큰 조정이 −3.90이었다(정정 뒤 ±0.00). 2차(#63)는 답변 정확도 83.9→73.3%, 토큰 +12%였다. 하지만 1·2차 코드는 274문항 중 6문항만 요청이 달라, 코드로는 설명이 되지 않는다. 서버 상태 확인을 안중섭에게 요청했다(`logs/usage_calls.jsonl`, 당시 커밋·환경변수).
- 변경 파일(브랜치 `perf/1127-token-display-trim`, 기준 `7a25853`): `configs/official.yaml`(스위치 4개 켬, 코드 변경 없음), `reports/1127_token_display_trim.md`(새 파일), `AI_WORKLOG.md`.
- 검증과 실제 결과:
  - 오프라인 글자 수(274문항, 추정 토큰): 표시만 줄이는 묶음 −6.7%, 추가 근거 2→1·쪽당 300자까지 더하면 −10.9%, 0·250자까지 더하면 −15.5%였다. 충만의 PR #53(모델명 약어 −0.6%, 범위 묶음 −1.8%, 실제 API)은 효과가 작아 이번 묶음에 넣지 않았다.
  - 실제 API(개발 평가 116문항×3갈래×2회, 같은 세션 블라인드 채점, 문항별 2회 중 낮은 점수): 기준 87.1, ① 88.8(토큰 −5.2%, p=0.39라 차이는 유의하지 않음), ② 85.8(토큰 −10.0%, 새 거부 R26B-11·R26B-10). ①만 채택한다. 처음 돌렸을 때 `--pipeline`을 빠뜨려 예시 파이프라인이 돌았는데, 비용 없이 버리고 다시 돌렸다.
  - 이 브랜치 설정 = 측정한 ①: 428문항 요청 428/428 같음. 전체 테스트 576 OK. 브로슈어 켬 + ① 오프라인 428문항 오류 0(정확도 미측정).
  - PR #54·#55(로컬, 생성 API 없음): 브로슈어 조각 158개 SHA `6544de73…ac667` 재현. 테스트 576 OK(`e7552cd`·`7a25853` 각각 파일 있음·없음). main 끔 = `a3a23e3` 요청 428/428. 켬에서 대상 밖 모델 0건, 같은 행의 다른 대상 모델 값 칸 62줄. novel-1124-03은 브로슈어 조각이 검색 상위 50개 중 37개를 차지해 정답 청크 `laser_ko:p0623:006`의 벡터 순위가 10→32위로 내려가고, 623쪽 상위 hit 2개가 바뀌어 정답 행이 350자 한도 밖으로 밀렸다. 결과는 PR #54·#55 댓글에 남겼다.
- 미해결: #63 하락 원인(서버 기록 대기). #55는 설명서 순위를 브로슈어와 분리하고 칸을 거르는 보완이 필요하다(제안, 미측정). ①과 #55를 같이 켠 상태의 정확도는 미측정이다.
- 다음: 이 PR 리뷰(1명) 뒤 머지한다. #55 보완이 들어오면 ①+브로슈어 켬으로 테스트와 오프라인 비교를 다시 한다. Day-5 개장 공지(#737 후속)를 확인한다.
- 2026-11-27 리뷰 반영(안중섭 P1·P2): main(`693752b`, #42 포함) 병합 충돌을 두 쪽 기록 모두 보존해 풀었다. "손해 없음" 표현을 "하락이 검출되지 않음(p=0.39)"으로, "처음 보는 55문항"을 "개발 평가 55문항(H26-01~10 재사용)"으로 고쳤다. 최종 인용은 기존 실행 기록으로 비교했다(실측): 정답 쪽 인용 문항 기준 99·99 / ① 99·98(답 가능 102문항 중), 인용 중 정답 쪽 비율 82.1·82.9% / 83.9·83.7%, 2회 모두 정답 쪽 인용 99 / 98, 같은 설정 2회 인용 쪽 일치 98 / 103(116 중).

### 2026-11-27 10:45 KST — Claude (안중섭 요청) · PR #55 에 main `3a77902`(#56 토큰 절약 ①) 합침, 머지 준비

- 작업: main `3a77902`(PR #56: `generation.budget_prompt.short_headers`·`minimal_no_context` true, `retrieval.context_tag_runs: "neutral"`, `context_scope_source_names: false`)를 `feat/1127-brochure-on`에 합쳤다. 충돌은 `AI_WORKLOG.md` 두 곳(현재 상태 스냅샷, 작업 기록)뿐이었고 양쪽 기록을 모두 남겼다. `configs/official.yaml`은 자동으로 합쳐졌다(브로슈어 켬 + ① 스위치 4개 켬).
- 문서: README·`docs/data_contract.md`의 "실제 API 측정은 아래 줄/기록" 문구를 고쳤다. 아래 줄은 4차(`8457ee5` unified) 측정이고, tail + append 의 실제 API 5차(`79fb038`)는 진행 중이라고 적었다.
- 검증(실측): 합친 작업 트리에서 전체 단위 테스트 `python -B -m unittest discover -s tests` OK.
- 코드 검토(오프라인, `8a033f6` = `79fb038`과 src·configs 같음): 질문 모델 칸 거르기에서 정답 버그는 찾지 못했다. 설명서·가이드 근거 글, 인용, used_evidence 번호는 칸을 거를 때와 안 거를 때 같다. 테스트 빈틈: 네 호출 자리(`_brochure_send_contexts`)를 '각주만 붙이기'로 되돌려도 테스트가 통과한다. 설정 해시가 `configs/brochures.yaml`의 search 값을 담지 않는다. 둘 다 다음 PR에서 고친다(제안).
- 리뷰 질문 분석(4차 실행 기록 재분석, API 호출 없음, 검증 에이전트가 다시 계산): fresh30 −2.33점은 전부 F25-08(브로슈어 추가 전 정답표가 '근거 없음'), reason30 −1.13점은 요청이 바이트까지 같은 문항의 실행 차이, bro36 +33.6점은 전부 요청이 바뀐 문항에서 나왔다. 다른 모델 값을 질문 모델 값으로 답한 경우 0, 질문 모델 거르기 누수 0. F25-08·ext-no_evidence-005 는 6개 문서 기준으로 답할 수 있는 문항이라 정답표 갱신이 필요하다(제안, 장충만 님 확인).
- 미해결: ①과 브로슈어 켬을 함께 켠 상태(이 머지 커밋)의 실제 API 정확도·토큰은 미측정이다. 5차는 ① 없이 `79fb038`을 잰다.
- 다음: 머지 커밋으로 PC `cache\claude-submit-1127`을 옮기고 8004 확인 → 8003 교체(안중섭). 합친 상태 실제 API 확인은 안중섭 결정에 따른다.

### 2026-11-27 — Claude (장충만 요청) · 화면에 브로슈어 문항 묶음·정답 쪽 자동 확인 (브랜치 `fix/1127-screen-brochure-names`, `565037a` 위)

- 담당 범위: `app/screen_b.py` 두 곳만(`DOC_ID` 에 브로슈어 내부 ID→공식 ID 두 줄, `QUESTION_SETS` 에 "브로슈어 20"). 검색·생성 코드와 설정은 건드리지 않았다.
- 배경: 브로슈어 근거의 문서 이름·쪽 표시(`DOC_NAME`)는 #55 에 이미 있었다. 빠진 것은 ① 문항 파일의 `inkjet_bro_ko`·`laser_bro_ko` 를 공식 ID(`BRO-INKJET-T830`·`BRO-LASER-L2805`)로 바꾸는 매핑이라 [여러 문항 한꺼번에]의 [근거 쪽 일치]가 브로슈어 문항에서 비어 있었고, ② 브로슈어 문항을 목록으로 불러올 수 없었다.
- 검증(실측): 최신 `main`(`565037a`)에서 브로슈어 조각(158개, SHA-256 `6544de73…`)을 로컬에 만들고 켠 서버로 확인했다. `streamlit.testing` 으로 화면을 렌더링해 예외 없음, [질문 하나]에서 브로슈어 질문의 근거 표가 "잉크젯 제품 브로슈어 · PDF 6쪽 · 브로슈어 > 사양표"로 나옴, [여러 문항 한꺼번에]에 "브로슈어 20 (20개)"가 생기고 앞 6문항의 [근거 쪽 일치]가 모두 "일치". 전체 테스트 611개 통과(데이터 연결 상태, 이 변경은 pytest 대상이 아님).
- 한계: 실제 브라우저(크롬)에서 눈으로 확인하지 않았다(이 컴퓨터에서 로딩 막대에서 멈추는 문제가 있었고 앱 안 브라우저로는 열렸다). 20문항 전체를 화면으로 돌려 보지는 않았다. 정확도는 채점하지 않았다.
- 다음: 리뷰 1명 뒤 머지. 머지해도 서버 재시작은 필요 없다(화면 파일만 바뀜).

### 2026-11-27 — Claude (장충만 요청) · 브로슈어 '-' 칸 규칙 스위치와 시험 (기본 꺼짐)

- 브랜치 `exp/1127-brochure-dash-rule`(`4a60af7` 위). 조영우 제안: "브로슈어 사양표 칸이 '-'이면 그 모델엔 그 기능이 없음"까지만, 행 자체가 없는 경우는 단정하지 않는다.
- 변경: `src/brag/openai_models.py` 에 `BUDGET_BROCHURE_DASH_RULE` 한 문장과 `generation.budget_prompt.brochure_dash_rule` 키(브로슈어 근거가 있고 켰을 때만 붙음), `configs/official.yaml` 에 `brochure_dash_rule: false`(꺼짐), `tests/test_openai_models.py` 에 `BrochureDashRule`(켬+브로슈어일 때만 붙는지).
- 시험(실측, 실제 API, 브로슈어 20 + 함정 31 + reason30 = 81문항 × 끔/켬 × 2회, 질문 임베딩 캐시 켬, 오류·재시도 0). 답 순서를 섞어 어느 쪽인지 가린 채 AI 가 채점(사람 확인 전), 문항별 두 번 중 낮은 점수:

| 문항 묶음 | 끔 | 켬 |
|---|---|---|
| 브로슈어 20 | 92.5 | 95.0 |
| 함정 31 | 91.9 | 96.8 |
| reason30 | 85.0 | 90.0 |
| 전체 81 | 89.5 | 93.8 |

  - 잘못 단정한 답(wrong_assertion): 함정 31은 끔 0·켬 0. reason30은 끔 6·켬 4(R26-01·R26-17 은 네 번 모두, 규칙과 무관).
  - 켬에서 좋아진 문항: B26-09(팩스 모뎀 속도 '-' → '기능 없음' 결론, 두 회 모두), R26-11, R26-26 등. 나빠진 문항 없음. probe1125-T09 는 끔 1/0.5 → 켬 0.5/0.5.
  - 문항당 토큰: 총합 끔 241,145·241,220 → 켬 243,486·243,583(약 +1.0%, 브로슈어 근거가 있는 요청에만 한 문장).
  - 한계: 2회·81문항이라 끔끼리 1·2회도 달라 차이 일부는 편차일 수 있다. 채점은 AI 한 번(사람 확인 전). B26-19(행 자체가 없는 팩스 문항)는 규칙 범위 밖이라 그대로 거부.
- 미해결: 켤지는 팀 결정(2차 후보). 켜려면 `configs/official.yaml` 의 `brochure_dash_rule: true` 한 줄.
- 다음: 조영우 확인(블라인드 재채점 포함). 켜면 서버 재시작 필요.

### 2026-11-27 — Claude (장충만 요청) · 화면 DOC_ID 에 빠른 설정 가이드 ID 추가 (조영우 리뷰 제안 반영)

- 브랜치 `fix/1127-screen-qsg-ids`(`4a60af7` 위). PR #57 리뷰(조영우)의 막지 않는 제안을 반영한다. 운영 코드(검색·생성·설정)는 바뀌지 않는다.
- 변경: `app/screen_b.py` 의 `DOC_ID` 에 `inkjet_qsg_ko → QSG-INKJET-CVT830`, `laser_qsg_ko → QSG-LASER-CVL2480` 두 줄. `tests/test_screen_doc_ids.py`(새 파일): `eval/*.jsonl` 의 정답 문서 ID 가 모두 `DOC_NAME` 의 공식 ID 로 이어지는지 확인.
- 검증(실측): 새 테스트 통과. 전체 `unittest discover` 553개 중 오류 3개는 모두 이 환경에 `pymupdf` 가 없어 `test_brochure_ingest`·`test_guide_chunks`·`test_ingest` 를 불러오지 못한 것이고 그 밖의 실패는 없다(이 변경과 무관, 다른 환경에서는 미실행). 화면을 브라우저로 띄워 보지는 않았다.
- 미해결: 없음. 다음: 조영우 리뷰 후 병합. 서버 재시작 필요 없음.

### 2026-11-27 — Claude (장충만 요청) · 생성·화면 점검 보고서 커밋

- 브랜치 `docs/1127-generation-check`(`80d5503` 위). 문서만 추가한다(코드·설정 변경 없음).
- 변경: `reports/1127_day5_generation_check.md`(새 파일, 원문 문장 없이 값·chunk_id·쪽만): 브로슈어 답변 규칙 검토, 기대 답 재검토(F25-08·ext-no_evidence-005, 영우 의견 반영 전 제안), 지시문 줄일 6곳(실측 토큰, 답 불변은 미확인), 화면 변경. 작성 뒤 병합된 PR #57·#58·#59 와 '-' 규칙 시험 결과(전체 89.5→93.8, 요청이 바뀐 36문항 88.9→93.1, AI 채점·사람 확인 전)를 후속으로 덧붙였다.
- 검증: 문서라 테스트 대상 아님(미실행). 보고서의 수치는 각각의 PR·기록에 있는 실측과 같은 값만 옮겼다.
- 다음: 조영우 확인. 지시문 줄이기 6곳은 끔/켬 실제 API 비교 전까지 적용하지 않는다.

### 2026-11-27 — Claude (조영우 요청) · Day-5 브로슈어로 정답이 생긴 기대 답 2개 수정 + 질문 원문 대조에 브로슈어 포함

- 배경: 장충만이 켠 서버로 확인해 F25-08·ext-no_evidence-005의 '근거 없음' 기대 답이 브로슈어(공지 #735) 기준으로 틀렸다고 보고했다. 팀 결정은 F25-08 수정, ext-no_evidence-005 ①안(답을 브로슈어 번호로 수정)이다.
- 변경 파일(브랜치 `eval/1127-brochure-expected-answers`, 기준 `80d5503`):
  - `eval/fresh30_1125_questions.jsonl` F25-08: 유형 no_evidence → spec. 정답 요점 2개(ESAT 기준 ISO/IEC 24734 최대 16.0 ipm 흑백·15.5 ipm 컬러 / 에코 모드 최대 27.0 ppm 흑백·23.0 ppm 컬러), 정답 쪽 BRO-INKJET-T830 p6.
  - `eval/extended_questions.jsonl` ext-no_evidence-005: 유형 no_evidence → spec. 정답 요점 '브로슈어에 적힌 브라더 고객센터 번호는 1577-3340', 정답 쪽 BRO-LASER-L2805 p6. '고장 접수 전용' 여부는 자료에 없다고 verify_note에 적었다. 문항 ID는 그대로 두었다.
  - `eval/*.checks.json`: 두 문항은 terms(원문 문자열)로 바꿨다. ext-no_evidence-001(DCP-T830DW 무상 보증 기간)은 브로슈어에 '무상 보증 기간이 남아 있어도…' 문장만 있고 기간 값은 없어 근거 없음을 유지한다. 그래서 absent 단어를 '보증 기간은' 등 값을 말하는 표현으로 좁혔다.
  - `scripts/verify_questions.py`: configs/brochures.yaml의 브로슈어 2종도 읽는다. '근거 없음' 단어 확인은 질문 모델이 그 브로슈어 대상 모델과 겹칠 때만 브로슈어 쪽을 본다.
  - `tests/test_questions.py`: 유형 비율 ±3%p 검사의 경계값이 소수 오차(0.28−0.25=0.030000000000000027)로 실패해서 `delta=0.03 + 1e-9`로 고쳤다. 기준은 그대로다. 연습 50의 유형은 spec 14·howto 12·model_diff 10·complex 10·no_evidence 4다.
- 검증(실측): 브로슈어 PDF(공지 SHA 일치)·조각에서 값과 각주를 확인했다(`inkjet_bro_ko:p0006:005`·`006`·`037`, `laser_bro_ko:p0006:001`). `verify_questions.py` 결과는 dev 10/10, extended 50/50, fresh30 30/30, heldout 40/40, high_difficulty 20/20 통과다. 브로슈어를 넣기 전 이 스크립트로는 근거 없음 문항 5개가 걸렸고, 대상 모델 제한 뒤 남은 것이 위 2개 수정 대상과 ext-no_evidence-001 단어 조정이다(F25-16·ho-no_evidence-002는 브로슈어 대상이 아닌 모델이라 그대로 근거 없음). 전체 테스트 `Ran 613 tests ... OK`.
- 영향: 평가 파일·검증 스크립트·테스트만 바뀐다. 서버 답에는 영향이 없다. 앞으로 fresh30·연습 50을 채점하면 두 문항의 기준이 달라져 이전 기록과 바로 비교할 수 없다.
- 다음: 장충만이 새 기대 답 기준으로 다시 확인한다.

### 2026-11-27 — Claude (조영우 요청) · 2차 제출 후보: 브로슈어 '-' 칸 규칙 켜기 (초안 PR, 1차 제출 뒤 머지)

- 배경: PR #59(장충만)로 '-' 칸 규칙 스위치가 기본 꺼짐으로 들어왔다. 요청이 바뀐 36문항만 다시 집계하면 끔 88.9 → 켬 93.1, 내린 문항 0이었다(AI 채점, 장충만 실측). 함정 31의 잘못 단정은 끔·켬 모두 0, 토큰은 약 +1%다. 조영우가 2차 후보에 넣기로 했다.
- 변경 파일(브랜치 `perf/1127-brochure-dash-rule-on`, 기준 `80d5503`): `configs/official.yaml`(`generation.budget_prompt.brochure_dash_rule: true`), `tests/test_brochure_pipeline.py`(지시문 끝 비교가 설정값에 따라 '-' 규칙 문장을 기대하도록 함, 일반 질문에는 붙지 않는지도 확인), `AI_WORKLOG.md`.
- 검증(실측, 생성 API 없이 저장 벡터·가짜 생성기): 이 설정 = PR #59 시험의 켬 설정으로, eval 428문항 요청 428/428 같다. main과 다른 문항은 201개이고 모두 브로슈어 근거가 붙는 요청이다. 전체 테스트 `Ran 613 tests ... OK`. 고친 테스트는 규칙을 끈 설정에서도 통과한다.
- 결정 변경(조영우): 처음에는 1차 제출 뒤에 머지하려 했다. 하지만 1차 전에도 서버를 #55·#56 반영 main으로 다시 켜야 하므로, **1차 제출 전에 머지**해 재시작을 한 번으로 줄였다. 1차와 2차를 같은 설정으로 내도, 대표 제출은 기본 점수가 높은 쪽이다.
- 남은 확인: 처음 보는 H26-11~22의 97.2점(`reports/1127_h26_565037a_check.md`)은 규칙을 끈 `565037a` 기준이다. 켠 상태로는 다시 재지 않았다.
- 다음: 서버 재시작(안중섭) → 사전 테스트 → 1차 제출(22:00 전). 제출 때 서버 `git log -1`·환경변수를 기록한다.

### 2026-11-27 — Codex (양성용 요청) · 증분 색인·검색 검증 초안 PR

- 변경: 기존 색인을 보존하는 증분 생성/재사용, 문서 버전·해시 확인, 4종/6종 검색 비교와 회귀 지표, 개발용 추가30개·PDF 체크, 관련 테스트와 보고서를 추가했다. 운영 검색·생성·공식 설정은 변경하지 않았다.
- 검증: 기준 main `80d55038b25554985f9c16916c5ecdc82592d38b`의 변경된 src/configs를 반영한 별도 검증 사본에서 관련26개 테스트 통과. 운영 데이터에 대한 수치는 로컬693752b에서 측정한 기존 보고서로 구분한다. 최신 main의 전체 품질·답변 정확도는 미실행이다.
- 수정 이력: 전송 근거 사전의 chunk_ids 처리와 전후 설정의 캐시 격리를 검증기에 반영했다. 기존5/8은 캐시 혼합으로 무효화했고, 격리 후 기준선6/8이다. 8/8은 별도 시범 실험이며 운영 구현 완료가 아니다.
- 제외: PDF·추출문·청크·색인·runs·API 키·개인 스냅샷·운영 근거 선택 개선 시범 코드와 무관한 미커밋 파일은 올리지 않는다.
- 남은 사항: configs/retrieval_validation.yaml은 개인별 보호 스냅샷 준비가 필요하다. 다른 PC의 재현 절차 보완과 전체 검증 전 병합하지 않는 초안으로 올린다.
- 리뷰 요청 대상: 안중섭(데이터·색인 호환성), 조영우(평가·재현). 제목은 사용자 지정 `[리뷰 요청 : 담당자] 내용` 형식이다.

### 2026-11-27 — Claude (양성용 요청) · PR #61 리뷰 반영: 다른 PC 재현 절차·검사 실패 기록·브로슈어 벡터 저장본

- 배경: 조영우 리뷰(재현 절차·해시 기준 합격 조건)와 Codex 자동 리뷰 2건(P1 검사 예외 시 보고서 없음, P2 브로슈어 전용 벡터 로더 미교체로 키 없이 비교 실패)이 반영되지 않았다.
- 변경 파일:
  - `scripts/validate_retrieval.py`: `--write-protected-snapshot`(+`--force`)로 보호 파일 SHA-256 목록 생성(API 없음). 스냅샷이 없으면 준비 명령을 안내하는 오류. 예전 Windows 경로(`\`)도 읽음. 검사(`audit`·개발 질문 PDF 대조) 중 예외를 `status: error`로 보고서·`latest*.json`에 남기고 코드 1로 끝냄(P1). 비교 때 `_vector_brochures`도 저장본으로 바꿔 끼움(P2). 출력 경로를 `/` 표기로.
  - `configs/retrieval_validation.yaml`: 보호 대상 `protected_files.include/exclude`(소스·설정·원본 PDF·설명서 청크·기존 색인, 검증 도구 자신은 제외).
  - `docs/incremental_index.md`: "다른 PC에서 재현하기"(준비물 경로, 스냅샷→API 없는 검사→비교→선택 임베딩, 정상 출력 예시)와 "합격 조건"(청크 해시·ID 순서·파일별 개수, 고정 개수 아님). 고정 개수 문장 수정.
  - `reports/2026-11-27_retrieval_validation.md`: 4,278개는 작성 PC 스냅샷 실측이라는 주석 한 줄.
  - `tests/test_retrieval_validation.py`: 스냅샷 생성·덮어쓰기 거부·누락 안내·Windows 경로·검사 예외 기록(이전 성공 latest 교체)·브로슈어 로더 교체 테스트 5개.
- 검증(실측, 로컬 데이터 복사본, API 호출 0): 스냅샷 없이 `--audit-only` → 안내 문구·`audit_status: error`·코드 1. 스냅샷 생성 62개, 재실행 거부(코드 1). `--audit-only` pass(4,278개, 색인 3개 reused, 보호 파일 변경 0, PDF 대조 49건 pass). 색인 ID 순서를 일부러 바꾸면 `error`(ValueError)로 기록·코드 1, 되돌리면 pass. `OPENAI_API_KEY` 없이 전체 비교: 수정 전 코드는 `OpenAIError`로 비교 실패, 수정 후 `complete`(질의 벡터 누락 0/305, 임베딩 호출 0)·코드 0. 전체 테스트 `Ran 644 tests ... OK`(데이터 있는 사본).
- 남은 일: 다른 PC에서 실제로 따라 해 보기는 미실행. 비교 수치 자체(보고서의 21/27 등)는 다시 내지 않았다.

### 2026-11-27 10:27–10:44 KST(API 호출 시각) — Claude (안중섭 요청) · 실제 API 5차: PR #55 `79fb038`(꼬리 병합 + 질문 모델 칸, #56 없음) 브로슈어 켬

- 한 일: 클라우드 실행기에서 `79fb038`(PR #55 머지 전 끝 커밋, #56 없음)을 브로슈어 켬으로 8세트 × 2회 돌렸다(답 598개, 실패 0, 채점하지 못한 문항 0). 끔은 새로 돌리지 않고 4차 `8457ee5` 끔 실행(끔 요청이 `79fb038` 끔과 같음, 오프라인 확인)과 4차 unified 켬 실행을 같은 채점 세션에서 함께 다시 채점했다. 실행기 자료: 청크 4,068개(SHA-256 `137ad9fc…`), 가이드 52개(`3ac517e6…`), 브로슈어 158개(`6544de73…`, 실행기에서 다시 만들어 같은 해시).
- 결과(실측, 실제 API, 문항별 2회 중 낮은 점수, 점수 = 0.7·답변 + 0.3·근거, AI 채점, 한 채점 세션):

  | 세트 | 4차 끔 `8457ee5` | **5차 `79fb038` 켬** | 4차 unified 켬 |
  |---|---|---|---|
  | 브로슈어 36문항(직접 만든) | 59.2 | **88.9** | 89.9 |
  | fresh30 | 89.0 | 90.7 | 88.4 |
  | probe31 | 99.0 | 94.4 | 98.1 |
  | reason30 | 77.7 | 77.7 | 76.5 |
  | reason30b | 73.6 | 74.7 | 73.6 |
  | max15 | 64.7 | 62.4 | 67.0 |
  | max15b | 67.9 | 72.6 | 70.2 |
  | dev112 | 92.7 | 91.4 | 90.3 |
  | 설명서 7세트 평균(반올림 전 세트 점수의 평균) | 80.6 | 80.5 | 80.6 |

- 토큰(실측, 문항당 평균 1회차, 끔 → 5차): 브로슈어 36문항 +22.1%, 설명서 세트 +5.3~+10.3%(dev112 +10.3%). 4차 unified 켬은 끔과 1% 안이었다.
- 파일(Git 밖): `/mnt/project-files/rag-agent-team10000/day3/cloud_results/day3_bro5_summary.md`·`day3_bro5_summary.json`·`day3_bro5_prepare.json`·`run_bro5_stdout.log`, 실행 기록 `claude-bro5-1125/`.
- 원인 메모(다른 세션의 5차 분석, 이 기록을 쓰며 다시 확인하지 않음, 공개 세트만): probe31 T02 는 2회차 거부(같은 토큰, 실행 차이), T08 은 설명서 쪽 대신 브로슈어를 인용, T11 은 값 하나 빠짐. fresh30 F25-08·dev112 ext-no_evidence-005 는 브로슈어 전 정답표('근거 없음') 때문에 0점. 토큰 증가는 브로슈어로 보내는 질문마다 브로슈어 근거를 최대 2개 붙이기 때문이다(`tail_min_words: 1`).
- 미해결: 5차는 #56 없이 잰 값이다(아래 6차가 측정 당시 `main`).

### 2026-11-27 10:49–11:05 KST(API 호출 시각) — Claude (안중섭 요청) · 실제 API 6차: `main` `565037a`(#55 + #56) 브로슈어 켬

- 한 일: 클라우드 실행기(키트 `cloudkit/day16`)에서 `565037a`(#55 머지 뒤 GitHub `main`)를 브로슈어 켬으로 8세트 × 2회 돌렸다(답 598개, 채점하지 못한 문항 0). 같은 채점 세션에서 5차 `79fb038`, 4차 끔, 4차 unified 켬 실행을 함께 다시 채점했다. 결과 파일 제목 줄이 '5차'로 나오는 것은 같은 스크립트를 썼기 때문이다(내용은 6차).
- 결과(실측, 5차와 같은 셈법):

  | 세트 | 4차 끔 `8457ee5` | 5차 `79fb038`(#55만) | **6차 `565037a`(#55 + #56)** | 4차 unified 켬 |
  |---|---|---|---|---|
  | 브로슈어 36문항(직접 만든) | 54.4 | 90.4 | **90.4** | 88.4 |
  | fresh30 | 90.7 | 90.1 | 91.9 | 88.4 |
  | probe31 | 100.0 | 96.3 | 99.5 | 99.5 |
  | reason30 | 80.0 | 80.6 | 77.1 | 79.4 |
  | reason30b | 74.7 | 75.3 | 73.5 | 73.5 |
  | max15 | 66.8 | 68.1 | 66.8 | 66.8 |
  | max15b | 66.5 | 70.1 | 66.5 | 66.5 |
  | dev112 | 92.1 | 92.2 | 92.1 | 90.2 |
  | 설명서 7세트 평균(반올림 전 세트 점수의 평균) | 81.5 | 81.8 | 81.1 | 80.6 |

- 토큰(실측, 문항당 평균 1회차): 끔 → 6차 브로슈어 36문항 +16.3%, 설명서 세트 +0.3~+4.9%(dev112 +4.9%). 5차 → 6차(#56 토큰 절약 ①) −4.5~−5.5%. 끔은 #56 없이 돈 4차 실행이다.
- 채점 흔들림(실측, 같은 답을 5차·6차 두 채점 세션에서 채점한 차이): `79fb038` −2.5~+5.7점, 4차 끔 −4.8~+2.3점, 4차 unified −3.8~+2.9점. 30문항 이상 세트는 최대 2.9점, 15문항 세트 최대 5.7점, 브로슈어 36문항 최대 4.8점, 7세트 평균 +0.0~+1.3점이다. 세트 하나의 1~3점 차이는 채점 세션만 바꿔도 생긴다.
- 실행 오류(실측, 실패·재시도 기록): 비공개 max15 한 문항의 2회차에서 질의 임베딩 호출 1번이 `APIConnectionError`로 실패했다(`claude-bro6-1125/usage_calls.jsonl` 에 usage 를 받지 못한 `text-embedding-3-small` 호출 1건). 재시도는 없었고(클라이언트 `max_retries=0`, 같은 요청의 2회차 임베딩 기록은 그 1건뿐) 약 2초 뒤 생성 호출이 이어졌다(실측, `usage_calls.jsonl` 시각은 초 단위라 1~3초 사이). 코드상 임베딩 연결 오류는 `RetryableError` → 벡터 후보 없이 키워드 채널만으로 검색(`vector_fallback`)이므로 그 문항은 벡터 없이 검색한 것으로 본다(그 문항의 검색 기록은 비공개 세트라 열지 않았다). 답은 나왔고 실패로 세지 않았다. 5차 `usage_calls.jsonl` 에는 이런 호출이 없었다(실측).
- 판단(당시): 안중섭 님에게 11:1x KST 에 'Day-5 개장 뒤 8004 확인 → 8003 교체 → `565037a` 제출' 판단을 전했다. 5차·6차 기록은 제출용 `main` HEAD 를 `565037a` 로 두려고 `main` 에 커밋하지 않았고, 아래 후속 브랜치에 남긴다. 그 뒤 #57(11:41 KST)·#58·#59 가 `main` 에 머지돼 `main` HEAD 는 더 이상 `565037a` 가 아니다(로컬 `origin/main` `80d5503`, #59 는 기본 꺼짐 스위치 `brochure_dash_rule` 을 더함).
- 파일(Git 밖): `/mnt/project-files/rag-agent-team10000/day3/cloud_results/day3_bro6_summary.md`·`day3_bro6_summary.json`·`day3_bro6_prepare.json`·`run_bro6_stdout.log`, 실행 기록 `claude-bro6-1125/`.
- 다음(제안): 질의 임베딩 연결 오류는 한 번 다시 시도하고, 벡터 없이 검색한 문항은 기록에 표시해 채점 때 구분한다(코드 미변경, 실제 API 미측정).

### 2026-11-27 — Claude (안중섭 요청) · PR #55 후속: 질문 모델 칸 거르기 호출 자리 테스트, 브로슈어 search 값을 설정 해시에, 머리 없는 조각 가드 (브랜치 `fix/1127-brochure-followups`, `565037a` 위, Day-5 제출 전에는 머지하지 않음)

- 한 일(커밋 4개 + 이 기록, 작성자 Claude):
  1. `9893c84` 테스트(리뷰 T1~T5, F1, F7, CELLS-4): `tests/test_brochure_cells.py` `CallSites` 4개 — `_brochure_send_contexts` 를 부르는 네 자리(tail + budget = 저장소 기본 서비스 경로, tail + standard, unified + budget, unified + standard)마다 가짜 조각으로 `answer()` 를 돌려 생성 요청을 본다. 질문 모델 칸은 가고 다른 모델 칸은 가지 않는다. `configs/brochures.yaml` 경로로 `asked_model_cells: false` 면 그 칸이 간다. 설명서 근거 글은 브로슈어 끔·칸 거르기 끔과 같고, 근거 번호·used_evidence·인용은 칸 거르기 끔과 같다. 묶음 칸의 두 번째 모델·비교 짝 테스트, `search_settings` 경계값에 `asked_model_cells: false`, 끈 상태 파일 열기 가드를 standard 에서도, `_spec_row_label_patterns` 캐시가 다음 테스트로 새지 않게 함(565037a 에서는 그 테스트 뒤 캐시에 빈 패턴이 남았음, 실측), 설명 15번(기본값 켬), 가짜 값에 가짜 청크 ID.
  2. `71656d1` 설정 해시(F2): 켠 서버의 warmup 기록 `brochure_search` 와 `scripts/run_eval.py` 의 `data_identity.brochures.search` 에 확인한 search 값(`question_terms` 뺌)을 남긴다(`official_pipeline.brochure_search_identity`). 끄면 두 키가 없다. `docs/data_contract.md` 에 적음.
  3. `82d9bb1` CELLS-1 가드: `_asked_cells_line` 에서 모델 칸 뒤에 머리 없는 조각(값 안의 ' | ')이 오면 줄을 그대로 둔다. 첫 모델 칸 앞의 머리 없는 칸은 지금처럼 남긴다.
  4. `5a007c2` 문서: README·`docs/data_contract.md`·`configs/brochures.yaml` 주석의 '5차 진행 중/#56 과 함께 미측정'을 위 5차·6차 실측으로 바꿈(값 그대로).
- 바꾼 파일: `src/brag/official_pipeline.py`, `src/brag/context_builder.py`, `scripts/run_eval.py`, `tests/test_brochure_cells.py`, `tests/test_brochure_tail.py`, `tests/test_brochure_pipeline.py`, `configs/brochures.yaml`(주석만), `README.md`, `docs/data_contract.md`, `AI_WORKLOG.md`.
- 검증(실측, API 호출 없음, 결과는 Claude 세션 임시 폴더 `bro26/fu/`, 커밋 안 함):
  - 전체 단위 테스트 `python -B -m unittest discover -s tests`: `565037a` 611 OK → 커밋마다 616 / 618 / 619 / 619 OK.
  - 돌연변이(각각 git archive 복사본 + 자료 링크, 전체 테스트, 실패 수. S1~S4·B4·C3·S6 은 `9893c84`, 2단계 기록 빼기는 `71656d1`, 가드 빼기는 `82d9bb1` 복사본 기준): S1~S4(네 자리를 하나씩 '각주만 붙이기'로 되돌림) 각 1(그 자리의 `CallSites` 테스트), 넷 모두 4, B4(`search_settings` 가 `asked_model_cells` 를 늘 true) 5, C3(묶음 칸의 첫 모델만 읽음) 1, S6(unified standard 보내기 자리의 `_use_brochures()` 조건 없앰) 1개 테스트(실패 2건: 하위 테스트 + 끝 비교), 2단계 기록 빼기 2종 각 1~2, 가드 빼기 1. 고치지 않은 `9893c84` 복사본은 616 OK. 같은 B4 를 `d22f7c1` 복사본에 넣으면 7개가 실패한다(2단계의 `SearchIdentity` 2개가 더 잡음, 리뷰 때 실측).
  - 설정 해시(실제 `run_config_hash`·`official_data_identity`, 저장소 설정·조각 파일, 벡터 저장본 자리만 같은 가짜 파일): 끔 `565037a` = 이번 `5032d13a017e`(같음). 켬 `565037a` 는 기본·`asked_model_cells: false`·`tail_mode: replace` 가 모두 `a9be138d6fee`(구분 못 함), 이번은 `4667a96dd304`·`fe5e8733fce5`·`863c0fc14bdf`(모두 다름).
  - 요청 같음(`bro26/tail/census/run_census.sh`, BM25만 + 가짜 생성기, 허용 세트만): 켬 가드 전(`71656d1`) vs 가드 뒤(`82d9bb1`) 499번 실행 차이 0(프롬프트·요청·순위·인용·보낸 근거 해시 등 모든 필드, 보낸 프롬프트 파일도 바이트까지 같음). 켬 `565037a` vs `82d9bb1` 499번 차이 0. 끔(`include_brochure_documents: false`) `565037a` vs 이 브랜치의 코드 끝 `5a007c2`(이 기록 커밋은 `AI_WORKLOG.md` 만 바꿈) 905번(공개 4세트 실제 API 로그 순서 r1·r2 + 자연 순서, 직접 만든 브로슈어 36문항 포함) 차이 0.
  - warmup·data_identity 를 읽는 곳: `app/team_agent_api.py`(시작 때 부르고 값은 버림, `/health` 는 고정 값), `scripts/build_official_index.py`(출력만), `scripts/run_eval.py`(출력·`run_meta.json`), `scripts/compare_runs.py`·`metrics.py`(설정 해시만 읽음). 새 키로 깨지는 곳 없음. `runs/portal_rollout/start.py` 는 이 작업 트리에 없어(무시 폴더) 확인하지 못했다.
- 미해결(이 PR 에 넣지 않음):
  - F4: `tail_min_words` 를 칸 거르기 전 글로 센다(다른 모델 칸의 낱말로 브로슈어 근거가 뽑힐 수 있음). 고치면 요청이 바뀌므로 실제 API 측정이 필요하다(제안).
  - F5: 근거 대조 검사(`grounding.check`, 기본 끔)는 거르기 전 청크 글을 읽는다.
  - F6: `scripts/build_official_index.py` 가 꼬리 병합에서 쓰지 않는 `_vector_all` 을 만든다(저장본은 같음).
  - CELLS-2: 질문 모델이 하나인 비교 질문은 다른 모델 칸이 빠진다(제안 단계, 측정 안 함).
  - `question_terms` 는 설정 해시에 넣지 않았다(작업 지시대로).
  - F25-08·ext-no_evidence-005 정답표 갱신은 장충만 님 확인이 필요하다.
- 다음: 리뷰 뒤 Day-5 제출이 끝나면 머지한다. 머지해도 지금 자료에서는 생성 요청이 같다(위 실측). F4·임베딩 재시도는 실제 API 로 잰 뒤 따로 PR.

### 2026-11-27 — Claude (안중섭 요청) · PR #55 후속 브랜치 리뷰 반영 (`fix/1127-brochure-followups`, `d22f7c1` 위 커밋 3개 + 이 기록)

- 한 일(작성자 Claude):
  1. `e55a89d` 테스트 순서 의존 없애기·빠진 경우 더하기. `tests/test_lexical_bm25.py` `SpecLabelChannel` 이 `_spec_row_label_patterns` 를 테스트 안에서 정한다(빈 패턴 → `spec_label_default_weight`, '주소록' 패턴 → `spec_label_row_match_weight`). 실측: `d22f7c1` 에서 이 모듈만 돌리면 실패했다(2.0 != 1.0, 실제 청크에 '주소록' 행 제목이 있음). 전체 실행을 거꾸로·섞은 순서(seed 1)로 돌려도 이 테스트 하나만 실패했다. 기본 순서에서는 앞선 테스트가 남긴 가짜 패턴 캐시 덕에 통과했다(`565037a` 부터 있던 문제). `tests/test_brochure_tail.py` `Selection` 은 그 캐시를 앞뒤로 비운다. `SearchIdentity` 에 파일의 `search` 에 없는 키(`tail_min_words`)도 확인한 기본값으로 warmup 기록·`data_identity.brochures.search` 에 남는지 보는 테스트를 더했다.
  2. `7902ac7` 머리 없는 조각 가드(`82d9bb1`)의 범위를 줄였다. 빈 칸(줄 끝 ' | ' 뒤, 가운데 빈 칸)은 조각으로 보지 않고 `565037a` 처럼 남긴 채 다른 모델 칸을 뺀다. 값 안의 ' | ' 조각과 모델 칸 사이·뒤의 주석 칸이 있는 줄은 지금처럼 그대로 둔다(테스트 2개로 고정). `docs/data_contract.md` 2.2절 '질문 모델 칸만 남기기'에 이 규칙을 적었다.
  3. `da78cf6` 문서 숫자. 5차 설명서 7세트 평균을 반올림 전 세트 점수의 평균으로 80.7 → 80.6 에서 80.6 → 80.5 로 고쳤다(README, `docs/data_contract.md`, `configs/brochures.yaml` 주석, 위 5차 표). 채점 흔들림의 7세트 평균 최대는 1.2 → 1.3점, 4차 unified 최저는 −3.7 → −3.8점, 토큰은 5차 브로슈어 36문항 +22.2 → +22.1%, 6차 설명서 세트 +0.3~4.8 → +0.3~4.9%다. README 의 '지금 `main`'은 '측정 당시 `main`'으로 바꿨다. 위 5차·6차 기록의 제목 시각은 API 호출 시각으로 고쳤다. '2.0초 뒤'는 '약 2초 뒤'로 고치고, 돌연변이 실패 수에는 기준 커밋을 적었다. 현재 상태 스냅샷에 한 줄을 더했고, YAML 주석에는 두 회차의 끔 점수가 같은 4차 끔 답을 다시 채점한 값이라고 적었다.
- 바꾼 파일: `tests/test_lexical_bm25.py`, `tests/test_brochure_tail.py`, `tests/test_brochure_cells.py`, `src/brag/context_builder.py`, `docs/data_contract.md`, `README.md`, `configs/brochures.yaml`(주석만), `AI_WORKLOG.md`.
- 검증(실측, API 호출 없음, 결과는 Claude 세션 임시 폴더 `bro26/fu/`, 커밋 안 함):
  - 전체 단위 테스트 `python -B -m unittest discover -s tests`: `e55a89d` 621 OK, `7902ac7` 623 OK, `da78cf6` 623 OK. 같은 묶음을 기본 순서·거꾸로·섞은 순서(seed 1·2·3)로 돌린 결과: `e55a89d`·`da78cf6` 는 다섯 순서 모두 OK였다. `d22f7c1` 은 거꾸로와 seed 1 에서 `SpecLabelChannel` 1개가 실패했다. `test_lexical_bm25` 만 따로 돌려도 OK다.
  - 캐시가 새는 테스트(테스트가 끝난 뒤 `_spec_row_label_patterns` 캐시가 실제 청크로 만든 패턴과 다르면 그 테스트로 세고 비움, 기본 순서): `d22f7c1` 7개(`Selection` 6 + `test_context_builder.OfficialAnswerWithPageContexts` 1), `da78cf6` 1개(뒤의 것, 이 브랜치가 고치지 않은 파일).
  - 돌연변이(각 커밋의 git archive 복사본, 전체 테스트, 실패 수): 리뷰의 W6(`brochure_search_identity` 가 파일의 search 블록을 그대로 돌려줌)는 `e55a89d` 에서 1개 실패했다(전에는 619 OK). G1(빈 칸도 조각으로 봄, `d22f7c1` 가드)은 `7902ac7` 에서 1개, G2(가드 없앰)는 3개가 실패했다. B4 는 `d22f7c1` 에서 7개가 실패했다.
  - 칸 거르기 경계 탐침(리뷰의 가짜 줄 27개 × 질문 모델 8가지, `565037a` 와 비교): 끝 ' | '(E02)와 가운데 빈 칸(E10)의 결과가 `565037a` 와 같아졌다. 값 안 조각·주석 칸 4종(E08·E09·E20·E26)은 줄을 그대로 둔다. 질문 모델 칸을 뺀 경우는 0이다.
  - 요청 같음(`bro26/tail/census/run_census.sh`, BM25만 + 가짜 생성기, 허용 세트만, 결과 `bro26/fu/fu_final_census_{off,on}_{565037a,da78cf6}`): 끔(`include_brochure_documents: false`)에서 `565037a` 와 `da78cf6` 을 905번 실행(공개 4세트 실제 API 기록 순서 r1·r2 406번 + 자연 순서 499번)으로 비교했고 차이는 0이었다. 켬 자연 순서 499번도 차이 0이었고, 보낸 프롬프트 파일 10개가 바이트까지 같았다. 오류 0, 막힌 네트워크 시도 0, 임베딩 호출 0이다. 이 기록 커밋은 `AI_WORKLOG.md` 만 바꾼다.
  - 설정 해시(`run_config_hash`·`official_data_identity`, 벡터 저장본 자리만 같은 가짜 파일): 끔은 `565037a` 와 `da78cf6` 이 모두 `5032d13a017e` 로 같다. 켬은 `565037a` 가 기본·`asked_model_cells: false`·`tail_mode: replace` 모두 `a9be138d6fee` 이고, `da78cf6` 은 차례로 `4667a96dd304`·`fe5e8733fce5`·`863c0fc14bdf` 이다(`d22f7c1` 과 같음, YAML 주석은 해시에 들어가지 않는다).
  - 숫자 근거(`day3_bro5_summary.json`·`day3_bro6_summary.json` 의 반올림 전 `base_min`, 문항당 1회차 토큰): 5차 7세트 평균은 끔 80.645, `79fb038` 80.545, unified 80.593이다. 6차는 차례로 81.542, 81.809, 81.052, 80.625다. 7세트 평균의 채점 흔들림은 `79fb038` +1.264, 4차 끔 +0.897, unified +0.032다. 토큰은 5차 브로슈어 36문항 +22.149%, 6차 dev112 +4.867%, max15b +0.335%다. `usage_calls.jsonl` 시각은 초 단위다(소수 0건). 범위는 5차 01:27:47–01:44:06 UTC, 6차 01:49:45–02:05:38 UTC다.
- 하지 않은 것:
  - `origin/main` 으로 rebase 하지 않았다. 로컬 `origin/main` 은 `80d5503`(#57·#58·#59)이고 #59 는 `configs/official.yaml`·`src/brag/openai_models.py` 를 바꾼다(기본 꺼짐 `brochure_dash_rule`). 지금 합치면 끔 설정 해시가 `565037a` 와 달라지고, 위 비교의 기준이 바뀌며, rebase 는 위 커밋 해시를 모두 바꾼다. `git merge-tree` 로 보면 겹치는 곳은 `AI_WORKLOG.md` 끝부분뿐이다(실측). Day-5 제출 뒤 머지할 때 두 기록을 시간 순으로 함께 남긴다.
  - 캐시가 새는 나머지 테스트(`test_context_builder.OfficialAnswerWithPageContexts`)는 이 브랜치가 고치는 파일이 아니라 두었다. `SpecLabelChannel` 이 더는 캐시에 기대지 않아, 위 다섯 순서에서 결과가 바뀐 테스트는 없다.
- 다음: 위 기록의 '다음'과 같다(Day-5 제출 뒤 머지, F4·임베딩 재시도는 실제 API 로 잰 뒤 따로).

### 2026-11-27 13:25 KST — Claude (안중섭 요청) · `fix/1127-brochure-followups` 를 `main` `e60418d` 위로 옮김

- 내용: 그 사이 `main` 에 #57~#63 이 머지돼 브랜치를 두 번 다시 올렸다(rebase: 13:05 `80d5503`, 13:25 `e60418d`). 손으로 맞춘 곳은 `AI_WORKLOG.md` 끝부분뿐이고 양쪽 기록을 모두 남겼다. `tests/test_brochure_pipeline.py` 는 `main` 의 '-' 칸 규칙 테스트 변경과 자동으로 합쳐졌고, 나머지 코드·테스트·설정·문서 파일 9개는 옮기기 전과 같다(파일별 비교, 실측). 커밋 꼬리말의 작성 도구 표기를 지금 세션 표기로 맞췄다.
- 검증(실측): 전체 단위 테스트 `python -B -m unittest discover -s tests` 625개 통과(`main` `e60418d` 613개 + 이 브랜치 12개). 오프라인 요청 비교(BM25만, 가짜 생성기, 브로슈어 켬, 허용 10묶음 499번 실행): `e60418d` 와 차이 0. #63 으로 켜진 `brochure_dash_rule: true` 는 `main` 그대로다.
- 미실행: 실제 API. 브로슈어 끔 상태의 요청 비교는 옮긴 뒤 다시 돌리지 않았다(옮기기 전 `565037a` 기준 905번 실행 차이 0).
- 다음: 조영우·장충만·양성용 리뷰. 머지 여부와 시점은 안중섭 결정. 머지하면 PC 공식 서버를 새 커밋으로 다시 켜야 한다.

### 2026-11-27 11:40 KST — Claude (안중섭 요청) · 질의 임베딩이 연결 오류일 때 한 번 다시 부르기 (브랜치 `fix/1127-embedding-retry`, `565037a` 위, 푸시·PR 안 함)

- 배경(실측, 6차 실제 API `565037a` 기록, 질문·답은 열지 않음): `usage_calls.jsonl` 1,194줄 중 생성 598줄은 모두 usage 를 받았고, 임베딩 596줄 중 1줄만 실패(`연결·시간 초과: APIConnectionError`, 0부터 센 916번째 줄, max15 2회차 3번째 문항, 02:01:49 UTC)였다. 같은 문항의 생성 호출은 2초 뒤(02:01:51) 기록됐고 실행 로그는 `answered 1988ms 시도 1회`다. 즉 다시 부르지 않고 키워드 검색만으로 답했다.
- 원인(코드 확인, `565037a` 줄 번호): 질의 임베딩은 `retrieve()`(`src/brag/official_pipeline.py:1334`)가 `partial(vector.encode, timeout, trace)`(`:1380-1391`)로 `VectorRetriever.search_many`(`src/brag/retrieval.py:200`)에 넘겨 만든다. `OpenAIEmbedder`(`_embedder()`, `:592`)는 SDK 자동 재시도를 끈다(`max_retries=0`, `src/brag/openai_models.py:252`). 연결 오류·시간 초과는 실패 기록 한 줄을 남기고 `RetryableError`로 바뀌며(`openai_models.py:276-279`), `retrieve()`가 이를 잡아(`:1402`) 벡터 순위를 비운 채 이어 간다(`vector_fallback: true`, `:1576`). 답은 정상으로 끝나므로 공식 API(`app/team_agent_api.py`, 재시도 없음)도 평가 실행기의 1회 재시도(`src/brag/runner.py:131`)도 오류를 보지 못한다.
- 변경 파일:
  - `src/brag/official_pipeline.py`: `_RetryQueryEncode`. 질의 임베딩이 `RetryableError`(연결 오류·시간 초과·HTTP 500/502/503/504)면 0.5초 쉬고 한 번 더 부른다. 첫 호출 인자는 그대로다. 첫 호출의 4xx·인증·429(`RetrievalError`)는 다시 부르지 않는다. 남은 질문 시간이 24초(질의 한도 12초의 두 배)보다 적으면 다시 부르지 않는다. 다시 부른 호출도 실패하면(어떤 API 오류든. 리뷰 반영 `7ef8385`부터는 API 오류가 아닌 예외도, 아래 기록) 그 전처럼 키워드 검색으로 이어 간다. 다시 부른 질문은 검색 기록에 `vector_retries: 1`. 질의 임베딩 캐시·꼬리 병합(`_EncodeOnce`) 경로도 같은 래퍼를 지난다. 설정 검사 `_validate_embedding_config`.
  - `configs/official.yaml`: `embedding.query_retries: 1`, `embedding.query_retry_delay_s: 0.5` (키가 없거나 `query_retries: 0` 이면 그 전과 같다).
  - `tests/test_query_embedding_retry.py`(새 파일, 19개), `docs/data_contract.md`(사용량 로그·`embedding_calls`), `docs/team_agent_api_v2.md`.
- 검증과 실제 결과(실측):
  - 전체 단위 테스트 `python -B -m unittest discover -s tests`: `565037a` 611개 OK → 이 브랜치 630개 OK(리뷰 반영 `7ef8385` 뒤 632개 OK, 아래 기록).
  - 새 테스트의 변이 8개(다시 부르기 끔, 다시 부른 호출의 4xx 처리 뺌, 시간 조건 뺌, 첫 호출 4xx 도 다시 부름, 쉬기 뺌, 시간 한도 다시 재기 뺌, `vector_retries` 기록 뺌, 캐시 경로 우회)를 테스트가 모두 잡았다.
  - 오프라인 탐침(API·네트워크 없음. 실제 `OpenAIEmbedder` + 가짜 클라이언트, 실제 생성기 + 가짜 `openai`, 실제 조각 파일, 저장소 기본 설정(브로슈어 켬), 공개 개발 dev112 + probe31 + 직접 만든 브로슈어 질문 16개 = 159문항, `565037a` 사본과 이 브랜치 비교):
    - 오류 없음: 생성 요청(클라이언트 `timeout` 값만 뺀 요청 전체) 159/159 같음. 질의 임베딩 요청·기록·검색 후보·순위·결과 차이 0. 질의 임베딩 호출은 두 쪽 모두 158번(1문항은 임베딩 없이 답함).
    - 첫 호출만 연결 오류: 이 브랜치는 158문항 모두 2번 불러(기록 2줄: 실패 1 + 성공 1) 생성 요청이 오류 없을 때와 159/159 같다. `565037a`는 158문항이 키워드 검색만으로 가서 생성 요청 136/159가 달라진다.
    - 두 번 다 연결 오류: 이 브랜치의 생성 요청·후보·순위가 `565037a`의 한 번 실패와 159/159 같다(대체 경로 그대로, 기록은 실패 2줄).
    - 첫 호출 401: 두 쪽 모두 158문항 `RetrievalError`, 다시 부르지 않음, 차이 0.
  - 실제 API: 미실행.
- 미해결(제안·미측정): 첫 호출이 시간 초과(12초)면 다시 부른 호출이 최대 약 12.5초를 더 쓴다(남은 시간 24초 이상일 때만). 임베딩 API가 오래 끊기면 질문마다 0.5초와 실패 호출 1번이 더 든다. 둘 다 실제 지연은 재지 않았다.
- 다음: 리뷰 뒤 `main` 병합 여부는 안중섭 결정. 병합하면 PC 공식 서버를 새 커밋으로 다시 켜야 반영된다.

### 2026-11-27 13:00 KST — Claude (안중섭 요청) · 질의 임베딩 다시 부르기 리뷰 반영 (브랜치 `fix/1127-embedding-retry`, `8b9bbe8` 위 커밋 `7ef8385` + 이 기록, 푸시·PR 안 함)

- F1(고침, 재현됨): `8b9bbe8`의 `_RetryQueryEncode`는 다시 부른 호출의 `RetrievalError`만 `RetryableError`로 바꿨다. 첫 호출이 연결 오류이고 다시 부른 호출이 API 오류가 아닌 예외(깨진 응답 본문 등)를 내면 `retrieve()` 밖으로 새어 질문이 파이프라인 오류가 됐다. `query_retries: 0`(그 전 동작)은 같은 상황에서 키워드 검색으로 답한다.
  - 재현(실측, 오프라인, 가짜 임베딩 클라이언트): 연결 오류 뒤 `RuntimeError`·`AttributeError`·`ValueError` 3가지 → `8b9bbe8` 3/3 오류(임베딩 요청 2번), `query_retries: 0` 3/3 키워드 검색. 고친 뒤 3/3 키워드 검색(요청 2번, `vector_retries: 1`).
  - 변경: `src/brag/official_pipeline.py` `_RetryQueryEncode` — 다시 부른 호출의 예외는 종류와 관계없이 `RetryableError`로 바꿔 올린다(`RetryableError`는 그대로). 첫 호출의 예상 밖 예외는 그 전과 같이 그대로 올린다. `tests/test_query_embedding_retry.py`에 2개 추가(다시 부른 호출의 예상 밖 예외 3종 → 키워드 검색, 첫 호출의 예상 밖 예외 → 그대로 오류).
- F2(문서만 고침, 재현됨): 평가 실행기(`src/brag/runner.py`)는 생성 5xx 등이면 답 전체를 1번 다시 하므로 질의 임베딩 다시 부르기와 겹칠 수 있다. 재현(실측, 오프라인): 임베딩 첫 호출 연결 오류 + 생성 503 → `attempts` 2, 임베딩 HTTP 호출 3번(실패·성공·성공), 마지막 시도의 검색 기록에는 `vector_retries` 없음. 임베딩 연결 오류만 → `attempts` 1, 호출 2번, `vector_retries: 1`. 공식 API 경로(`app/team_agent_api.py`)는 답 전체를 다시 하지 않아 최대 1번만 더 부른다. 코드를 바꾸면 평가 실행기의 요청 수가 바뀌므로 바꾸지 않았다. `docs/data_contract.md` 4절(`attempts`는 답 전체 시도만 센다, 질의 임베딩 다시 부르기는 `embedding_calls`·`vector_retries`로 센다, `retrieval.jsonl`은 마지막 시도 기록)과 6절(사용량 로그)을 고쳤다. `docs/requirements_checklist.md`는 바꾸지 않았다.
- 변경 파일: `src/brag/official_pipeline.py`, `tests/test_query_embedding_retry.py`(19 → 21개), `docs/data_contract.md`, `AI_WORKLOG.md`.
- 검증과 실제 결과(실측):
  - 전체 단위 테스트 `python -B -m unittest discover -s tests`: `8b9bbe8` 630개 OK → `7ef8385` 632개 OK.
  - 변이 2개(`7ef8385` 사본): 다시 부른 호출이 `RetrievalError`만 잡게 되돌림 → 새 테스트 1개 오류(하위 시험 3개). 첫 호출도 모든 예외를 잡게 바꿈 → 6개 실패. 둘 다 잡혔다.
  - 오프라인 탐침(앞 기록과 같은 159문항·도구, `8b9bbe8` 사본과 `7ef8385` 사본을 같은 입력으로 비교): 오류 없음·첫 호출만 연결 오류·두 번 다 연결 오류·첫 호출 401 네 경우 모두 생성 요청·임베딩 요청·기록·후보·순위·결과 차이 0. 즉 API 오류만 나는 경우의 동작은 `8b9bbe8`과 같다.
  - 설정 해시(`configs/` 변경 없음): 브로슈어 끔 `83da77d33c76`, 켬 `d6caab35b96e`. `565037a`와 다른 것은 `embedding.query_retries`·`query_retry_delay_s` 키 때문이다(의도).
  - 실제 API: 미실행.
- 미해결(제안): 평가 실행기에서 답 전체를 재시도한 질문의 앞 시도 `vector_retries`가 `retrieval.jsonl`에 남지 않는다. 필요하면 `Trace`에 질문 단위 합계를 두거나, 실행기가 답 전체를 재시도할 때는 질의 임베딩 다시 부르기를 건너뛰는 방법이 있다(둘 다 미구현·미측정).
- 다음: 리뷰 뒤 `main` 병합 여부는 안중섭 결정. 병합하면 PC 공식 서버를 새 커밋으로 다시 켜야 반영된다.

### 2026-11-27 13:25 KST — Claude (안중섭 요청) · `fix/1127-embedding-retry` 를 `main` `e60418d` 위로 옮김

- 내용: 그 사이 `main` 에 #57~#63 이 머지돼 브랜치를 두 번 다시 올렸다(rebase: 13:05 `80d5503`, 13:25 `e60418d`). 손으로 맞춘 곳은 `AI_WORKLOG.md` 끝부분뿐이고 양쪽 기록을 모두 남겼다. `configs/official.yaml` 은 `main` 의 `brochure_dash_rule: true`(#63)와 이 브랜치의 `embedding.query_retries`·`query_retry_delay_s` 가 자동으로 함께 들어갔고, 나머지 파일은 옮기기 전과 같다(파일별 비교, 실측). 커밋 꼬리말의 작성 도구 표기를 지금 세션 표기로 맞췄다.
- 검증(실측): 전체 단위 테스트 634개 통과(`main` `e60418d` 613개 + 이 브랜치 21개). 오프라인 요청 비교(BM25만, 가짜 생성기, 브로슈어 켬, 허용 10묶음 499번 실행): `e60418d` 와 차이 0(임베딩 오류가 없을 때 요청이 같다는 뜻).
- 미실행: 실제 API. 오류를 흉내 낸 159문항 탐침은 옮긴 뒤 다시 돌리지 않았다(단위 테스트 21개가 같은 경우를 다룬다).
- 다음: 양성용·조영우 리뷰. 머지 여부와 시점은 안중섭 결정.

### 2026-11-27 — Claude (조영우 요청) · 2차 후보: 브로슈어 근거 붙이는 조건 tail_min_words 1 → 3 (결론 규칙은 채택 안 함)

- 배경: 브로슈어 켬(#55, tail + append)에서는 질문 모델이 브로슈어 4모델이면 브로슈어와 관계없는 설명서 질문에도 브로슈어 근거가 최대 2개 붙는다. 오프라인으로 B26 브로슈어 정답 쪽을 유지하는 가장 큰 값이 3이었다(1·2·3: 17/20, 4: 14/20).
- 변경 파일(브랜치 `perf/1127-brochure-tail-min-words`, 기준 `a4f1a66`): `configs/brochures.yaml`(`search.tail_min_words: 3`), `tests/test_brochure_tail.py`(가짜 조각으로 붙이기 동작을 시험하는 `search_config`는 `tail_min_words: 1`로 고정, 공식 기본값 기대값 1 → 3), `AI_WORKLOG.md`.
- 실제 API 실측(main `a4f1a66` 기준, 개발 평가 116 + 브로슈어 B26 20 = 136문항 × 세 갈래 × 2회, 같은 세션 블라인드 Sonnet 채점, 문항별 2회 중 낮은 점수, 오류 0). 측정 때는 실행기가 `tail_min_words`만 바꿨다(파일은 그대로, 설정 해시는 같게 기록됨):
  - 기준 85.7 / **tail_min_words 3: 86.4**(오름 4·내림 2, p=0.69), 브로슈어 20은 97.5 그대로, 함정 31은 96.8 → 100, 합계 토큰 **−1.6%**(968.8k → 953.2k)
  - 결론 규칙(`conclude_rule`, 근거로 결론을 낼 수 있으면 '확인할 수 없다' 대신 결론): 3과 함께 켜면 86.0(오름 8·내림 9), R26B-16이 새로 거부, 회차 차이 6 → 8, 토큰 +0.7%다. **채택하지 않는다.** 스위치 코드는 로컬 브랜치 `exp/1127-conclude-rule`에만 있다(올리지 않음).
- 오프라인 확인(실측, 저장 벡터·가짜 생성기): main과 다른 문항 143/428, **설명서 근거 글이 다른 문항 0**, 브로슈어 근거가 빠진 문항 59, 요청 글자 −4.1%. 전체 테스트 `Ran 644 tests ... OK`. PR #64와 함께 합쳐도 충돌이 없다.
- 다음: 리뷰 뒤 머지 → (#64·#65와 함께) 서버 재시작 → 2차 제출. 1차(#76)는 운영진 검토 대기 중이다.

### 2026-11-27 — Claude (양성용 요청) · Codex 중단 작업 이어서: 복합 근거 보완(기본 꺼짐)을 최신 main 위로 옮기고 재검증

- 배경: Codex(양성용 요청)의 "복합 근거 보완 구현"이 구현·오프라인 검증 뒤 PR 게시 전에 사용량 제한으로 멈췄다. 로컬 작업 전체는 14:26 stash `backup-local-work-before-main-a4f1a66`(main 체크아웃)에 보존돼 있다. stash 는 건드리지 않고 파일만 읽어 옮겼다.
- 변경 파일(브랜치 `feat/1127-mixed-evidence`, 기준 `a4f1a66`): `src/brag/context_evidence.py`(새), `src/brag/official_pipeline.py`(쪽 묶음·tail 묶음에 브로슈어 최소 hit, 생성 직전 같은 쪽 번호 절차 보완 연결), `configs/official.yaml`(`context_brochure_min_hits: 0`, `context_same_page_procedure_chars: 0` — 기본 꺼짐), `configs/mixed_evidence.yaml`(후보 3·600), `scripts/check_mixed_evidence.py`, `tests/test_context_evidence.py`, `docs/data_contract.md` 7절, `reports/2026-11-27_mixed_evidence_implementation.md`.
- 검증(실측, 로컬 데이터 사본, API 0회): 전체 테스트 659개 통과. 끔/켬 비교 140문항 — 복합 6/8→8/8, 추가 정답형 23/27→26/27, 기존 Hit 79/79 유지, 근거 글자 +1.20%, 바뀐 문항 63, 하락·새 누락 0. Codex 의 e60418d 기준 기록과 같은 값.
- 운영 영향: 기본값이 0 이라 머지해도 서버 답은 바뀌지 않는다(코드상 0 이면 기존 build_page_contexts 결과를 그대로 돌려주고 절차 보완도 부르지 않는다. Codex 는 구버전에서 끔 결과 1120행이 수정 전과 같음을 확인했고, 이번에는 끔 상태 요청 동일성을 따로 재지 않았다). 켜려면 실제 생성 비교 후 팀 결정.
- 실제 답변 비교(16:02–16:24, AI 채점): 140문항×2회 끔 94.3 → 켬 95.5(+1.3, 구간 −0.5~+3.4), 바뀐 60문항 +3.3, 복합 8 87.5→100, 추가 30 92.5→98.3, 토큰 +0.84%, 2회 모두 1→0 없음. 최종 확인 H26-11~22 95.8=95.8. 미리 정한 기준 모두 통과 → 켬 권장(제안, 팀 결정). 비용 추정 생성 약 $0.20·채점 약 $0.15.
- 남은 일: V27-06(표준 용지함 무게 행 미전달), HTTP 테스트 정체. push·PR 은 양성용 확인 후(2026-11-27 진행).
- 정정(양성용): 이 기록과 바로 위 "PR #61 리뷰 반영" 기록의 요청자를 처음에 "조영우"로 잘못 적었다. Claude 가 저장소 `CLAUDE.md` 의 사용자 메모만 보고 판단한 오류이며, 실제 요청자는 양성용이다(이 PC 의 git 사용자·GitHub `dydtlsrl`). 같은 PC 의 main 체크아웃에 있던 미커밋 기록(PR #64·#65 확인 등)도 같은 오류가 있고, 그 기록은 14:26 stash 안에 있어 손대지 않았다.
- PR #67 Codex 리뷰 P2 반영(자동 대응): 같은 쪽 절차 보완이 빠진 단계를 묶음 끝에 붙여, 이미 2·3단계가 있고 1단계만 빠진 경우 2→3→1 순서로 전달될 수 있었다. 더할 청크를 문서 위치(`index.pos`) 순서의 제자리에 끼워 넣도록 `src/brag/context_evidence.py` 수정, 테스트 1개 추가(수정 전 코드에서 실패 확인). 전체 테스트 660개 통과. 오프라인 비교 결과 동일(복합 6/8→8/8, 추가 23/27→26/27, 글자 수 같음), 140문항 켬 상태 전달 근거 280개 중 바뀐 것 0 → 실제 API 비교 결과는 그대로 유효.

### 2026-11-27 — Claude (조영우 요청) · Day-5 2차 제출 구성: #64·#65·#66·#67 머지 + #67 스위치·질의 임베딩 캐시 켜기

- 1차 제출 #76(14:25, `a4f1a66`) 포털 결과(첫 스냅샷): Composite 85.62(1위), Answer 81.9%, Evidence 100%, Hit@5 100%, Abstention 96.7%, **False Answer 50.0%**, P95 3,172ms, 토큰 140,847. False Answer는 근거 없음 문항 중 하나에 답한 것으로 추정한다(문항은 비공개).
- 통합(조영우): #64(브로슈어 후속) → #65(질의 임베딩 재시도) → #66(브로슈어 tail_min_words 3) → #67(복합 근거 스위치, 성용) 순서로 머지했다. 각 PR 브랜치에 main을 합칠 때 겹친 곳은 `AI_WORKLOG.md`뿐이었고 양쪽 기록을 모두 남겼다. 머지마다 전체 테스트를 통과했다(677·677·693).
- 이 PR(브랜치 `perf/1127-2nd-submission-on`): `configs/official.yaml`에서 `retrieval.query_embedding_cache: true`, `context_brochure_min_hits: 3`, `context_same_page_procedure_chars: 600`. `tests/test_query_embedding_retry.py`의 `Run` 도우미는 시험이 켤 때만 캐시를 쓰게 했다(공식 설정을 켜자 실제 캐시 파일을 읽어 22개가 실패했다).
- 주의(실측): 테스트 수정 전 실패한 실행이 로컬 `indexes/query_embeddings.sqlite3`에 **가짜 벡터 2개**를 써서 지웠다. 서버 PC에서 이 수정 전 커밋으로 테스트를 돌린 적이 있으면, 서버 재시작 전에 그 파일을 지워야 한다.
- 검증(실측, 저장 벡터·가짜 생성기): 전체 테스트 `Ran 693 tests ... OK`, eval 428문항 오류 0. 1차 커밋 `a4f1a66` 대비 요청이 바뀐 문항 177개, 요청 글자 −3.35%(#66 감소 + #67 증가).
- 이날 2차 후보로 시험하고 버린 것(실측, 136문항×2, 블라인드): 결론 규칙(+0.4, 9문항 하락), 브로슈어 기능 행 규칙(+1.1, 브로슈어 문항 변화 없음), 지시문 줄이기(±0, 토큰 −0.6%). 코드는 로컬 브랜치 `exp/1127-conclude-rule`, `exp/1127-2nd-prompt-tweaks`에만 있다.
- 다음: 서버 PC를 새 main으로 재시작(브로슈어 조각·색인 확인, `BRAG_OFFICIAL_*` 비우기) → 사전 테스트 → 2차 제출(22:00 전). 2차 결과에서 False Answer를 함께 본다.

### 2026-11-27 16:58 KST — Claude (요청: 안중섭) · 질의 임베딩 429(요청 한도 초과)도 한 번 다시 부르고 키워드 검색으로 이어 감 (브랜치 `fix/1127-embedding-retry`, PR #65, `ab1ee56` 위, 푸시 안 함)

- 무슨 일이 있었나(출처: 공식 서버의 `logs/usage_calls.jsonl`. 요청자가 전해 준 내용을 옮겼고, 이 작업에서 그 로그 파일을 다시 열지는 않았다): 오늘 공식 1차 제출(서버 `main` `a4f1a66`)의 2회차 30문항이 모두 실패했다. 14:30:00~14:30:10 KST 사이 30문항 전부에서 질의 임베딩(text-embedding-3-small) 호출이 HTTP 429(요청 한도 초과)로 거절됐고, 서버는 문항마다 HTTP 500 으로 답했다. 포털이 문항마다 곧바로 한 번 다시 보냈지만 또 429 였다. 생성 호출은 한 번도 하지 않았다. 두 시간 뒤 시험은 정상이었다. 공용 키의 일시적인 요청 한도로 보인다(추정, 원인은 확인하지 못함).
- 왜 질문이 통째로 실패했나(코드 확인, `ab1ee56`): `OpenAIEmbedder`(`src/brag/openai_models.py`)는 연결 오류·시간 초과·HTTP 500/502/503/504 만 `RetryableError` 로 올리고, 429 를 포함한 나머지 HTTP 오류는 `RetrievalError` 로 올렸다. `retrieve()`(`src/brag/official_pipeline.py`)는 `RetryableError` 만 잡아 키워드 검색(BM25)으로 이어 간다. 그래서 429 는 키워드 검색으로 넘어가지 못하고 질문이 오류로 끝났다. PR #65 의 한 번 다시 부르기도 `RetryableError` 만 대상이라 429 에는 듣지 않았다.
- 바꾼 것(정해진 동작대로, 새 설계 없음):
  - `src/brag/openai_models.py`: 질의 임베딩의 429 를 5xx 처럼 `RetryableError(stage="retrieval")` 로 올린다(`EMBEDDING_RETRYABLE_HTTP_STATUS` = 기존 5xx + 429). 그래서 `embedding.query_retries: 1` 이면 0.5초 뒤 한 번 다시 부르고(남은 시간 조건은 그대로), 또 실패하면 키워드 검색으로 이어 간다(`vector_fallback: true`). `query_retries: 0` 이면 바로 키워드 검색으로 간다. 그 밖의 4xx(400·401·403·404·422)는 그대로 `RetrievalError` 다(다시 부르지 않고 키워드 검색으로도 가지 않는다). 생성 쪽 집합 `RETRYABLE_HTTP_STATUS` 는 건드리지 않았다.
  - 같은 파일 `http_error_reason()`: 실패 기록의 사유. 429 이고 SDK 예외에 짧은 코드(`exc.code`, 소문자·숫자·밑줄 1~40자)가 있으면 `HTTP 429 (rate_limit_exceeded)` 처럼 괄호로 붙인다. 코드가 없거나 형식이 다르면 `HTTP 429` 만 남긴다. 오류 메시지 본문·헤더는 남기지 않는다. 임베딩과 생성의 실패 기록 두 곳에서 쓴다(생성은 기록 사유만 바뀌고 동작은 그대로다).
  - `src/brag/official_pipeline.py`(`_RetryQueryEncode` 설명·주석만), `src/brag/tracing.py`(`RetryableError` 설명 두 줄), `configs/official.yaml`(주석만, 값은 그대로), `docs/data_contract.md`(4절 재시도 설명, 6절 reason 형식 표), `docs/team_agent_api_v2.md`.
  - `tests/test_query_embedding_retry.py`: 21개 → 45개. "429 는 다시 부르지 않는다"던 시험을 새 규칙으로 바꾸고, 나머지 4xx 는 다시 부르지 않고 키워드 검색으로도 가지 않는다는 것을 더 엄하게 확인한다.
- 동작(실측, 오프라인. 실제 `OpenAIEmbedder`·`retrieve()`·공식 API 에 가짜 클라이언트. 앞은 `ab1ee56` 사본, 뒤는 이 변경):
  - 임베딩 429 한 번 뒤 성공: `RetrievalError`(질문 실패, 호출 1번) → 한 번 다시 불러 벡터 사용(호출 2번, 기록 2줄, 순위는 첫 호출 성공과 같음).
  - 임베딩이 내내 429, `query_retries: 1`: `RetrievalError`, 공식 API HTTP 500 → 키워드 검색으로 답함, 공식 API HTTP 200(임베딩 호출 2번, 기록 2줄 모두 `HTTP 429 (rate_limit_exceeded)`, `vector_fallback: true`, `vector_retries: 1`).
  - 임베딩이 내내 429, `query_retries: 0`: `RetrievalError` → 호출 1번 뒤 키워드 검색.
  - 브로슈어 꼬리 병합(`_EncodeOnce`): 설명서 검색이 키워드 검색으로 넘어간 뒤 브로슈어 검색은 임베딩을 다시 부르지 않는다(키워드 채널만). 질문당 임베딩 호출은 `query_retries: 1` 이면 2번, `0` 이면 1번. 오류 없이 끝나고 `vector_fallback: true` 가 남는다.
  - 400·401·403·404·422: 앞뒤 모두 `RetrievalError`, 호출 1번, 키워드 검색 안 함(변화 없음).
  - 생성 429: 앞뒤 모두 `GenerationError`, 다시 부르지 않음, 공식 API HTTP 500, 평가 실행기 `generation_error`(시도 1번). 기록 사유만 `HTTP 429` → `HTTP 429 (rate_limit_exceeded)`.
  - 키워드 검색 결과도 없는 질문의 429: `RetrievalError` → `RetryableError`(검색 단계, 오류 글에 본문 없음). 평가 실행기는 앞에서는 답을 다시 하지 않았고(`retrieval_error`, 시도 1번), 이제는 답 전체를 한 번 다시 한 뒤 `retrieval_error` 로 끝난다(시도 2번, 임베딩 호출 4번). 공식 API 는 어떤 예외든 HTTP 500 으로 답하므로 이 경우는 앞뒤 같다(코드 확인, 이 경우만 따로 돌리지는 않음).
- `OpenAIEmbedder` 의 다른 호출자(실측, 내내 429 인 가짜 클라이언트): 조각 색인 만들기(`VectorRetriever` 생성자 = `warmup()`·`scripts/build_official_index.py`), `build_shard`(`scripts/build_incremental_index.py`), 질의 캐시(`scripts/check_vector_incremental.py`·`scripts/validate_retrieval.py`) 모두 앞뒤 똑같이 1번 부르고 멈추며 파일을 남기지 않는다. 바뀐 것은 오류 이름(`RetrievalError` → `RetryableError`)과 기록 사유뿐이다. 다시 부르기는 `retrieve()` 안에만 있어서 색인 만들기는 다시 부르지 않는다. 세 스크립트는 `except Exception` 으로 잡아 보고서의 `error_type` 글자만 달라진다.
- 검증과 실제 결과(실측):
  - 전체 단위 테스트 `python -B -m unittest discover -s tests`: `ab1ee56` 665개 OK → 689개 OK.
  - 새 시험 파일을 `ab1ee56` 코드 사본에 돌리면 45개 중 21개가 실패한다(하위 시험까지 세는 unittest 표시로는 실패 11·오류 27. 예: 공식 API `500 != 200`, `RetrievalError: OpenAI 임베딩 API 오류 429`). 즉 시험이 예전 동작을 잡는다.
  - 변이 9개(임베딩 429 를 집합에서 뺌, 401 도 다시 부름, 모든 상태 코드에 코드 붙임, 코드 형식 검사를 부분 일치로, 길이 제한 없앰, 생성 429 도 `RetryableError`, 생성 사유에 코드 안 붙임, 키워드 검색으로 넘어간 뒤 브로슈어 검색이 임베딩을 부름, 오류 본문을 사유에 넣음)를 새 시험이 모두 잡았다.
  - 첫 임베딩 호출이 성공할 때: `ab1ee56` 사본과 이 변경에서 임베딩 요청·벡터·순위·생성 요청(프롬프트)·Trace·사용량 로그 줄을 찍어 비교했다(`called_at` 만 뺌). 가짜 조각으로 만든 11개 경우(`retrieve()` 2, 벡터 2, 브로슈어 꼬리 병합을 켠 `answer()` 7문항) 88,889바이트가 바이트 단위로 같다. 실제 조각·실제 질문으로는 돌리지 않았다.
  - `configs/official.yaml` 을 읽은 값은 `ab1ee56` 과 같다(주석만 바뀜).
  - 실제 API: 미실행(네트워크·키 사용 없음). 실제 SDK 의 429 예외에 `code` 가 어떤 값으로 오는지는 설치된 SDK 코드(`openai` 2.54.0 의 `APIError.code`)로만 확인했다.
- 미해결:
  - 요청 한도에 걸린 원인은 모른다(같은 공용 키를 누가 썼는지 확인 못 함).
  - 생성 호출의 429 는 다시 부르지 않는다(팀 결정: 생성 다시 부르기는 평가 실행기의 일). 요청 한도가 생성까지 막으면 그 질문은 지금도 HTTP 500 이다.
  - 오늘처럼 429 가 10초 넘게 이어지면 0.5초 뒤 다시 불러도 또 429 일 가능성이 크다(추정). 그때는 키워드 검색만으로 답하므로 질문은 살지만 벡터 검색 없이 찾은 근거라 검색 품질은 내려갈 수 있다(얼마나 내려가는지는 이번에 재지 않음).
  - `insufficient_quota`(잔액 부족)도 429 라 똑같이 키워드 검색으로 조용히 넘어간다. 사용량 로그의 `HTTP 429 (insufficient_quota)` 와 `vector_fallback: true` 로만 보인다.
  - 위 "현재 상태 스냅샷"의 11:40 줄은 아직 "429 는 다시 부르지 않는다"고 적혀 있다. 앞 기록을 고치지 말라는 요청에 따라 그대로 두었다.
- 다음: 팀 리뷰 → 안중섭이 정하면 머지 → PC 공식 서버를 새 커밋으로 다시 켜기. 제출 중에는 공용 키로 다른 API 호출(실험·평가)을 하지 않는다.
