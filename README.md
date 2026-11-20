# Brother RAG Agent — 만팀

Brother 프린터·복합기 10개 모델의 기술지원 질문에, 한국어 공식 PDF 2종에서 **해당 모델의 근거와 페이지**를 찾아 답하는 RAG Agent.
자료로 확인할 수 없는 질문에는 근거가 없다고 알린다.

- 팀원: 안중섭, 조영우, 양성용, 장충만
- 제출: 2026-11-27
- 상태: **초기 설정 단계** — 아직 실행 가능한 RAG 파이프라인은 없다. 진행 상황은 [`AI_WORKLOG.md`](AI_WORKLOG.md) 참고.

## 대상 모델과 자료

| 공통 PDF | 대상 모델 |
| --- | --- |
| 잉크젯 (466쪽) | DCP-T530DW, DCP-T730DW, DCP-T830DW, DCP-T835DW, MFC-T930DW |
| 흑백 레이저 (633쪽) | HL-L2464DW, DCP-L2605DW, DCP-L2640DW, MFC-L2805DW, MFC-L2885DW |

공식 URL은 [`configs/sources.yaml`](configs/sources.yaml)에 있다. **PDF 원문과 정제 결과·색인은 저장소에 올리지 않는다.**
각자 아래 명령으로 내려받고, 해시가 팀 기록과 같은지 확인한다.

## 빠른 시작 (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/fetch_sources.py --check-only   # 서버의 파일 크기·수정일만 확인 (다운로드 안 함)
python scripts/fetch_sources.py                # data/raw/ 에 PDF 저장 + 해시·쪽수 기록
```

`fetch_sources.py`는 `data/manifest/sources_manifest.json`에 URL·SHA-256·크기·쪽수·수집 일시를 남긴다. 이 파일은 커밋한다(원문 내용은 들어 있지 않음).

## 폴더 구조 (계획)

```
configs/        자료 목록, 검색·생성 설정 (YAML)
scripts/        실행 스크립트 (수집, 색인, 평가)
src/brag/       파이프라인 코드 (파싱 → 청킹 → 검색 A/B/C → 생성 → 로그)
eval/           평가 질문 형식 예시, 공개 개발 질문 / eval/private/ 는 무시됨
docs/           요구사항 대조표, 일정·역할, 데이터 규약, 논문 메모
data/raw/       PDF 원문 (무시됨)      data/processed/  추출·청크 (무시됨)
indexes/        벡터·BM25 색인 (무시됨) runs/            원문이 담긴 실행 로그 (무시됨)
```

## 문서

- [`docs/TEAM_TASK_GUIDE.md`](docs/TEAM_TASK_GUIDE.md) — **팀원별 작업지시서** (시작 명령, 용어 풀이, 담당별 할 일, 일정)
- [`docs/requirements_checklist.md`](docs/requirements_checklist.md) — 발제문 필수 요구사항과 현재 상태 대조
- [`docs/plan_and_roles.md`](docs/plan_and_roles.md) — 역할 분담 제안, 11/27까지 일정, 부재 중 결정 규칙
- [`docs/data_contract.md`](docs/data_contract.md) — 청크 메타데이터, ID 규칙, 검색·생성 로그 형식
- [`docs/research_notes.md`](docs/research_notes.md) — 참고 논문과 설계에 주는 시사점
- [`AGENTS.md`](AGENTS.md) — 사람·AI 공통 작업 규칙

## 재현 정보 (작성 예정)

최종 버전 태그, 의존성 고정 버전, 사용한 임베딩·재정렬·생성 모델과 버전, 실행 명령, 산출물 위치를 제출 전에 이 절에 채운다.
