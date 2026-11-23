# RAG League Team Agent API v2 실행 안내

기준: Portal 공지 #621(2026-11-22 수정)과 Day-2 공지 #712(2026-11-23).
포털 등록·사전 테스트·공식 제출은 팀의 명시적 결정 뒤에 수행한다.

## 현재 구현

- `GET /health` → `{"status":"ok"}`. LLM을 호출하지 않는다.
- `POST /agent/invoke` → `answer`, `evidence`, `abstained`, `retrieved_chunk_ids`, `usage`.
- 생성 모델: `gpt-6-luna`.
- 임베딩 모델: `text-embedding-3-small`.
- 검색: BM25 + OpenAI Vector를 RRF로 결합하고 질문 모델의 PDF로 제한한다. 절차 질문이 아니면 사양 표 행 제목 신호를 더한다.
  같은 PDF 쪽 청크는 쪽마다 하나만 상위에 두고(`max_chunks_per_page`), 상위 5개 쪽마다 같은 쪽의 행·안내문·각주를 묶은 근거를
  생성 모델에 넘긴다(`context_mode: page`). 인용·`retrieved_chunk_ids`는 청크 단위 그대로다.
- 대상 10개 모델 없이 미등록·범위 밖 모델명만 있는 질문은 검색 없이 거부한다.
- 키 없이 검색·근거 단계만 점검: `python scripts/check_retrieval_offline.py` (벡터 채널 끔, 생성 호출 없음).
- 설정 비교용 환경 변수 `BRAG_OFFICIAL_RETRIEVAL`(JSON)은 `retrieval` 값만 덮어쓴다. **운영 서버에서는 비워 둔다**
  (`warmup()` 결과에 `retrieval_override`가 보이면 덮어쓴 상태다).
- 토큰: Responses API가 반환한 실제 생성 usage를 합산한다. 임의 추정하지 않는다.
- 시간 제한(제안 브랜치 `proposal/1123-robustness-citation`): 요청 마감 = 시작 + 55초 - 3초. 생성 호출은 25초,
  질문 임베딩은 10초까지만 기다린다. 네트워크·5xx 오류는 마감까지 10초 이상 남았을 때만 1회 다시 시도하고(사용량 합산),
  질문 임베딩이 실패하면 그 질문은 BM25 신호만으로 검색한다. 마감이 지나면 새 유료 호출을 시작하지 않고 504로 답한다.
- 선택: `BRAG_REQUIRE_OFFICIAL_INDEX=1`이면 저장된 공식 벡터 색인이 없을 때 서버 시작을 멈춘다(기본은 시작할 때 새로 만든다).
- 응답 정리(같은 제안 브랜치, `src/brag/response_guard.py`): 거부(`abstained=true`) 응답에는 근거를 붙이지 않고,
  인용 없는 답에는 답변 글을 가장 잘 뒷받침하는 근거를 붙인다. 응답 모델명이 날짜 붙은 스냅샷 이름이어도 공식 모델로 인정한다.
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
