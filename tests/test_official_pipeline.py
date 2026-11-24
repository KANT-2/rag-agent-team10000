import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.official_pipeline import _is_spec_question, _spec_label_text


class OfficialSpecRetrieval(unittest.TestCase):
    def test_spec_intent_only_for_configured_terms(self):
        self.assertTrue(_is_spec_question("MFC-L2805DW의 소비 전력은 얼마입니까?"))
        self.assertTrue(_is_spec_question("두 모델 중 유선 LAN을 지원하는 모델은 무엇입니까?"))
        self.assertFalse(_is_spec_question("DCP-T830DW에서 봉투를 인쇄하려면 어떻게 합니까?"))

    def test_label_text_drops_long_table_values(self):
        chunk = {
            "section_path": ["부록", "사양"],
            "text": "사양 > 일반 사양\n소비 전력 (평균) | 아주 긴 모델별 값",
        }
        text = _spec_label_text(chunk)
        self.assertIn("부록 사양", text)
        self.assertIn("소비 전력 (평균)", text)
        self.assertNotIn("아주 긴 모델별 값", text)


class OfficialAnswerRouting(unittest.TestCase):
    """대상 모델이 없고 범위 밖·미등록 모델명만 있으면 검색 없이 거부한다(생성 호출은 사용량 기록용으로 1회)."""

    def _run(self, text):
        from unittest import mock

        from brag import official_pipeline as op
        from brag.tracing import Trace

        fake = mock.Mock()
        fake.generate.return_value = {"status": "no_evidence", "answer": "확인할 수 없습니다.",
                                      "used_evidence": [], "served_model": "gpt-6-luna"}
        with mock.patch.object(op, "_generator", return_value=fake), \
                mock.patch.object(op, "retrieve", return_value=[]) as retrieve:
            out = op.answer({"question": text}, Trace())
        return out, retrieve, fake

    def test_unknown_model_only_abstains_without_retrieval(self):
        for text in ["MFC-J4540DW의 무게는?", "DCP-T830DWXL의 무게는?", "HL-L2350DW 무게는?"]:
            out, retrieve, fake = self._run(text)
            self.assertEqual(out["status"], "no_evidence", text)
            retrieve.assert_not_called()
            fake.generate.assert_called_once()

    def test_question_without_model_still_searches(self):
        _, retrieve, _ = self._run("잉크젯 복합기의 무게는 얼마인가요?")
        retrieve.assert_called_once()

    def test_spec_unit_phrases_still_search(self):
        for text in ["MFC 1200 dpi 해상도는?", "HL 600 DPI 인쇄가 되나요?"]:
            with self.subTest(text=text):
                _, retrieve, _ = self._run(text)
                retrieve.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class BatchedQueryEmbedding(unittest.TestCase):
    """원문 질의와 모델명을 뺀 질의의 임베딩은 API 호출 한 번으로 만든다(응답 시간 절감)."""

    @staticmethod
    def _encode(calls):
        import numpy as np

        def encode(texts):
            calls.append(list(texts))
            rows = [[float("용지" in t), float("잉크" in t), 0.01] for t in texts]
            m = np.array(rows, dtype="float32")
            return m / np.linalg.norm(m, axis=1, keepdims=True)
        return encode

    def test_search_many_equals_separate_searches_with_one_call(self):
        from brag.retrieval import VectorRetriever

        chunks = [{"chunk_id": "a", "document_id": "inkjet_ko", "text": "용지 넣기"},
                  {"chunk_id": "b", "document_id": "inkjet_ko", "text": "잉크 충전"}]
        calls = []
        v = VectorRetriever(chunks, self._encode(calls))
        calls.clear()
        many = v.search_many(["용지 걸림", "잉크 부족"], k=2)
        self.assertEqual(calls, [["용지 걸림", "잉크 부족"]])
        self.assertEqual(many, [v.search("용지 걸림", k=2), v.search("잉크 부족", k=2)])
        self.assertEqual(v.search_many([]), [])

    def test_retrieve_embeds_original_and_rewrite_together(self):
        from unittest import mock

        from brag import official_pipeline as op
        from brag.models import detect_models
        from brag.tracing import Trace

        fake = mock.Mock()
        fake.search_many.side_effect = lambda queries, k=50, doc_ids=None: [[] for _ in queries]
        question = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"
        with mock.patch.object(op, "_vector", return_value=fake):
            trace = Trace()
            op.retrieve(question, detect_models(question), trace)
        self.assertEqual(fake.search_many.call_count, 1)
        queries = fake.search_many.call_args.args[0]
        self.assertEqual(queries[0], question)
        self.assertEqual(len(queries), 2)  # 원문 + 모델명 뺀 질의
        self.assertNotIn("L2805", queries[1])
        fake.search.assert_not_called()


class RetrievalOverride(unittest.TestCase):
    """BRAG_OFFICIAL_RETRIEVAL(실험용 설정 덮어쓰기)는 있는 키만 받는다."""

    def _import_with(self, value):
        import os
        import subprocess
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ, BRAG_OFFICIAL_RETRIEVAL=value, PYTHONIOENCODING="utf-8")
        code = "import sys; sys.path.insert(0, 'src'); from brag import official_pipeline as op; print(op.CONFIG['retrieval']['context_k'])"
        return subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")

    def test_known_key_overrides_config(self):
        out = self._import_with('{"context_k": 3}')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "3")

    def test_typo_key_fails_loudly(self):
        out = self._import_with('{"context_kk": 3}')
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("context_kk", out.stderr)

    def test_invalid_values_fail_loudly(self):
        cases = [
            ("[]", "JSON 객체"),
            ('{"context_k": 0}', "context_k"),
            ('{"context_k": 6}', "final_k"),
            ('{"context_mode": "wide"}', "context_mode"),
            ('{"context_k": true}', "context_k"),
        ]
        for value, message in cases:
            with self.subTest(value=value):
                out = self._import_with(value)
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assertIn(message, out.stderr)
