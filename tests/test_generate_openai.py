"""OpenAI 생성기 테스트 (가짜 SDK, 네트워크 없음). 실행: python -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.generate import SYSTEM_PROMPT, OpenAIGenerator, build_prompt  # noqa: E402
from brag.tracing import GenerationError, RetryableError, Trace  # noqa: E402

CTX = [{"title": "잉크젯 설명서", "page_pdf": 64, "page_label": "58", "section_path": ["ADF"],
        "applicable_models": ["DCP-T830DW"], "models_source": "section_related_models",
        "text": "ADF는 최대 20매까지 넣을 수 있습니다."}]


class FakeStatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code, self.message = status_code, f"status {status_code}"


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatusError)


def resp(payload=None, status="completed", refusal=None, model="gpt-6-luna"):
    content = [SimpleNamespace(type="refusal", refusal=refusal)] if refusal else \
        [SimpleNamespace(type="output_text", text=json.dumps(payload, ensure_ascii=False))]
    return SimpleNamespace(model=model, status=status, incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                           output=[SimpleNamespace(type="message", content=content)],
                           output_text="" if refusal else json.dumps(payload, ensure_ascii=False),
                           usage=SimpleNamespace(input_tokens=900, output_tokens=150))


class FakeClient:
    def __init__(self, result):
        self.result, self.calls = result, []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make(result, effort="low"):
    client = FakeClient(result)
    return OpenAIGenerator("gpt-6-luna", effort=effort, client=client, sdk=SDK), client


OK = {"status": "answered", "answer": "최대 20매입니다.", "used_evidence": [1, 1, 9]}


class OpenAIGen(unittest.TestCase):
    def test_same_prompt_as_claude_and_records_tokens(self):
        g, client = make(resp(OK))
        trace = Trace()
        out = g.generate("DCP-T830DW ADF 몇 매?", CTX, ["DCP-T830DW"], trace)
        kw = client.calls[0]
        self.assertEqual(kw["instructions"], SYSTEM_PROMPT)                       # 같은 시스템 프롬프트
        self.assertEqual(kw["input"], build_prompt("DCP-T830DW ADF 몇 매?", CTX, ["DCP-T830DW"]))
        self.assertEqual(kw["text"]["format"]["type"], "json_schema")
        self.assertEqual(kw["reasoning"], {"effort": "low"})
        self.assertEqual(out["used_evidence"], [1])                               # 범위 밖·중복 번호 제거
        self.assertEqual(out["served_model"], "gpt-6-luna")
        self.assertEqual(trace.calls[0]["input_tokens"], 900)
        self.assertEqual(trace.calls[0]["output_tokens"], 150)

    def test_effort_none_omits_reasoning(self):
        g, client = make(resp(OK), effort=None)
        g.generate("q", CTX, [], Trace())
        self.assertNotIn("reasoning", client.calls[0])

    def test_error_classification(self):
        for exc, kind in ((FakeTimeout(), RetryableError), (FakeConnection(), RetryableError),
                          (FakeStatusError(503), RetryableError), (FakeStatusError(429), GenerationError),
                          (FakeStatusError(400), GenerationError)):
            with self.subTest(exc=exc):
                g, _ = make(exc)
                with self.assertRaises(kind):
                    g.generate("q", CTX, [], Trace())

    def test_incomplete_and_refusal_are_generation_errors_but_tokens_kept(self):
        for r in (resp(OK, status="incomplete"), resp(refusal="안 됩니다")):
            g, _ = make(r)
            trace = Trace()
            with self.assertRaises(GenerationError):
                g.generate("q", CTX, [], trace)
            self.assertEqual(len(trace.calls), 1)          # 실패해도 과금된 토큰은 기록


class PromptVersions(unittest.TestCase):
    def test_p2_only_changes_status_rule_and_is_selectable(self):
        from brag.generate import PROMPTS, system_prompt
        self.assertEqual(system_prompt("p1"), SYSTEM_PROMPT)                 # p1 은 그대로 (재현성)
        self.assertIn("근거 부족이 아니라", system_prompt("p2"))
        self.assertEqual(sorted(PROMPTS), ["p1", "p2", "p3"])
        with self.assertRaises(ValueError):
            system_prompt("p9")
        g, client = make(resp(OK))
        g.prompt_version = "p2"
        g.generate("q", CTX, [], Trace())
        self.assertEqual(client.calls[0]["instructions"], system_prompt("p2"))

    # PR #9 리뷰: 적용 모델 목록에 없다는 이유만으로 '미지원' 단정 금지 → 원문 명시 목록일 때만
    EXPLICIT = {"title": "레이저", "page_pdf": 627, "page_label": "620", "section_path": ["사양"],
                "applicable_models": ["MFC-L2805DW"], "models_source": "table_cell_models", "text": "LAN 10Base-T"}
    DEFAULT = {"title": "레이저", "page_pdf": 286, "page_label": "279", "section_path": ["무선"],
               "applicable_models": ["HL-L2464DW", "MFC-L2805DW"], "models_source": "document_default", "text": "무선 LAN 설정"}

    def test_p3_only_asserts_unsupported_for_explicit_model_lists(self):
        from brag.generate import system_prompt
        p3 = system_prompt("p3")
        self.assertIn("(원문에 명시된 모델 목록)", p3)
        self.assertIn("추정값이면", p3)
        self.assertNotIn("(원문에 명시된 모델 목록)", system_prompt("p2"))

    def test_p3_marks_only_explicit_sources_in_user_message(self):
        msg = build_prompt("HL-L2464DW 유선 LAN?", [self.EXPLICIT, self.DEFAULT], ["HL-L2464DW"], "p3")
        explicit_line, default_line = [l for l in msg.splitlines() if l.startswith("적용 모델:")]
        self.assertIn("(원문에 명시된 모델 목록)", explicit_line)
        self.assertNotIn("(원문에 명시된 모델 목록)", default_line)
        self.assertIn("문서 전체 모델로 둠", default_line)

    def test_p3_marks_model_list_inherited_from_adf_usage_section(self):
        adf_spec = {**CTX[0], "page_pdf": 458, "page_label": "452", "section_path": ["사양", "일반 사양"],
                    "models_source": "adf_usage_section", "models_source_page_pdf": 64}
        question = "DCP-T530DW는 ADF를 지원하나요?"
        for version in ("p1", "p2", "p3"):
            with self.subTest(version=version):
                msg = build_prompt(question, [adf_spec], ["DCP-T530DW"], version)
                model_line = next(line for line in msg.splitlines() if line.startswith("적용 모델:"))
                expected = "적용 모델: DCP-T830DW"
                if version == "p3":
                    expected += " (원문에 명시된 모델 목록)"
                self.assertEqual(model_line, expected)

    def test_p1_p2_user_message_unchanged(self):
        ctx = [self.EXPLICIT, self.DEFAULT]
        old = build_prompt("q", ctx, [])                       # 예전 호출 방식 (버전 인자 없음)
        for v in ("p1", "p2"):
            self.assertEqual(build_prompt("q", ctx, [], v), old)
        self.assertNotIn("원문에 명시된", old)

    def test_generator_sends_p3_marker(self):
        g, client = make(resp(OK))
        g.prompt_version = "p3"
        g.generate("HL-L2464DW 유선 LAN?", [self.EXPLICIT], ["HL-L2464DW"], Trace())
        self.assertIn("(원문에 명시된 모델 목록)", client.calls[0]["input"])


class AnswerValidation(unittest.TestCase):
    """코드·보안 점검(reports/1123_code_security_review.md): 빈 답·잘못된 근거 번호·인용 없는 답 처리"""

    def parse(self, payload, n=3):
        from brag.generate import parse_output
        return parse_output(json.dumps(payload, ensure_ascii=False), n)

    def test_normal_answer_with_valid_citation(self):
        r = self.parse({"status": "answered", "answer": "약 920 W입니다.", "used_evidence": [1, 1, 2]})
        self.assertEqual((r["status"], r["used_evidence"], r["issues"]), ("answered", [1, 2], []))

    def test_empty_answer_becomes_no_evidence_with_default_text(self):
        from brag.generate import DEFAULT_NO_EVIDENCE_ANSWER
        r = self.parse({"status": "answered", "answer": "   ", "used_evidence": [1]})
        self.assertEqual((r["status"], r["answer"]), ("no_evidence", DEFAULT_NO_EVIDENCE_ANSWER))
        self.assertIn("empty_answer", r["issues"])

    def test_out_of_range_and_non_int_evidence_are_dropped_and_reported(self):
        r = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": [2, 9, 0, "1", True]})
        self.assertEqual(r["used_evidence"], [2])
        self.assertIn("invalid_evidence_dropped", r["issues"])

    def test_refusal_text_marked_answered_without_citation_becomes_no_evidence(self):
        r = self.parse({"status": "answered", "answer": "설명서에서 확인할 수 없습니다.", "used_evidence": [7]})
        self.assertEqual(r["status"], "no_evidence")
        self.assertEqual(r["used_evidence"], [])
        self.assertIn("refusal_marked_answered", r["issues"])
        self.assertIn("invalid_evidence_dropped", r["issues"])

    def test_uncited_answer_is_kept_but_flagged(self):
        r = self.parse({"status": "answered", "answer": "아니요, 지원하지 않습니다.", "used_evidence": []})
        self.assertEqual(r["status"], "answered")          # 답 내용은 맞을 수 있어 오류로 바꾸지 않는다
        self.assertIn("uncited_answer", r["issues"])

    def test_partial_refusal_with_valid_citation_stays_answered(self):
        # 일부는 답하고 일부는 '확인할 수 없다'인 답(인용 있음)은 그대로 정상 답변
        r = self.parse({"status": "answered", "answer": "무게는 60~163 g/m²이고 장수는 확인할 수 없습니다.", "used_evidence": [1]})
        self.assertEqual((r["status"], r["issues"]), ("answered", []))

    def test_partial_answer_and_negative_fact_do_not_become_refusals(self):
        for text in ("확인할 수 없는 항목도 있지만 용지는 최대 20매입니다.",
                     "장수는 확인할 수 없습니다. 무게는 8 kg입니다.",
                     "이 모델은 팩스 적용 목록에 포함되어 있지 않아 지원하지 않습니다."):
            with self.subTest(text=text):
                result = self.parse({"status": "answered", "answer": text, "used_evidence": []})
                self.assertEqual((result["status"], result["issues"]), ("answered", ["uncited_answer"]))

    def test_unhashable_invalid_citations_are_dropped(self):
        result = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": [[2], {"page": 2}, 1]})
        self.assertEqual((result["used_evidence"], result["issues"]), ([1], ["invalid_evidence_dropped"]))

    # ---- PR #19 리뷰(양성용) 반영 회귀 테스트 ----
    def test_nested_objects_in_evidence_do_not_crash(self):
        for raw in ([1, {}], [1, []], [1, {"a": 1}, [2]]):
            r = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": raw})
            self.assertEqual(r["used_evidence"], [1], raw)
            self.assertIn("invalid_evidence_dropped", r["issues"], raw)

    def test_bool_and_float_mixed_with_int_are_reported(self):
        for raw in ([1, True], [1, 1.0], [2, False, 2.0]):
            r = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": raw})
            self.assertEqual(r["used_evidence"], [raw[0]], raw)
            self.assertIn("invalid_evidence_dropped", r["issues"], raw)

    def test_duplicate_valid_ints_are_not_reported(self):
        r = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": [1, 1]})
        self.assertEqual((r["used_evidence"], r["issues"]), ([1], []))

    def test_non_list_evidence_is_reported_missing_is_not(self):
        r = self.parse({"status": "answered", "answer": "20매입니다.", "used_evidence": "1"})
        self.assertEqual(r["used_evidence"], [])
        self.assertIn("invalid_evidence_dropped", r["issues"])
        for payload in ({"status": "answered", "answer": "20매입니다."},
                        {"status": "answered", "answer": "20매입니다.", "used_evidence": None}):
            r = self.parse(payload)
            self.assertNotIn("invalid_evidence_dropped", r["issues"])
            self.assertIn("uncited_answer", r["issues"])

    def test_empty_answer_drops_citations(self):
        for status in ("answered", "no_evidence"):
            r = self.parse({"status": status, "answer": " ", "used_evidence": [1]})
            self.assertEqual((r["status"], r["used_evidence"]), ("no_evidence", []))

    def test_partial_refusal_without_citation_is_not_turned_into_refusal(self):
        r = self.parse({"status": "answered", "answer": "자동 양면 인쇄는 지원하지만 최대 속도는 확인할 수 없습니다.", "used_evidence": []})
        self.assertEqual(r["status"], "answered")
        self.assertIn("uncited_answer", r["issues"])
        r = self.parse({"status": "answered", "answer": "자동 양면 인쇄를 지원합니다. 최대 속도는 확인할 수 없습니다.", "used_evidence": []})
        self.assertEqual(r["status"], "answered")
        self.assertIn("uncited_answer", r["issues"])

    def test_multi_sentence_full_refusal_without_citation_becomes_no_evidence(self):
        r = self.parse({"status": "answered", "answer": "제공된 근거에 나와 있지 않습니다. 설명서에서 확인할 수 없습니다.", "used_evidence": []})
        self.assertEqual(r["status"], "no_evidence")
        self.assertIn("refusal_marked_answered", r["issues"])

    def test_no_evidence_keeps_negative_evidence_citation(self):
        r = self.parse({"status": "no_evidence", "answer": "확인할 수 없습니다.", "used_evidence": [1]})
        self.assertEqual((r["status"], r["used_evidence"], r["issues"]), ("no_evidence", [1], []))


class LocalJson(unittest.TestCase):
    def test_extract_json_from_code_block_and_chatter(self):
        from brag.generate import extract_json, parse_output
        text = '설명입니다.\n```json\n{"status": "answered", "answer": "20매", "used_evidence": [1]}\n```\n끝'
        self.assertEqual(parse_output(extract_json(text), 1)["answer"], "20매")
        with self.assertRaises(GenerationError):
            parse_output(extract_json("JSON 없음"), 1)


if __name__ == "__main__":
    unittest.main()
