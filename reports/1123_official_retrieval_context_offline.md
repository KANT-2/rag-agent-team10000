# 공식 경로 검색·근거 개선 — 오프라인 실측 (2026-11-23, 안중섭 요청 · Claude)

공식 API가 쓰는 `brag.official_pipeline`의 검색과 "생성 모델에 넘기는 근거"를 점검하고 고쳤다.
이 PC에는 OpenAI 키가 없어 **벡터 채널을 끈 BM25 쪽과 근거 구성만 실측**했다.
답변 정확도·근거 정확도·거부·P95는 **미실행**이다(키가 있는 PC에서 재야 한다 → 맨 아래).
이 문서에는 문항 ID·쪽 번호·지표만 적는다(원문·답변 문장 없음).

## 한눈에 보기 (정답형 89문항 = DEV 8 + extended 45 + heldout 36, 쪽 단위)

| | main `53a04c8` | 이 브랜치 |
| --- | ---: | ---: |
| Hit@1 | 59 | **75** |
| Hit@5 (공식 기준과 같은 청크 시작 쪽) | 73 | **88** |
| 생성 모델에 넘긴 근거에 정답 쪽이 있음 | 70 | **88** |
| 넘긴 근거에 정답 용어(`*.checks.json` terms)가 모두 있음 | 44 | **66** |
| 질문 끝을 공식 질문 말투(~입니까?)로 바꿨을 때 Hit@5 | 71 | **88** |
| 프롬프트 글자 수 평균(시스템+사용자, 토큰 아님) | 2,444 | 5,731 |

- 세트별 Hit@5: DEV 8→8/8, extended 40→44/45, heldout 25→36/36. 놓친 문항은 `ext-howto-009` 하나(정답 쪽 10위).
- 유형별 Hit@5: 사양 22→28/28, 모델 구분 14→20/20, 복합 15→18/18, 사용법 21→21/22, 다중 조건 1→1/1.
- 재현(1초 내외, 키 불필요): `python scripts/check_retrieval_offline.py` (말투 변환은 `--formal`)
- 측정 조건: 청커 0.4 청크 4,068개(`chunks.jsonl` SHA-256 앞 16자 `e67a610a5490b778`), Python 3.12, 전체 테스트 136개 통과.

### 이 오프라인 수치를 얼마나 믿을 수 있나
- 팀이 키로 잰 공식 하이브리드(main, `1123_official_dev_c04_chungman`·`1123_official_extended_c04_chungman`)와
  문항별 Hit@5 적중 여부가 **53문항 중 50문항 같았다**(다른 3문항: `ext-spec-005`, `ext-complex-002`, `ext-model_diff-006`).
  그래서 BM25 쪽 결과가 실제 하이브리드를 꽤 잘 예측한다. 그래도 벡터가 섞이면 순위가 바뀔 수 있다.
- heldout 36문항은 이번 점검 중 여러 번 들여다봤다. 완전한 보류 세트로 보지 않는다.
  문항별 보정·하드코딩은 하지 않았고, 모든 변경은 일반 규칙(쪽 단위, 표 구조, 한국어 문법, 모델명 형식)이다.
- 공개 DEV 10문항은 모두 "~입니까?" 꼴이다. 직접 만든 확장 질문은 "~나요?" 꼴이 많아서, 말투를 바꾼 점검을 따로 했다.

## 무엇을 바꿨나

| # | 문제(main) | 바꾼 것 | 설정 (`configs/official.yaml` `retrieval`) |
| --- | --- | --- | --- |
| 1 | 같은 쪽 표 행 청크 3~5개가 상위 5개를 차지해 두 번째 정답 쪽이 밀린다. Hit@5는 쪽 단위라 같은 쪽 중복은 점수에 도움이 안 된다. | 결합 뒤 쪽마다 첫 청크만 앞에 두고 나머지는 순서를 지킨 채 뒤로 미룬다(지우지 않음). | `max_chunks_per_page: 1` |
| 2 | 상위 5개 중 4개만 생성에 넘겨 5위 정답 근거가 빠진다(FTP 문항). 표 한 행만 넘겨 같은 쪽의 각주·범위 안내가 빠진다. | 상위 5개 쪽마다 근거 1개. 검색에 걸린 행(최대 3개)을 중심으로 같은 쪽의 행·안내문·각주를 800자까지 읽는 순서로 묶는다. 적용 모델이 다른 행에는 `[적용 모델: …]` 표시. 앞쪽에서 이어지는 표의 범위 안내도 함께 넣는다. 인용은 기존처럼 중심 청크의 쪽. | `context_k: 5`, `context_mode: page`, `context_page_chars: 800`, `context_hits_per_page: 3`, `context_carry_scope_notes: true` |
| 3 | 사양 행 제목 신호가 사양 용어 17개 중 하나가 있을 때만 켜져 "ADF 매수·주소록 개수·습도" 같은 사양 질문이 못 받는다. | 절차 질문(어떻게·방법·하려면·[메시지]·원인 등)이 아니면 2.0으로 켜고, 절차 질문은 끈다. 행 제목 색인은 표 행만. 레이저 `부록 > 비품` 표도 포함. | `spec_label_default_weight: 2.0`, `spec_label_procedure_weight: 0.0`, `spec_procedure_patterns`, `spec_rows_only: true`, `spec_section_markers: ["사양", "부록 비품"]` |
| 4 | "있나요/있습니까", "양면으로"의 '면으' 같은 질문 틀·조사 bigram이 엉뚱한 조각을 끌어온다. 말투만 바꿔도 순위가 흔들린다. | 질문 쪽에서만 질문 틀·조사·어미 bigram을 뺀다(색인은 그대로라 남은 bigram은 늘 같은 단어 색인의 일부). | `bm25_query_normalize: true` (`textproc.query_tokens`) |
| 5 | `DCP-T830DWXL`처럼 없는 기종이 대상 기종으로 바뀐다. 미등록 기종만 물어도 전체 매뉴얼을 검색해 다른 모델 값을 답할 수 있다(코드 점검 "중간 · 모델 인식"). | 접미사를 적었으면 정확히 대조(잘린 표기 `DCP-T830D`만 허용). 다른 시리즈(`MFC-J…`)·시리즈 문자 없는 표기는 unknown. 대상 기종 없이 미등록·범위 밖 기종만 있으면 검색 없이 거부. 모델명 제거 질의에서 `/`·`·` 구분 기호와 붙은 조사 정리. | 코드(`src/brag/models.py`, `official_pipeline.answer`) |
| 6 | 원문 질의와 모델명 뺀 질의의 임베딩을 따로 불러 OpenAI 왕복이 2번이다. | 한 번에 묶어 부른다(`VectorRetriever.search_many`). 결과는 같다. | 코드 |
| 7 | 설정 비교를 하려면 YAML을 고쳐야 한다. | 환경 변수 `BRAG_OFFICIAL_RETRIEVAL`(JSON)로 `retrieval` 값만 덮어쓴다. 값은 `run_meta`의 설정·해시와 `warmup()` 결과에 남는다. **운영 서버에서는 비워 둔다.** | 코드 |

- 생성 프롬프트(`OFFICIAL_SYSTEM_PROMPT`)에 6번 규칙을 추가했다: 줄 앞 `[적용 모델: …]` 표시가 근거 머리의 적용 모델보다 우선한다는 설명. 이 변경의 답변 영향은 **미측정**이다.

## 하나씩 끈 비교 (나머지는 모두 켠 상태, 정답형 89문항)

| 구성 | Hit@1 | Hit@5 | 근거에 정답 쪽 | 정답 용어 | 프롬프트 글자 | 말투변환 Hit@1 | 말투변환 Hit@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 이 브랜치 (전부 켬) | 75 | 88 | 88 | 66 | 5,731 | 73 | 88 |
| − 쪽 단위 근거 (청크 5개) | 75 | 88 | 88 | 46 | 2,858 | 73 | 88 |
| − 쪽 단위 근거 (청크 4개, 이전 값) | 75 | 88 | 85 | 43 | 2,512 | 73 | 88 |
| − 같은 쪽 중복 제한 | 75 | 85 | 85 | 62 | 4,044 | 73 | 85 |
| − 질문 쪽 토큰 정규화 | 76 | 88 | 88 | 67 | 5,752 | 70 | 86 |
| − 사양 신호 기본 켜기 | 62 | 82 | 82 | 62 | 5,600 | 62 | 82 |
| − 절차 질문 게이트 (항상 2.0) | 65 | 86 | 86 | 65 | 5,759 | 65 | 86 |
| − 레이저 부록 비품 표식 | 73 | 87 | 87 | 66 | 5,733 | 71 | 87 |
| − 사양 신호 행만 색인 | 75 | 87 | 87 | 64 | 5,790 | 73 | 87 |
| main과 같은 검색 설정 (아래 A/B 값) | 59 | 73 | 70 | 44 | 2,641 | 53 | 71 |

- 질문 쪽 정규화는 원래 질문에서는 거의 같지만(Hit@1 76 대 75), 공식 말투로 바꾸면 86 → 88을 지킨다. 공식 질문 말투를 기준으로 켰다.
  대신 정규화 때문에 `ext-model_diff-005`(1→5위)와 `ext-howto-009`(5위→10위)의 BM25 순위는 내려간다. 둘 다 팀 실측 하이브리드에서는 벡터가 올려 준 문항이다.
- ±1문항 차이는 RRF 동점 처리 때문에 흔들릴 수 있다. 채택 근거로 쓰지 않았다.

## 시험했지만 넣지 않은 것 (BM25 쪽 실측, 대체 벡터 2종 포함)

- 다른 모델 전용 조각 점수 ×0.8(사용 가능 여부 질문 제외): 88→89(`ext-howto-009`)였지만, 그 문항은 실측 하이브리드에서 이미 1위였다. "X의 ADF 매수는?"처럼 사양 말투로 묻는 미지원 질문의 부정 근거 순위를 내릴 위험이 있다.
- 사양 신호 가중치 3.0: BM25 쪽 변화 없음. 더 키우면 크게 나빠졌다.
- `rrf_k` 5~200, `per_retriever_k` 10~200, 원 질문 채널 가중치, 점수 정규화 결합(max/minmax/z), 모델 일치 가산, 상위 30 어휘 재정렬, 모델명 토큰 가중치, 숫자+단위 토큰 분리: 변화가 없거나 나빠졌다.
- 대체 벡터(LSA, 문자 3-gram)를 벡터 채널 대신 넣은 점검: main 66·68 → 이 브랜치 82·85. 대체 벡터는 실제 벡터보다 약해서 "벡터가 섞여도 무너지지 않는가"만 본 것이다.

## 위험과 키가 있는 PC에서 꼭 볼 것

1. **근거 없음 문항의 거부**: 사양 신호를 넓게 켜서 근거 없음 질문에도 사양 표 근거가 더 붙는다. 근거 없음 11문항에서 사양 절 근거가 main 설정 평균 1.18개(4개 중, 1개 이상인 문항 6개) → 이 브랜치 1.73개(5개 중, 8개)다. main 실측에서는 사양 근거가 있어도 근거 없음 거부율이 100%였지만, `no_evidence` 거부율과 부당 거부를 꼭 다시 확인한다.
2. **입력 토큰·지연**: 프롬프트 글자가 약 2.3배다. 참고로 PR #19 실측(FTP·ADF 6문항×3회)에서 근거 4→5개는 지연 평균 +157 ms, 토큰 +153이었고 답변 점수는 10/18→15/18이었다.
3. **벡터 포함 순위**: 위 3문항처럼 하이브리드에서 순위가 달라질 수 있다.

### 재는 방법 (PowerShell, 키가 있는 PC)

```powershell
python scripts/build_official_index.py
python scripts/run_eval.py --questions eval/dev_questions.jsonl --pipeline brag.official_pipeline:answer --run-id 1124_official_dev_branch
python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.official_pipeline:answer --run-id 1124_official_ext_branch
# 같은 코드에서 main과 같은 검색 설정으로 비교(A/B)
$env:BRAG_OFFICIAL_RETRIEVAL='{"context_mode":"chunk","context_k":4,"max_chunks_per_page":0,"spec_label_default_weight":0.0,"bm25_query_normalize":false,"spec_section_markers":["사양"],"spec_rows_only":false}'
python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.official_pipeline:answer --run-id 1124_official_ext_mainlike
Remove-Item Env:BRAG_OFFICIAL_RETRIEVAL
python scripts/score_run.py runs/1124_official_ext_branch
python scripts/score_run.py runs/1124_official_ext_mainlike
python scripts/compare_runs.py runs/1124_official_ext_mainlike runs/1124_official_ext_branch
```

- DEV 10도 같은 방법으로 `--questions eval/dev_questions.jsonl`과 다른 `--run-id`로 돌린다.
- 답변 점수는 `score_run.py`가 만드는 채점표로 사람이 확인한다(자동 점수만으로 결론 내지 않는다).

- 위 A/B 값은 오프라인에서 main과 같은 Hit@1·Hit@5·놓친 문항을 재현했다(모델명 인식 변경과 프롬프트 6번 규칙은 그대로 남는다).
- 기능 하나만 끄려면 위 표의 값 하나만 넣는다. 예: `{"bm25_query_normalize":false}`.

### 별도 제안 (이 PR과 별개)

생성 호출 45초 제한(55초 안에 재시도 불가), 질문 임베딩 실패 시 질문 전체 500, 인용·거부 정리, 공식 프롬프트 보완은 브랜치 `proposal/1123-robustness-citation`에 따로 두었다. 가짜 API·모의 실측과 주의점은 그 브랜치의 `reports/1123_robustness_citation_proposal.md`에 있다.

## Codex 재검증 (2026-11-23, 안중섭 PC)

`1c0cf8f`를 별도 작업 트리에서 Python 3.12로 실행했다. 테스트 138개가 모두 통과했다. 청커 0.4의 청크는 4,068개다. 이 PC의 청크 파일은 CRLF 줄바꿈을 사용해 원본 SHA-256의 앞 16자가 `a5ad7e7b3b93b5a1`이다. 줄바꿈을 LF로 맞추면 인수인계에 기록된 `e67a610a5490b778`과 일치한다.

| 벡터를 끈 비교 (정답형 89문항) | Hit@1 | Hit@5 | 생성에 전달된 정답 쪽 | 평균 프롬프트 글자 수 |
| --- | ---: | ---: | ---: | ---: |
| 같은 코드에서 이전 검색 설정 사용 | 59 | 73 | 70 | 2,641 |
| PR #20 기본 설정 | 75 | 88 | 88 | 5,731 |
| PR #20 기본 설정과 질문 말투 변환 | 73 | 88 | 88 | 5,723 |

기본 설정에서 DEV 8/8, extended 44/45, heldout 36/36을 재현했다. 놓친 문항은 `ext-howto-009`였다. 이 환경에 `OPENAI_API_KEY`가 없어 공식 하이브리드 A/B 평가와 답변·근거 채점은 미실행이다. 정답형 부당 거부, 근거 없음 문항의 거부율, 실제 입력 토큰, P95는 키가 설정된 팀 평가 환경에서 위 명령으로 확인한다.
