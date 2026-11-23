"""질문 쪽 정규화·사양 행 신호 (2026-11-23 어휘 검색 점검). 실행: python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.retrieval import BM25Retriever  # noqa: E402
from brag.textproc import query_stem, query_tokens, tokenize  # noqa: E402


class QueryTerms(unittest.TestCase):
    def test_question_frame_and_particles_removed(self):
        terms = query_tokens("MFC-L2805DW로 양면 원고를 자동 양면으로 팩스 송신할 수 있나요?")
        for tok in ("mfc-l2805dw", "l2805dw", "l2805", "양면", "원고", "자동", "팩스", "송신"):
            self.assertIn(tok, terms)
        for noise in ("면으", "으로", "고를", "신할", "있나", "나요", "수"):
            self.assertNotIn(noise, terms)

    def test_formal_and_casual_endings_give_same_terms(self):
        self.assertEqual(query_tokens("MFC-L2805DW의 피크 소비 전력은 얼마입니까?"),
                         query_tokens("MFC-L2805DW의 피크 소비 전력은 얼마인가요?"))
        self.assertEqual(query_tokens("HL-L2464DW에 유선 LAN이 있습니까?"),
                         query_tokens("HL-L2464DW에 유선 LAN이 있나요?"))

    def test_content_words_ending_like_particles_are_kept(self):
        for word in ("길이", "속도", "온도", "무게", "습도"):
            self.assertEqual(query_stem(word), word)
        self.assertEqual(query_stem("길이는"), "길이")
        self.assertEqual(query_stem("주소록에는"), "주소록")
        self.assertIsNone(query_stem("되나요"))
        vocab = {"양면", "해상도"}
        self.assertEqual(query_stem("해상도", vocab), "해상도")   # '해상'은 설명서 단어가 아니므로 떼지 않음
        self.assertEqual(query_stem("양면으로", vocab), "양면")

    def test_stems_are_subsets_of_document_bigrams(self):
        doc = set(tokenize("자동 양면으로 송신할 원고를 넣습니다"))
        for tok in query_tokens("자동 양면으로 송신할 원고를"):
            self.assertIn(tok, doc)

    def test_model_and_alnum_tokens_same_as_tokenize(self):
        q = "DCP-T830DW에 Wi-Fi Direct 기능이 있나요?"
        plain = set(tokenize(q))
        for tok in ("dcp-t830dw", "t830dw", "t830", "wi-fi", "wi", "fi", "direct"):
            self.assertIn(tok, plain)
            self.assertIn(tok, query_tokens(q))
        self.assertEqual(len(query_tokens(q)), len(set(query_tokens(q))))  # 같은 토큰은 한 번


class QueryTokenizerBM25(unittest.TestCase):
    chunks = [
        {"chunk_id": "inkjet_ko:p0458:006", "document_id": "inkjet_ko", "text": "습도 | 작동 시 | 20 - 80%"},
        {"chunk_id": "inkjet_ko:p0026:003", "document_id": "inkjet_ko", "text": "MFC-T930DW 포트 위치"},
    ]

    def test_default_equals_plain_tokenize(self):
        q = "MFC-T930DW 습도"
        self.assertEqual(BM25Retriever(self.chunks).search(q), BM25Retriever(self.chunks, query_tokenizer=tokenize).search(q))

    def test_query_tokenizer_only_changes_question_side(self):
        bm = BM25Retriever(self.chunks, query_tokenizer=lambda t: ["습도"])
        self.assertEqual([h["chunk_id"] for h in bm.search("아무 질문")], ["inkjet_ko:p0458:006"])
        self.assertEqual(bm.postings.keys(), BM25Retriever(self.chunks).postings.keys())  # 색인은 그대로


class SpecLabelChannel(unittest.TestCase):
    def test_weight_from_config(self):
        cfg = op.CONFIG["retrieval"]
        self.assertEqual(op._spec_label_weight("MFC-L2805DW의 소비 전력은 얼마입니까?"), float(cfg["spec_label_weight"]))
        self.assertEqual(op._spec_label_weight("MFC-T930DW 팩스 주소록에는 번호를 몇 개까지 저장할 수 있나요?"),
                         float(cfg.get("spec_label_default_weight", 0.0)))


if __name__ == "__main__":
    unittest.main()
