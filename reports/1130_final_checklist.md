# 11/30(월) 최종 제출 체크리스트 — 만팀

작성: 2026-11-29, Claude (조영우 요청). PR 로 공유, 최종 제출(11/30 13:00) 뒤 머지.
제출은 **1회**, 마감 **13:00 KST**. 발표 준비 14:00, 발표 14:30.

## 0. 팀 합의 (일요일 밤까지)
- [ ] 제출 커밋: `origin/main` **`f73e87e`** (`f73e87eece534fb811edfad593e245a4a716f5c8`, PR #69 머지)
- [ ] 월요일 13:00까지 **main 에 아무것도 머지하지 않기** (문서 PR 포함)
- [ ] 제출 담당: 안중섭(서버 PC). 확인 담당: 조영우(체크 결과 기록)
- [ ] 목표 제출 시각: **11:30** (문제가 생겨도 1시간 30분 여유)

## 1. 서버 PC 코드 확인 (안중섭)
```powershell
git fetch
git checkout main
git pull
git status          # 바뀐 파일 없이 깨끗해야 함
git log -1 --format=%H   # f73e87eece534fb811edfad593e245a4a716f5c8
```

## 2. 데이터·색인 확인
```powershell
(Get-FileHash data\processed\brochure_chunks.jsonl -Algorithm SHA256).Hash
# 6544DE73003836F2FE404151ADD1868DAD411C155A02810D16314F4EE84AC667 (158행)
```
- 없거나 다르면: `python scripts/build_brochure_chunks.py` → `python scripts/build_official_index.py` ('브로슈어 포함' 줄 확인)
- `data\processed\companion_chunks.jsonl`(가이드)도 있어야 서버가 시작함

## 3. 환경 변수·키
```powershell
$env:BRAG_OFFICIAL_RETRIEVAL    # 비어 있어야 함 (실험용 덮어쓰기)
$env:BRAG_OFFICIAL_GENERATION   # 비어 있어야 함
```
- `.env` 에 `OPENAI_API_KEY` 가 있는지만 확인 (값은 화면에 띄우지 않기)

## 4. 질문 임베딩 캐시 정리 (권장)
- `indexes\query_embeddings.sqlite3` 가 있으면 **지우고 시작** (제안)
  - 이유: #68 테스트 수정 전에 테스트를 돌린 PC 에는 가짜 벡터가 들어갈 수 있었음(이 PC 에서 실제로 2개 발견). 지우면 첫 질문마다 임베딩을 새로 부를 뿐 답은 같은 방식으로 만들어짐.

## 5. 테스트
```powershell
python -B -m unittest discover -s tests
```
- 기대: `OK` (조영우 PC `f73e87e` 기준 731개). PyMuPDF 가 없는 PC 는 불러오기 오류 3개가 날 수 있음(ingest 계열, 기존과 같음)

## 6. 서버 다시 켜기
```powershell
python -m uvicorn app.team_agent_api:app --host 0.0.0.0 --port 8001
Invoke-RestMethod http://127.0.0.1:8001/health
```
- 외부 주소(터널) 가 바뀌었으면 포털 Endpoint 주소도 바꾸기
- 시작 로그에 `BRAG_OFFICIAL_... 덮어썼습니다` 경고가 **없어야** 함

## 7. 포털
- [ ] Preflight **전체 PASS**
- [ ] 공식 제출 1회
- [ ] 기록: 제출 시각, 서버 `git log -1`, 서버 재시작 시각, 환경 변수 확인 결과, Endpoint 주소 → `AI_WORKLOG.md`

## 8. 제출 뒤
- 결과가 나올 때까지 서버를 끄거나 코드를 바꾸지 않기
- 점수 화면 캡처(발표 자료용)

## 문제가 생기면
| 증상 | 할 일 |
|---|---|
| 서버가 시작하다 멈춤 | 2번(조각 파일·색인) 다시 확인 |
| Preflight 실패 | `/health` 로컬 확인 → 터널 주소·방화벽 확인 |
| 임베딩 429(요청 한도) | #65·#69 로 한 번 다시 부르고 키워드 검색으로 이어감. 반복되면 잠시 뒤 다시 |
| 12:30까지 해결 안 됨 | 팀 채팅에 바로 알리기. 마지막으로 정상이던 상태(같은 커밋)로 다시 켜기 |

## 하지 않을 것
- main 머지, 설정 파일 수정, 실험 브랜치 체크아웃
- 서버 PC 에서 `exp/*` 브랜치나 stash 적용
- 제출 직전 "작은 수정" (11/29 실험 3개 모두 이득 없음 확인)

## 아직 모르는 것 (확인하면 좋음)
- Day-5 2차 제출 결과와 그때 서버 커밋 (11/29 포털이 열리지 않아 미확인)
- 11/26 2차 하락 원인 (서버 로그 미수령)
