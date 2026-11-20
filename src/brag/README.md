# Brother RAG 코드

파이프라인의 Python 코드를 이 경로 아래에 둡니다. 담당자는 팀 합의 전 **임시 담당**입니다(`docs/TEAM_TASK_GUIDE.md`).

## 파이프라인 (질문 → 검색 → 답변)

| 파일 | 역할 | 담당 | 상태 (2026-11-20) |
| --- | --- | --- | --- |
| `models.py` | 질문 속 모델명 인식·표기 통일("T830" → DCP-T830DW), 범위 밖 모델 구분 | 공통 | **구현됨**, 테스트 9개 |
| `ingest.py` | PDF를 읽어 모델·페이지가 연결된 조각을 만듭니다 (`python scripts/build_chunks.py`) | 안중섭 (v0.1은 Claude 작성, 검토 요청) | **v0.1 구현됨** — 조각 3,976개, 테스트 18개, 정답 근거 35/35쪽 포함 |
| `textproc.py` | BM25용 토큰화 (한글 bigram + 모델명 통째, 설치 불필요) | 공통 | **구현됨** |
| `retrieval.py` | Vector, BM25 기반 Hybrid 검색과 재정렬 | 양성용 | `BM25Retriever`·`boost_by_models`·`rrf_fuse` **구현됨**, Vector·재정렬은 뼈대 |
| `answer.py` | 진입점 `answer(question, trace)`: 모델 인식 → 문서 제한 → BM25 → (생성) | 장충만 | 검색까지 **구현됨**(설정 `configs/retrieval.yaml`), 생성은 TODO → 지금은 근거만 반환 |

`answer.py`의 `answer()`는 평가 실행기와 화면(`app/streamlit_app.py`)이 함께 부릅니다. 검색·생성이 연결되기 전에는 `retrieval_error`로 기록됩니다.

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
