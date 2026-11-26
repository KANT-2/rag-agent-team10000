"""근거 수 늘리기(2026-11-26, retrieval.context_budget_extra · _min_words · _chars) 테스트.

기본값(0)은 지금과 같은 결과다. 켜면 묻는 내용어가 많은 긴 질문에서만, 근거 고르기가 한도 때문에 남긴 후보를 낱말 채움
점수로 이어서 골라 고른 근거 뒤에 붙이고(고른 근거는 그대로), 더한 근거는 글자 수 안에서 짧게 보낸다.
청크는 시험용 가짜 조각이다(설명서 문장 없음). 실제 API를 쓰지 않는다.
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import PageIndex, build_page_contexts, trim_page_context  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


ROOT = Path(__file__).resolve().parents[1]
LASER = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]
OFF = {"context_budget_extra": 0, "context_budget_extra_min_words": 12, "context_budget_extra_chars": 0}
# 묻는 내용어 12개 이상(모델명 뺌): 긴 질문. 짧은 질문은 4개.
LONG = ("MFC-L2805DW 에서 토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트 인쇄 순서 확인 방법 조건 차이 알려 주세요")
SHORT = "MFC-L2805DW 토너 교체 방법은?"


def chunk(page, n, body, *, section=("장", "절"), models=LASER, source="document_default", doc="laser_ko",
          kind="text", title=None):
    return {"chunk_id": f"{doc}:p{page:04d}:{n:03d}", "document_id": doc, "page_pdf": page,
            "section_path": list(section), "section_title": title or section[-1], "subsection": "",
            "chunk_type": kind, "applicable_models": list(models), "models_source": source,
            "text": f"{section[-1]}\n{body}"}


def context(c, **extra):
    """_budget_context_indices 가 보는 근거 묶음(중심 청크 범위를 함께 둔다)."""
    return {**c, "anchor_applicable_models": list(c["applicable_models"]), "anchor_models_source": c["models_source"],
            **extra}


def retrieval(**switches):
    # 거르기 범위(context_budget_extra_scope)는 V6 시험이 쓰던 any 로 고정한다. 켠 all 은 tests/test_extra_scope.py 가 따로 본다.
    return {**op.CONFIG["retrieval"], **OFF, "context_budget_extra_scope": "any", **switches}


def pool(n=12):
    """서로 다른 쪽의 근거 n개. 뒤쪽 몇 개는 질문 낱말을 더 많이 담아 낱말 채움 점수가 높다."""
    out = []
    for i in range(n):
        body = "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트"
        out.append(context(chunk(100 + i, 1, body, section=("장", f"절 {i}"))))
    return out


class OfficialConfig(unittest.TestCase):
    def test_official_config_uses_the_tested_on_values(self):
        """V6: 실제 API 로 잰 값(test/1126-coverage-on 7502b0f)과 같아야 한다. 바꾸면 다시 잰다."""
        config = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))["retrieval"]
        self.assertEqual(config["context_budget_extra"], 2)
        self.assertEqual(config["context_budget_extra_min_words"], 12)
        self.assertEqual(config["context_budget_extra_chars"], 150)
        op._validate_retrieval_config(config)


class DefaultsAreOff(unittest.TestCase):
    def test_missing_or_zero_means_no_extra_contexts(self):
        contexts = pool()
        missing = {k: v for k, v in op.CONFIG["retrieval"].items() if k not in OFF}
        for cfg in (missing, retrieval()):
            with self.subTest(keys=sorted(set(cfg) & set(OFF))), patch.dict(op.CONFIG, {"retrieval": cfg}):
                selected = op._budget_context_indices(LONG, contexts, ["MFC-L2805DW"])
                self.assertEqual(op._budget_extra_indices(LONG, contexts, selected), [])

    def test_invalid_values_fail_fast(self):
        for key in OFF:
            for bad in (True, -1, "2", 1.5, None):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    op._validate_retrieval_config(retrieval(**{key: bad}))


class ExtraSelection(unittest.TestCase):
    def run_budget(self, question, contexts, **switches):
        with patch.dict(op.CONFIG, {"retrieval": retrieval(**switches)}):
            base = op._budget_context_indices(question, contexts, ["MFC-L2805DW"])
            return base, op._budget_extra_indices(question, contexts, base)

    def test_long_question_appends_fill_order_candidates_and_keeps_the_selection(self):
        contexts = pool()
        base_off, extra_off = self.run_budget(LONG, contexts)
        base, extra = self.run_budget(LONG, contexts, context_budget_extra=2)
        self.assertEqual(base, base_off)        # 고른 근거는 그대로
        self.assertEqual(extra_off, [])
        self.assertEqual(len(extra), 2)         # 한도까지
        self.assertFalse(set(extra) & set(base))
        self.assertTrue(all(i >= 6 for i in extra))   # 질문 낱말을 더 담은 후보가 먼저

    def test_cap_and_pool_limits(self):
        contexts = pool()
        base, extra = self.run_budget(LONG, contexts, context_budget_extra=50)
        self.assertEqual(sorted(base + extra), list(range(len(contexts))))   # 남은 후보 전부까지만
        small = pool(4)                                                        # 한도 안이면 모두 보내므로 더할 것 없음
        base, extra = self.run_budget(LONG, small, context_budget_extra=3)
        self.assertEqual((base, extra), ([0, 1, 2, 3], []))

    def test_short_questions_get_no_extra(self):
        contexts = pool()
        self.assertEqual(self.run_budget(SHORT, contexts, context_budget_extra=3)[1], [])
        # 하한을 낮추면 짧은 질문도 더한다(하한이 실제로 쓰인다).
        self.assertTrue(self.run_budget(SHORT, contexts, context_budget_extra=3, context_budget_extra_min_words=1)[1])

    def test_unrelated_candidates_do_not_fill_unused_slots(self):
        contexts = pool(6) + [
            context(chunk(page, 1, "사과 배 포도", section=("과일", "품종")))
            for page in range(106, 110)
        ]
        base_off, _ = self.run_budget(LONG, contexts)
        base_on, extra = self.run_budget(LONG, contexts, context_budget_extra=2)
        self.assertEqual(base_on, base_off)
        self.assertEqual(extra, [])

    def test_title_or_body_overlap_can_fill_a_slot(self):
        contexts = [
            context(chunk(100, 1, "토너 드럼")),
            context(chunk(101, 1, "포도", title="토너")),
            context(chunk(102, 1, "드럼")),
            context(chunk(103, 1, "사과 배 포도", section=("과일", "품종"))),
        ]
        with patch.dict(op.CONFIG, {"retrieval": retrieval(context_budget_extra=3)}):
            extra = op._budget_extra_indices(LONG, contexts, [0], ["MFC-L2805DW"])
        self.assertEqual(extra, [1, 2])


class ExplicitScopeGuard(unittest.TestCase):
    """원문 명시 범위(EXPLICIT_MODEL_SOURCES)가 질문 모델을 하나도 담지 않는 후보(다른 모델 전용 절차·표)는 더하지 않고
    다음 후보로 한도까지 채운다(2026-11-26 검토 반영). 같은 모델이 든 범위·문서 기본값 범위는 그대로 더한다."""

    def extras(self, contexts, models=("MFC-L2805DW",)):
        with patch.dict(op.CONFIG, {"retrieval": retrieval(context_budget_extra=2)}):
            base = op._budget_context_indices(LONG, contexts, list(models))
            return base, op._budget_extra_indices(LONG, contexts, base, list(models))

    @staticmethod
    def scoped(context, source, models):
        return {**context, "anchor_models_source": source, "anchor_applicable_models": list(models)}

    def test_other_model_explicit_scope_is_skipped_and_the_cap_is_still_filled(self):
        contexts = pool()
        base, first = self.extras(contexts)
        self.assertEqual(len(first), 2)
        for source in ("section_related_models", "model_group", "table_cell_models", "subsection_scope"):
            with self.subTest(source=source):
                guarded = list(contexts)
                guarded[first[0]] = self.scoped(contexts[first[0]], source, ["HL-L2464DW", "DCP-L2605DW"])
                base2, extra = self.extras(guarded)
                self.assertEqual(base2, base)              # 고른 근거는 그대로
                self.assertNotIn(first[0], extra)
                self.assertIn(first[1], extra)
                self.assertEqual(len(extra), 2)            # 다음 후보로 한도까지 채운다
                self.assertFalse(set(extra) & set(base))

    def test_same_model_explicit_or_document_default_scope_is_taken(self):
        contexts = pool()
        _, first = self.extras(contexts)
        contexts[first[0]] = self.scoped(contexts[first[0]], "model_group", ["MFC-L2805DW", "MFC-L2885DW"])
        contexts[first[1]] = self.scoped(contexts[first[1]], "document_default", ["HL-L2464DW"])
        self.assertEqual(self.extras(contexts)[1], first)

    def test_any_asked_model_in_scope_keeps_the_candidate_and_no_model_skips_nothing(self):
        contexts = pool()
        both = ("MFC-L2805DW", "HL-L2464DW")
        _, first = self.extras(contexts, both)
        _, none_first = self.extras(contexts, ())
        for i in set(first) | set(none_first):
            contexts[i] = self.scoped(contexts[i], "section_related_models", ["HL-L2464DW"])
        self.assertEqual(self.extras(contexts, both)[1], first)     # 질문 모델 하나가 범위에 있다
        self.assertEqual(self.extras(contexts, ())[1], none_first)  # 질문 모델이 없으면 거르지 않는다

    def test_scope_falls_back_to_the_context_models(self):
        plain = chunk(70, 1, "토너", models=["HL-L2464DW"], source="table_cell_models")   # anchor_* 키 없음
        self.assertTrue(op._excludes_asked_models(plain, {"MFC-L2805DW"}))
        self.assertFalse(op._excludes_asked_models(plain, {"HL-L2464DW", "MFC-L2805DW"}))
        self.assertFalse(op._excludes_asked_models(plain, set()))
        self.assertFalse(op._excludes_asked_models({**plain, "models_source": "unresolved"}, {"MFC-L2805DW"}))


class TrimPageContext(unittest.TestCase):
    def setUp(self):
        self.page = [chunk(50, 1, "토너 표시 안내"), chunk(50, 2, "이 기능은 MFC 모델에서 사용할 수 있습니다."),
                     chunk(50, 3, "상관없는 긴 글 " * 30), chunk(50, 4, "드럼 경고 표시"),
                     chunk(51, 1, "다음 쪽 이어짐 토너")]
        self.by_id = {c["chunk_id"]: c for c in self.page}
        index = PageIndex(self.page)
        self.ctx = build_page_contexts([{"chunk_id": "laser_ko:p0050:001"}], self.by_id, index, page_chars=5000,
                                       continuation_chars=400)[0]

    def test_keeps_anchor_scope_note_and_matching_chunks_within_the_limit(self):
        self.assertIn("laser_ko:p0051:001", self.ctx["context_chunk_ids"])   # 다음 쪽 이어짐이 있던 근거
        out = trim_page_context(self.ctx, self.by_id, ["드럼", "토너"], 200)
        self.assertEqual(out["context_chunk_ids"], ["laser_ko:p0050:001", "laser_ko:p0050:002", "laser_ko:p0050:004"])
        self.assertNotIn("상관없는", out["text"])
        self.assertNotIn("다음 쪽 이어짐", out["text"])
        self.assertEqual(out["citation_chunk_ids"][0], "laser_ko:p0050:001")
        tight = trim_page_context(self.ctx, self.by_id, ["드럼", "토너"], 1)   # 중심 청크는 늘 남긴다
        self.assertEqual(tight["context_chunk_ids"], ["laser_ko:p0050:001"])

    def test_zero_limit_and_guide_pages_are_unchanged(self):
        self.assertIs(trim_page_context(self.ctx, self.by_id, ["토너"], 0), self.ctx)
        guide = {**self.ctx, "document_id": "laser_qsg_ko"}
        self.assertIs(trim_page_context(guide, self.by_id, ["토너"], 200), guide)


class PipelineAppendsExtras(unittest.TestCase):
    def grounded(self, other_model=(), **switches):
        """other_model: 다른 모델(HL-L2464DW) 전용으로 원문에 명시된 범위로 바꿀 청크 번호(0~11)."""
        chunks = [chunk(100 + i, 1, "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트 " + "덧말 " * 40,
                        section=("장", f"절 {i}"),
                        **({"models": ["HL-L2464DW"], "source": "section_related_models"} if i in other_model else {}))
                  for i in range(12)]
        by_id = {c["chunk_id"]: c for c in chunks}
        index = PageIndex(chunks)
        contexts = build_page_contexts([{"chunk_id": c["chunk_id"]} for c in chunks], by_id, index, page_chars=350)
        generator = Mock()
        used = [1, 7] if switches.get("context_budget_extra") else [1]   # 끄면 6개만 보내므로 7번은 없다
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": used, "issues": []}
        with patch.dict(op.CONFIG, {"retrieval": retrieval(**switches)}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(chunks, by_id)), \
                patch.object(op, "_page_index", return_value=index):
            trace = Trace(retrieval={})
            result = op._generate_grounded(LONG, contexts, ["MFC-L2805DW"], trace)
        return contexts, generator.generate.call_args.args[1], result, trace

    def test_extras_follow_the_unchanged_selection_and_map_back(self):
        contexts, off, off_result, _ = self.grounded()
        _, on, on_result, trace = self.grounded(context_budget_extra=2)
        self.assertEqual([c["chunk_id"] for c in on[:len(off)]], [c["chunk_id"] for c in off])
        self.assertEqual([c["text"] for c in on[:len(off)]], [c["text"] for c in off])
        self.assertEqual(len(on), len(off) + 2)
        numbers = [c["context_number"] for c in trace.retrieval["generation_context_chunk_ids"][0]]
        self.assertEqual(numbers[:len(off)], sorted(numbers[:len(off)]))
        self.assertEqual(on_result["used_evidence"][1], numbers[6])   # 7번째로 보낸 근거(더한 것)의 원래 번호

    def test_extras_skip_other_model_explicit_scope(self):
        _, on, _, _ = self.grounded(context_budget_extra=2)
        first = on[-2]["chunk_id"]                                  # 거르기 전 첫 번째로 더한 근거
        number = int(first.split(":p")[1].split(":")[0]) - 100
        _, guarded, _, _ = self.grounded(other_model=(number,), context_budget_extra=2)
        self.assertEqual([c["chunk_id"] for c in guarded[:-2]], [c["chunk_id"] for c in on[:-2]])
        self.assertEqual(len(guarded), len(on))                    # 다음 후보로 2개를 채운다
        self.assertNotIn(first, [c["chunk_id"] for c in guarded])

    def test_extra_chars_trims_only_the_added_contexts(self):
        _, full, _, _ = self.grounded(context_budget_extra=2)
        _, thin, _, _ = self.grounded(context_budget_extra=2, context_budget_extra_chars=1)
        n = len(full) - 2
        self.assertEqual([c["text"] for c in thin[:n]], [c["text"] for c in full[:n]])
        self.assertEqual([c["chunk_id"] for c in thin[n:]], [c["chunk_id"] for c in full[n:]])
        self.assertTrue(all(len(t["text"]) <= len(f["text"]) for t, f in zip(thin[n:], full[n:])))


if __name__ == "__main__":
    unittest.main()
