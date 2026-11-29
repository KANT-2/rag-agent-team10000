import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.official_pipeline import (_asks_for_current_router_password, _complete_alternative_citation,
                                    _direct_specification, _exact_value_chunk, _is_spec_question, _named_menu_procedure,
                                    _same_page_procedure, _scope_subject, _spec_label_text)
from brag import official_pipeline as _official  # noqa: E402

# 이 파일은 가짜 설명서 청크로 설명서·가이드 경로만 시험한다. 제품 브로슈어 스위치(2026-11-27부터 기본 켬)는 모듈 전체에서
# 끈다. 브로슈어는 tests/test_brochure_pipeline.py 가 가짜 브로슈어 파일로 따로 시험하고, 여기서 끄면 브로슈어 조각 파일이
# 없는 PC에서도 이 파일이 돈다(켜 두면 _contexts·_chunks 가 실제 data/processed/brochure_chunks.jsonl 을 읽는다).
_BROCHURE_OFF = patch.dict(_official.CONFIG["retrieval"], include_brochure_documents=False)


def setUpModule():
    _BROCHURE_OFF.start()


def tearDownModule():
    _BROCHURE_OFF.stop()


class PartialManualFactCitations(unittest.TestCase):
    def test_partial_tray_answer_cites_verified_note_and_other_answer(self):
        from brag.manual_facts import ManualFact
        from brag.tracing import Trace

        row = {"chunk_id": "inkjet_ko:p0040:001", "document_id": "inkjet_ko", "page_pdf": 40}
        note = {"chunk_id": "inkjet_ko:p0041:001", "document_id": "inkjet_ko", "page_pdf": 41}
        other = {"chunk_id": "inkjet_ko:p0042:001", "document_id": "inkjet_ko", "page_pdf": 42}
        sources = {c["chunk_id"]: c for c in (row, note, other)}
        fact = ManualFact({**row, "citation_chunk_ids": [row["chunk_id"], note["chunk_id"]]},
                          "80매", "최대 80매이며 큰 용지는 1매만 넣습니다.")
        question = "DCP-T830DW 다용도 용지함에 최대 몇 매 넣나요? 무선 연결 방법은 무엇인가요?"
        generated = {"status": "answered", "answer": "무선 메뉴를 사용하세요.",
                     "used_evidence": [2], "served_model": "offline"}
        with patch.dict(_official.CONFIG["retrieval"], structured_spec_context=True), \
                patch.dict(_official.CONFIG["grounding"], check=False), \
                patch.object(_official, "_base_chunks", return_value=[]), \
                patch.object(_official, "_chunks", return_value=(list(sources.values()), sources)), \
                patch.object(_official, "find_manual_fact", side_effect=[None, fact]), \
                patch.object(_official, "retrieve", return_value=[{"chunk_id": row["chunk_id"]}]), \
                patch.object(_official, "_contexts", return_value=[row, other]), \
                patch.object(_official, "_generate_grounded", return_value=generated):
            result = _official.answer({"question": question}, Trace())
        self.assertIn("1매", result["answer"])
        self.assertIn("무선 메뉴", result["answer"])
        self.assertEqual({c["pdf_page"] for c in result["citations"]}, {40, 41, 42})


class AdaptiveGeneration(unittest.TestCase):
    def setUp(self):
        self.model = "MFC-T930DW"
        self.contexts = [
            {"chunk_id": f"page-{index}", "applicable_models": [self.model]}
            for index in range(15)
        ]

    def test_single_spec_reuses_the_same_trace_for_full_context_fallback(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace

        question = "MFC-T930DW의 소비 전력은 얼마입니까?"
        models = [self.model]
        trace = Trace()
        final = {"status": "answered", "answer": "사양표의 값입니다.", "used_evidence": [12]}
        generator = Mock()
        generator.generate.side_effect = [
            {"status": "no_evidence", "used_evidence": []}, final,
        ]
        with patch.dict(op.CONFIG["generation"], context_profile="adaptive"), \
                patch.object(op, "_generator", return_value=generator):
            self.assertIs(op._generate_grounded(question, self.contexts, models, trace), final)
        first, second = generator.generate.call_args_list
        self.assertEqual(first.args, (question, self.contexts[:6], models, trace))
        self.assertEqual(second.args, (question, self.contexts, models, trace))

    def test_comparison_and_standard_profile_use_full_context_once(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace

        cases = [
            ("adaptive", "두 기종의 소비 전력을 비교해 주세요.", [self.model, "DCP-T730DW"]),
            ("adaptive", "소비 전력과 현재 설정값을 각각 알려 주세요.", [self.model]),
            ("standard", "소비 전력을 알려 주세요.", [self.model]),
        ]
        for profile, question, models in cases:
            with self.subTest(profile=profile, question=question):
                generator = Mock()
                trace = Trace()
                with patch.dict(op.CONFIG["generation"], context_profile=profile), \
                        patch.object(op, "_generator", return_value=generator):
                    op._generate_grounded(question, self.contexts, models, trace)
                generator.generate.assert_called_once_with(question, self.contexts, models, trace)


class BudgetGeneration(unittest.TestCase):
    def test_shared_feature_keeps_the_matching_pair_of_rows(self):
        from brag import official_pipeline as op

        model = "MFC-L2805DW"
        def row(cid, subsection, label, value):
            return {"chunk_id": cid, "document_id": "laser_ko", "chunk_type": "table_row",
                    "section_path": ["부록", "사양"], "subsection": subsection, "applicable_models": [model],
                    "cells": {"name": label, "value": value}}

        first = row("feature-a", "복사 사양", "인쇄 너비", "150 mm")
        sibling = row("feature-b", "복사 사양", "스캔 너비", "160 mm")
        competing = row("scanner", "스캐너 사양", "스캔 너비", "180 mm")
        sources = {row["chunk_id"]: row for row in (first, sibling, competing)}
        bundle = {**first, "context_chunk_ids": ["feature-a", "feature-b"]}
        with patch.object(op, "_family_limited_subtables", return_value={}):
            shared = "MFC-L2805DW에서 복사 인쇄 너비와 스캔 너비는 얼마인가요?"
            mixed = "MFC-L2805DW에서 복사 인쇄 너비와 일반 스캐너의 스캔 너비는 얼마인가요?"
            self.assertEqual(op._exclude_competing_spec_rows(shared, model, [bundle, competing], sources), [bundle])
            self.assertEqual(op._exclude_competing_spec_rows(mixed, model, [bundle, competing], sources),
                             [bundle, competing])
            self.assertEqual(op._exclude_competing_spec_rows(shared, model, [first, competing], sources),
                             [first, competing])

    def test_keeps_the_same_specification_from_the_other_manual(self):
        from brag import official_pipeline as op

        ink = "MFC-T930DW"
        laser = "MFC-L2805DW"
        question = f"{ink}와 {laser}에서 메모리 수신의 페이지 수는 어떻게 다릅니까?"
        contexts = [
            {"document_id": "inkjet_ko", "page_pdf": i, "section_title": "팩스 메모리 수신",
             "text": "팩스 메모리 수신의 설정입니다.", "applicable_models": [ink]}
            for i in range(10)
        ]
        row = {"chunk_type": "table_row", "section_path": ["부록", "사양"],
               "cells": {"col1": "메모리 수신", "col2": "최대 20매"}}
        contexts[0] = {**row, "document_id": "laser_ko", "page_pdf": 20, "subsection": "팩스 사양참고",
                       "text": "메모리 수신 | 최대 20매", "applicable_models": [laser]}
        contexts[9] = {**row, "document_id": "inkjet_ko", "page_pdf": 21, "subsection": "팩스 사양",
                       "text": "메모리 수신 | 최대 20매", "applicable_models": [ink]}
        other_section = {**contexts[9], "page_pdf": 22, "subsection": "복사 사양"}
        contexts.insert(8, other_section)
        selected = op._budget_context_indices(question, contexts, [ink, laser])
        self.assertEqual(len(selected), 8)
        self.assertIn(10, selected)
        self.assertNotIn(8, selected)

    def test_keeps_a_relevant_section_lead_and_remaps_its_citation(self):
        from brag import official_pipeline as op
        from brag.tracing import Trace

        model = "DCP-T835DW"
        section = "용지의 양면에 복사"
        contexts = [
            {"section_title": "용지 넣기", "page_pdf": 300 + i, "document_id": "inkjet_ko",
             "text": "용지 크기를 확인합니다.", "applicable_models": [model]}
            for i in range(9)
        ]
        contexts[3] = {**contexts[3], "section_title": section, "section_path": ["복사", section], "page_pdf": 153}
        contexts.append({**contexts[3], "page_pdf": 152, "text": "양면 복사에는 A4, A5 일반 용지를 사용합니다."})
        question = f"{model}의 양면 복사에 허용되는 용지 크기는 무엇인가요?"

        def generate(_, selected, __, ___):
            self.assertLess(len(selected), len(contexts))
            self.assertIn(contexts[-1], selected)
            return {"status": "answered", "used_evidence": [selected.index(contexts[-1]) + 1]}

        generator = Mock()
        generator.generate.side_effect = generate
        # 이 테스트는 절 선행 페이지 선택과 인용 번호 변환만 확인한다.
        # 실제 데이터 파일이 필요한 쪽 확장·프롬프트 편집·브로슈어 각주 단계는 격리한다.
        with patch.dict(op.CONFIG["generation"], context_profile="budget"), \
                patch.dict(op.CONFIG["retrieval"], context_prune_from_rank=0, context_match_chars=0,
                           context_group_tail_chars=0, context_budget_extra=0), \
                patch.object(op, "_render_options", return_value=op.DEFAULT_RENDER), \
                patch.object(op, "_use_brochures", return_value=False), \
                patch.object(op, "_generator", return_value=generator):
            result = op._generate_grounded(question, contexts, [model], Trace())
        self.assertEqual(result["used_evidence"], [10])
        self.assertEqual(generator.generate.call_count, 1)


class OfficialSpecRetrieval(unittest.TestCase):
    def test_uses_the_other_models_variant_only_for_the_same_section(self):
        from brag import official_pipeline as op

        model = "MFC-L2805DW"
        anchor = {"chunk_type": "text", "models_source": "model_group", "section_path": ["설정", "알림"],
                  "subsection": "", "applicable_models": ["MFC-L2885DW"]}
        requested = {**anchor, "applicable_models": [model]}
        unrelated = {**requested, "section_path": ["설정", "출력"]}
        common = {**requested, "models_source": "section_related_models"}
        self.assertIs(op._same_page_model_variant(anchor, [common, unrelated, requested], model), requested)
        self.assertIsNone(op._same_page_model_variant(anchor, [common, unrelated], model))
        self.assertIsNone(op._same_page_model_variant(requested, [anchor], model))

    def test_guide_steps_are_left_to_the_guide_variant_logic(self):
        # 가이드 13단계: MFC 조각을 같은 쪽 DCP 조각으로 바꾸면 앞쪽(6쪽)의 1단계가 빠졌다(병합 점검).
        from brag import official_pipeline as op

        model = "DCP-T835DW"
        anchor = {"document_id": "inkjet_qsg_ko", "chunk_type": "text", "models_source": "model_group",
                  "section_path": ["무선 설정", "13"], "subsection": "", "applicable_models": ["MFC-T930DW"]}
        requested = {**anchor, "applicable_models": [model]}
        self.assertIsNone(op._same_page_model_variant(anchor, [requested], model))
        manual = {**anchor, "document_id": "inkjet_ko"}
        self.assertIs(op._same_page_model_variant(manual, [{**manual, "applicable_models": [model]}], model)["document_id"],
                      "inkjet_ko")

    def test_top_keyword_result_must_explicitly_give_the_requested_default(self):
        from brag import official_pipeline as op

        subject = {"chunk_id": "setting", "chunk_type": "text", "applicable_models": ["MFC-T930DW"],
                   "text": "알림 설정\n기본 설정은 [설정]입니다."}
        hits = [{"chunk_id": "setting"}]
        question = "MFC-T930DW의 출고 시 알림은 켜져 있나요?"
        self.assertIs(op._keyword_default_setting(question, ["MFC-T930DW"], hits, {"setting": subject}), subject)
        for probe, model, text in (
            ("알림을 어떻게 변경하나요?", "MFC-T930DW", subject["text"]),
            (question, "DCP-T830DW", subject["text"]),
            (question, "MFC-T930DW", "알림 선택 메뉴를 누릅니다."),
        ):
            self.assertIsNone(op._keyword_default_setting(probe, [model], hits, {"setting": {**subject, "text": text}}))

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

    def test_same_page_procedure_prefers_the_first_matching_models_steps(self):
        info = {"chunk_type": "text", "section_path": ["부록", "품질 개선"]}
        other = {**info, "chunk_id": "0", "applicable_models": ["기종 B"], "text": "1. 설정\n2. 시작"}
        overview = {**info, "chunk_id": "1", "applicable_models": ["기종 A"], "text": "청소 안내"}
        main = {**overview, "chunk_id": "2", "text": "1. 메뉴\n2. 강도 선택\n3. 시작"}
        special = {**overview, "chunk_id": "3", "text": "1. 특수 설정\n2. 시작"}
        page = [other, overview, main, special]
        self.assertEqual(_same_page_procedure(overview, page, "기종 A"), main)
        self.assertEqual(_same_page_procedure(special, page, "기종 A"), main)
        self.assertIsNone(_same_page_procedure(main, page, "기종 A"))

    def test_exact_values_keep_the_matching_model_note(self):
        chunks = [
            {"chunk_id": "a", "text": "0.0.0.0인 경우 5분 기다립니다.", "applicable_models": ["기종 B"]},
            {"chunk_id": "b", "text": "10.0.0.0인 경우 메뉴를 엽니다.", "applicable_models": ["기종 A"]},
            {"chunk_id": "c", "text": "0.0.0.0인 경우 1분 기다립니다.", "applicable_models": ["기종 A"]},
        ]
        self.assertEqual(_exact_value_chunk(chunks, {"0.0.0.0"}, ["기종 A"]), "c")
        self.assertIsNone(_exact_value_chunk(chunks, {"0.0.0"}, ["기종 A"]))

    def test_named_menu_procedure_requires_a_matching_model_and_unique_page(self):
        from unittest.mock import patch

        title = ("원고", "스캔", "유형", "변경")
        procedure = {"document_id": "laser_ko", "page_pdf": 10, "applicable_models": ["기종 A"],
                     "text": "1. [설정] > [스캔] > [원고 유형]\n2. 유형을 선택합니다."}
        question = "원고 스캔 종류를 변경하려면 어느 메뉴 순서로 들어가나요?"
        with patch("brag.official_pipeline._procedure_index", return_value=[(title, procedure)]):
            self.assertEqual(_named_menu_procedure(question, "기종 A"), procedure)
            self.assertIsNone(_named_menu_procedure(question, "기종 B"))
            self.assertIsNone(_named_menu_procedure("스캔 설정 메뉴 순서는 무엇인가요?", "기종 A"))
            self.assertIsNone(_named_menu_procedure(f"{question} 그리고 메모리 용량은 얼마인가요?", "기종 A"))
        other = {**procedure, "page_pdf": 11}
        with patch("brag.official_pipeline._procedure_index", return_value=[(title, procedure), (title, other)]):
            self.assertIsNone(_named_menu_procedure(question, "기종 A"))

    def test_alternative_citation_requires_a_supported_explicit_denial(self):
        subject = _scope_subject("다용도 용지함에 용지 적재", "다용도 용지함이 있나요")
        self.assertEqual(subject, "다용도 용지함")
        pair = {"primary": "original", "alternative": "fallback", "subject": subject}
        contexts = [{"chunk_id": "original"}, {"chunk_id": "fallback"}]
        self.assertEqual(_complete_alternative_citation(contexts, [2], "다용도 용지함이 없습니다.", pair), [2, 1])
        self.assertEqual(_complete_alternative_citation(contexts, [2], "다용도 용지함이 지원되지 않습니다.", pair), [2, 1])
        self.assertEqual(_complete_alternative_citation(contexts, [2], "다용도 용지함이 없지는 않습니다.", pair), [2])
        self.assertEqual(_complete_alternative_citation(contexts, [2], "다용도 용지함이 장착됩니다.", pair), [2])
        self.assertEqual(_complete_alternative_citation(contexts[1:], [1], "다용도 용지함이 없습니다.", pair), [1])

    def test_a_direct_specification_must_match_an_unambiguous_table(self):
        context = {"chunk_type": "table_row", "applicable_models": ["기종 A"],
                   "cells": {"label": "인쇄 방법", "blank": "", "value": "전자사진 레이저 프린터"}}
        question = "기종 A의 인쇄 방법은 무엇입니까?"
        self.assertEqual(_direct_specification(question, "기종 A", [context]),
                         (1, "인쇄 방법", "전자사진 레이저 프린터"))
        self.assertIsNone(_direct_specification(question, "기종 B", [context]))
        self.assertIsNone(_direct_specification("인쇄 방법을 어떻게 설정하나요?", "기종 A", [context]))
        conflict = {**context, "cells": {"label": "인쇄 방법", "value": "잉크젯 프린터"}}
        self.assertIsNone(_direct_specification(question, "기종 A", [context, conflict]))


class OfficialAnswerRouting(unittest.TestCase):
    """대상 모델이 없고 범위 밖·미등록 모델명만 있으면 검색 없이 거부한다(생성 호출은 사용량 기록용으로 1회)."""

    def _run(self, text):
        from unittest import mock

        from brag import official_pipeline as op
        from brag.tracing import Trace

        fake = mock.Mock()
        fake.generate.return_value = {"status": "answered", "answer": "근거 없이 쓰인 모델 사양",
                                      "used_evidence": [], "served_model": "gpt-6-luna"}
        with mock.patch.object(op, "_generator", return_value=fake), \
                mock.patch.object(op, "retrieve", return_value=[]) as retrieve:
            out = op.answer({"question": text}, Trace())
        return out, retrieve, fake

    def test_current_router_password_is_refused_before_retrieval(self):
        result, retrieve, generator = self._run("MFC-L2885DW에 연결된 공유기의 현재 무선 비밀번호 값은 무엇인가요?")
        self.assertEqual(result["status"], "no_evidence")
        self.assertEqual(result["citations"], [])
        retrieve.assert_not_called()
        generator.generate.assert_called_once()
        self.assertFalse(_asks_for_current_router_password("공유기의 현재 무선 비밀번호를 어디에서 확인하나요?"))
        self.assertFalse(_asks_for_current_router_password("공유기의 기본 무선 비밀번호는 무엇인가요?"))

    def test_current_device_ip_is_refused_without_manual_citations(self):
        for text in (
            "지금 프린터에 설정된 IP 주소는 몇 번인가요?",
            "현재 연결된 복합기의 IPv6 주소를 숫자만 알려 주세요.",
            "프린터에 배정된 실제 IPv4 주소 값은 무엇인가요?",
            "내 DCP-T830DW에 지금 잡힌 아이피가 뭐죠?",
        ):
            with self.subTest(text=text):
                result, retrieve, generator = self._run(text)
                self.assertEqual(result["status"], "no_evidence")
                self.assertEqual(result["citations"], [])
                self.assertIn("실제 IP 주소", result["answer"])
                retrieve.assert_not_called()
                generator.generate.assert_called_once()

    def test_ip_manual_guidance_and_compound_questions_still_search(self):
        for text in (
            "지금 IP 주소를 메뉴 어디에서 확인하나요?",
            "공장 초기 IP 주소는 무엇인가요?",
            "현재 IP가 0.0.0.0이면 어떻게 하나요?",
            "DHCP로 할당한 초기 IP 주소 예시는 무엇인가요?",
            "현재 무선 연결 방법과 임시 IP 주소를 알려 주세요.",
            "무게는? 그리고 현재 IP는 뭔가요?",
        ):
            with self.subTest(text=text):
                _, retrieve, _ = self._run(text)
                retrieve.assert_called_once()

    def test_unknown_model_only_abstains_without_retrieval(self):
        for text in ["MFC-J4540DW의 무게는?", "DCP-T830DWXL의 무게는?", "HL-L2350DW 무게는?"]:
            out, retrieve, fake = self._run(text)
            self.assertEqual(out["status"], "no_evidence", text)
            self.assertIn("포함되지 않습니다", out["answer"])
            self.assertEqual(out["citations"], [])
            retrieve.assert_not_called()
            fake.generate.assert_called_once()

    def test_unknown_model_does_not_short_circuit_another_request(self):
        _, retrieve, _ = self._run("미등록 DCP-T830DWXL의 무게는 얼마인가요? 용지 종류 설정 방법도 알려 주세요.")
        retrieve.assert_called_once()

    def test_verified_later_part_keeps_its_answer_and_only_unresolved_part_is_generated(self):
        from unittest.mock import Mock, patch

        from brag import official_pipeline as op
        from brag.tracing import Trace

        row = {
            "chunk_id": "laser_ko:p0623:008", "document_id": "laser_ko", "page_pdf": 623,
            "chunk_type": "table_row", "subsection": "일반 사양",
            "cells": {"col1": "중량(비품 포함)", "col2": "10.1 kg"}, "applicable_models": ["HL-L2464DW"],
            "text": "중량(비품 포함) | 10.1 kg",
        }
        generator = Mock()
        generator.generate.return_value = {
            "status": "no_evidence", "answer": "제공된 설명서에서 해당 정보를 확인할 수 없습니다.",
            "unavailable_items": ["포장 상태의 현재 무게는 확인할 수 없습니다."],
            "used_evidence": [], "served_model": "gpt-6-luna",
        }
        question = "HL-L2464DW를 포장한 상자의 현재 총중량은 얼마인가요? 비품을 포함한 본체 중량도 알려 주세요."
        with patch.object(op, "_chunks", return_value=([row], {row["chunk_id"]: row})), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": row["chunk_id"]}]), \
                patch.object(op, "_contexts", return_value=[row]), \
                patch.object(op, "_generator", return_value=generator):
            result = op.answer({"question": question}, Trace())
        self.assertEqual(result["status"], "answered")
        self.assertIn("10.1 kg", result["answer"])
        self.assertIn("포장 상태의 현재 무게는 확인할 수 없습니다.", result["answer"])
        self.assertEqual([citation["pdf_page"] for citation in result["citations"]], [623])
        self.assertEqual(generator.generate.call_args.args[0], question.split("?")[0] + "?")

    def test_question_without_model_still_searches(self):
        _, retrieve, _ = self._run("잉크젯 복합기의 무게는 얼마인가요?")
        retrieve.assert_called_once()

    def test_spec_unit_phrases_still_search(self):
        for text in ["MFC 1200 dpi 해상도는?", "HL 600 DPI 인쇄가 되나요?"]:
            with self.subTest(text=text):
                _, retrieve, _ = self._run(text)
                retrieve.assert_called_once()

    def test_verified_fact_adds_its_source_before_the_hybrid_candidates(self):
        from unittest.mock import Mock, patch

        from brag import official_pipeline as op
        from brag.tracing import Trace

        alternate = {"chunk_id": "wireless", "document_id": "inkjet_ko", "page_pdf": 1,
                     "chunk_type": "text", "text": "무선 설정"}
        wired = {"chunk_id": "wired", "document_id": "inkjet_ko", "page_pdf": 5, "page_label": "5",
                 "chunk_type": "table_row", "text": "인터페이스 사양\nLAN | 범주 5",
                 "title": "설명서", "section_path": ["부록", "사양"], "subsection": "인터페이스 사양",
                 "cells": {"col1": "LAN", "col2": "범주 5"}, "models_source": "table_cell_models",
                 "applicable_models": ["DCP-T830DW"], "source_url": "https://example.invalid/manual"}
        chunks = [alternate, wired]
        by_id = {c["chunk_id"]: c for c in chunks}
        bm25 = Mock()
        bm25.search.return_value = [{"chunk_id": "wireless", "rank": 1}]
        vector = Mock()
        vector.search_many.side_effect = lambda queries, **kwargs: [[] for _ in queries]
        generator = Mock()
        generator.generate.return_value = {"status": "no_evidence", "answer": "확인할 수 없습니다.",
                                           "used_evidence": [], "served_model": "gpt-6-luna"}
        config = {**op.CONFIG["retrieval"], "structured_spec_context": True}
        trace = Trace()
        with patch.dict(op.CONFIG, retrieval=config), patch.object(op, "_chunks", return_value=(chunks, by_id)), \
                patch.object(op, "_bm25", return_value=bm25), patch.object(op, "_vector", return_value=vector), \
                patch.object(op, "_spec_label_weight", return_value=0), patch.object(op, "_generator", return_value=generator):
            out = op.answer({"question": "DCP-T730DW를 랜선으로 공유기에 연결할 수 있나요?"}, trace)
        self.assertEqual(trace.retrieval["answer_route"], "manual_fact")
        self.assertEqual([r["chunk_id"] for r in trace.retrieval["final_ranking"]], ["wired", "wireless"])
        self.assertEqual(out["status"], "answered")
        self.assertIn("지원하지 않습니다", out["answer"])
        self.assertEqual(out["citations"][0]["pdf_page"], 5)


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
        # 이 테스트는 임베딩 호출 횟수만 본다. 가이드 조각 파일이 없는 PC에서도 돌도록 가이드 검색을 끄고,
        # 끈 상태로 만든 색인이 다른 테스트에 남지 않게 앞뒤로 캐시를 비운다.
        cached = [getattr(op, name) for name in (
            "_main_chunks", "_companion_chunks", "_brochure_chunks", "_chunks", "_bm25", "_bm25_all", "_page_index",
            "_spec_bm25", "_spec_bm25_all", "_section_bm25", "_question_bm25", "_procedure_index",
            "_spec_row_label_patterns", "_brochure_drop_ids")]
        for item in cached:
            item.cache_clear()
        try:
            with mock.patch.dict(op.CONFIG["retrieval"], include_companion_documents=False), \
                    mock.patch.object(op, "_vector", return_value=fake):
                trace = Trace()
                op.retrieve(question, detect_models(question), trace)
        finally:
            for item in cached:
                item.cache_clear()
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
            ('{"context_k": 99}', "final_k"),
            ('{"context_mode": "wide"}', "context_mode"),
            ('{"context_k": true}', "context_k"),
        ]
        for value, message in cases:
            with self.subTest(value=value):
                out = self._import_with(value)
                self.assertNotEqual(out.returncode, 0, out.stdout)
                self.assertIn(message, out.stderr)


class EmbeddingFallback(unittest.TestCase):
    def test_transient_embedding_failure_uses_bm25_with_bounded_time(self):
        import time
        from unittest.mock import Mock, patch

        from brag import official_pipeline as op
        from brag.models import detect_models
        from brag.tracing import RetrievalError, RetryableError, Trace

        chunk = {"chunk_id": "entry", "document_id": "laser_ko", "page_pdf": 1,
                 "chunk_type": "text", "text": "제어판에서 절전 기능을 설정합니다."}
        by_id = {"entry": chunk}
        bm25 = Mock()
        bm25.search.return_value = [{"chunk_id": "entry", "rank": 1}]
        vector = Mock()
        vector.search_many.side_effect = RetryableError("temporary", stage="retrieval")
        question = "MFC-L2805DW에서 절전 기능을 설정하는 방법은?"
        models = detect_models(question)
        with patch.object(op, "_chunks", return_value=([chunk], by_id)), \
                patch.object(op, "_bm25", return_value=bm25), \
                patch.object(op, "_vector", return_value=vector), \
                patch.object(op, "_spec_label_weight", return_value=0), \
                patch.object(time, "monotonic", return_value=10):
            trace = Trace(deadline=14)
            ranking = op.retrieve(question, models, trace)
            self.assertEqual([row["chunk_id"] for row in ranking], ["entry"])
            self.assertTrue(trace.retrieval["vector_fallback"])
            encoder = vector.search_many.call_args.kwargs["encode_queries"]
            self.assertEqual(encoder.keywords, {"timeout": 4})

            bm25.search.return_value = []
            with self.assertRaises(RetryableError):
                op.retrieve(question, models, Trace(deadline=14))

            vector.search_many.side_effect = RetrievalError("bad configuration")
            with self.assertRaises(RetrievalError):
                op.retrieve(question, models, Trace(deadline=14))


class ControlPanelProcedureRetrieval(unittest.TestCase):
    def test_error_remedy_links_to_matching_model_steps(self):
        from unittest.mock import Mock, patch

        from brag import official_pipeline as op
        from brag.models import detect_models
        from brag.tracing import Trace

        common = {"document_id": "laser_ko", "applicable_models": ["DCP-L2640DW"]}
        source = {**common, "chunk_id": "notice", "page_pdf": 1, "chunk_type": "table_row",
                  "text": "원인과 조치", "cells": {"오류 메시지": "[유지 보수]", "조치": "용지 사용 카운터를 초기화하십시오."}}
        procedure = {**common, "chunk_id": "steps", "page_pdf": 21, "chunk_type": "text",
                     "text": "1. 카운터를 선택합니다.\n2. 확인을 누릅니다."}
        other = {**procedure, "chunk_id": "other", "page_pdf": 20, "applicable_models": ["MFC-L2885DW"]}
        by_id = {chunk["chunk_id"]: chunk for chunk in (source, procedure, other)}
        bm25 = Mock()
        bm25.search.return_value = [{"chunk_id": "notice", "rank": 1}]
        vector = Mock()
        vector.search_many.side_effect = lambda queries, **kwargs: [[] for _ in queries]
        title = ("용지", "카운터", "초기화")
        with patch.object(op, "_chunks", return_value=(list(by_id.values()), by_id)), \
                patch.object(op, "_bm25", return_value=bm25), \
                patch.object(op, "_vector", return_value=vector), \
                patch.object(op, "_spec_label_weight", return_value=0), \
                patch.object(op, "_procedure_index", return_value=[(title, other), (title, procedure)]):
            question = "DCP-L2640DW에서 [유지 보수] 메시지가 뜨면 어떻게 조치합니까?"
            trace = Trace()
            ranked = op.retrieve(question, detect_models(question), trace)
            self.assertEqual([r["chunk_id"] for r in ranked], ["notice", "steps"])
            self.assertEqual(trace.retrieval["related_procedure_ids"], ["steps"])

    def test_prioritizes_numbered_instructions_for_the_requested_model(self):
        from unittest.mock import Mock, patch

        from brag import official_pipeline as op
        from brag.models import detect_models
        from brag.tracing import Trace

        document = {"document_id": "laser_ko", "applicable_models": ["MFC-L2805DW"]}
        chunks = [
            {**document, "chunk_id": "table", "page_pdf": 1, "chunk_type": "table_row",
             "text": "[자동 절전 설정] | 이 메뉴에서 절전 시간을 변경합니다."},
            {**document, "chunk_id": "other-model", "page_pdf": 2, "chunk_type": "text",
             "text": "1. [자동 절전 설정]을 선택합니다.\n2. 확인을 누릅니다.",
             "applicable_models": ["MFC-L2885DW"]},
            {**document, "chunk_id": "steps", "page_pdf": 3, "chunk_type": "text",
             "text": "1. [자동  절전 설정]을 선택합니다.\n2. 원하는 시간을 선택해 확인을 누릅니다."},
        ]
        by_id = {c["chunk_id"]: c for c in chunks}
        bm25 = Mock()
        bm25.search.return_value = [{"chunk_id": c["chunk_id"], "rank": rank}
                                   for rank, c in enumerate(chunks, 1)]
        vector = Mock()
        vector.search_many.side_effect = lambda queries, **kwargs: [[] for _ in queries]
        cfg = {**op.CONFIG["retrieval"], "procedure_step_boost": 0.25}
        with patch.object(op, "_chunks", return_value=(chunks, by_id)), \
                patch.object(op, "_bm25", return_value=bm25), \
                patch.object(op, "_vector", return_value=vector), \
                patch.object(op, "_spec_label_weight", return_value=0), \
                patch.dict(op.CONFIG, retrieval=cfg):
            question = "MFC-L2805DW에서 [자동 절전 설정]을 어떻게 변경합니까?"
            ranking = op.retrieve(question, detect_models(question), Trace())
            self.assertEqual([r["chunk_id"] for r in ranking], ["steps", "table", "other-model"])

            question = "MFC-L2805DW는 [자동 절전 설정]을 지원합니까?"
            ranking = op.retrieve(question, detect_models(question), Trace())
            self.assertEqual([r["chunk_id"] for r in ranking], ["table", "other-model", "steps"])


class RefusedSpecificationRow(unittest.TestCase):
    """생성 모델이 거부한 단일 사양 질문을 사양표 행 하나와 정확히 맞을 때만 구제한다 (값은 시험용 가짜 수치)."""

    MODEL = "MFC-L2805DW"
    ALL = ["HL-L2464DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]

    def row(self, number, cells, models=None, page=622, section=("부록", "사양"), notes=(),
            subsection="일반 사양", source="document_default"):
        return {
            "chunk_id": f"laser_ko:p{page:04d}:{number:03d}", "document_id": "laser_ko", "page_pdf": page,
            "chunk_type": "table_row", "section_path": list(section), "subsection": subsection,
            "applicable_models": list(models or self.ALL), "models_source": source,
            "cells": {f"col{i}": cell for i, cell in enumerate(cells, 1)},
            "text": "\n".join([f"사양 > {subsection}", " | ".join(cells), *notes]),
        }

    def note(self, number, text, page=625, subsection="팩스 사양"):
        return {
            "chunk_id": f"laser_ko:p{page:04d}:{number:03d}", "document_id": "laser_ko", "page_pdf": page,
            "chunk_type": "text", "section_path": ["부록", "사양"], "subsection": subsection,
            "applicable_models": list(self.ALL), "models_source": "document_default",
            "text": f"사양 > {subsection}\n{text}",
        }

    def find(self, question, rows, model=None, pages=None):
        from brag import official_pipeline as op
        from brag.context_builder import PageIndex

        pages = pages or dict.fromkeys(r["page_pdf"] for r in rows)
        contexts = [{"document_id": "laser_ko", "page_pdf": page} for page in pages]
        with patch.object(op, "_page_index", return_value=PageIndex(rows)), \
                patch.object(op, "_spec_row_label_patterns", return_value=()):
            return op._refused_spec_row(question, model or self.MODEL, contexts)

    def rows(self):
        return [
            self.row(1, ["프린터 유형", "레이저"]),
            self.row(2, ["소비 전력 (평균)", "피크", "약 111 W"]),
            self.row(3, ["소비 전력 (평균)", "인쇄 2",
                         "• (HL-L2464DW/DCP-L2605DW) 25 °C에서 약 33 W • (DCP-L2640DW/MFC-L2805DW) 25 °C에서 약 44 W"],
                     source="unresolved"),
            self.row(4, ["소비 전력 (평균)", "인쇄 (저소음 모드) 2", "25 °C에서 약 22 W"],
                     notes=["주2) 시험용 각주."]),
        ]

    def test_restores_the_row_named_by_the_question(self):
        self.assertEqual(self.find("MFC-L2805DW의 피크 소비 전력은 얼마입니까?", self.rows()),
                         (1, "소비 전력 (평균) 피크", "약 111 W", [], "laser_ko:p0622:002"))
        self.assertEqual(self.find("MFC-L2805DW의 피크 전력 소비 전력은 얼마입니까?", self.rows()),   # 겹쳐 말한 질문
                         (1, "소비 전력 (평균) 피크", "약 111 W", [], "laser_ko:p0622:002"))

    def test_picks_this_model_from_a_per_model_value_list(self):
        self.assertEqual(self.find("MFC-L2805DW로 인쇄할 때 소비 전력은 얼마입니까?", self.rows()),
                         (1, "소비 전력 (평균) 인쇄", "25 °C에서 약 44 W", [], "laser_ko:p0622:003"))

    def test_prefers_the_row_whose_parenthesized_condition_is_asked(self):
        self.assertEqual(self.find("MFC-L2805DW에서 저소음 모드로 인쇄할 때 소비 전력은 얼마입니까?", self.rows()),
                         (1, "소비 전력 (평균) 인쇄 (저소음 모드)", "25 °C에서 약 22 W", ["주2) 시험용 각주."],
                          "laser_ko:p0622:004"))

    def test_leaves_refusal_when_the_question_adds_an_unlisted_condition(self):
        self.assertIsNone(self.find("MFC-L2805DW의 팩스 수신 중 피크 소비 전력은 얼마입니까?", self.rows()))
        self.assertIsNone(self.find("MFC-L2805DW의 누적 소비 전력은 얼마입니까?", self.rows()))

    def test_leaves_refusal_for_unlisted_temperature_maximum_or_negated_condition(self):
        for question in (
            "MFC-L2805DW의 40도에서 저소음 인쇄 소비 전력은?",
            "MFC-L2805DW의 40℃에서 저소음 인쇄 소비 전력은?",
            "MFC-L2805DW의 최대 피크 소비 전력은?",
            "MFC-L2805DW의 피크 소비 전력이 없는 경우는?",
        ):
            with self.subTest(question=question):
                self.assertIsNone(self.find(question, self.rows()))

    def test_footnote_number_in_a_label_is_not_a_required_word(self):
        # B안 병합 점검: 각주 번호(주2)가 행 이름 가운데·한글 뒤에 붙으면 필수 단어가 되어 질문한 행이 빠졌다.
        glued = [self.row(1, ["소비 전력2", "인쇄", "약 44 W"], notes=["주2) 시험용 각주."])]
        self.assertEqual(self.find("MFC-L2805DW의 인쇄 소비 전력은 얼마입니까?", glued),
                         (1, "소비 전력 인쇄", "약 44 W", ["주2) 시험용 각주."], "laser_ko:p0622:001"))
        middle = [self.row(1, ["용지함 2 (MFC-L2805DW)", "최대 용지용량", "최대 80매"], notes=["주2) 시험용 각주."])]
        self.assertEqual(self.find("MFC-L2805DW 용지함의 최대 용지용량은 얼마입니까?", middle)[2], "최대 80매")
        # 그 행에 같은 번호의 각주가 없으면 숫자는 행 이름(용지함 2)으로 남는다.
        tray = [self.row(1, ["용지함 2 용량", "123매"], notes=["주1) 시험용 각주."])]
        self.assertIsNone(self.find("MFC-L2805DW 용지함의 용량은 얼마입니까?", tray))
        self.assertEqual(self.find("MFC-L2805DW 용지함 2의 용량은 얼마입니까?", tray)[2], "123매")

    def test_footnote_row_does_not_lose_to_a_broader_row(self):
        # 실제 행 inkjet_ko:p0459:010/013 모양: 다용도 용지함 질문에 표준 용지함 값(150매)을 답하면 안 된다.
        rows = [self.row(1, ["용지 입력", "용지함", "최대 용지용량", "최대 150매"]),
                self.row(2, ["용지 입력", "다용도 용지함 2 (MFC-L2805DW)", "최대 용지용량 3", "최대 80매"],
                         notes=["주2) 시험용 각주.", "주3) 시험용 각주."])]
        found = self.find("MFC-L2805DW의 용지 입력 다용도용지함 최대 용지용량은 얼마입니까?", rows)
        self.assertNotEqual(found and found[2], "최대 150매")

    def test_does_not_use_the_capacity_of_a_different_tray(self):
        rows = [self.row(1, ["용지함 1", "용량", "250매"]), self.row(2, ["용지함 22 용량", "150매"])]
        question = "MFC-L2805DW 용지함 2의 용량은 얼마입니까?"
        self.assertIsNone(self.find(question, rows))
        rows.append(self.row(3, ["용지함 2 용량", "123매"]))
        self.assertEqual(self.find(question, rows), (1, "용지함 2 용량", "123매", [], "laser_ko:p0622:003"))

    def test_restoration_cites_the_source_row_even_if_the_model_saw_a_neighbor(self):
        from brag import official_pipeline as op
        from brag.context_builder import PageIndex
        from brag.tracing import Trace

        rows = self.rows()
        source, neighbor = rows[1:3]
        ids = {row["chunk_id"]: row for row in rows}
        trace = Trace(retrieval={})
        generated = dict(status="no_evidence", answer="확인할 수 없습니다.",
                         used_evidence=[], served_model="gpt-6-luna")
        checker = Mock()   # spec_row_first 의 짧은 확인 호출도 확인하지 않은 경우(일반 경로 → 거부 → 행 구제)
        checker.generate.return_value = dict(generated, issues=[])
        with patch.object(op, "_chunks", return_value=(rows, ids)), \
                patch.object(op, "_page_index", return_value=PageIndex(rows)), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": neighbor["chunk_id"]}]), \
                patch.object(op, "_contexts", return_value=[neighbor]), \
                patch.object(op, "_generator", return_value=checker), \
                patch.object(op, "_generate_grounded", return_value=generated):
            result = op.answer({"question": "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"}, trace)

        self.assertEqual(result["status"], "answered")
        self.assertIn("약 111 W", result["answer"])
        self.assertEqual([citation["chunk_id"] for citation in result["citations"]], [source["chunk_id"]])
        self.assertEqual(trace.retrieval["final_context_ids"], [neighbor["chunk_id"]])
        self.assertEqual(trace.retrieval["restored_spec_chunk_id"], source["chunk_id"])

    def test_spec_row_first_answer_cites_only_the_checked_row(self):
        from brag import official_pipeline as op
        from brag.context_builder import PageIndex
        from brag.tracing import Trace

        rows = self.rows()
        source, neighbor = rows[1:3]
        ids = {row["chunk_id"]: row for row in rows}
        trace = Trace(retrieval={})
        checker = Mock()
        checker.generate.return_value = dict(status="answered", answer="MFC-L2805DW의 피크 소비 전력은 약 111 W입니다.",
                                             used_evidence=[1], served_model="gpt-6-luna", issues=[])
        grounded = Mock()
        with patch.dict(op.CONFIG["generation"], {"spec_row_first": True}), \
                patch.object(op, "_chunks", return_value=(rows, ids)), \
                patch.object(op, "_page_index", return_value=PageIndex(rows)), \
                patch.object(op, "retrieve", return_value=[{"chunk_id": neighbor["chunk_id"]}]), \
                patch.object(op, "_contexts", return_value=[neighbor]), \
                patch.object(op, "_generator", return_value=checker), \
                patch.object(op, "_generate_grounded", grounded):
            result = op.answer({"question": "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"}, trace)

        grounded.assert_not_called()
        sent = checker.generate.call_args.args[1]
        self.assertEqual([context["chunk_id"] for context in sent], [source["chunk_id"]])
        self.assertEqual(result["status"], "answered")
        self.assertEqual([citation["chunk_id"] for citation in result["citations"]], [source["chunk_id"]])
        self.assertEqual(trace.retrieval["answer_route"], "spec_row_first")

    def test_condition_words_must_match_the_row(self):
        # 리뷰 반례: '최대'를 일반어로 버리면 평균 인쇄 행의 값을 최대 인쇄 소비 전력으로 답했다.
        self.assertIsNone(self.find("MFC-L2805DW의 최대 인쇄 소비 전력은 얼마입니까?", self.rows()))
        self.assertIsNone(self.find("MFC-L2805DW의 인쇄 소비 전력은 최대 얼마입니까?", self.rows()))
        self.assertEqual(self.find("MFC-L2805DW의 평균 인쇄 소비 전력은 얼마입니까?", self.rows()),
                         (1, "소비 전력 (평균) 인쇄", "25 °C에서 약 44 W", [], "laser_ko:p0622:003"))

    def test_condition_word_stated_by_the_value_matches(self):
        stated = [self.row(1, ["용지함 용량", "최대 55매"], subsection="인쇄 용지 사양")]
        plain = [self.row(1, ["용지함 용량", "55매"], subsection="인쇄 용지 사양")]
        question = "MFC-L2805DW의 용지함 용량은 최대 얼마입니까?"
        self.assertEqual(self.find(question, stated), (1, "용지함 용량", "최대 55매", [], "laser_ko:p0622:001"))
        self.assertIsNone(self.find(question, plain))

    def test_condition_in_another_models_value_is_not_used(self):
        rows = [self.row(1, ["용지함 용량", "• (HL-L2464DW) 최대 150매 • (MFC-L2805DW) 55매"])]
        question = "MFC-L2805DW의 용지함 용량은 최대 얼마입니까?"
        self.assertIsNone(self.find(question, rows))

    def test_named_mode_matches_the_row_named_after_it(self):
        rows = self.rows() + [self.row(1, ["소비 전력 (평균)", "절전 2", "약 5.5 W"], page=623),
                              self.row(2, ["소비 전력 (평균)", "최대 절전 2", "약 0.5 W"], page=623)]
        self.assertEqual(self.find("MFC-L2805DW의 절전 모드 소비 전력은 얼마입니까?", rows),
                         (2, "소비 전력 (평균) 절전", "약 5.5 W", [], "laser_ko:p0623:001"))
        self.assertEqual(self.find("MFC-L2805DW의 최대 절전 모드 소비 전력은 얼마입니까?", rows),
                         (2, "소비 전력 (평균) 최대 절전", "약 0.5 W", [], "laser_ko:p0623:002"))
        self.assertIsNone(self.find("MFC-L2805DW의 최대 소비 전력은 얼마입니까?", rows))

    def test_leaves_refusal_for_other_models_procedures_and_non_spec_tables(self):
        question = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"
        only_other = [self.row(2, ["소비 전력 (평균)", "피크", "약 111 W"], models=["HL-L2464DW"])]
        self.assertIsNone(self.find(question, only_other))                               # 행의 적용 모델이 아님
        self.assertIsNone(self.find("MFC-L2805DW의 피크 소비 전력을 줄이는 방법은 무엇입니까?", self.rows()))
        elsewhere = [self.row(2, ["소비 전력 (평균)", "피크", "약 111 W"], section=("문제 해결", "오류 메시지"))]
        self.assertIsNone(self.find(question, elsewhere))                                 # 사양 절의 표가 아님

    def test_leaves_refusal_when_two_rows_disagree(self):
        question = "MFC-L2805DW의 피크 소비 전력은 얼마입니까?"
        rows = self.rows() + [self.row(1, ["소비 전력 (평균)", "피크", "약 999 W"], page=700, subsection="다른 표")]
        self.assertIsNone(self.find(question, rows))
        self.assertIsNone(self.find(question, rows, pages=[622]))        # 검색에 안 잡힌 쪽의 다른 값도 본다

    def test_restored_row_must_be_on_a_retrieved_page(self):
        rows = self.rows() + [self.row(1, ["프린터 유형", "레이저"], page=623)]
        self.assertIsNone(self.find("MFC-L2805DW의 피크 소비 전력은 얼마입니까?", rows, pages=[623]))

    def test_does_not_fall_back_to_a_weaker_row_when_the_best_row_has_no_value(self):
        rows = [
            # 쪽이 넘어가며 두 번째 묶음의 값이 잘린 행
            self.row(1, ["소비 전력 (평균)", "복사 2",
                         "• (HL-L2464DW/MFC-L2805DW) 25 °C에서 약 55 W • (DCP-L2640DW/MFC-L2885DW)"], source="unresolved"),
            self.row(2, ["소비 전력 (평균)", "복사 (저소음 모드) 2", "25 °C에서 약 66 W"]),
        ]
        question = "{}로 복사할 때 소비 전력은 얼마입니까?"
        self.assertIsNone(self.find(question.format("MFC-L2885DW"), rows, model="MFC-L2885DW"))
        self.assertEqual(self.find(question.format("MFC-L2805DW"), rows),
                         (1, "소비 전력 (평균) 복사", "25 °C에서 약 55 W", [], "laser_ko:p0622:001"))

    def test_ignores_rows_that_only_repeat_the_heading_of_other_rows(self):
        # 다음 쪽 첫 행: 앞쪽 행의 나머지 값이 머리 칸만 달고 넘어온 것
        rows = self.rows() + [self.row(1, ["소비 전력 (평균)", "", "25 °C에서 약 77 W"], page=623)]
        self.assertIsNone(self.find("MFC-L2805DW의 소비 전력은 얼마입니까?", rows))

    def test_subtable_limited_to_another_family_is_not_used(self):
        rows = [self.note(1, "이 기능은 MFC 모델에서 사용할 수 있습니다."),
                self.row(2, ["인쇄 너비", "최대 123 mm"], page=625, subsection="팩스 사양")]
        question = "{}의 인쇄 너비는 얼마입니까?"
        self.assertIsNone(self.find(question.format("DCP-L2640DW"), rows, model="DCP-L2640DW"))
        self.assertEqual(self.find(question.format("MFC-L2805DW"), rows),
                         (1, "인쇄 너비", "최대 123 mm", [], "laser_ko:p0625:002"))

    def test_unconfirmed_scope_needs_a_per_model_value(self):
        listed = [self.row(1, ["메모리 용량", "표준", "• (HL-L2464DW) 111 MB • (DCP-L2640DW/MFC-L2805DW) 222 MB"],
                           source="unresolved")]
        plain = [self.row(1, ["메모리 용량", "표준", "333 MB"], source="unresolved")]
        question = "MFC-L2805DW의 표준 메모리 용량은 얼마입니까?"
        self.assertEqual(self.find(question, listed), (1, "메모리 용량 표준", "222 MB", [], "laser_ko:p0622:001"))
        self.assertIsNone(self.find(question, plain))


class DirectSpecificationScope(unittest.TestCase):
    def context(self, **extra):
        return {"chunk_id": "laser_ko:p0625:020", "document_id": "laser_ko", "page_pdf": 625, "chunk_type": "table_row",
                "section_path": ["부록", "사양"], "subsection": "팩스 사양",
                "applicable_models": ["DCP-L2640DW", "MFC-L2805DW"], "models_source": "document_default",
                "cells": {"col1": "인쇄 너비", "col2": "최대 123 mm"}, "text": "사양 > 팩스 사양\n인쇄 너비 | 최대 123 mm",
                **extra}

    def find(self, question, model, context, chunks):
        from brag import official_pipeline as op
        from brag.context_builder import PageIndex

        with patch.object(op, "_page_index", return_value=PageIndex(chunks)), \
                patch.object(op, "_spec_row_label_patterns", return_value=()):
            return op._direct_specification(question, model, [context])

    def test_row_of_a_subtable_limited_to_another_family_is_not_restored(self):
        note = {"chunk_id": "laser_ko:p0625:013", "document_id": "laser_ko", "page_pdf": 625, "chunk_type": "text",
                "section_path": ["부록", "사양"], "subsection": "팩스 사양",
                "text": "사양 > 팩스 사양\n이 기능은 MFC 모델에서 사용할 수 있습니다."}
        context = self.context()
        question = "{}의 팩스 인쇄 너비는 얼마입니까?"
        self.assertIsNone(self.find(question.format("DCP-L2640DW"), "DCP-L2640DW", context, [note, context]))
        self.assertEqual(self.find(question.format("MFC-L2805DW"), "MFC-L2805DW", context, [note, context]),
                         (1, "인쇄 너비", "최대 123 mm"))
        # 제한 문구가 없는 소절은 그대로 복원한다
        self.assertEqual(self.find(question.format("DCP-L2640DW"), "DCP-L2640DW", context, [context]),
                         (1, "인쇄 너비", "최대 123 mm"))

    def test_row_with_unconfirmed_scope_is_not_restored(self):
        context = self.context(models_source="unresolved")
        self.assertIsNone(self.find("MFC-L2805DW의 팩스 인쇄 너비는 얼마입니까?", "MFC-L2805DW", context, [context]))

    def test_unlisted_tray_number_is_not_discarded_for_a_literal_match(self):
        context = self.context(subsection="용지함 사양")
        question = "MFC-L2805DW 용지함 2의 인쇄 너비는 얼마입니까?"
        self.assertIsNone(self.find(question, "MFC-L2805DW", context, [context]))

    def test_condition_word_must_be_in_the_row_or_its_value(self):
        context = self.context()                                                  # 값 '최대 123 mm'
        question = "MFC-L2805DW의 팩스 인쇄 너비는 최대 얼마입니까?"
        self.assertEqual(self.find(question, "MFC-L2805DW", context, [context]), (1, "인쇄 너비", "최대 123 mm"))
        plain = self.context(cells={"col1": "인쇄 너비", "col2": "123 mm"}, text="사양 > 팩스 사양\n인쇄 너비 | 123 mm")
        self.assertIsNone(self.find(question, "MFC-L2805DW", plain, [plain]))
        self.assertIsNone(self.find("MFC-L2805DW의 평균 팩스 인쇄 너비는 얼마입니까?", "MFC-L2805DW", context, [context]))

    def test_literal_lookup_uses_the_condition_of_the_requested_model(self):
        value = "• (DCP-L2640DW) 최대 120 mm • (MFC-L2805DW) 130 mm"
        context = self.context(cells={"col1": "인쇄 너비", "col2": value})
        question = "MFC-L2805DW의 팩스 인쇄 너비는 얼마입니까?"
        self.assertEqual(self.find(question, "MFC-L2805DW", context, [context]), (1, "인쇄 너비", "130 mm"))
        maximum = "MFC-L2805DW의 팩스 인쇄 너비는 최대 얼마입니까?"
        self.assertIsNone(self.find(maximum, "MFC-L2805DW", context, [context]))


class QueryWords(unittest.TestCase):
    def test_content_words_drop_models_particles_and_question_frames(self):
        from brag.textproc import query_words

        self.assertEqual(query_words("MFC-L2805DW의 피크 소비 전력은 얼마입니까?"), ["피크", "소비", "전력"])
        self.assertEqual(query_words("저소음 모드로 인쇄할 때 소비 전력은 얼마입니까?"),
                         ["저소음", "모드", "인쇄", "소비", "전력"])


class CompanionDocumentSearch(unittest.TestCase):
    """빠른 설정 가이드(공지 #714)를 검색 대상에 넣는 스위치: retrieval.include_companion_documents."""

    def chunk(self, chunk_id, document):
        return {"chunk_id": chunk_id, "document_id": document, "text": chunk_id}

    def test_filter_is_unchanged_when_companions_are_off(self):
        from brag import official_pipeline as op

        self.assertEqual(op.search_document_filter(["inkjet_ko"], False), ["inkjet_ko"])
        self.assertEqual(op.search_document_filter([], False), [])  # 모델 없는 질문: 기존처럼 전체

    def test_filter_adds_the_guide_of_the_same_family(self):
        from brag import official_pipeline as op

        self.assertEqual(op.search_document_filter(["inkjet_ko"], True), ["inkjet_ko", "inkjet_qsg_ko"])
        self.assertEqual(op.search_document_filter(["laser_ko", "inkjet_ko"], True),
                         ["laser_ko", "laser_qsg_ko", "inkjet_ko", "inkjet_qsg_ko"])
        self.assertEqual(op.search_document_filter([], True), [])  # 모델 없는 질문: 설명서 + 가이드 전체

    def test_companion_file_is_not_read_when_off(self):
        from brag import official_pipeline as op

        op._companion_chunks.cache_clear()
        try:
            with patch.dict(op.CONFIG["retrieval"], include_companion_documents=False), \
                    patch.object(op, "load_chunks", side_effect=AssertionError("가이드 파일을 읽으면 안 된다")):
                self.assertEqual(op._companion_chunks(), [])
        finally:
            op._companion_chunks.cache_clear()

    def test_companion_chunks_are_appended_after_manual_chunks(self):
        from brag import official_pipeline as op

        manual = [self.chunk("inkjet_ko:p0001:001", "inkjet_ko")]
        guide = [self.chunk("inkjet_qsg_ko:p0001:001", "inkjet_qsg_ko")]
        files = {op.CHUNKS_PATH: manual, op.COMPANION_CHUNKS_PATH: guide}
        # 앞선 테스트가 켠 상태(기본값)로 읽어 둔 브로슈어 캐시도 비운다.
        for cached in (op._main_chunks, op._companion_chunks, op._brochure_chunks, op._chunks):
            cached.cache_clear()
        try:
            with patch.dict(op.CONFIG["retrieval"], include_companion_documents=True), \
                    patch.object(op, "load_chunks", side_effect=lambda path: files[path]):
                chunks, by_id = op._chunks()
            self.assertEqual([c["chunk_id"] for c in chunks], ["inkjet_ko:p0001:001", "inkjet_qsg_ko:p0001:001"])
            self.assertEqual(set(by_id), {"inkjet_ko:p0001:001", "inkjet_qsg_ko:p0001:001"})
        finally:
            for cached in (op._main_chunks, op._companion_chunks, op._brochure_chunks, op._chunks):
                cached.cache_clear()

    def test_companion_file_must_contain_only_guide_documents(self):
        from brag import official_pipeline as op

        files = {op.CHUNKS_PATH: [], op.COMPANION_CHUNKS_PATH: [self.chunk("laser_ko:p0001:001", "laser_ko")]}
        for cached in (op._main_chunks, op._companion_chunks):
            cached.cache_clear()
        try:
            with patch.dict(op.CONFIG["retrieval"], include_companion_documents=True), \
                    patch.object(op, "load_chunks", side_effect=lambda path: files[path]):
                with self.assertRaises(ValueError):
                    op._companion_chunks()
        finally:
            for cached in (op._main_chunks, op._companion_chunks):
                cached.cache_clear()

    def test_guide_model_group_is_chosen_only_when_companions_are_on(self):
        from brag import official_pipeline as op
        from brag.context_builder import PageIndex

        def piece(seq, text, models):
            return {"chunk_id": f"inkjet_qsg_ko:p0006:{seq:03d}", "document_id": "inkjet_qsg_ko", "page_pdf": 6,
                    "page_pdf_end": 6, "section_path": ["빠른 설정 가이드", "13. 시험 단계"], "subsection": "", "step": 13,
                    "chunk_type": "text", "applicable_models": models, "models_source": "model_group",
                    "text": f"빠른 설정 가이드 > 13. 시험 단계\n{text}"}

        chunks = [piece(1, "DCP 조작", ["DCP-T830DW"]), piece(2, "MFC 조작", ["MFC-T930DW"])]
        by_id = {c["chunk_id"]: c for c in chunks}
        final = [{"chunk_id": chunks[0]["chunk_id"]}]
        page = {"context_mode": "page", "context_k": 5, "context_page_chars": 10}
        with patch.object(op, "_page_index", return_value=PageIndex(chunks)):
            with patch.dict(op.CONFIG["retrieval"], page, include_companion_documents=True):
                on = op._contexts(final, by_id, ["MFC-T930DW"])[0]
            with patch.dict(op.CONFIG["retrieval"], page, include_companion_documents=False):
                off = op._contexts(final, by_id, ["MFC-T930DW"])[0]
        self.assertEqual(on["chunk_id"], "inkjet_qsg_ko:p0006:002")     # 질문 모델(MFC)용 묶음으로 바뀜
        self.assertIn("MFC 조작", on["text"])
        self.assertNotIn("DCP 조작", on["text"])
        self.assertEqual(off["chunk_id"], "inkjet_qsg_ko:p0006:001")    # 스위치가 꺼져 있으면 기존 그대로

    def test_merged_vector_index_keeps_each_file_cache(self):
        import numpy as np

        from brag.retrieval import VectorRetriever

        def encoder(prefix):
            return lambda texts: np.array([[1.0, 0.0] if t.startswith(prefix) else [0.0, 1.0] for t in texts])

        manual = VectorRetriever([self.chunk("inkjet_ko:p0001:001", "inkjet_ko")], encoder("inkjet_ko"))
        guide = VectorRetriever([self.chunk("inkjet_qsg_ko:p0001:001", "inkjet_qsg_ko")], encoder("inkjet_ko"))
        merged = VectorRetriever.merged([manual, guide])
        merged.encode = lambda texts: np.array([[0.0, 1.0] for _ in texts])
        self.assertEqual(merged.matrix.shape, (2, 2))
        self.assertEqual([c["chunk_id"] for c in merged.chunks], ["inkjet_ko:p0001:001", "inkjet_qsg_ko:p0001:001"])
        self.assertEqual(merged.search("질문", k=1)[0]["chunk_id"], "inkjet_qsg_ko:p0001:001")
        # 설명서만 검색하도록 제한하면 가이드 청크는 나오지 않는다
        self.assertEqual([h["chunk_id"] for h in merged.search("질문", k=5, doc_ids=["inkjet_ko"])],
                         ["inkjet_ko:p0001:001"])

    def test_balance_counts_a_guide_as_its_family(self):
        from brag import official_pipeline as op

        ids = (["inkjet_qsg_ko:p0001:001", "inkjet_ko:p0010:001", "inkjet_ko:p0011:001", "inkjet_ko:p0012:001"]
               + ["laser_ko:p0020:001", "laser_ko:p0021:001"])
        by_id = {i: {"document_id": i.split(":")[0]} for i in ids}
        ranked = [{"chunk_id": i} for i in ids]
        out = op.balance_documents(ranked, by_id, ["inkjet_ko", "laser_ko"], 4)
        top = [item["chunk_id"].split(":")[0] for item in out[:4]]
        self.assertEqual(top.count("laser_ko"), 2)       # 부족한 레이저 설명서 청크 2개가 올라온다
        self.assertIn("inkjet_qsg_ko", top)               # 순위가 가장 높던 가이드 청크는 남는다



class CitationContextsAfterPruning(unittest.TestCase):
    """PR #32 리뷰: 생성 모델에 줄인 근거를 보냈으면, 인용도 실제로 보낸 묶음의 청크에서만 만든다."""

    def test_model_answer_cites_only_sent_chunks(self):
        from brag.official_pipeline import citation_contexts
        original = [{"chunk_id": "a:p0001:001", "citation_chunk_ids": ["a:p0001:001"]},
                    {"chunk_id": "a:p0622:002", "citation_chunk_ids": ["a:p0622:002", "a:p0622:003"]}]
        sent = {2: {**original[1], "citation_chunk_ids": ["a:p0622:002"]}}
        cited = citation_contexts(original, sent, [])
        self.assertEqual(cited[1]["citation_chunk_ids"], ["a:p0622:002"])   # 빠진 p0622:003 은 인용하지 않는다
        self.assertIs(cited[0], original[0])                                 # 보내지 않은 번호는 원래 묶음

    def test_code_rescued_answer_keeps_original_contexts(self):
        from brag.official_pipeline import citation_contexts
        original = [{"chunk_id": "a:p0622:002", "citation_chunk_ids": ["a:p0622:002", "a:p0622:003"]}]
        sent = {1: {**original[0], "citation_chunk_ids": ["a:p0622:002"]}}
        self.assertIs(citation_contexts(original, sent, ["spec_row_restored"]), original)
        self.assertIs(citation_contexts(original, None, []), original)
