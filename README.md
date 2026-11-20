# Brother RAG Agent — 만팀

Brother 프린터·복합기 10개 모델에 대한 질문에 한국어 공식 매뉴얼에서 근거를 찾아 답하고, 출처(문서·페이지)를 보여주는 팀 프로젝트입니다.

> **현재 상태 — 자료 수집·설계 단계 (2026-11-20)**
> - 준비된 것: 공식 PDF 수집 스크립트, 출처 기록(URL·해시·쪽수), 작업 문서
> - 아직 없는 것: 파싱·검색·답변 기능과 화면
> - 최신 진행 상황은 [AI_WORKLOG.md](AI_WORKLOG.md)에서 확인하세요.

- 팀원: 안중섭, 조영우, 양성용, 장충만
- 최종 제출: 2026년 11월 27일
- 팀 저장소: https://github.com/KANT-2/rag-agent-team10000
- 팀원별 할 일: [작업지시서](docs/TEAM_TASK_GUIDE.md). 역할은 팀 합의 전 제안입니다.

## 어떤 프로그램을 만드나요? (계획)

아래는 **완성 목표**입니다. 아직 구현되지 않았습니다.

1. 사용자가 제품 모델과 질문을 입력합니다.
2. 프로그램이 공식 매뉴얼에서 그 모델에 적용되는 내용을 찾습니다.
3. AI가 찾은 근거만 바탕으로 답하고, 문서와 페이지를 표시합니다.
4. 처리 결과를 구분해 보여줍니다: 정상 답변 / 근거 부족 / 검색 오류 / 생성 오류 / 시간 초과(60초).

검색 방식 세 가지(Vector, BM25 기반 Hybrid, Hybrid + 재정렬)를 비교합니다. 같은 근거로 생성 모델 두 개 이상을 비교하고, 정확도·응답 시간·토큰·비용을 기록합니다.

## 대상 자료

| 매뉴얼 | 과제 대상 모델 |
| --- | --- |
| 잉크젯, 466쪽 | DCP-T530DW, DCP-T730DW, DCP-T830DW, DCP-T835DW, MFC-T930DW |
| 흑백 레이저, 633쪽 | HL-L2464DW, DCP-L2605DW, DCP-L2640DW, MFC-L2805DW, MFC-L2885DW |

- 공식 주소: [configs/sources.yaml](configs/sources.yaml)
- 팀 기준 해시·크기·쪽수·수집 시각: [data/manifest/sources_manifest.json](data/manifest/sources_manifest.json)
- PDF 표지에는 과제 범위 밖 모델도 적혀 있습니다. 이 모델들은 색인·답변 대상에서 제외합니다.
- **PDF 원문과 추출·색인 결과는 GitHub에 올리지 않습니다.** 각자 PC에서 아래 명령으로 준비합니다.

## 처음 시작하기 — Windows PowerShell

Git과 Python 3.12가 설치돼 있고 팀 저장소에 접근할 수 있어야 합니다. PowerShell에서 프로젝트를 둘 위치로 이동한 뒤 실행하세요.

```powershell
git clone https://github.com/KANT-2/rag-agent-team10000.git
cd rag-agent-team10000
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/fetch_sources.py --check-only
python scripts/fetch_sources.py
python scripts/fetch_sources.py --verify
```

이미 저장소를 받은 팀원은 `git clone` 대신 프로젝트 폴더에서 `git pull`을 실행해 최신 파일을 받으세요.

> `Activate.ps1` 실행이 막히면 PowerShell에서 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 한 번 실행한 뒤 다시 시도하세요.

### 각 명령이 하는 일

| 명령 | 하는 일 | 파일 변경 |
| --- | --- | --- |
| `--check-only` | 공식 서버에 파일 크기·수정일만 물어봅니다. 팀 기록과 다르면 "주의"를 표시합니다 | 없음 |
| (옵션 없음) | `data/raw/`에 없는 PDF만 내려받고, 팀 기록과 비교합니다 | PDF 저장 |
| `--verify` | 인터넷 없이 내 PDF를 팀 기록과 비교합니다 | 없음 |
| `--force` | 이미 있는 PDF도 다시 받은 뒤 비교합니다 | PDF 덮어씀 |
| `--update-manifest` | 내 파일 값으로 팀 기록을 덮어씁니다. **데이터 담당이 공식 파일 변경을 확인했을 때만** 사용합니다 | manifest 수정 |

### 내 PDF가 팀과 같은 파일인지 확인하기

`--verify`는 내 PDF의 SHA-256·크기·쪽수를 계산해 **GitHub에 커밋된 팀 기록(manifest)과 비교만** 합니다. 팀 기록은 수정하지 않습니다.

- 정상이면 문서마다 `결과: [일치]`가 나오고 마지막 줄에 `최종: 문제 없음`이 나옵니다.
- 다르면 `결과: [불일치]`와 함께 팀 기록 값과 내 파일 값이 나란히 표시됩니다. 종료 코드는 1입니다.
  1. `python scripts/fetch_sources.py --force`로 다시 받습니다.
  2. 그래도 다르면 공식 PDF가 바뀌었을 수 있습니다. `AI_WORKLOG.md`에 기록하고 데이터 담당에게 알립니다.

스크립트 없이 직접 확인하고 싶으면 PowerShell에서 아래를 실행하세요. Windows 기본 기능(`Get-FileHash`)으로 계산한 값을 팀 기록과 비교합니다.

```powershell
$m = Get-Content data\manifest\sources_manifest.json -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($id in 'inkjet_ko', 'laser_ko') { $h = (Get-FileHash "data\raw\$id.pdf").Hash; "$id : " + $(if ($h -eq $m.documents.$id.sha256) { '일치' } else { '불일치' }) }
```

2026-11-20 수집한 팀 기준값은 다음과 같습니다. 기준은 항상 manifest 파일입니다.

| 문서 | SHA-256 | 크기 | 쪽수 |
| --- | --- | --- | --- |
| inkjet_ko | `8887de50224f50958ce4652873feb1761904176854e3f70517e6710a9d401287` | 8,739,442 B | 466 |
| laser_ko | `b53fe97856ebb4cf5c7c1a1f0c21893452bd70337363a4e16e4f5b64e0992280` | 6,680,155 B | 633 |

`git status`에 `data/manifest/sources_manifest.json`이 바뀌었다고 나오면, 실수로 `--update-manifest`를 실행한 것일 수 있습니다. 커밋하지 말고 아래 명령으로 되돌리세요.

```powershell
git restore data/manifest/sources_manifest.json
```

PDF를 받았다고 질문·답변 프로그램이 완성된 것은 아닙니다. 파싱·검색·답변 화면이 구현되면 실행 방법을 이 README에 추가합니다.

## PDF를 조각으로 나누기 (조각 v0.1)

```powershell
python scripts/build_chunks.py
```

- 결과는 `data/processed/chunks.jsonl`입니다. 원문이 들어 있어 Git에는 올라가지 않습니다.
- 실행 전에 PDF 해시가 팀 기록과 같은지 먼저 확인합니다.
- 2026-11-20 기준 결과: 잉크젯 1,411개, 레이저 2,565개, 약 20초
- 조각마다 적용 모델(`applicable_models`)과 그 판단 근거(`models_source`)가 붙습니다. 규칙은 [docs/data_contract.md](docs/data_contract.md) 2절에 있습니다.

## 검색해 보기 (BM25 기본형, 생성 모델은 아직 없음)

조각을 만든 뒤(`python scripts/build_chunks.py`) 아래 화면에서 질문하면 실제 매뉴얼의 근거 페이지가 나옵니다.

```powershell
streamlit run app/streamlit_app.py
```

- 답변 문장은 아직 없습니다. 생성 모델을 연결하면 만들어집니다.
- 검색 설정: [`configs/retrieval.yaml`](configs/retrieval.yaml)
  - 질문 모델의 PDF만 검색
  - 모델 가산점은 기본으로 끔(실측에서 손해)
- 2026-11-20 기준값: 내부 검증 질문 50개([eval/extended_questions.md](eval/extended_questions.md), Claude가 원문 대조로 검증)
  - Hit@5 84.4% (38/45)
  - P95 지연 약 3 ms
  - 다른 매뉴얼 인용 0건
  - 놓친 7개 중 6개는 사양표 행이다. Hybrid·재정렬로 개선할 목표다.

## 평가 실행하기 (평가 도구는 준비됨)

검색·생성 파이프라인이 생기면 아래 순서로 평가합니다. 지금은 실행기를 시험하는 **가짜(데모) 파이프라인**으로만 돌아갑니다.

```powershell
python scripts/run_eval.py --questions eval/questions.example.jsonl --pipeline brag.demo_pipeline:answer
python scripts/score_run.py runs/<run_id>
python scripts/compare_runs.py runs/<A> runs/<B> runs/<C>
```

- 실행 조건은 [`configs/eval.yaml`](configs/eval.yaml)을 따릅니다.
  - 문항당 60초
  - 네트워크·5xx 오류만 1회 재시도
  - Hit@5
  - 생성 모델 단가는 모델이 정해지면 채웁니다.
- 파이프라인을 연결하려면 [`src/brag/tracing.py`](src/brag/tracing.py) 맨 위 설명대로 `answer(question, trace)` 함수를 만듭니다.
- 사람 채점과 내부 질문 검증 방법은 [eval/README.md](eval/README.md)에 있습니다.
- 평가 도구 테스트: `python -m unittest discover -s tests -v`

## 폴더 구조

| 경로 | 여기에 두는 것 |
| --- | --- |
| [`src/brag/`](src/brag/README.md) | 파이프라인 코드. 파일별 담당과 상태는 링크 참고. 모델명 인식·평가 도구는 구현됨, 파싱·검색·생성은 뼈대만 있고 **계획**입니다. |
| [`app/`](app/streamlit_app.py) | Streamlit 화면 (`streamlit run app/streamlit_app.py`). 질문·인식 모델·답변·근거·처리 상태·지연·토큰 표시. 지금은 데모 파이프라인으로만 답이 나옵니다. |
| [`scripts/`](scripts/) | 실행 명령. `fetch_sources.py`(PDF 수집·검증), `run_eval.py`·`score_run.py`·`compare_runs.py`(평가). |
| [`configs/`](configs/) | 공식 PDF 주소·대상 모델·범위 밖 모델(`sources.yaml`), 평가 조건(`eval.yaml`). |
| [`data/manifest/`](data/manifest/) | 팀 기준 문서 URL·해시·쪽수. |
| [`eval/`](eval/README.md) | 평가 질문 형식과 예시, 내부 검증 질문 후보(사람 검증 전). |
| [`reports/`](reports/README.md) | 팀이 공유할 실험 요약. `score_run.py`가 원문 없는 보고서를 여기에 씁니다. |
| [`tests/`](tests/) | 단위 테스트. `python -m unittest discover -s tests -v` |
| [`docs/`](docs/) | 팀원별 작업지시서, 데이터 규약, 과제 체크리스트. |

`data/raw/`, `data/processed/`, `indexes/`, `runs/`, `eval/private/`는 각자 PC에서 사용하는 경로입니다. 저장소의 `.gitignore`에 등록돼 있습니다.

## 팀원별 첫 작업 (제안)

- **안중섭** — PDF 문단·표·각주를 표본 추출하고 적용 모델과 페이지가 원문과 맞는지 확인합니다.
- **양성용** — 데이터 담당자와 조각 형식을 맞추고 Vector·BM25·재정렬 검색을 준비합니다.
- **장충만** — 검색 결과를 받아 답변·출처·오류를 표시하는 흐름을 준비합니다.
- **조영우** — 평가 질문과 정답 근거 형식, 채점 방법을 정하고 검색·답변 오류를 검증합니다.

각 담당자의 자세한 단계, 일정, AI 활용 예시는 [작업지시서](docs/TEAM_TASK_GUIDE.md)에 있습니다.

## 협업할 때

- 작업 전에 `AI_WORKLOG.md`와 `git status`를 확인합니다. 다른 팀원이 작업 중인 변경은 덮어쓰지 않습니다.
- 작업 후에는 `AI_WORKLOG.md`에 다음을 기록합니다: 변경 파일, 실행한 명령, 실제 결과, 미해결 문제, 다음 작업.
- 브랜치와 PR 방식은 팀 회의에서 정합니다. 제안은 [작업지시서](docs/TEAM_TASK_GUIDE.md) 6절에 있습니다.
- 다음은 커밋하지 않습니다:
  - PDF 원문
  - 재배포가 허용되지 않은 추출 결과와 색인
  - API 키·`.env`
  - 비공개 평가 문항
- 확인이 필요한 항목: 공개 개발 질문 10개, 생성 모델·예산, 외부 모델로 자료를 보내도 되는지.

## 추가 문서

- [작업지시서](docs/TEAM_TASK_GUIDE.md) — 시작 명령, 용어 풀이, 담당별 할 일, 일정
- [요구사항 체크리스트](docs/requirements_checklist.md) — 발제문 필수 요구사항과 현재 상태
- [데이터 형식](docs/data_contract.md) — 조각 메타데이터, ID 규칙, 로그 형식, PDF 구조 조사
- [일정과 역할 제안](docs/plan_and_roles.md) — 부재 중 결정 규칙 포함
- [논문 메모](docs/research_notes.md)
- [AI 협업 지침](AGENTS.md)

## 재현 정보 (제출 전 작성 예정)

최종 제출 전에 이 절에 다음을 추가합니다.

- 최종 버전 태그
- 모델과 패키지 버전
- 전체 실행 명령
- 평가 결과
- 다른 팀원의 재실행 기록
