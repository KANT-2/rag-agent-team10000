"""평가 실행기·채점기 단위 테스트. 실행: python -m unittest discover -s tests -v

PDF나 인터넷 없이 가짜 데이터로 발제문 규칙(분모, 60초 제한, 1회 재시도, 상태 구분)을 확인한다.
"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import metrics as M  # noqa: E402
from brag.runner import call_cost, run_one  # noqa: E402
from brag.tracing import GenerationError, RetrievalError, RetryableError  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
M2D = {"DCP-T530DW": "inkjet_ko", "MFC-L2805DW": "laser_ko"}


def q(qid, typ="spec", models=("DCP-T530DW",), gold=(("inkjet_ko", 10),), origin="extended"):
    return {"question_id": qid, "question": f"질문 {qid}", "type": typ, "target_models": list(models),
            "gold_evidence": [{"document_id": d, "page_pdf": p} for d, p in gold], "origin": origin}


def ans(qid, status="answered", cites=(("inkjet_ko", 10),), latency=1000.0, cache=False, tokens=(100, 10), cost=0.01, timed_out=False):
    return {"question_id": qid, "status": status,
            "citations": [{"document_id": d, "page_pdf": p} for d, p in cites] if status == "answered" else [],
            "latency_ms_total": latency, "attempts": 1, "timed_out": timed_out, "cache_hit": cache,
            "tokens": {"input": tokens[0], "output": tokens[1], "total": sum(tokens), "measured": True},
            "cost": cost, "cost_currency": "USD"}


def ret(qid, ids, stage="reranked"):
    return {"question_id": qid, "candidates": {stage: [{"chunk_id": c, "rank": i + 1, "score": 1.0} for i, c in enumerate(ids)]}}


class MetricHelpers(unittest.TestCase):
    def test_percentile_linear(self):
        self.assertEqual(M.percentile([1, 2, 3, 4], 50), 2.5)
        self.assertEqual(M.percentile([1, 2, 3, 4], 95), 3.9)  # 3 + 0.85*1 = 3.85 -> 반올림 3.9
        self.assertIsNone(M.percentile([], 95))

    def test_chunk_page_and_hit_rank(self):
        self.assertEqual(M.chunk_page("laser_ko:p0123:002"), ("laser_ko", 123))
        self.assertIsNone(M.chunk_page("bad-id"))
        r = ret("a", ["inkjet_ko:p0001:001", "inkjet_ko:p0010:003"])
        self.assertEqual(M.hit_rank(q("a"), r, 5), 2)
        self.assertIsNone(M.hit_rank(q("a"), r, 1))

    def test_hit_rank_uses_page_span(self):
        r = {"final_ranking": [{"chunk_id": "inkjet_ko:p0009:001", "rank": 1, "score": 1, "page_pdf": 9, "page_pdf_end": 10}]}
        self.assertEqual(M.hit_rank(q("a"), r, 5), 1)           # 9~10쪽 조각 → 정답 10쪽 적중
        r2 = {"final_ranking": [{"chunk_id": "inkjet_ko:p0009:001", "rank": 1, "score": 1}]}
        self.assertIsNone(M.hit_rank(q("a"), r2, 5))            # 범위 정보 없으면 시작 쪽만

    def test_ranked_ids_prefers_reranked(self):
        r = {"candidates": {"fused": [{"chunk_id": "x:p0001:001", "rank": 1}],
                            "reranked": [{"chunk_id": "y:p0002:001", "rank": 1}]}}
        self.assertEqual(M.ranked_ids(r), ["y:p0002:001"])

    def test_auto_answer_score(self):
        self.assertEqual(M.auto_answer_score(q("n", "no_evidence", gold=()), ans("n", "no_evidence")), 1.0)
        self.assertEqual(M.auto_answer_score(q("n", "no_evidence", gold=()), ans("n")), 0.0)
        self.assertEqual(M.auto_answer_score(q("a"), ans("a", "no_evidence")), 0.0)  # 부당 거부
        self.assertEqual(M.auto_answer_score(q("a"), ans("a", "timeout")), 0.0)
        self.assertEqual(M.auto_answer_score(q("a"), None), 0.0)  # 누락
        self.assertIsNone(M.auto_answer_score(q("a"), ans("a")))  # 사람 채점 필요

    def test_cross_doc_citation(self):
        self.assertTrue(M.cross_doc_citation(ans("a", cites=(("laser_ko", 5),)), ["DCP-T530DW"], M2D))
        self.assertFalse(M.cross_doc_citation(ans("a"), ["DCP-T530DW"], M2D))

    def test_quick_setup_guide_of_same_family_is_not_cross_doc(self):
        # 빠른 설정 가이드(보조 문서)는 같은 제품군 설명서와 한 묶음이다. 다른 제품군 가이드는 여전히 교차 인용.
        self.assertFalse(M.cross_doc_citation(ans("a", cites=(("inkjet_qsg_ko", 3),)), ["DCP-T530DW"], M2D))
        self.assertTrue(M.cross_doc_citation(ans("a", cites=(("laser_qsg_ko", 1),)), ["DCP-T530DW"], M2D))

    def test_model_to_doc_ignores_companion_documents(self):
        m2d = M.model_to_doc(ROOT / "configs" / "sources.yaml")
        self.assertEqual(m2d["DCP-T830DW"], "inkjet_ko")
        self.assertEqual(m2d["MFC-L2885DW"], "laser_ko")
        self.assertEqual(len(m2d), 10)

    def test_cost_from_prices(self):
        prices = {"m": {"input_per_1m": 1.0, "output_per_1m": 2.0, "currency": "USD"}}
        cost, cur = call_cost({"model": "m", "input_tokens": 1_000_000, "output_tokens": 500_000, "cost_usd": None}, prices)
        self.assertAlmostEqual(cost, 2.0)
        self.assertEqual(cur, "USD")
        self.assertEqual(call_cost({"model": "unknown", "input_tokens": 1, "output_tokens": 1, "cost_usd": None}, prices), (None, None))


class ComputeDenominators(unittest.TestCase):
    def setUp(self):
        self.questions = [
            q("a1", origin="public_dev"),                       # 정답형, 검색 성공, 채점 1
            q("a2", "model_diff", origin="public_dev"),          # 정답형, 검색 실패, 채점 0.5
            q("a3", "howto", gold=(("inkjet_ko", 30),)),         # 정답형, 시간 초과
            q("a4"),                                             # 정답형인데 거부 (부당 거부)
            q("n1", "no_evidence", gold=()),                     # 근거 없음, 올바르게 거부
        ]
        self.answers = [ans("a1", latency=1000), ans("a2", cites=(("laser_ko", 3),), latency=3000, cache=True),
                        ans("a3", "timeout", latency=60001, timed_out=True, cost=None),
                        ans("a4", "no_evidence", latency=2000), ans("n1", "no_evidence", latency=500)]
        self.retrievals = [ret("a1", ["inkjet_ko:p0010:001"]), ret("a2", ["inkjet_ko:p0099:001"]),
                           ret("a4", ["inkjet_ko:p0002:001"]), ret("n1", [])]

    def compute(self, grades):
        return M.compute(self.questions, self.answers, self.retrievals, grades, M2D, k=5)

    def test_pending_until_graded(self):
        s = self.compute({})["groups"]["all"]
        self.assertIsNone(s["answer_accuracy"])
        self.assertEqual(s["answer_accuracy_pending"], 2)       # a1, a2 만 사람 채점 필요
        self.assertEqual(s["evidence_accuracy_denominator"], 2)  # 거부 제외 정답형 중 답한 것: a1, a2

    def test_full_metrics(self):
        grades = {"a1": {"answer_score": 1.0, "evidence_score": 1.0}, "a2": {"answer_score": 0.5, "evidence_score": 0.0}}
        s = self.compute(grades)["groups"]["all"]
        self.assertEqual(s["answer_accuracy"], round((1 + 0.5 + 0 + 0 + 1) / 5, 4))
        self.assertEqual(s["evidence_accuracy"], 0.5)
        self.assertEqual(s["hit_at_5"], round(1 / 4, 4))          # 분모: 정답 근거 있는 정답형 4 (a1~a4)
        self.assertEqual(s["hit_at_5_denominator"], 4)
        self.assertEqual(s["abstention_accuracy"], round((2 + 1) / 5, 4))  # a1,a2 응답 + n1 거부
        self.assertEqual(s["no_evidence_refusal_rate"], 1.0)
        self.assertEqual(s["unjust_refusals"], 1)
        self.assertEqual(s["cross_doc_citations"], 1)            # a2 가 레이저 매뉴얼 인용
        self.assertEqual(s["latency"]["n_completed"], 4)         # 시간 초과 제외
        self.assertEqual(s["timeouts"], 1)
        self.assertEqual(s["success_rate"], round(4 / 5, 4))
        self.assertIsNone(s["usage"]["cost_per_question"])       # a3 비용 미산정 → 전체 비용 미산정
        self.assertEqual(s["cache"]["hit"]["n"], 1)

    def test_groups_split_official_and_internal(self):
        g = self.compute({})["groups"]
        self.assertEqual(g["public_dev"]["n_questions"], 2)
        self.assertEqual(g["extended"]["n_questions"], 3)

    def test_false_answers_are_distinct_from_refusals_and_errors(self):
        self.questions += [q("n2", "no_evidence", gold=()), q("n3", "no_evidence", gold=())]
        self.answers += [ans("n2", "answered"), ans("n3", "timeout", timed_out=True)]
        result = self.compute({})["groups"]["all"]
        self.assertEqual(result["no_evidence_answer_rate"], round(1 / 3, 4))
        self.assertEqual(result["no_evidence_refusal_rate"], round(1 / 3, 4))

    def test_missing_answer_counts_as_zero(self):
        res = M.compute(self.questions, self.answers[:-1], self.retrievals, {}, M2D)
        row = [x for x in res["per_question"] if x["question_id"] == "n1"][0]
        self.assertEqual(row["status"], "missing")
        self.assertEqual(row["answer_score"], 0.0)


class Runner(unittest.TestCase):
    Q = {"question_id": "r1", "question": "테스트", "type": "spec", "target_models": ["DCP-T530DW"]}

    def test_embedding_calls_recorded_apart_from_generation_usage(self):
        def fn(question, trace):
            trace.add_embedding_call("emb", 7, 7, "req_emb")
            trace.add_embedding_call("emb", None, None, reason="연결·시간 초과: Timeout")
            trace.add_call("m", 10, 2, cost_usd=0.001)
            return {"status": "answered", "answer": "ok", "citations": []}
        a, _ = run_one(fn, self.Q, timeout_s=5)
        self.assertEqual([c["request_id"] for c in a["embedding_calls"]], ["req_emb", None])
        self.assertEqual((a["tokens"]["total"], len(a["calls"])), (12, 1))  # 임베딩은 공식 usage 합계에 넣지 않음
        u = M.usage_stats([a])
        self.assertEqual((u["embedding_calls"], u["embedding_input_tokens"], u["embedding_calls_without_usage"]), (2, 7, 1))
        self.assertEqual(u["total_tokens"], 12)

    def test_failed_generation_call_recorded_with_reason_and_not_counted(self):
        state = {"n": 0}

        def fn(question, trace):
            state["n"] += 1
            if state["n"] == 1:
                trace.add_failed_call("m", "HTTP 503", "req_fail")
                raise RetryableError("503")
            trace.add_call("m", 10, 2, cost_usd=0.001)
            return {"status": "answered", "answer": "ok", "citations": []}
        a, _ = run_one(fn, self.Q, timeout_s=5, max_retries=1)
        self.assertEqual((a["status"], a["attempts"]), ("answered", 2))
        self.assertEqual([(c["reason"], c["request_id"]) for c in a["failed_calls"]], [("HTTP 503", "req_fail")])
        self.assertEqual((a["tokens"]["total"], len(a["calls"])), (12, 1))  # 실패 호출은 토큰 합계에 넣지 않음
        ok, _ = run_one(lambda q, t: {"status": "answered", "answer": "ok", "citations": []}, dict(self.Q, question_id="r2"),
                        timeout_s=5)
        u = M.usage_stats([a, ok])
        self.assertEqual((u["failed_generation_calls"], u["questions_with_failed_calls"]), (1, ["r1"]))
        self.assertIsNone(M.usage_stats([a, ans("o1")])["failed_generation_calls"])  # 옛 기록이 섞이면 미기록

    def test_no_embedding_call_is_zero_but_old_run_is_unrecorded(self):
        a, _ = run_one(lambda q, t: {"status": "answered", "answer": "ok", "citations": []}, self.Q, timeout_s=5)
        self.assertEqual(a["embedding_calls"], [])
        self.assertEqual(M.usage_stats([a])["embedding_calls"], 0)
        old = ans("o1")  # embedding_calls 필드가 없는 옛 기록
        self.assertIsNone(M.usage_stats([old])["embedding_calls"])
        self.assertIsNone(M.usage_stats([a, old])["embedding_calls"])
        self.assertIsNone(M.usage_stats([])["embedding_calls"])

    def test_success(self):
        def fn(question, trace):
            trace.add_call("m", 10, 2, cost_usd=0.001)
            return {"status": "answered", "answer": "ok", "citations": []}
        a, _ = run_one(fn, self.Q, timeout_s=5)
        self.assertEqual((a["status"], a["attempts"], a["tokens"]["total"]), ("answered", 1, 12))
        self.assertAlmostEqual(a["cost"], 0.001)

    def test_retry_once_then_success_counts_all_tokens(self):
        state = {"n": 0}

        def fn(question, trace):
            state["n"] += 1
            trace.add_call("m", 10, 0, cost_usd=0.0)
            if state["n"] == 1:
                raise RetryableError("503")
            return {"status": "answered", "answer": "ok", "citations": []}
        a, _ = run_one(fn, self.Q, timeout_s=5, max_retries=1)
        self.assertEqual((a["status"], a["attempts"], a["tokens"]["input"]), ("answered", 2, 20))

    def test_retry_only_once(self):
        def fn(question, trace):
            raise RetryableError("503", stage="generation")
        a, _ = run_one(fn, self.Q, timeout_s=5, max_retries=1)
        self.assertEqual((a["status"], a["attempts"]), ("generation_error", 2))

    def test_no_retry_for_other_errors(self):
        def fn(question, trace):
            raise RetrievalError("색인 없음")
        a, _ = run_one(fn, self.Q, timeout_s=5)
        self.assertEqual((a["status"], a["attempts"]), ("retrieval_error", 1))

        def fn2(question, trace):
            raise GenerationError("400")
        self.assertEqual(run_one(fn2, self.Q, timeout_s=5)[0]["status"], "generation_error")

        def fn3(question, trace):
            raise KeyError("버그")
        self.assertEqual(run_one(fn3, self.Q, timeout_s=5)[0]["status"], "pipeline_error")

    def test_invalid_return(self):
        a, _ = run_one(lambda q, t: {"status": "ok"}, self.Q, timeout_s=5)
        self.assertEqual(a["status"], "pipeline_error")

    def test_timeout_keeps_partial_trace(self):
        def fn(question, trace):
            trace.add_call("m", 50, 0, cost_usd=0.0)
            time.sleep(3)
            return {"status": "answered", "answer": "늦음", "citations": []}
        t0 = time.perf_counter()
        a, _ = run_one(fn, self.Q, timeout_s=0.5)
        self.assertLess(time.perf_counter() - t0, 2)    # 3초를 기다리지 않는다
        self.assertEqual(a["status"], "timeout")
        self.assertTrue(a["timed_out"])
        self.assertEqual(a["tokens"]["input"], 50)      # 시간 초과 전까지의 호출도 기록


if __name__ == "__main__":
    unittest.main()
