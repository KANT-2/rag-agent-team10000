"""제품 브로슈어 스위치(retrieval.include_brochure_documents, 2026-11-26)를 실제 경로로 통과시키는 테스트.

임시 폴더의 가짜 조각 파일(설명서·가이드·브로슈어)과 가짜 임베딩, 가짜 OpenAI 클라이언트로 retrieve / answer / API 를
돌린다(API 키·원문 불필요, 네트워크 호출 없음). 브로슈어 조각은 실제 brochure_chunks.jsonl 과 같은 필드·모양으로
만들었다(글만 짧게 줄임). 생성 요청은 실제 OpenAIResponseGenerator 가 만든 그대로(instructions·input·schema)를 잡아 비교한다.

확인하는 것(PLAN.md 4장 Step 10):
1. 스위치 값이 true/false 가 아니면 거절한다.
2. 끄면 브로슈어 파일·configs/brochures.yaml 을 열지 않고, 파일이 있든 없든 검색·생성 요청이 같다.
3. 켰는데 파일이 없으면 warmup()·API 시작이 다시 만드는 명령을 알려 주며 멈춘다.
4. 옛 파일·겹치는 ID·없는 각주 ID 등은 ValueError.
5. 메모리에서만 note_chunk_ids·brochure_listed 로 바꾸고 파일은 그대로다.
6. brochures_for 의 경로 규칙(covered·mentioned).
7. 켜도 브로슈어로 보내지 않는 질문은 끈 때와 같은 요청이다.
8. 질문 모델이 없는 브로슈어 청크는 순위·근거·프롬프트·기록·인용 어디에도 없다(채널마다 k + len(drop) 개를 찾고 뺌).
9. 2모델 행(그룹 다이얼·메모리 전송)을 코드가 쓰는 답 경로가 읽지 않는다.
10. 브로슈어는 다음 쪽 이어짐·쪽을 넘은 행·앞쪽 안내가 없고 '[범위 근거: 원문 명시]'를 쓰지 않는다.
11. 7쪽 행 근거가 6쪽 각주 글·기록·인용을 함께 가져가고 API evidence 에 7쪽·6쪽이 나간다.
12. 브로슈어 규칙은 브로슈어 근거를 보낼 때만, 머리 이름은 '잉크젯 브로슈어'.
13. API Literal 과 공식 ID 목록이 같고, 브로슈어 질문이 HTTP 200 이다.
14. run_eval 의 data_identity.brochures 는 켰을 때만 있다.
15. 기본 설정은 켜져 있다(2026-11-27 실제 API 실측 뒤 include_brochure_documents: true).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import typing
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from brag import brochures as B  # noqa: E402
from brag import context_builder as cb  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models, official_document_ids  # noqa: E402
from brag.openai_models import (BUDGET_BROCHURE_DASH_RULE, BUDGET_BROCHURE_RULE, BUDGET_COMPLETE_RULE,  # noqa: E402
                                BUDGET_ITEM_INSTRUCTIONS)
from brag.retrieval import VectorRetriever  # noqa: E402
from brag.tracing import Trace  # noqa: E402

CACHED = ("_main_chunks", "_companion_chunks", "_brochure_chunks", "_chunks", "_bm25", "_bm25_all", "_vector",
          "_vector_all", "_page_index", "_spec_bm25", "_spec_bm25_all", "_section_bm25", "_question_bm25",
          "_procedure_index", "_spec_row_label_patterns", "_brochure_drop_ids", "_embedder")
BROCHURE_CACHED = ("_config", "brochure_documents", "search_settings")
# 이 파일의 테스트는 한 색인 방식(search.merge: unified, 8457ee5 동작)을 확인한다. 저장소 기본값은 2026-11-27부터 tail 이라
# Sandbox 가 merge 만 unified 로 고정한다(다른 search 값은 파일 그대로). tail 은 tests/test_brochure_tail.py 가 확인한다.
_REAL_BROCHURES = B._config.__wrapped__()
UNIFIED_BROCHURES = {**_REAL_BROCHURES, "search": {**_REAL_BROCHURES["search"], "merge": "unified"}}


def clear():
    for name in CACHED:
        getattr(op, name).cache_clear()
    for name in BROCHURE_CACHED:
        getattr(B, name).cache_clear()


INK = ["DCP-T530DW", "DCP-T730DW", "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"]
LAS = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]
T730, T830, T930, L2805 = "DCP-T730DW", "DCP-T830DW", "MFC-T930DW", "MFC-L2805DW"


def chunk(doc, page, seq, text, models, **extra):
    return {"chunk_id": f"{doc}:p{page:04d}:{seq:03d}", "document_id": doc, "page_pdf": page, "page_pdf_end": page,
            "chunk_type": "text", "section_path": ["설치"], "section_title": "설치", "subsection": "",
            "applicable_models": models, "models_source": "document_default", "text": text,
            "title": "t", "source_url": "https://example.invalid/x.pdf", **extra}


OFFICIAL = {"inkjet_bro_ko": "BRO-INKJET-T830", "laser_bro_ko": "BRO-LASER-L2805"}


def bro(doc, page, seq, subsection, body, models, *, cells=None, notes=(), source=None, section="사양표", **extra):
    """brochure_ingest 가 만드는 모양의 브로슈어 조각(파일에 쓰는 그대로: footnote_chunk_ids, 원래 models_source)."""
    out = {"chunk_id": f"{doc}:p{page:04d}:{seq:03d}", "document_id": doc, "official_document_id": OFFICIAL[doc],
           "document_type": "product_brochure_pdf", "title": "브로슈어", "source_url": "https://example.invalid/b.pdf",
           "collected_at": "2026-11-26", "version": "test", "chunker_version": "brochure-0.2",
           "page_pdf": page, "page_pdf_end": page, "page_label": str(page), "section_path": ["브로슈어", section],
           "section_title": section, "subsection": subsection, "chunk_type": "table_row" if cells else "text",
           "applicable_models": list(models),
           "models_source": source or ("table_cell_models" if cells else "unresolved"),
           "mentioned_models": list(models) if cells else [],
           "text": f"브로슈어 > {section} > {subsection}\n{body}"}
    if cells:
        out["cells"] = cells
    if notes:
        out["footnote_chunk_ids"] = list(notes)
    out.update(extra)
    return out


MANUAL = [
    chunk("inkjet_ko", 10, 1, "설치\n잉크 탱크에 잉크를 채우는 방법 설명서", INK),
    chunk("inkjet_ko", 11, 1, "설치\n용지 넣기 설명서 본문", INK),
    chunk("inkjet_ko", 460, 1, "사양\n인쇄 사양 설명서 본문: 인쇄 해상도와 인쇄 속도는 모델에 따라 다릅니다", INK,
          section_path=["부록", "사양"], section_title="사양"),
    chunk("laser_ko", 20, 1, "설치\n토너 카트리지 설치 방법 설명서", LAS),
    chunk("laser_ko", 21, 1, "설치\n용지 넣기 레이저 설명서 본문", LAS),
]
GUIDE = [
    chunk("inkjet_qsg_ko", 3, 1, "설치\n잉크 탱크에 잉크를 채우는 방법 빠른 설정 가이드 단계", INK),
    chunk("laser_qsg_ko", 2, 1, "설치\n토너 카트리지 설치 방법 빠른 설정 가이드 단계", LAS),
]
NOTE_I = "inkjet_bro_ko:p0006:003"
NOTE_VI = "inkjet_bro_ko:p0006:004"
B6_SPEED = bro("inkjet_bro_ko", 6, 1, "컬러 인쇄 기능", "인쇄 속도 (ESAT) (각주 i) | DCP-T730DW: 최대 16.0 ipm(흑백)",
               [T730], cells={"항목": "인쇄 속도 (ESAT)(i)", T730: "최대 16.0 ipm(흑백)"}, notes=[NOTE_I])
B6_TRAY = bro("inkjet_bro_ko", 6, 2, "용지 처리", "용지함 용량 | DCP-T730DW: 최대 100매",
              [T730], cells={"항목": "용지함 용량", T730: "최대 100매"})
B6_NOTE_I = bro("inkjet_bro_ko", 6, 3, "측정 조건 및 각주",
                "각주 i: ISO/IEC 24734 기준. 자세한 내용은 www.brother.com/rd/printspeed를 참조하세요.",
                [T730, T830, T930], footnote_key="i")
B6_NOTE_VI = bro("inkjet_bro_ko", 6, 4, "측정 조건 및 각주", "각주 vi: ITU-T Test Chart No 1/MMR 기준.",
                 [T730, T830, T930], footnote_key="vi")
B7_SPEED = bro("inkjet_bro_ko", 7, 1, "컬러 인쇄 기능",
               "인쇄 속도(ESAT) (각주 i) | DCP-T830DW / MFC-T930DW: 최대 17.0 ipm(흑백)", [T830, T930],
               cells={"항목": "인쇄 속도(ESAT)(i)", T830: "최대 17.0 ipm(흑백)", T930: "최대 17.0 ipm(흑백)"},
               notes=[NOTE_I])
B7_TRAY = bro("inkjet_bro_ko", 7, 2, "용지 처리", "용지함 용량 | DCP-T830DW / MFC-T930DW: 최대 150매",
              [T830, T930], cells={"항목": "용지함 용량", T830: "최대 150매", T930: "최대 150매"})
B7_GROUP = bro("inkjet_bro_ko", 7, 3, "팩스 기능", "그룹 다이얼 | DCP-T830DW: - | MFC-T930DW: 최대 6개 그룹",
               [T830, T930], cells={"항목": "그룹 다이얼", T830: "-", T930: "최대 6개 그룹"})
B7_MEMORY = bro("inkjet_bro_ko", 7, 4, "팩스 기능",
                "메모리 전송(vi) / 용지 부족 수신 (각주 vi) | DCP-T830DW: - | MFC-T930DW: 최대 170매", [T830, T930],
                cells={"항목": "메모리 전송(vi) / 용지 부족 수신", T830: "-", T930: "최대 170매"}, notes=[NOTE_VI])
B1_INTRO = bro("inkjet_bro_ko", 1, 1, "표지", "DCP-T830DW 무한잉크 복합기 소개", [T830], source="model_group",
               section="제품 소개")
L5_SPEED = bro("laser_bro_ko", 5, 1, "인쇄", "인쇄 속도 (각주 1) | MFC-L2805DW: 최대 34ppm", [L2805],
               cells={"항목": "인쇄 속도(1)", L2805: "최대 34ppm"}, notes=["laser_bro_ko:p0005:002"])
L5_NOTE = bro("laser_bro_ko", 5, 2, "측정 조건 및 각주", "각주 1: ISO/IEC 24734 기준.", [L2805], footnote_key="1")
BROCHURE = [B1_INTRO, B6_SPEED, B6_TRAY, B6_NOTE_I, B6_NOTE_VI, B7_SPEED, B7_TRAY, B7_GROUP, B7_MEMORY,
            L5_SPEED, L5_NOTE]
T730_ONLY = {B6_SPEED["chunk_id"], B6_TRAY["chunk_id"]}

KEYS = ["잉크", "토너", "용지", "가이드", "인쇄", "속도", "팩스", "메모리"]


class Encoder:
    """가짜 임베딩(낱말 있음/없음 + 작은 공통 값). 부른 글 목록을 calls 에 남긴다."""

    def __init__(self):
        self.calls = []

    def __call__(self, texts, **_):
        self.calls.append(list(texts))
        rows = [[float(k in t) for k in KEYS] + [0.05] for t in texts]
        m = np.array(rows, dtype="float32")
        return m / np.linalg.norm(m, axis=1, keepdims=True)


def jsonl(rows) -> str:
    return "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in rows)


class Sandbox:
    """임시 폴더에 조각 파일을 만들고 op 의 경로를 그쪽으로 돌린다(실제 data/, indexes/ 는 건드리지 않는다)."""

    def __init__(self, brochures: bool, brochure_rows=None, write_brochure_file: bool = True, **retrieval):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        processed = self.root / "data" / "processed"
        processed.mkdir(parents=True)
        self.chunks = processed / "chunks.jsonl"
        self.companion = processed / "companion_chunks.jsonl"
        self.brochure = processed / "brochure_chunks.jsonl"
        self.chunks.write_text(jsonl(MANUAL), encoding="utf-8")
        self.companion.write_text(jsonl(GUIDE), encoding="utf-8")
        if write_brochure_file:
            self.brochure.write_text(jsonl(BROCHURE if brochure_rows is None else brochure_rows), encoding="utf-8")
        self.encoder = Encoder()
        self.patches = [
            patch.object(op, "ROOT", self.root),
            patch.object(op, "CHUNKS_PATH", self.chunks),
            patch.object(op, "COMPANION_CHUNKS_PATH", self.companion),
            patch.object(op, "BROCHURE_CHUNKS_PATH", self.brochure),
            patch.dict(op.CONFIG["retrieval"], include_companion_documents=True,
                       include_brochure_documents=brochures, **retrieval),
            patch.object(op, "_embedder", return_value=self.encoder),
            # 설명서·가이드 ID 만 둔 채로 시작하고(앞선 테스트가 실제 파일로 켠 로더를 돌렸어도), 켠 로더가 더한
            # 브로슈어 ID 는 테스트 뒤에 되돌린다.
            patch.dict(op.OFFICIAL_DOCUMENT_IDS, official_document_ids(), clear=True),
            patch.object(B, "_config", return_value=UNIFIED_BROCHURES),
        ]

    def __enter__(self):
        clear()
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()
        clear()
        self.tmp.cleanup()


class FakeOpenAI:
    """openai 모듈 대신 넣는 가짜. responses.create 의 인자(실제 요청)를 requests 에 남기고 정해진 답을 돌려준다.
    cite(요청) 가 답의 근거 번호를 고른다(기본 1)."""

    class APITimeoutError(Exception):
        pass

    class APIConnectionError(Exception):
        pass

    class APIStatusError(Exception):
        pass

    def __init__(self, cite=None):
        self.requests = []
        self.cite = cite or (lambda request: 1)

    def OpenAI(self, **_):   # noqa: N802 - openai.OpenAI 와 같은 이름
        return SimpleNamespace(responses=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        if request["text"]["format"]["name"] == "brother_rag_answer_items":
            payload = {"items": [{"topic": "질문", "status": "answered", "answer": "가짜 답입니다.",
                                  "used_evidence": [self.cite(request)]}]}
        else:
            payload = {"status": "answered", "answer": "가짜 답입니다.", "used_evidence": [1]}
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=100, output_tokens=10), _request_id="req-test",
                               model=request["model"], id="resp-test", status="completed",
                               output_text=json.dumps(payload, ensure_ascii=False))


def cite_header(pattern: str):
    """프롬프트에서 머리가 pattern 인 근거 번호를 고른다(없으면 1)."""
    def cite(request):
        found = re.search(rf"\[근거 (\d+)\] {pattern}", request["input"])
        return int(found[1]) if found else 1
    return cite


def run_answer(question: str, cite=None):
    """지금 Sandbox 설정으로 answer() 를 돌린다. (결과, trace, 생성 요청 목록, 질의 임베딩 목록)."""
    fake = FakeOpenAI(cite)
    with patch.dict(sys.modules, {"openai": fake}):
        generator = op._generator.__wrapped__()   # 운영과 같은 설정으로 만든 생성기(클라이언트만 가짜)
    op._vector()   # 조각 임베딩을 먼저 만들어 두고, 아래에서는 질의 임베딩만 센다
    if op._use_brochures():
        op._vector_all()
    encoder = op._embedder()
    encoder.calls.clear()
    trace = Trace()
    with patch.object(op, "_generator", return_value=generator):
        result = op.answer({"question": question, "question_id": "q"}, trace)
    return result, trace, fake.requests, list(encoder.calls)


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def all_ids(trace) -> set[str]:
    """trace.retrieval 에 나온 청크 ID 전부(후보·최종 순위·page_hits·근거 묶음·보낸 근거)."""
    text = dumps(trace.retrieval)
    return set(re.findall(r"[a-z_]+_ko:p\d{4}:\d{3}", text))


# ---------------------------------------------------------------- 1, 15. 스위치 값
class Switch(unittest.TestCase):
    def run_import(self, value):
        env = dict(os.environ, BRAG_OFFICIAL_RETRIEVAL=value, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        code = ("import sys; sys.path.insert(0, 'src'); from brag import official_pipeline as op; "
                "print(op._use_brochures(), op.CONFIG['retrieval']['include_brochure_documents'])")
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def test_bad_switch_value_rejected(self):   # 1
        with self.assertRaises(ValueError) as caught:
            op._validate_retrieval_config({**op.CONFIG["retrieval"], "include_brochure_documents": "yes"})
        self.assertIn("include_brochure_documents", str(caught.exception))
        for value in ('{"include_brochure_documents": "yes"}', '{"include_brochure_documents": 1}'):
            out = self.run_import(value)
            self.assertNotEqual(out.returncode, 0, (value, out.stdout))
            self.assertIn("include_brochure_documents", out.stderr)
        out = self.run_import('{"include_brochure_documents": true}')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "True True")

    def test_default_config_is_on(self):   # 15 (2026-11-27 실제 API 실측 뒤 기본값을 true 로 바꿈)
        out = self.run_import("{}")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "True True")


# ---------------------------------------------------------------- 2, 7. 끔 / 켜도 보내지 않는 질문
class OffIdentity(unittest.TestCase):
    def test_off_never_opens_brochure_files(self):   # 2
        real_load = op.load_chunks

        def load(path):
            if Path(path) == op.BROCHURE_CHUNKS_PATH:
                raise AssertionError("끈 상태에서 브로슈어 조각 파일을 읽었습니다")
            return real_load(path)

        def no_config():
            raise AssertionError("끈 상태에서 configs/brochures.yaml 을 읽었습니다")

        runs = []
        for write in (True, False):
            with Sandbox(False, write_brochure_file=write), patch.object(op, "load_chunks", side_effect=load), \
                    patch.object(B, "_config", side_effect=no_config):
                chunks = op._chunks()[0]
                self.assertEqual(chunks, MANUAL + GUIDE)
                self.assertIs(op._base_chunks(), chunks)
                self.assertEqual(op._brochure_chunks(), [])
                self.assertEqual(op._brochure_drop_ids((T830,)), frozenset())
                self.assertEqual(set(op.OFFICIAL_DOCUMENT_IDS), set(official_document_ids()))
                result, trace, requests, queries = run_answer("DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?")
                for key in ("brochure_documents", "brochure_dropped"):
                    self.assertNotIn(key, trace.retrieval)
                self.assertFalse(any("_bro_" in cid for cid in all_ids(trace)))
                self.assertNotIn(BUDGET_BROCHURE_RULE.strip(), dumps(requests))
                runs.append(dumps([result, trace.retrieval, requests, queries]))
        self.assertEqual(runs[0], runs[1])   # 브로슈어 파일이 있든 없든 같은 검색·생성 요청

    def test_on_unrouted_question_sends_same_request_as_off(self):   # 7
        for question in ("HL-L2464DW 토너 카트리지 설치 방법", "DCP-T530DW 잉크 채우는 방법",
                         "DCP-T830DW와 DCP-T530DW 용지 넣기 방법"):
            runs = []
            for on in (False, True):
                with Sandbox(on):
                    result, trace, requests, queries = run_answer(question)
                    runs.append(dumps([result, trace.retrieval, requests, queries]))
                    if on:
                        self.assertEqual(op.brochures_for(detect_models(question)["targets"], question), [])
            self.assertEqual(runs[0], runs[1], question)


# ---------------------------------------------------------------- 3, 4, 5. 로더
class Loader(unittest.TestCase):
    def test_on_missing_file_stops_warmup_and_api_startup(self):   # 3
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        with Sandbox(True, write_brochure_file=False):
            with self.assertRaises(FileNotFoundError) as caught:
                op.warmup()
            self.assertIn("build_brochure_chunks.py", str(caught.exception))
            self.assertIn("include_brochure_documents", str(caught.exception))
            with patch.dict(os.environ):
                os.environ.pop("BRAG_SKIP_OFFICIAL_WARMUP", None)
                with self.assertRaises(FileNotFoundError):
                    with TestClient(api.app):
                        pass

    def test_bad_files_rejected(self):   # 4
        renamed = dict(B7_SPEED, document_id="other_bro_ko", chunk_id="other_bro_ko:p0007:001")
        stale = dict(B7_SPEED, official_document_id="BRO-INKJET-OLD")
        wrong_type = dict(B7_SPEED, document_type="user_manual_pdf")
        overlap = dict(B7_SPEED, chunk_id=MANUAL[0]["chunk_id"])
        dangling = dict(B7_SPEED, footnote_chunk_ids=["inkjet_bro_ko:p0006:099"])
        def swap(new: dict) -> list[dict]:
            # 같은 청크(B7_SPEED) 자리를 바꾼다. 앞에 더하면 chunk_id 가 겹쳐 중복 검사가 대신 걸린다(2026-11-27 검토).
            return [new if c is B7_SPEED else c for c in BROCHURE]

        # 경우마다 그 검사의 메시지로 확인한다(다른 검사가 대신 걸려도 통과하지 않게).
        cases = {
            "등록 안 된 document_id": ([renamed, *BROCHURE[1:]], "브로슈어가 아닌 document_id"),
            "옛 official_document_id": (swap(stale), "official_document_id 가 configs/brochures.yaml 과 다릅니다"),
            "document_type": (swap(wrong_type), "document_type 은"),
            "중복 chunk_id": ([*BROCHURE, BROCHURE[0]], "chunk_id 가 중복되거나"),
            "설명서와 겹치는 chunk_id": ([*BROCHURE, overlap], "chunk_id 가 중복되거나"),
            "없는 각주 ID": (swap(dangling), "footnote_chunk_ids 가 없는 청크"),
            "빈 파일": ([], "비어 있습니다"),
        }
        for name, (rows, message) in cases.items():
            with self.subTest(name), Sandbox(True, brochure_rows=rows):
                with self.assertRaisesRegex(ValueError, re.escape(message)):
                    op._brochure_chunks()

    def test_loader_view_changes_memory_only(self):   # 5
        with Sandbox(True) as box:
            before = hashlib.sha256(box.brochure.read_bytes()).hexdigest()
            view = op._brochure_chunks()
            self.assertEqual([c["chunk_id"] for c in view], [c["chunk_id"] for c in BROCHURE])
            self.assertFalse(any("footnote_chunk_ids" in c for c in view))
            self.assertEqual({c["models_source"] for c in view}, {"brochure_listed"})
            by_id = {c["chunk_id"]: c for c in view}
            for original in BROCHURE:
                item = by_id[original["chunk_id"]]
                self.assertEqual(item["brochure_models_source"], original["models_source"])
                self.assertEqual(item.get("note_chunk_ids"), original.get("footnote_chunk_ids"))
                self.assertEqual({k: v for k, v in item.items()
                                  if k not in {"models_source", "brochure_models_source", "note_chunk_ids"}},
                                 {k: v for k, v in original.items()
                                  if k not in {"models_source", "footnote_chunk_ids"}})
            self.assertEqual(hashlib.sha256(box.brochure.read_bytes()).hexdigest(), before)
            self.assertIn("footnote_chunk_ids", json.loads(box.brochure.read_text(encoding="utf-8").splitlines()[1]))
            self.assertEqual(op.OFFICIAL_DOCUMENT_IDS["inkjet_bro_ko"], "BRO-INKJET-T830")
            self.assertEqual(op.OFFICIAL_DOCUMENT_IDS["laser_bro_ko"], "BRO-LASER-L2805")
            # 브로슈어는 맨 뒤(설명서·가이드의 읽는 순서 위치가 그대로), 사전 색인은 설명서·가이드만
            chunks = op._chunks()[0]
            self.assertEqual([c["chunk_id"] for c in chunks[:len(MANUAL) + len(GUIDE)]],
                             [c["chunk_id"] for c in MANUAL + GUIDE])
            self.assertEqual(op._base_chunks(), MANUAL + GUIDE)
            self.assertEqual(len(op._bm25().chunks), len(MANUAL) + len(GUIDE))
            self.assertEqual(len(op._bm25_all().chunks), len(MANUAL) + len(GUIDE) + len(BROCHURE))
            self.assertFalse(any(op.is_brochure(c) for c in op._spec_bm25().chunks))
            self.assertTrue(any(op.is_brochure(c) for c in op._spec_bm25_all().chunks))
            self.assertFalse(any("_bro_" in c["chunk_id"] for _, c in op._procedure_index()))


# ---------------------------------------------------------------- 6. 경로 규칙
class Routing(unittest.TestCase):
    def setUp(self):
        clear()

    def tearDown(self):
        clear()

    def test_brochures_for_covered(self):   # 6
        cases = [
            ([T830], "인쇄 속도는?", ["inkjet_bro_ko"]),
            ([T830, "DCP-T530DW"], "인쇄 속도 비교", []),
            ([L2805, T730], "인쇄 속도 비교", ["laser_bro_ko", "inkjet_bro_ko"]),
            (["DCP-T835DW"], "인쇄 속도는?", []),
            (["MFC-L2885DW"], "인쇄 속도는?", []),
            ([], "인쇄 속도는?", []),
            ([], "브로슈어에 나온 인쇄 속도는?", ["inkjet_bro_ko", "laser_bro_ko"]),
            ([T830, "DCP-T530DW"], "카탈로그에 나온 인쇄 속도 비교", ["inkjet_bro_ko"]),
        ]
        self.assertEqual(B.search_settings()["routing"], "covered")
        for targets, question, expected in cases:
            self.assertEqual(B.brochures_for(targets, question), expected, (targets, question))
        self.assertEqual(B.brochure_family(), {"inkjet_bro_ko": "inkjet_ko", "laser_bro_ko": "laser_ko"})
        self.assertEqual(B.brochure_official_ids(), OFFICIAL)

    def test_brochures_for_mentioned_and_bad_routing(self):   # 6
        config = B._config()
        with patch.object(B, "_config", return_value={**config, "search": {**config["search"], "routing": "mentioned"}}):
            B.search_settings.cache_clear()
            self.assertEqual(B.brochures_for([T830], "인쇄 속도는?"), [])
            self.assertEqual(B.brochures_for([T830], "브로슈어에 나온 인쇄 속도는?"), ["inkjet_bro_ko"])
            self.assertEqual(B.brochures_for([], "카탈로그 인쇄 속도"), ["inkjet_bro_ko", "laser_bro_ko"])
        for search in ({"question_terms": ["브로슈어"], "routing": "always"}, {"question_terms": []},
                       {"question_terms": "브로슈어"}):
            with patch.object(B, "_config", return_value={**config, "search": search}):
                B.search_settings.cache_clear()
                with self.assertRaises(ValueError):
                    B.brochures_for([T830], "인쇄 속도는?")
        B.search_settings.cache_clear()


# ---------------------------------------------------------------- 8. 질문 모델 거르기
class ModelFilter(unittest.TestCase):
    def test_other_model_chunks_never_reach_anything(self):   # 8
        with Sandbox(True):
            result, trace, requests, _ = run_answer("DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?",
                                                    cite=cite_header("잉크젯 브로슈어 PDF 7"))
            r = trace.retrieval
            self.assertEqual(r["brochure_documents"], ["inkjet_bro_ko"])
            self.assertEqual(r["search_documents"], ["inkjet_ko", "inkjet_qsg_ko", "inkjet_bro_ko"])
            drop = op._brochure_drop_ids((T830,))
            self.assertTrue(T730_ONLY <= drop)
            self.assertEqual(r["brochure_dropped"], len(drop))
            self.assertIn(B7_SPEED["chunk_id"], [i["chunk_id"] for i in r["final_ranking"]])
            # 순위·page_hits·근거 묶음·보낸 근거·인용·프롬프트 어디에도 DCP-T730DW 전용 행이 없다
            self.assertFalse(all_ids(trace) & drop)
            self.assertFalse({c["chunk_id"] for c in result["citations"]} & drop)
            self.assertNotIn("최대 16.0 ipm", dumps(requests))
            self.assertNotIn("최대 100매", dumps(requests))   # B6_TRAY(DCP-T730DW)도 채움으로 들어오지 않는다
            self.assertFalse(any("laser_bro_ko" in cid for cid in all_ids(trace)))

    def test_over_fetch_equals_filtered_full_ranking(self):   # 8
        question = "DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?"
        with Sandbox(True, per_retriever_k=2):
            op._vector_all()
            trace = Trace()
            op.retrieve(question, detect_models(question), trace)
            r = trace.retrieval
            drop = op._brochure_drop_ids((T830,))
            docs = r["search_documents"]

            def expected(hits):
                kept = [h for h in hits if h["chunk_id"] not in drop][:2]
                return [{**h, "rank": n} for n, h in enumerate(kept, 1)]

            full = 10 ** 6
            self.assertEqual(r["candidates"]["bm25_original"], expected(op._bm25_all().search(question, k=full, doc_ids=docs)))
            vector_full = op._vector_all().search(question, k=full, doc_ids=docs)
            self.assertEqual(r["candidates"]["vector_original"], expected(vector_full))
            if "bm25_spec_labels" in r["candidates"]:
                rewritten = (r["query_rewrite"] or {}).get("rewritten") or question
                self.assertEqual(r["candidates"]["bm25_spec_labels"],
                                 expected(op._spec_bm25_all().search(rewritten, k=full, doc_ids=docs)))
            # 다른 모델 열의 행이 앞자리를 차지하던 순위였다(거르지 않으면 2위 안에 든다: 시험이 뜻이 있는지 확인)
            self.assertTrue(any(h["chunk_id"] in drop for h in vector_full[:2]))
            # 벡터 채널은 그 청크를 처음부터 뺀 색인에서 찾은 것과 점수까지 같다
            kept_chunks = [c for c in op._chunks()[0] if c["chunk_id"] not in drop]
            plain = VectorRetriever(kept_chunks, op._embedder()).search(question, k=2, doc_ids=docs)
            self.assertEqual(r["candidates"]["vector_original"], plain)

    def test_drop_hits(self):
        hits = [{"chunk_id": c, "rank": n, "score": 1.0 / n} for n, c in enumerate("abcde", 1)]
        self.assertIs(op._drop_hits(hits, frozenset(), 2), hits)
        self.assertEqual(op._drop_hits(hits, frozenset({"a", "c"}), 2),
                         [{"chunk_id": "b", "rank": 1, "score": 0.5}, {"chunk_id": "d", "rank": 2, "score": 0.25}])

    def test_page_contexts_leave_out_dropped_brochure_chunks(self):   # 8 (build_page_contexts 의 drop_ids)
        drop = frozenset(T730_ONLY)
        kwargs = {"page_chars": 2000, "max_hits_per_page": 3}
        final = [{"chunk_id": NOTE_I, "page_hits": [B6_SPEED["chunk_id"], NOTE_VI]}]
        for chunks, brochure in (([view(c) for c in (B6_SPEED, B6_TRAY, B6_NOTE_I, B6_NOTE_VI)], True),
                                 ([as_manual(view(c)) for c in (B6_SPEED, B6_TRAY, B6_NOTE_I, B6_NOTE_VI)], False)):
            index, by_id = cb.PageIndex(chunks), {c["chunk_id"]: c for c in chunks}
            loose = cb.build_page_contexts(final, by_id, index, **kwargs)
            self.assertTrue(drop <= set(loose[0]["context_chunk_ids"]))   # 거르지 않으면 같은 쪽 DCP-T730DW 행이 들어온다
            kept = cb.build_page_contexts(final, by_id, index, drop_ids=drop, **kwargs)
            dropped_anchor = cb.build_page_contexts([{"chunk_id": B6_SPEED["chunk_id"]}], by_id, index,
                                                    drop_ids=drop, **kwargs)
            if brochure:
                self.assertEqual(kept[0]["context_chunk_ids"], [NOTE_I, NOTE_VI])
                self.assertEqual(dropped_anchor, [])
            else:   # 설명서 쪽에는 drop_ids 를 쓰지 않는다
                self.assertEqual(kept, loose)
                self.assertEqual(len(dropped_anchor), 1)


# ---------------------------------------------------------------- 9, 10. 코드 답 경로·묶음 보호
def view(c: dict) -> dict:
    """로더가 메모리에서 만드는 모양(note_chunk_ids, brochure_listed)."""
    item = {k: v for k, v in c.items() if k != "footnote_chunk_ids"}
    if c.get("footnote_chunk_ids"):
        item["note_chunk_ids"] = list(c["footnote_chunk_ids"])
    return {**item, "brochure_models_source": c["models_source"], "models_source": "brochure_listed"}


def as_manual(c: dict) -> dict:
    """같은 조각을 브로슈어가 아닌 설명서 조각으로 바꾼 것(가드가 없으면 어떻게 되는지 보이기 위한 비교용)."""
    return {k: v for k, v in c.items() if k not in {"document_type", "official_document_id",
                                                     "brochure_models_source", "note_chunk_ids"}} | {
        "models_source": "table_cell_models"}


def page_context(c: dict) -> dict:
    return {**c, "context_chunk_ids": [c["chunk_id"]], "citation_chunk_ids": [c["chunk_id"]],
            "anchor_applicable_models": c["applicable_models"], "anchor_models_source": c["models_source"]}


class CodeAnswers(unittest.TestCase):
    def test_two_model_rows_are_not_read_by_code(self):   # 9
        group, memory = view(B7_GROUP), view(B7_MEMORY)
        self.assertIsNone(op._comparison_row_key(page_context(group)))
        self.assertIsNotNone(op._comparison_row_key(page_context(as_manual(group))))   # 가드가 없으면 키가 생긴다

        question = "DCP-T830DW 팩스 메모리 전송 용지 부족 수신은?"
        for row, expect_none in ((memory, True), (as_manual(memory), False)):
            with patch.object(op, "_page_index", return_value=cb.PageIndex([row])):
                match = op._spec_row_match(question, T830, [page_context(row)])
            if expect_none:
                self.assertIsNone(match)
            else:   # 설명서 행으로 읽으면 MFC-T930DW 값을 DCP-T830DW 값으로 돌려준다(문제 6)
                self.assertEqual(match[2], "최대 170매")

        blank = dict(memory, cells={**memory["cells"], T830: ""})   # DCP-T830DW 칸이 빈 2모델 행
        question = "DCP-T830DW 메모리 전송(vi) / 용지 부족 수신 사양은?"   # 행 제목 전체를 말하는 사양 질문
        for row, expect_none in ((blank, True), (as_manual(blank), False)):
            with patch.object(op, "_page_index", return_value=cb.PageIndex([row])):
                literal = op._direct_specification(question, T830, [page_context(row)])
            if expect_none:
                self.assertIsNone(literal)
            else:
                self.assertEqual(literal[2], "최대 170매")

    def test_brochure_question_skips_code_written_answers(self):   # 9 (answer 경로)
        with Sandbox(True):
            with patch.object(op, "find_manual_fact", side_effect=AssertionError("표 사실 찾기")), \
                    patch.object(op, "_spec_row_match", side_effect=AssertionError("표 직답")):
                result, trace, requests, _ = run_answer("DCP-T830DW 브로슈어에 나온 인쇄 속도(ESAT)는?",
                                                        cite=cite_header("잉크젯 브로슈어 PDF 7"))
            self.assertEqual(result["status"], "answered")
            self.assertEqual(trace.retrieval["answer_route"], "rag")


class ContextGuards(unittest.TestCase):
    def test_no_continuation_or_carried_rows_for_brochures(self):   # 10
        p6, p7 = view(B6_TRAY), view(dict(B7_TRAY, cells={"항목": "", T830: "최대 150매", T930: "최대 150매"}))
        scope_note = view(bro("inkjet_bro_ko", 5, 1, "용지 처리", "이 기능은 MFC 모델에서 사용할 수 있습니다.", [T930]))
        for chunks, brochure in (([scope_note, p6, p7], True), ([as_manual(scope_note), as_manual(p6), as_manual(p7)], False)):
            index = cb.PageIndex(chunks)
            by_id = {c["chunk_id"]: c for c in chunks}
            following = cb.continuation_chunks(chunks[1], ("inkjet_bro_ko", 6), index, 400)
            previous = cb.continued_row(chunks[2], index)
            carried = cb.carried_scope_notes([chunks[1]["chunk_id"]], ("inkjet_bro_ko", 6), index, by_id)
            if brochure:
                self.assertEqual((following, previous, carried), ([], None, []))
            else:   # 설명서 조각이면 셋 다 일어난다(가드가 실제로 막는 일)
                self.assertEqual([c["chunk_id"] for c in following], [chunks[2]["chunk_id"]])
                self.assertEqual(previous["chunk_id"], chunks[1]["chunk_id"])
                self.assertEqual([c["chunk_id"] for c in carried], [chunks[0]["chunk_id"]])

    def test_scope_tag_and_no_other_page_rows_in_pipeline(self):   # 10
        with Sandbox(True):
            result, trace, requests, _ = run_answer("DCP-T730DW 용지함 용량은?", cite=cite_header("잉크젯 브로슈어 PDF 6"))
            sent = [entry for call in trace.retrieval["generation_context_chunk_ids"] for entry in call]
            brochure = [entry for entry in sent if any(c.startswith("inkjet_bro_ko:p0006") for c in entry["chunk_ids"])]
            self.assertTrue(brochure)
            self.assertFalse(any(c.startswith("inkjet_bro_ko:p0007") for entry in sent for c in entry["chunk_ids"]))
            prompt = requests[-1]["input"]
            block = prompt.split("잉크젯 브로슈어 PDF 6", 1)[1].split("[근거", 1)[0]
            self.assertIn("[브로슈어 기재 모델: DCP-T730DW; 다른 모델 미지원 근거 아님]", block)
            self.assertNotIn("[범위 근거: 원문 명시", block)
            self.assertNotIn("[적용 모델:", block)
            self.assertNotIn("(PDF 7쪽", block)

    def test_brochure_tag_written_once_per_run(self):   # 10
        rows = [view(B7_SPEED), view(B7_TRAY), view(B7_GROUP)]
        text = cb.render_members(rows)[0]
        self.assertEqual(text.count("[브로슈어 기재 모델: DCP-T830DW, MFC-T930DW; 다른 모델 미지원 근거 아님]"), 1)
        note = view(B6_NOTE_I)
        self.assertIn("(모델 범위 미확정)", cb.render_members([note])[0])


# ---------------------------------------------------------------- 11. 각주
class Notes(unittest.TestCase):
    def test_attach_notes_unit(self):
        rows = {c["chunk_id"]: view(c) for c in BROCHURE}
        manual = page_context(MANUAL[0])
        context = {**page_context(rows[B7_SPEED["chunk_id"]]), "text": "행 글"}
        same = [manual]
        self.assertIs(cb.attach_brochure_notes(same, rows), same)   # 브로슈어 근거가 없으면 같은 목록
        out = cb.attach_brochure_notes([manual, context], rows)
        self.assertIs(out[0], manual)
        self.assertEqual(out[1]["text"], "행 글\n(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준. "
                                         "자세한 내용은 www.brother.com/rd/printspeed를 참조하세요.")
        self.assertEqual(out[1]["footnote_chunk_ids"], [NOTE_I])
        self.assertEqual(out[1]["citation_chunk_ids"], [B7_SPEED["chunk_id"], NOTE_I])
        # 이미 묶음에 든 각주, 질문 모델이 없는 각주는 붙이지 않는다
        with_note = {**context, "context_chunk_ids": [B7_SPEED["chunk_id"], NOTE_I]}
        self.assertEqual(cb.attach_brochure_notes([with_note], rows)[0]["text"], "행 글")
        self.assertEqual(cb.attach_brochure_notes([context], rows, frozenset({NOTE_I}))[0]["text"], "행 글")

    def test_p7_row_cites_p6_note_through_api(self):   # 11
        from app import team_agent_api as api

        with Sandbox(True):
            result, trace, requests, _ = run_answer("DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?",
                                                    cite=cite_header("잉크젯 브로슈어 PDF 7"))
            prompt = requests[-1]["input"]
            self.assertIn("(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준.", prompt)
            sent = [entry for call in trace.retrieval["generation_context_chunk_ids"] for entry in call]
            row = next(entry for entry in sent if B7_SPEED["chunk_id"] in entry["chunk_ids"])
            self.assertEqual(row["footnote_chunk_ids"], [NOTE_I])
            self.assertIn(NOTE_I, row["chunk_ids"])
            cited = [(c["document_id"], c["pdf_page"], c["chunk_id"]) for c in result["citations"]]
            self.assertIn(("BRO-INKJET-T830", 7, B7_SPEED["chunk_id"]), cited)
            self.assertIn(("BRO-INKJET-T830", 6, NOTE_I), cited)
            response = api._build_response(result, trace)
            self.assertIn(("BRO-INKJET-T830", 7), [(e.document_id, e.pdf_page) for e in response.evidence])
            self.assertIn(("BRO-INKJET-T830", 6), [(e.document_id, e.pdf_page) for e in response.evidence])
            self.assertIn("BRO-INKJET-T830#p7#01", response.retrieved_chunk_ids)

    def test_laser_note_on_same_page(self):   # 11
        with Sandbox(True):
            result, trace, requests, _ = run_answer("MFC-L2805DW 인쇄 속도는 얼마인가요?",
                                                    cite=cite_header("레이저 브로슈어 PDF 5"))
            self.assertIn("각주 1: ISO/IEC 24734 기준.", requests[-1]["input"])
            cited = {(c["document_id"], c["pdf_page"]) for c in result["citations"]}
            self.assertIn(("BRO-LASER-L2805", 5), cited)
            self.assertFalse(any(c.startswith("inkjet_bro_ko") for c in all_ids(trace)))


# ---------------------------------------------------------------- 12. 프롬프트
class Prompt(unittest.TestCase):
    def test_rule_only_with_brochure_context_and_label(self):   # 12
        with Sandbox(True):
            _, _, routed, _ = run_answer("DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?")
            _, _, plain, _ = run_answer("HL-L2464DW 토너 카트리지 설치 방법")
        # 규칙은 답 빠짐 규칙 바로 뒤, 항목 형식 지시 앞에 붙는다(generate() 의 system 끝). '-' 칸 규칙
        # (generation.budget_prompt.brochure_dash_rule)을 켜면 브로슈어 규칙 바로 뒤에 붙는다(2026-11-27).
        dash = BUDGET_BROCHURE_DASH_RULE if (op.CONFIG["generation"].get("budget_prompt") or {}).get("brochure_dash_rule") else ""
        self.assertTrue(routed[-1]["instructions"].endswith(
            BUDGET_COMPLETE_RULE + BUDGET_BROCHURE_RULE + dash + BUDGET_ITEM_INSTRUCTIONS))
        self.assertFalse(any(BUDGET_BROCHURE_DASH_RULE in request["instructions"] for request in plain))
        self.assertTrue(plain[-1]["instructions"].endswith(BUDGET_COMPLETE_RULE + BUDGET_ITEM_INSTRUCTIONS))
        self.assertRegex(routed[-1]["input"], r"\[근거 \d+\] 잉크젯 브로슈어 PDF 7 브로슈어 > 사양표")
        self.assertFalse(any(BUDGET_BROCHURE_RULE in request["instructions"] for request in plain))
        self.assertNotIn("브로슈어", plain[-1]["input"])


# ---------------------------------------------------------------- 13. API
class Api(unittest.TestCase):
    def test_literal_matches_official_ids_and_mapping(self):   # 13
        from app import team_agent_api as api

        literal = set(typing.get_args(api.Evidence.model_fields["document_id"].annotation))
        clear()
        try:
            self.assertEqual(literal, set(official_document_ids().values()) | set(B.brochure_official_ids().values()))
        finally:
            clear()
        for document_id in ("BRO-INKJET-T830", "BRO-LASER-L2805"):
            api.Evidence.model_validate({"document_id": document_id, "pdf_page": 7})
        with self.assertRaises(Exception):
            api.Evidence.model_validate({"document_id": "BRO-UNKNOWN", "pdf_page": 7})
        with Sandbox(True):
            op._brochure_chunks()
            self.assertEqual(api._official_chunk_id("inkjet_bro_ko:p0007:025"), "BRO-INKJET-T830#p7#25")
            self.assertEqual(api._official_chunk_id("laser_bro_ko:p0005:002"), "BRO-LASER-L2805#p5#02")

    def test_brochure_question_http_200(self):   # 13
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        with Sandbox(True), tempfile.TemporaryDirectory() as logs:
            fake = FakeOpenAI(cite_header("잉크젯 브로슈어 PDF 7"))
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator), \
                    patch.object(api, "USAGE_LOG", Path(logs) / "usage_calls.jsonl"), patch.dict(os.environ):
                os.environ.pop("BRAG_SKIP_OFFICIAL_WARMUP", None)
                times = op.warmup()
                self.assertEqual(times["brochure_chunks"], len(BROCHURE))
                self.assertEqual(times["brochure_routing"], "covered")
                self.assertIn("brochure_vector_from_cache", times)
                with TestClient(api.app) as client:
                    response = client.post("/agent/invoke", json={
                        "question": "DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?", "request_id": "bro-1"})
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            pages = {(e["document_id"], e["pdf_page"]) for e in body["evidence"]}
            self.assertIn(("BRO-INKJET-T830", 7), pages)
            self.assertIn(("BRO-INKJET-T830", 6), pages)
            self.assertTrue(any(cid.startswith("BRO-INKJET-T830#p7#") for cid in body["retrieved_chunk_ids"]))

    def test_warmup_off_has_no_brochure_keys(self):
        with Sandbox(False):
            fake = FakeOpenAI()
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator):
                times = op.warmup()
        self.assertFalse([key for key in times if key.startswith("brochure")])


# ---------------------------------------------------------------- 14. run_eval 기록
class RunEvalIdentity(unittest.TestCase):
    def test_brochure_identity_only_when_on(self):   # 14
        from scripts import run_eval

        with Sandbox(False):
            op._vector()
            self.assertNotIn("brochures", run_eval.official_data_identity(op))
        with Sandbox(True):
            op._vector_all()
            identity = run_eval.official_data_identity(op)
            self.assertEqual(identity["brochures"]["document_ids"], ["inkjet_bro_ko", "laser_bro_ko"])
            self.assertEqual(identity["brochures"]["chunk_count"], len(BROCHURE))
            self.assertNotEqual(identity["brochures"]["index_file"], identity["index_file"])
            self.assertEqual(identity["companions"]["document_ids"], ["inkjet_qsg_ko", "laser_qsg_ko"])


# ---------------------------------------------------------------- 16. 같은 제품군 문서(평가 지표·문서 균형)
class FamilyDocuments(unittest.TestCase):
    def setUp(self):
        clear()

    def tearDown(self):
        clear()

    def test_cross_doc_citation_counts_same_family_brochure(self):   # 16
        from brag import metrics as M

        m2d = {T830: "inkjet_ko", L2805: "laser_ko"}

        def cites(*docs):
            return {"citations": [{"document_id": doc, "page_pdf": 7} for doc in docs]}

        self.assertFalse(M.cross_doc_citation(cites("inkjet_ko", "inkjet_bro_ko"), [T830], m2d))
        self.assertFalse(M.cross_doc_citation(cites("BRO-INKJET-T830"), [T830], m2d))
        self.assertTrue(M.cross_doc_citation(cites("laser_bro_ko"), [T830], m2d))
        self.assertTrue(M.cross_doc_citation(cites("BRO-LASER-L2805"), [T830], m2d))
        self.assertFalse(M.cross_doc_citation(cites("inkjet_bro_ko", "laser_bro_ko"), [T830, L2805], m2d))
        # 다른 문서를 인용하지 않았으면 configs/brochures.yaml 을 읽지 않는다
        with patch.object(B, "_config", side_effect=AssertionError("브로슈어 설정을 읽음")):
            self.assertFalse(M.cross_doc_citation(cites("inkjet_ko", "inkjet_qsg_ko"), [T830], m2d))

    def test_balance_documents_counts_brochure_as_its_manual(self):   # 16
        laser = [c for c in MANUAL if c["document_id"] == "laser_ko"]
        inkjet = [c for c in MANUAL if c["document_id"] == "inkjet_ko"]
        ranked_chunks = [B7_SPEED, B7_TRAY, laser[0], B7_GROUP, inkjet[0], laser[1]]
        by_id = {c["chunk_id"]: c for c in ranked_chunks}
        ranked = [{"chunk_id": c["chunk_id"]} for c in ranked_chunks]
        order = lambda items: [i["chunk_id"] for i in items]  # noqa: E731
        with Sandbox(False):   # 끄면 브로슈어는 어느 설명서에도 세지 않는다(지금과 같음)
            self.assertEqual(order(op.balance_documents(ranked, by_id, ["inkjet_ko", "laser_ko"], 4)), order(ranked))
        with Sandbox(True):    # 켜면 브로슈어 3개를 잉크젯 설명서로 세어, 레이저가 2개가 되도록 맨 아래 브로슈어를 민다
            balanced = order(op.balance_documents(ranked, by_id, ["inkjet_ko", "laser_ko"], 4))
        self.assertEqual(balanced[:4], [B7_SPEED["chunk_id"], B7_TRAY["chunk_id"],
                                        laser[0]["chunk_id"], laser[1]["chunk_id"]])
        self.assertEqual(balanced[4:], [B7_GROUP["chunk_id"], inkjet[0]["chunk_id"]])


class BrochureManualEvidenceRegression(unittest.TestCase):
    """브로슈어 ON에서 설명서 근거가 검색·생성 근거 자리에 밀리는 일반형 회귀."""

    @staticmethod
    def sample(page: int, brochure: bool = False) -> dict:
        name = f"b{page}" if brochure else f"m{page}"
        return {
            "chunk_id": name,
            "document_id": "inkjet_bro_ko" if brochure else "inkjet_ko",
            "document_type": "product_brochure_pdf" if brochure else "user_manual_pdf",
            "page_pdf": page,
            "section_title": "용지 급지",
            "section_path": ["사용 방법", "용지 급지"],
            "text": f"용지 급지 인쇄 방법과 처리 순서 {name}",
            "applicable_models": [T830],
            "anchor_applicable_models": [T830],
            "models_source": "brochure_listed" if brochure else "document_default",
        }

    def test_search_top_five_unchanged_and_manual_pages_reserved(self):
        brochures = [self.sample(i, True) for i in range(1, 13)]
        manuals = [self.sample(i + 20) for i in range(10)]
        ranked = [{"chunk_id": c["chunk_id"], "rank": i} for i, c in enumerate([*brochures, *manuals], 1)]
        by_id = {c["chunk_id"]: c for c in [*brochures, *manuals]}
        with patch.dict(op.CONFIG["retrieval"], brochure_context_extra=2):
            out = op._preserve_manual_ranking(ranked, by_id, 15)
        self.assertEqual(out[:5], ranked[:5])  # 기존 Hit@5 후보는 그대로
        self.assertGreaterEqual(sum(c["chunk_id"].startswith("m") for c in out[:15]), 8)
        self.assertEqual(len(out), len(ranked))
        self.assertEqual({c["chunk_id"] for c in out}, {c["chunk_id"] for c in ranked})
        self.assertEqual(op._preserve_manual_ranking(ranked[12:], by_id, 15), ranked[12:])

    def test_budget_selects_manuals_then_relevant_brochure_with_original_indices(self):
        manual = [self.sample(i + 20) for i in range(8)]
        brochure = [self.sample(i + 1, True) for i in range(5)]
        contexts = [*brochure[:4], *manual, brochure[4]]
        q = "DCP-T830DW 용지 급지 인쇄 방법을 설명해 주세요"
        with patch.dict(op.CONFIG["retrieval"], brochure_context_extra=2,
                        context_follow_refs=False, context_model_sections=False):
            expected = op._budget_context_indices(q, manual, [T830])
            chosen = op._brochure_safe_budget_indices(q, contexts, [T830])
            self.assertEqual(chosen[:len(expected)], [4 + i for i in expected])
            self.assertTrue(1 <= len(chosen) - len(expected) <= 2)
            self.assertTrue(all(op.is_brochure(contexts[i]) for i in chosen[len(expected):]))
            self.assertEqual(len(chosen), len(set(chosen)))
            old = op._budget_context_indices(q, contexts, [T830])
            self.assertTrue(all(op.is_brochure(contexts[i]) for i in old[:3]))
            explicit = "DCP-T830DW 브로슈어 용지 급지 인쇄 방법"
            self.assertEqual(op._brochure_safe_budget_indices(explicit, contexts, [T830]),
                             op._budget_context_indices(explicit, contexts, [T830]))
            self.assertEqual(op._brochure_safe_budget_indices(q, manual, [T830]), expected)

    def test_actual_budget_generation_sends_manual_first_and_keeps_citation_numbers(self):
        from unittest.mock import Mock
        manual = [self.sample(i + 20) for i in range(8)]
        brochure = [self.sample(i + 1, True) for i in range(5)]
        contexts = [*brochure[:4], *manual, brochure[4]]
        generator = SimpleNamespace(generate=Mock(return_value={
            "status": "answered", "answer": "설명서 안내", "used_evidence": [1],
        }))
        trace = Trace()
        trace.retrieval = {}
        # _chunks 를 가짜로 바꾸는 동안 _spec_row_label_patterns(lru_cache)가 가짜 조각으로 채워질 수 있으므로 앞뒤로 비운다
        # (다음 테스트로 새지 않게).
        op._spec_row_label_patterns.cache_clear()
        try:
            result, sent = self._actual_budget_generation(contexts, generator, trace)
        finally:
            op._spec_row_label_patterns.cache_clear()
        self.assertFalse(op.is_brochure(sent[0]))
        self.assertTrue(any(op.is_brochure(c) for c in sent))
        self.assertEqual(result["used_evidence"], [contexts.index(sent[0]) + 1])
        self.assertEqual(result["sent_contexts"][result["used_evidence"][0]], sent[0])

    @staticmethod
    def _actual_budget_generation(contexts, generator, trace):
        with patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.dict(op.CONFIG["retrieval"], brochure_context_extra=2, context_budget_extra=0,
                           context_prune_from_rank=0, context_match_chars=0, context_group_tail_chars=0,
                           context_follow_refs=False, context_model_sections=False), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_render_options", return_value=cb.DEFAULT_RENDER), \
                patch.object(op, "_use_brochures", return_value=True), \
                patch.object(op, "search_settings", return_value={**op.search_settings(), "merge": "unified"}), \
                patch.object(op, "_chunks", return_value=(
                    contexts, {c["chunk_id"]: c for c in contexts})), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(op, "attach_brochure_notes", side_effect=lambda items, *_: items):
            # 가짜 청크와 제외 ID를 함께 주입해 운영 companion/brochure 파일에 접근하지 않는다.
            # 한 색인 방식(unified)의 근거 고르기를 본다(2026-11-27부터 저장소 기본값은 tail).
            result = op._generate_grounded("DCP-T830DW 용지 급지 인쇄 방법", contexts, [T830], trace)
        return result, generator.generate.call_args.args[1]

    def test_invalid_config_limits_are_rejected(self):
        for value in (-1, 3, "2", True):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "brochure_context_extra"):
                op._validate_retrieval_config({**op.CONFIG["retrieval"], "brochure_context_extra": value})


if __name__ == "__main__":
    unittest.main()
