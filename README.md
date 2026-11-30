# Brother RAG Agent — 만팀

Brother 프린터·복합기 10개 모델에 대한 질문에 한국어 공식 매뉴얼에서 근거를 찾아 답하고, 출처(문서·페이지)를 보여주는 팀 프로젝트입니다.

> **현재 상태 (2026-11-23, PR #11 병합 기준)**
> - 동작하는 것: 공식 PDF 검증, 청크 v0.3(4,068개), BM25/A/B/C 검색, `gpt-6-luna`·로컬 Qwen 생성 비교, 근거·토큰·비용 화면, 평가·채점
> - 생성 비교 초안: `gpt-6-luna` Answer 87.0% / Evidence 95.3% / P95 3.56초, Qwen2.5-3B Answer 54.0%. 사람 채점 확인 전 내부 50문항 결과
> - 공식 API v2 공개 DEV: 로컬 10/10, 정답 근거 청크 Hit@5 8/8, P95 2.63초. 임시 외부 Endpoint 등록과 Portal Preflight 전체 PASS, 공식 제출은 미실행
> - **팀원은 먼저 [docs/START_HERE.md](docs/START_HERE.md)를 읽으세요.** 현재 남은 일과 재현 명령이 있습니다.
> - 최신 진행 상황은 [AI_WORKLOG.md](AI_WORKLOG.md)에서 확인하세요.

- 팀원: 안중섭, 조영우, 양성용, 장충만
- 최종 제출: 2026년 11월 27일
- 팀 저장소: https://github.com/KANT-2/rag-agent-team10000
- 팀원별 현재 담당: [역할·일정](docs/plan_and_roles.md), 남은 일: [START_HERE](docs/START_HERE.md)

## 현재 구현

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

### 빠른 설정 가이드 2종 (보조 문서, 2026-11-25부터 기본 켜짐)

RAG League 공식 범위에는 설명서 2종 말고 빠른 설정 가이드 2종(잉크젯 7쪽, 레이저 2쪽)도 들어 있습니다. 가이드는 설명서와 따로 조각을 만들고, 공식 답변 경로에서 설명서와 함께 검색합니다. **가이드 조각 파일이 없으면 공식 서버(`app/team_agent_api.py`)가 시작할 때 오류로 멈추므로, `main`을 받은 뒤 아래 두 줄을 한 번 실행하세요.**

```powershell
python scripts/fetch_sources.py --only inkjet_qsg_ko laser_qsg_ko   # 가이드 PDF 받기 (팀 기록·공지 해시와 비교)
python scripts/build_chunks.py --companions-only                    # data/processed/companion_chunks.jsonl 만들기
```

- 가이드 PDF가 없는 PC에서는 `python scripts/build_chunks.py`가 가이드를 건너뛰고 설명서 조각만 만듭니다. 설명서 조각 파일(`chunks.jsonl`)은 가이드 유무와 상관없이 같습니다.
- 스위치는 `configs/official.yaml`의 `retrieval.include_companion_documents`입니다. 2026-11-25 실제 API 실측(처음 보는 30문항 2회, 끔 59.9 → 켬 76.2) 뒤 기본값을 `true`로 바꿨습니다. `false`로 돌리면 가이드 파일을 읽지 않고 가이드 추가 전과 같게 동작합니다.
- 가이드는 글이 아니라 그림으로 인쇄된 기호(버튼 화살표 ▲▼◀▶, 단계 번호, 순서 화살표)가 많아 따로 읽어 문장에 넣습니다. 규칙과 한계는 [docs/data_contract.md](docs/data_contract.md) 2.1절에 있습니다.
- 2026-11-25 기준 결과: 잉크젯 35개, 레이저 17개

### 제품 브로슈어 2종 (보조 문서, 2026-11-26 추가, 2026-11-27부터 기본 켜짐)

공지 #735로 제품 브로슈어 2종도 공식 범위에 들어왔습니다. 잉크젯 브로슈어(`BRO-INKJET-T830`, 8쪽, 대상 DCP-T730DW·DCP-T830DW·MFC-T930DW)와 레이저 브로슈어(`BRO-LASER-L2805`, 6쪽, 대상 MFC-L2805DW)입니다. 브로슈어도 설명서와 따로 조각을 만들고, 스위치를 켜면 공식 답변 경로가 브로슈어 모델 질문에서 함께 검색합니다. **2026-11-27부터 기본값이 켜짐(`true`)입니다. 이 `main`을 받은 PC는 브로슈어 조각 파일이 없으면 서버가 시작하지 않으니**, 서버를 다시 띄우기 전에 ① 조각 파일 만들기 → ② 해시 확인 → ③ 색인 만들기를 먼저 하세요.

```powershell
python scripts/build_brochure_chunks.py --download   # ① PDF 받기(해시 확인) + data/processed/brochure_chunks.jsonl 만들기 (PDF가 data/raw에 있으면 --download 없이)
(Get-FileHash data\processed\brochure_chunks.jsonl -Algorithm SHA256).Hash   # ② 6544DE73003836F2FE404151ADD1868DAD411C155A02810D16314F4EE84AC667 이어야 한다
python scripts/build_official_index.py               # ③ 브로슈어 158조각만 새로 임베딩(설명서·가이드 저장본은 그대로 씀). '브로슈어 포함: …개' 줄이 나온다
```

- 스위치는 `configs/official.yaml`의 `retrieval.include_brochure_documents`입니다. `false`이면 브로슈어 파일을 읽지 않고 브로슈어 추가 전과 같은 요청을 보냅니다(2026-11-26 오프라인 실측: 기존 질문 869번 실행의 프롬프트·요청·순위·인용 해시가 모두 같음). `true`인데 조각 파일이 없으면 서버가 시작할 때 오류로 멈춥니다. 그러니 **파일을 먼저 만드세요.** 브로슈어 없이 돌려야 할 때만 스위치를 `false`로 둡니다.
- 어떤 질문에서 브로슈어를 찾을지는 `configs/brochures.yaml`의 `search`입니다(켰을 때만 읽음). 지금 값 `routing: covered`는 질문 모델이 모두 브로슈어 모델이거나 질문에 '브로슈어'·'카탈로그'가 있을 때 찾습니다. `mentioned`로 바꾸면 질문에 '브로슈어'·'카탈로그'가 있을 때만 찾습니다.
- 찾은 브로슈어 근거를 설명서 근거와 합치는 방식은 같은 `search`의 `merge`입니다. **2026-11-27부터 기본값은 `tail`(꼬리 병합) + `tail_mode: append`입니다**(PR #55 리뷰). 설명서 쪽 검색·순위·근거 고르기를 끈 때와 똑같이 두고, 브로슈어만 따로 찾아 그 뒤에 붙입니다(근거 최대 `tail_contexts: 2`개). 그래서 브로슈어로 보내지 않는 질문은 끈 때와 같은 요청을 보내고, 보내는 질문도 설명서 부분은 끈 때와 같은 글을 보냅니다. `unified`(설명서·브로슈어를 한 색인에서 함께 찾음, `8457ee5` 동작)는 브로슈어 조각이 순위에 섞여 같은 설명서 쪽 안에서 고르는 줄이 바뀌는 문항이 있었습니다(예: novel-1124-03). `tail_mode: replace`는 낱말 채움으로 고른 설명서 근거 자리를 씁니다. 2026-11-26 오프라인 실측(BM25만): 설명서 정답 쪽을 보낸 수는 append 530/596(끔과 같음)·replace 522/596, 입력 글자는 append +9.6%·replace −3.9%, 직접 만든 브로슈어 질문 36개의 브로슈어 정답 쪽 보냄은 43/44(unified 37/44)입니다. tail + append + 질문 모델 칸만의 2026-11-27 실제 API 실측(2회 중 낮은 점수, 점수 = 0.7·답변 + 0.3·근거, AI 채점, 끔은 4차 `8457ee5` 끔 실행을 같은 채점 세션에서 다시 채점): 5차 `79fb038`(#55만)은 직접 만든 브로슈어 36문항 59.2 → 88.9, 설명서 7세트 평균 80.6 → 80.5(반올림 전 세트 점수의 평균), 문항당 토큰 브로슈어 36문항 +22%·설명서 세트 +5~10%입니다. 6차 `565037a`(#55 + #56, 측정 당시 `main`)는 54.4 → 90.4, 81.5 → 81.1, 토큰 +16%·설명서 세트 +0.3~4.9%입니다(#56 토큰 절약 ① 포함). 같은 답을 다른 채점 세션에서 다시 채점하면 세트 점수가 최대 2.9점(30문항 이상 세트)·5.7점(15문항 세트)·4.8점(브로슈어 36문항), 7세트 평균이 최대 1.3점 움직였습니다(5차·6차에 함께 채점한 같은 실행 비교). 세트별 점수는 `AI_WORKLOG.md` 2026-11-27 5차·6차 기록, 결과 파일은 프로젝트 파일 `day3/cloud_results/day3_bro5_summary.md`·`day3_bro6_summary.md`(Git 밖)입니다. 아래 줄은 4차(`8457ee5` unified) 측정입니다.
- 질문 모델이 없는 브로슈어 행(예: DCP-T830DW 질문의 DCP-T730DW 전용 행)은 근거·프롬프트·인용 어디에도 들어가지 않습니다. 브로슈어 표 값은 코드가 직접 답으로 쓰지 않고 생성 모델이 읽습니다. 잉크젯 7쪽 표의 각주는 6쪽에 있어서, 7쪽 행을 인용하면 6쪽도 함께 인용됩니다.
- 보내는 브로슈어 표 행에서는 질문 모델이 없는 모델 칸을 뺍니다(`search.asked_model_cells: true`, 2026-11-27). 예: MFC-T930DW 질문에 `디스플레이 | DCP-T830DW: … | MFC-T930DW: …` → `디스플레이 | MFC-T930DW: …`. 여러 모델이 같은 값을 쓰는 칸(`DCP-T830DW / MFC-T930DW: 128MB`)과 비교 질문의 질문 모델 칸은 그대로 둡니다. 청크·인용 ID는 바꾸지 않습니다.
- 2026-11-27 실제 API 실측(`8457ee5` unified 끔·켬 각 2회, 문항별 낮은 점수, AI 채점, 끔·켬 같은 채점 세션): 직접 만든 브로슈어 36문항 54.4 → 88.0, 설명서 6세트 평균 −0.5(우연 범위 안), 문항당 토큰 차이 1% 안. 그래서 기본값을 `true`로 바꿨습니다. 규칙과 기록 필드는 [docs/data_contract.md](docs/data_contract.md) 2.2절과 3절에 있습니다.
- 2026-11-26 기준 결과: 잉크젯 106개, 레이저 52개(조각 파일 SHA-256 `6544de73…c667`)

## 검색해 보기

조각을 만든 뒤(`python scripts/build_chunks.py`) 아래 화면에서 질문하면 실제 매뉴얼의 근거 페이지가 나옵니다.

```powershell
streamlit run app/streamlit_app.py
```

검색 구성은 [`configs/retrieval.yaml`](configs/retrieval.yaml)의 `retriever`, 또는 환경변수 `BRAG_RETRIEVER`로 고릅니다.

| 구성 | 내용 | 필요한 것 |
| --- | --- | --- |
| `bm25` (기준점) | 키워드 검색 | 추가 설치 없음. 모델이 없는 PC에서는 `$env:BRAG_RETRIEVER="bm25"`로 실행 |
| `vector` (A) | 의미 검색, BGE-M3 | 검색 모델 설치 (아래) |
| `hybrid` (B) | BM25 + Vector를 RRF(k=60)로 결합 | 검색 모델 설치 |
| `hybrid_rerank` (C, **기본값**) | B 상위 30개를 bge-reranker-v2-m3로 재정렬한 뒤 B 순위와 다시 RRF | 검색 모델 설치. 없으면 설치 안내와 함께 "검색 오류"로 표시 |

공통 동작
- 질문 모델의 PDF만 검색해서 다른 매뉴얼을 인용하지 않습니다.
- **쿼리 리라이트**(기본 켬): 모델명을 뺀 질문으로도 한 번 더 검색해 결과를 합칩니다. 모델명은 PDF 제한과 생성에 그대로 씁니다. 원 질문과 변환 질의는 검색 로그의 `query_rewrite`에 남습니다.
- 모델 가산점은 기본으로 끕니다. 실측에서 "안 된다" 질문의 근거를 밀어내 손해였습니다.

**2026-11-20 측정** (Hit@5, 조영우 PC RTX 5060)
- 연습용: [eval/extended_questions.md](eval/extended_questions.md), 정답형 45문항. 설정을 고르는 데 썼습니다.
- **시험용**: [eval/heldout_questions.md](eval/heldout_questions.md), 정답형 36문항. 설정을 고정한 뒤(커밋 `8702367`) 한 번만 채점했습니다.

| 구성 | 연습용 | **시험용** | P95 지연 |
| --- | --- | --- | --- |
| BM25 | 84.4% | 58.3% | 2 ms |
| BM25 + 리라이트 | 86.7% | 63.9% | 4 ms |
| A Vector | 82.2% | 72.2% | 15~21 ms |
| B Hybrid | 84.4% | **77.8%** | 19~20 ms |
| C 재정렬 + B 순위 RRF | 91.1% | 75.0% | 434~443 ms |
| **C + 리라이트 (현재 기본값)** | **93.3%** | 75.0% | 416~437 ms |

- **연습용 점수는 과대평가였습니다.** 연습용 문제를 보며 설정을 고른 효과(과적합)가 시험용에서 확인됐습니다.
- 시험용에서는 B와 C 차이가 1문항으로 오차 범위입니다. 두 세트를 합치면 C가 85.2%(69/81), B가 81.5%(66/81)라서 C를 기본값으로 유지합니다.
- 시험용 놓침 9개 중 상당수는 정답 쪽을 사양표 한 곳만 적은 탓입니다. 실제로는 같은 답을 주는 다른 절(예: "수신 모드 개요"의 관련 모델 줄)을 찾은 경우입니다. 점수는 엄격 채점 그대로 두었습니다.
- BM25는 모델명·"관련 모델" 절에 강하고, Vector는 사양표 행에 강합니다.

### 검색 모델 설치 (A·B·C용, 처음 한 번)

```powershell
python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r requirements-ml.txt
python scripts/build_index.py
```

- 첫 줄은 NVIDIA GPU(CUDA 12.8)용입니다. GPU가 없으면 `.../whl/cpu`로 설치합니다(느림).
- `build_index.py`는 모델 2개(각 약 2.3GB, Hugging Face)를 받고 조각 벡터를 `indexes/`에 저장합니다(Git 제외).
- 평가 실행기는 모델 로딩(워밍업)을 질문별 지연과 따로 기록합니다.

## 답변 생성

[`configs/generation.yaml`](configs/generation.yaml)의 `generator`, 또는 환경변수 `BRAG_GENERATOR`로 고릅니다.

| 생성기 | 내용 |
| --- | --- |
| `none` | 생성 없이 검색 근거만 표시. 검색만 실험할 때(Hit@5 비교 등) `BRAG_GENERATOR=none` |
| `extractive` | 모델 없는 기준점. 1위 근거에서 질문과 가장 겹치는 문장을 그대로 답함 (오프라인, 비용 0) |
| `openai` (**기본값**) | OpenAI API(공식 SDK, Responses API 구조화 출력). 수업 지급 키로 쓸 수 있는 `gpt-6-luna`. 키가 없으면 질문마다 생성 오류로 기록 |
| `local` | 내 PC GPU의 Hugging Face 모델(`Qwen/Qwen2.5-3B-Instruct`, 약 6GB). 외부 전송 없음, 비용 0 |
| `claude` | Claude API(공식 SDK). 코드는 있지만 팀에 Claude 키가 아직 없음 |

- 모든 생성기는 같은 프롬프트를 씁니다. 근거만으로 답하고, 근거마다 적용 모델을 보고 "해당 모델 미지원"도 판단합니다. 출력은 JSON(status/answer/used_evidence)입니다.
- **`openai`·`claude`는 `allow_external_api: true`일 때만 호출합니다.** 2026-11-23 수업에서 OpenAI 키를 지급받아 `true`로 바꿨습니다.
  - API 키는 각자 `.env`에 넣습니다(`.env.example` 참고, 커밋 금지). 프로그램이 시작할 때 자동으로 읽습니다.
- 생성 모델 2개 비교(발제문 필수): 먼저 검색 실행 하나를 저장합니다. 그다음 `BRAG_REPLAY_RUN=runs/<그 실행>`을 켜고 `BRAG_GENERATOR`·`BRAG_GEN_MODEL`을 바꿔 가며 실행합니다. 이렇게 하면 같은 근거·같은 프롬프트로 비교됩니다.
  - 결과: [reports/1123_gen_model_compare.md](reports/1123_gen_model_compare.md) — gpt-6-luna Answer Accuracy 87.0%, Qwen2.5-3B 54.0% (Claude 채점 초안, 사람 확인 전)
- 프롬프트 버전: `prompt_version`(기본 p1) 또는 `BRAG_PROMPT_VERSION=p2`.
- 답변 캐시: `BRAG_CACHE=1`이면 같은 질문·같은 설정의 답을 `.cache/`에서 재사용합니다. 기본값은 꺼짐이고, 비교 실험에서는 끕니다. 효과는 위 보고서에 있습니다.
- 화면에서도 생성 모델을 여러 개 골라 같은 근거로 나란히 비교할 수 있습니다.
- 단가: [`configs/eval.yaml`](configs/eval.yaml) `prices` (gpt-6-luna는 OpenAI 공식 모델 페이지 2026-11-23 확인)

## 평가 실행하기

실제 검색·생성 파이프라인은 다음 순서로 평가합니다. 상세 원문 답변 로그는 Git에서 무시되는 `runs/`에만 둡니다.

```powershell
python scripts/run_eval.py --questions eval/extended_questions.jsonl --pipeline brag.answer:answer
python scripts/score_run.py runs/<run_id>
python scripts/compare_runs.py runs/<A> runs/<B> runs/<C>
```

- 실행 조건은 [`configs/eval.yaml`](configs/eval.yaml)을 따릅니다.
  - 문항당 60초
  - 네트워크·5xx 오류만 1회 재시도
  - Hit@5
  - 생성 모델 단가는 [`configs/eval.yaml`](configs/eval.yaml)에 기록합니다.
- 사람 채점과 내부 질문 검증 방법은 [eval/README.md](eval/README.md)에 있습니다.
- 평가 도구 테스트: `python -m unittest discover -s tests -v`

## RAG League Team Agent API v2

공식 평가용 `GET /health`, `POST /agent/invoke` 서버와 공식 모델 경로를 별도로 추가했습니다.
기존 BGE/Claude 실험 경로는 비교·연구 기록을 위해 그대로 유지합니다.

- 생성: `gpt-6-luna`
- 임베딩: `text-embedding-3-small`
- 실행·응답 형식·주의사항: [docs/team_agent_api_v2.md](docs/team_agent_api_v2.md)
- 임시 외부 Endpoint 등록과 Portal Preflight는 전체 PASS를 확인했습니다. 임시 터널은 재시작 시 주소가 바뀔 수 있습니다.
- 공식 제출은 최종 `main`과 실행 코드를 일치시킨 뒤 팀 승인 후 진행합니다.

## 폴더 구조

| 경로 | 여기에 두는 것 |
| --- | --- |
| [`src/brag/`](src/brag/README.md) | 파싱·검색·생성·공식 API 파이프라인 코드. |
| [`app/`](app/streamlit_app.py) | Streamlit 비교 화면과 Team Agent API v2 서버. |
| [`scripts/`](scripts/) | PDF·청크·색인 준비, 평가·채점·비교 실행 명령. |
| [`configs/`](configs/) | PDF·검색·생성·평가·공식 API 설정. |
| [`data/manifest/`](data/manifest/) | 팀 기준 문서 URL·해시·쪽수. |
| [`eval/`](eval/README.md) | 평가 질문 형식과 예시, 내부 검증 질문 후보(사람 검증 전). |
| [`reports/`](reports/README.md) | 팀이 공유할 실험 요약. `score_run.py`가 원문 없는 보고서를 여기에 씁니다. |
| [`tests/`](tests/) | 단위 테스트. `python -m unittest discover -s tests -v` |
| [`docs/`](docs/) | 팀원별 작업지시서, 데이터 규약, 과제 체크리스트. |

`data/raw/`, `data/processed/`, `indexes/`, `runs/`, `eval/private/`는 각자 PC에서 사용하는 경로입니다. 저장소의 `.gitignore`에 등록돼 있습니다.

## 현재 남은 담당 작업

- **안중섭** — ADF 사양 행 적용 범위와 PyMuPDF 재현성 검증
- **양성용** — 공식 API v2 통합, 검색 최종 구성 결정, 공개 DEV 평가
- **장충만** — 생성 비교 채점 초안 사람 확인, 부당 거부 프롬프트 개선
- **조영우** — 공개 DEV·최종 지표 검증, 최종 `main` 재현·공식 제출 조율

세부 순서는 [START_HERE](docs/START_HERE.md)에 있습니다.

## 협업할 때

- 작업 전에 `AI_WORKLOG.md`와 `git status`를 확인합니다. 다른 팀원이 작업 중인 변경은 덮어쓰지 않습니다.
- 작업 후에는 `AI_WORKLOG.md`에 다음을 기록합니다: 변경 파일, 실행한 명령, 실제 결과, 미해결 문제, 다음 작업.
- 작업은 브랜치 → PR → 다른 팀원 리뷰 → 병합 순서로 진행합니다.
- 다음은 커밋하지 않습니다:
  - PDF 원문
  - 재배포가 허용되지 않은 추출 결과와 색인
  - API 키·`.env`
  - 비공개 평가 문항
- 확인이 필요한 항목: 전체 평가 예산, 고정 Endpoint 운영 여부, 공식 제출 승인.

## 질의응답용 쉬운 설명 (발표·다음 팀 참고)

발표 질의응답에서 "그게 뭔데요?"라는 질문이 나오기 쉬운 용어를 예시와 함께 정리했습니다. 예시는 이해를 돕기 위해 만든 것이고, FINAL 평가 문항이 아닙니다. 숫자 뒤의 [AI채점]은 우리 팀의 블라인드 AI 채점(공식 점수 아님), [포털]은 공식 점수입니다.

### 1. 빠른 설정 가이드를 넣은 방법

- **무엇인가**: 프린터 상자에 들어 있는 몇 쪽짜리 설치 안내서입니다. "잉크 넣기 → 용지 넣기 → 무선 연결" 같은 첫 설치 순서가 나옵니다.
- **왜 어려웠나**: 내용 대부분이 **그림**입니다. 누를 버튼은 버튼 그림으로, 순서는 ①②③ 번호와 화살표로만 표시되어 있습니다. PDF에서 글자만 뽑으면 "1 2 3"처럼 번호만 남고 무엇을 누르는지는 사라집니다.
- **우리가 한 일**: 그림 속 기호와 단계를 사람이 읽는 문장으로 옮겨 조각(청크)을 만들었습니다.
  - 그림: `① [메뉴 버튼 그림] → ② [▲▼ 그림] → ③ [OK 버튼 그림]`
  - 옮긴 글: `1. 메뉴 버튼을 누릅니다. 2. ▲ 또는 ▼를 눌러 [네트워크]를 선택합니다. 3. OK를 누릅니다.`
  - 인쇄본과 한 쪽씩 대조해서 옮긴 내용이 맞는지 확인했습니다.
- **효과**: 가이드 문항 11개가 들어 있는 처음 보는 30문항에서 59.9 → 76.2 [AI채점].

### 2. 브로슈어 "꼬리 붙이기"

- **문제**: 브로슈어(제품 홍보 전단)를 설명서와 같은 검색 창고(색인)에 섞었더니, 비슷한 낱말이 많은 브로슈어 조각이 설명서 정답을 밀어냈습니다. 한 예시 문항에서 설명서 정답 조각의 순위가 10위 → 32위로 떨어졌습니다 [오프라인].
- **꼬리 붙이기**: 설명서 검색은 예전과 똑같이 하고, 브로슈어는 **따로 검색해서 근거 목록 맨 뒤(꼬리)에 몇 개만 붙입니다.**
  - 질문 예: "DCP-T830DW의 인쇄 속도는 얼마이고, 브로슈어에서 강조하는 특징은 뭔가요?"
  - 보내는 근거: `[1]~[5] 설명서 근거(예전과 같음)` + `[6]~[7] 브로슈어 근거(뒤에 붙임)`
  - 그래서 설명서 질문은 예전 답을 지키고, 브로슈어 질문은 브로슈어 근거도 볼 수 있습니다.
- **효과**: 브로슈어 문항 36개 54.4 → 90.4, 설명서 7개 세트 평균 81.5 → 81.1(유지) [AI채점].

### 3. 범위 규칙 (답을 쓸 때의 규칙)

검색이 아니라 **AI가 답을 쓰는 단계**의 규칙입니다. "이 기능이 이 모델에도 되나?"를 어떻게 판단할지 정합니다.

- **상황 예**: 설명서의 어떤 기능 설명 위에 `적용 모델: A, B`라고 적혀 있고, 사용자는 C 모델을 물었습니다.
  - 규칙 전: 근거에 C 이야기가 없으니 "확인할 수 없습니다"로 **거부**했습니다. 그런데 정답은 "C는 지원하지 않습니다"였습니다.
  - 규칙 후: 원문에 **명시된** 적용 모델 목록이 있고 C가 빠져 있으면 "C는 미지원"이라고 **답**합니다.
- **반대로 지키는 경우**: 근거가 아예 없거나(검색 결과 없음), 목록이 원문에 명시되지 않은 "문서 기본값"이면 미지원이라고 단정하지 않고 거부합니다. 키워드 검색에 안 걸려도 의미 검색이 찾아 주는 경우가 있으므로, 거부는 두 검색을 합친 결과로 판단합니다.
- **효과**: 238문항 88.0% → 93.9%, 근거 없음 문항의 거부 17/17 유지 [AI채점]. 규칙을 만들 때 본 문항이 섞인 세트라 실제보다 조금 높을 수 있습니다.

### 4. '-' 칸 규칙 (브로슈어 사양표)

- **무엇인가**: 브로슈어 사양표는 여러 모델을 한 표에 나란히 비교합니다. 그 기능이 없는 모델의 칸에는 값 대신 `-`가 적혀 있습니다.
  - 예: `팩스 | 모델 A: ○ | 모델 B: -` → 모델 B에는 팩스 기능이 없다는 뜻입니다.
- **문제**: AI가 `-`를 "정보 없음"으로 읽고 "확인할 수 없습니다"로 거부했습니다.
- **규칙**: "사양표 칸이 `-`이면 그 모델에는 그 기능이 없다고 답한다"는 한 문장을 지시문에 넣었습니다.
- **효과**: 81문항 89.5 → 93.8, 나빠진 문항 없음 [AI채점].

### 5. 토큰을 줄이는 방식: top-k와 budget

LLM에 근거를 얼마나 보낼지 정하는 방식은 보통 두 가지로 나눠 설명합니다.

| 방식 | 일반적인 뜻 | 장단점 |
|---|---|---|
| **top-k** | 개발자가 개수 k를 정해 두고, 검색 순위 상위 k개 조각을 그대로 보냅니다 | 간단합니다. 질문이 쉬워도 어려워도 똑같이 k개를 보내서, 쉬운 질문에는 토큰이 낭비되고 어려운 질문에는 부족할 수 있습니다 |
| **budget(예산)** | 보낼 양의 한도(토큰 수나 근거 수)를 먼저 정하고, 그 한도 안에서 가장 쓸모 있는 근거를 고릅니다 | 토큰을 예측하고 줄이기 쉽습니다. 고르는 규칙이 틀리면 정답 근거를 빼 버릴 수 있습니다 |

- **우리 팀의 budget**은 "토큰 수 한도"가 아니라 **질문 유형별 근거 개수 한도**입니다. 사양 질문 4개, 일반 질문 5개, 절차 질문 6개, 여러 모델 비교·복합 질문 8개입니다(`src/brag/official_pipeline.py`의 `_budget_context_indices`).
  - 검색 상위 3개는 항상 보냅니다.
  - 남은 자리는 질문한 모델의 근거, 비교할 짝 근거, 질문 낱말과 많이 겹치는 근거 순서로 채웁니다.
  - 지시문도 짧은 버전을 쓰고, AI는 질문당 보통 1번만 부릅니다.
- **비교한 결과**: 근거를 많이 보내는 standard 방식(top-k에 가까움)은 정확도 92.9%·토큰 979,495, budget은 85.8%·348,819였습니다(120문항) [AI채점]. 11/25 토큰 감점 공지 뒤 **budget을 골랐고**, 떨어진 정확도는 위 1~4번(자료와 답 규칙)으로 되찾았습니다.
- 공식 토큰 기록은 4.5만(11/23) → 14.8만(11/27)으로 늘었습니다 [포털]. 자료(2종 → 6종)와 규칙이 늘어난 시기와 겹치지만, 원인별로 나눠 재지는 않았습니다.

### 다음 팀에게 (제안)

- 용어(빠른 설정 가이드, 꼬리 붙이기, '-' 칸)는 **예시 한 줄**과 함께 설명해야 질의응답이 쉽습니다.
- top-k와 budget 중 무엇을 고를지는 **점수 규칙에 토큰 감점이 있는지**로 정하세요. 규칙이 바뀌면(우리 대회의 FINAL은 토큰 조정 없음) 판단도 다시 재야 합니다.
- budget을 쓴다면, 근거를 줄였을 때 **정답 근거가 빠지는지**를 처음 보는 문항으로 꼭 확인하세요.

## 추가 문서

- [START_HERE](docs/START_HERE.md) — 최신 시작 명령과 남은 작업
- [작업지시서](docs/TEAM_TASK_GUIDE.md) — 2026-11-20 작성 배경·용어·초기 계획(현재 작업은 START_HERE 우선)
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
