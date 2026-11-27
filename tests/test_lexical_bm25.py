"""질문 쪽 정규화·사양 행 신호 (2026-11-23 어휘 검색 점검). 실행: python -m unittest discover -s tests -v"""
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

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
    """사양 표 행 제목 패턴(_spec_row_label_patterns, 실제 청크에서 모으는 lru_cache)을 테스트 안에서 정해 둔다
    (2026-11-27). 앞선 테스트가 남긴 캐시나 실제 청크 파일이 있는지에 따라 결과가 바뀌지 않게 한다."""

    QUESTION = "MFC-T930DW 팩스 주소록에는 번호를 몇 개까지 저장할 수 있나요?"

    def test_weight_from_config(self):
        cfg = op.CONFIG["retrieval"]
        with patch.object(op, "_spec_row_label_patterns", return_value=()):   # 행 제목 없음(청크 파일이 없을 때와 같다)
            self.assertEqual(op._spec_label_weight("MFC-L2805DW의 소비 전력은 얼마입니까?"),
                             float(cfg["spec_label_weight"]))
            self.assertEqual(op._spec_label_weight(self.QUESTION), float(cfg.get("spec_label_default_weight", 0.0)))

    def test_row_label_in_question_uses_row_match_weight(self):
        # 질문에 사양 표의 행 제목이 그대로 있으면 spec_label_row_match_weight(실제 청크에는 '주소록' 행 제목이 있다)
        cfg = op.CONFIG["retrieval"]
        with patch.object(op, "_spec_row_label_patterns", return_value=(re.compile(r"주\s*소\s*록"),)):
            self.assertEqual(op._spec_label_weight(self.QUESTION), float(cfg["spec_label_row_match_weight"]))


if __name__ == "__main__":
    unittest.main()
