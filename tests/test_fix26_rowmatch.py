"""질문이 묶어 옮긴 이름으로 표 행 찾기(retrieval.context_match_literals, 2026-11-26) 테스트.

query_words() 는 '[팩스만]'을 '팩스'로 줄인다. '팩스'가 쪽 청크 절반 넘게 나오면 점수에서 빠지므로 그 이름의 행이
근거에 더해지지 않았다(F25-14). 스위치를 켜면 대괄호·따옴표 안의 이름을 통째로 찾아 드문 낱말처럼 센다.
청크 글은 시험용 가짜(낱말 몇 개)다. 실제 API를 쓰지 않는다.
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.context_builder import PageIndex, matching_page_chunks, prune_page_context  # noqa: E402
from brag.textproc import query_words, quoted_terms  # noqa: E402
from brag.tracing import Trace  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(op.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


QUESTION = "MFC-L2805DW 원격 명령으로 수신 모드를 [팩스만]으로 바꾸면 어떤 신호음이 울리나요?"


def chunk(n, body, kind="table_row", page=901, document="laser_ko", heading="원격 명령 표"):
    return {"chunk_id": f"{document}:p{page:04d}:{n:03d}", "document_id": document, "page_pdf": page,
            "section_path": ["팩스", heading], "subsection": "", "chunk_type": kind,
            "applicable_models": ["MFC-L2805DW"], "models_source": "section_related_models",
            "text": f"{heading}\n{body}"}


# '팩스'는 8개 청크 중 5개에 나와(절반 넘음) 행을 가려 주지 못한다. '팩스만'은 8번 행에만 있다.
PAGE = [
    chunk(1, "원격 명령 안내", kind="text"),
    chunk(2, "명령: 95 | 옵션: 팩스 전달"),
    chunk(3, "명령: 96 | 옵션: 팩스 검색"),
    chunk(4, "명령: 97 | 옵션: 팩스 수신 확인"),
    chunk(5, "명령: 98 | 옵션: 수신 모드 변경"),
    chunk(6, "명령: 98 | 옵션: 1 외부 응답기 | 설명: 긴 신호음 1회"),
    chunk(7, "명령: 98 | 옵션: 2 팩스/전화 | 설명: 긴 신호음 1회"),
    chunk(8, "명령: 98 | 옵션: 3 팩스만 | 설명: 긴 신호음 1회"),
]
BY_ID = {c["chunk_id"]: c for c in PAGE}
INDEX = PageIndex(PAGE)
CONTEXT = {**PAGE[0], "text": "쪽 묶음", "context_chunk_ids": [PAGE[i]["chunk_id"] for i in (0, 1, 4)],
           "citation_chunk_ids": [PAGE[i]["chunk_id"] for i in (0, 1, 4)]}
WORDS = query_words(op.strip_models(QUESTION))


def ids(chunks):
    return [c["chunk_id"].rsplit(":", 1)[1] for c in chunks]


class QuotedTerms(unittest.TestCase):
    def test_brackets_and_quotes_are_kept_whole(self):
        self.assertEqual(quoted_terms(QUESTION), ["팩스만"])
        self.assertIn("팩스", WORDS)            # 질문 낱말로는 조사 '만'이 떨어진다(바로잡을 대상)
        self.assertNotIn("팩스만", WORDS)
        text = "'수동  설정' 과 「Wi-Fi Direct」, \"OK\" [감지가 안됩니다.] [수동 설정] [a] ‘전원’ “절전 모드”"
        self.assertEqual(quoted_terms(text), ["수동 설정", "wi-fi direct", "ok", "감지가 안됩니다", "전원", "절전 모드"])

    def test_no_quotes_no_terms(self):
        self.assertEqual(quoted_terms("수신 모드를 팩스만으로 바꾸려면?"), [])
        self.assertEqual(quoted_terms(""), [])


class LiteralRowMatching(unittest.TestCase):
    def test_default_misses_the_row_named_with_a_particle(self):
        # 지금(스위치 끔): '팩스'는 흔해서 빠지고 '신호음'(1/3)만 남아 점수 1에 못 미친다.
        self.assertEqual(ids(matching_page_chunks(CONTEXT, INDEX, WORDS, 250)), [])

    def test_literal_adds_the_named_row_only(self):
        extra = matching_page_chunks(CONTEXT, INDEX, WORDS, 250, quoted_terms(QUESTION))
        self.assertEqual(ids(extra), ["008"])
        out = prune_page_context(CONTEXT, BY_ID, WORDS, extra=extra, prune=True)
        self.assertIn("3 팩스만", out["text"])
        self.assertIn(PAGE[7]["chunk_id"], out["citation_chunk_ids"])

    def test_literal_is_case_and_space_normalized_by_the_matcher(self):
        self.assertEqual(ids(matching_page_chunks(CONTEXT, INDEX, WORDS, 250, [" 팩스만 "])), ["008"])

    def test_literal_common_on_the_page_does_not_score(self):
        # '[팩스]'는 쪽 청크 절반 넘게 나오므로 낱말과 같이 점수에서 빠진다.
        self.assertEqual(matching_page_chunks(CONTEXT, INDEX, WORDS, 250, ["팩스"]), [])

    @staticmethod
    def page(*bodies):
        """제목에 질문 낱말이 없는 시험 쪽. 첫 청크(안내문)만 근거 묶음에 들어 있다."""
        page = [chunk(1, "안내", kind="text", heading="안내 표"),
                *(chunk(n, body, heading="안내 표") for n, body in enumerate(bodies, 2))]
        return {**page[0], "context_chunk_ids": [page[0]["chunk_id"]]}, PageIndex(page)

    def test_literal_alone_is_one_word(self):
        # 이름 안에 든 질문 낱말('팩스')은 따로 세지 않는다: 다른 질문 낱말이 없는 청크는 더하지 않는다.
        context, index = self.page("3 팩스만", "명령 표", "옵션 표")
        self.assertEqual(matching_page_chunks(context, index, ["팩스", "명령"], 250, ["팩스만"]), [])
        context, index = self.page("명령 3 팩스만", "명령 표", "옵션 표")
        self.assertEqual(ids(matching_page_chunks(context, index, ["팩스", "명령"], 250, ["팩스만"])), ["002"])

    def test_spacing_rule(self):
        # 질문이 띄어 쓴 자리는 붙여 써도 맞는다('용지'는 쪽 청크 절반 넘게 나와 점수에서 빠진다).
        context, index = self.page("[용지함설정] | 종류 값", "종류 표 | 용지", "용지 크기 | 값", "용지 무게 | 값", "기타 | 값")
        self.assertEqual(matching_page_chunks(context, index, ["종류", "용지"], 250), [])
        self.assertEqual(ids(matching_page_chunks(context, index, ["종류", "용지"], 250, ["용지함 설정"])), ["002"])
        # 질문이 붙여 쓴 이름은 띄어 쓴 글과 맞지 않는다.
        context, index = self.page("팩스 전화 수신 | 응답", "팩스 | 값", "팩스 송신 | 값", "팩스 기타 | 값", "수신 | 값")
        self.assertEqual(matching_page_chunks(context, index, ["팩스", "수신"], 250, ["팩스전화"]), [])
        self.assertEqual(ids(matching_page_chunks(context, index, ["팩스", "수신"], 250, ["팩스 전화"])), ["002"])

    def test_multiword_literal_keeps_rows_found_by_words(self):
        # 여러 낱말 이름은 그 안의 질문 낱말('확대'·'축소')보다 적게 세지 않는다. 끔에서 더하는 행은 켬에서도 더한다.
        question = "[확대 축소] 비율은 몇 %입니까?"
        words, literals = query_words(question), quoted_terms(question)
        self.assertEqual(literals, ["확대 축소"])
        context, index = self.page("확대 축소 | 25-400", "용지 | 값", "기타 | 값")
        self.assertEqual(ids(matching_page_chunks(context, index, words, 250)), ["002"])
        self.assertEqual(ids(matching_page_chunks(context, index, words, 250, literals)), ["002"])

    def test_literal_rows_use_only_the_leftover_budget(self):
        # 이름 덕분에만 맞는 행(003)은 낱말로 맞는 행(002)을 다 고른 뒤 남은 글자 수 안에서만 더한다.
        context, index = self.page("알림 소리 | 크게", "[무음 모드] [야간] | 켬", "기타 | 값")
        words, literals = ["알림", "소리", "모드"], ["무음 모드", "야간"]
        self.assertEqual(ids(matching_page_chunks(context, index, words, 20)), ["002"])
        self.assertEqual(ids(matching_page_chunks(context, index, words, 20, literals)), ["002"])
        self.assertEqual(ids(matching_page_chunks(context, index, words, 250, literals)), ["002", "003"])

    def test_ascii_literal_is_a_whole_word(self):
        context, index = self.page("book 설정 | 확인", "OK를 누름 | 확인", "기타 | 값", "다른 | 값")
        self.assertEqual(ids(matching_page_chunks(context, index, ["확인"], 250, ["ok"])), ["003"])

    def test_guide_page_is_unchanged(self):
        guide = [chunk(1, "1단계", kind="text", document="laser_qsg_ko"), chunk(2, "2단계 팩스만", kind="text",
                                                                              document="laser_qsg_ko")]
        for c, step in zip(guide, (1, 2)):
            c["step"], c["models_source"] = step, "document_default"
        context = {**guide[0], "context_chunk_ids": [guide[0]["chunk_id"]]}
        index = PageIndex(guide)
        self.assertEqual(matching_page_chunks(context, index, WORDS, 250, ["팩스만"]),
                         matching_page_chunks(context, index, WORDS, 250))


class PipelineSwitch(unittest.TestCase):
    def run_budget(self, **retrieval):
        generator = Mock()
        generator.generate.return_value = {"status": "answered", "answer": "a", "used_evidence": [1], "issues": []}
        retrieval = {**op.CONFIG["retrieval"], "context_prune_from_rank": 1, "context_match_chars": 250,
                     "context_match_literals": False, "context_tag_runs": "off", "context_scope_source_names": True,
                     **retrieval}
        with patch.dict(op.CONFIG, {"retrieval": retrieval}), \
                patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.object(op, "_generator", return_value=generator), \
                patch.object(op, "_chunks", return_value=(PAGE, BY_ID)), \
                patch.object(op, "_page_index", return_value=INDEX):
            op._generate_grounded(QUESTION, [CONTEXT], ["MFC-L2805DW"], Trace())
        return generator.generate.call_args.args[1]

    def test_off_sends_todays_context(self):
        sent = self.run_budget()
        self.assertNotIn(PAGE[7]["chunk_id"], sent[0]["context_chunk_ids"])
        self.assertNotIn("3 팩스만", sent[0]["text"])

    def test_on_adds_the_named_row(self):
        sent = self.run_budget(context_match_literals=True)
        self.assertIn(PAGE[7]["chunk_id"], sent[0]["context_chunk_ids"])
        self.assertIn("3 팩스만", sent[0]["text"])

    def test_switch_must_be_boolean(self):
        with self.assertRaises(ValueError):
            op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_match_literals": "true"})
        op._validate_retrieval_config({**op.CONFIG["retrieval"], "context_match_literals": True})


if __name__ == "__main__":
    unittest.main()
