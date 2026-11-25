# 여기부터 읽으세요 (2026-11-23 기준)

PR #11 병합 기준 `main`에는 공개 DEV 개선과 Portal Preflight 기록까지 반영됩니다.
공식 제출용 Team Agent API v2는 로컬 계약·실호출과 임시 외부 Endpoint의 Portal
Preflight를 통과했습니다. 공식 제출은 아직 하지 않았습니다.

## 1. 지금 되는 것

| 단계 | 상태 | 증빙·위치 |
| --- | --- | --- |
| PDF 수집·SHA-256 확인 | ✅ | `scripts/fetch_sources.py`, `data/manifest/` |
| PDF → 청크 4,068개 | ✅ v0.3 | PyMuPDF 1.26.7, `src/brag/ingest.py` |
| 모델 적용 범위·표·각주 | ✅ 핵심 표본 | PR #6, `docs/ingest_sample_check.md` |
| BM25 / A Vector / B Hybrid / C 재정렬 | ✅ | 기본 C + 쿼리 리라이트 |
| 생성 모델 비교 | ✅ 내부 실행 | gpt-6-luna vs Qwen2.5-3B, 같은 근거·프롬프트 |
| Streamlit | ✅ 로컬 | 답변·근거·모델·토큰·비용 비교 |
| Team Agent API v2 | ✅ PR #11 병합 기준 | `/health`, `/agent/invoke`, Portal Preflight 전체 PASS |
| 평가·채점 | ✅ 공개 DEV 로컬 | 공식 API v2 10/10, P95 2.63초. Hidden 점수 보장 아님 |

내부 50문항 생성 비교 초안:

- `gpt-6-luna`: Answer 87.0%, Evidence 95.3%, P95 3.56초
- Qwen2.5-3B: Answer 54.0%, Evidence 67.4%, P95 6.43초
- Answer/Evidence 점수는 Claude 채점 초안이므로 사람이 확인하기 전에는 확정값이 아닙니다.

검색 별도 시험용 40문항에서는 B Hybrid 77.8%, C 재정렬 75.0%였습니다. 최종 검색
구성은 공개 DEV와 개선 실험 뒤 정합니다.

## 2. 공통 설치·재현

```powershell
git pull
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r requirements-ml.txt
python scripts/fetch_sources.py --verify
python scripts/build_chunks.py
python scripts/build_index.py
python -m unittest discover -s tests -v
```

- NVIDIA GPU가 없으면 PyTorch 설치 주소의 `cu128`을 `cpu`로 바꿉니다.
- PDF 원문·청크·색인·`.env`·API 키는 커밋하지 않습니다.
- Windows 보안 정책이 PyMuPDF DLL을 막으면 정책을 우회하지 말고 검증된 Docker/Linux
  환경에서 청크를 만듭니다.
  - 2026-11-25 조영우 PC 실측(Claude): 1.26.7은 막혔지만 **1.28.2는 허용**됐고, 청크 4,066개(팀 4,068개)에
    전체 테스트 266개가 통과했다. **2.1은 쓰지 않는다.** 표의 하이픈·소수점을 깨뜨려(`DCP L2605DW`, `1 .7`)
    적용 모델 인식이 틀리고 테스트 2개가 실패한다.
- 재실행 뒤 환경·PDF 일치 여부·테스트 수를 `AI_WORKLOG.md` 맨 아래에 기록합니다.

## 3. 현재 담당과 다음 작업

### 안중섭 — 데이터

1. 사양표 ADF 행의 적용 모델을 원문과 대조합니다.
2. PyMuPDF 1.26.7에서 청크 4,068개가 재현되는지 한 번 더 확인합니다.
3. 데이터 변경이 생기면 검색 결과 영향과 테스트를 함께 기록합니다.

### 양성용 — 검색·공식 API 통합

1. `codex/api-v2`를 최신 `main`과 통합하고 테스트·문서를 갱신해 PR을 엽니다.
2. 공개 DEV 질문이 확보되면 B와 C를 같은 문항 ID·순서로 비교합니다.
3. Answer Accuracy → Evidence Accuracy → P95 순으로 최종 구성을 판단합니다.
4. ADF 교차 모델 오답과 검색 누락을 개선 전후 지표로 남깁니다.

### 장충만 — 생성·화면

1. gpt-6-luna·Qwen 채점 초안을 사람이 확인합니다.
2. ‘미지원’이 정답인 질문의 부당 거부를 줄이도록 프롬프트를 개선하고 재측정합니다.
3. Streamlit이 공식 API 경로와 내부 비교 경로를 혼동하지 않게 표시합니다.

### 조영우 — 평가·재현·통합

1. 공개 DEV 10문항 개선 결과와 최종 지표를 다른 팀원이 재실행·검증합니다.
2. 최종 `main` SHA와 실제 실행 중 코드를 일치시키고 외부 연결을 다시 확인합니다.
3. 11월 24일 09:00 KST 이후 Portal Preflight를 다시 실행하고, 공식 제출은 별도로 승인받아 진행합니다.

## 4. 작업 규칙

1. 작업 전 `AGENTS.md`, `AI_WORKLOG.md`, `git status`, 최근 커밋을 확인합니다.
2. 브랜치 → PR → 다른 팀원 리뷰 → 병합 순서를 지킵니다.
3. 실험은 질문 ID·순서·검색 근거·프롬프트를 맞춘 뒤 비교합니다.
4. 정확도 초안과 사람이 확인한 확정값을 구분합니다.
5. 상세 답변·원문 로그는 `runs/`에만 두고, `reports/`에는 문항 ID·페이지·점수·요약만 둡니다.
6. 포털 설정 변경·Preflight 재실행·공식 제출은 명시적 승인 뒤에만 수행합니다.

## 5. 아직 확인할 것

- 전체 DEV 실행 예산
- ADF 사양 행 적용 범위
- 임시 터널을 계속 쓸지 고정 Endpoint로 바꿀지
- 사람 채점 완료 지표와 최종 `main` 40자리 SHA

세부 요구사항은 [requirements_checklist.md](requirements_checklist.md), 데이터 형식은
[data_contract.md](data_contract.md), API 실행은 [team_agent_api_v2.md](team_agent_api_v2.md)를 봅니다.
