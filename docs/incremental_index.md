# 증분 색인 생성·재사용·독립 의미 검색 확인

운영 검색 설정이나 서버를 바꾸지 않고 기존 설명서 벡터를 보존하면서 가이드·브로슈어 파일의 벡터만 추가한다. 설정은 `configs/incremental_index.yaml`이다. 개별 문서 수정·삭제를 관리하는 기능은 이번 범위에 포함하지 않는다.

## 실행

프로젝트 폴더에서 `.venv` Python으로 실행한다. `--check-only`는 API를 호출하지 않고 준비 상태만 확인한다.

```powershell
.\.venv\Scripts\python.exe -B scripts/build_incremental_index.py --check-only
```

추가 벡터를 생성하고 공개 개발 질문의 의미 검색을 비교하려면 아래를 실행한다. 이 명령은 기존 `.env`의 자격 정보를 사용하며 임베딩 API 비용이 발생할 수 있다. 생성 모델은 호출하지 않는다.

```powershell
.\.venv\Scripts\python.exe -B scripts/build_incremental_index.py --with-retrieval-check
```

기본 입력은 설명서(생성 금지·재사용만), 가이드, 브로슈어 청크 파일 3개다. 조각 개수는 데이터 스냅샷마다 다를 수 있으므로(예: 작성 PC 4,278개, 다른 PC 4,276개) 고정 개수로 합격을 판단하지 않는다. 합격 조건은 아래 "합격 조건"을 따른다. 파일이 이미 있으면 ID 순서·행 수·차원·유효값·정규화를 검사하고 재사용한다. 손상·불완전 저장본은 자동 덮어쓰지 않는다. 청크가 바뀌면 파일 해시도 달라져 다른 저장본을 사용한다.

새 파일은 임시 파일 검증 후 공개한다. 같은 증분 도구의 중복 실행은 파일 잠금으로 막는다. 기존 `build_official_index.py` 등 다른 생성기는 이 잠금을 따르지 않으므로 동일 저장본을 동시에 만들지 않도록 담당 범위를 맞춘다. 중단으로 남은 lock은 실행 프로세스가 없는지 확인한 뒤 처리하며 자동 삭제하지 않는다.

## 다른 PC에서 재현하기 (검색 검증 `scripts/validate_retrieval.py`)

설정은 `configs/retrieval_validation.yaml`이다. 아래 1~3단계는 API를 호출하지 않는다.

**준비물(Git에 없음, 각 PC에 직접 둔다)**

| 경로 | 내용 |
|---|---|
| `data/raw/*.pdf` | 설명서·빠른 설정 가이드·브로슈어 원본(`configs/sources.yaml`·`configs/brochures.yaml`의 `local_path`) |
| `data/processed/chunks.jsonl`·`companion_chunks.jsonl`·`brochure_chunks.jsonl` | 청크 3종 |
| `indexes/openai_text-embedding-3-small_<청크 해시 16자>.npy`·`.npy.ids.json` | 청크 파일마다 하나씩인 문서 벡터 저장본 |
| `indexes/query_embeddings_validation.sqlite3`·`query_embeddings_incremental.sqlite3` | 질의 벡터 캐시. 없으면 비교가 `partial_missing_query_vectors`로 끝난다(4단계 참고) |
| Python 패키지 | `.venv`에 `pymupdf`(새 개발 질문 PDF 대조용) |

**1. 보호 스냅샷 만들기 (비교 직전에 한 번)**

```powershell
.\.venv\Scripts\python.exe -B scripts/validate_retrieval.py --write-protected-snapshot
```

`protected_files.include`의 파일(소스·설정·원본 PDF·설명서 청크·기존 색인)의 SHA-256을 `runs/1127_retrieval_environment/protected_before.json`에 쓴다. 검증 도구 자신과 그 설정은 넣지 않는다. 정상 출력 예시(개수는 PC마다 다르다):

```text
{"path": "runs/1127_retrieval_environment/protected_before.json", "count": 62, "groups": {"app": 3, "configs": 7, "data": 9, "indexes": 8, "scripts": 12, "src": 23}}
```

이미 있으면 덮어쓰지 않고 끝난다(코드 1). 지금 상태로 다시 만들려면 `--force`를 함께 쓴다. 스냅샷 없이 2단계 이상을 실행하면 이 명령을 안내하는 오류가 나오고 보고서에 `audit_status: "error"`로 남는다.

**2. API 없는 검사 (색인·메타데이터·보호 파일·새 개발 질문 PDF 대조)**

```powershell
.\.venv\Scripts\python.exe -B scripts/validate_retrieval.py --audit-only
```

정상 출력 예시와 종료 코드 0:

```text
{"report": "runs/1127_retrieval_validation/audit_<시각>.json", "audit_status": "pass", "comparison_status": null, "summaries": null}
```

결과는 `runs/1127_retrieval_validation/latest_audit.json`에도 쓴다. 검사 도중 예외(색인 ID 순서·행렬 불일치, 저장본 짝 누락, 스냅샷 누락 등)가 나도 `status: "error"`와 오류 종류를 보고서에 남기고 코드 1로 끝난다. 이전의 성공 결과가 `latest*.json`에 남아 통과로 보이는 일은 없다.

**3. 검색 비교 (저장된 질의 벡터만 사용, API 없음)**

```powershell
.\.venv\Scripts\python.exe -B scripts/validate_retrieval.py
```

질의 벡터 캐시에 모든 질의가 있으면 `comparison_status: "complete"`, 코드 0이다. 문서·질의 벡터는 모두 저장본만 쓴다. 브로슈어 꼬리 병합 경로(`_vector_brochures`)도 저장본으로 바꿔 끼우므로 `OPENAI_API_KEY`가 없어도 끝까지 돈다. 결과는 `runs/1127_retrieval_validation/latest.json`이다.

**4. (선택) 없는 질의 벡터만 만들기 — 임베딩 비용 발생**

```powershell
.\.venv\Scripts\python.exe -B scripts/validate_retrieval.py --allow-embedding
```

`.env`의 키를 읽어 캐시에 없는 질의만 임베딩한다. 생성 모델은 호출하지 않는다.

### 합격 조건 (고정 개수 대신 해시·순서·파일별 개수)

`latest_audit.json`의 `audit`에서 다음을 모두 만족하면 통과(`status: "pass"`)다.

- `shards[*].status`가 모두 `reused`다. 저장본의 청크 파일 해시(`chunks_sha256`)·ID 순서(`ids_sha256`)·행 수·차원·정규화가 지금 청크 파일과 맞는다는 뜻이다.
- `metadata_errors`·`duplicate_ids`가 비어 있다.
- `protected_changed`가 비어 있다. 1단계 이후 보호 파일이 바뀌거나 없어지지 않았다는 뜻이다.

`count`·`documents`(파일별 조각 수)는 데이터 스냅샷을 구분하는 기록용이다. 다른 PC와 비교할 때는 개수보다 `chunks_sha256`이 같은지 먼저 본다.

## 파일과 버전 기록

- 기존 공식 로더가 읽는 이름과 같은 `.npy` 및 `.npy.ids.json`을 쓴다. 기존 검색 코드는 수정하지 않는다.
- 새 저장본에는 `.npy.meta.json`을 더한다. 형식 `incremental-index-v1`, 모델·차원·정규화·청크 파일 해시·청커/문서 버전·문서별 개수·색인 및 ID 파일 해시·행렬 형태를 기록한다. 원문 본문은 넣지 않는다.
- 예전 저장본에 meta가 없으면 파일명·ID·구조를 검증해 재사용하고 `legacy_filename_and_structure_only`라고 표시한다. 이 검사는 과거 공급자 모델 이력까지 증명하지 않는다. 기존 파일에 meta를 소급해서 쓰지 않는다.
- 생성 실행의 `build.json`과 시도별 파일은 `runs/1127_incremental_index/`에 남는다. API 실패도 타입·호출 기록과 함께 보존하며 실패 메시지의 비밀값을 출력하지 않는다. 사용량을 받지 못하면 미기록으로 남기고 과금 0으로 해석하지 않는다.
- 생성 단계가 실패하면 질의 비교는 실행하지 않는다. `--check-only`의 `missing`은 실제 생성 완료가 아니다.

## 회귀 비교 범위와 한계

DEV10·extended50·fresh30·B26 20개, 총 110개의 이미 사용한 개발 질문을 설정에 고정했다. 독립 확인 세트는 읽지 않는다. 질의 벡터는 모델·차원·정규화를 구분한 캐시를 사용하고 두 구성에 똑같이 전달한다.

기본 구성은 설명서+가이드 4종, 추가 구성은 브로슈어 포함 6종이다. 동일한 공식 읽기 뷰를 쓰고 원 질문만 의미 검색한다. BM25·RRF·재정렬·생성·문맥 조립은 호출하지 않는다. 브로슈어 적용 문서와 대상 모델 선택 규칙은 현재 프로젝트 코드를 따른다.

비교 결과는 후보 ID·순위·점수, 생성 전 Hit@5·MRR@5(첫 정답 순위 역수 평균), 정답 라벨 쪽 회수율, 라벨 문서 동시 회수, 검색 시간과 기존 질문 Hit@5 하락 ID다. `gold_evidence`의 모든 페이지가 필수라는 뜻은 아니므로 쪽·문서 지표는 진단용이다. 6종에서 근거 없음 라벨이 달라지는 문항은 별도 검토해야 한다. 이 값은 공식 답변 정확도·사실별 완전성 점수가 아니다.

검색 시간은 메모리에 올라온 벡터의 순위 계산 시간이다. 전체 실행 시간·임베딩 사용량은 별도 기록한다. 새 자료 추가로 순위가 달라지는 것은 정상일 수 있으며, 하락 ID를 검토하고 근거 누락·잘못된 모델 유입을 확인한 뒤 적용 여부를 결정한다.

임베딩 실패·색인 누락 상태에서는 비교 점수를 만들지 않는다. 이 문서의 명령은 서버 재시작·공식 제출·운영 스위치 전환을 수행하지 않는다.
