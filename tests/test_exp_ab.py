"""실험 A(모델명 약어)·B(범위 묶음) 테스트(2026-11-26). 기본값은 끈 상태(지금과 같은 글자). 실제 API를 쓰지 않는다."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from brag.context_builder import DEFAULT_RENDER, RenderOptions, render_members  # noqa: E402
from brag.openai_models import OpenAIResponseGenerator, build_official_prompt  # noqa: E402
from brag.prompt_compress import alias_prompt, expand_aliases  # noqa: E402
from brag.tracing import Trace  # noqa: E402

T830, T835, T930 = "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"
FAKE_SDK = SimpleNamespace(APITimeoutError=TimeoutError, APIConnectionError=ConnectionError, APIStatusError=RuntimeError)


def row(n, text, models, source="table_cell_models", heading="기능 표", page=10):
    return {"chunk_id": f"d:p{page:04d}:{n:03d}", "document_id": "inkjet_ko", "page_pdf": page, "section_path": ["부록"],
            "subsection": heading, "chunk_type": "table_row", "applicable_models": list(models), "models_source": source,
            "text": f"{heading}\n{text}"}


ROWS = [row(1, "팩스 | 예", [T830, T835]), row(2, "스캔 | 예", [T830, T835]), row(3, "복사 | 예", [T830, T835]),
        row(4, "NFC | 예", [T930]), row(5, "와이파이 | 예", [T830], source="document_default")]
B = RenderOptions(scope_blocks=True)


class ScopeBlocks(unittest.TestCase):
    def test_off_is_default_and_identical(self):
        self.assertEqual(RenderOptions(), DEFAULT_RENDER)
        self.assertEqual(render_members(ROWS)[0], render_members(ROWS, RenderOptions(scope_blocks=False))[0])
        self.assertNotIn("[범위 S", render_members(ROWS)[0])

    def test_run_of_same_scope_is_declared_once(self):
        text = render_members(ROWS, B)[0]
        self.assertEqual(text.count("[범위 S1 시작: 원문 명시 (table_cell_models) / 적용 모델: " + f"{T830}, {T835}]"), 1)
        self.assertEqual(text.count("[S1 종료]"), 1)
        self.assertEqual(text.count("[적용 모델: " + f"{T830}, {T835}]"), 0)
        lines = text.split("\n")
        start, end = lines.index(next(x for x in lines if x.startswith("[범위 S1 시작"))), lines.index("[S1 종료]")
        self.assertEqual(lines[start + 1:end], ["팩스 | 예", "스캔 | 예", "복사 | 예"])   # 행 순서·내용 그대로

    def test_single_row_and_other_scope_keep_original_marks(self):
        text = render_members(ROWS, B)[0]
        self.assertIn(f"[적용 모델: {T930}] NFC | 예", text)             # 하나뿐인 조각은 그대로
        self.assertIn("[범위 근거: 문서 기본값 (document_default)]", text)  # 문서 기본값은 건드리지 않는다
        self.assertEqual(text.count("[범위 근거: 원문 명시"), 1)           # 묶음 밖 NFC 한 줄뿐

    def test_not_applied_when_it_would_not_be_shorter(self):
        short = [row(1, "a | 예", [T930]), row(2, "b | 예", [T930])]
        with_blocks = render_members(short, B)[0]
        original = render_members(short)[0]
        self.assertLessEqual(len(with_blocks), len(original))

    def test_heading_change_splits_runs(self):
        rows = ROWS[:3] + [row(7, "이중 | 예", [T830, T835], heading="다른 표"), row(8, "삼중 | 예", [T830, T835], heading="다른 표"),
                           row(9, "사중 | 예", [T830, T835], heading="다른 표")]
        text = render_members(rows, B)[0]
        self.assertIn("[S1 종료]", text)
        self.assertIn("[S2 종료]", text)

    def test_prompt_explains_blocks_only_when_present(self):
        ctx = {"chunk_id": "x", "text": render_members(ROWS, B)[0], "context_chunk_ids": ["x"], "section_path": []}
        off = {"chunk_id": "x", "text": render_members(ROWS)[0], "context_chunk_ids": ["x"], "section_path": []}
        self.assertIn("[S", build_official_prompt("q", [ctx], [], compact=True))
        self.assertIn("한 번만 적은 것", build_official_prompt("q", [ctx], [], compact=True))
        self.assertNotIn("한 번만 적은 것", build_official_prompt("q", [off], [], compact=True))


class Alias(unittest.TestCase):
    PROMPT = (f"질문: {T830}와 {T835}\n질문 모델: {T830}, {T835}\n[근거 1] x\n[범위 근거: 원문 명시]\n"
              f"[적용 모델: {T830}, {T835}] 팩스 | 예 ({T830} 전용)\n[적용 모델: {T830}, {T835}] 스캔 | 예\n"
              f"[적용 모델: {T830}, {T835}] 복사 | 예\n[적용 모델: {T930}] NFC\n")

    def test_metadata_only(self):
        keep = f"질문: {T830}와 {T835}\n질문 모델: {T830}, {T835}"
        out, mapping = alias_prompt(self.PROMPT, keep)
        self.assertEqual(mapping, {"M1": T830, "M2": T835})            # T930 은 한 번뿐이라 약어를 쓰지 않는다
        self.assertTrue(out.startswith(keep))                          # 질문·질문 모델 줄은 정식 이름
        self.assertIn(f"[모델 사전] M1={T830} M2={T835}", out)
        self.assertIn("[적용 모델: M1, M2] 스캔 | 예", out)
        self.assertIn(f"팩스 | 예 ({T830} 전용)", out)                  # 본문은 그대로
        self.assertIn(f"[적용 모델: {T930}] NFC", out)

    def test_body_flag_extends(self):
        keep = f"질문: {T830}와 {T835}\n질문 모델: {T830}, {T835}"
        out, _ = alias_prompt(self.PROMPT, keep, body=True)
        self.assertIn("팩스 | 예 (M1 전용)", out)

    def test_expand_answer(self):
        self.assertEqual(expand_aliases("M1은 지원하고 M2는 M10과 다르다 M3", {"M1": T830, "M2": T835}),
                         f"{T830}은 지원하고 {T835}는 M10과 다르다 M3")

    def test_no_alias_when_few_or_conflicting(self):
        keep = "질문: q\n질문 모델: 없음"
        p = keep + f"\n[적용 모델: {T830}]\n[적용 모델: {T830}]\n"
        self.assertEqual(alias_prompt(p, keep), (p, {}))
        q = keep + f"\n[적용 모델: {T830}]\n[적용 모델: {T830}]\n[적용 모델: {T830}] M1 값\n"
        self.assertEqual(alias_prompt(q, keep), (q, {}))


def client(sent, answer):
    def create(**kwargs):
        sent.append(kwargs)
        payload = {"items": [{"topic": "팩스", "status": "answered", "answer": answer, "used_evidence": [1]}]}
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=5, output_tokens=3), model="m", id="r",
                               status="completed", _request_id="q", output_text=json.dumps(payload, ensure_ascii=False))
    return SimpleNamespace(responses=SimpleNamespace(create=create))


class GeneratorSwitch(unittest.TestCase):
    CTX = [{"chunk_id": "x", "document_id": "inkjet_ko", "page_pdf": 1, "section_path": [], "context_chunk_ids": ["x"],
            "text": "표\n" + "\n".join(f"[적용 모델: {T830}, {T835}] 행{i}" for i in range(4))}]

    def run_generator(self, options, answer="M1은 가능합니다."):
        sent = []
        gen = OpenAIResponseGenerator("m", client=client(sent, answer), sdk=FAKE_SDK, budget_context=True,
                                      compact_context=True, prompt_options=options)
        result = gen.generate(f"{T830} 팩스?", self.CTX, [T830, T835], Trace())
        return sent[0], result

    def test_off_sends_same_request_as_before(self):
        base, _ = self.run_generator({})
        off, _ = self.run_generator({"model_alias": False, "model_alias_body": False})
        self.assertEqual(base, off)
        self.assertNotIn("모델 사전", base["input"])

    def test_on_sends_dictionary_and_returns_official_names(self):
        sent, result = self.run_generator({"model_alias": True})
        self.assertIn(f"[모델 사전] M1={T830} M2={T835}", sent["input"])
        self.assertIn("[적용 모델: M1, M2]", sent["input"])
        self.assertEqual(sent["instructions"], self.run_generator({})[0]["instructions"])   # 시스템 지시문은 그대로
        self.assertIn(f"{T830}은 가능합니다.", result["answer"])
        self.assertNotIn("M1", result["answer"])


if __name__ == "__main__":
    unittest.main()
