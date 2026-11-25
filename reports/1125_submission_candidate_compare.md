# 제출 후보 비교 — `5dec442`(PR #26) vs `d7d794c`(main, PR #27 budget)

> **⚠ 탐색용 표시 (11/25 양성용 리뷰 반영):** 이 보고서의 표현 바꾼 118문항은 **시험용(heldout) 질문에서 만든 변형**이라 독립된 개발 세트가 아니다. 시험용은 설정을 확정한 뒤 한 번만 채점하는 규칙이므로, 이 보고서의 결과는 **탐색용**이며 제출 설정 선택의 근거로 쓰지 않는다. 이후 비교는 공개 DEV와 설정 조정에 쓸 수 있는 개발 질문으로 한다.
>
> **⚠ 2026-11-25 오전 정정 (추천 철회):** 이 보고서의 "standard 권장"은 **토큰 감점이 없던 기준**의 판단이다.
> RAG League 공지(11/25 Day-3부터 적용)로 최종 점수 = 기본 점수(답변 70% + 근거 30%) + 토큰 조정점수가 되었고,
> 다른 팀 대표 제출의 토큰 중앙값보다 많이 쓰면 −15 × log₂(사용량/중앙값)만큼 감점된다(하한 없음).
> standard는 문항당 약 8,300토큰, budget은 약 3,000토큰이라, 중앙값이 문항당 약 7,500토큰보다 낮으면 **budget이 더 높은 최종 점수**를 받는다(추정).
> 따라서 **제출 설정은 지금 main의 budget을 유지**한다. 아래 정확도 측정 결과(budget의 미지원 질문 거부)는 그대로 유효하며, budget을 고칠 근거로 쓴다.
> 또한 이 보고서의 실행은 PyMuPDF 2.1 청크(이 PC 한정, 표 하이픈·소수점 깨짐)로 했다. 깨끗한 청크(PyMuPDF 1.28.2, 테스트 266/266 통과)로 핵심 7문항을 다시 돌려도 budget 5/7 거부, standard 1/7 거부로 같은 방향이었다.

- 실행: 2026-11-25, 조영우 PC(Core Ultra 9 275HX, RTX 5060 Laptop, RAM 31GB), Claude(조영우 요청)
- 파이프라인: `brag.official_pipeline:answer`, 생성 `gpt-6-luna`(configs/official.yaml 그대로), 응답 캐시 없음
- 문항 120개: 공개 DEV 10 + 연습용 50 + 시험용 40(= "기존 100문항") + 고난도 20(`eval/high_difficulty_questions_1124.jsonl`)
- 두 커밋은 **같은 청크·같은 임베딩 색인**을 썼다. 순서대로 1회씩 실행(main → 5dec442).
- 실행 ID: `1125_cmp_main_d7d794c`, `1125_cmp_sub_5dec442`, 재현 확인 `1125_cmp_main_rerun2/3`, `1125_cmp_main_standard` (runs/, Git 제외)

## 주의: 이 PC의 청크는 팀 기준과 다르다

- 팀 기준 PyMuPDF 1.26.7은 이 PC의 Windows 애플리케이션 제어 정책이 DLL을 차단해 쓸 수 없었다(보안 설정은 바꾸지 않음). PyMuPDF 2.1로 만든 청크는 **4,212개**(팀 기준 4,068개).
- 이 데이터로 전체 테스트 266개 중 2개 실패: `test_lan_row_excludes_hl_l2464dw`, `test_print_speed_row_has_its_own_footnotes`(레이저 627쪽, PyMuPDF 버전 차이로 이미 알려진 문제).
- 따라서 **절대 점수는 팀 기준 환경과 다를 수 있다.** 두 커밋의 상대 비교는 같은 데이터라 공정하다.

## 결과 (실측)

| 지표 | `d7d794c` main (budget) | `5dec442` (PR #26) |
| --- | ---: | ---: |
| Answer Accuracy (120문항, 블라인드 채점) | **85.8%** (103.0) | **92.9%** (111.5) |
| ├ 공개 DEV 10 | 7.5 | 8.0 |
| ├ 연습용 50 | 44.0 | 48.5 |
| ├ 시험용 40 | 36.5 | 36.5 |
| └ 고난도 20 | 15.0 | 18.5 |
| 유형 model_diff(25) | **16.0** | **23.0** |
| 정답형인데 거부 | **10** | 3 |
| 근거 없음 문항에 답함 | 1 | 1 |
| 근거 쪽 일치(답한 정답형, 자동) | 93.9% (93/99) | 89.6% (95/106) |
| Hit@5 (자동) | 99.1% | 99.1% |
| P95 지연 | **2,410.8 ms** | 2,719.6 ms |
| 토큰 합계 / 문항 평균 | **348,819 / 2,907** | 979,495 / 8,162 |
| 오류·시간 초과·재시도 | 0 / 0 / 0 | 0 / 0 / 0 |

- 채점: 별도 Claude 에이전트가 두 답을 **어느 커밋인지 가린 채(X/Y 순서 무작위)** `expected_answer_points` 기준으로 1 / 0.5 / 0 채점. 사람 확인 전이다.
- 근거 쪽 일치는 정답 근거 목록이 좁아 실제보다 낮게 나올 수 있다(기존 기록 참고).

## 핵심 발견: budget은 "이 모델은 지원 안 함" 질문을 거부한다

- main(budget)이 아래 7문항을 "제공된 설명서에서 해당 정보를 확인할 수 없습니다"로 거부했고, 5dec442는 모두 "미지원"으로 맞게 답했다.
  - `ext-model_diff-001`(ADF), `ext-model_diff-004`(유선 LAN), `ext-mswap-001`(FTP로 스캔), `ext-model_diff-006`(NFC), `hd-false-001`, `hd-false-002`, `hd-false-004`(잘못된 전제)
- 7문항 모두 생성 전에 넘긴 근거 15개(`retrieval.jsonl`의 `final_context_ids`)가 두 커밋에서 순서까지 같았다. main은 생성 호출 1회에서 모델이 바로 거부했다(`ext-model_diff-004` 출력 50토큰). `final_ranking`은 답에 인용한 근거를 앞으로 올리는 설정(`evidence_first_ranking`) 때문에 두 실행의 순서가 다를 수 있다.
- **재현:** main으로 같은 7문항을 2번 더 돌려도 7/7 거부(`rerun2`, `rerun3`).
- **원인 확인:** main에서 `generation.context_profile`만 `standard`로 바꾸면 7문항 중 6문항이 답변으로 돌아온다(`1125_cmp_main_standard`).
- 비공개 평가 100문항 중 "유사 제품 구분"이 20문항이라 이 차이는 순위에 직접 영향을 준다.

## 판단 (당시 판단 — 11/25 철회)

> 아래 두 줄은 토큰 감점 공지 전의 판단이며 **현재 철회**했다. 현재 결론은 맨 위 정정 상자대로 main의 budget 유지다.

- ~~순위 기준(Answer → Evidence → P95)으로는 5dec442 방식(standard)이 낫다. Answer가 7.1%p 높다.~~ (당시 판단, 철회)
- ~~main 코드를 쓰더라도 `context_profile`을 `standard`로 두면 5dec442와 같은 생성 방식이 된다. 이 경우 토큰 절감은 없다.~~ (사실 설명이지만 standard 전환 권고 맥락이라 철회)
- budget을 살리려면 기능 미지원·잘못된 전제 질문에서 "제외 근거"가 근거 묶음과 프롬프트에 남도록 고친 뒤, **고칠 때 쓰지 않은 문항**으로 다시 검증해야 한다.
- 팀 기준 청크(PyMuPDF 1.26.7) 환경에서 같은 7문항을 한 번 더 확인하면 결론이 확실해진다(안중섭·양성용 PC).

## 기타 관찰

- `ho-spec-009`: 정답 요점의 수치(353.6 mm)가 다른 모델 수치(355.6 mm)와 헷갈렸을 가능성이 있어 원문 재확인이 필요하다(채점 에이전트 메모).
- 두 커밋 모두 틀린 문항: `DEV-03`·`ho-complex-002`·`hd-false-003` 거부, `DEV-05` 수치 오답, `ho-no_evidence-004` 근거 없음 문항에 답함.

## 코드 검토 의견 (Claude, 제안 — 검증 필요)

- 답을 코드에 직접 적은 곳은 찾지 못했다. `src/brag/manual_facts.py`는 질문 문장을 정규식으로 알아본 뒤 값을 실행 때 표 청크에서 읽는다. 120문항 중 이 경로(`answer_route: manual_fact`)는 3문항(DEV-01, DEV-02, ho-model_diff-001)이었다.
- 일부 규칙은 질문 문장 전체가 거의 같아야 작동한다(`fullmatch`, 예: `ADDRESS_BOOK_QUESTION`). 내부 문항 실패를 고치며 추가한 규칙이 많아, 같은 문항으로 잰 98~100%는 과대평가일 수 있다.
- `src/brag/official_pipeline.py`가 1,102줄이고 분기가 많아 리뷰가 어렵다. PR #22·#26·#27은 리뷰 없이 작성자가 병합했다.
- 근거 없음·범위 밖 거부 경로(`answer()` 974~987행, 1011~1018행)에서도 생성기를 빈 근거로 한 번 호출한다. 의도(사용량 기록 등)는 확인하지 않았다.
- `requirements.txt`가 `pymupdf==1.26.7`을 고정하지만 Windows 애플리케이션 제어가 막는 PC가 있다. `docs/team_agent_api_v2.md`는 Linux/Docker를 안내하지만 저장소에 Docker 파일은 없다.

## 재현 방법

환경: Windows 11, Python 3.12 `.venv`, `pip install -r requirements.txt` 후 PyMuPDF만 2.1(1.26.7 DLL 차단). `.env`에 `OPENAI_API_KEY`.

```powershell
python scripts/build_chunks.py            # 4,212개 (PyMuPDF 2.1)
python scripts/build_official_index.py    # text-embedding-3-small, 4212 x 1536
python -m unittest discover -s tests      # 266개 중 264 통과
```

- 문항 파일 `q120.jsonl` = `eval/dev_questions.jsonl` + `extended_questions.jsonl` + `heldout_questions.jsonl` + `high_difficulty_questions_1124.jsonl`을 이 순서로 이어 붙임(sha256 앞 16자리 `9dc483d58ddf016c`).
- `5dec442`는 별도 `git worktree`에서 실행했고, 위에서 만든 `data/processed/chunks.jsonl`과 `indexes/openai_text-embedding-3-small_*`를 복사해 썼다.
- 실행: `scripts/run_eval.py --questions q120.jsonl --pipeline brag.official_pipeline:answer --run-id <id>`, 그다음 `scripts/score_run.py runs/<id> --no-report`.
- 재현 확인: 7문항(`q7.jsonl`)을 main으로 2회 더, `context_profile: standard`로 바꾼 main 작업 트리에서 1회.
- 블라인드 채점: 문항마다 두 답을 X/Y 무작위 순서(`random.seed(20261125)`)로 섞은 `blind.md`를 별도 Claude 에이전트가 채점 → `blind_grades.csv`, 커밋 대응표 `blind_key.json`.

## 산출물 위치 (조영우 PC, Git 제외 — 원문·생성 답변 포함)

- `runs/1125_cmp_main_d7d794c/`, `runs/1125_cmp_sub_5dec442/`: answers·retrieval·run_meta·metrics·grading_sheet
- `runs/1125_cmp_main_rerun2/`, `runs/1125_cmp_main_rerun3/`, `runs/1125_cmp_main_standard/`
- `runs/1125_cmp_artifacts/`: `q120.jsonl`, `q7.jsonl`, `run_with_key.py`(.env에서 키만 읽어 run_eval 실행), `run_both.sh`, `pair_answers.py`, `paired.md`, `blind.md`, `blind_key.json`, `blind_grades.csv`, `grade_build.py`, `build_chunks.log`

## 검증 체크리스트 (검증자가 확인할 주장)

1. 두 커밋의 차이는 PR #27(`cb59d8f`) 하나이고 `configs/official.yaml`의 `context_profile: budget`으로 켜진다.
2. 7개 회귀 문항에서 두 실행의 `final_context_ids`(생성 전 근거 15개)가 순서까지 같다.
3. main(budget)이 7개 회귀 문항을 3회 모두 `no_evidence`로 답했다.
4. `context_profile: standard`로 바꾸면 7개 중 6개가 `answered`가 된다.
5. 블라인드 채점 합계: main 103.0 / 5dec442 111.5 (`blind_grades.csv` + `blind_key.json`으로 재계산 가능).
6. 토큰 합계·P95·Hit@5·근거 쪽 일치는 각 run의 `metrics.json`·`grading_sheet.csv`와 일치한다.
7. 채점 판단 중 이견이 있을 수 있는 문항: 점수가 갈린 14문항, `ho-spec-009`(정답 요점 수치 확인 필요).

## 추가 실험: 표현 바꾼 질문 118개로 세 설정 비교 (2026-11-25)

**목적:** 지금까지 점수는 모두 이미 본 문항으로 쟀다. 비공개 평가처럼 처음 보는 표현에서도 같은 결론인지 확인한다.

**방법**
- 근거: Penha, Câmara, Hauff (2022), *Evaluating the Robustness of Retrieval Pipelines with Query Variation Generators*, ECIR 2022, doi:10.1007/978-3-030-99736-6_27 (arXiv 2111.13057). 같은 뜻의 질문을 표현만 바꾸면 검색 성능이 평균 약 20% 떨어졌다고 보고했다. 뜻을 바꾸지 않는 4가지 변형(오타, 자연어↔키워드, 어순, 바꿔 말하기)을 썼다.
- 이 과제에 맞게 **모델명 표기 바꾸기**(`L2805`, `T930`, `hl-l2464dw` 등)를 더했다.
- 원본: 시험용 40 + 고난도 20. 문항당 2개(바꿔 말하기 1 + 나머지 종류 1)를 Claude가 작성했다(`scripts/make_variations_1125.py`, `eval/variation_questions_1125.jsonl`).
- 자동 검사: 모든 변형에서 모델 인식 결과가 원본과 같음.
- 별도 에이전트가 뜻 보존을 검사했다: 116 통과, 애매 2개는 고쳤다. 실패 2개는 원본 `ho-no_evidence-004`의 정답 오류(잉크젯 375쪽에 답 있음, 11/24 안중섭 기록과 같음)라서 해당 원본의 변형을 빼고 **118개**로 했다.
- 같은 청크·색인으로 main 코드(`d7d794c`)의 `context_profile`만 `budget`/`standard`/`adaptive`로 바꿔 1회씩 실행했다. 답은 설정을 가린 채(A/B/C 무작위) 별도 Claude 에이전트가 채점했다. 이 세트로 설정을 고치지 않았다.
- 실행 ID: `1125_var_budget`, `1125_var_standard`, `1125_var_adaptive`. 채점 파일: `runs/1125_cmp_artifacts/blind3.md`, `blind3_key.json`, `blind3_grades.csv`.

**결과 (실측, Answer는 AI 채점·사람 확인 전)**

| 지표 | budget | standard | adaptive |
| --- | ---: | ---: | ---: |
| Answer Accuracy (118) | 88.6% (104.5) | **94.1%** (111.0) | 91.5% (108.0) |
| └ model_diff (26) | 18.5 | **21.0** | 20.5 |
| 정답형인데 거부 | 6 | 2 | 2 |
| 근거 없음 문항에 답함 | 0 | 1 | 1 |
| Hit@5 | 96.4% | 97.3% | 97.3% |
| P95 | 3,429 ms | 3,534 ms | 4,910 ms |
| 토큰 합계 / 문항 평균 | **351,078 / 2,975** | 976,530 / 8,276 | 736,188 / 6,239 |
| 생성 호출 수 | 118 | 118 | 125 |
| 오류·시간 초과·재시도 | 0 | 0 | 0 |

- **표현을 바꿔도 점수가 떨어지지 않았다.** 같은 59개 원본 기준으로 원래 문항 점수 → 변형 2개 평균: budget(main) 87.3% → 88.6%, standard(5dec442 방식) 93.2% → 94.1%. 이번에 만든 변형 수준에서는 정규식 규칙 과적합으로 인한 하락이 보이지 않았다.
- **budget은 여기서도 잘못된 전제 질문을 거부했다.** `hd-false-001`·`002`·`003`의 변형 6개를 모두 "확인할 수 없습니다"로 답했다. standard·adaptive는 `hd-false-003`만 거부했다. 첫 비교에서 본 회귀가 처음 보는 표현에서도 그대로 나타났다.
- **adaptive**는 standard보다 토큰이 24.6% 적지만 Answer가 3점 낮고, 다시 묻는 호출 때문에 P95가 약 1.4초 길다.
- 같은 질문에서도 실행마다 답이 바뀌는 문항이 있다. 예: `ho-model_diff-007` 변형에서 PCL6 지원 여부가 설정마다 엇갈렸다. 그래서 2~3점 차이는 우연일 수 있다. budget과 standard의 차이(6.5점)는 첫 비교(8.5점, 120문항)와 같은 방향이다.

**판단 (당시 판단 — 11/25 철회)**
- ~~제출 설정은 standard를 권한다. 두 실험 모두 Answer가 가장 높고, 순위 기준에서 앞선다.~~ (당시 판단, 토큰 감점 공지로 철회. 이 변형 세트는 시험용 오염이라 설정 선택 근거로도 쓰지 않는다)
- ~~토큰을 줄이고 싶다면 adaptive가 다음 후보다.~~ (당시 판단, 철회)
- `ho-spec-009`(353.6 / 355.6 mm)와 `ho-no_evidence-004`의 원본 정답은 팀이 PDF로 다시 확인해야 한다.
- 이번 변형 세트는 한 사람(Claude)이 작성했다. 비공개 문항의 표현과 다를 수 있다.
