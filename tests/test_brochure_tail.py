"""브로슈어 꼬리 병합(configs/brochures.yaml 의 search.merge: tail, 2026-11-26) 테스트.

tests/test_brochure_pipeline.py 와 같은 가짜 조각(설명서·가이드·브로슈어)·가짜 임베딩·가짜 OpenAI 로 retrieve / answer / API 를
돌린다(API 키·원문 불필요, 네트워크 호출 없음). 근거 고르기는 _generate_grounded 를 가짜 생성기로 직접 부른다.

확인하는 것:
1. search 의 새 키(merge·tail_k·tail_contexts·tail_mode·tail_min_words·asked_model_cells): 모르는 키·잘못된 값은 ValueError,
   켠 서버는 warmup 과 API 시작에서 멈춘다(끄면 읽지 않는다). 저장소 기본값(2026-11-27, PR #55)은
   include_brochure_documents: true, merge: tail, tail_mode: append, asked_model_cells: true.
   Box(True) 처럼 search 를 주지 않으면 tests/test_brochure_pipeline.Sandbox 가 merge 를 unified 로 고정한다.
2. merge: unified 는 tail_* 값과 상관없이 같은 요청이고, 꼬리 색인·꼬리 기록을 만들지 않는다(8457ee5 동작).
3. merge: tail 은 설명서 쪽 검색 후보·순위·근거·보낸 근거·프롬프트·질의 임베딩을 브로슈어를 끈 때와 똑같이 두고, 브로슈어만
   찾은 쪽을 그 뒤에 붙인다(순위 번호도 이어진다).
4. budget 근거 고르기: append 는 더하고, replace 는 낱말 채움이 가장 나중에 고른 자리를 쓴다(앞 세 근거·모델 근거·근거 수
   늘리기는 빼지 않고, 낱말 채움 자리가 모자라면 나머지는 더한다). tail_contexts: 0 이면 브로슈어를 보내지 않는다.
   _budget_context_indices 는 fill 을 줘도 돌려주는 값이 같다.
5. tail_min_words: 질문 낱말을 담지 않은 브로슈어 근거는 건너뛴다(범위 표시 줄·'브로슈어' 같은 말은 세지 않는다).
6. 다른 profile(adaptive·그 밖)도 설명서 근거 뒤에 붙이고, 근거 번호를 contexts 안의 원래 번호로 되돌린다.
7. 질문 모델이 없는 브로슈어 청크는 꼬리 후보·근거·프롬프트·인용 어디에도 없다(채널마다 k + len(drop) 개를 찾고 뺌).
8. 7쪽 행 근거가 6쪽 각주를 가져가고, 인용·API evidence 에 7쪽·6쪽이 나간다(근거 번호가 브로슈어 근거를 가리킨다).
9. API 가 HTTP 200 이고 evidence·retrieved_chunk_ids 에 브로슈어가 나간다. warmup 은 꼬리 색인만 만든다.
10. 끄면 브로슈어 파일·configs/brochures.yaml·꼬리 색인을 열지 않는다(budget·standard profile 모두). 켜도 브로슈어로
    보내지 않는 질문은 끈 때와 같다.
11. 설명서 벡터 검색이 실패하면 꼬리는 키워드 채널만 쓴다(임베딩을 다시 부르지 않는다).
12. 켠 서버의 warmup 기록 brochure_search 와 scripts/run_eval.py 의 data_identity.brochures.search 는 확인한 search 값
    (question_terms 뺌, JSON)이고, merge·tail_*·asked_model_cells 가 다르면 실행 설정 해시가 다르다. 끄면 두 키가 없다.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from brag import brochures as B  # noqa: E402
from brag import context_builder as cb  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.openai_models import BUDGET_BROCHURE_RULE  # noqa: E402
from brag.tracing import RetryableError, Trace  # noqa: E402
from test_brochure_pipeline import (B7_SPEED, BROCHURE_CACHED, CACHED, L5_NOTE, L5_SPEED, LAS, NOTE_I,  # noqa: E402
                                    T730_ONLY, T830, L2805, FakeOpenAI, Sandbox, all_ids, bro, chunk, cite_header,
                                    dumps, view)

REAL = B._config.__wrapped__()   # 저장소의 configs/brochures.yaml (문서 목록은 그대로 쓰고 search 만 바꾼다)
TAIL_CACHED = ("_bm25_brochures", "_spec_bm25_brochures", "_vector_brochures")
TAIL = {"merge": "tail"}
END = "위 근거로만 지정된 JSON 형식으로 답하세요."

Q_T830 = "DCP-T830DW 인쇄 속도(ESAT)는 얼마인가요?"           # 잉크젯 브로슈어로 보낸다(covered)
Q_L2805 = "MFC-L2805DW 인쇄 속도는 얼마인가요?"                # 레이저 브로슈어
Q_BOTH = "DCP-T830DW와 MFC-L2805DW 인쇄 속도 비교"            # 두 브로슈어
Q_TRAY = "DCP-T830DW 용지함 용량은?"                           # 사양 행 제목 채널을 쓰는 질문
UNROUTED = ("HL-L2464DW 토너 카트리지 설치 방법", "DCP-T530DW 잉크 채우는 방법",
            "DCP-T830DW와 DCP-T530DW 용지 넣기 방법")


def search_config(**search) -> dict:
    # 가짜 조각은 낱말이 적어서, 붙이기 동작 시험은 tail_min_words 를 1 로 고정한다(공식 설정 값과 무관하게, 2026-11-27 공식
    # 설정이 3 으로 바뀜). 낱말 수 하한 자체는 MinWords·Settings 가 따로 시험한다.
    return {**REAL, "search": {**REAL["search"], "tail_min_words": 1, **search}}


def clear_all():
    for name in (*CACHED, *TAIL_CACHED):
        getattr(op, name).cache_clear()
    for name in BROCHURE_CACHED:
        getattr(B, name).cache_clear()


class Box(Sandbox):
    """Sandbox(임시 조각 파일·가짜 임베딩) + configs/brochures.yaml 의 search 값 바꾸기(search) + 꼬리 색인 캐시 비우기."""

    def __init__(self, brochures: bool, search: dict | None = None, **kwargs):
        super().__init__(brochures, **kwargs)
        if search is not None:
            self.patches.append(patch.object(B, "_config", return_value=search_config(**search)))

    def __enter__(self):
        for name in TAIL_CACHED:
            getattr(op, name).cache_clear()
        return super().__enter__()

    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            for name in TAIL_CACHED:
                getattr(op, name).cache_clear()


def run(question: str, cite=None):
    """test_brochure_pipeline.run_answer 와 같다. 조각 임베딩(꼬리 병합이면 브로슈어만의 색인)을 먼저 만들어 두고 질의
    임베딩만 센다. (결과, trace, 생성 요청 목록, 질의 임베딩 목록)."""
    fake = FakeOpenAI(cite)
    with patch.dict(sys.modules, {"openai": fake}):
        generator = op._generator.__wrapped__()
    op._vector()
    if op._use_brochures():
        (op._vector_brochures if B.search_settings()["merge"] == "tail" else op._vector_all)()
    encoder = op._embedder()
    encoder.calls.clear()
    trace = Trace()
    with patch.object(op, "_generator", return_value=generator):
        result = op.answer({"question": question, "question_id": "q"}, trace)
    return result, trace, fake.requests, list(encoder.calls)


def ids(contexts) -> list[str]:
    return [c["chunk_id"] for c in contexts]


def texts(contexts) -> list[str]:
    return [c["text"] for c in contexts]


# ---------------------------------------------------------------- 1. 설정 키
class Settings(unittest.TestCase):
    def setUp(self):
        clear_all()

    def tearDown(self):
        clear_all()

    def settings(self, search: dict) -> dict:
        with patch.object(B, "_config", return_value={**REAL, "search": search}):
            B.search_settings.cache_clear()
            try:
                return B.search_settings()
            finally:
                B.search_settings.cache_clear()

    def test_committed_defaults(self):
        # 2026-11-27(PR #55): 켬 + tail + append + 질문 모델 칸만 남기기
        self.assertEqual(B.search_settings(), {
            "question_terms": ("브로슈어", "카탈로그"), "routing": "covered", "merge": "tail", "tail_k": 3,
            "tail_contexts": 2, "tail_mode": "append", "tail_min_words": 1, "asked_model_cells": True})
        official = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))
        self.assertIs(official["retrieval"]["include_brochure_documents"], True)
        # 파일에 키가 없으면 같은 기본값(SEARCH_DEFAULTS)을 쓴다
        bare = self.settings({"question_terms": ["브로슈어"]})
        self.assertEqual({key: bare[key] for key in B.SEARCH_DEFAULTS}, B.SEARCH_DEFAULTS)
        self.assertEqual((bare["merge"], bare["tail_mode"], bare["asked_model_cells"]), ("tail", "append", True))

    def test_bad_values_rejected(self):
        cases = [({"tail_kk": 3}, "tail_kk"), ({"merge": "both"}, "merge"), ({"merge": None}, "merge"),
                 ({"tail_mode": "insert"}, "tail_mode"), ({"tail_k": 0}, "tail_k"), ({"tail_k": True}, "tail_k"),
                 ({"tail_k": "3"}, "tail_k"), ({"tail_k": 2.0}, "tail_k"), ({"tail_contexts": -1}, "tail_contexts"),
                 ({"tail_contexts": 4}, "tail_contexts"), ({"tail_k": 1, "tail_contexts": 2}, "tail_contexts"),
                 ({"tail_min_words": -1}, "tail_min_words"), ({"tail_min_words": False}, "tail_min_words"),
                 ({"asked_model_cells": "yes"}, "asked_model_cells"), ({"asked_model_cells": 1}, "asked_model_cells"),
                 ({"asked_model_cells": None}, "asked_model_cells")]
        for search, key in cases:
            with self.subTest(search), self.assertRaises(ValueError) as caught:
                self.settings({**REAL["search"], **search})
            self.assertIn(key, str(caught.exception))
        # 경계값은 받는다(asked_model_cells: false 도 파일 값 그대로 돌려준다)
        edge = self.settings({**REAL["search"], "merge": "tail", "tail_k": 1, "tail_contexts": 0,
                              "tail_mode": "append", "tail_min_words": 0, "asked_model_cells": False})
        self.assertEqual((edge["merge"], edge["tail_k"], edge["tail_contexts"], edge["tail_mode"], edge["tail_min_words"]),
                         ("tail", 1, 0, "append", 0))
        self.assertIs(edge["asked_model_cells"], False)

    def test_bad_value_stops_server_only_when_on(self):
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        with Box(True, search={"merge": "tails"}):
            with self.assertRaises(ValueError) as caught:
                op.warmup()
            self.assertIn("merge", str(caught.exception))
            with patch.dict(os.environ):
                os.environ.pop("BRAG_SKIP_OFFICIAL_WARMUP", None)
                with self.assertRaises(ValueError):
                    with TestClient(api.app):
                        pass
        with Box(False, search={"merge": "tails"}):   # 끄면 configs/brochures.yaml 을 읽지 않으므로 시작한다
            fake = FakeOpenAI()
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator):
                times = op.warmup()
            self.assertFalse([key for key in times if key.startswith("brochure")])


# ---------------------------------------------------------------- 2. unified = 지금
class UnifiedUnchanged(unittest.TestCase):
    def test_tail_values_are_inert_under_unified(self):
        guarded = ("_bm25_brochures", "_spec_bm25_brochures", "_vector_brochures", "_brochure_tail",
                   "_generate_with_brochure_tail")
        runs = []
        for search in (None, {"merge": "unified", "tail_k": 1, "tail_contexts": 0, "tail_mode": "append",
                              "tail_min_words": 9}):
            with Box(True, search=search), ExitStack() as stack:
                for name in guarded:
                    stack.enter_context(patch.object(op, name, side_effect=AssertionError(name)))
                for question in (Q_T830, Q_L2805, Q_BOTH):
                    result, trace, requests, queries = run(question, cite=cite_header("잉크젯 브로슈어 PDF 7"))
                    r = trace.retrieval
                    self.assertTrue(r["brochure_documents"])
                    self.assertNotIn("brochure_merge", r)
                    self.assertFalse([key for key in r if key.startswith("brochure_tail")])
                    self.assertTrue(set(r["brochure_documents"]) <= set(r["search_documents"]))   # 한 색인에서 함께 찾는다
                    runs.append(dumps([result, r, requests, queries]))
        self.assertEqual(runs[:3], runs[3:])

    def test_unified_warmup_keys_and_no_tail_start(self):
        with Box(True):
            fake = FakeOpenAI()
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator):
                times = op.warmup()
            self.assertEqual(sorted(key for key in times if key.startswith("brochure")),
                             ["brochure_bm25_ms", "brochure_chunks", "brochure_routing", "brochure_search",
                              "brochure_vector_from_cache"])
            self.assertEqual(op._bm25_brochures.cache_info().currsize, 0)
            contexts = [{"chunk_id": "x", "document_type": "product_brochure_pdf"}]
            self.assertIsNone(op._brochure_tail_start(contexts))   # unified 는 끝의 브로슈어 근거도 따로 다루지 않는다
        with Box(True, search=TAIL):
            self.assertEqual(op._brochure_tail_start([{"chunk_id": "m"}, *contexts]), 1)
            self.assertIsNone(op._brochure_tail_start([{"chunk_id": "m"}]))


# ---------------------------------------------------------------- 3. 꼬리: 설명서 쪽은 끈 때와 같다
class TailKeepsManual(unittest.TestCase):
    def compare(self, question: str, off, tail, by_id: dict):
        (_, t_off, req_off, q_off), (_, t_tail, req_tail, q_tail) = off, tail
        r_off, r = t_off.retrieval, t_tail.retrieval
        self.assertEqual(q_tail, q_off)   # 질의 임베딩은 같은 질의로 한 번
        self.assertEqual(dumps(r["candidates"]), dumps(r_off["candidates"]))
        self.assertEqual(r.get("search_documents"), r_off.get("search_documents"))
        manual = [item for item in r["final_ranking"] if not item.get("brochure_tail")]
        tail_items = r["final_ranking"][len(manual):]
        self.assertEqual(dumps(manual), dumps(r_off["final_ranking"]))
        self.assertTrue(tail_items and all(item.get("brochure_tail") for item in tail_items))   # 꼬리는 맨 뒤
        self.assertEqual([item["rank"] for item in tail_items],
                         list(range(len(manual) + 1, len(manual) + 1 + len(tail_items))))
        self.assertTrue(all(by_id[item["chunk_id"]]["document_id"] in r["brochure_documents"] for item in tail_items))
        self.assertLessEqual(len({(by_id[i["chunk_id"]]["document_id"], i["page_pdf"]) for i in tail_items}), 3)
        self.assertEqual(r["brochure_tail_ids"], [item["chunk_id"] for item in tail_items])
        n = len(r_off["final_context_ids"])
        for key in ("final_context_ids", "context_chunk_ids", "citation_chunk_ids"):
            self.assertEqual(r[key][:n], r_off[key], key)
            self.assertTrue(r[key][n:] and all("_bro_ko:" in dumps(value) for value in r[key][n:]), key)
        self.assertEqual(len(r["generation_context_chunk_ids"]), len(r_off["generation_context_chunk_ids"]))
        for call_off, call in zip(r_off["generation_context_chunk_ids"], r["generation_context_chunk_ids"]):
            self.assertEqual(call[:len(call_off)], call_off)   # 보낸 설명서 근거·번호가 같다
            added = call[len(call_off):]
            self.assertTrue(added and all(any("_bro_ko:" in cid for cid in entry["chunk_ids"]) for entry in added))
            self.assertTrue(all(entry["context_number"] > n for entry in added))
        head_off, end_off = req_off[-1]["input"].split(END)
        head, end = req_tail[-1]["input"].split(END)
        self.assertTrue(head.startswith(head_off), question)   # 질문·설명서 근거 글이 그대로 앞에 있다
        self.assertIn("브로슈어 PDF", head[len(head_off):])
        self.assertEqual(end, end_off)
        self.assertNotIn(BUDGET_BROCHURE_RULE, req_off[-1]["instructions"])
        self.assertIn(BUDGET_BROCHURE_RULE, req_tail[-1]["instructions"])

    def test_manual_side_equals_off(self):
        for question in (Q_T830, Q_L2805, Q_BOTH, Q_TRAY):
            with self.subTest(question):
                with Box(False):
                    off = run(question)
                for mode in ("append", "replace"):
                    with Box(True, search={**TAIL, "tail_mode": mode}):
                        tail = run(question)
                        self.compare(question, off, tail, op._chunks()[1])
                        # 작은 시험 조각은 근거가 한도 안이라 낱말 채움이 없다: replace 도 뺀 자리가 없이 더한다
                        self.assertEqual(tail[1].retrieval["brochure_tail_selection"]["replaced"], [])
                        if "bm25_spec_labels" in tail[1].retrieval["candidates"]:
                            self.assertIn("bm25_spec_labels", tail[1].retrieval["brochure_tail_candidates"])

    def test_retrieve_returns_manual_then_tail_with_continuing_ranks(self):
        from brag import metrics as M

        with Box(True, search=TAIL):
            trace = Trace()
            ranking = op.retrieve(Q_T830, detect_models(Q_T830), trace)
            r = trace.retrieval
            n = len(ranking) - len(r["brochure_tail_ids"])
            self.assertEqual(r["final_ranking"], ranking)
            self.assertEqual(r["final_context_ids"], [item["chunk_id"] for item in ranking])
            self.assertFalse(any(item.get("brochure_tail") for item in ranking[:n]))
            self.assertTrue(all(item.get("brochure_tail") for item in ranking[n:]))
            self.assertEqual([item["rank"] for item in ranking], list(range(1, len(ranking) + 1)))
            self.assertEqual(M.ranked_ids(r), [item["chunk_id"] for item in ranking])   # 순위로 정렬해도 꼬리는 맨 뒤
            fused = [row["chunk_id"] for row in r["brochure_tail_candidates"]["fused"]]
            self.assertEqual([item["rank_before"] for item in ranking[n:]],
                             [fused.index(item["chunk_id"]) + 1 for item in ranking[n:]])   # 브로슈어만 합친 순위

    def test_two_families_each_keep_a_tail_page(self):
        with Box(True, search={**TAIL, "tail_k": 2, "tail_contexts": 2}):
            _, trace, _, _ = run(Q_BOTH)
            r = trace.retrieval
            self.assertEqual(r["brochure_documents"], ["inkjet_bro_ko", "laser_bro_ko"])
            docs = [op._chunks()[1][cid]["document_id"] for cid in r["brochure_tail_ids"]]
            self.assertEqual(sorted(docs), ["inkjet_bro_ko", "laser_bro_ko"])
            # 잉크젯 쪽 둘이 앞서도(합친 순위를 바꿔 끼움) 제품군마다 한 쪽씩 남긴다(balance_documents)
            by_id = op._chunks()[1]
            rows = ["inkjet_bro_ko:p0007:001", "inkjet_bro_ko:p0006:003", "inkjet_bro_ko:p0001:001",
                    "laser_bro_ko:p0005:001"]
            fused = [{"chunk_id": cid, "score": 1.0 / n, "ranks": {"bm25_original": n}, "rank": n}
                     for n, cid in enumerate(rows, 1)]
            with patch.object(op, "rrf_fuse", return_value=fused):
                items, record = op._brochure_tail(["inkjet_bro_ko", "laser_bro_ko"], [T830, L2805],
                                                  {"original": Q_BOTH}, None, [], {}, None, 15)
            self.assertEqual([item["chunk_id"] for item in items], [rows[0], rows[3]])
            self.assertEqual([item["rank"] for item in items], [16, 17])
            self.assertEqual(record["brochure_tail_pages"], 4)
            self.assertTrue(all(by_id[item["chunk_id"]]["document_id"].endswith("_bro_ko") for item in items))

    def test_unrouted_question_equals_off(self):
        for question in UNROUTED:
            runs = []
            for on in (False, True):
                with Box(on, search=TAIL if on else None), \
                        patch.object(op, "_brochure_tail", side_effect=AssertionError("꼬리 검색")):
                    result, trace, requests, queries = run(question)
                    runs.append(dumps([result, trace.retrieval, requests, queries]))
            self.assertEqual(runs[0], runs[1], question)


# ---------------------------------------------------------------- 4, 6. 근거 고르기
# 묻는 내용어가 12개 이상인 긴 절차 질문(근거 고르기 한도 6, 근거 수 늘리기 2개). 시험용 가짜 조각을 쓴다.
SEL_Q = "MFC-L2805DW 에서 토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트 인쇄 순서 확인 방법 조건 차이 알려 주세요"
BR_NONE = bro("laser_bro_ko", 2, 1, "제품 소개", "무관한 소개 글", [L2805], section="제품 소개")
BR_DRUM = bro("laser_bro_ko", 3, 1, "제품 소개", "토너 드럼 일체형 설계", [L2805], section="제품 소개")
BR_JAM = bro("laser_bro_ko", 4, 1, "제품 소개", "용지 걸림을 줄이는 경로", [L2805], section="제품 소개")
TAIL_ORDER = (BR_NONE, L5_SPEED, BR_DRUM, BR_JAM)   # 꼬리 검색 순서(첫 근거는 질문 낱말이 없다)
# 레이저 5쪽에 질문 낱말이 없는 행을 하나 더 둔다(줄이기를 브로슈어 근거에 쓰면 빠지는 행)
L5_WEIGHT = bro("laser_bro_ko", 5, 3, "본체", "무게 | MFC-L2805DW: 11.6kg", [L2805],
                cells={"항목": "무게", L2805: "11.6kg"})


class Selection(unittest.TestCase):
    def build(self, scoped_from: int | None = None):
        """설명서 근거 12개(뒤 6개가 질문 낱말을 더 담는다)와 브로슈어 근거 4개(TAIL_ORDER). scoped_from 을 주면 그
        번호 앞의 설명서 근거는 다른 모델(HL-L2464DW) 근거로 둔다(그 번호가 모델 근거가 된다)."""
        rows = []
        for i in range(12):
            body = "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트"
            models = LAS if scoped_from is None or i >= scoped_from else ["HL-L2464DW"]
            rows.append(chunk("laser_ko", 100 + i, 1, f"절 {i}\n{body}", list(models), section_path=["장", f"절 {i}"],
                              section_title=f"절 {i}"))
        brochure = [view(c) for c in (*TAIL_ORDER, L5_NOTE, L5_WEIGHT)]
        self.chunks = rows + brochure
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self.index = cb.PageIndex(self.chunks)
        manual = cb.build_page_contexts([{"chunk_id": c["chunk_id"]} for c in rows], self.by_id, self.index,
                                        page_chars=350)
        tail = cb.build_page_contexts([{"chunk_id": c["chunk_id"]} for c in TAIL_ORDER], self.by_id, self.index,
                                      page_chars=350)
        self.assertEqual(len(tail), len(TAIL_ORDER))
        return manual, tail

    @contextmanager
    def patched(self, profile="budget", answer=None, **search):
        generator = Mock()
        generator.generate.side_effect = answer or (lambda question, contexts, models, trace: {
            "status": "answered", "answer": "a", "used_evidence": [len(contexts)], "issues": []})
        with patch.dict(op.CONFIG["retrieval"], include_brochure_documents=True), \
                patch.dict(op.CONFIG["generation"], context_profile=profile), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(self.chunks, self.by_id)), \
                patch.object(op, "_page_index", return_value=self.index), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(B, "_config", return_value=search_config(**search)):
            # _spec_row_label_patterns(lru_cache)는 바꿔 끼운 _chunks 로 채워질 수 있으므로 앞뒤로 비운다(가짜 조각의
            # 행 제목이 다음 테스트로 새지 않게, 2026-11-27)
            B.search_settings.cache_clear()
            op._spec_row_label_patterns.cache_clear()
            try:
                yield generator
            finally:
                B.search_settings.cache_clear()
                op._spec_row_label_patterns.cache_clear()

    def grounded(self, contexts, profile="budget", answer=None, **search):
        with self.patched(profile, answer, **search) as generator:
            trace = Trace(retrieval={})
            result = op._generate_grounded(SEL_Q, contexts, [L2805], trace)
        return [call.args[1] for call in generator.generate.call_args_list], result, trace.retrieval

    def selection(self, manual):
        """끈 때의 근거 고르기: (고른 번호, 그 가운데 낱말 채움 번호(고른 순서), 근거 수 늘리기 번호)."""
        with self.patched(merge="tail"):
            fill: list[int] = []
            base = op._budget_context_indices(SEL_Q, manual, [L2805], fill)
            self.assertEqual(op._budget_context_indices(SEL_Q, manual, [L2805]), base)   # 돌려주는 값은 그대로
            extra = op._budget_extra_indices(SEL_Q, manual, base, [L2805])
        return base, fill, extra

    def test_append_keeps_manual_selection_and_adds_brochure_after(self):
        manual, tail = self.build()
        [off], _, r_off = self.grounded(manual, merge="unified")
        [sent], result, r = self.grounded(manual + tail, merge="tail", tail_mode="append")
        n, start = len(off), len(manual)
        self.assertEqual(ids(sent[:n]), ids(off))
        self.assertEqual(texts(sent[:n]), texts(off))
        self.assertEqual(ids(sent[n:]), [tail[1]["chunk_id"], tail[2]["chunk_id"]])   # 낱말 없는 첫 근거는 건너뛴다
        numbers = [entry["context_number"] for entry in r["generation_context_chunk_ids"][0]]
        self.assertEqual(numbers[:n], [entry["context_number"] for entry in r_off["generation_context_chunk_ids"][0]])
        self.assertEqual(numbers[n:], [start + 2, start + 3])
        self.assertEqual(result["used_evidence"], [start + 3])   # 마지막으로 보낸 근거(브로슈어)의 원래 번호
        self.assertEqual(r["brochure_tail_selection"],
                         {"mode": "append", "sent": [start + 2, start + 3], "skipped_min_words": [start + 1],
                          "replaced": []})
        self.assertIs(result["sent_contexts"][start + 3], sent[-1])
        # 브로슈어 근거는 마지막 표시와 각주만(줄이기·더하기·짧게 보내기 없음)
        with self.patched(merge="tail"):
            render = op._render_options(op._is_procedure_question(SEL_Q))
            expected = cb.attach_brochure_notes([cb.render_page_context(c, self.by_id, render, self.index)
                                                 for c in (tail[1], tail[2])], self.by_id)
        self.assertEqual(texts(sent[n:]), texts(expected))
        self.assertIn(L5_WEIGHT["chunk_id"], sent[n]["context_chunk_ids"])
        self.assertEqual([c["context_chunk_ids"] for c in sent[n:]], [tail[1]["context_chunk_ids"],
                                                                      tail[2]["context_chunk_ids"]])

    def test_replace_takes_latest_word_fill_places(self):
        manual, tail = self.build()
        base, fill, extra = self.selection(manual)
        self.assertGreaterEqual(len(fill), 2)
        self.assertTrue(set(fill) <= set(base) and not {0, 1, 2} & set(fill) and extra)
        [off], _, _ = self.grounded(manual, merge="unified")
        [sent], result, r = self.grounded(manual + tail, merge="tail", tail_mode="replace")
        replaced = fill[-2:]
        kept = [manual[i]["chunk_id"] for i in base + extra if i not in replaced]
        self.assertEqual(ids(sent[:-2]), kept)
        self.assertEqual(texts(sent[:-2]), [c["text"] for c in off if c["chunk_id"] in kept])   # 남은 근거 글은 그대로
        self.assertEqual(ids(sent[-2:]), [tail[1]["chunk_id"], tail[2]["chunk_id"]])
        self.assertEqual(len(sent), len(off))   # 근거 수 그대로
        self.assertEqual(r["brochure_tail_selection"]["replaced"], [i + 1 for i in replaced])
        self.assertEqual(result["used_evidence"], [len(manual) + 3])

    def test_replace_keeps_protected_picks_and_appends_the_rest(self):
        manual, tail = self.build(scoped_from=7)
        base, fill, extra = self.selection(manual)
        self.assertIn(7, base)            # 질문 모델이 든 첫 근거(모델 근거)
        self.assertNotIn(7, fill)
        self.assertEqual(len(fill), 2)    # 한도 6 = 앞 세 근거 + 모델 근거 + 낱말 채움 2
        [off], _, _ = self.grounded(manual, merge="unified")
        [sent], _, r = self.grounded(manual + tail, merge="tail", tail_mode="replace", tail_contexts=3)
        kept = [manual[i]["chunk_id"] for i in base + extra if i not in fill]
        self.assertEqual(ids(sent[:len(kept)]), kept)
        self.assertEqual(ids(sent[len(kept):]), [tail[j]["chunk_id"] for j in (1, 2, 3)])
        self.assertEqual(len(sent), len(off) + 1)   # 낱말 채움 두 자리를 쓰고 하나는 더한다
        self.assertEqual(r["brochure_tail_selection"]["replaced"], [i + 1 for i in fill])
        for i in (0, 1, 2, 7, *extra):
            self.assertIn(manual[i]["chunk_id"], ids(sent))

    def test_zero_tail_contexts_sends_off_selection(self):
        manual, tail = self.build()
        [off], _, r_off = self.grounded(manual, merge="unified")
        for mode in ("replace", "append"):
            [sent], _, r = self.grounded(manual + tail, merge="tail", tail_mode=mode, tail_contexts=0)
            self.assertEqual(ids(sent), ids(off))
            self.assertEqual(texts(sent), texts(off))
            self.assertEqual(r["generation_context_chunk_ids"], r_off["generation_context_chunk_ids"])
            self.assertEqual(r["brochure_tail_selection"]["sent"], [])

    def test_min_words_zero_sends_first_tail_contexts(self):
        manual, tail = self.build()
        [sent], _, r = self.grounded(manual + tail, merge="tail", tail_mode="append", tail_min_words=0)
        self.assertEqual(ids(sent[-2:]), [tail[0]["chunk_id"], tail[1]["chunk_id"]])
        self.assertEqual(r["brochure_tail_selection"]["skipped_min_words"], [])

    def test_other_profiles_append_after_all_manual_contexts(self):
        manual, tail = self.build()
        start = len(manual)
        for profile in (None, "standard"):
            [sent], result, r = self.grounded(manual + tail, profile=profile, merge="tail")
            self.assertEqual(ids(sent), ids(manual) + [tail[1]["chunk_id"], tail[2]["chunk_id"]])
            self.assertEqual(result["used_evidence"], [start + 3])
            self.assertEqual(r["brochure_tail_selection"]["mode"], "append")
            self.assertNotIn("generation_context_chunk_ids", r)   # budget 가 아닌 경로의 기록은 지금과 같다

    def test_adaptive_prefix_then_all_manual(self):
        manual, tail = self.build()
        with self.patched("adaptive", merge="tail"):
            count = op._generation_context_count(SEL_Q, manual, [L2805])
        self.assertLess(count, len(manual))
        calls = []

        def answer(question, contexts, models, trace):
            calls.append(contexts)
            used = [] if len(calls) == 1 else [len(contexts)]   # 첫 호출은 근거 없음 → 설명서 근거 전부로 다시
            return {"status": "answered" if used else "no_evidence", "answer": "a", "used_evidence": used, "issues": []}

        sents, result, _ = self.grounded(manual + tail, profile="adaptive", answer=answer, merge="tail")
        picks = [tail[1]["chunk_id"], tail[2]["chunk_id"]]
        self.assertEqual([ids(s) for s in sents], [ids(manual[:count]) + picks, ids(manual) + picks])
        self.assertEqual(result["used_evidence"], [len(manual) + 3])


# ---------------------------------------------------------------- 5. 낱말 확인
class MinWords(unittest.TestCase):
    def contexts(self):
        rows = [view(c) for c in (BR_NONE, L5_SPEED)]
        by_id = {c["chunk_id"]: c for c in rows}
        return cb.build_page_contexts([{"chunk_id": c["chunk_id"]} for c in rows], by_id, cb.PageIndex(rows),
                                      page_chars=350)

    def picks(self, question, contexts, **search):
        with patch.object(B, "_config", return_value=search_config(**search)):
            B.search_settings.cache_clear()
            try:
                return op._brochure_tail_picks(question, contexts)
            finally:
                B.search_settings.cache_clear()

    def test_tag_line_and_brochure_words_do_not_count(self):
        contexts = self.contexts()
        # 범위 표시 줄 '[브로슈어 기재 모델: …; 다른 모델 미지원 근거 아님]'은 '지원'·'모델'을, 절 경로 줄은 '브로슈어'를 담는다
        self.assertTrue(contexts[0]["text"].split("\n")[1].startswith(cb.BROCHURE_TAG_HEAD))
        question = "MFC-L2805DW 브로슈어에서 인쇄 속도 지원 모델은?"
        self.assertEqual(self.picks(question, contexts), ([1], [0]))
        self.assertEqual(self.picks(question, contexts, tail_min_words=0), ([0, 1], []))
        self.assertEqual(self.picks(question, contexts, tail_min_words=2), ([1], [0]))   # '인쇄'·'속도'
        self.assertEqual(self.picks(question, contexts, tail_min_words=3), ([], [0, 1]))
        self.assertEqual(self.picks(question, contexts, tail_contexts=1, tail_min_words=0), ([0], []))
        self.assertEqual(self.picks(question, contexts, tail_contexts=0), ([], []))


# ---------------------------------------------------------------- 7. 질문 모델 거르기
class TailModelFilter(unittest.TestCase):
    def test_tail_never_holds_other_model_chunks(self):
        with Box(True, search=TAIL, per_retriever_k=2):
            result, trace, requests, _ = run(Q_T830, cite=cite_header("잉크젯 브로슈어 PDF 7"))
            r = trace.retrieval
            drop = op._brochure_drop_ids((T830,))
            self.assertTrue(T730_ONLY <= drop)
            self.assertEqual((r["brochure_merge"], r["brochure_documents"], r["brochure_dropped"]),
                             ("tail", ["inkjet_bro_ko"], len(drop)))
            self.assertNotIn("inkjet_bro_ko", r["search_documents"])   # 설명서 검색 문서 목록은 끈 때와 같다
            self.assertFalse(all_ids(trace) & drop)
            self.assertFalse({c["chunk_id"] for c in result["citations"]} & drop)
            self.assertNotIn("최대 16.0 ipm", dumps(requests))
            self.assertNotIn("최대 100매", dumps(requests))
            # 채널마다 k + len(drop) 개를 찾고 뺀 결과 = 처음부터 뺀 목록의 앞 k 개(브로슈어만의 색인)
            docs, full = ["inkjet_bro_ko"], 10 ** 6

            def expected(hits):
                kept = [h for h in hits if h["chunk_id"] not in drop][:2]
                return [{**h, "rank": n} for n, h in enumerate(kept, 1)]

            candidates = r["brochure_tail_candidates"]
            self.assertEqual(candidates["bm25_original"],
                             expected(op._bm25_brochures().search(Q_T830, k=full, doc_ids=docs)))
            vector_full = op._vector_brochures().search(Q_T830, k=full, doc_ids=docs)
            self.assertEqual(candidates["vector_original"], expected(vector_full))
            self.assertTrue(any(h["chunk_id"] in drop for h in vector_full[:2]))   # 거르지 않으면 앞자리에 든다
            rewritten = (r["query_rewrite"] or {}).get("rewritten") or Q_T830
            self.assertEqual(candidates["bm25_spec_labels"],
                             expected(op._spec_bm25_brochures().search(rewritten, k=full, doc_ids=docs)))
            # 꼬리 색인은 브로슈어 조각만으로 만든다(IDF·평균 길이도 브로슈어만)
            self.assertEqual(len(op._bm25_brochures().chunks), len(op._brochure_chunks()))
            self.assertTrue(all(op.is_brochure(c) for c in op._spec_bm25_brochures().chunks))


# ---------------------------------------------------------------- 8, 9. 각주·인용·API
class TailNotesAndApi(unittest.TestCase):
    def test_p7_row_brings_p6_note_and_cites_only_the_brochure(self):
        from app import team_agent_api as api

        with Box(True, search=TAIL):
            result, trace, requests, _ = run(Q_T830, cite=cite_header("잉크젯 브로슈어 PDF 7"))
            self.assertIn("(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준.", requests[-1]["input"])
            r = trace.retrieval
            manual_contexts = len([cid for cid in r["final_context_ids"] if "_bro_ko:" not in cid])
            sent = [entry for call in r["generation_context_chunk_ids"] for entry in call]
            row = next(entry for entry in sent if B7_SPEED["chunk_id"] in entry["chunk_ids"])
            self.assertEqual(row["footnote_chunk_ids"], [NOTE_I])
            self.assertGreater(row["context_number"], manual_contexts)   # 설명서 근거 뒤의 원래 번호
            cited = [(c["document_id"], c["pdf_page"], c["chunk_id"]) for c in result["citations"]]
            self.assertIn(("BRO-INKJET-T830", 7, B7_SPEED["chunk_id"]), cited)
            self.assertIn(("BRO-INKJET-T830", 6, NOTE_I), cited)
            self.assertTrue(all(doc == "BRO-INKJET-T830" for doc, _, _ in cited))   # 번호가 브로슈어 근거를 가리킨다
            response = api._build_response(result, trace)
            pages = [(e.document_id, e.pdf_page) for e in response.evidence]
            self.assertIn(("BRO-INKJET-T830", 7), pages)
            self.assertIn(("BRO-INKJET-T830", 6), pages)
            self.assertIn("BRO-INKJET-T830#p7#01", response.retrieved_chunk_ids)

    def test_api_http_200_and_tail_only_warmup(self):
        from fastapi.testclient import TestClient
        from app import team_agent_api as api

        with Box(True, search=TAIL), tempfile.TemporaryDirectory() as logs:
            fake = FakeOpenAI(cite_header("잉크젯 브로슈어 PDF 7"))
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            with patch.object(op, "_generator", return_value=generator), \
                    patch.object(api, "USAGE_LOG", Path(logs) / "usage_calls.jsonl"), patch.dict(os.environ):
                os.environ.pop("BRAG_SKIP_OFFICIAL_WARMUP", None)
                times = op.warmup()
                self.assertEqual(times["brochure_merge"], "tail")
                self.assertIn("brochure_vector_from_cache", times)
                with TestClient(api.app) as client:
                    response = client.post("/agent/invoke", json={"question": Q_T830, "request_id": "tail-1"})
                    plain = client.post("/agent/invoke", json={"question": UNROUTED[0], "request_id": "tail-2"})
            # 꼬리 병합은 설명서+브로슈어 통합 색인을 만들지 않는다
            self.assertEqual((op._bm25_all.cache_info().currsize, op._vector_all.cache_info().currsize,
                              op._spec_bm25_all.cache_info().currsize), (0, 0, 0))
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(plain.status_code, 200, plain.text)
            body = response.json()
            pages = {(e["document_id"], e["pdf_page"]) for e in body["evidence"]}
            self.assertIn(("BRO-INKJET-T830", 7), pages)
            self.assertIn(("BRO-INKJET-T830", 6), pages)
            self.assertTrue(any(cid.startswith("BRO-INKJET-T830#p7#") for cid in body["retrieved_chunk_ids"]))
            self.assertFalse(any(cid.startswith("BRO-") for cid in plain.json()["retrieved_chunk_ids"]))


# ---------------------------------------------------------------- 10, 11. 끔·벡터 실패
class TailOffAndFallback(unittest.TestCase):
    def test_off_never_opens_brochure_files_or_tail_indexes(self):
        real_load = op.load_chunks

        def load(path):
            if Path(path) == op.BROCHURE_CHUNKS_PATH:
                raise AssertionError("끈 상태에서 브로슈어 조각 파일을 읽었습니다")
            return real_load(path)

        def no_config():
            raise AssertionError("끈 상태에서 configs/brochures.yaml 을 읽었습니다")

        guarded = ("_bm25_brochures", "_spec_bm25_brochures", "_vector_brochures", "_brochure_tail",
                   "_generate_with_brochure_tail", "_bm25_all", "_spec_bm25_all", "_vector_all")
        # budget(저장소 기본)와 standard(budget 이 아닌 profile 의 보내기 자리)를 모두 지난다
        for profile in ("budget", "standard"):
            runs = []
            for guard in (True, False):
                with self.subTest(profile=profile, guard=guard), Box(False), ExitStack() as stack:
                    stack.enter_context(patch.dict(op.CONFIG["generation"], context_profile=profile))
                    if guard:
                        stack.enter_context(patch.object(op, "load_chunks", side_effect=load))
                        stack.enter_context(patch.object(B, "_config", side_effect=no_config))
                        for name in guarded:
                            stack.enter_context(patch.object(op, name, side_effect=AssertionError(name)))
                    for question in (Q_T830, Q_BOTH, UNROUTED[0]):
                        result, trace, requests, queries = run(question)
                        self.assertTrue(requests)
                        self.assertFalse([key for key in trace.retrieval if key.startswith("brochure")])
                        self.assertFalse(any("_bro_" in cid for cid in all_ids(trace)))
                        runs.append(dumps([result, trace.retrieval, requests, queries]))
            self.assertEqual(runs[:3], runs[3:], profile)

    def test_vector_failure_leaves_keyword_tail(self):
        with Box(True, search=TAIL):
            op._vector()
            op._vector_brochures()
            encoder = op._embedder()
            encoder.calls.clear()
            with patch.object(op._vector(), "search_many", side_effect=RetryableError("down", stage="retrieval")), \
                    patch.object(op._vector_brochures(), "search_many", side_effect=AssertionError("벡터 다시 찾음")):
                trace = Trace()
                ranking = op.retrieve(Q_T830, detect_models(Q_T830), trace)
            r = trace.retrieval
            self.assertTrue(r["vector_fallback"])
            self.assertTrue(r["brochure_tail_ids"])
            self.assertEqual(ranking[-len(r["brochure_tail_ids"]):][0]["chunk_id"], r["brochure_tail_ids"][0])
            self.assertEqual(r["brochure_tail_candidates"]["vector_original"], [])
            self.assertTrue(r["brochure_tail_candidates"]["bm25_original"])
            self.assertEqual(encoder.calls, [])   # 질의 임베딩을 다시 부르지 않는다



# ---------------------------------------------------------------- 12. 설정 기록·해시
SEARCH_KEYS = ["asked_model_cells", "merge", "routing", "tail_contexts", "tail_k", "tail_min_words", "tail_mode"]


class SearchIdentity(unittest.TestCase):
    def warm(self) -> dict:
        fake = FakeOpenAI()
        with patch.dict(sys.modules, {"openai": fake}):
            generator = op._generator.__wrapped__()
        with patch.object(op, "_generator", return_value=generator):
            return op.warmup()

    def identity(self, search: dict | None) -> tuple[dict, str]:
        """(data_identity, run_config_hash). search=None 이면 브로슈어를 끈다."""
        from brag.runner import run_config_hash
        from scripts import run_eval

        with Box(search is not None, search=search):
            op._vector()
            if op._use_brochures():
                op._vector_brochures()
            identity = run_eval.official_data_identity(op)
            digest = run_config_hash("brag.official_pipeline:answer", op.CONFIG, {"timeout_s": 60, "max_retries": 1},
                                     {"data_identity": identity})
        return identity, digest

    def test_warmup_records_checked_search_values(self):
        with Box(True, search={"tail_mode": "replace", "asked_model_cells": False}):
            times = self.warm()
            settings = B.search_settings()
        recorded = times["brochure_search"]
        self.assertEqual(sorted(recorded), SEARCH_KEYS)   # question_terms 는 남기지 않는다
        self.assertEqual(recorded, {key: settings[key] for key in SEARCH_KEYS})
        self.assertEqual((recorded["merge"], recorded["tail_mode"], recorded["asked_model_cells"]),
                         ("tail", "replace", False))
        self.assertEqual(json.loads(json.dumps(recorded)), recorded)   # JSON 으로 그대로 쓸 수 있다
        with Box(False):
            self.assertNotIn("brochure_search", self.warm())

    def test_data_identity_search_changes_config_hash(self):
        off, off_hash = self.identity(None)
        self.assertNotIn("brochures", off)
        on, on_hash = self.identity({})   # 저장소 configs/brochures.yaml 그대로
        self.assertEqual(on["brochures"]["search"], {key: B.SEARCH_DEFAULTS[key] for key in SEARCH_KEYS})
        self.assertEqual(json.loads(json.dumps(on)), on)
        cells, cells_hash = self.identity({"asked_model_cells": False})
        mode, mode_hash = self.identity({"tail_mode": "replace"})
        # search 값만 다르고 조각·색인 기록은 같다
        for other in (cells, mode):
            self.assertEqual({k: v for k, v in other["brochures"].items() if k != "search"},
                             {k: v for k, v in on["brochures"].items() if k != "search"})
        self.assertEqual(len({off_hash, on_hash, cells_hash, mode_hash}), 4)
        self.assertEqual(self.identity({})[1], on_hash)   # 같은 설정이면 같은 해시
        self.assertEqual(self.identity(None)[1], off_hash)

    def test_key_missing_from_file_is_recorded_with_its_checked_default(self):
        # 파일의 search 에 없는 키도 search_settings() 가 확인한 값(SEARCH_DEFAULTS)으로 남긴다. 파일의 search 블록을
        # 그대로 옮기지 않는다(2026-11-27 리뷰).
        from scripts import run_eval

        bare = {**REAL, "search": {k: v for k, v in REAL["search"].items() if k != "tail_min_words"}}
        self.assertNotIn("tail_min_words", bare["search"])
        box = Box(True)
        box.patches.append(patch.object(B, "_config", return_value=bare))   # Sandbox 의 _config 패치보다 나중에 시작
        with box:
            times = self.warm()
            identity = run_eval.official_data_identity(op)
        default = B.SEARCH_DEFAULTS["tail_min_words"]
        self.assertEqual(times["brochure_search"]["tail_min_words"], default)
        self.assertEqual(identity["brochures"]["search"]["tail_min_words"], default)
        self.assertEqual(sorted(identity["brochures"]["search"]), SEARCH_KEYS)
        self.assertEqual(identity["brochures"]["search"], times["brochure_search"])


if __name__ == "__main__":
    unittest.main()
