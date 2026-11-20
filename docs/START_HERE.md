# 여기부터 읽으세요 (2026-11-20 오후 기준)

조영우는 **11/21(토)~11/24(화)** 자리를 비우고, 11/25(수)에 돌아옵니다.
지금까지 만든 것은 모두 `main`에 들어 있습니다(PR #1~#4).
남은 일은 아래 "사람별 할 일"을 **각자 Claude에게 맡기면서** 진행하면 됩니다.
요청문은 그대로 복사해서 붙여 넣으면 됩니다.

## 1. 지금 되는 것

| 단계 | 상태 | 어디에 |
| --- | --- | --- |
| PDF 수집·해시 확인 | ✅ | `scripts/fetch_sources.py` |
| PDF → 조각(4,066개) + 적용 모델 | ✅ v0.2 | `src/brag/ingest.py`, `scripts/build_chunks.py` |
| 검색 BM25 / A Vector / B Hybrid / C 재정렬 | ✅ 기본값 C + 쿼리 리라이트 | `src/brag/retrieval.py`, `src/brag/answer.py`, `configs/retrieval.yaml` |
| 답변 생성 | 🟨 코드 완료. **Claude는 꺼져 있음**(외부 전송 정책 확인 전) | `src/brag/generate.py`, `configs/generation.yaml` |
| 화면 | ✅ 질문 → 근거 페이지 표시 | `app/streamlit_app.py` |
| 평가 실행·채점 | ✅ 60초 제한, 1회 재시도, 발제문 지표 | `scripts/run_eval.py`, `scripts/score_run.py` |
| 내부 질문 | ✅ 연습용 50, 시험용 40 | `eval/` |

현재 성적(Hit@5, 정답 근거가 상위 5개에 드는 비율)
- 연습용 93.3%, **시험용 75.0%**
- 시험용 점수가 실력에 가깝습니다. 자세한 내용은 README "검색해 보기" 절을 보세요.

필수 요구사항 진행 상황은 [requirements_checklist.md](requirements_checklist.md)에 있습니다.

## 2. 모두 먼저 할 것 (30분~1시간, 모델 다운로드 포함)

```powershell
git clone https://github.com/KANT-2/rag-agent-team10000.git
cd rag-agent-team10000
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r requirements-ml.txt
python scripts/fetch_sources.py
python scripts/fetch_sources.py --verify
python scripts/build_chunks.py
python scripts/build_index.py
python -m unittest discover -s tests -v
```

- 이미 clone했다면 `git pull`만 하면 됩니다.
- NVIDIA GPU가 없으면 PyTorch 줄의 `cu128`을 `cpu`로 바꿉니다. 느리지만 동작합니다.
- 모델을 설치하기 전에 잠깐 확인만 하려면 `$env:BRAG_RETRIEVER="bm25"`로 실행합니다.
- **끝나면 [AI_WORKLOG.md](../AI_WORKLOG.md)에 "재실행 결과"를 남겨 주세요.** `--verify` [일치] 여부, 테스트 통과 수, PC 사양을 적습니다. 발제문 협업 점수의 "팀원 재실행" 증빙이 됩니다.

## 3. 작업 규칙 (협업 점수와 직결)

- 각자 작업은 **브랜치 → PR**로 올리고, **다른 팀원의 PR 하나 이상을 리뷰**합니다.
  - PR #1~#4는 리뷰 없이 병합돼서 팀원별 기여 증빙이 아직 없습니다.
- Claude에게 일을 맡겨도 **실행 결과를 직접 확인**하고, AI_WORKLOG에 사람 이름으로 기록합니다.
- 설정은 **연습용 50문항으로만** 고릅니다. 시험용 40문항은 최종 확인 때만 씁니다(과적합 방지).
- PDF·조각·색인·`.env`·API 키는 절대 커밋하지 않습니다.

## 4. 사람별 할 일과 Claude 요청문

### 안중섭 — 데이터

할 일
1. 조각 원문 대조 표본 20개를 만듭니다. 이것이 발제문 데이터 점수의 핵심 증빙입니다.
2. 적용 모델 규칙을 보강합니다.
3. 개선 전후 연습용 Hit@5를 비교합니다.

> 너는 Brother RAG 팀 프로젝트의 데이터 담당(안중섭)을 돕는다. 먼저 AGENTS.md, AI_WORKLOG.md(맨 위 스냅샷과 최근 기록), README.md, docs/START_HERE.md, docs/data_contract.md를 읽어 줘.
> 그다음 `feat/data-<내용>` 브랜치를 만들고 아래를 해 줘.
> (1) data/processed/chunks.jsonl에서 일반 문단, 절차, 표 행, 각주, 관련 모델 두 줄, 모델 그룹 표를 골고루 20개 뽑는다. PyMuPDF로 PDF 해당 쪽 원문과 나란히 비교해 페이지·적용 모델·표 값·각주가 맞는지 표로 정리한다(docs/ingest_sample_check.md). 원문 문장은 길게 옮기지 말고 맞음/틀림과 이유만 적는다.
> (2) 원문의 "이 기능은 MFC-T930DW/MFC-T935DW에서 사용할 수 있습니다" 같은 문장을 그 소절의 적용 모델로 인식하게 src/brag/ingest.py를 개선한다.
> (3) 변경 전후로 `python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.answer:answer`와 score_run.py를 실행해 Hit@5를 비교한다. 시험용(heldout) 질문으로는 조정하지 마.
> 테스트를 추가하고 전체 테스트를 통과시킨 뒤 PR을 만든다. 실측 결과와 제안을 구분해서 AI_WORKLOG.md에 기록해 줘. 나는 초보자니까 쉽게 설명해 줘.

### 양성용 — 검색

할 일
1. 재정렬 단계를 개선합니다. 시험용에서 B(77.8%)보다 나아지지 않았습니다.
2. 정답 인정 규칙(풀링 판정)을 정해 채점을 정확하게 만듭니다.

> 너는 Brother RAG 팀 프로젝트의 검색 담당(양성용)을 돕는다. 먼저 AGENTS.md, AI_WORKLOG.md(특히 "검색 모델 이게 최선이야?" 기록), README.md "검색해 보기", docs/START_HERE.md, configs/retrieval.yaml, src/brag/answer.py의 retrieve()를 읽어 줘.
> 그다음 `feat/search-<내용>` 브랜치를 만들고 아래를 해 줘.
> (1) 정답 근거 "풀링 판정 규칙" 초안을 docs/judging_rule.md에 쓴다. 예: 같은 모델의 같은 사실을 담은 절이면 정답 쪽으로 인정. 규칙을 먼저 커밋한 뒤, 모든 구성(BM25/A/B/C)의 상위 5 결과에 같은 규칙을 적용해 eval/*.jsonl의 gold_evidence를 보강한다. 바꾼 문항과 이유를 표로 남긴다.
> (2) 연습용 50문항으로만 재정렬 후보 수(BRAG_RERANK_TOP_N 20/30/50)와 결합 방식을 비교한다. Hit@5와 P95 지연을 함께 표로 만든다.
> (3) 고른 설정을 커밋으로 고정한 다음에만 시험용 40문항을 한 번 채점한다. 시험용은 11/20에 이미 한 번 채점했으므로 이번 결과는 "참고용(두 번째 채점)"이라고 표시한다.
> 새 모델을 내려받아야 하면 이름·크기·출처를 먼저 알려 주고 내 허락을 받아. 테스트를 통과시키고 PR을 만든 뒤, 실측과 제안을 구분해서 AI_WORKLOG.md에 기록해 줘. 나는 초보자니까 쉽게 설명해 줘.

### 장충만 — 생성·화면

할 일
1. 수업의 외부 API 전송 허용 여부와 예산을 **강사님께 확인**합니다.
2. 허용되면 Claude를 켜고 생성 모델 2개를 비교합니다(발제문 필수).
3. 화면을 다듬습니다.

> 너는 Brother RAG 팀 프로젝트의 생성·화면 담당(장충만)을 돕는다. 먼저 AGENTS.md, AI_WORKLOG.md, README.md "답변 생성", docs/START_HERE.md, src/brag/generate.py, configs/generation.yaml, app/streamlit_app.py를 읽어 줘.
> 수업에서 외부 API로 매뉴얼 내용을 보내는 것이 [허용됨/허용 안 됨]이고, 예산은 [금액]이다.
> 허용되면: `feat/gen-<내용>` 브랜치에서 configs/generation.yaml의 allow_external_api를 true로 바꾼다. API 키는 .env로만 읽고 절대 커밋하지 마.
> (1) 연습용 50문항으로 검색 실행을 하나 저장한다.
> (2) BRAG_REPLAY_RUN으로 같은 근거를 쓰면서 BRAG_GEN_MODEL만 claude-opus-5-5와 claude-haiku-5-5로 바꿔 실행한다.
> (3) score_run.py의 채점표(grading_sheet.csv)로 Answer/Evidence Accuracy를 채점하고, 정확도·P95 지연·토큰·비용 비교표를 만든다.
> 비용이 예산을 넘을 것 같으면 실행 전에 예상 비용을 알려 주고 허락을 받아.
> 허용 안 되면: 로컬에서 돌릴 수 있는 생성 모델 후보 2개를 이름·크기와 함께 제안하고, 내려받기 전에 허락을 받아.
> 화면에서는 근거마다 "적용 모델"을 보여 주고, 생성 모델 이름·토큰·비용이 보이게 다듬는다.
> 테스트를 통과시키고 PR을 만든 뒤, AI_WORKLOG.md에 기록해 줘. 나는 초보자니까 쉽게 설명해 줘.

### 누구든 (먼저 하는 사람)

- **공개 개발 질문 10개**를 받으면 `eval/dev_questions.jsonl`에 넣습니다(`origin: "public_dev"`, 형식은 data_contract.md 5절). 그다음 `scripts/verify_questions.py` 방식으로 정답 쪽을 확인합니다.
- 비공개 평가 일정과 제출 형식(운영 공지)을 확인하고 AI_WORKLOG 맨 위에 적습니다.

## 5. 막히면

- 모델 미설치 오류가 나면 README "검색 모델 설치"를 따르거나 `$env:BRAG_RETRIEVER="bm25"`로 실행합니다.
- 결정이 필요한데 조영우가 없으면 [plan_and_roles.md](plan_and_roles.md) 3절의 부재 중 결정 규칙을 따릅니다.
- 시도한 것과 막힌 지점을 AI_WORKLOG에 적어 두면, 조영우가 11/25에 이어받습니다.
