# Brother RAG 코드

파이프라인의 Python 코드를 이 경로 아래에 둡니다. 각 기능을 구현할 때 해당 파일을 추가합니다.

| 예정 파일 | 역할 |
| --- | --- |
| `ingest.py` | PDF를 읽어 모델·페이지가 연결된 문서 조각을 만듭니다. |
| `retrieval.py` | Vector, BM25 기반 Hybrid 검색과 재정렬을 담당합니다. |
| `answer.py` | 검색 근거로 답변과 인용을 만들고 처리 상태를 반환합니다. |

| 이미 있는 파일 (평가 도구) | 역할 |
| --- | --- |
| `tracing.py` | 파이프라인과 평가 실행기 사이의 약속. 파이프라인은 `answer(question, trace)` 함수 하나를 만들면 평가에 연결된다. |
| `runner.py` | 평가 실행기. 문항당 60초 제한, 네트워크·5xx만 1회 재시도, 상태·지연·토큰·비용 기록 (`scripts/run_eval.py`가 사용). |
| `metrics.py` | 채점기. 발제문 지표와 분모, 사람 채점표, 원문 없는 보고서 (`scripts/score_run.py`가 사용). |
| `demo_pipeline.py` | 실행기를 시험하는 **가짜** 파이프라인. 실제 검색·생성이 아니다. |

`answer.py`의 최종 함수가 `tracing.py`의 모양을 따르면 `python scripts/run_eval.py --pipeline brag.answer:answer`처럼 바로 평가할 수 있다.

실행 명령은 `scripts/`에서 관리합니다. 문서 조각, 검색 후보, 답변의 형식은 [데이터 규약](../../docs/data_contract.md)을 참고하세요.
