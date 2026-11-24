# Brother RAG 코드

파이프라인의 Python 코드를 이 경로 아래에 둡니다. 담당자는 팀 합의 전 **임시 담당**입니다(`docs/TEAM_TASK_GUIDE.md`).

## 파이프라인 (질문 → 검색 → 답변)

| 파일 | 역할 | 담당 | 상태 (2026-11-20) |
| --- | --- | --- | --- |
| `models.py` | 질문 속 모델명 인식·표기 통일("T830" → DCP-T830DW), 범위 밖 모델 구분 | 공통 | **구현됨**, 테스트 9개 |
| `ingest.py` | PDF를 읽어 모델·페이지가 연결된 조각을 만듭니다 (`python scripts/build_chunks.py`) | 안중섭 (v0.2는 Claude 작성, 검토 요청) | **v0.2 구현됨** — 조각 4,066개, 정답 근거 쪽 64/64 포함 |
| `textproc.py` | BM25용 토큰화 (한글 bigram + 모델명 통째, 설치 불필요) | 공통 | **구현됨** |
| `retrieval.py` | BM25, A Vector(BGE-M3), B Hybrid(RRF), C 재정렬(bge-reranker-v2-m3) | 양성용 (기본형은 Claude 작성, 검토 요청) | **구현됨**. 모델은 `scripts/build_index.py`로 받기 |
| `generate.py` | 답변 생성: 같은 프롬프트로 근거만 사용, 모델별 적용 여부 확인, JSON 출력(status/answer/used_evidence) | 장충만 (기본형은 Claude 작성, 검토 요청) | **구현됨**: `extractive`(모델 없는 기준점), `claude`(Claude API, `allow_external_api` 확인 후) |
| `answer.py` | 진입점 `answer(question, trace)`: 모델 인식 → 문서 제한 → 검색(설정) → 생성(설정) | 장충만 | **구현됨**. 설정은 `configs/retrieval.yaml`, `configs/generation.yaml` |
| `official_pipeline.py` | 공식 API 경로: 모델 인식 → 문서 제한 → BM25·OpenAI 벡터·사양 행 제목 신호 RRF → 쪽 분산 → 쪽 단위 근거 → `gpt-6-luna` | 양성용 | **구현됨**. 설정 `configs/official.yaml`, 키 없이 점검 `python scripts/check_retrieval_offline.py` |
| `context_builder.py` | 공식 경로의 쪽 분산(같은 쪽 청크는 하나만 앞에)과 쪽 단위 근거 묶음(같은 쪽 행·안내문·각주, 줄별 적용 모델 표시) | 공통 (2026-11-23 Claude 작성, 검토 요청) | **구현됨**, `tests/test_context_builder.py` |

`answer.py`의 `answer()`는 평가 실행기와 화면(`app/streamlit_app.py`)이 함께 부릅니다. 검색·생성 구성은 환경변수로 바꿔 실험합니다.

```powershell
$env:BRAG_RETRIEVER="hybrid_rerank"; $env:BRAG_GENERATOR="extractive"
python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.answer:answer --run-id 1121_C_extractive
```

같은 근거로 생성 모델만 비교할 때는 `BRAG_REPLAY_RUN=runs/<검색 실행 id>`를 함께 줍니다.

```powershell
python scripts/run_eval.py --questions <질문 파일> --pipeline brag.answer:answer
streamlit run app/streamlit_app.py
```

## 평가 도구 (조영우)

| 파일 | 역할 |
| --- | --- |
| `tracing.py` | 파이프라인과 평가 실행기 사이의 약속. 파이프라인은 `answer(question, trace)` 함수 하나를 만들면 평가에 연결된다. |
| `runner.py` | 평가 실행기. 문항당 60초 제한, 네트워크·5xx만 1회 재시도, 상태·지연·토큰·비용 기록 (`scripts/run_eval.py`, 화면이 사용). |
| `metrics.py` | 채점기. 발제문 지표와 분모, 사람 채점표, 원문 없는 보고서 (`scripts/score_run.py`가 사용). |
| `demo_pipeline.py` | 실행기·화면을 시험하는 **가짜** 파이프라인. 실제 검색·생성이 아니다. |

## 규칙

- 실행 명령은 `scripts/`, 설정값은 `configs/`에 둡니다.
- 조각·검색 후보·답변의 형식은 [데이터 규약](../../docs/data_contract.md)을 따릅니다.
- 다른 담당자의 파일을 고칠 때는 `AI_WORKLOG.md`에 먼저 적고, PR로 리뷰받습니다.
- 테스트: `python -m unittest discover -s tests -v`
