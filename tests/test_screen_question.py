"""Offline screen tests: synthetic answers, mocked HTTP, isolated local records."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import screen_b as screen
from app import screen_support as helpers


def answer_body():
    return {"answer": "첫 번째 확인 항목입니다. 두 번째 조건을 확인하세요.", "abstained": False,
            "evidence": [{"document_id": "MAN-INKJET-CVT830", "pdf_page": 1, "section": "테스트 절",
                          "url": "https://support.brother.com/manual.pdf"}],
            "retrieved_chunk_ids": ["synthetic-chunk"],
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                      "model": "gpt-6-luna", "embedding_model": "text-embedding-3-small", "cache_hit": False}}


class ScreenHelpers(unittest.TestCase):
    def test_multiline_is_one_normalized_question(self):
        self.assertEqual(helpers.normalize_question("  질문\n조건\t둘  "), "질문 조건 둘")

    def test_markdown_is_preserved_and_plain_prose_only_gets_breaks(self):
        markdown = "## 요약\n\n| 모델 | 지원 |\n|---|---|\n| A | 아니요 |"
        self.assertEqual(helpers.readable_answer(markdown), markdown)
        original = " ".join(["조건을 생략하지 않는 원문 문장을 그대로 보존합니다."] * 10)
        result = helpers.readable_answer(original)
        self.assertIn("\n\n", result)
        self.assertEqual(helpers.normalize_question(original), helpers.normalize_question(result))

    def test_pdf_link_rejects_executable_links(self):
        self.assertIsNone(helpers.pdf_link("javascript:alert(1)", 1))
        self.assertEqual(helpers.pdf_link("https://example.org/manual.pdf#old", 2), "https://example.org/manual.pdf#page=2")

    def test_gold_is_strict_and_deduplicated(self):
        self.assertEqual(helpers.parse_gold("inkjet_ko:1; MAN-INKJET-CVT830:1", screen.DOC_ID, screen.DOC_NAME),
                         [("MAN-INKJET-CVT830", 1)])
        for value in ["inkjet_ko:0", "unknown:1", "inkjet_ko:1 extra"]:
            with self.assertRaises(ValueError): helpers.parse_gold(value, screen.DOC_ID, screen.DOC_NAME)

    def test_reference_matching_does_not_claim_semantic_accuracy(self):
        result = helpers.reference_checks("잘못된 전제입니다", [], ["잘못된 전제입니다", "다른 표현"], [])
        self.assertEqual(result["literal_ratio"], .5)
        self.assertIsNone(result["page_hits"])
        self.assertNotIn("answer_accuracy", result)
        self.assertEqual(helpers.reference_checks("답", [], ["  "], [])["literal_ratio"], None)

    def test_manual_zero_and_answer_binding_and_record_preservation(self):
        record = {"request_id": "screen-test", "question": "합성 질문", "body": answer_body()}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = helpers.save_result(root, record)
            before = path.read_bytes()
            review = helpers.save_review(root, record, 0, .5, "합성 메모", "기대", "inkjet_ko:1")
            self.assertEqual(review["answer_score"], 0)
            self.assertEqual(review["result_sha256"], helpers.result_fingerprint(record))
            changed = copy.deepcopy(record); changed["body"]["answer"] = "다른 답변"
            self.assertNotEqual(helpers.result_fingerprint(changed), review["result_sha256"])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(len(list(path.parent.glob("review_*.json"))), 1)
            with self.assertRaises(ValueError): helpers.save_review(root, record, 5, None, "", "", "")
            with self.assertRaises(ValueError): helpers.record_folder(root, "../../elsewhere")


class RequestAndMetrics(unittest.TestCase):
    def test_http_504_and_read_timeout_are_timeouts_with_elapsed_time(self):
        import requests
        for response, exception in [(Mock(status_code=504), None), (None, requests.ReadTimeout())]:
            with patch.object(screen.requests, "post", return_value=response, side_effect=exception):
                result = screen.ask("合成")
            self.assertEqual(result["status"], "timeout")
            self.assertGreaterEqual(result["latency_ms"], 0)
            self.assertNotIn("body", result)

    def test_malformed_successes_are_caught(self):
        for response in [Mock(status_code=200, json=Mock(side_effect=ValueError())),
                         Mock(status_code=200, json=Mock(return_value={}))]:
            with patch.object(screen.requests, "post", return_value=response):
                self.assertEqual(screen.ask("합성 질문")["status"], "response_error")

    def test_success_calls_once_and_only_sends_question(self):
        with patch.object(screen.requests, "post", return_value=Mock(status_code=200, json=Mock(return_value=answer_body()))) as post:
            result = screen.ask("질문\n조건")
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.kwargs["json"], {"question": "질문 조건", "request_id": result["request_id"]})

    def test_unknown_price_is_not_zero(self):
        with patch.object(screen, "_price", return_value=None):
            self.assertIsNone(screen.estimated_cost_value(answer_body()["usage"]))
            self.assertEqual(screen.estimated_cost(answer_body()["usage"]), "미산정")

    def test_batch_citations_are_not_search_hits_and_percentile_matches_evaluator(self):
        rows = [{"상태": "답변", "자동 확인": "답함", "근거 쪽": "일치", "인용": "합성 근거", "응답(초)": i,
                 "입력 토큰": 100, "출력 토큰": 20} for i in range(1, 11)]
        group = screen.group_from_rows(rows)
        self.assertNotIn("hit_at_5", group)
        self.assertEqual(group["citation_page_hit_rate"], 1)
        self.assertEqual(group["latency"]["p95_ms"], 9550)
        rows.append({**rows[0], "상태": "오류: 시간 초과", "오류 유형": "timeout", "자동 확인": "-"})
        self.assertEqual(screen.group_from_rows(rows)["timeouts"], 1)


class QuestionScreen(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        tmp_root = Path(self.temp.name)
        self.patchers = [
            patch("asyncio.new_event_loop", side_effect=asyncio.BaseEventLoop),
            patch("requests.get", return_value=Mock(status_code=200)),
            patch("requests.post", return_value=Mock(status_code=200, json=Mock(return_value=answer_body()))),
            patch("app.screen_question.save_result", side_effect=lambda root, rec: helpers.save_result(tmp_root, rec)),
            patch("app.screen_question.save_review", side_effect=lambda root, *args: helpers.save_review(tmp_root, *args)),
        ]
        self.patchers.append(patch.dict("os.environ", {"BRAG_SCREEN_HISTORY_ROOT": str(tmp_root)}))
        handles = [p.start() for p in self.patchers]
        for p in self.patchers: self.addCleanup(p.stop)
        self.post = handles[2]
        self.app = AppTest.from_file(str(ROOT / "app/screen_b.py"), default_timeout=25).run()
        self.assertFalse(self.app.exception)

    def button(self, label):
        return next(b for b in self.app.button if b.label == label)

    def submit(self, text):
        self.app.chat_input(key="question_input").set_value(text).run()
        self.assertFalse(self.app.exception)

    def open_analysis(self, request_id=None):
        request_id = request_id or self.app.session_state["result"]["request_id"]
        self.app.button(key=f"analysis-{request_id}").click().run()
        self.assertFalse(self.app.exception)

    def test_new_session_restores_saved_question_without_requery(self):
        from streamlit.testing.v1 import AppTest
        self.submit("restoration test question")
        rid = self.app.session_state["result"]["request_id"]
        self.app = AppTest.from_file(str(ROOT / "app/screen_b.py"), default_timeout=25).run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state["result"]["request_id"], rid)
        self.assertEqual(len(self.app.chat_message), 2)
        self.assertEqual(self.post.call_count, 1)

    def test_empty_input_never_calls_and_history_is_separate(self):
        self.submit("   ")
        self.assertEqual(self.post.call_count, 0)
        self.assertTrue(self.app.warning)
        self.app.sidebar.radio[0].set_value("과거 평가 기록").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("방금 질문한 답변의 점수가 아니며" in i.value for i in self.app.info))
        self.assertEqual(self.post.call_count, 0)

    def test_chat_answer_metrics_review_without_requery(self):
        self.app.text_area(key="draft_points").input("첫 번째 확인 항목입니다.")
        self.app.text_input(key="draft_gold").input("inkjet_ko:1")
        self.submit("DCP-T830DW 질문\n조건 두 가지")
        self.assertEqual(self.post.call_count, 1)
        self.assertEqual(len(self.app.chat_message), 2)
        self.assertEqual(self.post.call_args.kwargs["json"]["question"], "DCP-T830DW 질문 조건 두 가지")
        markup = "\n".join(m.value for m in self.app.markdown)
        for value in ["채점 OFF", "120", "생성 비용 추정", "최근 답변 성능"]:
            self.assertIn(value, markup + " ".join(x.value for x in self.app.subheader))
        # References are consumed only by this request and never sent to the model.
        self.assertEqual(self.app.text_area(key="draft_points").value, "")
        self.open_analysis()
        next(s for s in self.app.selectbox if s.label == "답변 점수").set_value("오답 · 0점")
        next(s for s in self.app.selectbox if s.label == "근거 점수").set_value("부분 정답 · 0.5점")
        self.button("채점 저장").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.post.call_count, 1)
        self.assertIn(">0%</div>", "\n".join(m.value for m in self.app.markdown))
        self.app.run()
        self.assertEqual(self.post.call_count, 1)
        self.submit("다른 질문")
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(len(self.app.chat_message), 4)
        self.assertIn("채점 OFF", "\n".join(m.value for m in self.app.markdown))

    def test_invalid_reference_blocks_paid_request_and_keeps_draft(self):
        self.app.text_input(key="draft_gold").input("inkjet_ko:0")
        self.submit("합성 질문")
        self.assertEqual(self.post.call_count, 0)
        self.assertTrue(self.app.error)
        self.assertEqual(self.app.session_state["pending_question"], "합성 질문")

    def test_failed_request_has_no_fake_tokens_or_score(self):
        import requests
        self.post.side_effect = requests.ReadTimeout()
        self.submit("합성 실패 질문")
        self.assertEqual(self.post.call_count, 1)
        self.assertTrue(self.app.error)
        markup = "\n".join(m.value for m in self.app.markdown)
        self.assertIn("미확인", markup)
        self.assertIn("평가 불가", markup)
        self.assertNotIn(">0%</div>", markup)
        self.assertFalse(any(s.label == "답변 점수" for s in self.app.selectbox))
        files = list(Path(self.temp.name).rglob("result.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_text(encoding="utf-8"))["status"], "timeout")

    def test_examples_and_clear_do_not_requery(self):
        self.button("정답형 · 사양 조회").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.post.call_count, 0)
        self.submit(screen.EXAMPLES["정답형 · 사양 조회"])
        self.button("새 대화").click().run()
        self.assertFalse(self.app.exception)
        self.assertIsNone(self.app.session_state["result"])
        self.assertEqual(self.app.session_state["question_messages"], [])
        self.assertEqual(self.post.call_count, 1)

    def test_selecting_old_question_restores_its_metrics_and_review(self):
        self.submit("첫 질문")
        first = self.app.session_state["result"]["request_id"]
        self.open_analysis(first)
        next(s for s in self.app.selectbox if s.label == "답변 점수").set_value("정답 · 1점")
        self.button("채점 저장").click().run()
        second_body = answer_body()
        second_body["usage"].update(input_tokens=800, output_tokens=50, total_tokens=850)
        self.post.return_value.json.return_value = second_body
        self.submit("둘째 질문")
        second = self.app.session_state["result"]["request_id"]
        self.assertIn("850", "\n".join(m.value for m in self.app.markdown))
        self.open_analysis(first)
        self.assertEqual(self.app.session_state["selected_request"], first)
        markup = "\n".join(m.value for m in self.app.chat_message[1].markdown)
        self.assertIn("120", markup)
        self.assertNotIn("850", markup)
        self.assertIn(">100%</div>", markup)
        next(s for s in self.app.selectbox if s.label == "답변 점수").set_value("오답 · 0점")
        self.button("채점 저장").click().run()
        self.assertEqual(self.app.session_state["question_reviews"][first]["answer_score"], 0)
        self.assertNotIn(second, self.app.session_state["question_reviews"])
        self.assertEqual(self.post.call_count, 2)

    def test_conversation_sessions_are_isolated_and_switch_without_requery(self):
        self.submit("첫 세션 질문")
        first_session = self.app.session_state["active_session_id"]
        self.button("새 대화").click().run()
        self.assertFalse(self.app.exception)
        second_session = self.app.session_state["active_session_id"]
        self.assertNotEqual(first_session, second_session)
        self.assertEqual(self.app.session_state["question_messages"], [])
        self.submit("둘째 세션 질문")
        self.assertEqual(self.post.call_count, 2)
        self.app.sidebar.button(key=f"open-{first_session}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual([r["question"] for r in self.app.session_state["question_messages"]], ["첫 세션 질문"])
        self.assertEqual(self.post.call_count, 2)

    def test_session_scope_title_and_answer_detail_are_independent(self):
        self.app.text_input(key="draft_gold").input("inkjet_ko:1")
        self.submit("검색 지표가 있는 질문")
        self.app.radio(key="metric_scope").set_value("이 세션").run()
        self.assertFalse(self.app.exception)
        self.assertIn("이 대화의 누적 성능", [heading.value for heading in self.app.subheader])
        self.assertFalse(any("대상 질문:" in caption.value for caption in self.app.caption))
        self.open_analysis()
        markup = "\n".join(m.value for m in self.app.chat_message[1].markdown)
        self.assertIn("반환 Recall@5", markup)
        self.assertIn("반환 Precision@5", markup)
        self.assertEqual(self.post.call_count, 1)

    def test_session_rename_pin_and_recoverable_archive(self):
        self.submit("관리할 세션 질문")
        session_id = self.app.session_state["active_session_id"]
        next(i for i in self.app.sidebar.text_input if i.label == "대화 이름").set_value("고객 프린터 설정")
        self.button("이름 변경").click().run()
        self.assertFalse(self.app.exception)
        stored = next(s for s in self.app.session_state["question_sessions"] if s["session_id"] == session_id)
        self.assertEqual(stored["title"], "고객 프린터 설정")
        self.button("상단 고정").click().run()
        stored = next(s for s in self.app.session_state["question_sessions"] if s["session_id"] == session_id)
        self.assertTrue(stored["pinned"])
        self.button("삭제 대신 보관").click().run()
        self.assertFalse(self.app.exception)
        stored = next(s for s in self.app.session_state["question_sessions"] if s["session_id"] == session_id)
        self.assertTrue(stored["archived"])
        self.assertEqual(self.post.call_count, 1)


    def test_ai_judge_off_never_calls(self):
        with patch("app.screen_question.judge") as judge:
            self.assertFalse(
                self.app.toggle(key="screen_ai_enabled").value
            )
            self.submit("자동 채점 비활성화 질문")
            judge.assert_not_called()
            self.assertEqual(self.post.call_count, 1)

    def test_ai_judge_on_calls_once_and_shows_metrics(self):
        def fake_judge(root, record):
            return {
                "state": "graded",
                "result_sha256": helpers.result_fingerprint(record),
                "answer_score": 0,
                "evidence_score": 1,
                "answer_reason": "테스트 답변 오류",
                "evidence_reason": "테스트 근거 일치",
                "missing_items": ["테스트 누락 항목"],
                "needs_review": False,
                "input_tokens": 500,
                "output_tokens": 50,
                "calls_attempted": 1,
                "latency_ms": 300,
            }

        with patch("app.screen_question.judge", side_effect=fake_judge) as judge:
            with patch("app.screen_question.save_judgment") as save:
                self.app.toggle(key="screen_ai_enabled").set_value(True).run()
                judge.assert_not_called()
                self.submit("자동 채점 활성화 질문")
                judge.assert_called_once()
                save.assert_called_once()
                self.assertEqual(self.post.call_count, 1)
                record = self.app.session_state["result"]
                result = self.app.session_state["question_ai_judgments"][record["request_id"]]
                self.assertEqual(result["answer_score"], 0)
                self.assertEqual(result["evidence_score"], 1)
                self.assertEqual(result["input_tokens"], 500)
                markup = "\n".join(m.value for m in self.app.markdown)
                self.assertIn(">0%</div>", markup)
                self.assertIn(">100%</div>", markup)
                self.assertIn("AI 보조 채점", markup)

    def test_ai_judge_no_duplicate_on_rerun_or_history(self):
        def fake_judge(root, record):
            return {
                "state": "graded",
                "result_sha256": helpers.result_fingerprint(record),
                "answer_score": 1,
                "evidence_score": .5,
                "needs_review": False,
            }

        with patch("app.screen_question.judge", side_effect=fake_judge) as judge:
            with patch("app.screen_question.save_judgment"):
                self.app.toggle(key="screen_ai_enabled").set_value(True).run()
                self.submit("첫 번째 질문")
                first = self.app.session_state["result"]["request_id"]
                self.submit("두 번째 질문")
                self.assertEqual(judge.call_count, 2)
                self.app.run()
                self.open_analysis(first)
                self.assertFalse(self.app.exception)
                self.assertEqual(judge.call_count, 2)
                self.assertEqual(self.post.call_count, 2)
                self.app.toggle(key="screen_ai_enabled").set_value(False).run()
                self.submit("채점 없이 세 번째 질문")
                self.assertEqual(judge.call_count, 2)
                self.assertEqual(self.post.call_count, 3)

    def test_ai_judge_skips_failed_rag_request(self):
        import requests
        self.post.side_effect = requests.ReadTimeout()
        with patch("app.screen_question.judge") as judge:
            self.app.toggle(key="screen_ai_enabled").set_value(True).run()
            self.submit("응답 실패 질문")
            judge.assert_not_called()
            self.assertEqual(self.post.call_count, 1)
            self.assertEqual(self.app.session_state["question_ai_judgments"], {})


if __name__ == "__main__":
    unittest.main()
