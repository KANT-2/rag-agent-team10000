"""인용한 메시지 행의 쪽 자리(2026-11-27, retrieval.context_message_row_slot) 테스트.

기본값(false)은 지금과 같은 요청이다. 켜면 budget 경로에서, 질문이 화면 메시지를 대괄호로 그대로 옮기고 대괄호 밖에
'메시지'·'오류'·'에러'가 있으며 그 문구가 질문 모델의 오류 메시지 표 행(적용 모델이 원문에 명시된 행)과 정확히 같을 때만
1. 그 행의 쪽이 근거 후보에 있는데 고른 근거에 없으면 낱말 채움이 가장 나중에 고른 근거 하나를 그 쪽으로 바꾸고(근거 수 그대로.
   모델을 둘 이상 묻는 질문은 빼지 않고 더한다),
2. 줄이기가 끝난 그 쪽 묶음에, 빠져 있는 일치 행과 다음 쪽으로 이어지는 행만 넣는다(다른 청크는 끌 때와 같다).
검색 순위와 근거 고르기(_budget_context_indices)는 건드리지 않는다. 새 지시 문장도 없다.

청크는 시험용 가짜 조각이다(설명서 문장 없음). 실제 API를 쓰지 않는다(가짜 생성기).

확인하는 것:
1. 설정: 저장소 값은 false, boolean 이 아니면 ValueError, 키가 없으면 끈 것과 같다. 값을 바꾸면 실행 설정 해시가 다르다.
2. 문구 키: 맨 바깥 대괄호 묶음, 'A (B)' 꼴, 공백·대소문자·끝 마침표.
3. 움직이는 조건(_message_row_match): 대괄호 밖 낱말이 없거나, 다른 모델에만 있는 문구이거나, 범위가 원문에 명시되지 않은
   행(문서 기본값·미확인)이거나, 표 행이 아닌 조각이거나, 어느 행에도 없는 문구이거나, 부분 일치이면 None(요청 그대로).
4. 자리 바꾸기(_message_row_indices): 가장 나중 낱말 채움 자리를 쓰고(번호가 큰 자리가 아니다), 돌려주는 번호는 작은 것부터,
   다른 일치 행의 쪽은 빼지 않고, 자리가 없으면 더하고, 쪽 번호만 같은 다른 문서는 그 쪽이 아니다. 두 모델 질문은 더한다.
5. 요청(_generate_grounded): 끄면 같은 요청, 켜면 그 쪽이 들어가고 일치 행·이어지는 행이 묶음과 글·인용·기록에 있다.
   줄이기를 켜도 꺼도 남는다. 다음 쪽을 따로 보내면 이어지는 행은 그 쪽 묶음에 둔다(짧게 보내는 더한 근거여도).
   그 행을 이미 보내던 질문은 켜도 요청이 그대로다(다른 청크가 더 들어가지 않는다). 한 쪽의 일치 행 둘은 둘 다 넣고,
   자리를 보장하지 않는 세 번째 쪽에는 넣지 않는다.
6. 다른 경로: 표 사실·표 직답·청크 그대로 보내는 방식·budget 이 아닌 profile 은 그대로다.
7. 브로슈어: 꼬리 병합(append·replace)과 한 색인 방식(unified)에서도 일치 행의 쪽이 남고 브로슈어 근거는 그대로 붙는다.
   replace 가 다음 쪽 묶음을 빼면 이어지는 행은 일치 행의 쪽 묶음에 둔다.
"""
from __future__ import annotations

import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from brag import brochures as B  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import PageIndex, build_page_contexts, continuing_row  # noqa: E402
from brag.context_evidence import add_context_chunks  # noqa: E402
from brag.runner import run_config_hash  # noqa: E402
from brag.tracing import Trace  # noqa: E402
from test_brochure_pipeline import bro, view  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서 경로를 시험한다. 제품 브로슈어 스위치(기본 켬)는 모듈 전체에서 끄고, 브로슈어 시험만
# 가짜 브로슈어 조각으로 따로 켠다(끄면 브로슈어 조각 파일이 없는 PC에서도 이 파일이 돈다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


KEY = "context_message_row_slot"
LASER = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]
MODEL = "MFC-L2885DW"
GROUP = ["MFC-L2805DW", "MFC-L2885DW"]      # 메시지 표의 모델 묶음(원문 명시)
OTHER = ["HL-L2464DW"]                      # 다른 모델 전용 행
TABLE = ("가짜 문제 해결", "가짜 알림 표")
PAD = "덧말 " * 30                           # 쪽 묶음 글자 수(350)를 넘기는 채움 글
ROW, CONT = "laser_ko:p0200:005", "laser_ko:p0201:001"   # 일치 행과, 201쪽으로 이어지는 행
MARK = "(PDF 200쪽 '[시험 경고!]' 행에서 이어짐)"
REST = "토너 드럼 용지 걸림 화면 메뉴 리포트 를 어떻게 확인하나요"
Q = f"{MODEL} 에 [시험 경고!] 메시지가 나오면 {REST}"                # 움직이는 질문
Q_TIGHT = f"{MODEL} 에 [시험경고!] 메시지가 나오면 {REST}"           # 띄어쓰기만 다르다(질문 낱말로는 행과 겹치지 않는다)
STILL = {   # 움직이지 않는 질문
    "대괄호 밖에 낱말 없음": f"{MODEL} 에서 [시험 경고!] 를 누르면 {REST}",
    "낱말이 대괄호 안에만": f"{MODEL} 에서 [시험 오류] 를 누르면 {REST}",
    "다른 모델에만 있는 문구": f"{MODEL} 에 [남의 경고] 메시지가 나오면 {REST}",
    "범위가 문서 기본값인 행": f"{MODEL} 에 [기본 경고] 메시지가 나오면 {REST}",
    "범위가 미확인인 행": f"{MODEL} 에 [미확인 경고] 메시지가 나오면 {REST}",
    "표 행이 아닌 조각": f"{MODEL} 에 [글 조각 경고] 메시지가 나오면 {REST}",
    "어느 행에도 없는 문구": f"{MODEL} 에 [없는 경고] 메시지가 나오면 {REST}",
    "앞부분만": f"{MODEL} 에 [시험] 메시지가 나오면 {REST}",
    "뒷부분만": f"{MODEL} 에 [경고!] 메시지가 나오면 {REST}",
    "더 긴 문구": f"{MODEL} 에 [시험 경고! 확인] 메시지가 나오면 {REST}",
    "대괄호 없음": f"{MODEL} 에 시험 경고! 메시지가 나오면 {REST}",
    "따옴표로 묶음": f"{MODEL} 에 '시험 경고!' 메시지가 나오면 {REST}",
}


def text(page, n, body, *, section=("장", "절"), models=LASER, source="document_default"):
    return {"chunk_id": f"laser_ko:p{page:04d}:{n:03d}", "document_id": "laser_ko", "page_pdf": page,
            "section_path": list(section), "section_title": section[-1], "subsection": "", "chunk_type": "text",
            "applicable_models": list(models), "models_source": source, "text": f"{section[-1]}\n{body}"}


def row(page, n, message, cause, action, *, models=GROUP, source="model_group", section=TABLE):
    """오류 메시지 표의 행 하나(칸: 오류 메시지·원인·조치). 행 줄은 ingest 와 같이 '칸 이름: 값'을 ' | '로 잇는다."""
    cells = {op.MESSAGE_CELL: message, "원인": cause, "조치": action}
    line = " | ".join(f"{name}: {value}" for name, value in cells.items() if value)
    return {**text(page, n, line, section=section, models=models, source=source), "chunk_type": "table_row",
            "cells": cells}


def manual(continued_models=GROUP, continued_name=""):
    """가짜 설명서. 글 쪽 12개(100~111쪽, 뒤 6개가 질문 낱말을 더 담는다)와 메시지 표(200~201쪽, 210·215쪽, 220·230·240쪽,
    250쪽, 260·270·280쪽, 300쪽). 200쪽 마지막 행 '[시험 경고!]'(ROW)는 201쪽 첫 행(CONT, 이름 칸이 비었다)으로 이어진다.
    - 215쪽: 범위가 미확인인 행과, 메시지 칸이 있지만 표 행이 아닌 조각(둘 다 일치 행이 아니다).
    - 250쪽: 같은 문구 '[겹친 경고]'의 행 둘. 260·270·280쪽: '[세 쪽 경고]'(세 번째 쪽 280쪽의 행은 둘째 행).
    - 300쪽: 짧은 일치 행 '[짧은 경고]'(둘째 행)와, 질문 낱말(메뉴·리포트)이 든 다른 짧은 행(셋째 행)."""
    pages = [text(100 + i, 1, "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 화면 메뉴 리포트 " + PAD,
                  section=("장", f"절 {i}")) for i in range(12)]
    table = [row(200, n, f"[가짜 알림 {n}]", f"가짜 원인 {n} " + PAD, f"가짜 조치 {n}") for n in range(1, 5)]
    table += [row(200, 5, "[시험 경고!]", "가짜 원인 5 " + PAD * 3, "가짜 조치 5 첫 부분"),
              row(201, 1, continued_name, "", "가짜 조치 5 뒷부분", models=continued_models),
              row(201, 2, "[가짜 알림 6]", "가짜 원인 6", "가짜 조치 6"),
              row(210, 1, "[남의 경고]", "가짜 원인 7", "가짜 조치 7", models=OTHER),
              row(210, 2, "[기본 경고]", "가짜 원인 8", "가짜 조치 8", models=LASER, source="document_default"),
              row(210, 3, "[Test Alarm (시험 알림)]", "가짜 원인 9", "가짜 조치 9"),
              row(210, 4, "[시험 오류]", "가짜 원인 10", "가짜 조치 10"),
              row(220, 1, "[두 쪽 경고]", "가짜 원인 11 " + PAD, "가짜 조치 11"),
              row(230, 1, "[두 쪽 경고]", "가짜 원인 12 " + PAD, "가짜 조치 12", models=[MODEL]),
              row(240, 1, "[두 쪽 경고]", "가짜 원인 13 " + PAD, "가짜 조치 13"),
              row(215, 1, "[미확인 경고]", "가짜 원인 14", "가짜 조치 14", models=LASER, source="unresolved"),
              {**row(215, 2, "[글 조각 경고]", "가짜 원인 15", "가짜 조치 15"), "chunk_type": "text"},
              row(250, 1, "[가짜 알림 20]", "가짜 원인 20 " + PAD * 3, "가짜 조치 20"),
              row(250, 2, "[겹친 경고]", "가짜 원인 21 " + PAD * 3, "가짜 조치 21"),
              row(250, 3, "[겹친 경고]", "가짜 원인 22 " + PAD * 3, "가짜 조치 22"),
              row(260, 1, "[세 쪽 경고]", "가짜 원인 23 " + PAD, "가짜 조치 23"),
              row(270, 1, "[세 쪽 경고]", "가짜 원인 24 " + PAD, "가짜 조치 24"),
              row(280, 1, "[가짜 알림 25]", "가짜 원인 25 " + PAD * 3, "가짜 조치 25"),
              row(280, 2, "[세 쪽 경고]", "가짜 원인 26 " + PAD * 3, "가짜 조치 26"),
              row(300, 1, "[가짜 알림 30]", "가짜 원인 30 " + PAD * 3, "가짜 조치 30"),
              row(300, 2, "[짧은 경고]", "가짜 원인 31 " + PAD, "가짜 조치 31"),
              row(300, 3, "[가짜 알림 32]", "메뉴 리포트 " + PAD, "가짜 조치 32")]
    return pages + table


class World:
    """가짜 조각과 그 근거 후보(anchors = 중심 청크 ID, 검색 순서). 쪽 묶음은 공식 설정과 같은 글자 수로 만든다."""

    def __init__(self, anchors, chunks=None, extra=()):
        self.chunks = [*(chunks or manual()), *extra]
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self.index = PageIndex(self.chunks)
        self.contexts = build_page_contexts([{"chunk_id": cid} for cid in anchors], self.by_id, self.index,
                                            page_chars=350, continuation_chars=400, keep_hit_groups=True)

    def at(self, page: int) -> int:
        return next(i for i, c in enumerate(self.contexts) if c["page_pdf"] == page)


def pages(*numbers, n=1):
    return [f"laser_ko:p{page:04d}:{n:03d}" for page in numbers]


TEXT_PAGES = pages(*range(100, 112))


def swap_world(**options):
    """글 쪽 12개 뒤에 메시지 표 쪽(200쪽, 중심 = 첫 행)이 13번째 후보로 온다(낱말 채움에 밀려 고르지 않는 자리)."""
    return World([*TEXT_PAGES, "laser_ko:p0200:001"], **options)


def retrieval(**switches):
    # 근거 수 늘리기는 끄고 시험한다(켠 것은 Request.test_extras_come_after_the_swapped_selection 이 따로 본다).
    return {**op.CONFIG["retrieval"], "context_budget_extra": 0, KEY: False, **switches}


@contextmanager
def pipeline(world, profile="budget", answer=None, **switches):
    generator = Mock()
    generator.generate.side_effect = answer or (lambda question, contexts, models, trace: {
        "status": "answered", "answer": "a", "used_evidence": [len(contexts)], "issues": []})
    with patch.dict(op.CONFIG, {"retrieval": retrieval(**switches)}), \
            patch.dict(op.CONFIG["generation"], context_profile=profile), \
            patch.object(op, "_generator", return_value=generator), \
            patch.object(op, "_chunks", return_value=(world.chunks, world.by_id)), \
            patch.object(op, "_page_index", return_value=world.index):
        # _spec_row_label_patterns(lru_cache)는 바꿔 끼운 _chunks 로 채워질 수 있으므로 앞뒤로 비운다
        op._spec_row_label_patterns.cache_clear()
        try:
            yield generator
        finally:
            op._spec_row_label_patterns.cache_clear()


def grounded(world, question=Q, models=(MODEL,), contexts=None, **switches):
    """(생성기에 보낸 근거, 결과, trace.retrieval)."""
    with pipeline(world, **switches) as generator:
        trace = Trace(retrieval={})
        result = op._generate_grounded(question, world.contexts if contexts is None else contexts, list(models), trace)
    return generator.generate.call_args.args[1], result, trace.retrieval


def match_of(world, question=Q, models=(MODEL,), contexts=None, **switches):
    with pipeline(world, **{KEY: True, **switches}):
        return op._message_row_match(question, world.contexts if contexts is None else contexts, list(models))


def ids(contexts) -> list[str]:
    return [c["chunk_id"] for c in contexts]


def texts(contexts) -> list[str]:
    return [c["text"] for c in contexts]


def block(contexts, page: int) -> dict:
    return next(c for c in contexts if c["page_pdf"] == page)


# ---------------------------------------------------------------- 1. 설정
class Config(unittest.TestCase):
    def test_official_config_is_on_and_valid(self):
        config = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))["retrieval"]
        self.assertIs(config[KEY], True)       # 2026-11-27 실제 API 실측(AI_WORKLOG 23:40) 뒤에 켰다
        op._validate_retrieval_config(config)

    def test_only_booleans_are_accepted(self):
        for good in (True, False):
            op._validate_retrieval_config(retrieval(**{KEY: good}))
        for bad in (1, 0, "true", "false", None, [], 1.0):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, KEY):
                op._validate_retrieval_config(retrieval(**{KEY: bad}))

    def test_missing_key_means_off(self):
        missing = {k: v for k, v in retrieval().items() if k != KEY}
        op._validate_retrieval_config(missing)
        world = swap_world()
        with pipeline(world), patch.dict(op.CONFIG, {"retrieval": missing}):
            self.assertIsNone(op._message_row_match(Q, world.contexts, [MODEL]))

    def test_flipping_the_switch_changes_the_run_config_hash(self):
        def digest(value):
            config = {**op.CONFIG, "retrieval": retrieval(**{KEY: value})}
            return run_config_hash("brag.official_pipeline:answer", config, {"timeout_s": 60, "max_retries": 1})
        self.assertEqual(digest(False), digest(False))
        self.assertNotEqual(digest(False), digest(True))


# ---------------------------------------------------------------- 2. 문구 키
class Keys(unittest.TestCase):
    def test_key_ignores_spaces_case_and_the_final_period(self):
        self.assertEqual(op._message_key(" Test  Alarm. "), "testalarm")
        self.assertEqual(op._message_key("시험 경고!"), "시험경고!")
        self.assertNotEqual(op._message_key("시험 경고!"), op._message_key("시험 경고"))   # 문장 부호는 떼지 않는다

    def test_cell_keys_take_each_outer_bracket_group(self):
        self.assertEqual(op._message_cell_keys("[시험 경고!]"), {"시험경고!"})
        self.assertEqual(op._message_cell_keys("[가 알림] [나 알림]"), {"가알림", "나알림"})
        # 안쪽 대괄호는 문구에 든다(안쪽 이름만으로는 키가 되지 않는다)
        self.assertEqual(op._message_cell_keys("[시험 [확인] 누름]"), {"시험[확인]누름"})
        self.assertEqual(op._message_cell_keys("대괄호 없는 칸"), set())
        self.assertEqual(op._message_cell_keys("[가]"), set())          # 두 글자 미만
        self.assertEqual(op._message_cell_keys(""), set())

    def test_english_and_korean_pair_gives_three_keys(self):
        self.assertEqual(op._message_cell_keys("[Test Alarm (시험 알림)]"),
                         {"testalarm(시험알림)", "testalarm", "시험알림"})


# ---------------------------------------------------------------- 3. 움직이는 조건
class Trigger(unittest.TestCase):
    def setUp(self):
        self.world = swap_world()

    def test_quoted_message_of_the_asked_model_matches_its_row(self):
        match = match_of(self.world)
        self.assertEqual(ids(match["rows"]), [ROW])
        self.assertEqual(match["pages"], [("laser_ko", 200)])
        self.assertEqual((match["selected"], match["replaced"], match["continued"]), ([], [], []))

    def test_switch_off_never_matches(self):
        self.assertIsNone(match_of(self.world, **{KEY: False}))

    def test_spacing_case_and_period_do_not_matter(self):
        for quoted in ("[시험경고!]", "[ 시험  경고! ]", "[시험 경고!.]"):
            with self.subTest(quoted=quoted):
                match = match_of(self.world, f"{MODEL} 에 {quoted} 메시지가 나오면 {REST}")
                self.assertEqual(ids(match["rows"]), [ROW])
        for quoted in ("[test alarm]", "[시험 알림]", "[TEST ALARM (시험 알림)]"):
            with self.subTest(quoted=quoted):
                match = match_of(self.world, f"{MODEL} 에 {quoted} 메시지가 나오면 {REST}")
                self.assertEqual(ids(match["rows"]), ["laser_ko:p0210:003"])

    def test_any_of_the_three_words_outside_the_brackets_is_enough(self):
        for word in ("메시지가", "오류가", "에러가"):
            with self.subTest(word=word):
                self.assertIsNotNone(match_of(self.world, f"{MODEL} 에 [시험 경고!] {word} 나오면 {REST}"))

    def test_questions_that_must_not_move(self):
        for name, question in STILL.items():
            with self.subTest(name=name):
                self.assertIsNone(match_of(self.world, question))

    def test_other_model_phrase_matches_only_for_that_model(self):
        question = f"HL-L2464DW 에 [남의 경고] 메시지가 나오면 {REST}"
        self.assertEqual(ids(match_of(self.world, question, models=OTHER)["rows"]), ["laser_ko:p0210:001"])
        self.assertIsNone(match_of(self.world, f"HL-L2464DW 에 [시험 경고!] 메시지가 나오면 {REST}", models=OTHER))

    def test_no_asked_model_or_non_page_contexts_never_match(self):
        self.assertIsNone(match_of(self.world, models=()))
        self.assertIsNone(match_of(self.world, contexts=[]))
        fact = [{**self.world.by_id[ROW], "prepared_answer": "가짜 답"}]            # 표 사실 근거(쪽 묶음 아님)
        self.assertIsNone(match_of(self.world, contexts=fact))
        raw = [self.world.by_id[cid] for cid in TEXT_PAGES]                          # 청크 그대로 보내는 방식
        self.assertIsNone(match_of(self.world, contexts=raw))
        self.assertIsNone(match_of(self.world, contexts=[*self.world.contexts, fact[0]]))

    def test_rows_on_many_pages_keep_two_pages_asked_model_first(self):
        question = f"{MODEL} 과 MFC-L2805DW 에 [두 쪽 경고] 메시지가 나오면 {REST}"
        match = match_of(self.world, question, models=("MFC-L2805DW", MODEL))
        # 230쪽 행은 MFC-L2885DW 전용이라 첫 질문 모델(MFC-L2805DW)이 든 220·240쪽 행 뒤에 온다. 쪽은 앞 2개만.
        self.assertEqual(ids(match["rows"]), pages(220, 240, 230))
        self.assertEqual(match["pages"], [("laser_ko", 220), ("laser_ko", 240)])
        one = match_of(self.world, f"{MODEL} 에 [두 쪽 경고] 메시지가 나오면 {REST}")
        self.assertEqual(ids(one["rows"]), pages(220, 230, 240))
        self.assertEqual(one["pages"], [("laser_ko", 220), ("laser_ko", 230)])

    def test_rows_follow_the_order_the_question_quotes_them(self):
        # 문서에서는 200쪽 행이 210쪽 행보다 앞이다. 질문이 먼저 옮긴 문구의 행이 앞에 온다(자리를 보장하는 쪽의 순서).
        later_first = match_of(self.world, f"{MODEL} 에 [시험 알림] 과 [시험 경고!] 메시지가 나오면 {REST}")
        self.assertEqual(ids(later_first["rows"]), ["laser_ko:p0210:003", ROW])
        self.assertEqual(later_first["pages"], [("laser_ko", 210), ("laser_ko", 200)])
        earlier_first = match_of(self.world, f"{MODEL} 에 [시험 경고!] 와 [시험 알림] 메시지가 나오면 {REST}")
        self.assertEqual(ids(earlier_first["rows"]), [ROW, "laser_ko:p0210:003"])

    def test_brackets_are_read_from_the_question_as_written(self):
        # 모델 이름이 대괄호 안에 함께 있으면 그 문구는 행의 문구와 같지 않다(모델 이름을 지우고 맞추지 않는다).
        self.assertIsNone(match_of(self.world, f"[{MODEL} 시험 경고!] 메시지가 나오면 {REST}"))
        self.assertIsNotNone(match_of(self.world, f"[{MODEL}] 에 [시험 경고!] 메시지가 나오면 {REST}"))


# ---------------------------------------------------------------- 4. 자리 바꾸기
def fixed_selection(selected, fill_order):
    """_budget_context_indices 대신 정해 둔 결과를 돌려준다(낱말 채움 번호는 fill 에 고른 순서대로)."""
    def fake(question, contexts, models, fill=None):
        if fill is not None:
            fill.extend(fill_order)
        return sorted(selected)
    return fake


class Swap(unittest.TestCase):
    def indices(self, world, question=Q, selection=None, fill=None):
        with pipeline(world, **{KEY: True}):
            match = op._message_row_match(question, world.contexts, [MODEL])
            base_fill: list[int] = []
            base = op._budget_context_indices(question, world.contexts, [MODEL], base_fill)
            with patch.object(op, "_budget_context_indices", selection) if selection else patch.dict({}, {}):
                out = op._message_row_indices(question, world.contexts, [MODEL], fill, match=match)
        return base, base_fill, out, match

    def test_row_page_takes_the_latest_word_fill_place(self):
        world = swap_world()
        fill: list[int] = []
        base, base_fill, out, match = self.indices(world, fill=fill)
        place = world.at(200)
        self.assertNotIn(place, base)                       # 낱말 채움에 밀려 고르지 않던 쪽
        self.assertGreaterEqual(len(base_fill), 2)
        victim = base_fill[-1]
        self.assertEqual(out, sorted([*(i for i in base if i != victim), place]))
        self.assertEqual(len(out), len(base))               # 근거 수 그대로
        self.assertTrue({0, 1, 2} <= set(out))              # 앞 세 근거는 그대로
        self.assertEqual(fill, base_fill[:-1])              # 뺀 자리는 낱말 채움 번호에서 뺀다
        self.assertEqual(match["selected"], [world.contexts[place]["chunk_id"]])
        self.assertEqual(match["replaced"], [world.contexts[victim]["chunk_id"]])

    def test_fill_list_is_optional(self):
        world = swap_world()
        fill: list[int] = []
        self.assertEqual(self.indices(world)[2], self.indices(world, fill=fill)[2])

    def test_selected_row_page_changes_nothing(self):
        world = World(["laser_ko:p0200:001", *TEXT_PAGES])   # 표 쪽이 첫 근거
        fill: list[int] = []
        base, base_fill, out, match = self.indices(world, fill=fill)
        self.assertIn(world.at(200), base)
        self.assertEqual((out, fill), (base, base_fill))
        self.assertEqual((match["selected"], match["replaced"]), ([], []))

    def test_row_page_outside_the_candidates_changes_nothing(self):
        world = World(TEXT_PAGES)                             # 표 쪽이 후보에 없다
        fill: list[int] = []
        base, base_fill, out, match = self.indices(world, fill=fill)
        self.assertEqual(ids(match["rows"]), [ROW])
        self.assertEqual((out, fill), (base, base_fill))
        self.assertEqual((match["selected"], match["replaced"]), ([], []))

    def test_without_a_word_fill_place_the_page_is_added(self):
        world = swap_world()
        fill: list[int] = []
        _, _, out, match = self.indices(world, selection=fixed_selection([0, 1, 2, 5], []), fill=fill)
        self.assertEqual(out, [0, 1, 2, 5, world.at(200)])   # 앞 세 근거·모델 근거는 빼지 않고 더한다
        self.assertEqual((match["replaced"], fill), ([], []))
        self.assertEqual(match["selected"], ["laser_ko:p0200:001"])

    def test_another_message_row_page_is_never_the_victim(self):
        world = World([*TEXT_PAGES, *pages(220, 230)])
        a, b = world.at(220), world.at(230)
        question = f"{MODEL} 에 [두 쪽 경고] 메시지가 나오면 {REST}"
        fill: list[int] = []
        # 낱말 채움이 6 → 7 → 220쪽 순으로 골랐다. 230쪽에 자리를 줄 때 220쪽(일치 행의 쪽)이 아닌 7번을 뺀다.
        _, _, out, match = self.indices(world, question, fixed_selection([0, 1, 2, 6, 7, a], [6, 7, a]), fill)
        self.assertEqual(out, [0, 1, 2, 6, a, b])
        self.assertEqual(match["replaced"], [world.contexts[7]["chunk_id"]])
        self.assertEqual(fill, [6])                           # 일치 행의 쪽은 꼬리 병합 replace 에 내주지 않는다

    def test_two_missing_pages_take_the_two_latest_places(self):
        world = World([*TEXT_PAGES, *pages(220, 230)])
        a, b = world.at(220), world.at(230)
        question = f"{MODEL} 에 [두 쪽 경고] 메시지가 나오면 {REST}"
        fill: list[int] = []
        _, _, out, match = self.indices(world, question, fixed_selection([0, 1, 2, 6, 7, 8], [6, 7, 8]), fill)
        self.assertEqual(out, [0, 1, 2, 6, a, b])
        self.assertEqual(match["replaced"], ids([world.contexts[7], world.contexts[8]]))
        self.assertEqual(match["selected"], pages(220, 230))
        self.assertEqual(fill, [6])
        # 자리가 하나뿐이면 하나만 바꾸고 나머지는 더한다
        _, _, out, match = self.indices(world, question, fixed_selection([0, 1, 2, 6], [6]))
        self.assertEqual(out, [0, 1, 2, a, b])
        self.assertEqual(match["replaced"], [world.contexts[6]["chunk_id"]])

    def test_row_page_picked_by_word_fill_is_kept_out_of_the_fill_list(self):
        world = swap_world()
        place = world.at(200)
        fill: list[int] = []
        _, _, out, match = self.indices(world, selection=fixed_selection([0, 1, 2, 6, 7, place], [6, place, 7]),
                                        fill=fill)
        self.assertEqual(out, [0, 1, 2, 6, 7, place])         # 이미 고른 쪽이라 고르기는 그대로
        self.assertEqual(fill, [6, 7])                         # 꼬리 병합 replace 가 뺄 수 있는 자리에서 표 쪽을 뺀다
        self.assertEqual((match["selected"], match["replaced"]), ([], []))

    def test_latest_pick_leaves_even_when_it_is_not_the_highest_number(self):
        world = swap_world()
        place = world.at(200)
        fill: list[int] = []
        # 낱말 채움이 8 → 9 → 6 순으로 골랐다. 가장 나중에 고른 6번이 빠진다(번호가 가장 큰 9번이 아니다).
        _, _, out, match = self.indices(world, selection=fixed_selection([0, 1, 2, 6, 8, 9], [8, 9, 6]), fill=fill)
        self.assertEqual(out, [0, 1, 2, 8, 9, place])
        self.assertEqual(match["replaced"], [world.contexts[6]["chunk_id"]])
        self.assertEqual(fill, [8, 9])

    def test_numbers_come_back_in_ascending_order(self):
        # 표 쪽이 후보 가운데(6번째)에 있다. 자리를 받아도 보내는 순서는 검색 순서(작은 번호부터)다.
        world = World([*TEXT_PAGES[:5], "laser_ko:p0200:001", *TEXT_PAGES[5:]])
        place = world.at(200)
        self.assertEqual(place, 5)
        _, _, out, match = self.indices(world, selection=fixed_selection([0, 1, 2, 8, 9, 10], [9, 10, 8]))
        self.assertEqual(out, [0, 1, 2, place, 9, 10])
        self.assertEqual(match["replaced"], [world.contexts[8]["chunk_id"]])
        with patch.object(op, "_budget_context_indices", fixed_selection([0, 1, 2, 8, 9, 10], [9, 10, 8])):
            on, _, trace = grounded(world, **{KEY: True})
        self.assertEqual([c["page_pdf"] for c in on], [world.contexts[i]["page_pdf"] for i in out])
        numbers = [entry["context_number"] for entry in trace["generation_context_chunk_ids"][0]]
        self.assertEqual(numbers, [i + 1 for i in out])

    def test_same_page_number_in_another_document_is_not_the_row_page(self):
        other = {**text(200, 1, "토너 드럼 용지 걸림 화면 메뉴 리포트 " + PAD, section=("장", "다른 문서 절")),
                 "chunk_id": "inkjet_ko:p0200:001", "document_id": "inkjet_ko"}
        world = World([*TEXT_PAGES, other["chunk_id"]], extra=[other])     # 표 쪽(laser_ko 200쪽)은 후보에 없다
        self.assertEqual(world.contexts[-1]["document_id"], "inkjet_ko")
        fill: list[int] = []
        _, _, out, match = self.indices(world, selection=fixed_selection([0, 1, 2, 6, 7, 8], [6, 7, 8]), fill=fill)
        self.assertEqual(out, [0, 1, 2, 6, 7, 8])
        self.assertEqual((match["selected"], match["replaced"], fill), ([], [], [6, 7, 8]))
        # 그 다른 문서의 200쪽을 보내더라도 그 묶음에 일치 행을 넣지 않는다(요청이 끌 때와 같다).
        there = len(world.contexts) - 1
        with patch.object(op, "_budget_context_indices", fixed_selection([0, 1, 2, 6, 7, there], [6, 7, there])):
            off, _, _ = grounded(world)
            on, _, trace = grounded(world, **{KEY: True})
        self.assertEqual(on[-1]["chunk_id"], other["chunk_id"])
        self.assertEqual(on, off)
        self.assertEqual((trace["message_row_match"]["rows"], trace["message_row_match"]["selected"]), ([ROW], []))

    def test_question_with_two_models_adds_the_page_and_takes_nothing_out(self):
        world = swap_world()
        place = world.at(200)
        both = ["MFC-L2805DW", MODEL]
        question = f"MFC-L2805DW 와 {MODEL} 에 [시험 경고!] 메시지가 나오면 {REST}"
        with pipeline(world, **{KEY: True}):
            match = op._message_row_match(question, world.contexts, both)
            base_fill: list[int] = []
            base = op._budget_context_indices(question, world.contexts, both, base_fill)
            fill: list[int] = []
            out = op._message_row_indices(question, world.contexts, both, fill, match=match)
        self.assertNotIn(place, base)
        self.assertTrue(base_fill)                                # 뺄 수 있는 낱말 채움 자리가 있는데도
        self.assertEqual(out, sorted([*base, place]))             # 고른 근거는 모두 남고 표 쪽만 더한다
        self.assertEqual(fill, base_fill)
        self.assertEqual((match["selected"], match["replaced"]), (["laser_ko:p0200:001"], []))
        off, _, _ = grounded(world, question, models=both)
        on, _, trace = grounded(world, question, models=both, **{KEY: True})
        self.assertEqual(len(on), len(off) + 1)
        self.assertEqual([c for c in on if c["page_pdf"] != 200], off)     # 끌 때 보내던 근거는 글자 그대로
        self.assertTrue({ROW, CONT} <= set(block(on, 200)["context_chunk_ids"]))
        self.assertEqual(trace["message_row_match"]["replaced"], [])

    def test_third_page_of_the_message_gets_no_place(self):
        world = World([*TEXT_PAGES, *pages(240)])             # 일치 행이 있는 세 번째 쪽만 후보에 있다
        question = f"{MODEL} 에 [두 쪽 경고] 메시지가 나오면 {REST}"
        base, _, out, match = self.indices(world, question)
        self.assertEqual(out, base)
        self.assertEqual(match["selected"], [])


# ---------------------------------------------------------------- 5. 요청
class Request(unittest.TestCase):
    def test_off_sends_the_same_request_as_without_the_key(self):
        world = swap_world()
        off, off_result, off_trace = grounded(world)
        self.assertNotIn(200, [c["page_pdf"] for c in off])            # 끄면 표 쪽을 보내지 않는다
        self.assertNotIn("message_row_match", off_trace)
        missing = {k: v for k, v in retrieval().items() if k != KEY}
        with pipeline(world) as generator, patch.dict(op.CONFIG, {"retrieval": missing}):
            trace = Trace(retrieval={})
            result = op._generate_grounded(Q, world.contexts, [MODEL], trace)
        self.assertEqual(generator.generate.call_args.args[1], off)
        self.assertEqual((result, trace.retrieval), (off_result, off_trace))
        # 끄면 근거 고르기를 지금과 같은 모양(질문·근거·모델 셋만)으로 한 번 부른다
        with pipeline(world), patch.object(op, "_budget_context_indices", wraps=op._budget_context_indices) as spy:
            op._generate_grounded(Q, world.contexts, [MODEL], Trace(retrieval={}))
        self.assertEqual([call.args for call in spy.call_args_list], [(Q, world.contexts, [MODEL])])
        self.assertEqual([call.kwargs for call in spy.call_args_list], [{}])

    def test_on_gives_the_row_page_the_latest_word_fill_place(self):
        world = swap_world()
        off, _, off_trace = grounded(world)
        on, result, trace = grounded(world, **{KEY: True})
        with pipeline(world):
            fill: list[int] = []
            base = op._budget_context_indices(Q, world.contexts, [MODEL], fill)
        place, victim = world.at(200), fill[-1]
        kept = [i for i in base if i != victim]
        self.assertEqual(ids(on), ids([world.contexts[i] for i in [*kept, place]]))
        self.assertEqual(len(on), len(off))                              # 근거 수 그대로
        gone = world.contexts[victim]["chunk_id"]
        self.assertEqual(texts(on[:-1]), [c["text"] for c in off if c["chunk_id"] != gone])   # 남은 근거 글은 그대로
        sent = block(on, 200)
        self.assertEqual(sent["chunk_id"], "laser_ko:p0200:001")        # 중심 청크(인용 앵커)는 그대로
        self.assertNotIn(ROW, world.contexts[place]["context_chunk_ids"])   # 원래 묶음에는 글자 수 한도로 없던 행
        self.assertIn(ROW, sent["context_chunk_ids"])
        self.assertIn(CONT, sent["context_chunk_ids"])
        order = [world.index.pos[cid] for cid in sent["context_chunk_ids"]]
        self.assertEqual(order, sorted(order))                           # 문서 순서
        self.assertIn("오류 메시지: [시험 경고!] | 원인: 가짜 원인 5", sent["text"])
        self.assertIn("조치: 가짜 조치 5 첫 부분 (PDF 201쪽으로 이어짐)", sent["text"])
        self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", sent["text"])   # 이어지는 행은 이어짐 표시와 함께
        self.assertEqual(sent["citation_chunk_ids"][0], "laser_ko:p0200:001")
        self.assertTrue({ROW, CONT} <= set(sent["citation_chunk_ids"]))
        self.assertEqual(trace["message_row_match"], {
            "rows": [ROW], "pages": [["laser_ko", 200]], "selected": ["laser_ko:p0200:001"],
            "replaced": [world.contexts[victim]["chunk_id"]], "continued": [CONT]})
        numbers = [entry["context_number"] for entry in trace["generation_context_chunk_ids"][0]]
        self.assertEqual(numbers, [i + 1 for i in [*kept, place]])
        self.assertEqual(trace["generation_context_chunk_ids"][0][-1]["chunk_ids"], sent["context_chunk_ids"])
        self.assertEqual(result["used_evidence"], [place + 1])           # 마지막으로 보낸 근거의 원래 번호
        self.assertIs(result["sent_contexts"][place + 1], sent)
        self.assertEqual(sorted(result["sent_contexts"]), numbers)
        self.assertNotIn("message_row_match", off_trace)

    def test_questions_that_must_not_move_send_the_same_request(self):
        world = swap_world()
        for name, question in STILL.items():
            with self.subTest(name=name):
                off, off_result, off_trace = grounded(world, question)
                on, on_result, on_trace = grounded(world, question, **{KEY: True})
                self.assertEqual(on, off)
                self.assertEqual((on_result, on_trace), (off_result, off_trace))
                self.assertNotIn("message_row_match", on_trace)

    def test_selected_row_page_only_gains_the_row_and_its_continuation(self):
        world = World([TEXT_PAGES[0], "laser_ko:p0200:001", *TEXT_PAGES[1:]])   # 표 쪽이 두 번째 근거
        for question in (Q, Q_TIGHT):
            with self.subTest(question=question):
                off, _, _ = grounded(world, question)
                on, _, trace = grounded(world, question, **{KEY: True})
                self.assertEqual(ids(on), ids(off))                      # 고른 근거와 순서는 그대로
                others = [c for c in on if c["page_pdf"] != 200]
                self.assertEqual(others, [c for c in off if c["page_pdf"] != 200])
                before, after = block(off, 200), block(on, 200)
                # 끄면 줄이기 때문에 일치 행(글자 수 한도 밖)도 이어지는 행(질문 낱말 없음)도 없다
                self.assertFalse({ROW, CONT} & set(before["context_chunk_ids"]))
                self.assertEqual([cid for cid in after["context_chunk_ids"] if cid not in (ROW, CONT)],
                                 before["context_chunk_ids"])           # 있던 청크는 그대로, 두 행만 더한다
                self.assertIn("오류 메시지: [시험 경고!]", after["text"])
                self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", after["text"])
                self.assertEqual(trace["message_row_match"], {
                    "rows": [ROW], "pages": [["laser_ko", 200]], "selected": [], "replaced": [], "continued": [CONT]})

    def test_rows_are_held_with_pruning_off_too(self):
        world = swap_world()
        plain = {"context_prune_from_rank": 0, "context_match_chars": 0, "context_group_tail_chars": 0}
        off, _, _ = grounded(world, **plain)
        on, _, _ = grounded(world, **plain, **{KEY: True})
        self.assertNotIn(200, [c["page_pdf"] for c in off])
        sent = block(on, 200)
        self.assertTrue({ROW, CONT} <= set(sent["context_chunk_ids"]))
        self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", sent["text"])

    def test_next_page_sent_on_its_own_keeps_the_continued_row_in_its_block(self):
        # 201쪽(중심 = 둘째 행)이 두 번째 근거로 따로 온다. 200쪽은 낱말 채움 자리를 받는다.
        world = World([TEXT_PAGES[0], "laser_ko:p0201:002", *TEXT_PAGES[1:], "laser_ko:p0200:001"])
        off, _, _ = grounded(world)
        on, _, trace = grounded(world, **{KEY: True})
        self.assertNotIn(CONT, block(off, 201)["context_chunk_ids"])    # 끄면 줄이기가 뺀다(질문 낱말 없음)
        self.assertNotIn(200, [c["page_pdf"] for c in off])
        first, second = block(on, 200), block(on, 201)
        self.assertIn(ROW, first["context_chunk_ids"])
        self.assertNotIn(CONT, first["context_chunk_ids"])               # 두 번 보내지 않는다
        self.assertIn(CONT, second["context_chunk_ids"])
        self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", second["text"])
        self.assertIn("(PDF 201쪽으로 이어짐)", first["text"])
        self.assertEqual(trace["message_row_match"]["continued"], [CONT])

    def test_continued_row_of_another_model_is_not_attached(self):
        world = swap_world(chunks=manual(continued_models=["MFC-L2805DW"]))   # 이어지는 행에 질문 모델이 없다
        on, _, trace = grounded(world, **{KEY: True})
        sent = block(on, 200)
        self.assertIn(ROW, sent["context_chunk_ids"])
        self.assertNotIn(CONT, sent["context_chunk_ids"])
        self.assertEqual(trace["message_row_match"]["continued"], [])

    def test_row_that_does_not_continue_brings_only_itself(self):
        # 201쪽 첫 행이 새 행이다(이름 칸이 있다). 표 쪽은 두 번째 근거로 이미 고른다.
        world = World([TEXT_PAGES[0], "laser_ko:p0200:001", *TEXT_PAGES[1:]],
                      chunks=manual(continued_name="[가짜 알림 7]"))
        self.assertIsNone(continuing_row(world.by_id[ROW], world.index))
        off, _, _ = grounded(world)
        on, _, trace = grounded(world, **{KEY: True})
        before, after = block(off, 200), block(on, 200)
        self.assertNotIn(ROW, before["context_chunk_ids"])
        self.assertEqual([cid for cid in after["context_chunk_ids"] if cid != ROW], before["context_chunk_ids"])
        self.assertIn(ROW, after["context_chunk_ids"])
        self.assertNotIn("행에서 이어짐", after["text"])
        self.assertNotIn("(PDF 201쪽으로 이어짐)", after["text"])
        self.assertEqual(trace["message_row_match"]["continued"], [])

    def test_request_that_already_sends_the_row_is_unchanged(self):
        # 300쪽: 끌 때도 '질문과 맞는 청크 더하기'(250자)가 짧은 일치 행(둘째 행)을 넣는다. 같은 쪽 셋째 행도 질문 낱말이
        # 있지만 글자 수가 남지 않아 빠진다. 켜도 그 셋째 행이 더 들어가면 안 된다(줄이기 앞에 일치 행을 먼저 넣으면 들어간다).
        world = World([TEXT_PAGES[0], "laser_ko:p0300:001", *TEXT_PAGES[1:]])
        question = f"{MODEL} 에 [짧은 경고] 메시지가 나오면 {REST}"
        off, off_result, off_trace = grounded(world, question)
        on, on_result, on_trace = grounded(world, question, **{KEY: True})
        self.assertNotIn("laser_ko:p0300:002", world.contexts[world.at(300)]["context_chunk_ids"])
        self.assertEqual(block(off, 300)["context_chunk_ids"], ["laser_ko:p0300:001", "laser_ko:p0300:002"])
        self.assertEqual(on, off)                                           # 요청이 그대로다
        self.assertEqual(on_result, off_result)
        self.assertEqual(on_trace.pop("message_row_match"), {
            "rows": ["laser_ko:p0300:002"], "pages": [["laser_ko", 300]], "selected": [], "replaced": [],
            "continued": []})
        self.assertEqual(on_trace, off_trace)                               # 기록은 message_row_match 만 더 있다

    def test_row_page_outside_the_candidates_sends_the_same_request(self):
        world = World(TEXT_PAGES)                                           # 표 쪽이 근거 후보에 없다
        off, off_result, off_trace = grounded(world)
        on, on_result, on_trace = grounded(world, **{KEY: True})
        self.assertEqual((on, on_result), (off, off_result))                # 후보에 없는 쪽은 넣지 않는다
        # 기록의 continued 는 실제로 넣은 행만 적는다(보내지 않은 쪽의 이어지는 행은 적지 않는다)
        self.assertEqual(on_trace.pop("message_row_match"), {
            "rows": [ROW], "pages": [["laser_ko", 200]], "selected": [], "replaced": [], "continued": []})
        self.assertEqual(on_trace, off_trace)

    def test_two_matched_rows_on_one_page_are_both_put_in(self):
        world = World([TEXT_PAGES[0], "laser_ko:p0250:001", *TEXT_PAGES[1:]])
        question = f"{MODEL} 에 [겹친 경고] 메시지가 나오면 {REST}"
        rows = ["laser_ko:p0250:002", "laser_ko:p0250:003"]
        off, _, _ = grounded(world, question)
        on, _, trace = grounded(world, question, **{KEY: True})
        self.assertFalse(set(rows) & set(block(off, 250)["context_chunk_ids"]))   # 끄면 글자 수 한도 밖이라 둘 다 없다
        self.assertEqual(block(on, 250)["context_chunk_ids"], ["laser_ko:p0250:001", *rows])
        self.assertEqual([c for c in on if c["page_pdf"] != 250], [c for c in off if c["page_pdf"] != 250])
        self.assertEqual(trace["message_row_match"]["rows"], rows)

    def test_sent_third_page_of_the_message_is_left_as_it_is(self):
        # 자리를 보장하는 쪽은 앞 2쪽(260·270쪽)뿐이다. 세 번째 쪽(280쪽)은 이미 보내는 근거여도 행을 넣지 않는다.
        world = World([TEXT_PAGES[0], "laser_ko:p0280:001", *TEXT_PAGES[1:]])
        question = f"{MODEL} 에 [세 쪽 경고] 메시지가 나오면 {REST}"
        off, _, off_trace = grounded(world, question)
        on, _, on_trace = grounded(world, question, **{KEY: True})
        self.assertNotIn("laser_ko:p0280:002", block(off, 280)["context_chunk_ids"])
        self.assertEqual(on, off)
        self.assertEqual(on_trace.pop("message_row_match"), {
            "rows": ["laser_ko:p0260:001", "laser_ko:p0270:001", "laser_ko:p0280:002"],
            "pages": [["laser_ko", 260], ["laser_ko", 270]], "selected": [], "replaced": [], "continued": []})
        self.assertEqual(on_trace, off_trace)

    def test_next_page_sent_as_a_short_extra_keeps_the_continued_row(self):
        # 201쪽이 '근거 수 늘리기'로 더한 근거(150자로 짧게 보냄)다. 짧게 줄인 뒤에도 이어지는 행은 그 묶음에 남는다.
        world = World([TEXT_PAGES[0], "laser_ko:p0200:001", *TEXT_PAGES[1:], "laser_ko:p0201:002"])
        extra = {"context_budget_extra": 1, "context_budget_extra_min_words": 1, "context_budget_extra_chars": 150}
        with patch.object(op, "_budget_extra_indices", return_value=[world.at(201)]):
            off, _, _ = grounded(world, **extra)
            on, _, trace = grounded(world, **extra, **{KEY: True})
        self.assertEqual((off[-1]["page_pdf"], on[-1]["page_pdf"]), (201, 201))
        self.assertIn("trimmed_from", off[-1])                           # 끄면 짧게 줄이면서 이어지는 행이 빠진다
        self.assertEqual(off[-1]["context_chunk_ids"], ["laser_ko:p0201:002"])
        self.assertEqual(on[-1]["context_chunk_ids"], [CONT, "laser_ko:p0201:002"])
        self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", on[-1]["text"])
        self.assertNotIn(CONT, block(on, 200)["context_chunk_ids"])       # 두 번 보내지 않는다
        self.assertIn(ROW, block(on, 200)["context_chunk_ids"])
        self.assertEqual(trace["message_row_match"]["continued"], [CONT])

    def test_continued_row_follows_the_asked_models_of_its_row(self):
        table_second = [TEXT_PAGES[0], "laser_ko:p0200:001", *TEXT_PAGES[1:]]
        # 질문 모델 둘 가운데 행(GROUP)에 든 것은 MFC-L2885DW 하나다. 이어지는 행(GROUP)에 그 모델이 있으므로 넣는다
        # (행에 없는 HL-L2464DW 가 이어지는 행에 없다고 빼지 않는다).
        world = World(table_second)
        question = f"{MODEL} 과 HL-L2464DW 에 [시험 경고!] 메시지가 나오면 {REST}"
        on, _, trace = grounded(world, question, models=(MODEL, "HL-L2464DW"), **{KEY: True})
        self.assertTrue({ROW, CONT} <= set(block(on, 200)["context_chunk_ids"]))
        self.assertEqual(trace["message_row_match"]["continued"], [CONT])
        # 행에 든 질문 모델이 둘인데 이어지는 행에는 하나만 있으면 넣지 않는다(둘 다 있어야 한다).
        world = World(table_second, chunks=manual(continued_models=["MFC-L2805DW"]))
        question = f"MFC-L2805DW 와 {MODEL} 에 [시험 경고!] 메시지가 나오면 {REST}"
        on, _, trace = grounded(world, question, models=("MFC-L2805DW", MODEL), **{KEY: True})
        self.assertIn(ROW, block(on, 200)["context_chunk_ids"])
        self.assertNotIn(CONT, block(on, 200)["context_chunk_ids"])
        self.assertEqual(trace["message_row_match"]["continued"], [])

    def test_trace_without_a_retrieval_record_still_sends_the_row(self):
        world = swap_world()
        with pipeline(world, **{KEY: True}) as generator:
            trace = Trace()
            self.assertIsNone(trace.retrieval)
            op._generate_grounded(Q, world.contexts, [MODEL], trace)
        self.assertIsNone(trace.retrieval)
        self.assertTrue({ROW, CONT} <= set(block(generator.generate.call_args.args[1], 200)["context_chunk_ids"]))

    def test_extras_come_after_the_swapped_selection(self):
        world = swap_world()
        extra = {"context_budget_extra": 2, "context_budget_extra_min_words": 1}
        off, _, _ = grounded(world, **extra)
        on, _, trace = grounded(world, **extra, **{KEY: True})
        self.assertEqual(len(on), len(off))
        self.assertEqual(len(on), len(grounded(world)[0]) + 2)            # 근거 수 늘리기는 그대로 2개
        base = len(on) - 2
        self.assertEqual(on[base - 1]["page_pdf"], 200)                   # 표 쪽은 고른 근거 자리(더한 근거 앞)
        self.assertTrue({ROW, CONT} <= set(on[base - 1]["context_chunk_ids"]))
        self.assertEqual(trace["message_row_match"]["selected"], ["laser_ko:p0200:001"])


class Helpers(unittest.TestCase):
    def test_continuing_row_is_the_first_row_of_the_next_page(self):
        world = swap_world()
        self.assertEqual(continuing_row(world.by_id[ROW], world.index)["chunk_id"], CONT)
        self.assertIsNone(continuing_row(world.by_id["laser_ko:p0200:004"], world.index))   # 쪽의 마지막 행이 아니다
        self.assertIsNone(continuing_row(world.by_id["laser_ko:p0210:004"], world.index))   # 다음 쪽이 없다

    def test_add_context_chunks_inserts_in_document_order_and_cites(self):
        world = swap_world()
        context = world.contexts[world.at(200)]
        added = add_context_chunks(context, world.by_id, world.index, [world.by_id[CONT], world.by_id[ROW]])
        have = context["context_chunk_ids"]
        self.assertEqual([cid for cid in added["context_chunk_ids"] if cid != ROW], have)
        self.assertEqual(added["context_chunk_ids"].index(ROW), have.index(CONT))        # 200쪽 행은 201쪽 행 앞
        self.assertEqual(added["citation_chunk_ids"], [*context["citation_chunk_ids"], ROW])
        self.assertIn("[시험 경고!]", added["text"])
        self.assertNotIn("[시험 경고!]", context["text"])
        # 넣을 것이 없거나 쪽 묶음이 아니면 같은 객체를 그대로 돌려준다
        self.assertIs(add_context_chunks(added, world.by_id, world.index, [world.by_id[ROW]]), added)
        self.assertIs(add_context_chunks(context, world.by_id, world.index, []), context)
        fact = {**world.by_id[ROW], "prepared_answer": "가짜 답"}
        self.assertIs(add_context_chunks(fact, world.by_id, world.index, [world.by_id[CONT]]), fact)


# ---------------------------------------------------------------- 6. 다른 경로
class OtherPaths(unittest.TestCase):
    def test_fact_context_and_raw_chunks_are_sent_unchanged(self):
        world = swap_world()
        fact = [{**world.by_id["laser_ko:p0200:001"], "prepared_answer": "가짜 답"}]   # 일치 행과 같은 쪽의 표 사실
        raw = [world.by_id[cid] for cid in (*TEXT_PAGES, "laser_ko:p0200:001")]
        for name, contexts in (("표 사실", fact), ("청크 그대로", raw)):
            with self.subTest(name=name):
                off, off_result, off_trace = grounded(world, contexts=contexts)
                on, on_result, on_trace = grounded(world, contexts=contexts, **{KEY: True})
                self.assertEqual(on, off)
                self.assertEqual((on_result, on_trace), (off_result, off_trace))
                self.assertNotIn("message_row_match", on_trace)

    def test_other_profiles_send_every_context_unchanged(self):
        world = swap_world()
        for profile in (None, "standard", "adaptive"):
            with self.subTest(profile=profile):
                off, _, off_trace = grounded(world, profile=profile)
                on, _, on_trace = grounded(world, profile=profile, **{KEY: True})
                self.assertEqual(on, off)
                self.assertEqual(on_trace, off_trace)
                self.assertNotIn("message_row_match", on_trace)

    def answer(self, world, **patches):
        """op.answer 를 가짜 검색·가짜 생성기로 부른다. (생성기에 보낸 근거 목록들, 결과, trace.retrieval)."""
        calls = []

        def generate(question, contexts, models, trace):
            calls.append(contexts)
            return {"status": "answered", "answer": "가짜 답", "used_evidence": [1], "issues": [],
                    "served_model": "fake"}
        with pipeline(world, answer=generate, **{KEY: True}), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": c["chunk_id"]} for c in world.contexts]), \
                patch.object(op, "_contexts", return_value=world.contexts):
            trace = Trace(retrieval={})
            with patch.multiple(op, **patches):
                result = op.answer({"question": Q, "question_id": "q"}, trace)
        return calls, result, trace.retrieval

    def test_manual_fact_route_is_untouched(self):
        world = swap_world()
        source = world.by_id["laser_ko:p0200:001"]
        fact = SimpleNamespace(chunk=source, answer="가짜 답")
        calls, result, trace = self.answer(world, find_manual_fact=Mock(return_value=fact))
        self.assertEqual(trace["answer_route"], "manual_fact")
        self.assertEqual(calls, [[{**source, "prepared_answer": "가짜 답"}]])
        self.assertNotIn("message_row_match", trace)
        self.assertEqual(ids(result["citations"]), [source["chunk_id"]])

    def test_spec_row_first_route_is_untouched(self):
        world = swap_world()
        source = world.by_id["laser_ko:p0200:001"]
        found = (1, "가짜 항목", "가짜 값", [], source)
        with patch.dict(op.CONFIG["generation"], spec_row_first=True):
            calls, result, trace = self.answer(world, find_manual_fact=Mock(return_value=None),
                                               _spec_row_match=Mock(return_value=found))
        self.assertEqual(trace["answer_route"], "spec_row_first")
        self.assertEqual([ids(sent) for sent in calls], [[source["chunk_id"]]])   # 짧은 확인 호출 한 번뿐
        self.assertNotIn("message_row_match", trace)

    def test_rag_route_through_answer_records_the_match_and_cites_the_row(self):
        world = swap_world()

        def cite_row_page(question, contexts, models, trace):
            return {"status": "answered", "answer": "가짜 답", "used_evidence": [len(contexts)], "issues": [],
                    "served_model": "fake"}
        with pipeline(world, answer=cite_row_page, **{KEY: True}), \
                patch.dict(op.CONFIG["generation"], spec_row_first=False), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": c["chunk_id"]} for c in world.contexts]), \
                patch.object(op, "_contexts", return_value=world.contexts), \
                patch.object(op, "find_manual_fact", return_value=None):
            trace = Trace(retrieval={})
            result = op.answer({"question": Q, "question_id": "q"}, trace)
        self.assertEqual(trace.retrieval["answer_route"], "rag")
        self.assertEqual(trace.retrieval["message_row_match"]["rows"], [ROW])
        cited = ids(result["citations"])
        self.assertEqual(cited[0], "laser_ko:p0200:001")                 # 중심 청크가 첫 인용
        self.assertTrue({ROW, CONT} <= set(cited))                        # 넣은 행도 인용에 남는다


# ---------------------------------------------------------------- 7. 브로슈어
REAL = B._config.__wrapped__()   # 저장소의 configs/brochures.yaml (문서 목록은 그대로 쓰고 search 만 바꾼다)
BROCHURE = [view(bro("laser_bro_ko", 2 + n, 1, "제품 소개", body, [MODEL], section="제품 소개"))
            for n, body in enumerate(("토너 드럼 일체형 설계", "용지 걸림을 줄이는 경로"))]


class Brochures(unittest.TestCase):
    def world(self, anchors, tail=True):
        """설명서 근거(anchors) 뒤(tail) 또는 네 번째 자리(unified)에 브로슈어 근거 2개."""
        world = World(anchors, extra=BROCHURE)
        brochure = build_page_contexts([{"chunk_id": c["chunk_id"]} for c in BROCHURE], world.by_id, world.index,
                                       page_chars=350)
        self.manual = len(world.contexts)
        world.contexts = world.contexts + brochure if tail else world.contexts[:3] + brochure + world.contexts[3:]
        return world

    def grounded(self, world, on, **search):
        config = {**REAL, "search": {**REAL["search"], "tail_min_words": 1, **search}}
        with patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(B, "_config", return_value=config):
            B.search_settings.cache_clear()
            try:
                return grounded(world, include_brochure_documents=True, **{KEY: on})
            finally:
                B.search_settings.cache_clear()

    def test_tail_append_keeps_the_row_page_and_adds_brochures_after(self):
        plain = swap_world()
        expected, _, _ = grounded(plain, **{KEY: True})                   # 브로슈어를 끈 때 켠 요청
        world = self.world([*TEXT_PAGES, "laser_ko:p0200:001"])
        off, _, off_trace = self.grounded(world, False, merge="tail", tail_mode="append")
        on, _, trace = self.grounded(world, True, merge="tail", tail_mode="append")
        self.assertNotIn(200, [c["page_pdf"] for c in off])
        self.assertEqual(ids(on[:-2]), ids(expected))                     # 설명서 쪽은 브로슈어를 끈 때와 같다
        self.assertEqual(texts(on[:-2]), texts(expected))
        self.assertEqual(ids(on[-2:]), ids(BROCHURE))
        self.assertEqual(on[-2:], off[-2:])                               # 브로슈어 근거는 그대로
        self.assertEqual(trace["brochure_tail_selection"], off_trace["brochure_tail_selection"])
        self.assertEqual(trace["message_row_match"]["selected"], ["laser_ko:p0200:001"])
        self.assertNotIn("message_row_match", off_trace)

    def test_tail_replace_never_takes_the_row_page_or_the_same_place_twice(self):
        world = self.world([*TEXT_PAGES, "laser_ko:p0200:001"])
        with pipeline(world):
            fill: list[int] = []
            base = op._budget_context_indices(Q, world.contexts[:self.manual], [MODEL], fill)
        self.assertGreaterEqual(len(fill), 3)
        place = world.at(200)
        off, _, off_trace = self.grounded(world, False, merge="tail", tail_mode="replace")
        on, _, trace = self.grounded(world, True, merge="tail", tail_mode="replace")
        self.assertEqual(off_trace["brochure_tail_selection"]["replaced"], [i + 1 for i in fill[-2:]])
        # 켜면 가장 나중 자리는 표 쪽이 쓰고, 브로슈어 2개는 그 앞의 낱말 채움 두 자리를 쓴다
        self.assertEqual(trace["message_row_match"]["replaced"], [world.contexts[fill[-1]]["chunk_id"]])
        self.assertEqual(trace["brochure_tail_selection"]["replaced"], [i + 1 for i in fill[-3:-1]])
        kept = [i for i in base if i not in fill[-3:]]
        self.assertEqual(ids(on), ids([world.contexts[i] for i in [*kept, place]]) + ids(BROCHURE))
        self.assertTrue({ROW, CONT} <= set(block(on, 200)["context_chunk_ids"]))
        self.assertEqual(len(on), len(off))

    def test_tail_replace_keeps_a_row_page_that_word_fill_picked(self):
        world = self.world([*TEXT_PAGES, "laser_ko:p0200:001"])
        place = world.at(200)
        fixed = fixed_selection([0, 1, 2, 6, 7, place], [6, 7, place])   # 낱말 채움이 표 쪽을 가장 나중에 골랐다
        with patch.object(op, "_budget_context_indices", fixed):
            off, _, off_trace = self.grounded(world, False, merge="tail", tail_mode="replace")
            on, _, trace = self.grounded(world, True, merge="tail", tail_mode="replace")
        self.assertNotIn(200, [c["page_pdf"] for c in off])               # 끄면 브로슈어가 그 자리를 쓴다
        self.assertEqual(off_trace["brochure_tail_selection"]["replaced"], [8, place + 1])
        self.assertTrue({ROW, CONT} <= set(block(on, 200)["context_chunk_ids"]))
        self.assertEqual(trace["brochure_tail_selection"]["replaced"], [7, 8])   # 다른 낱말 채움 두 자리
        self.assertEqual(len(on), len(off))
        self.assertEqual((trace["message_row_match"]["selected"], trace["message_row_match"]["replaced"]), ([], []))

    def test_tail_replace_that_takes_the_next_page_out_keeps_the_continued_row(self):
        # 201쪽(중심 = 둘째 행)이 낱말 채움으로 고른 근거이고 표 쪽(200쪽)은 고르지 않았다. 낱말 채움 순서는 201쪽 → 6 → 7.
        world = self.world([*TEXT_PAGES, "laser_ko:p0201:002", "laser_ko:p0200:001"])
        next_page = world.at(201)
        fixed = fixed_selection([0, 1, 2, 6, 7, next_page], [next_page, 6, 7])
        with patch.object(op, "_budget_context_indices", fixed):
            append, _, append_trace = self.grounded(world, True, merge="tail", tail_mode="append")
            replace, _, trace = self.grounded(world, True, merge="tail", tail_mode="replace")
        # append: 표 쪽이 7번 자리를 받고 201쪽은 남는다. 이어지는 행은 201쪽 묶음에 둔다.
        self.assertEqual([c["page_pdf"] for c in append[:-2]], [100, 101, 102, 106, 201, 200])
        self.assertIn(CONT, block(append, 201)["context_chunk_ids"])
        self.assertNotIn(CONT, block(append, 200)["context_chunk_ids"])
        self.assertEqual(append_trace["message_row_match"]["continued"], [CONT])
        # replace: 브로슈어 2개가 남은 낱말 채움 두 자리(201쪽·6번)를 쓴다. 201쪽 묶음이 빠지므로 이어지는 행은 표 쪽
        # 묶음에 둔다(빠질 묶음에 넣으면 기록에는 남고 요청에서는 사라진다).
        self.assertEqual(trace["brochure_tail_selection"]["replaced"], [next_page + 1, 7])
        self.assertEqual([c["page_pdf"] for c in replace[:-2]], [100, 101, 102, 200])
        self.assertEqual(ids(replace[-2:]), ids(BROCHURE))
        sent = block(replace, 200)
        self.assertTrue({ROW, CONT} <= set(sent["context_chunk_ids"]))
        self.assertIn(f"{MARK} 조치: 가짜 조치 5 뒷부분", sent["text"])
        self.assertEqual(trace["message_row_match"], {
            "rows": [ROW], "pages": [["laser_ko", 200]], "selected": ["laser_ko:p0200:001"],
            "replaced": [world.contexts[7]["chunk_id"]], "continued": [CONT]})

    def test_unified_selection_gives_the_row_page_a_place_among_manual_contexts(self):
        world = self.world([*TEXT_PAGES, "laser_ko:p0200:001"], tail=False)
        off, _, off_trace = self.grounded(world, False, merge="unified")
        on, _, trace = self.grounded(world, True, merge="unified")
        self.assertNotIn(200, [c["page_pdf"] for c in off])
        self.assertTrue({ROW, CONT} <= set(block(on, 200)["context_chunk_ids"]))
        self.assertEqual(len(on), len(off))
        self.assertEqual([c for c in on if c["document_id"] == "laser_bro_ko"],
                         [c for c in off if c["document_id"] == "laser_bro_ko"])   # 브로슈어 근거는 그대로
        self.assertEqual(len(set(ids(off)) - set(ids(on))), 1)             # 설명서 근거 하나만 바뀐다
        self.assertEqual(trace["message_row_match"]["selected"], ["laser_ko:p0200:001"])
        self.assertNotIn("brochure_tail_selection", trace)
        self.assertNotIn("message_row_match", off_trace)


if __name__ == "__main__":
    unittest.main()
