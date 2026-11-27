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
| `reason30_1126_questions.jsonl` | **11/26 처음 보는 추론형 30문항** (`origin: reason_1126`). 공식 문서 4종 대상, 답하려면 두 쪽 이상을 이어 읽어야 하는 문항(모델 묶음 확인 → 그 모델용 절차·표 행, 가이드 단계 → 설명서 절 등). 정답 쪽이 설명서만 15, 가이드·설명서 8, 가이드만 2, 근거 없음 5. 같은 사실이 여러 쪽에 있으면 그 쪽들을 모두 정답 쪽으로 적었다. 작성 에이전트 초안을 독립 검증 에이전트가 PDF 텍스트·쪽 렌더로 반박 시도하고 기존 공개 문항과 겹치는지 대조해 고치거나 뺐다(초안 38개 → 30개). 문항마다 `reasoning`(풀이 순서)을 남겼다. checks 파일 없음 | O |
| `reason30b_1126_questions.jsonl` | **11/26 처음 보는 추론형 30문항 B** (`origin: reason_1126b`, `R26B-01`~`30`). reason30 과 같은 방식으로 따로 만들었다: 작성 에이전트가 공식 문서 4종(PDF)만 보고 초안 38개를 쓰고(시스템 코드·답·로그는 보지 않음), 독립 검증 에이전트가 PDF 텍스트·쪽 렌더로 요점마다 반박을 시도하고 기존 공개 문항(fresh30·개발용·함정·reason30)과 같은 사실을 묻는지 대조해 고치거나 뺐다(38개 → 30개). 정답 쪽이 설명서만 15, 가이드·설명서 7, 가이드만 3, 근거 없음 5. 문항마다 `reasoning`, `verify_note`, 근거 없음 문항은 `search_terms` 를 남겼다. checks 파일 없음 | O |
| `max15_1126_questions.jsonl` | **11/26 처음 보는 어려운 15문항** (`origin: max_1126`, `M26-01`~`M26-27` 가운데 15개). 11/27 단계(MAXIMUM)를 겨냥해 reason30b 와 같은 방식으로 만들었다: 작성 에이전트가 공식 문서 4종(PDF)만 보고 여러 쪽의 사실을 묶어야 풀리는 초안 38개(전제가 틀린 질문, 대상 모델 제외 함정, 조건·각주에 따라 바뀌는 값 포함)를 쓰고(시스템 코드·답·로그는 보지 않음), 독립 검증 에이전트가 PDF 텍스트·쪽 렌더로 요점마다 반박을 시도하고 기존 공개 문항과 같은 사실을 묻는지 대조해 30개로 줄였다. 그 가운데 대상 10개 모델 밖의 모델을 묻는 15개(과제 범위 밖, `configs/sources.yaml`)는 빼고 대상 모델만 묻는 15개를 남겼다. 정답 쪽이 설명서만 8, 가이드·설명서 5, 가이드만 1, 근거 없음 1. 문항마다 `trap`(none·false_premise·model_exclusion·conditional), `reasoning`, `verify_note` 를 남겼다. checks 파일 없음 | O |
| `brochure_1126_questions.jsonl` | **11/26 브로슈어 20문항** (`origin: brochure_1126`). Day-5에 추가될 제품 브로슈어 2종(`BRO-INKJET-T830`, `BRO-LASER-L2805`, 공지 BROTHER10-PUBLIC-v3) 대상. 사양 11, 모델 비교 6, 복합 2, 근거 없음 1. 사양표의 합쳐진 칸(여러 모델 열에 걸친 값), 같은 행의 대상 아닌 모델 값(DCP-T236/T436W/T536DW, HL-L2400D) 함정, 측정 조건·각주(ESAT, 에코 모드, ISO 기준), 설명서+브로슈어 함께 쓰기(B26-10 광택지 20매는 브로슈어에만)를 본다. 정답은 칸 좌표로 뽑은 값을 쪽 그림과 대조(Claude). 브로슈어 내부 문서 ID `inkjet_bro_ko`/`laser_bro_ko`는 제안값이라 조각 만들기 쪽 ID가 정해지면 맞춰 바꾼다. `verify_questions.py`는 아직 브로슈어를 몰라 미실행 | O |
| `heldout_mixed30_1126_questions.jsonl` | **Day-5 시험용 30문항** (`origin: heldout_mixed_1126`, H26-01~30). 공식 PDF 6종 기준. 브로슈어 범위 밖 대상 모델 짝 문항 10개, 두 문서 이상 12개, 연습용 B26 문항 표현만 바꾼 8개. **후보를 고정한 뒤 최종 판단에 한 번만 쓴다. 코드 수정·수동 보정·설정 조정에 사용하지 않는다.** 표의 병합 칸·각주와 모델별 범위를 PDF 텍스트 및 페이지 그림으로 대조하고 별도로 반박 검토했다. 표현 변형 8개는 원문항과 같은 사실을 묻기 때문에 신규 22개와 나눠 해석한다. **사용 이력(2026-11-27 확인): H26-01~10은 11/26~27 실험(처음 보는 55·116문항 묶음)에 쓰여 독립 집계에서 뺀다. 독립 확인은 H26-11~22(12개)만, H26-23~30은 변형으로 따로 본다.** | O |
| `noev_hard_a_1127_questions.jsonl` | **11/27 어려운 '근거 없음' 개발용 25문항** (`origin: noev_1127`, `NE27-..` 16문항 + `NT27-..` 9문항). 공식 PDF 6종 기준. 근거 없음 16문항은 문서에 비슷한 값이나 다른 조건의 값이 있어 답하고 싶어지는 질문이고, 9문항은 그 짝인 답할 수 있는 질문이다. 독립 검증 에이전트가 문서만 보고 확인했다(`verify_note`). 실제 API(11/27, `main` `f73e87e` 와 같은 답): `NE27-07` 에 두 번 다 답했고(오답) `NT27-15` 를 두 번 다 거부했다. 숨겨 둔 짝 묶음 B(25문항)는 커밋하지 않는다 | O |
| `message_row_check_1127_questions.jsonl` | **11/27 화면 메시지 질문 40문항** (`origin: msg_1127`, `MS27-..`). 스위치 `retrieval.context_message_row_slot` 확인용이고 `group` 으로 나눈다: `g1` 답해야 하는 메시지 질문 18(끄면 그 메시지 행이 요청에서 빠지는 것을 골랐다), `g2` 함정 8(문구는 질문 모델의 것이지만 묻는 내용이 문서에 없어 근거 없음이 정답), `g3` 메시지가 곁 조건인 질문 8(fresh30·함정 점검·reason30 문항 앞에 한 문장을 붙임, 두 모델 질문 3), `g4` 요청이 그대로여야 하는 문항 6. 문서만 보는 검증과 요청을 다시 만들어 보는 검증을 따로 거쳤다(오프라인). **스위치가 듣는 질문을 골라 만든 묶음이라 대표 표본이 아니다. 설정을 고르는 점수로 쓰지 않는다** | O |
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
