"""화면의 생성 모델 비교(같은 근거 재사용·생성기 교체) 테스트. 실제 조각·모델 없이 돈다.
실행: python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("BRAG_RETRIEVER", "bm25")
os.environ.setdefault("BRAG_GENERATOR", "none")  # 테스트는 생성 API(과금·네트워크)를 부르지 않는다
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import answer  # noqa: E402
from brag.tracing import GenerationError, Trace  # noqa: E402

CHUNK = {"chunk_id": "c1", "document_id": "inkjet_ko", "title": "잉크젯 매뉴얼", "source_url": "u", "page_pdf": 10,
         "page_label": "4", "section_path": ["Home", "용지"], "section_title": "용지",
         "applicable_models": ["DCP-T830DW"], "models_source": "section_related_models",
         "text": "Home > 용지\n다용도 용지함에는 한 번에 한 장을 넣을 수 있습니다."}


def fake_retrieve(text, found, trace):
    trace.retrieval = {"retriever": "fake", "final_ranking": [{"chunk_id": "c1", "rank": 1}], "final_context_ids": ["c1"]}
    return trace.retrieval["final_ranking"]


class CompareGenerators(unittest.TestCase):
    def setUp(self):
        patches = [mock.patch.object(answer, "_chunks", return_value=([CHUNK], {"c1": CHUNK})),
                   mock.patch.object(answer, "_replay", return_value={})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_retrieves_once_and_reuses_evidence_for_each_generator(self):
        q = {"question_id": "q1", "question": "DCP-T830DW 다용도 용지함에 몇 장 넣나요?"}
        shared = {}
        with mock.patch.object(answer, "retrieve", side_effect=fake_retrieve) as r:
            first = answer.answer(q, Trace(), generator="none", shared_retrieval=shared)
            t2 = Trace()
            second = answer.answer(q, t2, generator="extractive", shared_retrieval=shared)
        self.assertEqual(r.call_count, 1)                       # 검색은 한 번만
        self.assertEqual(t2.retrieval["replayed_from"], "shared_retrieval")
        self.assertEqual(t2.retrieval["final_context_ids"], ["c1"])
        self.assertEqual(first["meta"]["generator"], "none")
        self.assertEqual(second["meta"]["generator"], "extractive")
        self.assertEqual(second["meta"]["generator_model"], "extractive-baseline")
        self.assertEqual(second["citations"][0]["applicable_models"], ["DCP-T830DW"])

    def test_without_shared_dict_each_call_retrieves(self):
        q = {"question_id": "q1", "question": "DCP-T830DW 다용도 용지함"}
        with mock.patch.object(answer, "retrieve", side_effect=fake_retrieve) as r:
            answer.answer(q, Trace())
            answer.answer(q, Trace())
        self.assertEqual(r.call_count, 2)

    YAML = {"claude": {"model": "claude-opus-5-5"}, "openai": {"model": "gpt-6-luna"},
            "compare_models": {"claude": ["claude-haiku-5-5"]}}

    def test_api_generators_blocked_when_external_api_off(self):
        with mock.patch.object(answer, "_gen_yaml", return_value={**self.YAML, "allow_external_api": False}):
            opts = {o["spec"]: o for o in answer.generator_options()}
            answer._generator.cache_clear()
            for spec in ("claude:claude-haiku-5-5", "openai:gpt-6-luna"):
                with self.assertRaises(GenerationError):
                    answer._generator(spec)
        answer._generator.cache_clear()
        self.assertTrue(opts["none"]["available"] and opts["extractive"]["available"])
        for spec in ("claude:claude-opus-5-5", "claude:claude-haiku-5-5", "openai:gpt-6-luna"):
            self.assertFalse(opts[spec]["available"])

    def test_api_generator_needs_its_key(self):
        env = {"OPENAI_API_KEY": "test-key", "ANTHROPIC_API_KEY": ""}
        with mock.patch.object(answer, "_gen_yaml", return_value={**self.YAML, "allow_external_api": True}), \
                mock.patch.dict(os.environ, env):
            opts = {o["spec"]: o for o in answer.generator_options()}
        self.assertTrue(opts["openai:gpt-6-luna"]["available"])
        self.assertFalse(opts["claude:claude-opus-5-5"]["available"])
        self.assertIn("ANTHROPIC_API_KEY", opts["claude:claude-opus-5-5"]["reason"])

    def test_default_and_explicit_spec_share_one_generator(self):
        answer._generator.cache_clear()
        with mock.patch.object(answer, "default_generator_spec", return_value="extractive"):
            self.assertIs(answer._generator(), answer._generator("extractive"))  # 모델을 두 번 올리지 않음
        answer._generator.cache_clear()

    def test_answer_cache_hit_skips_retrieval_and_keys_on_generator(self):
        import tempfile
        from brag.cache import AnswerCache
        q = {"question_id": "q1", "question": "DCP-T830DW  다용도 용지함"}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.jsonl"
            with mock.patch.object(answer, "_answer_cache", return_value=AnswerCache(path)), \
                    mock.patch.object(answer, "retrieve", side_effect=fake_retrieve) as r:
                t1, t2, t3 = Trace(), Trace(), Trace()
                a1 = answer.answer(q, t1, generator="extractive")
                a2 = answer.answer({**q, "question": "DCP-T830DW 다용도 용지함 "}, t2, generator="extractive")  # 공백만 다름
                answer.answer(q, t3, generator="none")                     # 다른 생성기 → 다른 키
            self.assertEqual(r.call_count, 2)
            self.assertEqual((t1.cache_hit, t2.cache_hit, t3.cache_hit), (False, True, False))
            self.assertEqual(a1, a2)
            self.assertTrue(t2.retrieval["cache_hit"])
            self.assertEqual(len(AnswerCache(path)), 2)                    # 파일에 남아 다시 켜도 적중

    def test_missing_api_key_is_generation_error_not_crash(self):
        answer._generator.cache_clear()
        with mock.patch.object(answer, "_gen_yaml", return_value={**self.YAML, "allow_external_api": True}), \
                mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaises(GenerationError) as cm:
                answer._generator("openai:gpt-6-luna")
        answer._generator.cache_clear()
        self.assertIn("BRAG_GENERATOR=none", str(cm.exception))

    def test_cache_off_by_default_keeps_config_hash(self):
        self.assertNotIn("answer_cache", answer.CONFIG)
        self.assertNotIn("cache", answer.CONFIG["generation"])
        self.assertIsNone(answer._answer_cache())

    def test_compare_models_not_in_experiment_config_hash(self):
        self.assertNotIn("compare_models", answer.CONFIG["generation"])


if __name__ == "__main__":
    unittest.main()
