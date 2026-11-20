# 만팀 RAG 프로젝트 협업 기록

## 프로젝트 정보

- 과제: Brother 프린터·복합기 기술지원 RAG Agent 정확도 경진대회
- 팀: 만팀 — 안중섭, 조영우, 양성용, 장충만
- 팀 저장소: https://github.com/KANT-2/rag-agent-team10000
- 사용자 로컬 작업 폴더: `C:\dev\rag-teamwork`
- 제출일: 2026-11-27
- 조영우 부재 예정: 11/23~11/24. 팀원들이 독립적으로 진행할 수 있게 결정과 실행 방법을 기록한다.

## 협업 방식

Claude와 Codex는 작업 전에 이 파일과 저장소의 현재 상태, 기존 지침을 확인한다. 같은 파일을 동시에 수정하기 전에 담당 범위를 조율하고 다른 사람이 진행 중인 변경을 덮어쓰지 않는다. 작업이 끝나면 날짜, 담당자, 변경 파일, 검증 결과, 남은 문제와 다음 작업을 아래에 추가한다. 미확인 사항과 실험 결과를 구분해 적는다. 팀이 합의하지 않은 제안은 확정 사항으로 표시하지 않는다.

## 과제 핵심 요구사항

- 한국어 Brother 공통 PDF 2종, 지정 모델 10개를 대상으로 문서 출처와 모델 적용 범위를 추적한다. 표·각주·페이지 경계를 확인한다.
- Vector, BM25 기반 Hybrid, Hybrid + Re-ranking을 비교하고 검색 후보·순위·점수·청크 ID를 기록한다.
- 실제 검색 근거의 제목과 페이지 또는 절을 인용하고 근거 부족, 검색 오류, 생성 오류를 구분한다.
- 캐싱 또는 쿼리 리라이트를 하나 이상 구현해 효과를 측정한다. 같은 검색 결과와 프롬프트로 생성 모델 2개 이상을 비교한다.
- 공개 개발 질문 10개로 실험하고 정확도, 근거, 속도, 토큰, 비용과 실패를 기록한다. 비공개 평가 중 인터넷 검색과 질문별 수동 보정은 금지된다.
- Streamlit 또는 웹/API, README, 의존성·재실행 방법, 실험 기록과 팀원 검증 자료를 준비한다.
- 원문과 재배포가 허가되지 않은 정제 결과·색인은 저장소에 올리지 않고, 공식 URL과 해시 및 재현 절차를 기록한다. API 키와 비공개 평가 자료를 커밋하지 않는다.

## 자료와 잠정 기술 방향

- 잉크젯 PDF: https://support.brother.com/g/s/id/htmldoc/mfc/cv_dcpt830dw/kor/PDF/PDF.pdf
- 레이저 PDF: https://support.brother.com/g/s/id/htmldoc/mfc/cv_dcpl2508dw/kor/PDF/PDF.pdf
- 발제문: https://app.notion.com/p/teamsparta/3-Brother-RAG-Agent-41d2dc3ef51480288d60e850c0d02beb
- 제안: BGE-M3 dense 검색과 BM25를 RRF로 결합하고 재정렬을 실험한다. 모델·하드웨어·비용·실제 정확도는 확인 전이다. BM25 필수 요건을 유지한다.
- ColPali는 표 추출 실패가 확인되는 경우 비교할 선택 후보다. 우선 표와 각주가 원문 및 모델과 일치하는지 측정한다.
- 공개 개발 10문항 및 허용 모델·예산은 확보 여부 미확인. 팀과 확인한다.

## 현재 상태 스냅샷 (최종 갱신: 2026-11-20, Claude)

작업할 때마다 이 절을 최신 상태로 고친다. 세부 내역은 아래 "작업 기록"에 남긴다.

- 저장소: 팀 GitHub `main`에 초기 설정 커밋을 올림(2026-11-20). 팀원은 `git clone` 후 README의 빠른 시작을 따른다.
- 자료: 공식 PDF 2종 수집 완료, 해시는 `data/manifest/sources_manifest.json`. PDF 원문은 각자 `python scripts/fetch_sources.py`로 받는다(저장소에 없음). 구조 조사 결과는 `docs/data_contract.md` 0절.
- 팀 합의: 아직 없음. 임시 담당(안중섭 데이터, 양성용 검색, 장충만 생성·화면, 조영우 평가)과 담당별 작업은 `docs/TEAM_TASK_GUIDE.md`(검증본, 팀 합의 전).
- 데이터 규약: `docs/data_contract.md` v0.2 — `관련 모델:` 줄이 없어도 전 모델 적용으로 단정하지 않고 `unresolved`(미확인)를 둔다.
- 커밋 상태: README 개편과 `fetch_sources.py` 비교 방식 변경(`aacbf6f`)까지 팀 GitHub `main`에 **푸시 완료**(2026-11-20 기준).
- 요구사항 대조: `docs/requirements_checklist.md` (발제문 요약 포함).
- 미확인: 공개 개발 질문 10개, 허용 생성 모델·API 키·예산, 외부 모델로 자료 전송 가능 여부, 다른 팀원 PC 환경.
- 코드: `scripts/fetch_sources.py`(PDF 수집 + 팀 manifest와 비교)만 있음. 파싱·검색·생성 코드는 아직 없음.
- PDF 확인 방법: `python scripts/fetch_sources.py --verify` → 두 문서 모두 `[일치]`. 이 명령은 manifest를 수정하지 않는다. manifest를 덮어쓰는 것은 `--update-manifest`뿐이다.

## 작업 기록

### 2026-11-20 — Codex

- 과제 및 평가 기준을 검토하고 팀 노션을 기본 서식으로 생성했다. 팀 페이지는 AX2반의 11/19~11/27 RAG 프로젝트 구역에 배치했다.
- PDF 링크와 RRF, BGE-M3, ColPali, Lost in the Middle 관련 논문을 확인했다. 위 기술 방향은 실험 전 제안이다.
- 이 기록을 작성한 환경에서는 `C:\dev\rag-teamwork`의 Git 상태 확인이 권한 거부로 실패했다. 실제 로컬 폴더와 GitHub 연결, 기존 작업물 및 팀의 최신 결정은 확인되지 않았다.
- 다음 작업: Claude가 로컬 상태와 팀 저장소를 먼저 확인하고 이 기록을 프로젝트 안에 배치한 뒤, 팀원 작업과 충돌하지 않는 범위에서 개발 준비를 진행한다.

### 2026-11-20 — Claude (조영우 요청)

**확인한 상태 (실측)**
- `C:\dev\rag-teamwork`: 비어 있었음, Git 저장소 아니었음.
- 팀 GitHub `KANT-2/rag-agent-team10000`: 비공개, `isEmpty: true`, 브랜치·이슈·PR 0개. gh 로그인 계정 `cyw0927`은 ADMIN 권한. collaborator 목록에 25명이 있어 팀원 4명의 계정은 구분하지 못함.
- 합칠 기존 협업 기록 없음 → Codex 기록 원본을 `AI_WORKLOG.md`로 복사(원본은 그대로, SHA-256 일치 확인).
- 공식 PDF URL HEAD 요청: 둘 다 200 OK. 잉크젯 8,739,442 B(Last-Modified 2024-12-11), 레이저 6,680,155 B(Last-Modified 2023-10-26). **PDF 다운로드는 하지 않음.**
- `support.brother.com/robots.txt`의 `User-agent: *` 규칙에 PDF 경로 금지 없음.
- 조영우 PC: Python 3.12.10, RTX 5060 Laptop 8GB, RAM 31GB. 설치된 패키지: pymupdf, kiwipiepy, streamlit, pyyaml, python-dotenv. 미설치: torch, FlagEmbedding, sentence-transformers, BM25 라이브러리, openai, anthropic. Ollama 없음. API 키 환경변수(OPENAI/ANTHROPIC/GOOGLE 등) 없음.
- 공유받은 논문 6편(BM25, RRF, BGE-M3, monoBERT 재정렬, Lost in the Middle, ColPali)에서 핵심 내용 확인 → `docs/research_notes.md`.
- 조영우가 발제문 전문을 대화로 공유함. 요약을 `docs/requirements_checklist.md`에 반영(전문은 저장소에 넣지 않음).

**작업 내용과 변경 파일** (모두 새 파일, 커밋 전)
- `git init -b main`, `origin` 추가.
- `AI_WORKLOG.md`(이 파일, 상태 스냅샷 절 추가), `AGENTS.md`(공통 규칙), `CLAUDE.md`(AGENTS.md 불러옴), `README.md`
- `.gitignore`(PDF·정제 결과·색인·.env·eval/private·runs 제외), `.env.example`, `requirements.txt`(최소 의존성)
- `configs/sources.yaml`(PDF 2종 URL·대상 모델), `scripts/fetch_sources.py`(다운로드·SHA-256·쪽수·manifest 기록)
- `docs/requirements_checklist.md`, `docs/plan_and_roles.md`(역할·일정 **제안**), `docs/data_contract.md`(청크·로그·평가 형식 초안), `docs/research_notes.md`
- `eval/README.md`, `eval/questions.example.jsonl`(형식 예시, 가짜 질문)

**실행한 검증과 결과**
- `python -m py_compile scripts/fetch_sources.py` → 성공.
- `python scripts/fetch_sources.py --check-only` → 두 URL 모두 200, 종료 코드 0. (다운로드 경로·해시 계산 경로는 **미실행**: 다운로드 승인 전)
- `eval/questions.example.jsonl` JSON 파싱 → 성공.
- `git check-ignore`: `data/raw/*.pdf`, `.env`, `eval/private/`, `indexes/`, `runs/`, `*.pdf` 무시됨 / `.env.example`, `data/manifest/sources_manifest.json`은 커밋 대상 확인.

**미해결 문제**
- 공개 개발 질문 10개, 생성 모델·예산·키, 외부 API로 매뉴얼 내용 전송 허용 여부 미확인.
- 역할 분담·브랜치 규칙은 팀 합의 전.
- RTX 5060(Blackwell)은 CUDA 12.8 이상용 PyTorch 빌드가 필요할 것으로 예상 — 설치해서 확인해야 함.
- Brother 매뉴얼에 절별 "관련 모델" 표기·모델 한정 각주가 실제로 어떤 형태인지 PDF를 열어 확인해야 함(데이터 규약의 전제).
- (해결) 초기 커밋·푸시: 다음 기록에서 `2afd3ba`로 푸시 완료.

**다음 담당자가 이어서 할 일**
1. (완료) 초기 커밋·푸시(`2afd3ba`) → 팀원들이 clone.
2. (팀) `docs/plan_and_roles.md` 역할 확정, 공개 질문·모델·예산 확인 후 `docs/requirements_checklist.md` 1절 갱신.
3. (데이터 담당 또는 Codex) `python scripts/fetch_sources.py`로 PDF 수집 → manifest 커밋 → 쪽수 466/633 대조 → 표·각주·"관련 모델" 표기 표본 조사 후 `docs/data_contract.md` v0.2.
4. (평가 담당) 평가 실행기·지표 스크립트 뼈대(60초 제한, 1회 재시도, P50/P95).

### 2026-11-20 — Claude (조영우 요청: PDF 다운로드, main에 커밋·푸시)

**작업 내용과 변경 파일**
- `python scripts/fetch_sources.py` 실행 → `data/raw/inkjet_ko.pdf`, `data/raw/laser_ko.pdf` 저장(커밋 안 함), `data/manifest/sources_manifest.json` 생성(커밋).
- PDF 구조 조사(PyMuPDF, 조사용 임시 스크립트는 저장소 밖) → `docs/data_contract.md` 0절 추가.
- `docs/requirements_checklist.md` 1번 항목 완료 표시, 이 파일의 상태 스냅샷 갱신.
- 초기 설정 전체를 `main`에 커밋하고 `origin`에 푸시.
- 조영우는 "그건 깃에도 올려"라고 요청했으나, PDF 원문은 발제문·팀 규칙상 커밋 금지라서 **해시·URL·크기·수집 일시가 담긴 manifest만 커밋**했다.

**실행한 검증과 결과 (실측)**
- 다운로드: 종료 코드 0. 크기가 서버 Content-Length와 일치(경고 없음).
  - inkjet_ko: SHA-256 `8887de50224f50958ce4652873feb1761904176854e3f70517e6710a9d401287`, 8,739,442 B, 466쪽
  - laser_ko: SHA-256 `b53fe97856ebb4cf5c7c1a1f0c21893452bd70337363a4e16e4f5b64e0992280`, 6,680,155 B, 633쪽
- `--verify` 모드 재실행: 같은 해시, 종료 코드 0.
- 구조 조사 결과(표지 모델, `관련 모델:` 줄 126/226쪽, 이미지 쪽 0, 인쇄 쪽 번호 차이)는 `docs/data_contract.md` 0절 참고.

**미해결 문제**
- "ADF 모델", "무선 모델", "특정 모델"처럼 기능으로 한정한 표현 → 기능별 모델 표가 필요(미작성).
- `관련 모델:` 목록의 줄바꿈, 절 안의 모델별 값 나열 처리 규칙은 파서에서 구현·검증 필요.
- PyMuPDF 표 탐지 정확도(행·각주 연결)는 표본 대조 전이라 미확인.
- 공개 개발 질문, 생성 모델·예산은 여전히 미확인.

**다음 담당자가 이어서 할 일**
1. (팀원 전원) `git clone` → README 빠른 시작대로 PDF를 받아 **해시가 위 값과 같은지** 확인.
2. (데이터 담당 / Codex) 파서 v0.1: 브레드크럼·제목·`관련 모델:` 추출 → 청크 생성 → 표본 20개를 원문과 대조.
3. (데이터 담당) 기능→모델 표(ADF·팩스·무선·터치스크린 등)를 사양 절에서 작성.

### 2026-11-20 — Claude (조영우 요청: 작업지시서 검증)

**작업 내용**
- Codex가 작성한 `TEAM_TASK_GUIDE.md`를 다음 자료와 대조했다.
  - 공식 발제문(조영우 공유), 저장소 상태
  - `README.md`, `AI_WORKLOG.md`, `docs/data_contract.md`, `docs/plan_and_roles.md`, `docs/requirements_checklist.md`
  - 로컬 PDF 실측
- 검증·수정본을 `docs/TEAM_TASK_GUIDE.md`에 저장했다. 원본 2개(Codex 폴더, Downloads)는 sha256 `08A0D0EC…24AF`로 동일하며 수정하지 않았다.
- 자세한 발견 사항과 수정 내용은 `docs/TEAM_TASK_GUIDE.md` 맨 아래 "검증 기록" 표에 있다. 요약은 다음과 같다.
  - **필수 누락 보완**
    - 메타데이터 document_type·version·collected_at
    - 범위 밖 모델 제외
    - Abstention, P50/P95, 성공률·시간 초과율, 비용 기준
    - 시간 초과 상태
    - 모든 팀원 PR·리뷰 참여
  - **잘못된 설명 수정**: Hit@5 분모는 정답형 문항이다.
  - **역할 중복 정리**: 생성 모델 비교는 장충만이 실행하고, 조영우가 같은 채점 기준으로 검증한다.
  - **일정 의존 관계 보완**
    - 조영우의 부재 전 산출물(채점 스크립트·내부 질문)을 명시했다.
    - 담당별 일정표와 넘김 시점을 추가했다.
  - **기록 충돌 정리**: 공식 기록은 `AI_WORKLOG.md`와 PR로 통일하고, 개인 일지는 선택으로 했다.
  - **초보자 보조**: 시작 명령과 용어 풀이를 추가했다.
- **Claude 이전 문서의 오류 수정**: `docs/requirements_checklist.md`, `docs/research_notes.md`에 "45%/45문항"으로 잘못 적혀 있었다. 유사 제품 20 + 복합 조건 20 = **40**이 맞다.
- **데이터 규약 v0.2** (`docs/data_contract.md`)
  - "`관련 모델:` 줄이 없으면 전 모델 적용" 규칙을 철회했다.
  - `unresolved`, `inline_model_list`, `capability_map` 값을 추가했다.
- `docs/plan_and_roles.md`: 역할 표에 작업지시서의 임시 담당을 반영하고 작업지시서 링크를 추가했다.
- `README.md`: 문서 목록에 작업지시서를 추가했다.

**변경 파일**
- 새 파일: `docs/TEAM_TASK_GUIDE.md`
- 수정: `docs/data_contract.md`, `docs/requirements_checklist.md`, `docs/research_notes.md`, `docs/plan_and_roles.md`, `README.md`, `AI_WORKLOG.md`

**실행한 검증과 결과 (실측)**
- `git fetch`, `gh pr list`, `gh issue list`: 원격은 `main`의 `2afd3ba` 하나뿐이고 다른 팀원의 브랜치·PR·이슈는 없었다. 로컬 작업 트리도 깨끗했다.
- PDF 쪽 단위 분석(PyMuPDF + 정규식, 임시 스크립트는 저장소 밖)
  - `Home >`으로 시작하는 쪽: 잉크젯 311쪽, 레이저 437쪽
  - 그중 `관련 모델:` 줄이 있는 쪽: 126 / 226쪽
  - 그 목록이 다음 줄로 이어지는 쪽: 3 / 165쪽
  - 이 줄이 없는데 본문에 모델명이 있는 쪽: 58 / 53쪽
  - 이 줄이 없는데 기능 한정 표현이 있는 쪽: 13 / 24쪽
- 쪽 단위 집계라서 절 단위로는 원문 대조가 필요하다(미실행).

**미해결 문제**
- 작업지시서의 역할·일정은 팀 합의 전이다.
- 주말 작업 여부에 따라 5절 일정이 달라진다.
- `unresolved` 조각을 검색에서 어떻게 다룰지는 팀 회의 안건이다.
- 공개 질문, 생성 모델·예산, 외부 전송 허용은 여전히 미확인이다.
- (해결) 이번 변경은 `17010db`로 커밋해 팀 GitHub `main`에 푸시 완료했다.

**다음 담당자가 이어서 할 일**
1. (조영우) 팀 회의에서 `docs/TEAM_TASK_GUIDE.md` 7절 안건을 정한다.
2. (안중섭) 작업지시서 4.1을 시작한다. 예시 조각 20개를 가능하면 11/20에 양성용에게 넘긴다.
3. (조영우) 부재 전에 채점 스크립트 뼈대와 내부 검증 질문을 준비한다(작업지시서 4.4).

### 2026-11-20 — Claude (조영우 요청: Codex README 수정안 반영, `--verify` 동작 점검)

**작업 전 확인 (실측)**
- `git fetch` 결과 원격은 `17010db` 하나뿐이고 다른 팀원의 변경은 없었다. 로컬 작업 트리도 깨끗했다.
- README 수정안 원본 2개(Codex 폴더, Downloads)는 sha256 `6AF3D3BE…`로 같았다. 원본은 수정하지 않았다.

**`--verify` 동작 점검 (실측, 저장소 사본에서 시험)**
- 기존 스크립트에서 PDF 사본 끝에 1바이트를 붙인 뒤 `--verify`를 실행했다.
  - manifest의 팀 기준 해시가 손상된 파일의 해시로 **덮어써졌다**(sha256, size_bytes, updated_at 변경).
  - 종료 코드는 0(성공)이었다. 크기 경고만 출력됐다.
  - 즉 팀원이 `--verify`를 실행해도 원본과 비교할 수 없고, 바뀐 manifest를 커밋하면 팀 기준값이 망가질 위험이 있었다.
- Codex 수정안은 이 위험을 "manifest의 해시를 따로 확인"하라는 안내로 우회했다. 이번에는 스크립트를 고쳐서 원인을 없앴다.

**작업 내용과 변경 파일**
- `scripts/fetch_sources.py`
  - 기본 실행과 `--verify`는 커밋된 manifest와 **비교만** 한다. 결과는 `[일치]`/`[불일치]`이고, 불일치면 종료 코드 1이다. 비교 대상은 sha256·크기·쪽수다.
  - manifest는 다음 두 경우에만 기록한다.
    - 해당 문서가 manifest에 아직 없을 때(최초 수집)
    - `--update-manifest`를 명시했을 때
  - 기존 PDF가 있으면 다시 받지 않는다. `--force`로만 다시 받는다.
  - `--check-only`: 서버 크기·수정일이 팀 기록과 다르면 "주의"를 출력한다.
  - Windows 콘솔(cp949)에서 출력 오류가 나지 않게 특수 기호를 빼고, 출력 오류 대비를 추가했다.
- `README.md`: Codex 수정안을 바탕으로 실제 상태에 맞게 다시 썼다.
  - 상태: "PDF 준비됨"을 "수집 스크립트·출처 기록 준비, PDF는 각자 받음"으로 고쳤다.
  - 프로그램 설명을 **계획**으로 표시하고, 시간 초과 상태를 추가했다.
  - 명령별 동작과 파일 변경 여부 표를 추가했다.
  - PDF 확인 방법을 추가했다.
    - 스크립트 `--verify`
    - 스크립트 없이 쓰는 `Get-FileHash` 비교 명령
    - 팀 기준값 표
    - manifest가 실수로 바뀌었을 때 `git restore`로 되돌리는 방법
  - 폴더 표: 있는 폴더와 **계획** 폴더를 구분했다(`src/brag/`, `data/processed/`, `indexes/`, `runs/`, `reports/`).
    - 빈 폴더는 Git이 기록하지 않고 담당자의 구조 결정을 앞지를 수 있어서, 폴더를 미리 만들지 않았다.
  - `Activate.ps1` 실행 정책 오류 대처 방법과 `git pull` 안내를 추가했다.
- `docs/TEAM_TASK_GUIDE.md`: 0절 시작 명령에 `--verify`와 결과 읽는 법을 추가했다. 4.1-1을 같은 방식으로 수정했다.
- `AI_WORKLOG.md`: 상태 스냅샷의 "푸시 전" 문구를 바로잡고(17010db는 푸시됨), 이 기록을 추가했다.

**실행한 검증과 결과 (실측)**
- **README 처음 시작하기 절차 재현**: 저장소 사본에서 새 가상환경을 만들어 실행했다.
  - `py -3.12 -m venv`, `python -m pip install -r requirements.txt` → 설치 성공. `pip list` 기준 pymupdf 2.1, PyYAML 6.0.3.
- **새 스크립트 동작 시험** (사본에서, 실제 저장소의 manifest와는 별개)

  | 경우 | 결과 | 종료 코드 | manifest 변경 |
  | --- | --- | --- | --- |
  | A. PDF 없이 `--verify` | "먼저 받으세요" | 1 | 없음 |
  | B. 정상 PDF로 `--verify` | 2건 `[일치]` | 0 | 없음 |
  | C. 손상 PDF로 `--verify` | `[불일치]`, sha256·크기 차이 표시 | 1 | 없음 |
  | D. 손상 PDF가 있는 상태에서 기본 실행 | 다운로드 없이 `[불일치]` | 1 | 없음 |
  | E. `--force` | 2건 다시 받은 뒤 `[일치]` | 0 | 없음 |
  | F. `--check-only` | 서버 정보 출력 | 0 | 없음 |
  | G. `--verify --update-manifest` | 기록함(크기 경고 출력) | 0 | 있음(의도대로) |
  | H. manifest에서 문서 하나를 지운 상태 | 그 문서만 "최초 기록" | — | 있음(의도대로) |
  | I. `--check-only --update-manifest` | 거부 | 2 | 없음 |

- **실제 프로젝트에서 `--verify`**: 2건 `[일치]`, 종료 코드 0. `git status`에서 manifest 변경 없음.
- **README의 `Get-FileHash` 비교 명령**: 정상 PDF는 2건 "일치", 손상 사본은 "불일치"로 나왔다.
- `python -m py_compile scripts/fetch_sources.py`: 성공.

**미해결 문제**
- `requirements.txt`는 아직 하한(`>=`)만 있고 버전을 고정하지 않았다. 최종 제출 전에 고정이 필요하다.
- 다른 팀원 PC에서의 실행은 미확인이다.
- (해결) 이번 변경은 `aacbf6f`로 커밋해 팀 GitHub `main`에 푸시 완료했다.

**다음 담당자가 이어서 할 일**
1. (팀원 전원) `git pull` 후 README의 "처음 시작하기"를 실행하고, `--verify` 결과(`[일치]` 여부)를 이 파일에 남긴다. 이것이 팀원 재실행 증빙의 첫 기록이 된다.


### 2026-11-20 — Codex

- GitHub `main`에서 기존 폴더와 README를 확인했습니다. `src/brag/README.md`와 `reports/README.md`를 추가하고 루트 README의 폴더 표를 갱신했습니다.
- GitHub에서 두 디렉터리와 README 링크가 표시되는 것을 확인했습니다. Python 기능 구현과 테스트는 이후 작업입니다.
