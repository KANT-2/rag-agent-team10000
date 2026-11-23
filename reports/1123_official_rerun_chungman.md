# 공식 경로 평가 재실행 — 장충만 (2026-11-23)

양성용 PR #15(`reports/1123_official_quality_baseline.md`, 청커 0.3)의 공식 파이프라인 평가를 **다른 팀원 PC에서, PR #13 병합 뒤의 최신 데이터(청커 0.4)로** 다시 실행했다. 발제문 협업 항목인 "다른 팀원이 같은 조건으로 재실행"의 증빙이다. 원문 질문·답변·청크·색인·키는 포함하지 않는다.

## 실행 조건

- 코드: `main` `0f0d0f7`(PR #13 병합 후) + 이 PR의 보고서 커밋만 추가. 두 실행 모두 **작업 트리 변경 없음**
- 데이터: PyMuPDF 1.26.7로 만든 청크 4,068개, 청커 `0.4`. 공식 임베딩은 `scripts/build_official_index.py`로 새로 만들었다(`text-embedding-3-small`, 4068×1536, 42초).
- 파이프라인: `brag.official_pipeline:answer`(생성 `gpt-6-luna`), 설정 해시 `82dbefdac119`
- 환경: Windows 11, RTX 5060 Laptop, Python 3.12.10
- 명령(PowerShell): 당시에는 `.env`의 `OPENAI_API_KEY`를 환경 변수로 넣은 뒤 실행했다(PR #16 이후에는 필요 없음)
  - `python scripts/build_official_index.py`
  - `python scripts/run_eval.py --questions eval/dev_questions.jsonl --pipeline brag.official_pipeline:answer`
  - `python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.official_pipeline:answer`

## 결과 비교

| 항목 | PR #15 (양성용, 청커 0.3) | 재실행 ① (장충만, 0.4) | 재실행 ② (장충만, 0.4, 깨끗한 커밋) |
| --- | ---: | ---: | ---: |
| DEV 10 Hit@5 | 8/8 | **8/8** (`1123_official_dev_c04_chungman`) | — |
| DEV 10 answered / no_evidence | 8 / 2 | 8 / 2 | — |
| DEV 10 P95 | 3,286.8 ms | 3,244.5 ms | — |
| extended 50 Hit@5 | 41/45 | 41/45 | **41/45** (`1123_official_extended_c04_chungman`) |
| extended 50 answered / no_evidence | 42 / 8 | 42 / 8 | 41 / 9 |
| extended 50 P95 | 3,497.7 ms | 3,663.1 ms | 4,472.4 ms |
| 오류 · 시간 초과 · 재시도 | 0 · 0 · 0 | 0 · 0 · 0 | 0 · 0 · 0 |

- 재실행 ①은 DEV 보고서 파일이 커밋 전이라 extended 실행이 "작업 트리 변경 있음"으로 기록됐다. 그 보고서만 커밋한 뒤 같은 코드로 ②를 다시 돌렸다. 커밋된 extended 보고서는 ②다.

## 해석

- **검색은 완전히 재현됐다.** Hit@5와 놓친 문항이 세 번 모두 같았다.
  - 놓친 문항: `ext-spec-001`, `ext-spec-005`, `ext-spec-007`, `ext-spec-009`
  - 청커 0.3 → 0.4(ADF 행 적용 모델 수정)는 이 지표에 영향이 없었다.
- **생성 결과는 실행마다 조금 다르다.**
  - ②에서 `ext-model_diff-005`(DCP-L2640DW FTP 스캔)가 거부로 바뀌었다.
  - 이 문항은 PR #15가 짚은 대로 정답 근거가 5위라서 `context_k: 4` 때문에 생성 모델에 전달되지 않는다. 바른 근거 없이 답하게 되므로 답이 흔들린다.
  - 같은 원인을 고치면(근거 전달 개수 조정 등) 함께 안정될 것으로 본다(제안, 미실험).
- **P95는 3.2~4.5초로 실행마다 다르다.** OpenAI 응답 시간 변동으로 보이며, 60초 제한과는 거리가 멀다.

## 재실행에서 발견한 점 (PR #15 리뷰에도 적음)

1. 공식 경로의 설정 해시(`82dbefdac119`)에 청크 버전이 들어가지 않는다. 그래서 청커 0.3과 0.4 실행의 해시가 같다.
2. `run_eval.py --pipeline brag.official_pipeline:answer`는 `.env`를 읽지 않아 `OpenAIError: Missing credentials`로 멈췄다(`build_official_index.py`는 정상). 키를 환경 변수로 넣고 실행해서 우회했다. → **PR #16에서 해결됨**(`main` `af22f06`). 이제는 환경 변수 없이 바로 실행된다.
3. Answer/Evidence Accuracy는 사람 채점 전이다(이 재실행에서도 채점하지 않음).
