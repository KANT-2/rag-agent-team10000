# 요구사항 대조표

발제문(팀원이 공유한 공식 요구사항, 2026-11-20 확인)을 요약해 현재 상태와 대조한다.
발제문 전문은 저작권·공개 범위 때문에 저장소에 옮기지 않고 요약만 둔다.
상태: ⬜ 미착수 · 🟨 진행 중 · ✅ 완료(증빙 있음) · ❓ 미확인

최종 갱신: 2026-11-23 (Codex, 양성용 요청 — API v2 로컬 구현·검증, 제출 전)

## 1. 사전 확인 항목

| 항목 | 상태 | 메모 |
| --- | --- | --- |
| 팀 역할 분담 | ❓ | 제안만 있음 → `plan_and_roles.md`. 팀 회의에서 확정 필요 |
| 공개 개발 질문 10개 | ❓ | 확보 여부 미확인. 받으면 `eval/dev_questions.jsonl` (공개 자료라면) |
| 공식 생성·임베딩 모델 | ✅ | 공지 #621/#712: `gpt-6-luna`, `text-embedding-3-small`. 로컬 실호출 성공 |
| API 키·예산 | 🟨 | 키는 로컬 `.env`에 저장·Git 무시 확인. 전체 DEV 평가 예산은 미확인 |
| 외부 모델로 자료 전송 가능 여부 | ✅ (공식 평가 경로) | 공지에서 OpenAI 공식 모델 사용을 필수로 지정. 키·원문·응답 로그의 비밀정보 금지 준수 |
| 비공개 평가 일정·제출 형식 | ✅ 확인 | API v2·Preflight·main SHA 형식 확인. 포털 등록·공식 제출은 미실행 |
| 공식 PDF 2종 URL 접근 | ✅ | HEAD 요청 200 OK (2026-11-20). 잉크젯 8,739,442 B / 레이저 6,680,155 B |
| robots.txt | ✅ | `User-agent: *` 규칙에 PDF 경로(`/g/s/id/htmldoc/...`) 금지 없음 (2026-11-20) |
| 실행 하드웨어 | ✅ | 조영우 PC: RTX 5060 Laptop 8GB, RAM 31GB, Python 3.12. 다른 팀원 환경은 미확인 |

## 2. 필수 구현 (공식 배점 영역 포함)

| No | 요구사항 | 배점 영역 | 상태 | 필요한 증빙 |
| --- | --- | --- | --- | --- |
| 1 | 공식 PDF 2종 수집, URL·해시·버전·수집 일시 | 데이터 10 | ✅ 2026-11-20 (쪽수 466/633 일치) | `data/manifest/sources_manifest.json` |
| 2 | 10개 모델 적용 범위 구분, 범위 밖 모델 제외 | 데이터 10 | ✅ (사람 표본 대조 남음) | 청크별 `applicable_models`·`models_source`, 정답 쪽 64/64 포함 |
| 3 | 파싱·청킹, 표·각주·페이지 경계 점검 | 데이터 10 | 🟨 v0.2 구현, 한계 기록 | `src/brag/ingest.py`, `tests/test_ingest.py`. **안중섭 원문 대조 표본 20개 필요** |
| 4 | 필수 메타데이터 (document_id, chunk_id, applicable_models, document_type, source_url, title, page/section, version, collected_at) | 데이터 10 | ✅ | `data_contract.md` 2절, 테스트로 필드 존재 확인 |
| 5 | A. Vector Baseline: 후보 수·순위·점수·chunk_id 기록 | RAG 20 | ✅ | `BRAG_RETRIEVER=vector`, 검색 로그 |
| 6 | B. BM25 + Vector Hybrid, 결합 방식(RRF 등)·중복 제거·설정 기록 | RAG 20 | ✅ | RRF k=60, `configs/retrieval.yaml` |
| 7 | C. Hybrid + Re-ranking, 전후 순위·점수 기록 | RAG 20 | ✅ (기본값) | `rank_before` 포함 검색 로그 |
| 8 | 근거 기반 답변: 제목·URL·페이지/절 인용 | 정확도 45 | 🟨 공식 LLM 1문항 실호출 성공, 전체 DEV 평가 전 | `official_pipeline.py`, 로컬 API 응답의 공식 document_id·PDF 64쪽 확인 |
| 9 | 근거 부족 / 검색 오류 / 생성 오류 구분 표시 | 정확도 45 | ✅ (+시간 초과·처리 오류) | status 필드, 화면 |
| 10 | 캐싱 또는 쿼리 리라이트 1개 이상 + 효과 측정 | RAG 20 | ✅ 쿼리 리라이트 | 원·변환 질의 로그, 연습용·시험용 전후 Hit@5 (README) |
| 11 | 생성 모델 2개 이상, 동일 검색 결과·프롬프트로 비교 | 모델비교 5 | 🟨 도구 완료(`BRAG_REPLAY_RUN`), **실행 전** | 정책·예산 확인 후 실행 |
| 12 | 지표: Answer/Evidence Accuracy, Hit@5, Abstention, 평균·P50·P95 지연, 토큰, 비용, 성공·타임아웃률 | 효율 15 | 🟨 도구 완료, Answer/Evidence는 생성 후 채점 | `score_run.py`, 채점표 |
| 13 | 문항당 60초 제한, 네트워크·5xx만 1회 재시도 (시간·비용 포함) | 효율 15 | ✅ | `runner.py`, 테스트 |
| 14 | Streamlit 또는 웹/API: 질문·모델별 답변·근거·페이지 | 필수 | 🟨 Streamlit + API v2 로컬 동작, 외부 Endpoint 전 | `app/streamlit_app.py`, `app/team_agent_api.py` |
| 15 | README·고정 버전·의존성·실행 명령, 팀원 재실행 기록 | 협업 5 | 🟨 README 있음, **팀원 재실행 0건**, 버전 고정 전 | 각자 README대로 실행 후 AI_WORKLOG 기록 |
| 16 | 팀원별 구현·검증·리뷰 기록 (PR 또는 실험 리뷰) | 협업 5 | ⚠ PR #1~#4는 리뷰 없이 병합(조영우 결정) | **팀원별 PR·리뷰가 필요** — 각자 작업은 브랜치+PR, 다른 사람 PR 리뷰 1개 이상 |
| 17 | 실패 사례(교차 모델 인용, 검색 누락, 부당 거부) 개선 전후 | 모델비교 5 | 🟨 검색 단계 사례 기록(모델 가산점·재정렬·리라이트 전후) | 생성 연결 후 답변 단계 사례 추가 |

## 2-1. RAG League API v2 제출 준비

| 항목 | 상태 | 증빙·남은 일 |
| --- | --- | --- |
| `GET /health` | ✅ 로컬 | HTTP 200, `{"status":"ok"}`, LLM 호출 없음 |
| `POST /agent/invoke` 스키마 | ✅ 로컬 | answer/evidence/abstained/retrieved_chunk_ids/usage 계약 테스트 |
| 공식 모델 실호출 | ✅ 로컬 | 임베딩 1,536차원, 생성 completed, SDK usage 반환 확인 |
| 공식 벡터 색인 | ✅ 로컬 비추적 | 4,068개 × 1,536차원, `indexes/` Git 무시 |
| 실제 RAG 1문항 | ✅ 로컬 | DCP-T530DW ADF 질문 HTTP 200, 잉크젯 PDF 64쪽, 실제 토큰 합계 반환 |
| 64KB·55초 내부 제한 | ✅ 코드/단위 테스트 | 외부 네트워크를 포함한 P95는 공개 DEV로 추가 측정 필요 |
| 외부 접근 Endpoint | ⬜ | 서버 담당자 결정·방화벽/터널 검증 필요 |
| Portal Endpoint 저장·Preflight | ⬜ 승인 대기 | 명시 승인 전 실행 금지 |
| GitHub `main` 반영·40자리 SHA | ⬜ | 팀 리뷰와 병합 후 확인. PR #6/#7 무단 병합 금지 |
| 공식 제출 | ⬜ 승인 대기 | 명시 승인 전 실행 금지 |

## 3. 순위에 직결되는 규칙 (꼭 기억할 것)

- 경진대회 순위: **Answer Accuracy → Evidence Accuracy → P95 Latency(낮을수록)** 순.
- Answer Accuracy < 0.40 이면 효율성 15점이 0점.
- 비공개 100문항 중 **90문항은 정답이 있는 질문**, 10문항만 근거 없음. 정답형 질문을 거부하면 오답이다 → 거부 기준을 너무 엄격하게 잡지 않는다.
- 유형 비율: 기본 기능·사양 25, 사용법·설정·오류 25, 유사 제품 구분 20, 복합 조건·예외 20, 근거 없음 10.
  → 40%(유사 제품 구분 20 + 복합 조건 20)가 **모델별 적용 범위·각주** 처리에 달려 있다.

## 4. 금지·주의

- PDF 원문·정제 결과·색인, API 키·.env, 비공개 문항·정답표는 커밋 금지.
- 최종 평가 중 인터넷 검색, 질문별 수동 보정 금지.
- 유사 제품 FAQ의 내용을 대상 모델에 그대로 적용하지 않는다. FAQ는 선택이며 미확보 감점 없음.
- HTTP 403·CAPTCHA 등 접근 제한 시 해당 자료는 "미확보"로 기록.
