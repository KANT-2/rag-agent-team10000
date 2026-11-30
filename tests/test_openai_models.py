"""공식 OpenAI 어댑터 테스트. 실제 API를 호출하지 않는다."""
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.openai_models import OpenAIEmbedder, OpenAIResponseGenerator, build_official_prompt  # noqa: E402
from brag.tracing import GenerationError, Trace  # noqa: E402


class FakeTimeout(Exception):
    pass


class FakeConnection(Exception):
    pass


class FakeStatus(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


SDK = SimpleNamespace(APITimeoutError=FakeTimeout, APIConnectionError=FakeConnection, APIStatusError=FakeStatus)


class OpenAIModels(unittest.TestCase):
    def test_embedding_batches_and_preserves_order(self):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            data = [SimpleNamespace(index=i, embedding=[float(i + 1), 0.0]) for i, _ in enumerate(kwargs["input"])]
            return SimpleNamespace(data=data)

        client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
        matrix = OpenAIEmbedder("text-embedding-3-small", batch_size=2, client=client, sdk=SDK)(["a", "b", "c"])
        self.assertEqual(matrix.shape, (3, 2))
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call["model"] == "text-embedding-3-small" for call in calls))

    def test_generation_records_actual_usage(self):
        payload = {"items": [{"topic": "용량", "status": "answered",
                              "answer": "20매입니다. [근거 2]", "used_evidence": [1]}]}
        response = SimpleNamespace(
            status="completed",
            model="gpt-6-luna",
            output_text=json.dumps(payload, ensure_ascii=False),
            usage=SimpleNamespace(input_tokens=120, output_tokens=30),
        )
        seen = []
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: seen.append(kwargs) or response))
        trace = Trace()
        context = [{"title": "x", "page_pdf": 1, "page_label": "1", "section_path": [],
                    "applicable_models": [], "models_source": "document_default", "text": "최대 20매"}]
        result = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK).generate("몇 매?", context, [], trace)
        self.assertEqual(result["answer"], "20매입니다.")
        self.assertEqual(result["used_evidence"], [1])
        self.assertEqual(trace.calls[0]["input_tokens"], 120)
        self.assertEqual(trace.calls[0]["output_tokens"], 30)
        self.assertEqual(seen[0]["text"]["format"]["type"], "json_schema")
        self.assertEqual(seen[0]["reasoning"]["effort"], "low")
        self.assertIn("조건이 붙은 설정 메뉴", seen[0]["instructions"])


    def test_country_masking_metadata_matches_actual_prompt(self):
        model = "MFC-L2805DW"
        context = [{"text": (
            "토너 | 1200 | (한국 제외) MFC-L2805DW\n"
            "토너 | 3000 | (한국의 경우) MFC-L2805DW"
        ), "applicable_models": [model], "models_source": "table_cell_models"}]
        response = SimpleNamespace(
            status="completed", model="gpt-6-luna",
            output_text=json.dumps({"items": [{"topic": "토너", "status": "answered",
                                                "answer": "3000매", "used_evidence": [1]}]}),
            usage=SimpleNamespace(input_tokens=120, output_tokens=30),
        )
        for budget, enabled, expected in ((True, True, True), (True, False, False), (False, True, False)):
            with self.subTest(budget=budget, enabled=enabled):
                seen = []
                client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: seen.append(kw) or response))
                generator = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK,
                    budget_context=budget, prompt_options={"country_scope_filter": enabled})
                result = generator.generate(f"한국에서 구입한 {model}의 토너 용량은?", context, [model], Trace())
                self.assertEqual("Value omitted:" in seen[0]["input"], expected)
                self.assertEqual(result.get("country_scope_masked_evidence"), [1] if expected else None)
                self.assertEqual(result.get("country_scope_masked_rows"),
                    {1: [context[0]["text"].splitlines()[0]]} if expected else None)
                self.assertIn("3000", seen[0]["input"])

    def test_usage_must_contain_real_counts(self):
        payload = {"status": "answered", "answer": "20매입니다.", "used_evidence": [1]}
        for usage in (None, SimpleNamespace(input_tokens=120),
                      SimpleNamespace(input_tokens=0, output_tokens=0),
                      SimpleNamespace(input_tokens=120, output_tokens=True)):
            with self.subTest(usage=usage):
                response = SimpleNamespace(status="completed", model="gpt-6-luna", output_text=json.dumps(payload), usage=usage)
                client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
                trace = Trace()
                with self.assertRaises(GenerationError):
                    OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK).generate("몇 매?", [], [], trace)
                self.assertEqual(trace.calls, [])

    def test_prepared_fact_sends_only_its_evidence_and_records_measured_usage(self):
        seen = []
        response = SimpleNamespace(
            status="completed", model="gpt-6-luna",
            output_text=json.dumps({"status": "answered", "answer": "표준 메모리는 128 MB입니다.", "used_evidence": [1]}),
            usage=SimpleNamespace(input_tokens=160, output_tokens=25),
        )
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: seen.append(kwargs) or response))
        trace = Trace()
        evidence = [{"text": "메모리 용량 | 표준 | 128 MB", "prepared_answer": "표준 메모리는 128 MB입니다."}]
        result = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK).generate("메모리는요?", evidence, [], trace)
        self.assertIn(evidence[0]["text"], seen[0]["input"])
        self.assertIn(evidence[0]["prepared_answer"], seen[0]["input"])
        self.assertNotIn("조건이 붙은 설정 메뉴", seen[0]["instructions"])
        self.assertEqual(result["used_evidence"], [1])
        self.assertEqual(trace.calls[0]["input_tokens"], 160)

    def test_immediate_action_question_starts_with_the_required_wait(self):
        response = SimpleNamespace(
            status="completed", model="gpt-6-luna",
            usage=SimpleNamespace(input_tokens=160, output_tokens=25),
        )
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
        generator = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK)
        for wait in ("기다린 뒤", "기다렸다가", "대기했다가", "후에"):
            with self.subTest(wait=wait):
                answer = f"약 1분 {wait} 보고서를 다시 인쇄하세요."
                response.output_text = json.dumps({"items": [
                    {"topic": "재인쇄", "status": "answered", "answer": f"네. {answer}", "used_evidence": [1]},
                ]})
                result = generator.generate("바로 다시 뽑아도 되나요?", [{"text": answer}], [], Trace())
                self.assertEqual(result["answer"], answer)
                self.assertEqual(result["used_evidence"], [1])

    def test_prompt_marks_absent_models_only_for_explicit_row_scope(self):
        base = {"text": "명시적으로 지원하는 기종", "applicable_models": ["기종 A", "기종 B"],
                "models_source": "document_default"}
        row = {**base, "anchor_models_source": "table_cell_models", "anchor_applicable_models": ["기종 A"]}
        prompt = build_official_prompt("기능을 지원하나요?", [row, base], ["기종 A", "기종 B"])
        self.assertIn("[근거 1] 검색된 원문 행·소절의 모델 목록에 없음: 기종 B", prompt)
        self.assertNotIn("[근거 2] 검색된 원문 행·소절의 모델 목록에 없음", prompt)

    def test_scope_crossref_points_to_the_row_that_names_the_missing_model(self):
        base = {"text": "용지함 용량", "applicable_models": ["기종 A", "기종 B"], "models_source": "document_default"}
        row_a = {**base, "anchor_models_source": "table_cell_models", "anchor_applicable_models": ["기종 A"]}
        row_b = {**base, "anchor_models_source": "table_cell_models", "anchor_applicable_models": ["기종 B"]}
        args = ("보조 급지부 매수는?", [row_a, row_b, base], ["기종 A", "기종 B"])
        off = build_official_prompt(*args)
        self.assertEqual(off, build_official_prompt(*args, scope_crossref=False))
        self.assertNotIn("명시된 다른 근거", off)
        on = build_official_prompt(*args, scope_crossref=True)
        self.assertIn("[근거 1] 검색된 원문 행·소절의 모델 목록에 없음: 기종 B — 기종 B이(가) 명시된 다른 근거: 2", on)
        self.assertIn("[근거 2] 검색된 원문 행·소절의 모델 목록에 없음: 기종 A — 기종 A이(가) 명시된 다른 근거: 1", on)
        # 다른 근거에 그 모델이 명시되지 않으면(문서 기본값뿐) 지금 글자 그대로다.
        lone = ("기능을 지원하나요?", [row_a, base], ["기종 A", "기종 B"])
        self.assertEqual(build_official_prompt(*lone), build_official_prompt(*lone, scope_crossref=True))

    def test_compact_prompt_omits_repeated_guidance_and_preserves_references(self):
        contexts = [
            {"document_id": "inkjet_ko", "page_pdf": 71, "context_chunk_ids": ["inkjet:p71:01"],
             "section_path": ["복사"], "text": "첫 표 행과 각주", "title": "긴 설명서 제목"},
            {"document_id": "laser_ko", "page_pdf": 92, "context_chunk_ids": ["laser:p92:01"],
             "section_path": ["인쇄"], "text": "두 번째 절차와 예외", "title": "긴 설명서 제목"},
        ]
        prompt = build_official_prompt("비교해 주세요.", contexts, [], compact=True)
        self.assertEqual(prompt.count("페이지 묶음은"), 1)
        self.assertNotIn("긴 설명서 제목", prompt)
        self.assertIn("[근거 1] 잉크젯 PDF 71 복사\n첫 표 행과 각주", prompt)
        self.assertIn("[근거 2] 레이저 PDF 92 인쇄\n두 번째 절차와 예외", prompt)

    def test_identical_short_answers_keep_each_topic(self):
        from brag.openai_models import _parse_answer_items

        items = [
            {"topic": "MFC-L2805DW 유선 LAN", "status": "answered", "answer": "지원합니다.", "used_evidence": [1]},
            {"topic": "MFC-L2885DW 유선 LAN", "status": "answered", "answer": "지원합니다.", "used_evidence": [2]},
        ]
        result = _parse_answer_items(json.dumps({"items": items}), 2)
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["used_evidence"], [1, 2])
        self.assertEqual(result["answer"].splitlines(), [
            "MFC-L2805DW 유선 LAN — 지원합니다.",
            "MFC-L2885DW 유선 LAN — 지원합니다.",
        ])

    def test_part_status_and_evidence_are_independent_of_order(self):
        unknown = {"topic": "현재 토너 잔량", "status": "no_evidence",
                   "answer": "20%라고 추정됩니다.", "used_evidence": [2]}
        known = {"topic": "표준 메모리", "status": "answered",
                 "answer": "표준 메모리는 128 MB입니다.", "used_evidence": [1]}
        response = SimpleNamespace(status="completed", model="gpt-6-luna",
                                   usage=SimpleNamespace(input_tokens=120, output_tokens=30))
        seen = []
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: seen.append(kwargs) or response))
        generator = OpenAIResponseGenerator("gpt-6-luna", client=client, sdk=SDK)
        contexts = [{"text": "표준 메모리 | 128 MB"}, {"text": "토너 잔량 확인 방법"}]
        for items in ([unknown, known], [known, unknown]):
            response.output_text = json.dumps({"items": items})
            result = generator.generate("토너 잔량과 메모리는 각각 얼마인가요?", contexts, [], Trace())
            self.assertEqual(result["status"], "answered")
            self.assertEqual(result["used_evidence"], [1])
            self.assertIn("128 MB", result["answer"])
            self.assertIn("현재 토너 잔량", result["answer"])
            self.assertNotIn("20%", result["answer"])
            self.assertIn("items", seen[-1]["text"]["format"]["schema"]["properties"])

        response.output_text = json.dumps({"items": [unknown, {**known, "used_evidence": [3, False]}]})
        result = generator.generate("토너 잔량과 메모리는 각각 얼마인가요?", contexts, [], Trace())
        self.assertEqual(result["status"], "no_evidence")
        self.assertEqual(result["used_evidence"], [])
        self.assertNotIn("128 MB", result["answer"])

        negative = {"topic": "기능 지원 여부", "status": "answered",
                    "answer": "이 모델은 해당 기능을 지원하지 않습니다.", "used_evidence": [1]}
        response.output_text = json.dumps({"items": [negative]})
        result = generator.generate("이 기능이 지원되나요?", contexts, [], Trace())
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["answer"], negative["answer"])

    def test_explicit_feature_section_and_shared_menu_have_different_scope(self):
        feature = {"text": "직접 스캔 절차", "section_title": "문서 직접 스캔",
                   "models_source": "section_related_models", "applicable_models": ["기종 A"]}
        menu = {**feature, "section_title": "설정 테이블 (공통 메뉴)"}
        prompt = build_official_prompt("직접 스캔을 지원합니까?", [feature, menu], ["기종 B"])
        self.assertIn("[근거 1] 검색된 원문 행·소절의 모델 목록에 없음: 기종 B", prompt)
        self.assertNotIn("[근거 2] 검색된 원문 행·소절의 모델 목록에 없음", prompt)

    def test_generation_stays_inside_remaining_request_budget(self):
        from unittest.mock import Mock, patch

        create = Mock(return_value=SimpleNamespace(
            status="completed", model="gpt-6-luna",
            output_text='{"status":"no_evidence","answer":"근거를 찾을 수 없습니다.","used_evidence":[]}',
            usage=SimpleNamespace(input_tokens=100, output_tokens=10),
        ))
        client = SimpleNamespace(responses=SimpleNamespace(create=create))
        generator = OpenAIResponseGenerator("gpt-6-luna", timeout_s=45, client=client, sdk=SDK)
        with patch.object(time, "monotonic", return_value=10):
            generator.generate("질문", [], [], Trace(deadline=12))
            self.assertEqual(create.call_args.kwargs["timeout"], 2)
            with self.assertRaises(TimeoutError):
                generator.generate("질문", [], [], Trace(deadline=9))
        self.assertEqual(create.call_count, 1)


class BudgetPromptScopeRule(unittest.TestCase):
    """budget 프롬프트도 '원문 명시 적용 모델에 없으면 미지원(answered)' 규칙을 가져야 한다.
    2026-11-25 실측: 이 규칙이 없을 때 미지원·잘못된 전제 질문을 no_evidence 로 거부했다."""

    def test_rule_present(self):
        from brag.openai_models import BUDGET_SYSTEM_PROMPT
        self.assertIn("[범위 근거: 원문 명시]", BUDGET_SYSTEM_PROMPT)
        self.assertIn("지원하지 않음", BUDGET_SYSTEM_PROMPT)
        self.assertIn("전제가 맞지 않다", BUDGET_SYSTEM_PROMPT)
        self.assertIn("no_evidence는 질문 주제를 다룬 근거 자체가 없을 때만", BUDGET_SYSTEM_PROMPT)


class BrochureDashRule(unittest.TestCase):
    """'-' 칸 규칙(brochure_dash_rule)은 켜졌고 브로슈어 근거가 있을 때만 붙는다. 기본(꺼짐)은 글자가 그대로다."""

    def _instructions(self, options, document_type):
        from brag.openai_models import BUDGET_BROCHURE_DASH_RULE  # noqa: F401
        payload = {"items": [{"topic": "t", "status": "answered", "answer": "a [근거 1]", "used_evidence": [1]}]}
        response = SimpleNamespace(status="completed", model="m", output_text=json.dumps(payload, ensure_ascii=False),
                                   usage=SimpleNamespace(input_tokens=1, output_tokens=1))
        seen = []
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: seen.append(kw) or response))
        context = [{"title": "x", "page_pdf": 1, "page_label": "1", "section_path": [], "applicable_models": [],
                    "models_source": "document_default", "text": "팩스 -", "document_type": document_type}]
        OpenAIResponseGenerator("m", client=client, sdk=SDK, budget_context=True, prompt_options=options
                                ).generate("q", context, [], Trace())
        return seen[0]["instructions"]

    def test_only_when_on_and_brochure(self):
        from brag.brochures import BROCHURE_TYPE
        from brag.openai_models import BUDGET_BROCHURE_DASH_RULE
        self.assertIn(BUDGET_BROCHURE_DASH_RULE, self._instructions({"brochure_dash_rule": True}, BROCHURE_TYPE))
        self.assertNotIn(BUDGET_BROCHURE_DASH_RULE, self._instructions({}, BROCHURE_TYPE))
        self.assertNotIn(BUDGET_BROCHURE_DASH_RULE, self._instructions({"brochure_dash_rule": True}, "manual"))


class CrossManualScopeSummary(unittest.TestCase):
    """잉크젯 절의 적용 모델 목록에 레이저 모델이 없다고 '미지원'으로 표시하지 않는다 (2026-11-25 PC-FAX 오답)."""

    def test_only_same_manual_models_are_listed_as_missing(self):
        inkjet = {"chunk_id": "inkjet_ko:p0226:001", "document_id": "inkjet_ko", "text": "PC-FAX 수신",
                  "section_title": "PC-FAX 수신", "applicable_models": ["MFC-T930DW"],
                  "models_source": "section_related_models"}
        laser = {"chunk_id": "laser_ko:p0192:001", "document_id": "laser_ko", "text": "PC-FAX 수신",
                 "section_title": "PC-FAX 수신", "applicable_models": ["MFC-L2885DW"],
                 "models_source": "section_related_models"}
        prompt = build_official_prompt("PC-FAX 수신 비교", [inkjet, laser], ["MFC-T930DW", "MFC-L2805DW"], compact=True)
        summary = prompt.split("모델별 정보", 1)[1] if "모델별 정보" in prompt else ""
        self.assertNotIn("[근거 1] 검색된 원문 행·소절의 모델 목록에 없음: MFC-L2805DW", summary)
        self.assertIn("[근거 2] 검색된 원문 행·소절의 모델 목록에 없음: MFC-L2805DW", summary)   # 같은 레이저 설명서
        self.assertNotIn("MFC-T930DW", summary)                                                  # 잉크젯 모델은 레이저 절로 판단 안 함

    def test_companion_guide_counts_as_the_same_product_family(self):
        # 빠른 설정 가이드의 document_id 는 설명서와 달라서, 그대로 비교하면 안내가 한 번도 붙지 않았다(2026-11-25 코드 점검).
        guide = {"chunk_id": "inkjet_qsg_ko:p0005:002", "document_id": "inkjet_qsg_ko", "text": "알림 설정",
                 "section_title": "9. 알림 설정", "applicable_models": ["MFC-T930DW"],
                 "models_source": "section_related_models"}
        prompt = build_official_prompt("알림 설정 방법", [guide], ["DCP-T730DW", "MFC-L2805DW"], compact=True)
        summary = prompt.split("모델별 정보", 1)[1] if "모델별 정보" in prompt else ""
        self.assertIn("[근거 1] 검색된 원문 행·소절의 모델 목록에 없음: DCP-T730DW", summary)   # 같은 잉크젯 제품군
        self.assertNotIn("MFC-L2805DW", summary)                                              # 레이저 모델은 잉크젯 가이드로 판단 안 함


class EmbeddingUsageRecord(unittest.TestCase):
    """질의 임베딩 호출도 요청 ID·사용량을 Trace 에 남긴다(공식 usage 합계와는 별도). 2026-11-25 양성용 리뷰."""

    def test_success_and_failure_are_recorded_separately_from_generation(self):
        def create(**kwargs):
            data = [SimpleNamespace(index=i, embedding=[1.0, 0.0]) for i, _ in enumerate(kwargs["input"])]
            response = SimpleNamespace(data=data, usage=SimpleNamespace(prompt_tokens=7, total_tokens=7))
            response._request_id = "req_emb_1"
            return response

        trace = Trace()
        ok = OpenAIEmbedder("text-embedding-3-small", client=SimpleNamespace(embeddings=SimpleNamespace(create=create)), sdk=SDK)
        ok(["질문"], trace=trace)
        self.assertEqual(trace.embedding_calls[0]["request_id"], "req_emb_1")
        self.assertEqual((trace.embedding_calls[0]["input_tokens"], trace.embedding_calls[0]["total_tokens"]), (7, 7))
        self.assertEqual(trace.calls, [])                                    # 생성 usage 합계에는 넣지 않는다

        def fail(**kwargs):
            raise FakeTimeout("slow")

        bad = OpenAIEmbedder("text-embedding-3-small", client=SimpleNamespace(embeddings=SimpleNamespace(create=fail)), sdk=SDK)
        with self.assertRaises(Exception):
            bad(["질문"], trace=trace)
        self.assertIsNone(trace.embedding_calls[1]["total_tokens"])
        self.assertIn("FakeTimeout", trace.embedding_calls[1]["reason"])

    def test_without_trace_nothing_is_recorded(self):
        def create(**kwargs):
            return SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[1.0])], usage=None)
        OpenAIEmbedder("m", client=SimpleNamespace(embeddings=SimpleNamespace(create=create)), sdk=SDK)(["a"])


class CompactPromptKeepsScopeTags(unittest.TestCase):
    """budget 압축 프롬프트는 범위 표시를 원문 그대로 둔다(짧은 표시 [명시]/[미확인]/[공통]은 11/25 실측에서
    F25-06 각주 '[미확인]'을 적용 안 되는 것으로 읽어 오답을 내서 되돌렸다). 절 경로만 마지막 두 단계로 줄인다."""

    def test_full_tags_and_two_level_path(self):
        ctx = {"chunk_id": "laser_ko:p0622:002", "document_id": "laser_ko", "page_pdf": 622,
               "section_path": ["부록", "사양", "일반 사양"], "context_chunk_ids": ["laser_ko:p0622:002"],
               "text": "\n".join([
                   "[범위 근거: 원문 명시 (section_related_models)]", "[적용 모델: MFC-L2805DW] 행",
                   "[범위 근거: 문서 기본값 (document_default)]", "다른 행",
               ])}
        prompt = build_official_prompt("전력?", [ctx], ["MFC-L2805DW"], compact=True)
        self.assertIn("[범위 근거: 원문 명시 (section_related_models)]\n[적용 모델: MFC-L2805DW] 행", prompt)
        self.assertIn("[범위 근거: 문서 기본값 (document_default)]\n다른 행", prompt)
        self.assertIn("[근거 1] 레이저 PDF 622 사양 > 일반 사양", prompt)


if __name__ == "__main__":
    unittest.main()
