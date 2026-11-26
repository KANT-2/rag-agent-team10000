# 평가 자료

| 파일 | 내용 | 커밋 |
| --- | --- | --- |
| `questions.example.jsonl` | 형식 예시 (가짜 질문) | O |
| `dev_questions.jsonl` | 공식 학생용 공개 DEV 10문항 (`origin: public_dev`, 답변 가능 8·정보 부족 2) | O |
| `dev_questions.checks.json` | DEV 10문항 원문 대조용 (정답 쪽에 있어야 할 문자열 / 근거 없음 문항은 없어야 할 문자열). `python scripts/verify_questions.py --questions eval/dev_questions.jsonl --checks eval/dev_questions.checks.json` → 10/10 | O |
| `extended_questions.jsonl` | **팀 내부 검증 질문 50개** (`origin: extended`) | O |
| `extended_questions.md` | 위 50개를 사람이 읽기 쉽게 정리한 표 (질문·정답 요점·정답 쪽) | O |
| `extended_questions.checks.json` | 원문 대조 기준: 정답 쪽에 있어야 할 핵심 사실 문자열, 근거 없음 질문의 검색어 | O |
| `heldout_questions.jsonl` / `.md` / `.checks.json` | **시험용 40개** (`origin: heldout`). 설정을 고르는 데 쓰지 않고, 확정 후 한 번만 채점 | O |
| `additional_questions_1124.jsonl` | 11월 24일 별도 작성한 32문항. 매뉴얼로 답할 수 있는 24개와 근거 없음 8개로 첫 시험과 보완 후 재시험에 동일하게 사용 | O |
| `high_difficulty_questions_1124.jsonl` / `.checks.json` | 기존 100문항과 별도인 고난도 20문항. 다중 페이지·모델, 조건부 사양, 잘못된 전제, 복합 절차, 부분 근거·거부 각 4문항. 기존 공식 PDF 2종 원문 대조 | O |
| `variation_questions_1125.jsonl` | **표현 바꾼 견고성 평가 118문항** (`origin: variation`). 시험용 40 + 고난도 20을 뜻은 같게 표현만 바꿈(바꿔 말하기·키워드·모델명 표기·오타·어순, Penha et al. 2022). 정답이 틀린 `ho-no_evidence-004`는 제외. **시험용에서 만든 변형이라 탐색용**이다. 설정 조정·제출 설정 선택의 근거로 쓰지 않는다(11/25 양성용 리뷰). 생성: `python scripts/make_variations_1125.py` | O |
| `spec_row_rescue_probe_1125.jsonl` | 11월 25일 Claude가 만든 사양표 구제 점검 질문 31개. 기능이 없는 모델에 팩스·ADF 사양을 묻는 함정 13개(`probe_kind: scope_trap`, 값을 답하면 오답)와 단일 사양 조회 18개(`spec_lookup`). 생성 모델이 거부했을 때 사양표 값으로 되살리는 경로(`spec_row_restored`, `direct_specification_restored`)가 함정에 값을 답하지 않는지 보는 용도. 정답은 청크 원문으로만 대조해 `verified: false` | O |
| `fresh30_1125_questions.jsonl` / `.checks.json` | **11/25 새 30문항** (`origin: fresh_1125`). 공식 문서 4종(설명서 2 + 빠른 설정 가이드 2) 대상. 정답 쪽이 설명서만 15, 가이드·설명서 둘 다 6, 가이드만 5, 근거 없음 4. 설정을 고르는 데 쓰지 않은 처음 보는 문항으로, 가이드 검색을 켠 쪽과 끈 쪽 비교에 쓴다. `python scripts/verify_questions.py --questions eval/fresh30_1125_questions.jsonl --checks eval/fresh30_1125_questions.checks.json` → 30/30 (가이드 PDF 필요) | O |
| `brochure_1126_questions.jsonl` | **11/26 브로슈어 20문항** (`origin: brochure_1126`). Day-5에 추가될 제품 브로슈어 2종(`BRO-INKJET-T830`, `BRO-LASER-L2805`, 공지 BROTHER10-PUBLIC-v3) 대상. 사양 11, 모델 비교 6, 복합 2, 근거 없음 1. 사양표의 합쳐진 칸(여러 모델 열에 걸친 값), 같은 행의 대상 아닌 모델 값(DCP-T236/T436W/T536DW, HL-L2400D) 함정, 측정 조건·각주(ESAT, 에코 모드, ISO 기준), 설명서+브로슈어 함께 쓰기(B26-10 광택지 20매는 브로슈어에만)를 본다. 정답은 칸 좌표로 뽑은 값을 쪽 그림과 대조(Claude). 브로슈어 내부 문서 ID `inkjet_bro_ko`/`laser_bro_ko`는 제안값이라 조각 만들기 쪽 ID가 정해지면 맞춰 바꾼다. `verify_questions.py`는 아직 브로슈어를 몰라 미실행 | O |
| `private/` | 비공개 자료, 공개 범위가 불확실한 자료 | **X (무시됨)** |

형식은 [`docs/data_contract.md`](../docs/data_contract.md) 5절을 따른다. 최종 비공개 평가 문항에 맞춘 수동 보정은 금지다.

## 내부 검증 질문 50개 (2026-11-20)

- 유형 비율은 발제문 비공개 100문항과 같다: 기본 기능·사양 13, 사용 방법·설정·오류 12, 유사 제품 구분 10, 복합 조건·예외 10, 근거 없음 5
- 10개 대상 모델이 모두 들어 있다. 잉크젯 18문항, 레이저 27문항, 근거 없음 5문항이다.
- 만든 방법
  - 25개: 보조 AI 초안을 Claude가 원문과 대조해 고쳤다.
  - 25개: Claude가 PDF 원문에서 직접 사실을 찾아 만들었다.
- **검증**: `verified_by`에 "claude (PDF 원문 텍스트 대조)"로 적었다. 사람이 다시 볼 때는 `extended_questions.md`의 "확인 메모"가 있는 문항부터 본다. `python scripts/verify_questions.py`는 다음을 확인한다(2026-11-20 50/50 통과).
  - 정답 쪽에 핵심 사실 문자열이 있는지
  - "안 된다" 질문의 쪽에 해당 모델명이 없는지
  - 근거 없음 질문의 단어가 두 PDF에 없는지
  - 인쇄 쪽 번호가 맞는지
  - 질문 문장에서 모델명을 제대로 인식하는지
- 질문을 고치거나 추가하면 `extended_questions.checks.json`에 기준을 함께 적고, 위 스크립트를 다시 돌린다.
- `verified: false` 질문은 평가 실행기가 자동으로 뺀다(`--include-unverified`로 포함).

## 평가 실행 방법

```powershell
python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.answer:answer --run-id 1123_B_rrf60
python scripts/score_run.py runs/1123_B_rrf60
python scripts/compare_runs.py runs/<A> runs/<B> runs/<C>
```

- 결과는 `runs/<run_id>/`(Git 제외)에 쌓인다.
- 원문 없는 요약 보고서는 `reports/<run_id>.md`(커밋 가능)에 쌓인다.
- 사람 채점: `runs/<run_id>/grading_sheet.csv`의 `answer_score`·`evidence_score` 칸에 0~1을 적고 저장한 뒤, `score_run.py`를 다시 실행한다.
- 공식 질문(`public_dev`)과 내부 질문(`extended`)은 보고서에서 그룹별로 따로 집계된다.
- `brag.demo_pipeline:answer`는 실행기를 시험하는 **가짜 파이프라인**이다.
