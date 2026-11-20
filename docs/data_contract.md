# 데이터 규약 (초안 v0.2)

v0.2 (2026-11-20, Claude): `관련 모델:` 줄이 없는 절을 전 모델 적용으로 단정하지 않는다. `unresolved`(미확인) 값을 추가했다(근거: 0절 실측, `docs/TEAM_TASK_GUIDE.md` 검증 기록).

데이터·검색·생성·평가 담당이 서로 기다리지 않고 동시에 작업할 수 있도록 형식을 먼저 정한다.
PDF를 실제로 열어본 뒤 데이터 담당이 수정한다. 바꿀 때는 버전을 올리고 PR에 이유를 적는다.

## 0. PDF 구조 조사 결과 (2026-11-20, Claude 실측 — PyMuPDF 텍스트 기준)

| 항목 | 잉크젯 (`inkjet_ko`) | 레이저 (`laser_ko`) |
| --- | --- | --- |
| 쪽수 | 466 (발제문과 일치) | 633 (발제문과 일치) |
| 표지 모델 | 9개 — 범위 밖 4개: DCP-T535DW, DCP-T536DW, DCP-T735DW, MFC-T935DW | 12개 — 범위 밖 7개: HL-L2480DW, DCP-L2680DW, MFC-L2800DW, MFC-L2820DW, MFC-L2880DW, MFC-L2880DWXL, MFC-L2920DW |
| `관련 모델:` 줄이 있는 쪽 | 126쪽 | 226쪽 |
| `~모델만 해당` 표현이 있는 쪽 | 8쪽 | 13쪽 |
| 텍스트 없는(이미지) 쪽 | 0 → OCR 불필요 | 0 |
| PyMuPDF가 표를 찾은 쪽 | 113쪽 | 209쪽 |
| 인쇄 쪽 번호(page label) | C1, i, v … 이후 숫자. 예: PDF 51쪽 = 인쇄 45쪽 | 예: PDF 51쪽 = 인쇄 44쪽 |

관찰한 형식과 처리 방향(제안):
- 각 절 첫머리에 `Home > 장 > 절 > …` 경로(브레드크럼)와 제목이 있다 → `section_path`로 사용.
- 제목 바로 아래 `관련 모델: A/B/C` 줄이 있으면 그 절은 해당 모델에만 적용된다. **목록이 다음 줄로 넘어가는 경우가 있다**(레이저: 이 줄이 있는 226쪽 중 165쪽, 잉크젯: 126쪽 중 3쪽).
- 이 줄이 **없는** 쪽이라도 전 모델 적용으로 단정하지 않는다. 실측 결과 이 줄이 없는 쪽 중 잉크젯 58쪽·레이저 53쪽의 본문에 특정 모델명이 있었고, 기능 한정 표현은 잉크젯 13쪽·레이저 24쪽에 있었다. 본문에 모델명·기능 한정 표현이 없으면 `document_default`, 있는데 모델 단위로 나누지 못했으면 `unresolved`(미확인)로 표시하고 원문 대조 목록에 올린다.
- 앞부분 "중요 참고"에는 "별도로 지정되지 않은 경우 특정 모델의 LCD 메시지가 사용된다"는 안내가 있다. 화면 메시지 예시는 대표 모델 기준일 수 있다는 점을 답변 시 고려한다.
- 범위 밖 모델은 `applicable_models`에서 뺀다. 그 결과 목록이 비면 그 절은 대상 모델에 해당하지 않는다는 뜻이다. 이런 절도 "이 모델에는 없는 기능" 질문의 근거가 되므로 버리지 말고 `applicable_models: []`, `excluded_reason: out_of_scope_models_only`로 따로 표시한다.
- 절 안에서 `• DCP-T730DW/DCP-T735DW 210 - 355.6mm`처럼 **모델별 값이 나열**되는 경우가 있다 → 이런 블록은 모델 줄 단위로 나눠야 교차 모델 오답을 막을 수 있다.
- `(ADF 모델만 해당)`, `(특정 모델만 해당)`, `(무선 모델의 경우)`처럼 **모델명 대신 기능으로 한정**하는 표현이 있다 → "ADF 탑재 모델" 같은 기능→모델 표를 데이터 담당이 PDF 사양 절에서 만들어야 한다(미작성).
- 답변 인용은 `page_pdf`(PDF 쪽)와 `page_label`(인쇄 쪽)을 함께 표기하는 것을 제안한다.

## 1. ID 규칙

| ID | 형식 | 예 |
| --- | --- | --- |
| document_id | `inkjet_ko`, `laser_ko` (`configs/sources.yaml`) | `laser_ko` |
| chunk_id | `{document_id}:p{PDF쪽:04d}:{순번:03d}` | `laser_ko:p0123:002` |
| 표 행 청크 | 일반 청크와 같은 규칙, `chunk_type: table_row` | `inkjet_ko:p0041:005` |

- **쪽 번호 기준**: `page_pdf`는 PDF 뷰어의 1부터 세는 쪽 번호. 인쇄된 쪽 번호가 다르면 `page_label`에 따로 저장한다. 답변 인용에는 `page_pdf`를 쓰고, 인용 기준을 README에 명시한다(발제문 요구).
- 같은 파서·설정이면 같은 chunk_id가 나와야 한다(재현성). 파싱 규칙이 바뀌면 `chunker_version`을 올린다.

## 2. 청크 레코드 (`data/processed/chunks.jsonl`, 커밋 안 함)

```json
{
  "chunk_id": "laser_ko:p0123:002",
  "document_id": "laser_ko",
  "document_type": "user_manual_pdf",
  "title": "문서 제목",
  "source_url": "https://support.brother.com/...",
  "version": "Last-Modified 또는 표지 버전",
  "collected_at": "2026-11-20T15:00:00+09:00",
  "page_pdf": 123,
  "page_label": "118",
  "section_path": ["장 제목", "절 제목", "소절 제목"],
  "chunk_type": "text | table_row | table | footnote | procedure",
  "applicable_models": ["MFC-L2805DW", "MFC-L2885DW"],
  "models_source": "section_related_models | inline_model_list | table_column | footnote | capability_map | document_default | unresolved",
  "text": "검색·생성에 쓰는 본문 (절 제목을 앞에 붙임)",
  "footnotes": ["표·본문에 연결된 각주 원문"],
  "chunker_version": "0.1"
}
```

- `applicable_models`는 **대상 10개 모델만** 담는다. 표지에 있는 범위 밖 모델은 버린다.
- 모델 표시가 전혀 없는 일반 내용이면 문서의 `target_models` 전체를 넣고 `models_source: document_default`로 표시한다.
- 모델 표시가 있는데 판단하지 못했으면 `target_models` 전체를 넣되 `models_source: unresolved`로 표시한다. 검색에서 빼지 않고, 답변에서 "모델 적용 여부 확인 필요"를 알리는 방안을 실험으로 결정한다(팀 회의 안건).
- 표는 헤더를 각 행 청크에 반복해서 넣는다. 각주 기호(¹, *, 1 등)가 붙은 셀은 해당 각주 원문을 `footnotes`에 붙인다.
- 페이지 경계에서 잘린 표·절차는 이어 붙인 뒤 시작 쪽을 `page_pdf`로, 끝 쪽은 `page_pdf_end`(선택)로 둔다.

## 3. 검색 로그 (`runs/<run_id>/retrieval.jsonl`, 커밋 안 함)

질문 1개당 1줄. 원문 텍스트는 넣지 않고 chunk_id와 점수만 남긴다.

```json
{
  "run_id": "2026-11-22_B_rrf60",
  "config_hash": "sha1 of resolved config",
  "question_id": "dev-001",
  "query_original": "...",
  "query_used": "... (리라이트 적용 시)",
  "detected_models": ["DCP-T830DW"],
  "retriever": "A_vector | B_hybrid | C_rerank",
  "candidates": {
    "vector": [{"chunk_id": "...", "rank": 1, "score": 0.71}],
    "bm25":   [{"chunk_id": "...", "rank": 1, "score": 12.3}],
    "fused":  [{"chunk_id": "...", "rank": 1, "score": 0.032}],
    "reranked": [{"chunk_id": "...", "rank": 1, "score": 4.1, "rank_before": 3}]
  },
  "final_context_ids": ["..."],
  "latency_ms": {"vector": 0, "bm25": 0, "fusion": 0, "rerank": 0}
}
```

## 4. 답변 로그 (`runs/<run_id>/answers.jsonl`)

평가 실행기(`scripts/run_eval.py`, `src/brag/runner.py`)가 자동으로 쓴다. 파이프라인은 직접 쓰지 않는다. 파이프라인 함수 모양은 `src/brag/tracing.py` 맨 위 설명을 따른다.

```json
{
  "run_id": "...", "config_hash": "...", "question_id": "dev-001", "origin": "public_dev", "type": "spec",
  "target_models": ["DCP-T830DW"],
  "status": "answered | no_evidence | retrieval_error | generation_error | pipeline_error | timeout",
  "answer": "...",
  "citations": [{"chunk_id": "...", "document_id": "...", "page_pdf": 123, "page_label": "118", "section": "...", "title": "...", "source_url": "..."}],
  "error": {"type": "예외 이름", "message": "..."},
  "attempts": 1,
  "latency_ms_total": 0, "timed_out": false,
  "tokens": {"input": 0, "output": 0, "total": 0, "measured": true},
  "cost": 0.0, "cost_currency": "USD",
  "calls": [{"model": "...", "purpose": "generation", "input_tokens": 0, "output_tokens": 0, "cost": 0.0, "measured": true}],
  "cache_hit": false,
  "query_original": "...", "query_used": "... (리라이트 결과)",
  "meta": {"generator": "모델 이름@버전", "prompt_version": "p1"}
}
```

- `status` 의미
  - `answered`: 근거를 인용해 답함
  - `no_evidence`: 검색은 정상인데 근거가 없어 거부
  - `retrieval_error`: 검색 단계 예외
  - `generation_error`: 생성 API 예외·형식 오류
  - `pipeline_error`: 단계를 알 수 없는 예외 또는 잘못된 반환값 (코드 버그 가능성)
  - `timeout`: 60초 초과
- 재시도는 네트워크·5xx 오류(`RetryableError`)에 한해 1회. 재시도 시간·토큰·비용도 합산한다.
- `cost`는 파이프라인이 준 값이 없으면 `configs/eval.yaml`의 단가로 계산한다. 단가가 없으면 `null`(미산정)이다.
- 지표 계산(`scripts/score_run.py`)은 이 파일과 `retrieval.jsonl`을 읽는다. Hit@k는 `retrieval.jsonl`의 순위 목록을 쓴다. 우선순위는 `reranked` → `fused` → `vector` → `bm25`이며, chunk_id의 쪽 번호를 정답 근거 쪽과 비교한다.

## 5. 평가 질문 (`eval/*.jsonl`)

```json
{"question_id": "ext-mswap-003", "question": "...", "type": "spec | howto | model_diff | complex | no_evidence",
 "target_models": ["MFC-T930DW"], "expected_answer_points": ["핵심 사실 1"],
 "gold_evidence": [{"document_id": "inkjet_ko", "page_pdf": 41}], "origin": "public_dev | extended", "derived_from": "dev-003"}
```

- 공개 개발 질문: `origin: public_dev`. 직접 만든 질문: `origin: extended` + `derived_from`.
- 확장 유형: 모델명만 바꾼 질문, 표+각주를 함께 봐야 하는 질문, 근거 없는 질문.
