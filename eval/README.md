# 평가 자료

| 파일 | 내용 | 커밋 |
| --- | --- | --- |
| `questions.example.jsonl` | 형식 예시 (가짜 질문) | O |
| `dev_questions.jsonl` | 공개 개발 질문 10개 (배포 조건 확인 후) | 조건 확인 후 |
| `extended_questions.candidates.jsonl` | 팀 내부 검증 질문 **후보** (AI 초안, `verified: false`) | O |
| `extended_questions.candidates.md` | 후보 검증 체크리스트 (PDF 쪽 확인용) | O |
| `private/` | 비공개 자료, 공개 범위가 불확실한 자료 | **X (무시됨)** |

형식은 [`docs/data_contract.md`](../docs/data_contract.md) 5절을 따른다.

- 확장 질문의 정답 근거(쪽 번호)는 PDF 원문을 직접 보고 적는다. 원문 문장을 길게 옮기지 말고 핵심 사실만 짧게 적는다.
- 최종 비공개 평가 문항에 맞춘 수동 보정은 금지다.

## 내부 질문 검증 방법

1. `extended_questions.candidates.md`의 표를 보면서 질문마다 PDF의 해당 쪽을 연다.
2. 정답 요약과 적용 모델이 원문과 맞는지 확인한다.
3. `.jsonl`에서 맞으면 `"verified": true`로 바꾸고, 틀리면 고치거나 그 줄을 지운다.
   - 검증한 사람과 날짜는 `verify_note`에 덧붙인다.
4. **`verified: false`인 질문은 평가 실행기가 자동으로 뺀다.** 확인하지 않은 정답으로 점수를 내지 않기 위해서다.

## 평가 실행 방법

```powershell
python scripts/run_eval.py --questions eval/extended_questions.candidates.jsonl --pipeline brag.demo_pipeline:answer
python scripts/score_run.py runs/<run_id>
python scripts/compare_runs.py runs/<A> runs/<B> runs/<C>
```

- `brag.demo_pipeline:answer`는 실행기를 시험하는 **가짜 파이프라인**이다. 실제 검색·생성 함수를 만들면 `--pipeline 모듈:함수`로 바꾼다.
- 결과는 `runs/<run_id>/`(Git 제외)에 쌓인다.
- 원문 없는 요약 보고서는 `reports/<run_id>.md`(커밋 가능)에 쌓인다.
- 사람 채점: `runs/<run_id>/grading_sheet.csv`의 `answer_score`·`evidence_score` 칸에 0~1을 적고 저장한 뒤, `score_run.py`를 다시 실행한다.
- 공식 질문(`public_dev`)과 내부 질문(`extended`)은 보고서에서 그룹별로 따로 집계된다.
