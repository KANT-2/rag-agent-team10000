# 데이터 규약 (초안 v0.7)

- v0.7 (2026-11-25, Claude · 안중섭 요청): 빠른 설정 가이드 2종(공지 #714)의 조각 형식을 2.1절에 추가했다. 가이드 조각은 별도 파일(`companion_chunks.jsonl`)에 두고, 설명서 조각 파일과 그 형식은 바꾸지 않았다.
- v0.6 (2026-11-24): 생성 근거와 원본 청크 인용 규약을 명시했다.

- v0.2 (2026-11-20, Claude): `관련 모델:` 줄이 없는 절을 전 모델 적용으로 단정하지 않는다. `unresolved`(미확인) 값을 추가했다(근거: 0절 실측, `docs/TEAM_TASK_GUIDE.md` 검증 기록).
- v0.3 (2026-11-20, Claude): 조각 v0.1(`src/brag/ingest.py`) 구현에 맞춰 2절을 실제 출력 형식으로 고쳤다. `models_source` 값에 `model_group`, `table_cell_models`를 추가했다. 필드 `page_pdf_end`, `section_title`, `mentioned_models`, `excluded_reason`, `cells`를 추가했다.
- v0.4 (2026-11-20, Codex · 안중섭 요청): 청커 v0.3의 `subsection_scope`를 추가했다. 소제목 직후의 기능 지원 안내가 소절의 본문과 표 행에 적용된다.
- v0.5 (2026-11-23, Codex · 안중섭 요청): 청커 v0.4부터 일반 사양의 ADF 행에 모델 목록이 없으면 같은 PDF의 ADF 사용 절에서 관련 모델을 가져온다.
- 청커 v0.5는 각 문서의 `target_models`를 독립적으로 읽고 모델 그룹의 빈 교집합에도 제외 사유를 기록한다. 청크가 0개인 문서는 빌드 실패로 처리한다.

데이터·검색·생성·평가 담당이 서로 기다리지 않고 동시에 작업할 수 있도록 형식을 먼저 정한다.
PDF를 실제로 열어본 뒤 데이터 담당이 수정한다. 바꿀 때는 버전을 올리고 PR에 이유를 적는다.

## 0. PDF 구조 조사 결과 (2026-11-20, Claude 실측 — PyMuPDF 텍스트 기준)

| 항목 | 잉크젯 (`inkjet_ko`) | 레이저 (`laser_ko`) |
| --- | --- | --- |
| 쪽수 | 466 (발제문과 일치) | 633 (발제문과 일치) |
| 표지 모델 | 9개 — 범위 밖 4개: DCP-T535DW, DCP-T536DW, DCP-T735DW, MFC-T935DW | 12개 — 범위 밖 7개: HL-L2480DW, DCP-L2680DW, MFC-L2800DW, MFC-L2820DW, MFC-L2880DW, MFC-L2880DWXL, MFC-L2920DW |
| `관련 모델:` 줄이 있는 쪽 | 126쪽 | 226쪽 |
| `~모델만 해당` 표현이 있는 쪽 | 8쪽 | 13쪽 |
| 텍스트 없는(이미지) 쪽 | 0 → OCR 불필요 | 0 |
| PyMuPDF가 표를 찾은 쪽 | 113쪽 | 209쪽 |
| 인쇄 쪽 번호(page label) | C1, i, v … 이후 숫자. 예: PDF 51쪽 = 인쇄 45쪽 | 예: PDF 51쪽 = 인쇄 44쪽 |

관찰한 형식과 처리 방향(제안):
- 각 절 첫머리에 `Home > 장 > 절 > …` 경로(브레드크럼)와 제목이 있다 → `section_path`로 사용.
- 제목 바로 아래 `관련 모델: A/B/C` 줄이 있으면 그 절은 해당 모델에만 적용된다. **목록이 다음 줄로 넘어가는 경우가 있다**(레이저: 이 줄이 있는 226쪽 중 165쪽, 잉크젯: 126쪽 중 3쪽).
- 이 줄이 **없는** 쪽이라도 전 모델 적용으로 단정하지 않는다. 실측 결과 이 줄이 없는 쪽 중 잉크젯 58쪽·레이저 53쪽의 본문에 특정 모델명이 있었고, 기능 한정 표현은 잉크젯 13쪽·레이저 24쪽에 있었다. 본문에 모델명·기능 한정 표현이 없으면 `document_default`, 있는데 모델 단위로 나누지 못했으면 `unresolved`(미확인)로 표시하고 원문 대조 목록에 올린다.
- 앞부분 "중요 참고"에는 "별도로 지정되지 않은 경우 특정 모델의 LCD 메시지가 사용된다"는 안내가 있다. 화면 메시지 예시는 대표 모델 기준일 수 있다는 점을 답변 시 고려한다.
- 범위 밖 모델은 `applicable_models`에서 뺀다. 그 결과 목록이 비면 그 절은 대상 모델에 해당하지 않는다는 뜻이다. 이런 절도 "이 모델에는 없는 기능" 질문의 근거가 되므로 버리지 말고 `applicable_models: []`, `excluded_reason: out_of_scope_models_only`로 따로 표시한다.
- 절 안에서 `• DCP-T730DW/DCP-T735DW 210 - 355.6mm`처럼 **모델별 값이 나열**되는 경우가 있다 → 이런 블록은 모델 줄 단위로 나눠야 교차 모델 오답을 막을 수 있다.
- `(ADF 모델만 해당)`, `(특정 모델만 해당)`, `(무선 모델의 경우)`처럼 **모델명 대신 기능으로 한정**하는 표현이 있다 → "ADF 탑재 모델" 같은 기능→모델 표를 데이터 담당이 PDF 사양 절에서 만들어야 한다(미작성).
- 답변 인용은 `page_pdf`(PDF 쪽)와 `page_label`(인쇄 쪽)을 함께 표기하는 것을 제안한다.

## 1. ID 규칙

| ID | 형식 | 예 |
| --- | --- | --- |
| document_id | `inkjet_ko`, `laser_ko` (사용자 설명서), `inkjet_qsg_ko`, `laser_qsg_ko` (빠른 설정 가이드) — `configs/sources.yaml` | `laser_ko` |
| 공식 문서 ID | 대회 제출 근거에 쓰는 이름 (`sources.yaml` 의 `official_document_id`) | `MAN-LASER-CVL2508`, `QSG-INKJET-CVT830` |
| chunk_id | `{document_id}:p{PDF쪽:04d}:{순번:03d}` | `laser_ko:p0123:002` |
| 표 행 청크 | 일반 청크와 같은 규칙, `chunk_type: table_row` | `inkjet_ko:p0041:005` |

- **쪽 번호 기준**: `page_pdf`는 PDF 뷰어의 1부터 세는 쪽 번호. 인쇄된 쪽 번호가 다르면 `page_label`에 따로 저장한다. 답변 인용에는 `page_pdf`를 쓰고, 인용 기준을 README에 명시한다(발제문 요구).
- 같은 파서·설정이면 같은 chunk_id가 나와야 한다(재현성). 파싱 규칙이 바뀌면 `chunker_version`을 올린다.

## 2. 청크 레코드 (`data/processed/chunks.jsonl`, 커밋 안 함)

만드는 방법: `python scripts/build_chunks.py` (설정 `configs/ingest.yaml`, 코드 `src/brag/ingest.py`).
2026-11-20 v0.1 결과는 잉크젯 1,411개, 레이저 2,565개다. 실행 시간은 PC에서 약 20초다.

```json
{
  "chunk_id": "laser_ko:p0627:005",
  "document_id": "laser_ko",
  "document_type": "user_manual_pdf",
  "title": "Brother 온라인 사용자 설명서 (흑백 레이저 공통 PDF)",
  "source_url": "https://support.brother.com/...",
  "version": "Thu, 26 Oct 2023 21:28:07 GMT (서버 Last-Modified)",
  "collected_at": "2026-11-20T09:58:56+09:00",
  "chunker_version": "0.1",
  "page_pdf": 627, "page_pdf_end": 627, "page_label": "620",
  "section_path": ["부록", "사양"], "section_title": "사양", "subsection": "프린터 사양 (v0.2부터, 절 안 소제목)",
  "chunk_type": "text | table_row",
  "applicable_models": ["DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"],
  "models_source": "model_group | section_related_models | table_cell_models | adf_usage_section | subsection_scope | unresolved | document_default",
  "mentioned_models": ["조각 본문에 나온 대상 모델"],
  "excluded_reason": "out_of_scope_models_only (대상 모델이 하나도 없을 때만)",
  "text": "절 제목 [모델 그룹]\n본문 또는 '머리글: 값 | 머리글: 값' (표 행) + 각주",
  "footnotes": ["주1) 표 행에 연결된 각주"],
  "cells": {"머리글": "값"}
}
```

**적용 모델 규칙** (위에서부터 먼저 맞는 것을 적용)

| models_source | 언제 | applicable_models |
| --- | --- | --- |
| `table_cell_models` | 표 행에 `(A/B/C)` 모델 목록이 정확히 하나 있음 (사양표의 LAN·ADF·에뮬레이션 행 등) | 그 목록 ∩ 상위 적용 모델 ∩ 대상 모델 |
| `adf_usage_section` | 일반 사양의 ADF 행에 모델 목록이 없고 같은 PDF에 관련 모델이 명시된 ADF 사용 절이 하나 있음 | ADF 사용 절의 관련 모델 ∩ 상위 적용 모델 ∩ 대상 모델 |
| `subsection_scope` | 소제목 직후의 첫 본문에 명시적인 기능 지원 모델 목록이 있음 (잉크젯 PDF 460쪽 팩스 및 461쪽 USB 플래시 드라이브 사양) | 그 목록 ∩ 상위 적용 모델 ∩ 대상 모델 |
| `model_group` | 절 안의 모델 목록 소제목 아래 (오류 표, 드럼 재설정 등) | 그룹 ∩ 대상 모델 |
| `section_related_models` | 절에 `관련 모델:` 줄이 있음 (두 줄 이어짐 처리) | 관련 모델 ∩ 대상 모델 |
| `unresolved` | 표시는 없는데 본문에 모델명·"○○ 모델만 해당"이 있음 | 문서의 대상 모델 전체 (단정 아님) |
| `document_default` | 표시도 언급도 없음 | 문서의 대상 모델 전체 |

- `applicable_models`는 **대상 10개 모델만** 담는다. 교집합이 비면 `[]` + `excluded_reason`이다. 이런 조각은 "이 모델에는 없는 기능" 질문의 근거라서 지우지 않는다.
- `subsection_scope`는 다음 절, 소제목 또는 모델 그룹에서 초기화한다. 본문 중간의 모델 언급은 기존 규칙으로 처리한다.
- 읽을 때 보정(2026-11-26, Claude · 조영우 요청): 소절 첫 본문이 모델 이름 대신 묶음으로 쓴 안내("이 기능은 MFC 모델에서 사용할 수 있습니다.", 레이저 PDF 625쪽 팩스 사양)이면, 공식 파이프라인이 청크를 읽을 때(`support_scope.apply_family_scope_notes`) 같은 문서·절 경로·소절이 이어지는 동안의 `document_default`·`unresolved` 행을 그 묶음 대상 모델로 바꾸고 `models_source=subsection_scope`로 둔다. `table_cell_models` 행은 그 목록 ∩ 묶음 모델이다. 바꾼 청크에는 `scope_patch: "family_note"`가 붙는다. `chunks.jsonl`과 임베딩 저장본은 바뀌지 않는다(현재 해당 소절은 레이저 팩스 사양 하나, 19개 청크).
- 읽을 때 보정 2(2026-11-26, Claude · 조영우 요청, 스위치 `retrieval.context_feature_note_scope`, 기본값 false = 끔): `document_default`·`unresolved` 표 행의 행 이름 칸(마지막 값 칸을 뺀 칸)이 각주 번호(' N')로 끝나고 그 행 글에 같은 번호의 `주N) <X> 모델(에)만 해당` 줄이 있으면, 공식 파이프라인이 청크를 읽을 때(`support_scope.apply_feature_note_scope`, 위 `family_note` 보정 다음) 그 행의 `applicable_models`를 지금 목록 ∩ (같은 문서에서 `section_title`에 X가 든 `section_related_models` 청크들의 관련 모델 합집합)으로 좁히고 `models_source=subsection_scope`(원문 명시 범위로 다룸), `scope_patch: "feature_note"`, `models_source_page_pdf`(범위를 가져온 절의 첫 쪽)를 붙인다. X는 각주에서 읽고 정해 둔 이름은 없다. 그런 절이 없거나 좁힌 목록이 비면 그대로 둔다. `chunks.jsonl`과 임베딩 저장본은 바뀌지 않는다(현재 해당 행은 레이저 PDF 624쪽 문서 크기 사양 2개 청크). 이 행에 근거가 걸리면 '모델 목록에 없음' 표시의 행 이름은 값 칸을 뺀 행 이름 칸 전부(각주 번호 뺌)다. 사양 행 바로 답하기(`generation.spec_row_first`)와 거부된 사양 구제도 좁힌 목록을 쓴다(`spec_intent_terms`에 걸리는 사양 질문일 때만. 2026-11-26 실측한 이 행의 폭·길이 질문 표현 12가지는 걸리지 않았다). X가 든 절이 그 기능의 하위 기능만 다루면 범위가 너무 좁아질 수 있으므로, 청크를 다시 만들면 켜기 전에 바뀌는 행을 다시 센다.
- `models_source_page_pdf`는 `adf_usage_section` 청크와 위 `feature_note` 보정 청크에만 기록한다. 잉크젯 PDF 458쪽 사양의 모델 범위는 PDF 64쪽에서 가져온다. 청크 본문을 인용할 때는 기존 `page_pdf`를 사용한다.
- **검색·답변 담당 주의**: "X 모델에서 ○○ 되나요?" 질문은 **X가 빠진 조각이 '안 된다'의 근거**다.
  - 예: ADF 절의 관련 모델에 DCP-T530DW가 없다.
  - 모델 필터로 엄격히 거르면 이 근거가 사라진다. 모델 일치는 가산점으로 쓰고, 생성 단계에 `applicable_models`를 함께 보여 준다.
- 표는 행 하나가 조각 하나다. 머리글이 있으면 각 행에 반복한다. 병합된 빈 칸은 위 행 값으로 채운다. 행의 각주 번호는 **바로 아래 각주**(같은 표)에 연결한다.
- v0.1 한계
  - 표 칸이 쪽 경계에서 잘리면 값 일부가 다음 행으로 넘어갈 수 있다.
  - 모델별 값 나열(`• (A) 값 • (B) 값`)은 나누지 않고 `unresolved` + `mentioned_models`로 둔다.
  - 그림 속 글자는 추출되지 않는다.

### 2.1 빠른 설정 가이드 조각 (`data/processed/companion_chunks.jsonl`, 커밋 안 함)

대상: `configs/sources.yaml` 에서 `companion_of` 가 있는 문서 2종(잉크젯 7쪽, 레이저 2쪽 — 공지 #714, BROTHER10-PUBLIC-v2).
만드는 방법: `python scripts/build_chunks.py --companions-only` (기본 실행도 PDF 가 있으면 함께 만든다). 코드 `src/brag/ingest.py` 의
`build_guide_chunks` + `src/brag/guide_symbols.py`, 설정 `configs/ingest.yaml` 의 `companion_*`. 2026-11-25 결과는 잉크젯 35개, 레이저 17개다.

- **파일을 나눈 이유**: 설명서 조각 파일의 해시가 임베딩 저장본 이름이다. 가이드를 같은 파일에 넣으면 설명서 4,068개를 다시 임베딩해야 한다.
  가이드는 별도 파일·별도 임베딩 저장본을 쓰고, 검색 때만 합친다(`retrieval.include_companion_documents`, 2026-11-25 실측 뒤 기본 true).
  가이드 조각 파일은 줄바꿈을 항상 LF 로 저장한다. 그래서 Windows 와 Linux 에서 만든 파일의 해시가 같다
  (설명서 조각 파일은 기존대로 운영체제 기본 줄바꿈이라 Windows 에서 만든 파일이 줄마다 1바이트 크다).
- **레코드 형식**은 2절과 같고 다음만 다르다.

| 필드 | 가이드 조각의 값 |
| --- | --- |
| `chunk_id` | `{document_id}:p{PDF쪽:04d}:{순번:03d}` (설명서와 같은 규칙) |
| `document_type` | `quick_setup_guide_pdf` |
| `chunker_version` | `qsg-0.1` (설명서 버전과 따로 올린다) |
| `section_path` | `["빠른 설정 가이드", "N. 단계 제목"]`, 표지는 `["빠른 설정 가이드", "표지"]`, 쪽 맨 아래 띠의 맺음 안내는 `["빠른 설정 가이드", "안내"]` |
| `step` | 단계 번호(정수). 표지와 번호 없는 영역은 `null`. **가이드 조각에만 있는 필드** |
| `subsection` | 단계 안의 작은 제목·`■` 표시 줄(예: 화면 종류별 안내). 없으면 `""` |
| `chunk_type` | 항상 `text` (표 없음) |
| `version` | manifest 의 서버 `Last-Modified`, 없으면 PDF sha256 앞 12자리 |
| `text` | 첫 줄 `빠른 설정 가이드 > N. 단계 제목 [> 작은 제목] [모델 그룹]`, 다음 줄부터 본문 문단 |

- **조각 경계**: 쪽·단계·작은 제목·모델 그룹이 바뀌거나 `companion_max_chars`(500자)를 넘으면 새 조각이다. 본문이 없는 단계(그림만 있는 단계)도 제목만으로 조각 하나를 남긴다.
- **쪽 아래쪽**: 쪽 높이 95% 아래의 줄(쪽 번호·저작권·문서 코드)은 버린다. 단, 쪽 높이 90% 아래에 흰 글자로 인쇄된 한글 문장은
  맨 아래 색 띠의 맺음 안내("…온라인 사용자 설명서를 참조하십시오")이므로 남기고, 단계 본문과 섞지 않도록 `안내` 절의 제 조각으로 낸다
  (`step` 은 `null`, 적용 모델은 `document_default`). 가이드마다 마지막 쪽에 1개씩 있다.
- **적용 모델**: 단계 안의 모델 목록 줄 아래는 `model_group`, 단계 제목이나 첫 문장이 모델을 한정하면 `section_related_models`,
  "(무선 모델)"·"LCD 모델의 경우"처럼 기능으로만 한정하면 `unresolved`, 그 밖은 `document_default` 다. 표지의 형제 모델(대상 10종 밖)은 `applicable_models` 에 넣지 않는다.
- **질문 모델용 묶음 고르기 (검색 시점)**: 한 단계가 모델 묶음별로 나뉘어 있으면(`model_group` 조각이 같은 `step` 에 둘 이상) 근거를 만들 때
  질문 모델이 없는 묶음의 조각을 같은 단계의 질문 모델용 묶음 조각으로 바꾼다. 그 조각이 다음 쪽이나 앞쪽에 있어도 찾는다
  (`context_builder.asked_model_variants`). 질문에 모델이 없거나 두 묶음의 모델을 모두 물으면 바꾸지 않는다. 질문 모델용 묶음이 없는 단계
  (일부 모델 전용 단계)는 그대로 두어 "그 모델에는 해당 없음"의 근거로 쓴다. 조각 파일은 바꾸지 않으므로 `step` 과 `model_group` 값이 이 동작의 기준이다.
- **배치(layout)**: `sources.yaml` 의 `layout` 이 읽는 순서를 정한다. `columns`(잉크젯: 쪽마다 왼쪽 단 → 오른쪽 단, 두 단에 걸친 줄은 띠),
  `bands`(레이저: 단계 제목 줄마다 가로 띠, 같은 띠의 단계는 제목 x 위치로 나눔).
- **그림으로 인쇄된 기호** (글자 층에 없어 `guide_symbols` 가 도형에서 읽는다. 2026-11-25 가이드 2종 실측)

| 기호 | 원본의 생김새 | 조각 본문 |
| --- | --- | --- |
| 버튼 화살표 | 어두운 작은 삼각형 (약 4.5×6.2pt) — 잉크젯 가이드 15곳 | `▲` `▼` `◀` `▶` 를 문장의 제자리에 넣는다 |
| 본문 속 단계 번호 | 색 네모 안의 흰 숫자 그림 (약 12.7pt) — 레이저 가이드 5곳 | `7단계` 처럼 읽는다. 뒤 조사는 받침 없는 말에 맞춘다(을→를). 숫자 모양이 확실하지 않으면 넣지 않는다 |
| 버튼·아이콘 그림 | 글줄 높이의 작은 그림 묶음·이미지 — 3곳 | 뒤가 조사나 `>` 로 시작해 명사가 빠진 자리에만 넣는다. 모양을 적어 둔 3개(`guide_symbols.KNOWN_ICONS`)는 `▼(Wi-Fi)`(잉크젯 13단계 MFC), `홈(아이콘)`(레이저 5단계 터치스크린), `Wi-Fi(아이콘)`(레이저 8단계 터치스크린) 로 읽고, 닮지 않은 그림은 `(아이콘)` 으로 남긴다 |
| 흐름 화살표 | 색 삼각형 `▶` (약 9.5×14.5pt), `bands` 배치 | 칸 경계로 쓴다. 한 줄이면 칸마다 위→아래로 읽고, 두 줄 이상(표 모양 흐름도)이면 줄마다 `칸 → 칸 → 칸` 한 문단(칸 안 여러 줄은 ` / `)으로 쓴다 |

- **알려진 한계**: 아이콘은 모양을 적어 둔 3개만 읽는다(가이드 PDF 가 바뀌어 그림이 달라지면 `(아이콘)` 으로 돌아간다). 그 밖의 그림 속 글자는 읽지 못한다. 그림만 있는 하위 단계(예: 2-A, 2-B)는 내용이 없다.
- **공식 근거 표기**: 가이드 조각을 인용하면 `document_id` 는 `QSG-INKJET-CVT830` / `QSG-LASER-CVL2480`, 쪽은 가이드 PDF 의 `page_pdf` 다(`app/team_agent_api.py`).

### 2.2 제품 브로슈어 조각

`python scripts/build_brochure_chunks.py --download`로 공식 원본의 SHA-256과 페이지 수를 확인한 뒤 `data/processed/brochure_chunks.jsonl`을 만든다. 출처 설정은 `configs/brochures.yaml`에 있다. 기존 사용자 설명서와 빠른 설정 가이드는 각각의 파일을 사용한다.

| 내부 ID | 공식 인용 ID | 대상 모델 |
| --- | --- | --- |
| `inkjet_bro_ko` | `BRO-INKJET-T830` | DCP-T730DW, DCP-T830DW, MFC-T930DW |
| `laser_bro_ko` | `BRO-LASER-L2805` | MFC-L2805DW |

- 사양표는 `chunk_type=table_row`, `models_source=table_cell_models`다. `cells`의 첫 키 `항목` 뒤에 모델명과 값이 들어간다. 합쳐진 값 칸은 가로 좌표가 덮는 대상 모델 열에 각각 매핑한다. 표의 대시 표기는 원문 그대로 보존한다.
- `footnote_chunk_ids`는 해당 값의 조건이 있는 원본 각주 청크를 가리킨다. 각주를 답에 쓰면 각주 청크의 실제 `page_pdf`도 인용한다. 예를 들어 잉크젯 7쪽 표의 각주 본문은 6쪽이다. `footnote_key`는 원문 각주 기호다.
- 대상 밖 모델에만 붙은 각주는 출력에서 제외한다. 행 이름에 붙은 로마 숫자 각주는 표시용 `text`에서 `(각주 iii)`처럼 분리하고 `cells`의 원래 항목 이름을 보존한다.
- 제품 소개에서 특정 모델이 명시된 경우를 제외하면 범위를 `unresolved`로 기록한다. 소개용 사진과 제품군 홍보 문구로 개별 모델 사양을 확정하기 어려울 때는 표의 모델 열과 조건을 확인한다.
- 검색 통합 시 `official_document_id`와 `page_pdf`를 제출 인용에 사용한다. 브로슈어를 지정한 질문에서 매뉴얼과 값이 다르면 질문이 지정한 출처와 측정 조건을 기준으로 삼는다.

**공식 경로 검색 통합 (2026-11-26, `retrieval.include_brochure_documents`, 2026-11-27부터 기본 `true`)**

조각 파일의 형식은 바꾸지 않는다. 아래는 공식 경로(`brag.official_pipeline`)가 파일을 읽은 뒤 메모리에서 쓰는 규칙이다.

- **스위치**: `configs/official.yaml`의 `retrieval.include_brochure_documents`. `false`이면 브로슈어 조각 파일과 `configs/brochures.yaml`을 열지 않고 브로슈어 추가 전(a3a23e3)과 같은 요청을 보낸다. `true`인데 파일이 없거나 옛 파일이면(등록 안 된 문서 ID, 바뀐 공식 ID, 겹치는 청크 ID, 없는 각주 ID) `warmup()`이 멈추고 API 서버도 시작하지 않는다. 만드는 명령은 오류 문장에 나온다.
- **메모리 보기(로더)**: 파일 바이트는 그대로 두고 메모리에서만 두 필드를 바꾼다.
  - `footnote_chunk_ids` → `note_chunk_ids`. 3.1절의 `footnote_chunk_ids`(근거 글 뒤에 더한 각주 줄의 출처 기록)와 이름이 겹치지 않게 한다.
  - `models_source` → `brochure_listed`. 원래 값은 `brochure_models_source`에 남긴다. 그래서 브로슈어 청크는 설명서의 범위 규칙(`[범위 근거: 원문 명시]`, 모델 묶음, 기능 범위 안내)을 타지 않는다. 프롬프트에는 `[브로슈어 기재 모델: …; 다른 모델 미지원 근거 아님]`이 붙고, 원래 값이 `unresolved`이면 `(모델 범위 미확정)`이 더 붙는다.
- **어떤 질문에서 브로슈어를 찾나** (`configs/brochures.yaml`의 `search`, 스위치를 켰을 때만 읽는다):
  - `question_terms`(지금 `브로슈어`, `카탈로그`): 질문에 이 말이 있으면 브로슈어를 지정한 질문으로 본다.
  - `routing: covered`(지금 값): 질문 모델이 모두 어떤 브로슈어의 대상 모델이면 그 브로슈어를 함께 찾는다. 대상 밖 모델이 하나라도 있으면(예: DCP-T835DW, MFC-L2885DW, DCP-T530DW) 브로슈어를 지정하지 않는 한 찾지 않는다.
  - `routing: mentioned`: 브로슈어를 지정한 질문에서만 찾는다.
  - 브로슈어를 지정한 질문은 질문 모델 가운데 하나라도 대상 모델인 브로슈어를 찾는다. 질문 모델이 없으면 브로슈어를 지정했을 때만 두 브로슈어를 모두 찾는다.
- **질문 모델 거르기**: 함께 찾을 때 `applicable_models`에 질문 모델이 하나도 없는 브로슈어 청크(예: DCP-T830DW 질문의 6쪽 DCP-T730DW 행)는 검색 채널마다 `k + 뺄 개수`개를 찾은 뒤 빼고 다시 번호를 매긴다. 그래서 순위·근거 묶음·같은 쪽 채움·프롬프트·기록·인용 어디에도 없다. 벡터 순위는 그 청크가 없는 색인에서 찾은 것과 같다. BM25는 IDF·평균 길이와 질의 정규화 어휘(`bm25_query_normalize`)에 그 청크가 들어 있다는 점이 다르다(11/26 실측: 브로슈어로 보내는 허용 문항 211개에서 질의 토큰 차이 0).
- **코드가 쓰는 답에는 쓰지 않는다**: 사양 행 직답, 직접 사양 값, 두 설명서 비교 키는 브로슈어 행을 읽지 않는다. 브로슈어 행의 칸은 `항목 | 모델 열…`이라 위치로 읽으면 다른 모델의 값이 된다. 브로슈어를 지정한 질문은 표 사실 찾기와 표 직답을 건너뛰고 생성 모델이 답한다. 브로슈어 근거에는 다음 쪽 이어짐, 쪽을 넘은 행, 앞쪽 범위 안내를 붙이지 않는다(6쪽 표와 7쪽 표는 같은 절 경로지만 다른 표다).
- **각주와 인용**: 브로슈어 근거를 보낼 때, 근거 청크의 `note_chunk_ids`가 가리키는 각주 글을 `(각주, PDF n쪽) …` 줄로 붙인다. 그 각주 청크는 보낸 근거 기록(`generation_context_chunk_ids`의 `chunk_ids`와 `footnote_chunk_ids`)과 인용 가능 목록에 들어간다. 이미 묶음에 든 청크와 질문 모델이 없는 각주는 붙이지 않는다. **잉크젯 7쪽 행이 6쪽 각주를 가리키면, 7쪽 행을 인용한 답의 인용과 공식 evidence에 6쪽이 함께 나간다**(`BRO-INKJET-T830` p7 + p6). 레이저는 각주가 같은 5쪽에 있다.
- **공식 ID**: 스위치를 켜면 로더가 `inkjet_bro_ko → BRO-INKJET-T830`, `laser_bro_ko → BRO-LASER-L2805`를 공식 ID 표에 더한다. `models.official_document_ids()`는 설명서·가이드 4종 그대로다. API의 `retrieved_chunk_ids`는 `BRO-INKJET-T830#p7#25` 꼴이다. 이 두 ID와 형식은 공지 #735를 옮긴 Codex의 `brochures.yaml` 값이고, 이 문서를 쓴 Claude는 원 공지를 직접 확인하지 않았다.
- **프롬프트 규칙**(budget 지시, 브로슈어 근거를 보낼 때만 붙음, 실제 API로 시험하지 않은 문안, 제안): 질문이 브로슈어·카탈로그를 지정하면 브로슈어 값을 답한다. 지정하지 않았는데 설명서와 값이 다르면 설명서 값을 먼저 쓰고 `브로슈어 표기: …`를 덧붙인다. `최대`·`약`·`~까지`와 각주의 측정 조건은 빼거나 바꾸지 않는다. 브로슈어 표에 모델이 없다는 것만으로 미지원이라고 하지 않는다.
- **찾은 브로슈어 근거를 설명서 근거와 합치는 방식** (`configs/brochures.yaml`의 `search.merge`, 2026-11-26, 스위치를 켰을 때만 읽는다. `merge`·`tail_*` 값이 틀리거나 모르는 키가 있으면 `warmup()`이 멈춘다):
  - `merge: unified`(`8457ee5` 동작, 11/27 실제 API 4차 측정): 위 규칙 그대로다. 브로슈어로 보내는 질문은 설명서·가이드·브로슈어를 한 색인(`_bm25_all`·`_spec_bm25_all`·`_vector_all`)에서 함께 찾고, 브로슈어 근거가 설명서 근거와 같은 순위(`final_k`)·근거 고르기 자리를 겨룬다. `tail_*` 키는 확인만 하고 쓰지 않는다.
    - unified 에만 더해진 규칙(양성용, `b5ba404`, 2026-11-27): 질문이 브로슈어·카탈로그를 말하지 않으면 (1) 검색 순위 상위 5위는 그대로 두고 그 뒤에 설명서·가이드 항목을 먼저, 브로슈어 항목은 `retrieval.brochure_context_extra`(지금 2)에서 상위 5위 안 브로슈어 수를 뺀 만큼만 `final_k` 안에 둔다(`_preserve_manual_ranking`, 빠지는 항목은 없음, 순서만 바뀜). (2) budget 근거 고르기는 설명서·가이드 근거만으로 먼저 고른 뒤, 절 제목이나 글이 질문 낱말과 맞는 브로슈어 근거를 다른 문서 것부터 `brochure_context_extra`개까지 뒤에 더한다(`_brochure_safe_budget_indices`, 0이면 더하지 않음). 같은 설명서 쪽 안에서 어느 줄을 고르는지는 바꾸지 않는다.
  - `merge: tail`(꼬리 병합, **2026-11-27부터 기본값**, PR #55 리뷰. 실제 API 실측(2026-11-27, 2회 중 낮은 점수, 0.7·답변 + 0.3·근거, 끔은 4차 끔 실행을 같은 채점 세션에서 다시 채점): 5차 `79fb038`(#55만) 브로슈어 36문항 59.2 → 88.9·설명서 7세트 평균 80.6 → 80.5·토큰 +22%/+5~10%, 6차 `565037a`(#55 + #56) 54.4 → 90.4·81.5 → 81.1·토큰 +16%/+0.3~4.9%. 같은 답을 다른 채점 세션에서 다시 채점한 차이는 세트 점수 최대 2.9점(30문항 이상)·5.7점(15문항)·4.8점(브로슈어 36문항), 7세트 평균 최대 1.3점. 세트별 값은 `AI_WORKLOG.md` 2026-11-27 5차·6차 기록): 설명서 쪽 검색·순위·근거 묶음·근거 고르기는 브로슈어를 끈 때와 같다(같은 색인·`search_documents`·k). 브로슈어는 같은 질의·항목 질의로 브로슈어만의 색인에서 따로 찾는다. BM25와 사양 행 제목 BM25는 IDF·평균 길이를 브로슈어 청크에서만 센다. 벡터는 `_vector_all`과 같은 저장본이고 질의 벡터는 설명서 검색 것을 다시 쓴다(임베딩 호출 수 그대로). 질문 모델 거르기·같은 `rrf_k`·채널 가중치·쪽마다 하나·제품군 균형을 거친 앞의 `tail_k`(지금 3) 쪽을 설명서 순위 뒤에 붙인다. 근거 묶음도 설명서 묶음 뒤에 따로 만든다.
  - `merge: tail`에서 생성에 보낼 브로슈어 근거: 질문 낱말(budget 낱말 채움과 같은 절 제목·글 토큰. 범위 표시 줄 `[브로슈어 기재 모델: …]`과 질문에 쓴 `question_terms` 낱말은 세지 않는다)을 `tail_min_words`(지금 1)개 이상 담은 것을 순위 순으로 `tail_contexts`(지금 2)개까지 보낸다. budget에서 `tail_mode: replace`이면 낱말 채움이 가장 나중에 고른 설명서 근거의 자리를 쓴다. 앞 세 근거·모델 근거·비교 짝·참조·모델 절·근거 수 늘리기로 고른 근거는 빼지 않고, 뺄 낱말 채움 근거가 모자라면 나머지는 더한다. `append`(지금 값)이면 늘 더한다(설명서 근거는 끈 때 그대로). standard·adaptive는 늘 더한다. 브로슈어 근거는 프롬프트에서 설명서 근거 뒤에 오고, 줄이기·더하기·짧게 보내기 없이 표시만 다시 쓴다. 각주 붙이기와 위 프롬프트 규칙은 unified와 같다.
  - 보낸 근거 번호(`used_evidence`, `generation_context_chunk_ids`의 `context_number`)는 근거 목록 안의 원래 번호다. 꼬리 브로슈어 근거는 설명서 근거 다음 번호다. 코드가 쓰는 답·표 직답·인용 규칙은 그대로다.
  - warmup 기록: `merge: tail`이면 `brochure_merge: "tail"`이 더해지고 `brochure_bm25_ms`·`brochure_vector_from_cache`는 브로슈어만의 색인 값이다. 통합 색인은 만들지 않는다.
  - warmup 기록 `brochure_search`(2026-11-27, 켰을 때만): 확인을 마친 `search` 값에서 `question_terms`를 뺀 dict(`routing`, `merge`, `tail_k`, `tail_contexts`, `tail_mode`, `tail_min_words`, `asked_model_cells`). 아래 `data_identity.brochures.search`와 같은 값이다.
  - 오프라인 실측(2026-11-26, BM25만, 가짜 생성기): 브로슈어로 보내지 않은 질문과 `merge: unified`는 바뀐 것이 없다. `tail`은 브로슈어로 보낸 248번 실행 모두에서 설명서 쪽이 끈 때와 같았다(replace는 자리를 내준 근거만 빠지고 번호가 당겨짐). 숫자는 `AI_WORKLOG.md` 2026-11-26 꼬리 병합 기록에 있다.
- **질문 모델 칸만 남기기** (`configs/brochures.yaml`의 `search.asked_model_cells`, 2026-11-27, 지금 `true`. true/false 가 아니면 `warmup()`이 멈춘다): 생성에 보내는 브로슈어 근거(각주 붙이기 뒤)의 표 행 `행 이름 | 모델[ / 모델]: 값 | …`에서 칸 머리의 모델이 질문 모델과 하나도 겹치지 않는 칸을 뺀다(`context_builder.keep_asked_model_cells`). 모델 이름으로 시작하는 칸이 둘 이상인 줄만 다루고, 첫 모델 칸 앞의 모델 이름으로 시작하지 않는 칸·빈 칸·여러 모델이 같은 값을 쓰는 칸(질문 모델이 하나라도 있으면)·행 이름은 남긴다. 질문 모델 칸이 하나도 남지 않으면 줄을 그대로 둔다. 첫 모델 칸 뒤에 모델 이름으로 시작하지 않는 빈 칸이 아닌 칸(값 안의 ` | `로 갈라진 조각, 모델 칸 사이·뒤의 주석 칸 등)이 있는 줄도 그 칸이 어느 모델 값인지 알 수 없으므로 그대로 둔다(2026-11-27, 지금 조각 파일에는 이런 줄이 없다). 질문 모델이 없는 질문, 설명서·가이드 근거, 각주 줄은 바꾸지 않는다. 청크 파일·검색·순위·근거 고르기·보낸 근거 번호·청크 ID·인용은 그대로이고 보낼 글만 바뀐다. unified·tail 모두에 쓴다.

## 3. 검색 로그 (`runs/<run_id>/retrieval.jsonl`, 커밋 안 함)

질문 1개당 1줄. 원문 텍스트는 넣지 않고 chunk_id와 점수만 남긴다.

```json
{
  "run_id": "2026-11-22_B_rrf60",
  "config_hash": "sha1 of resolved config",
  "question_id": "dev-001",
  "query_original": "...",
  "query_used": "... (리라이트 적용 시)",
  "detected_models": ["DCP-T830DW"],
  "retriever": "A_vector | B_hybrid | C_rerank",
  "candidates": {
    "vector": [{"chunk_id": "...", "rank": 1, "score": 0.71}],
    "bm25":   [{"chunk_id": "...", "rank": 1, "score": 12.3}],
    "fused":  [{"chunk_id": "...", "rank": 1, "score": 0.032}],
    "reranked": [{"chunk_id": "...", "rank": 1, "score": 4.1, "rank_before": 3}]
  },
  "final_ranking": [{"chunk_id": "...", "rank": 1, "score": 9.8, "rank_before": 1, "page_pdf": 47, "page_pdf_end": 48}],
  "final_context_ids": ["inkjet_ko:p0101:001"],
  "context_chunk_ids": [
    ["inkjet_ko:p0101:001", "inkjet_ko:p0101:002", "inkjet_ko:p0100:001"]
  ],
  "citation_chunk_ids": [
    ["inkjet_ko:p0101:001", "inkjet_ko:p0101:002", "inkjet_ko:p0100:001"]
  ],
  "documents": ["inkjet_ko"],
  "detected_models": {"targets": ["DCP-T830DW"], "out_of_scope": [], "unknown": []},
  "latency_ms": {"vector": 0, "bm25": 0, "fusion": 0, "rerank": 0}
}
```

**브로슈어를 함께 찾은 질문의 키 (2026-11-26, `retrieval.include_brochure_documents`를 켰을 때만)**

| 필드 | 자료형 | 의미 |
| --- | --- | --- |
| `search_documents` | `list[str]` | 실제로 찾은 문서. 설명서, 같은 제품군 가이드, 함께 찾은 브로슈어 순서다(예: `["inkjet_ko", "inkjet_qsg_ko", "inkjet_bro_ko"]`) |
| `brochure_documents` | `list[str]` | 함께 찾은 브로슈어의 내부 ID(질문 모델 순서) |
| `brochure_dropped` | `int` | 질문 모델이 없어 뺀 브로슈어 청크 수. 검색 채널마다 같은 목록을 뺀다(2.2절 질문 모델 거르기) |
| `brochure_merge` | `str` | `"tail"`: 꼬리 병합(`search.merge: tail`)으로 브로슈어를 따로 찾은 질문만. unified에는 없다 |
| `brochure_tail_ids` | `list[str]` | 꼬리 병합: 설명서 순위 뒤에 붙인 브로슈어 청크 ID(붙인 순서, 최대 `tail_k`개) |
| `brochure_tail_pages` | `int` | 꼬리 병합: 브로슈어만 찾아 걸린 쪽 수(질문 모델 거르기 뒤) |
| `brochure_tail_candidates` | `dict` | 꼬리 병합: 브로슈어 검색의 채널별 순위와 `fused`(`candidates`와 같은 모양) |
| `brochure_tail_selection` | `dict` | 꼬리 병합: 생성에 보낸 브로슈어 근거. `mode`(`replace`·`append`, budget이 아니면 `append`), `sent`(보낸 근거 번호, 1부터), `skipped_min_words`(질문 낱말이 모자라 건너뛴 번호), `replaced`(자리를 내준 설명서 근거 번호) |

- 브로슈어를 찾지 않은 질문과 스위치를 끈 실행에는 `brochure_documents`·`brochure_dropped`가 없다. 기록 모양이 브로슈어 추가 전과 같다.
- 꼬리 병합에서 `brochure_documents`·`brochure_dropped`는 꼬리 검색의 값이다. `search_documents`는 설명서 쪽 문서 목록이라 브로슈어가 들어가지 않는다(가이드를 켰을 때만 기록, 끈 때와 같다). `candidates`·`fused`도 설명서 쪽만이다.
- 꼬리 병합의 `final_ranking`·`final_context_ids`: 설명서 항목(끈 때와 같음) 뒤에 꼬리 항목이 온다. 꼬리 항목은 `brochure_tail: true`, `rank`(설명서 마지막 순위 + 1부터), `rank_before`(브로슈어만 합친 RRF 순위), `page_pdf`, `page_pdf_end`, `page_hits`를 가진다. `evidence_first_ranking`은 답이 인용한 쪽(꼬리 포함)을 맨 앞으로 올린다. API `retrieved_chunk_ids`는 앞 20개라 지금 설정(15 + 3)에서는 꼬리가 모두 들어간다.
- 평가 실행 기록 `runs/<run_id>/run_meta.json`의 `data_identity.brochures`: 켠 실행만 브로슈어 조각 파일과 벡터 저장본의 해시를 남긴다(`chunks_sha256`, `chunk_count`, `document_ids`, `index_file` 등 `data_identity.companions`와 같은 모양). 2026-11-27부터 `search`(warmup 기록 `brochure_search`와 같은 dict, `question_terms` 뺌)도 남긴다. 모두 설정 해시에 들어가므로 `merge`·`tail_*`·`asked_model_cells`를 바꾼 실행은 해시가 다르다. 끈 실행에는 `brochures`가 없어 해시가 전과 같다.

### 3.1 생성 근거와 원본 청크 인용 규약

| 필드 | 자료형 | 의미 |
| --- | --- | --- |
| `final_context_ids` | `list[str]` | 생성 모델에 전달된 각 근거의 대표 청크(앵커) ID |
| `context_chunk_ids` | `list[list[str]]` | 각 생성 근거를 구성하는 원본 청크 ID 목록 |
| `citation_chunk_ids` | `list[list[str]]` | 각 생성 근거에서 인용 가능한 원본 청크 ID 목록. 앵커 우선, 중복 ID 제거 |
| `restored_spec_chunk_id` | `str` | 생성 이후 사양표 행에서 답을 복원한 경우, 값을 가져온 원본 행의 청크 ID |
| `generation_context_chunk_ids` | `list[list[{context_number, chunk_ids, footnote_chunk_ids?}]]` | (budget 경로, 2026-11-25) 생성 호출마다 실제로 보낸 근거. `context_number`는 위 세 필드의 1부터 센 근거 번호, `chunk_ids`는 근거 줄이기(`context_prune_from_rank`)·더하기(`context_match_chars`) 뒤 청크 ID. 근거 글의 표 행 뒤에 같은 쪽 다른 청크의 각주 줄을 더했으면(`context_footnote_chars`, 2026-11-26) 그 줄을 준 청크 ID도 `chunk_ids` 뒤에 넣고 `footnote_chunk_ids`에 따로 적는다(더한 줄이 없는 근거에는 이 키가 없고 모양이 전과 같다). 긴 질문에서 한도 밖 후보를 더 보낸 근거(`context_budget_extra`, 2026-11-26)는 고른 근거 뒤 번호로 붙고, 짧게 줄인 뒤(`context_budget_extra_chars`) 실제로 보낸 청크 ID만 적는다. 생성 모델이 쓴 답의 인용은 이 청크에서만 만든다. 단, 코드가 원래 근거에서 찾아 만든 답(사양 행 구제·범위 제외·직접 사양·표 사실·부분 사실)과 미지원 답의 범위 쪽 보강(`_complete_alternative_citation`)은 원래 근거 묶음을 쓴다 |
| `message_row_match` | `dict` | (budget 경로, 2026-11-27) `retrieval.context_message_row_slot`을 켰고, 질문이 대괄호로 인용한 문구가 질문 모델의 오류 메시지 표 행과 정확히 같을 때만 있다(7절). `rows`(일치 행의 청크 ID 전부), `pages`(자리를 보장하는 쪽 `[문서 ID, PDF 쪽]`, 최대 2개), `selected`(자리를 받아 새로 보낸 근거의 앵커 ID), `replaced`(자리를 내준 낱말 채움 근거의 앵커 ID. 모델을 둘 이상 묻는 질문은 빼지 않고 더하므로 빈 목록이다. `context_budget_extra`가 켜져 있으면 이 근거가 짧게 보내는 추가 근거로 다시 들어올 수 있다), `continued`(보내는 근거 묶음에 실제로 둔, 다음 쪽으로 이어지는 행의 청크 ID. 일치 행의 쪽을 보내지 않으면 빈 목록이다). 그 쪽과 일치 행·이어지는 행을 이미 보내던 질문은 `selected`·`replaced`가 빈 목록이고 요청은 그대로다. 끄거나 일치 행이 없으면 이 키가 없다 |

- 생성 근거의 세 목록은 모델에 전달한 순서에 대응한다.
- 표 직답 경로(`answer_route: "spec_row_first"`)는 근거가 행 하나다. `context_chunk_ids`·`citation_chunk_ids`는 `[[행 ID]]`이고, 확인 호출에 보낸 행 글에 같은 쪽 다른 청크의 각주 줄을 더했으면 `[[행 ID, *각주 출처 ID]]`이다.
- 청크 단위 근거는 별도 구성 정보가 없으면 대표 청크 ID 하나를 사용한다.
- 페이지 단위 근거는 같은 페이지의 표 행, 안내문, 각주와 앞 페이지에서 가져온 모델 적용 범위 안내를 포함할 수 있다.
- `citation_chunk_ids`는 생성 모델이 최종 선택한 인용 목록 자체가 아니라 각 근거에서 인용 가능한 원본 청크 목록이다.
- 공식 파이프라인은 `Trace.retrieval`에 기록하고 평가 실행기는 `runs/<run_id>/retrieval.jsonl`에 저장한다.
- 검색 없이 거부하거나 근거 구성 전에 종료된 경우 해당 필드가 없을 수 있다.

**예시 (가상 청크 ID)**

PDF 101쪽의 표를 설명하기 위해 PDF 100쪽의 모델 적용 범위 안내를 함께 사용하는 경우:

- 앵커: `inkjet_ko:p0101:001`
- 동일 페이지 보조 근거: `inkjet_ko:p0101:002`
- 앞 페이지 보조 근거: `inkjet_ko:p0100:001`

생성 모델에는 하나의 묶음 근거로 전달하지만 인용은 원본 청크와 실제 PDF 페이지를 추적한다.

공식 응답은 선택된 근거의 앵커를 우선 인용하고 남은 자리에 보조 페이지를 포함한다. 문서 ID와 PDF 페이지의 조합으로 중복을 제거하며 최대 5개 페이지를 반환한다. 제한을 초과한 보조 근거도 내부 청크 추적 정보에는 보존된다.

**각주 줄 출처의 인용 규칙 (2026-11-26, 양성용 리뷰 P1)**

`retrieval.context_footnote_chars`(공식 설정 200)는 근거 묶음에 각주 줄이 없는 표 행 각주 번호의 각주 줄(`주N) …`)을 같은 쪽·같은 절·소제목의 다른 청크에서 가져와 행 뒤에 더한다.

- 더한 각주 줄은 생성 모델에 보낸 근거다. 그 줄을 준 청크(출처)는 (1) `generation_context_chunk_ids`(표 직답 경로는 `context_chunk_ids`)에 기록하고 (2) 생성 단계 근거 묶음의 `citation_chunk_ids` 맨 뒤에 붙어 보조 인용으로 쓸 수 있다. trace 의 `citation_chunk_ids` 는 budget 경로에서 원래 묶음 그대로이고, 표 직답 경로만 `[[행, *출처]]`이다.
- 출처는 늘 그 근거의 표 행과 같은 문서·같은 PDF 쪽이다. 그 행이 같은 근거의 인용 목록에서 먼저 나오므로, 공식 응답 evidence(문서 ID·PDF 쪽으로 중복 제거, 앞 5개)와 `evidence_first_ranking`의 순위 다시 매기기는 바뀌지 않는다. 답변의 내부 `citations` 목록에만 그 청크가 하나 더 붙는다.
- 행 자신이나 이미 `context_chunk_ids`에 든 청크는 새 출처가 아니다(그 글은 이미 보냈다). 같은 각주 줄을 한 번만 쓰는 정리로 실제로 쓰이지 않은 줄의 청크도 넣지 않는다.
- 생성 모델에 보내는 근거의 `context_chunk_ids`와 글에는 넣지 않는다(프롬프트 글자가 바뀌지 않는다). 생성 단계의 근거 묶음에는 `footnote_chunk_ids`가 따로 붙는다.
- 예시(가상 청크 ID): 근거 묶음이 표 행 `laser_ko:p0100:004` 하나이고, 그 행의 '3mm 2'의 각주 줄 `주2) …`이 같은 쪽 글 조각 `laser_ko:p0100:007`에만 있으면, 보낸 글에 그 줄이 붙고 기록은 `{"context_number": 1, "chunk_ids": ["laser_ko:p0100:004", "laser_ko:p0100:007"], "footnote_chunk_ids": ["laser_ko:p0100:007"]}`, 인용 가능 목록은 `["laser_ko:p0100:004", "laser_ko:p0100:007"]`이다.
- 아직 기록하지 않는 것(2026-11-26 확인): 표 칸 열 이름(`context_table_cells: "labeled"`, 머리글 행 청크: 지금 자료에서는 같은 쪽이지만 코드는 앞 3쪽까지 찾는다)과 쪽 넘김 행 표시(`context_row_continuation`, 앞쪽 행의 행 이름·모델 묶음)도 다른 청크의 짧은 글을 행 줄에 쓴다. 이 둘의 출처 기록은 따로 정한다(앞쪽 행을 인용하면 공식 evidence 쪽이 바뀔 수 있다).

## 4. 답변 로그 (`runs/<run_id>/answers.jsonl`)

평가 실행기(`scripts/run_eval.py`, `src/brag/runner.py`)가 자동으로 쓴다. 파이프라인은 직접 쓰지 않는다. 파이프라인 함수 모양은 `src/brag/tracing.py` 맨 위 설명을 따른다.

```json
{
  "run_id": "...", "config_hash": "...", "question_id": "dev-001", "origin": "public_dev", "type": "spec",
  "target_models": ["DCP-T830DW"],
  "status": "answered | no_evidence | retrieval_error | generation_error | pipeline_error | timeout",
  "answer": "...",
  "citations": [{"chunk_id": "...", "document_id": "...", "page_pdf": 123, "page_label": "118", "section": "...", "title": "...", "source_url": "..."}],
  "error": {"type": "예외 이름", "message": "..."},
  "attempts": 1,
  "latency_ms_total": 0, "timed_out": false,
  "tokens": {"input": 0, "output": 0, "total": 0, "measured": true},
  "cost": 0.0, "cost_currency": "USD",
  "calls": [{"model": "...", "purpose": "generation", "input_tokens": 0, "output_tokens": 0, "cost": 0.0, "measured": true}],
  "embedding_calls": [{"model": "text-embedding-3-small", "input_tokens": 0, "total_tokens": 0, "request_id": "...", "reason": null, "called_at": "..."}],
  "failed_calls": [{"model": "gpt-6-luna", "reason": "HTTP 503", "request_id": "...", "called_at": "..."}],
  "cache_hit": false,
  "query_original": "...", "query_used": "... (리라이트 결과)",
  "meta": {"generator": "모델 이름@버전", "prompt_version": "p1"}
}
```

- `status` 의미
  - `answered`: 근거를 인용해 답함
  - `no_evidence`: 검색은 정상인데 근거가 없어 거부
  - `retrieval_error`: 검색 단계 예외
  - `generation_error`: 생성 API 예외·형식 오류
  - `pipeline_error`: 단계를 알 수 없는 예외 또는 잘못된 반환값 (코드 버그 가능성)
  - `timeout`: 60초 초과
- 재시도는 네트워크·5xx 오류(`RetryableError`)에 한해 1회. 재시도 시간·토큰·비용도 합산한다. 질의 임베딩의 요청 한도 초과(429)는 이 답 전체 재시도 대상이 아니다. 2026-11-27부터 `RateLimitedError`(`RetryableError`의 하위 클래스, stage `retrieval`)로 올라와 검색 안에서는 5xx 처럼 한 번 다시 부르고 키워드 검색으로 넘어가므로 보통 답이 정상으로 끝난다. 키워드 검색 결과도 없어 오류가 실행기까지 올라온 질문은 답 전체를 다시 하지 않고 `retrieval_error`, `attempts` 1 로 끝난다(429 를 `RetrievalError`로 올리던 때와 같은 상태·시도 수, `error.type`만 `RateLimitedError`). 한 답 시도 안에서 연결 오류·시간 초과·5xx 가 한 번이라도 섞였으면 그 전처럼 `RetryableError`라 답 전체 재시도 대상이다. 생성 호출의 429 는 `GenerationError`라 재시도하지 않는다. `attempts`는 이 답 전체 시도 수만 센다. 질의 임베딩을 한 번 더 부른 것(`embedding.query_retries`, 2026-11-27, 6절)은 그 시도 안의 일이라 `attempts`에 들어가지 않고 `embedding_calls`(시도마다 한 항목)와 `retrieval.jsonl`의 `vector_retries`로 센다. 그래서 평가 실행기에서는 한 질문이 질의 임베딩 다시 부르기 1번과 답 전체 재시도 1번을 함께 할 수 있다(공식 API 경로는 답 전체를 재시도하지 않아 질의 임베딩 다시 부르기 1번뿐이다). 답 전체를 재시도하면 `retrieval.jsonl`은 마지막 시도의 검색 기록이라, 앞 시도에서만 질의 임베딩을 다시 불렀으면 `vector_retries`가 없다. 그때도 `embedding_calls`에는 모든 시도의 호출이 남는다.
- `cost`는 파이프라인이 준 값이 없으면 `configs/eval.yaml`의 단가로 계산한다. 단가가 없으면 `null`(미산정)이다.
- `embedding_calls`(2026-11-26 추가)는 질의 임베딩 호출(`Trace.add_embedding_call`)이다. `tokens`·`cost`·`calls`에는 넣지 않는다(공식 usage는 생성 호출만 합산). 실패한 호출은 `reason`이 있고 토큰은 `null`이다. 질의 임베딩을 한 번 더 부른 질문(2026-11-27, 6절)은 시도마다 한 항목이다. 질문 임베딩 캐시가 적중해 호출하지 않았으면 빈 목록이다. 지표(`metrics.json`의 `usage`)에는 `embedding_calls`·`embedding_input_tokens`·`embedding_calls_without_usage`로 센다. 이 필드가 없는 이전 실행은 0이 아니라 `null`(미기록)로 둔다.
- `failed_calls`(2026-11-26 추가)는 usage를 받지 못한 생성 호출(연결 오류·시간 초과·HTTP 오류·usage 누락, `Trace.add_failed_call`)이다. `reason`에 사유를 남기고 `tokens`·`cost`·`calls`에는 넣지 않는다(공지 11/25: 0으로 보지 않고 누락 사유를 기록). 재시도 전 실패도 남는다. 지표 `usage`에는 `failed_generation_calls`·`questions_with_failed_calls`로 세고, 이 필드가 없는 이전 실행은 `null`(미기록)이다.
- 지표 계산(`scripts/score_run.py`)은 이 파일과 `retrieval.jsonl`을 읽는다. Hit@k는 `retrieval.jsonl`의 순위 목록을 쓴다. 우선순위는 `reranked` → `fused` → `vector` → `bm25`이며, chunk_id의 쪽 번호를 정답 근거 쪽과 비교한다.

## 5. 평가 질문 (`eval/*.jsonl`)

```json
{"question_id": "ext-mswap-003", "question": "...", "type": "spec | howto | model_diff | complex | no_evidence",
 "target_models": ["MFC-T930DW"], "expected_answer_points": ["핵심 사실 1"],
 "gold_evidence": [{"document_id": "inkjet_ko", "page_pdf": 41}], "origin": "public_dev | extended", "derived_from": "dev-003"}
```

- 공개 개발 질문: `origin: public_dev`. 직접 만든 질문: `origin: extended` + `derived_from`.
- 확장 유형: 모델명만 바꾼 질문, 표+각주를 함께 봐야 하는 질문, 근거 없는 질문.

## 6. 호출 사용량 로그 (`logs/usage_calls.jsonl`, 커밋 안 함)

RAG League 공지 #725·#727(2026-11-25)의 "호출별 공급자 요청 ID·호출 시각 보관"을 위한 Team Agent API(`app/team_agent_api.py`) 기록이다. 질문·답변·근거 원문, API 키는 남기지 않는다.

- **기록 시점:** 요청 하나를 처리한 작업 스레드가 끝날 때 한 번에 쓴다. 요청이 시간 초과(HTTP 504)로 먼저 끝나도 스레드가 그 뒤에 한 호출까지 기록한다. 한 프로세스 안에서는 잠금으로 직렬화한다.
- **범위:**
  - `kind: "generation"`, `usage_received: true` — 생성 모델(gpt-6-luna) 호출. Agent API `usage` 합계에 들어가는 호출이다.
  - `kind: "generation"`, `usage_received: false` — usage 를 받지 못한 생성 호출(연결 오류·시간 초과·HTTP 오류·usage 누락). `reason`에 사유. 합계에 넣지 않는다.
  - `kind: "embedding"` — 질의 임베딩 호출(text-embedding-3-small, 과금). Agent API `usage`는 생성 모델만 받으므로 합계에 넣지 않고 로그에만 남긴다. 실패하면 `usage_received: false`와 `reason`.
    연결 오류·시간 초과·5xx·요청 한도 초과(429)로 실패해 한 번 더 부르면(`embedding.query_retries`, 2026-11-27) 두 시도가 각각 한 줄이다(`embedding_index` 1 = 실패, 2 = 다시 부른 호출). 실패한 시도는 지우지 않는다. 그 질문의 검색 기록(`Trace.retrieval`)에는 `vector_retries: 1`이 남고, 다시 부른 호출도 실패해(어떤 오류든) 키워드 검색만 썼으면 `vector_fallback: true`다. 평가 실행기(`retrieval.jsonl`)는 마지막 답 시도의 검색 기록만 남기므로, 생성 오류로 답 전체를 재시도한 질문은 앞 시도의 `vector_retries`가 빠질 수 있다(4절).
  - `retrieval.query_embedding_cache`를 켜면 질의 벡터는 Git에서 제외한 `indexes/query_embeddings.sqlite3`에 저장된다. 키는 임베딩 입력 원문·모델·벡터 차원·출력 정규화 버전을 해시하며 질의 원문은 DB에 저장하지 않는다. 캐시 적중으로 생략한 호출은 공급자 호출 로그에 추가하지 않는다. 생성 호출 및 응답의 답변 캐시 표시(`cache_hit`)는 기존 방식으로 기록한다.
  - 서버 시작 때 청크 색인을 만드는 임베딩(`build_official_index.py`, `warmup`)은 평가 요청이 아니라서 범위 밖이다.
- **필드**

| 필드 | 뜻 |
| --- | --- |
| `request_id` | 평가 요청 ID(Agent API 입력의 `request_id`) |
| `kind` | `generation` 또는 `embedding` |
| `call_index` / `failed_index` / `embedding_index` | 요청 안에서의 순번 |
| `usage_received` | 공급자 usage 를 받았는지 |
| `provider_request_id` | 공급자 HTTP 요청 ID(OpenAI `x-request-id`, SDK `_request_id` / 오류의 `request_id`). 없으면 null |
| `provider_response_id` | 생성 응답 객체 ID(`resp_…`). 생성 성공 호출만 |
| `internal_call_id` | 공급자 요청 ID가 없을 때 쓰는 내부 ID(`<request_id>#<순번>`) |
| `called_at` | 기록 시각(KST, ISO 8601) |
| `model`, `purpose` | 모델 ID, 호출 목적 |
| `input_tokens`, `output_tokens`, `total_tokens` | 공급자 usage 그대로(임베딩은 `prompt_tokens`를 `input_tokens`로) |
| `reason` | usage 를 받지 못한 이유. 아래 "reason 형식" |

**reason 형식** (`src/brag/openai_models.py`, 생성·임베딩 공통)

| 값 | 뜻 |
| --- | --- |
| `연결·시간 초과: <예외 클래스 이름>` | 연결 오류·시간 초과(예: `연결·시간 초과: APIConnectionError`) |
| `HTTP <상태 코드>` | HTTP 오류 응답(예: `HTTP 503`, `HTTP 401`) |
| `HTTP 429 (<코드>)` | 요청 한도 초과(2026-11-27). SDK 예외에 짧은 기계 코드(`code`)가 있을 때만 괄호로 붙인다(예: `HTTP 429 (rate_limit_exceeded)`, `HTTP 429 (insufficient_quota)`). 코드는 소문자·숫자·밑줄 1~40자(`^[a-z0-9_]{1,40}$`)일 때만 쓰고, 없거나 형식이 다르면 `HTTP 429`만 남긴다. 다른 상태 코드에는 붙이지 않는다 |
| `응답에 usage 없음` / `응답에 유효한 usage 없음` | 응답은 받았지만 usage 가 없거나 잘못됨(임베딩 / 생성) |

- 오류 메시지 본문·응답 헤더는 남기지 않는다(키·조직 ID가 섞일 수 있다).
- 429 때의 동작(2026-11-27): 질의 임베딩은 5xx 와 같이 한 번 다시 부르고(`embedding.query_retries: 1`), 그래도 실패하면 키워드 검색만으로 이어 간다(`vector_fallback: true`). 설명서 키워드 결과가 0개여도 꼬리 병합이 키워드로 찾은 브로슈어 근거가 있으면 그 근거로 이어 가고, 둘 다 없을 때만 임베딩 오류로 끝난다(연결 오류·시간 초과·5xx 도 같다). `query_retries: 0`이면 바로 키워드 검색으로 간다. 생성 호출의 429 는 다시 부르지 않고 생성 오류로 끝난다(사유 형식만 위와 같다). 그 밖의 4xx(400·401·403·404 등)는 임베딩도 다시 부르지 않고 검색 오류로 끝난다.
- 키워드 검색만으로 답한 요청 찾기(2026-11-27): Agent API 응답에는 표시가 없다(HTTP 200, 보통 답과 같은 모양). 두 가지로 찾는다.
  - 서버 로그: 로거 `brag.team_agent_api`의 WARNING 한 줄 `vector_fallback request_id='<요청 ID>' failed_embedding_calls=<실패한 임베딩 호출 수> reasons=[<사유 목록>]`. 검색 기록의 `vector_fallback`이 참인 요청마다 한 줄이고(키워드 결과도 없어 HTTP 500 으로 끝난 요청 포함), 임베딩이 성공한 요청은 남기지 않는다. 요청 ID·호출 수·위 reason 형식의 사유만 남긴다(질문·답변·오류 본문 없음).
  - 이 파일(`logs/usage_calls.jsonl`): `kind: "embedding"` 줄이 있는데 `usage_received: true`인 줄이 하나도 없는 `request_id`는 벡터 검색 없이 처리한 요청이다(키워드 검색만으로 답했거나 검색 오류로 끝남). 실패 뒤 다시 불러 성공한 요청은 false 한 줄과 true 한 줄이라 여기에 들지 않는다.

## 7. 선택 근거 보완 (2026-11-27, 기본 꺼짐)

- `retrieval.context_brochure_min_hits`: 기존 쪽 묶음을 만든 후 브로슈어의 상위 직접 검색 hit 중 빠진 청크만 추가한다. 기존 본문 청크·각주·인용을 제거하지 않는다. 다른 모델 제외 목록을 유지하며 설명서·가이드에는 적용하지 않는다. `0`은 기존 조립 그대로다.
- `retrieval.context_same_page_procedure_chars`: budget 프로필의 단일 모델 절차 질문에서, 선택된 설명서 표 앵커와 같은 문서·쪽·절의 번호 절차를 한 근거 묶음에만 추가한다. 적용 모델·범위 출처가 같고 단계가 1부터 연속해야 한다. 단계 누락·중복·재시작, 다음 쪽으로 계속되는 번호 절차, 설정 메뉴 표는 건너뛴다. 파서의 `subsection`은 그림 번호를 포함할 수 있어 절차 경계로 사용하지 않는다. 값은 추가할 원본 청크의 글자 수 합 한도이며 `0`은 끔이다.
- 청크 파일과 레코드 형식은 변경하지 않는다. 보완된 `context_chunk_ids`에는 실제 본문에 추가한 원본 ID, `citation_chunk_ids`에는 그 인용 출처를 함께 넣는다. 생성 함수 호출 전에 처리하므로 `generation_context_chunk_ids`·실제 입력·반환 `sent_contexts`가 같은 근거를 가리킨다. 기존 근거 번호·앵커·선택 순서는 유지한다.
- 후보 값은 `configs/mixed_evidence.yaml`의 `3`·`600`이다. 실제 답변 정확도 검증 전 공식 기본값은 `0`·`0`으로 둔다. 전후 검색 검증은 PR #61의 도구·개발 자료가 준비된 환경에서 `python scripts/check_mixed_evidence.py`로 수행한다. 이 명령은 외부 API를 차단하고 저장 질의 벡터만 사용한다. 설정·코드 해시와 실패 기록, 실제 전달 원문은 무시되는 `runs/`에 보관한다.
- `retrieval.context_message_row_slot`(2026-11-27, `configs/official.yaml` 값 `true`. 코드 기본은 `false`. 실제 API 실측은 `AI_WORKLOG.md` 2026-11-27 23:40 기록. 위 두 값의 후보 값·검증 명령과는 상관없는 따로 있는 스위치다): budget 프로필에서 질문이 화면 메시지를 대괄호로 그대로 옮기고(`[문구]`) 대괄호 밖에 '메시지'·'오류'·'에러'가 있으며, 그 문구가 질문 모델의 오류 메시지 표 행(`chunk_type: table_row`, `cells`의 `오류 메시지` 칸, 적용 모델이 원문에 명시된 행)의 문구와 정확히 같을 때만 움직인다. 문구는 공백을 빼고 소문자로 바꾸고 끝 마침표를 뗀 뒤 견준다(`[A (B)]` 꼴은 전체·A·B, 두 글자 이상). 대괄호는 질문에 적힌 그대로 읽는다(모델명을 지우고 읽지 않는다). 부분 일치, 다른 모델에만 있는 문구, 어느 행에도 없는 문구, 따옴표로 옮긴 문구는 요청이 그대로다.
  - 검색 순위(`final_ranking`)와 근거 후보·근거 고르기는 바꾸지 않는다. 고르기가 끝난 뒤 그 행의 쪽(최대 2쪽)이 근거 후보에 있는데 고른 근거에 없으면, 낱말 채움이 가장 나중에 고른 근거를 그 쪽으로 바꾼다(근거 수 그대로. 앞 세 근거·모델 근거·비교 짝·참조·모델 절은 빼지 않고, 뺄 자리가 없으면 더한다). 모델을 둘 이상 묻는 질문은 빼지 않고 더하기만 한다(마지막 낱말 채움 근거가 다른 질문 모델의 근거일 수 있어서다). 후보에 없는 쪽은 넣지 않는다. 브로슈어 꼬리 병합이 근거를 바꿔 넣을 때(`replace`)도 일치 행의 쪽은 빼지 않는다. `context_budget_extra`가 켜져 있으면 자리를 내준 근거가 짧게 보내는 추가 근거로 다시 들어올 수 있다.
  - 근거 줄이기·더하기·짧게 보내기(`context_prune_from_rank`·`context_match_chars`·`context_group_tail_chars`·`context_budget_extra_chars`)는 끌 때와 똑같이 하고, 그것이 끝난 뒤 그 쪽 묶음에 빠져 있는 일치 행과, 행이 다음 쪽으로 이어지면(쪽 넘김 행) 그 이어지는 행을 문서 순서 자리에 넣는다. 그래서 그 묶음의 다른 청크는 끌 때와 같고, 행을 이미 보내던 요청은 한 글자도 달라지지 않는다. 다음 쪽을 따로 보내면 이어지는 행은 그 쪽 묶음에 두고, 꼬리 병합 `replace`가 그 다음 쪽 근거를 빼면 일치 행의 쪽 묶음에 둔다. 이어지는 행의 적용 모델에 그 행의 질문 모델이 모두 있어야 넣는다.
  - 표 사실·표 직답 경로, 청크 그대로 보내는 방식(`context_mode: chunk`), budget 이 아닌 프로필에는 쓰지 않는다. 지시 문장은 그대로다. 기록은 3.1절 `message_row_match`.
  - 알려진 한계: 대괄호로 묶은 메뉴·버튼 이름이 메시지 문구와 글자가 같으면 대괄호 밖에 위 낱말이 있는 메뉴 질문에서도 움직인다(지금 자료의 메시지 행 219개, 문구 키 212개 가운데 2개가 누르기·선택 단계의 대괄호 이름과 같다: 2026-11-27 검토 때 센 수). 그때 바뀌는 것은 낱말 채움 자리 하나다.
