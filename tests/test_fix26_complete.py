"""답 빠짐 줄이기 스위치(generation.budget_prompt.complete_answers, 2026-11-26 실험) 테스트.
끄면 지금과 같은 글자, 켜면 근거가 있는 budget 생성 호출의 지시문에만 한 줄이 붙는다. 실제 API를 쓰지 않는다."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag import official_pipeline as op  # noqa: E402
from brag.openai_models import (BUDGET_COMPLETE_RULE, BUDGET_ITEM_INSTRUCTIONS, BUDGET_SYSTEM_PROMPT,  # noqa: E402
                                NO_CONTEXT_SYSTEM_PROMPT, OFFICIAL_SYSTEM_PROMPT, OpenAIResponseGenerator)
from brag.tracing import Trace  # noqa: E402

FAKE_SDK = SimpleNamespace(APITimeoutError=TimeoutError, APIConnectionError=ConnectionError, APIStatusError=RuntimeError)
CONTEXT = {"chunk_id": "laser_ko:p0624:003", "document_id": "laser_ko", "page_pdf": 624,
           "section_path": ["부록", "사양", "문서 크기 사양"], "context_chunk_ids": ["laser_ko:p0624:003"],
           "text": "문서 크기 사양\n[범위 근거: 문서 기본값]\nADF 용지 용량 | 최대 50매 1\n주1) 80 g/m² 용지 기준"}


def fake_client(sent):
    def create(**kwargs):
        sent.append(kwargs)
        if kwargs["text"]["format"]["name"] == "brother_rag_answer_items":
            payload = {"items": [{"topic": "t", "status": "answered", "answer": "최대 50매입니다.", "used_evidence": [1]}]}
        else:
            payload = {"status": "no_evidence", "answer": "", "used_evidence": []}
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=5, output_tokens=3), model="m", id="r",
                               status="completed", _request_id="q", output_text=json.dumps(payload, ensure_ascii=False))
    return SimpleNamespace(responses=SimpleNamespace(create=create))


def sent_request(contexts, **kwargs):
    sent = []
    generator = OpenAIResponseGenerator("m", client=fake_client(sent), sdk=FAKE_SDK, compact_context=True,
                                        **{"budget_context": True, **kwargs})
    generator.generate("ADF에는 몇 장까지 넣을 수 있나요?", contexts, ["MFC-L2805DW"], Trace())
    return sent[0]


class CompleteAnswersSwitch(unittest.TestCase):
    def test_default_and_false_are_byte_identical(self):
        for contexts in ([CONTEXT], []):
            base = sent_request(contexts)
            self.assertEqual(sent_request(contexts, prompt_options={"complete_answers": False}), base)
        self.assertEqual(sent_request([CONTEXT])["instructions"], BUDGET_SYSTEM_PROMPT + BUDGET_ITEM_INSTRUCTIONS)

    def test_on_adds_one_rule_line_only_to_the_instructions(self):
        base = sent_request([CONTEXT])
        on = sent_request([CONTEXT], prompt_options={"complete_answers": True})
        self.assertEqual(on["instructions"], BUDGET_SYSTEM_PROMPT + BUDGET_COMPLETE_RULE + BUDGET_ITEM_INSTRUCTIONS)
        self.assertEqual(on["input"], base["input"])
        self.assertEqual({k: v for k, v in on.items() if k != "instructions"},
                         {k: v for k, v in base.items() if k != "instructions"})
        self.assertTrue(BUDGET_COMPLETE_RULE.startswith("\n") and "각주" in BUDGET_COMPLETE_RULE)

    def test_not_added_without_contexts_or_outside_budget_prompt(self):
        options = {"prompt_options": {"complete_answers": True}}
        self.assertEqual(sent_request([], **options)["instructions"], BUDGET_SYSTEM_PROMPT)
        both = {"prompt_options": {"complete_answers": True, "minimal_no_context": True}}
        self.assertEqual(sent_request([], **both)["instructions"], NO_CONTEXT_SYSTEM_PROMPT)
        self.assertEqual(sent_request([], budget_context=False, **options)["instructions"], OFFICIAL_SYSTEM_PROMPT)

    def test_config_key_is_validated(self):
        op._validate_budget_prompt({"budget_prompt": {"complete_answers": True}})
        with self.assertRaises(ValueError):
            op._validate_budget_prompt({"budget_prompt": {"complete_answers": "yes"}})
        self.assertIn(op.CONFIG["generation"]["budget_prompt"].get("complete_answers"), (True, False))


if __name__ == "__main__":
    unittest.main()
