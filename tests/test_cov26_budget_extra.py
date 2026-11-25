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
    return {**op.CONFIG["retrieval"], **OFF, **switches}


def pool(n=12):
    """서로 다른 쪽의 근거 n개. 뒤쪽 몇 개는 질문 낱말을 더 많이 담아 낱말 채움 점수가 높다."""
    out = []
    for i in range(n):
        body = "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트"
        out.append(context(chunk(100 + i, 1, body, section=("장", f"절 {i}"))))
    return out


class DefaultsAreOff(unittest.TestCase):
    def test_official_config_keeps_the_switch_off(self):
        config = yaml.safe_load((ROOT / "configs" / "official.yaml").read_text(encoding="utf-8"))["retrieval"]
        self.assertEqual(config["context_budget_extra"], 0)
        self.assertEqual(config["context_budget_extra_chars"], 0)
        op._validate_retrieval_config(config)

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
    def grounded(self, **switches):
        chunks = [chunk(100 + i, 1, "토너 드럼" if i < 6 else "토너 드럼 용지 걸림 경고 표시 화면 메뉴 리포트 " + "덧말 " * 40,
                        section=("장", f"절 {i}")) for i in range(12)]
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

    def test_extra_chars_trims_only_the_added_contexts(self):
        _, full, _, _ = self.grounded(context_budget_extra=2)
        _, thin, _, _ = self.grounded(context_budget_extra=2, context_budget_extra_chars=1)
        n = len(full) - 2
        self.assertEqual([c["text"] for c in thin[:n]], [c["text"] for c in full[:n]])
        self.assertEqual([c["chunk_id"] for c in thin[n:]], [c["chunk_id"] for c in full[n:]])
        self.assertTrue(all(len(t["text"]) <= len(f["text"]) for t, f in zip(thin[n:], full[n:])))


if __name__ == "__main__":
    unittest.main()
