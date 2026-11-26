"""처음 보는 추론형 질문의 오답 원인 7가지를 고치는 스위치(2026-11-26) 테스트.

retrieval.context_follow_refs · context_model_sections · context_parallel_rows · context_feature_note_scope ·
context_group_tail_chars · context_match_tiebreak · context_prereq_step. 기본값은 지금과 같은 결과이고, 켜면 각 규칙이
제 모양에서만 일한다(가까운 다른 모양에서는 일하지 않는다). 청크는 시험용 가짜 조각이다(설명서 문장 없음).
실제 API를 쓰지 않는다.
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import (DEFAULT_RENDER, PageIndex, RenderOptions, build_page_contexts,  # noqa: E402
                                  group_tail_chunks, matching_page_chunks, parallel_table_rows,
                                  prerequisite_sentence, render_members)
from brag.openai_models import build_official_prompt  # noqa: E402
from brag.support_scope import apply_feature_note_scope  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


LASER = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]
SWITCHES_OFF = {"context_follow_refs": False, "context_model_sections": False, "context_parallel_rows": False,
                "context_feature_note_scope": False, "context_group_tail_chars": 0,
                "context_match_tiebreak": "position", "context_prereq_step": False}


def chunk(page, n, body, *, kind="text", section=("장", "절"), subsection="", models=LASER, source="document_default",
          cells=None, doc="laser_ko", title=None):
    c = {"chunk_id": f"{doc}:p{page:04d}:{n:03d}", "document_id": doc, "page_pdf": page,
         "section_path": list(section), "section_title": title or section[-1], "subsection": subsection,
         "chunk_type": kind, "applicable_models": list(models), "models_source": source,
         "text": f"{section[-1]}\n{body}"}
    if cells is not None:
        c["cells"] = {f"col{i}": value for i, value in enumerate(cells, 1)}
    return c


def row(page, n, cells, **kw):
    return chunk(page, n, " | ".join(v for v in cells if v), kind="table_row", cells=cells, **kw)


def context(c, **extra):
    """_budget_context_indices 가 보는 근거 묶음(중심 청크 범위를 함께 둔다)."""
    return {**c, "anchor_applicable_models": list(c["applicable_models"]), "anchor_models_source": c["models_source"],
            **extra}


def retrieval(**switches):
    return {**op.CONFIG["retrieval"], **SWITCHES_OFF, **switches}


class DefaultsAreOff(unittest.TestCase):
    def test_missing_keys_mean_off_and_render_options(self):
        missing = {k: v for k, v in op.CONFIG["retrieval"].items() if k not in SWITCHES_OFF}
        op._validate_retrieval_config(missing)
        with patch.dict(op.CONFIG, {"retrieval": missing}):
            self.assertFalse(op._render_options(True).prereq_step)
        self.assertFalse(RenderOptions().prereq_step)
        with patch.dict(op.CONFIG, {"retrieval": retrieval()}):
            self.assertEqual(op._render_options(True), op._render_options(False))
        with patch.dict(op.CONFIG, {"retrieval": retrieval(context_table_cells="text", context_row_continuation=False,
                                                           context_footnote_marks=False, context_footnote_chars=0,
                                                           context_tag_runs="off", context_scope_source_names=True)}):
            self.assertEqual(op._render_options(True), DEFAULT_RENDER)

    def test_invalid_values_fail_fast(self):
        for key, bad in (("context_follow_refs", "true"), ("context_model_sections", 1),
                         ("context_parallel_rows", None), ("context_feature_note_scope", "yes"),
                         ("context_prereq_step", 0), ("context_group_tail_chars", -1),
                         ("context_group_tail_chars", True), ("context_group_tail_chars", "600"),
                         ("context_match_tiebreak", "density"), ("context_match_tiebreak", False)):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                op._validate_retrieval_config({**op.CONFIG["retrieval"], key: bad})
        op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_follow_refs": True,
                                       "context_model_sections": True, "context_parallel_rows": True,
                                       "context_feature_note_scope": True, "context_group_tail_chars": 600,
                                       "context_match_tiebreak": "subsection", "context_prereq_step": True})


# ---------------------------------------------------------------- F1n·F5t: 근거 고르기(budget)의 한 자리
TOP = ("기능", "기능 쓰기")


def budget_contexts():
    """0~2: 상위 근거, 3~8: 후보. 모든 근거가 질문 모델(MFC-L2805DW)을 담아 모델별 자리(scoped)는 생기지 않는다."""
    top = [context(chunk(100, 1, "가나다라 마바사 설정을 참조하십시오. 다른 문장.", section=TOP)),
           context(chunk(101, 1, "보통 글", section=(*TOP, "세부 절차"), source="model_group")),
           context(chunk(102, 1, "보통 글", section=TOP))]
    pool = [context(chunk(200 + i, 1, "보통 글", section=("다른 장", f"다른 절 {i}"))) for i in range(6)]
    return top + pool


class FollowReferences(unittest.TestCase):
    def pick(self, contexts, selected=(0, 1, 2), models=("MFC-L2805DW",)):
        pool = set(range(len(contexts))) - set(selected)
        return op._referenced_context(contexts, list(selected), pool, list(models))

    def test_reference_sentence_names_a_two_level_section(self):
        contexts = budget_contexts()
        contexts[6] = context(chunk(300, 1, "보통 글", section=("설정", "가나다라 마바사 설정")))
        contexts[7] = context(chunk(301, 1, "보통 글", section=("설정", "가나다라 마바사 설정")))
        self.assertEqual(self.pick(contexts), 6)   # 검색 순위 순으로 하나

    def test_reference_near_misses(self):
        for name, target in (
                ("짧은 제목", chunk(300, 1, "글", section=("설정", "마바"))),              # 공백 뺀 4글자 미만
                ("한 단계 경로", chunk(300, 1, "글", section=("가나다라 마바사 설정",))),   # '문제 해결' 같은 장 이름
                ("참조 문장 밖", chunk(300, 1, "글", section=("설정", "다른 문장")))):      # '참조'가 없는 문장의 말
            with self.subTest(name):
                contexts = budget_contexts()
                contexts[6] = context(target)
                self.assertIsNone(self.pick(contexts))

    def ancestor_contexts(self, child_source="model_group", child_models=LASER):
        contexts = budget_contexts()
        contexts[1] = context(chunk(101, 1, "보통 글", section=(*TOP, "세부 절차"), source=child_source,
                                    models=child_models))
        contexts[5] = context(chunk(103, 1, "보통 글", section=TOP, title="기능 쓰기", models=LASER[3:],
                                    source="section_related_models"))
        return contexts

    def test_ancestor_section_whose_related_models_leave_out_the_model(self):
        self.assertEqual(self.pick(self.ancestor_contexts(), models=["DCP-L2640DW"]), 5)

    def test_ancestor_near_misses(self):
        cases = (
            ("모델이 범위 안", self.ancestor_contexts(), ["MFC-L2805DW"]),
            ("다른 문서의 질문 모델", self.ancestor_contexts(), ["DCP-T530DW"]),
            ("하위 근거가 이미 그 모델을 뺌",
             self.ancestor_contexts("section_related_models", ["MFC-L2805DW"]), ["DCP-L2640DW"]))
        for name, contexts, models in cases:
            with self.subTest(name):
                self.assertIsNone(self.pick(contexts, models=models))
        sibling = self.ancestor_contexts()
        sibling[5] = context(chunk(103, 1, "보통 글", section=("기능", "다른 절"), models=LASER[3:],
                                   source="section_related_models"))
        self.assertIsNone(self.pick(sibling, models=["DCP-L2640DW"]))   # 상위 절이 아니다

    def test_budget_takes_one_fill_slot_and_keeps_the_limit(self):
        contexts = budget_contexts()
        contexts[6] = context(chunk(300, 1, "보통 글", section=("설정", "가나다라 마바사 설정")))
        question = "MFC-L2805DW 기능 차이는?"
        with patch.dict(op.CONFIG, {"retrieval": retrieval()}):
            off = op._budget_context_indices(question, contexts, ["MFC-L2805DW"])
        with patch.dict(op.CONFIG, {"retrieval": retrieval(context_follow_refs=True)}):
            on = op._budget_context_indices(question, contexts, ["MFC-L2805DW"])
        self.assertEqual(off, [0, 1, 2, 3, 4])
        self.assertEqual(on, [0, 1, 2, 3, 6])


class ModelSections(unittest.TestCase):
    QUESTION = "DCP-T830DW 보조 용지함에 봉투를 넣는 방법은?"
    MODEL = "DCP-T830DW"
    INKJET = ["DCP-T530DW", "DCP-T730DW", "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"]

    def contexts(self, chapter=("용지", "용지 넣기"), **target):
        top = [context(chunk(30 + i, 1, "보통 글", section=(*chapter, f"절 {i}"), doc="inkjet_ko", models=self.INKJET))
               for i in range(3)]
        # 후보 3~5 는 제목·글이 질문과 더 많이 겹쳐(낱말 채움이 먼저 고른다) 꺼 두면 6번 절은 뽑히지 않는다.
        pool = [context(chunk(60 + i, 1, "보통 글", section=("다른", f"보조 용지함 봉투 넣는 방법 {i}"), doc="inkjet_ko",
                              models=self.INKJET)) for i in range(3)]
        pool += [context(chunk(63 + i, 1, "보통 글", section=("다른", f"절 {i}"), doc="inkjet_ko", models=self.INKJET))
                 for i in range(2)]
        spec = dict(section=(*chapter, "보조 용지함에 용지 넣기"), doc="inkjet_ko", models=self.INKJET[2:],
                    source="section_related_models")
        spec.update(target)
        body = spec.pop("body", "1. 하나\n2. 둘")
        pool[3] = context(chunk(47, 1, body, **spec))
        return top + pool

    def run_budget(self, contexts, question=None, **switches):
        with patch.dict(op.CONFIG, {"retrieval": retrieval(**switches)}):
            return op._budget_context_indices(question or self.QUESTION, contexts, [self.MODEL])

    def test_adds_the_model_only_procedure_section_of_the_same_chapter(self):
        contexts = self.contexts()
        self.assertNotIn(6, self.run_budget(contexts))
        on = self.run_budget(contexts, context_model_sections=True)
        self.assertIn(6, on)
        self.assertEqual(len(on), 6)   # 절차 질문 한도 6 그대로

    def test_near_misses(self):
        cases = {
            "제목에 질문 낱말 없음": dict(section=("용지", "용지 넣기", "다른 이름의 절")),
            "문서 모델 전부": dict(models=self.INKJET),
            "번호 단계 하나": dict(body="1. 하나"),
            "다른 장": dict(section=("다른 장", "용지 넣기", "보조 용지함에 용지 넣기")),
            "설정 메뉴 표 장": dict(chapter=("설정 테이블", "용지 넣기")),   # 상위 근거도 같은 장
            "설정 메뉴 표 아래": dict(section=("용지", "용지 넣기", "설정 테이블", "보조 용지함에 용지 넣기")),
            "질문 모델 없음": dict(models=["MFC-T930DW"]),
        }
        for name, target in cases.items():
            with self.subTest(name):
                contexts = self.contexts(**target)
                self.assertEqual(self.run_budget(contexts, context_model_sections=True), self.run_budget(contexts))

    def test_spec_questions_and_already_scoped_contexts_are_skipped(self):
        contexts = self.contexts()
        spec = "DCP-T830DW 보조 용지함 무게는?"
        self.assertEqual(self.run_budget(contexts, spec, context_model_sections=True), self.run_budget(contexts, spec))
        for source in ("section_related_models", "model_group"):   # 그 모델의 관련 모델 절·모델 묶음 절차가 이미 있다
            with self.subTest(source):
                scoped = self.contexts()
                scoped[1] = context({**scoped[1], "models_source": source, "applicable_models": [self.MODEL]})
                self.assertEqual(self.run_budget(scoped, context_model_sections=True), self.run_budget(scoped))

    def test_both_extras_share_the_slots_without_exceeding_the_limit(self):
        contexts = self.contexts()
        contexts[0] = context({**contexts[0], "text": "가나다라 마바사 설정을 참조하십시오."})
        contexts[5] = context(chunk(90, 1, "보통 글", section=("설정", "가나다라 마바사 설정"), doc="inkjet_ko",
                                    models=self.INKJET))
        both = self.run_budget(contexts, context_model_sections=True, context_follow_refs=True)
        self.assertTrue({5, 6} <= set(both))
        self.assertEqual(len(both), 6)
        spec_limit = self.run_budget(contexts, "DCP-T830DW 가나다라 무게는?", context_model_sections=True,
                                     context_follow_refs=True)
        self.assertEqual(len(spec_limit), 4)   # 사양 질문 한도 4: 참조 절만, 모델 전용 절은 쓰지 않는다
        self.assertIn(5, spec_limit)


# ---------------------------------------------------------------- F2n: 조건별로 나뉜 표의 같은 이름 행
SECTION = ("부록", "글자 표")


def table_page():
    return [
        row(29, 1, ["가", "1", "2", "3"], section=SECTION, subsection="기본 표"),
        row(29, 2, ["나", "4", "5", "6"], section=SECTION, subsection="기본 표"),
        row(29, 3, ["가", "7", "8", "9"], section=SECTION, subsection="(조건 경우)"),        # 앵커
        row(29, 4, ["가", "", "", "1"], section=SECTION, subsection="빈 칸 표"),             # 채운 칸 둘
        row(29, 5, ["가", "1", "2", "3"], section=SECTION, subsection="다른 모델 표", models=LASER[:2]),
        row(29, 6, ["가", "3", "2", "1"], section=SECTION, subsection="(조건 경우)"),        # 같은 소제목
        row(29, 7, ["가", "1", "1", "1"], section=("부록", "다른 절"), subsection="기본 표"),
        row(29, 8, ["가", "5"], section=SECTION, subsection="두 칸 표"),
    ]


class ParallelRows(unittest.TestCase):
    def test_same_name_row_of_the_other_subsection_only(self):
        page = table_page()
        self.assertEqual(parallel_table_rows(page, page[2]), ["laser_ko:p0029:001"])
        self.assertEqual(parallel_table_rows(page, page[0]), ["laser_ko:p0029:003", "laser_ko:p0029:006"])
        self.assertEqual(parallel_table_rows(page, page[0], limit=1), ["laser_ko:p0029:003"])

    def test_anchor_near_misses(self):
        page = table_page()
        menu = ("설정 및 기능 표", "글자 표")
        settings = [row(29, 9, ["가", "7", "8", "9"], section=menu, subsection="(조건 경우)"),
                    row(29, 12, ["가", "1", "2", "3"], section=menu, subsection="기본 표")]
        for name, anchor in (("채운 칸 둘", page[3]), ("두 칸", page[7]), ("설정 메뉴 표", settings[0]),
                             ("글 조각", chunk(29, 10, "가 | 7 | 8 | 9", section=SECTION))):
            with self.subTest(name):
                self.assertEqual(parallel_table_rows([*page, *settings], anchor), [])

    def test_pinned_rows_go_into_the_page_context(self):
        page = [*table_page(), chunk(29, 11, "긴 설명 " * 80, section=SECTION, subsection="(조건 경우)")]
        by_id = {c["chunk_id"]: c for c in page}
        index = PageIndex(page)
        item = {"chunk_id": "laser_ko:p0029:003", "page_hits": ["laser_ko:p0029:003", "laser_ko:p0029:011"]}
        plain = build_page_contexts([item], by_id, index, page_chars=1, keep_hit_groups=False)[0]
        pinned = build_page_contexts([{**item, "page_hits": ["laser_ko:p0029:003", "laser_ko:p0029:001",
                                                             "laser_ko:p0029:011"], "required_context_hits": 4}],
                                     by_id, index, page_chars=1)[0]
        self.assertNotIn("laser_ko:p0029:001", plain["context_chunk_ids"])
        self.assertEqual(pinned["context_chunk_ids"], ["laser_ko:p0029:001", "laser_ko:p0029:003", "laser_ko:p0029:011"])


# ---------------------------------------------------------------- F3-B: '주N) <X> 모델(에)만 해당' 각주 행
def feature_chunks():
    spec = dict(section=("부록", "사양"), subsection="크기 사양", source="unresolved")
    return [
        chunk(20, 1, "글", section=("기능", "기능X 쓰기"), models=LASER[2:], source="section_related_models"),
        chunk(530, 1, "글", section=("문제", "기능X 걸림"), models=LASER[3:], source="section_related_models"),
        chunk(21, 1, "글", section=("기능", "기능X 쓰기"), doc="inkjet_ko", models=["DCP-T730DW"],
              source="section_related_models"),
        row(90, 1, ["크기", "폭 1", "1~2 mm"], **spec),
        row(90, 2, ["크기", "길이", "3 mm"], **spec),                    # 행 이름에 각주 번호 없음
        row(90, 3, ["크기", "높이", "4 mm 1"], **spec),                  # 값 칸의 숫자만
        row(90, 4, ["크기", "무게 2", "5 g"], **spec),                    # 기능Y 절이 없다
        row(90, 5, ["크기", "폭 1", "6 mm"], **{**spec, "source": "table_cell_models"}, models=LASER[:3]),
        row(90, 6, ["크기", "깊이 2", "7 mm"], **spec),                  # 번호가 다른 각주
    ]


class FeatureNoteScope(unittest.TestCase):
    def setUp(self):
        self.chunks = feature_chunks()
        for c, note in zip(self.chunks[3:], ("주1) 기능X 모델에만 해당", "주1) 기능X 모델에만 해당",
                                             "주1) 기능X 모델에만 해당", "주2) 기능Y 모델만 해당",
                                             "주1) 기능X 모델만 해당", "주1) 기능X 모델에만 해당")):
            c["text"] += "\n" + note

    def test_marked_row_takes_the_union_of_the_feature_sections_of_the_same_document(self):
        before = [dict(c) for c in self.chunks]
        out = {c["chunk_id"]: c for c in apply_feature_note_scope(self.chunks)}
        patched = out["laser_ko:p0090:001"]
        self.assertEqual(patched["applicable_models"], LASER[2:])
        self.assertEqual((patched["models_source"], patched["scope_patch"], patched["models_source_page_pdf"]),
                         ("subsection_scope", "feature_note", 20))
        self.assertEqual(self.chunks, before)   # 입력 조각은 그대로

    def test_near_misses_stay_unchanged(self):
        out = {c["chunk_id"]: c for c in apply_feature_note_scope(self.chunks)}
        for c in self.chunks:
            if c["chunk_id"] != "laser_ko:p0090:001":
                self.assertIs(out[c["chunk_id"]], c, c["chunk_id"])

    def test_several_marks_narrow_in_turn_and_an_empty_result_leaves_the_row(self):
        spec = dict(section=("부록", "사양"), subsection="크기 사양", source="unresolved")
        sections = [chunk(20, 1, "글", section=("기능", "기능X 쓰기"), models=LASER[2:], source="section_related_models"),
                    chunk(40, 1, "글", section=("기능", "기능Z 쓰기"), models=LASER[1:4], source="section_related_models"),
                    chunk(41, 1, "글", section=("기능", "기능W 쓰기"), models=LASER[:2], source="section_related_models")]
        both = row(90, 1, ["크기", "폭 1 2", "1 mm"], **spec)
        both["text"] += "\n주1) 기능X 모델에만 해당\n주2) 기능Z 모델만 해당"
        empty = row(90, 2, ["크기", "폭 1 2", "2 mm"], **spec)
        empty["text"] += "\n주1) 기능X 모델에만 해당\n주2) 기능W 모델만 해당"
        out = {c["chunk_id"]: c for c in apply_feature_note_scope([*sections, both, empty])}
        self.assertEqual(out[both["chunk_id"]]["applicable_models"], LASER[2:4])   # 기능X 절 ∩ 기능Z 절
        self.assertEqual(out[both["chunk_id"]]["models_source_page_pdf"], 20)
        self.assertIs(out[empty["chunk_id"]], empty)   # 기능X 절 ∩ 기능W 절이 비면 그대로

    def test_scope_footer_names_every_label_cell_of_a_patched_row(self):
        patched = apply_feature_note_scope(self.chunks)[3]
        self.assertEqual(patched.get("scope_patch"), "feature_note")
        footer = "검색된 원문 행·소절의 모델 목록에 없음: HL-L2464DW (행·절: {})"
        prompt = build_official_prompt("HL-L2464DW 폭은?", [context(patched)], ["HL-L2464DW"], compact=True)
        self.assertIn(footer.format("크기 | 폭"), prompt)   # 첫 칸 '크기'는 여러 행의 묶음 이름이다
        plain = {**patched, "scope_patch": None}   # 다른 범위 행은 지금처럼 첫 칸
        self.assertIn(footer.format("크기") + "\n", build_official_prompt("HL-L2464DW 폭은?", [context(plain)],
                                                                         ["HL-L2464DW"], compact=True) + "\n")

    def test_main_chunks_apply_it_only_when_switched_on(self):
        for on in (False, True):
            with self.subTest(on=on), patch.dict(op.CONFIG, {"retrieval": retrieval(context_feature_note_scope=on)}), \
                    patch.object(op, "load_chunks", return_value=self.chunks):
                out = {c["chunk_id"]: c for c in op._main_chunks.__wrapped__()}
            self.assertEqual(out["laser_ko:p0090:001"].get("scope_patch"), "feature_note" if on else None)


# ---------------------------------------------------------------- F7: 점수가 같은 청크의 순서
def tie_page():
    return [
        row(40, 1, ["가나", "행"], subsection="표 가"),
        chunk(40, 2, "알파 베타"),                                     # 위치는 앞, 소제목·종류가 다르다
        row(40, 3, ["알파", "베타"], subsection="표 가"),               # 근거의 표 행과 같은 소제목·종류
        chunk(40, 4, "기타"), chunk(40, 5, "기타"), chunk(40, 6, "기타"),
    ]


class MatchTiebreak(unittest.TestCase):
    def test_equal_scores_prefer_the_context_subsection(self):
        page = tie_page()
        index = PageIndex(page)
        ctx = {"chunk_id": page[0]["chunk_id"], "document_id": "laser_ko", "page_pdf": 40,
               "context_chunk_ids": [page[0]["chunk_id"]]}
        pick = lambda **kw: [c["chunk_id"] for c in matching_page_chunks(ctx, index, ["알파", "베타"], 7, **kw)]  # noqa: E731
        self.assertEqual(pick(), ["laser_ko:p0040:002"])
        self.assertEqual(pick(tiebreak="position"), ["laser_ko:p0040:002"])
        self.assertEqual(pick(tiebreak="subsection"), ["laser_ko:p0040:003"])
        self.assertEqual(len(matching_page_chunks(ctx, index, ["알파", "베타"], 100, tiebreak="subsection")), 2)


# ---------------------------------------------------------------- F4t: 모델 묶음 절차의 뒷부분
GROUP = ["DCP-L2640DW", "MFC-L2805DW"]
PROC = ("관리", "청소")


def group_page(doc="laser_ko"):
    grouped = dict(section=PROC, models=GROUP, source="model_group", doc=doc)
    return [
        chunk(50, 1, "1. 하나\n2. 둘", **grouped),
        chunk(50, 2, "참고 단계", **grouped),
        chunk(50, 3, "긴 단계 " * 30, **grouped),
        chunk(50, 4, "다른 묶음", section=PROC, models=["MFC-L2885DW"], source="model_group", doc=doc),
        chunk(50, 5, "같은 묶음 뒤", **grouped),
    ]


class GroupTail(unittest.TestCase):
    def ctx(self, page, have=1):
        return {"chunk_id": page[0]["chunk_id"], "document_id": page[0]["document_id"], "page_pdf": 50,
                "context_chunk_ids": [c["chunk_id"] for c in page[:have]]}

    def tail(self, page, models=("DCP-L2640DW",), chars=600, have=1):
        return [c["chunk_id"] for c in group_tail_chunks(self.ctx(page, have), PageIndex(page), list(models), chars)]

    def test_following_chunks_of_the_same_group_until_another_group(self):
        page = group_page()
        self.assertEqual(self.tail(page), ["laser_ko:p0050:002", "laser_ko:p0050:003"])
        self.assertEqual(self.tail(page, chars=100), ["laser_ko:p0050:002"])   # 글자 수 한도에서 멈춘다
        self.assertEqual(self.tail(page, have=2), ["laser_ko:p0050:003"])     # 이미 든 조각은 건너뛴다

    def test_near_misses(self):
        page = group_page()
        self.assertEqual(self.tail(page, models=["HL-L2464DW"]), [])           # 질문 모델이 없는 묶음
        self.assertEqual(self.tail(page, chars=0), [])
        self.assertEqual(self.tail(group_page("laser_qsg_ko")), [])             # 빠른 설정 가이드
        for name, stop in (("표 행", row(50, 2, ["가", "나", "다"], section=PROC, models=GROUP, source="model_group")),
                           ("다른 절", chunk(50, 2, "글", section=("관리", "다른 절"), models=GROUP,
                                            source="model_group")),
                           ("묶음 아닌 글", chunk(50, 2, "글", section=PROC, models=GROUP))):
            with self.subTest(name):
                page = group_page()
                page[1] = stop
                self.assertEqual(self.tail(page), [])


# ---------------------------------------------------------------- F9n: 절차 앞에 먼저 할 일
INTRO = "가나 기능을 쓰기 전에 다라 값을 설정해야 합니다. 그 밖의 안내."


class PrerequisiteStep(unittest.TestCase):
    def test_sentence_shapes(self):
        self.assertEqual(prerequisite_sentence(chunk(60, 1, INTRO)), "가나 기능을 쓰기 전에 다라 값을 설정해야 합니다.")
        self.assertEqual(prerequisite_sentence(chunk(60, 1, "안내.\n먼저 다라를 확인하십시오.")), "먼저 다라를 확인하십시오.")
        for name, body in (("글머리", "• 쓰기 전에 다라 값을 설정해야 합니다."),
                           ("하려면", "가나를 사용하려면 먼저 다라를 확인하십시오."),
                           ("번호 단계가 있는 조각", INTRO + "\n1. 하나"),
                           ("먼저 할 일이 아님", "다라 값을 설정해야 합니다.")):
            with self.subTest(name):
                self.assertIsNone(prerequisite_sentence(chunk(60, 1, body)))
        self.assertIsNone(prerequisite_sentence(row(60, 1, ["쓰기 전에 설정해야 합니다.", "값"])))

    def render(self, members, on=True):
        return render_members(members, RenderOptions(prereq_step=on))[0]

    def test_written_once_before_step_one_of_the_next_member(self):
        intro, steps = chunk(60, 1, INTRO), chunk(60, 2, "1. 하나\n2. 둘")
        more = chunk(60, 3, "1. 셋\n2. 넷")
        out = self.render([intro, steps, more])
        self.assertIn("0. (절차 전) 가나 기능을 쓰기 전에 다라 값을 설정해야 합니다.\n1. 하나", out)
        self.assertEqual(out.count("0. (절차 전)"), 1)
        self.assertEqual(self.render([intro, steps, more], on=False), render_members([intro, steps, more])[0])
        other = chunk(61, 1, "다른 절 글", section=("장", "다른 절"))
        self.assertIn("0. (절차 전)", self.render([intro, other, steps]))   # 같은 절의 다음 조각만 본다

    def test_next_member_of_the_section_must_be_a_procedure(self):
        intro, steps = chunk(60, 1, INTRO), chunk(60, 3, "1. 하나\n2. 둘")
        for name, between in (("안내 조각", chunk(60, 2, "참고 글")), ("표 행", row(60, 2, ["가", "나"]))):
            with self.subTest(name):
                self.assertNotIn("0. (절차 전)", self.render([intro, between, steps]))
        self.assertNotIn("0. (절차 전)", self.render([steps, intro]))


# ---------------------------------------------------------------- 생성 경로(budget): 스위치가 실제로 쓰이는가
class PipelineUsesTheSwitches(unittest.TestCase):
    def grounded(self, question, chunks, hits, page_chars=1, **switches):
        by_id = {c["chunk_id"]: c for c in chunks}
        index = PageIndex(chunks)
        contexts = [build_page_contexts([{"chunk_id": h, "page_hits": [h]}], by_id, index, page_chars=page_chars)[0]
                    for h in hits]
        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        config = {**op.CONFIG["retrieval"], "context_prune_from_rank": 0, "context_match_chars": 0,
                  "context_tag_runs": "off", "context_scope_source_names": True, "context_table_cells": "text",
                  "context_row_continuation": False, "context_footnote_marks": False, "context_footnote_chars": 0,
                  **SWITCHES_OFF, **switches}
        with patch.dict(op.CONFIG, {"retrieval": config}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(chunks, by_id)), \
                patch.object(op, "_page_index", return_value=index):
            op._generate_grounded(question, contexts, ["DCP-L2640DW"], Trace(retrieval={}))
        return contexts, generator.generate.call_args.args[1]

    def test_group_tail_for_the_top_context_of_procedure_questions_only(self):
        page = group_page()
        second = [{**c, "chunk_id": c["chunk_id"].replace("p0050", "p0051"), "page_pdf": 51} for c in page]
        chunks = page + second
        hits = ["laser_ko:p0050:001", "laser_ko:p0051:001"]
        procedure = "DCP-L2640DW 청소는 어떻게 하나요?"
        plain, sent = self.grounded(procedure, chunks, hits)
        self.assertTrue(all(a is b for a, b in zip(plain, sent)))
        _, sent = self.grounded(procedure, chunks, hits, context_group_tail_chars=600)
        self.assertEqual(sent[0]["context_chunk_ids"], ["laser_ko:p0050:001", "laser_ko:p0050:002", "laser_ko:p0050:003"])
        self.assertIn("참고 단계", sent[0]["text"])
        self.assertEqual(sent[1]["context_chunk_ids"], ["laser_ko:p0051:001"])   # 첫 근거만
        _, sent = self.grounded("DCP-L2640DW 청소 부품의 값은?", chunks, hits, context_group_tail_chars=600)
        self.assertTrue(all(c["context_chunk_ids"] == p["context_chunk_ids"] for c, p in zip(sent, plain)))

    def test_prerequisite_step_for_procedure_questions_only(self):
        chunks = [chunk(60, 1, INTRO), chunk(60, 2, "1. 하나\n2. 둘")]
        hits = ["laser_ko:p0060:001"]
        contexts, sent = self.grounded("DCP-L2640DW 가나 기능은 어떻게 쓰나요?", chunks, hits, page_chars=2000,
                                       context_prereq_step=True)
        self.assertIn("0. (절차 전) 가나 기능을 쓰기 전에", sent[0]["text"])
        self.assertEqual(sent[0]["context_chunk_ids"], contexts[0]["context_chunk_ids"])
        _, sent = self.grounded("DCP-L2640DW 가나 기능의 값은?", chunks, hits, page_chars=2000, context_prereq_step=True)
        self.assertNotIn("0. (절차 전)", sent[0]["text"])

    def test_match_tiebreak_reaches_the_page_matcher(self):
        page = tie_page()
        for tiebreak, expected in (("position", "laser_ko:p0040:002"), ("subsection", "laser_ko:p0040:003")):
            with self.subTest(tiebreak=tiebreak):
                _, sent = self.grounded("DCP-L2640DW 알파 베타 값은?", page, [page[0]["chunk_id"]],
                                        context_match_chars=7, context_match_tiebreak=tiebreak)
                self.assertIn(expected, sent[0]["context_chunk_ids"])


if __name__ == "__main__":
    unittest.main()
