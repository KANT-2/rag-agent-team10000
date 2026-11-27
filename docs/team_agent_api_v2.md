# RAG League Team Agent API v2 실행 안내

기준: Portal 공지 #621(2026-11-22 수정)과 Day-2 공지 #712(2026-11-23).
포털 등록·사전 테스트·공식 제출은 팀의 명시적 결정 뒤에 수행한다.

## 현재 구현

- `GET /health` → `{"status":"ok"}`. LLM을 호출하지 않는다.
- `POST /agent/invoke` → `answer`, `evidence`, `abstained`, `retrieved_chunk_ids`, `usage`.
- 생성 모델: `gpt-6-luna`.
- 임베딩 모델: `text-embedding-3-small`.
- 검색: BM25 + OpenAI Vector를 RRF로 결합하고 질문 모델의 PDF로 제한한다. 절차 질문이 아니면 사양 표 행 제목 신호를 더한다.
  같은 PDF 쪽 청크는 쪽마다 하나만 상위에 두고(`max_chunks_per_page`), 최대 15쪽에서 같은 쪽의 행·안내문·각주를 근거로 묶는다(`context_mode: page`).
  한 쪽 묶음을 답에 사용하면 묶음에 포함된 행·안내문·각주와
  앞쪽에서 가져온 적용 범위 안내를 각각 원본 청크·PDF 쪽의 Evidence로 반환한다. `retrieved_chunk_ids`는 검색 청크 단위 그대로다.
- 기본 생성 프로필 `budget`은 검색 상위와 질문 관련 근거를 함께 고르고, 질문에 따라 최대 4~8쪽으로 한 번 생성한다.
  묻는 내용어(모델명을 뺀 두 글자 이상 낱말)가 12개 이상인 긴 질문에서는 그 한도 때문에 남긴 후보 가운데 질문 낱말이 많이
  겹치는 쪽을 2개까지 고른 근거 뒤에 더 보낸다(`retrieval.context_budget_extra`, 2026-11-26 V6). 제목과 본문에 겹치는 질문 토큰이 없으면 추가하지 않는다. 더한 근거는 중심 청크·범위 안내·
  각주와 질문 낱말이 든 같은 쪽 청크만 150자 안에서 보내고, 적용 모델이 원문에 명시됐는데 질문 모델이 없는 쪽은 더하지 않는다.
  여러 쪽에 걸친 절은 앞쪽의 적용 조건도 고려하며 선택한 근거 번호를 원래 PDF 인용과 연결한다.
- 비교용 프로필 `adaptive`는 근거 안내를 축약하고, 모델 범위가 확인된 단일 기종 질문은 6~10쪽에서 시작한다.
  비교·복합 질문은 전체 근거를 사용한다. 축소한 입력에서 근거가 부족하면 같은 요청 시간 제한 내에서 전체 근거로 다시 호출하고 두 호출의 토큰을 합산한다.
  `generation.context_profile`을 `standard`로 설정하면 기존 근거 문구와 전체 근거량을 사용한다.
- 대상 10개 모델 없이 미등록·범위 밖 모델명만 있는 질문은 검색 없이 거부한다.
- 키 없이 검색·근거 단계만 점검: `python scripts/check_retrieval_offline.py` (벡터 채널 끔, 생성 호출 없음).
- 설정 비교용 환경 변수 `BRAG_OFFICIAL_RETRIEVAL`(JSON)은 `retrieval` 값만 덮어쓴다. **운영 서버에서는 비워 둔다**
  (`warmup()` 결과에 `retrieval_override`가 보이면 덮어쓴 상태다).
- 토큰은 Responses API가 반환한 실제 생성 usage를 집계한다. 입력·출력 토큰이 누락되면 생성 오류로 처리한다.
- 질문 임베딩은 최대 12초와 전체 요청의 남은 시간 중 짧은 값을 사용한다. 연결·타임아웃·허용된 5xx 오류나 요청 한도 초과(429)가 나면 0.5초 뒤 한 번 더 부른다(`embedding.query_retries: 1`·`query_retry_delay_s: 0.5`, 2026-11-27. 남은 요청 시간이 24초(12초의 두 배)보다 적으면 다시 부르지 않는다). 그 밖의 4xx(잘못된 요청·인증 실패)는 다시 부르지 않고 BM25로 넘어가지도 않으며 검색 오류로 끝난다(HTTP 500). 다시 부르면 검색 기록에 `vector_retries: 1`이 남고 시도마다 사용량 로그에 한 줄씩 남는다(429 사유는 `HTTP 429 (rate_limit_exceeded)` 꼴, `docs/data_contract.md` 6절). 다시 부른 호출도 실패하면 BM25 근거로 진행하고 `vector_fallback`을 검색 기록에 남긴다. 응답에는 표시가 없으므로 서버 로그에 경고 한 줄(`vector_fallback request_id=... failed_embedding_calls=... reasons=[...]`, 로거 `brag.team_agent_api`)을 남긴다. BM25 근거도 없으면 검색 오류를 그대로 전달한다. 생성 호출의 429는 다시 부르지 않고 생성 오류(HTTP 500)로 끝난다(바뀌지 않음).
- 생성 호출에는 전체 요청의 남은 시간을 전달한다. 근거 부족 응답의 인용은 비우고 정상 응답의 같은 문서·쪽 인용은 한 번만 반환한다.
- `cache_hit`: 현재 캐시 미구현이므로 항상 `false`다.
- Evidence 문서 ID: `MAN-INKJET-CVT830`, `MAN-LASER-CVL2508`.

## 준비

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/fetch_sources.py --verify
python scripts/build_chunks.py
python scripts/build_official_index.py
```

`OPENAI_API_KEY`는 Git에서 무시되는 `.env`에만 둔다. 키 값, `.env`, PDF,
`data/processed/`, `indexes/`는 커밋하지 않는다.

Windows Code Integrity가 PyMuPDF의 서명되지 않은 DLL을 막는 PC에서는 보안 정책을
우회하지 않는다. PDF 청크 생성은 팀이 검증한 PyMuPDF 1.26.7을 사용하는 허용된
Linux/Docker 환경에서 수행하고 결과는 계속 비추적 상태로 둔다.

## 로컬 서버

```powershell
python -m uvicorn app.team_agent_api:app --host 0.0.0.0 --port 8001
```

로컬 확인:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health

$body = @{
  question = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"
  request_id = "local-check-1"
} | ConvertTo-Json

Invoke-RestMethod http://127.0.0.1:8001/agent/invoke `
  -Method Post -ContentType "application/json" -Body $body
```

`127.0.0.1`, `localhost`, `0.0.0.0`은 Portal 등록 주소로 사용할 수 없다. 외부에서
접근 가능한 주소 준비와 방화벽·터널 설정은 서버 담당자가 정한 뒤 별도로 검증한다.

## 제출 전 확인

1. Docker/허용 환경의 전체 단위 테스트 통과.
2. 공개 개발 질문으로 Answer/Evidence/Abstention과 60초 제한 측정.
3. 응답 64KB 이하, `usage.total_tokens = input_tokens + output_tokens` 확인.
4. 실제 실행 코드와 GitHub `main`의 40자리 SHA 일치.
5. 11월 24일 09:00 KST 이후 Portal Preflight 재실행.
6. 승인 전에는 Endpoint 저장, Preflight, 공식 제출을 실행하지 않는다.
