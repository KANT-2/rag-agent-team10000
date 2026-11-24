"""2026-11-24 대량 생성 질문 점검에서 찾은 일반 문제의 회귀 테스트 (키·청크 파일 없이 돈다)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models, strip_models  # noqa: E402


class SpacedAbbreviationAfterModel(unittest.TestCase):
    def test_feature_abbreviation_is_not_a_model_suffix(self):
        for text, model, rest in [("DCP-L2640 ADF 몇 장?", "DCP-L2640DW", "ADF 몇 장?"),
                                  ("MFC-L2805 PC-FAX 돼?", "MFC-L2805DW", "PC-FAX 돼?"),
                                  ("HL-L2464 USB 연결", "HL-L2464DW", "USB 연결")]:
            found = detect_models(text)
            self.assertEqual(found["targets"], [model], text)
            self.assertEqual(found["unknown"], [], text)
            self.assertEqual(strip_models(text), rest)

    def test_wrong_attached_suffix_is_still_unknown(self):
        self.assertEqual(detect_models("DCP-T830DWXL 무게")["unknown"], ["DCP-T830DWXL"])
        self.assertEqual(detect_models("MFC-L2880 무게")["out_of_scope"], ["MFC-L2880DW"])


class QueryExpansion(unittest.TestCase):
    def test_everyday_words_add_manual_terms(self):
        self.assertIn("중량", op.expand_query("이 프린터 무게 얼마나 돼?"))
        self.assertIn("유선 LAN", op.expand_query("랜선 꽂을 수 있어?"))
        self.assertIsNone(op.expand_query("피크 소비 전력은 얼마입니까?"))


class DocumentBalance(unittest.TestCase):
    def test_both_documents_keep_slots(self):
        by_id = {f"{d}:{i}": {"document_id": d} for d in ("inkjet_ko", "laser_ko") for i in range(10)}
        ranked = [{"chunk_id": f"inkjet_ko:{i}"} for i in range(6)] + [{"chunk_id": "laser_ko:0"}, {"chunk_id": "laser_ko:1"}]
        out = op.balance_documents(ranked, by_id, ["inkjet_ko", "laser_ko"], 5)
        docs = [by_id[item["chunk_id"]]["document_id"] for item in out[:5]]
        self.assertEqual(docs.count("laser_ko"), 2)
        self.assertEqual(out[0]["chunk_id"], "inkjet_ko:0")  # 상위 순서는 유지

    def test_single_document_unchanged(self):
        by_id = {"inkjet_ko:0": {"document_id": "inkjet_ko"}}
        ranked = [{"chunk_id": "inkjet_ko:0"}]
        self.assertEqual(op.balance_documents(ranked, by_id, ["inkjet_ko"], 5), ranked)


class EvidenceFirstRanking(unittest.TestCase):
    def test_cited_pages_move_to_front_in_citation_order(self):
        by_id = {f"laser_ko:p{p:04d}:001": {"chunk_id": f"laser_ko:p{p:04d}:001", "document_id": "laser_ko", "page_pdf": p}
                 for p in range(600, 610)}
        by_id["laser_ko:p0699:003"] = {"chunk_id": "laser_ko:p0699:003", "document_id": "laser_ko", "page_pdf": 699}
        final = [{"chunk_id": f"laser_ko:p{p:04d}:001", "rank": i} for i, p in enumerate(range(600, 608), 1)]
        citations = [{"chunk_id": "laser_ko:p0606:001"}, {"chunk_id": "laser_ko:p0699:003"}, {"chunk_id": "laser_ko:p0602:001"}]
        out = op._evidence_first(final, citations, by_id)
        self.assertEqual([item["chunk_id"] for item in out[:3]],
                         ["laser_ko:p0606:001", "laser_ko:p0699:003", "laser_ko:p0602:001"])
        self.assertEqual(out[3]["chunk_id"], "laser_ko:p0600:001")
        self.assertEqual([item["rank"] for item in out], list(range(1, len(out) + 1)))


if __name__ == "__main__":
    unittest.main()
