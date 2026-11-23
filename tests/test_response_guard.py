"""응답 정리 규칙 테스트 (src/brag/response_guard.py). LLM·네트워크 없음."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.response_guard import (  # noqa: E402
    DEFAULT_NO_EVIDENCE, best_supporting, dedupe_citations, finalize, looks_like_refusal, stronger_support,
)

CTX = [
    {"chunk_id": "laser_ko:p0099:001", "text": "FTP로 스캔\n관련 모델: DCP-L2640DW/MFC-L2805DW\n프로파일을 설정합니다."},
    {"chunk_id": "laser_ko:p0622:003", "text": "사양 > 일반 사양\n소비 전력 | 피크 약 920 W 인쇄 약 400 W 저소음 약 200 W"},
    {"chunk_id": "laser_ko:p0624:001", "text": "사양 > 일반 사양\n온도 | 작동 10 - 30°C 보관 0 - 35°C"},
]
Q = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"


class Finalize(unittest.TestCase):
    def test_no_evidence_never_cites(self):
        out = finalize({"status": "no_evidence", "answer": "확인할 수 없습니다.", "used_evidence": [1, 2]}, CTX, Q)
        self.assertEqual((out.status, out.used, out.reason), ("no_evidence", [], "no_evidence_uncited"))

    def test_empty_answer_becomes_no_evidence(self):
        out = finalize({"status": "answered", "answer": "  ", "used_evidence": [2]}, CTX, Q)
        self.assertEqual((out.status, out.answer, out.used, out.reason),
                         ("no_evidence", DEFAULT_NO_EVIDENCE, [], "empty_answer"))

    def test_uncited_refusal_text_becomes_no_evidence(self):
        out = finalize({"status": "answered", "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
                        "used_evidence": []}, CTX, Q)
        self.assertEqual((out.status, out.used, out.reason), ("no_evidence", [], "refusal_text"))

    def test_cited_refusal_like_text_is_kept(self):
        # 인용이 있으면 모델 판단(answered)을 그대로 둔다 — 부분 답변·미지원 답변을 거부로 바꾸지 않는다.
        out = finalize({"status": "answered", "answer": "설명서에서 확인할 수 없습니다.", "used_evidence": [1]}, CTX, Q)
        self.assertEqual(out.status, "answered")

    def test_uncited_answer_cites_best_supporting_context(self):
        out = finalize({"status": "answered", "answer": "피크 소비 전력은 약 920 W입니다.", "used_evidence": [9]}, CTX, Q)
        self.assertEqual((out.status, out.used, out.reason), ("answered", [2], "fallback_citation"))

    def test_uncited_answer_without_overlap_cites_top_context(self):
        out = finalize({"status": "answered", "answer": "예.", "used_evidence": []}, CTX, Q)
        self.assertEqual(out.used, [1])

    def test_augment_adds_one_context_when_cited_one_shares_no_answer_token(self):
        # 기본(unsupported): 인용한 근거 1(FTP 스캔)은 답변의 수치·영문과 겹치지 않는다 → 뒷받침하는 근거 2를 덧붙인다
        out = finalize({"status": "answered", "answer": "피크 약 920 W, 인쇄 약 400 W입니다.", "used_evidence": [1]}, CTX, Q)
        self.assertEqual((out.used, out.reason), ([1, 2], "augmented_citation"))
        # 이미 가장 강한 근거를 인용했으면 그대로
        out = finalize({"status": "answered", "answer": "피크 약 920 W입니다.", "used_evidence": [2]}, CTX, Q)
        self.assertEqual((out.used, out.reason), ([2], None))
        for off in (False, "off"):
            out = finalize({"status": "answered", "answer": "피크 약 920 W, 인쇄 약 400 W입니다.", "used_evidence": [1]},
                           CTX, Q, augment=off)
            self.assertEqual(out.used, [1])

    def test_augment_modes_differ_when_cited_context_partly_supports(self):
        # 근거 3(온도)도 답변 일부(보관 0 - 35°C)를 담고 있다: unsupported 는 그대로, stronger 는 더 강한 근거 2를 덧붙인다
        gen = {"status": "answered", "answer": "피크 약 920 W, 인쇄 약 400 W, 저소음 약 200 W이며 보관 온도는 0 - 35°C입니다.",
               "used_evidence": [3]}
        self.assertEqual(finalize(gen, CTX, Q).used, [3])
        self.assertEqual(finalize(gen, CTX, Q, augment="stronger").used, [3, 2])
        self.assertEqual(finalize(gen, CTX, Q, augment=True).used, [3, 2])
        with self.assertRaises(ValueError):
            finalize(gen, CTX, Q, augment="always")

    def test_answer_without_contexts_is_abstention(self):
        out = finalize({"status": "answered", "answer": "DCP-T735DW는 잉크젯입니다.", "used_evidence": []}, [], Q)
        self.assertEqual((out.status, out.answer), ("no_evidence", DEFAULT_NO_EVIDENCE))

    def test_helpers(self):
        self.assertEqual(best_supporting("보관 0 - 35°C", "MFC-L2885DW 보관 온도?", CTX), 3)
        self.assertIsNone(best_supporting("네", "질문", CTX))
        self.assertIsNone(stronger_support("약 920 W", Q, CTX, [2]))
        cites = [{"document_id": "MAN-LASER-CVL2508", "pdf_page": 622}, {"document_id": "MAN-LASER-CVL2508", "pdf_page": 622},
                 {"document_id": "MAN-LASER-CVL2508", "pdf_page": 624}]
        self.assertEqual([c["pdf_page"] for c in dedupe_citations(cites)], [622, 624])


class RefusalText(unittest.TestCase):
    REFUSALS = ["제공된 설명서에서 해당 정보를 확인할 수 없습니다.", "설명서에는 A/S 센터 운영 시간 정보가 없습니다.",
                "근거 자료에 판매량 정보가 포함되어 있지 않아 답변할 수 없습니다.", "매뉴얼에서는 보증 기간이 나와 있지 않습니다.",
                "해당 내용은 설명서에서 찾을 수 없습니다.", "제공된 근거만으로는 DCP-T830DW의 출시일을 확인하기 어렵습니다."]
    ANSWERS = ["HL-L2464DW는 유선 LAN을 지원하지 않습니다.",
               "HL-L2464DW는 LAN 적용 모델 목록에 포함되어 있지 않으므로 유선 LAN을 지원하지 않습니다.",
               "DCP-T530DW에는 ADF가 없습니다. ADF는 DCP-T730DW/T830DW/T835DW, MFC-T930DW에만 있습니다.",
               "설명서에서 확인할 수 없습니다만, 최대 15매까지 넣을 수 있습니다",
               "근거에 명시된 모델 목록에 DCP-L2605DW가 없으므로 FTP로 스캔할 수 없습니다.",
               "용지 크기를 확인하지 않으면 오류가 납니다. 용지함에 올바른 용지를 넣으세요.",
               "DCP-T730DW에는 다용도 용지함이 없습니다. 사진 용지나 봉투는 수동 급지 슬롯에 한 장씩 넣습니다."]

    def test_refusals_and_answers(self):
        for text in self.REFUSALS:
            self.assertTrue(looks_like_refusal(text), text)
        for text in self.ANSWERS:
            self.assertFalse(looks_like_refusal(text), text)

    def test_no_false_positive_on_expected_answers_of_answerable_questions(self):
        """팀 질문 89개(정답형)의 기대 답변 요점을 '맞는 답'으로 보고 거절로 오인하지 않는지(공개 dev·연습·시험용)."""
        flagged, n = [], 0
        for name in ("dev", "extended", "heldout"):
            path = ROOT / "eval" / f"{name}_questions.jsonl"
            if not path.exists():
                self.skipTest("eval 파일 없음")
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                q = json.loads(line)
                if q["type"] == "no_evidence":
                    continue
                n += 1
                text = " ".join(q.get("expected_answer_points") or [])
                if looks_like_refusal(text):
                    flagged.append(q["question_id"])
        self.assertGreaterEqual(n, 89)
        self.assertEqual(flagged, [])


if __name__ == "__main__":
    unittest.main()
