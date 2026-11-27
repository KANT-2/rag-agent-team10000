"""브로슈어 표 행에서 질문 모델 칸만 남기기(configs/brochures.yaml 의 search.asked_model_cells, 2026-11-27) 테스트.

가짜 근거로 context_builder.keep_asked_model_cells 와 official_pipeline._brochure_send_contexts 를 부른다
(조각 파일·API 키·네트워크 불필요).

확인하는 것:
1. 질문 모델이 하나인 질문: 같은 행의 다른 모델 칸('DCP-T830DW: … | MFC-T930DW: …')을 뺀다. 제목·범위 표시 줄·청크 ID 는 그대로.
2. 여러 모델이 같은 값을 쓰는 칸('DCP-T830DW / MFC-T930DW: 128MB')은 질문 모델이 하나라도 있으면 남긴다.
3. 비교 질문(질문 모델 둘)·모델 없는 질문·설명서 근거·질문 모델 칸이 없는 행·모델 칸이 하나뿐인 줄·각주 줄은 바꾸지 않는다.
   바꾼 근거가 없으면 같은 목록을 돌려준다.
4. 첫 모델 칸 앞의 모델 이름으로 시작하지 않는 칸은 남긴다. 모델 칸 뒤에 머리 없는 조각(값 안의 ' | ', 주석 칸)이 오면
   줄을 그대로 둔다. 빈 칸은 조각으로 보지 않는다(565037a 처럼 거른다). 모델 이름은 대소문자를 가리지 않는다.
5. _brochure_send_contexts: 각주를 붙인 뒤 칸을 거른다. asked_model_cells: false 면 각주만 붙인다.
6. 묶음 칸('A / B: 값')은 묶음의 두 번째 모델만 묻는 질문, 두 번째 모델과 묶음 밖 모델을 비교하는 질문에서도 남는다.
7. answer() 경로(2026-11-27 후속): _brochure_send_contexts 를 부르는 네 자리(tail + budget = 저장소 기본 서비스 경로,
   tail + standard, unified + budget, unified + standard)마다 tests/test_brochure_tail.py 의 가짜 조각 Box 로 answer() 를 돌려
   가짜 생성기가 받은 요청을 본다. 질문 모델 칸은 보내고 다른 모델 칸('MFC-T930DW: 최대 6개 그룹')은 보내지 않는다.
   configs/brochures.yaml 경로로 asked_model_cells: false 를 주면 그 칸을 보낸다. 설명서 근거 글은 브로슈어를 끈 때·칸 거르기를
   끈 때와 같고, 근거 번호·used_evidence·인용은 칸 거르기를 끈 때와 같다.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from brag import brochures as B  # noqa: E402
from brag import context_builder as cb  # noqa: E402
from brag import official_pipeline as op  # noqa: E402
from brag.brochures import BROCHURE_TYPE  # noqa: E402
from brag.tracing import Trace  # noqa: E402
from test_brochure_pipeline import FakeOpenAI, dumps  # noqa: E402
from test_brochure_tail import Box  # noqa: E402

HEAD = "브로슈어 > 사양표 > 일반"
TAG = "[브로슈어 기재 모델: DCP-T830DW, MFC-T930DW; 다른 모델 미지원 근거 아님]"
DISPLAY = '디스플레이 | DCP-T830DW: 한 줄 LCD(영문 16자) | MFC-T930DW: 1.8" 컬러 LCD(한글)'
MEMORY = "메모리 | DCP-T830DW / MFC-T930DW: 128MB"
FUNCS = "기능 | DCP-T830DW: 인쇄, 스캔, 복사 | MFC-T930DW: 인쇄, 스캔, 복사, 팩스"


def bro(*lines: str, cid: str = "inkjet_bro_ko:p0007:003", **extra) -> dict:
    return {"chunk_id": cid, "document_id": "inkjet_bro_ko", "document_type": BROCHURE_TYPE, "page_pdf": 7,
            "text": "\n".join(lines), **extra}


def manual(*lines: str) -> dict:
    return {"chunk_id": "inkjet_ko:p0100:001", "document_id": "inkjet_ko", "document_type": "user_manual_pdf",
            "page_pdf": 100, "text": "\n".join(lines)}


class Cells(unittest.TestCase):
    def test_single_model_question_drops_other_model_cell(self):
        context = bro(HEAD, TAG, DISPLAY, MEMORY, context_chunk_ids=["inkjet_bro_ko:p0007:003", "inkjet_bro_ko:p0007:002"])
        out = cb.keep_asked_model_cells([context], ["MFC-T930DW"])
        self.assertEqual(out[0]["text"].split("\n"),
                         [HEAD, TAG, '디스플레이 | MFC-T930DW: 1.8" 컬러 LCD(한글)', MEMORY])
        self.assertEqual({k: v for k, v in out[0].items() if k != "text"},
                         {k: v for k, v in context.items() if k != "text"})   # 청크·인용 ID 는 그대로
        self.assertIn("DCP-T830DW: 한 줄 LCD", context["text"])                # 원래 근거는 바꾸지 않는다

    def test_each_single_model_keeps_its_own_cell(self):
        context = bro(HEAD, FUNCS)
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T830DW"])[0]["text"],
                         f"{HEAD}\n기능 | DCP-T830DW: 인쇄, 스캔, 복사")
        self.assertEqual(cb.keep_asked_model_cells([context], ["MFC-T930DW"])[0]["text"],
                         f"{HEAD}\n기능 | MFC-T930DW: 인쇄, 스캔, 복사, 팩스")

    def test_shared_value_cell_is_kept_with_its_group(self):
        row = "용지함 | DCP-T730DW: 150매 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)"
        context = bro(HEAD, row)
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T830DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)")
        self.assertEqual(cb.keep_asked_model_cells([context], ["DCP-T730DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T730DW: 150매")

    def test_group_cell_kept_for_its_second_model(self):
        # 묶음 칸의 두 번째 모델(MFC-T930DW)도 묶음의 모델이다(_cell_models 가 ' / ' 로 나눈 모델 전부)
        row = "용지함 | DCP-T730DW: 150매 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)"
        contexts = [bro(HEAD, row)]
        self.assertEqual(cb.keep_asked_model_cells(contexts, ["MFC-T930DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)")
        # 비교 질문: 두 번째 모델 + 이 행에 없는 모델 → 묶음 칸만 남는다
        self.assertEqual(cb.keep_asked_model_cells(contexts, ["MFC-T930DW", "MFC-L2805DW"])[0]["text"],
                         f"{HEAD}\n용지함 | DCP-T830DW / MFC-T930DW: 150매(ADF 20매)")
        # 비교 질문: 두 번째 모델 + 묶음 밖의 이 행 모델 → 두 칸 모두 질문 모델 칸이라 그대로
        self.assertIs(cb.keep_asked_model_cells(contexts, ["MFC-T930DW", "DCP-T730DW"]), contexts)

    def test_unchanged_cases_return_the_same_list(self):
        contexts = [bro(HEAD, TAG, DISPLAY, MEMORY)]
        self.assertIs(cb.keep_asked_model_cells(contexts, ["DCP-T830DW", "MFC-T930DW"]), contexts)   # 비교 질문
        self.assertIs(cb.keep_asked_model_cells(contexts, []), contexts)                             # 모델 없는 질문
        self.assertIs(cb.keep_asked_model_cells(contexts, ["MFC-L2805DW"]), contexts)                # 질문 모델 칸 없음
        manuals = [manual("사양", DISPLAY)]
        self.assertIs(cb.keep_asked_model_cells(manuals, ["MFC-T930DW"]), manuals)                   # 설명서 근거
        one = [bro(HEAD, "참고 | DCP-T830DW: 한 줄 LCD", "(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준.")]
        self.assertIs(cb.keep_asked_model_cells(one, ["MFC-T930DW"]), one)   # 모델 칸 하나뿐인 줄·각주 줄

    def test_plain_cells_are_kept_and_names_ignore_case(self):
        context = bro(HEAD, "용지 크기 | A4 | DCP-T830DW: A4, LTR | MFC-T930DW: A4, LTR, LGL")
        self.assertEqual(cb.keep_asked_model_cells([context], ["dcp-t830dw"])[0]["text"],
                         f"{HEAD}\n용지 크기 | A4 | DCP-T830DW: A4, LTR")

    def test_inner_bar_fragment_keeps_the_row(self):
        # 값 안의 ' | ' 로 모델 칸 뒤에 머리 없는 조각이 생긴 줄: 조각이 어느 모델 값인지 모르므로 거르지 않는다
        row = "인터페이스 | DCP-T830DW: USB 2.0 | 무선 LAN | MFC-T930DW: USB 2.0 | 무선 LAN | 유선 LAN"
        for models in (["MFC-T930DW"], ["DCP-T830DW"]):
            contexts = [bro(HEAD, row)]
            self.assertIs(cb.keep_asked_model_cells(contexts, models), contexts, models)
        self.assertEqual(cb._asked_cells_line("항목 | DCP-T830DW: a | b | MFC-T930DW: c", {"DCP-T830DW"}),
                         "항목 | DCP-T830DW: a | b | MFC-T930DW: c")
        # 첫 모델 칸 앞의 머리 없는 칸(행 이름 뒤 공통 값)은 지금처럼 남기고 거른다
        self.assertEqual(cb._asked_cells_line("용지 크기 | A4 | DCP-T830DW: A4, LTR | MFC-T930DW: A4, LTR, LGL",
                                              {"MFC-T930DW"}),
                         "용지 크기 | A4 | MFC-T930DW: A4, LTR, LGL")
        self.assertEqual(cb._asked_cells_line("항목 | 공통 | 값 | DCP-T830DW: a | MFC-T930DW: c", {"DCP-T830DW"}),
                         "항목 | 공통 | 값 | DCP-T830DW: a")

    def test_note_cell_between_model_cells_keeps_the_row(self):
        # 모델 칸 사이·뒤의 머리 없는 글 칸(주석·각주 표시)도 어느 모델 값의 일부인지 모르므로 줄을 그대로 둔다
        for line in ("항목 | DCP-T830DW: a | 공통: 주 | MFC-T930DW: c",
                     "항목 | DCP-T730DW: a | DCP-T830DW: b | MFC-T930DW: c | (각주 i)"):
            for asked in ({"DCP-T830DW"}, {"MFC-T930DW"}, {"DCP-T730DW", "MFC-T930DW"}):
                self.assertEqual(cb._asked_cells_line(line, asked), line, (line, asked))

    def test_empty_cells_are_not_fragments(self):
        # 빈 칸(줄 끝의 ' | ' 뒤, 가운데 빈 칸)은 머리 없는 조각으로 보지 않는다: 565037a 처럼 남기고 다른 모델 칸을 뺀다
        self.assertEqual(cb._asked_cells_line("항목 | DCP-T830DW: a | MFC-T930DW: c | ", {"DCP-T830DW"}),
                         "항목 | DCP-T830DW: a | ")
        self.assertEqual(cb._asked_cells_line("항목 | DCP-T830DW: a |  | MFC-T930DW: c", {"MFC-T930DW"}),
                         "항목 |  | MFC-T930DW: c")
        self.assertEqual(cb._asked_cells_line("항목 | DCP-T830DW: a |   | MFC-T930DW: c", {"DCP-T830DW"}),
                         "항목 | DCP-T830DW: a |  ")
        # 빈 칸이 있어도 머리 없는 글 조각이 함께 있으면 그대로 둔다
        line = "항목 | DCP-T830DW: a |  | b | MFC-T930DW: c"
        self.assertEqual(cb._asked_cells_line(line, {"DCP-T830DW"}), line)

    def test_only_brochure_contexts_change(self):
        contexts = [manual("사양", DISPLAY), bro(HEAD, DISPLAY)]
        out = cb.keep_asked_model_cells(contexts, ["DCP-T830DW"])
        self.assertIs(out[0], contexts[0])
        self.assertEqual(out[1]["text"], f"{HEAD}\n디스플레이 | DCP-T830DW: 한 줄 LCD(영문 16자)")


class SendContexts(unittest.TestCase):
    ROW = bro("브로슈어 > 사양표 > 컬러 인쇄 기능",
              "인쇄 속도(ESAT) (각주 i) | DCP-T830DW: 최대 17.0 ipm | MFC-T930DW: 최대 16.5 ipm",
              cid="fake_bro:p7:row", note_chunk_ids=["fake_bro:p6:note"])   # 실제 조각 ID 가 아닌 가짜 ID
    NOTE = bro("브로슈어 > 각주", "각주 i: ISO/IEC 24734 기준.", cid="fake_bro:p6:note", page_pdf=6)

    def send(self, asked_model_cells: bool, models=("DCP-T830DW",)):
        by_id = {c["chunk_id"]: c for c in (self.ROW, self.NOTE)}
        with patch.object(op, "_chunks", return_value=([], by_id)), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(op, "search_settings", return_value={"asked_model_cells": asked_model_cells}):
            return op._brochure_send_contexts([dict(self.ROW)], list(models))

    def test_notes_then_asked_model_cells(self):
        out = self.send(True)
        self.assertEqual(out[0]["text"].split("\n"), [
            "브로슈어 > 사양표 > 컬러 인쇄 기능",
            "인쇄 속도(ESAT) (각주 i) | DCP-T830DW: 최대 17.0 ipm",
            "(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준."])
        self.assertEqual(out[0]["citation_chunk_ids"], ["fake_bro:p7:row", "fake_bro:p6:note"])

    def test_switch_off_only_attaches_notes(self):
        out = self.send(False)
        self.assertIn("MFC-T930DW: 최대 16.5 ipm", out[0]["text"])
        self.assertTrue(out[0]["text"].endswith("(각주, PDF 6쪽) 각주 i: ISO/IEC 24734 기준."))

    def test_nothing_to_change_returns_same_list(self):
        items = [manual("사양", "메모리 | 128MB")]
        with patch.object(op, "_chunks", return_value=([], {})), \
                patch.object(op, "_brochure_drop_ids", return_value=frozenset()), \
                patch.object(op, "search_settings", return_value={"asked_model_cells": True}):
            self.assertIs(op._brochure_send_contexts(items, ["DCP-T830DW"]), items)


# ---------------------------------------------------------------- 7. answer() 의 네 호출 자리
Q_GROUP = "DCP-T830DW 팩스 그룹 다이얼은 몇 개까지 되나요?"   # 잉크젯 브로슈어 7쪽 '팩스 기능' 행(B7_GROUP)
ASKED = "그룹 다이얼 | DCP-T830DW: -"                         # 질문 모델 칸만 남은 행
OTHER = "MFC-T930DW: 최대 6개 그룹"                           # 같은 행의 다른 모델 칸
FULL = "그룹 다이얼 | DCP-T830DW: - | MFC-T930DW: 최대 6개 그룹"


def blocks(prompt: str) -> list[tuple[int, str]]:
    """생성 요청 input 의 근거 묶음 [(번호, 머리 줄부터 끝까지의 글)]. 마지막 지시 줄('위 근거…')은 뺀다."""
    body = prompt.rsplit("\n\n위 근거", 1)[0]
    parts = re.split(r"(?m)^\[근거 (\d+)\] ", body)
    return [(int(n), text.strip()) for n, text in zip(parts[1::2], parts[2::2])]


def is_brochure_block(text: str) -> bool:
    return "브로슈어" in text.split("\n", 1)[0]   # 머리 줄: '잉크젯 브로슈어 PDF 7 …' / '브로슈어 / PDF 7쪽 …'


def cite_group(request) -> int:
    """'그룹 다이얼' 행이 든 근거 번호(없으면 1)."""
    return next((n for n, text in blocks(request["input"]) if "그룹 다이얼" in text), 1)


class CiteFake(FakeOpenAI):
    """FakeOpenAI 와 같고, 항목 형식이 아닌 답(standard 경로)도 cite 로 근거 번호를 고른다."""

    def _create(self, **request):
        response = super()._create(**request)
        payload = json.loads(response.output_text)
        if "used_evidence" in payload:
            payload["used_evidence"] = [self.cite(request)]
            response.output_text = json.dumps(payload, ensure_ascii=False)
        return response


class CallSites(unittest.TestCase):
    """_brochure_send_contexts 를 부르는 네 자리를 answer() 로 지난다(tests/test_brochure_tail.py 의 Box, 가짜 생성기).
    한 자리를 '각주만 붙이기'로 되돌리면 그 자리의 테스트가 다른 모델 칸을 보았다며 실패한다."""

    def run_case(self, profile: str, merge: str | None = None, cells: bool | None = None, brochures: bool = True):
        """answer(Q_GROUP) 를 돌려 (결과, 생성 요청 목록, _generate_grounded 가 돌려준 used_evidence 목록)을 준다.
        search 는 configs/brochures.yaml 경로(B._config)로 바꾼다. merge·cells 가 None 이면 저장소 파일 값 그대로."""
        search = {k: v for k, v in (("merge", merge), ("asked_model_cells", cells)) if v is not None}
        with Box(brochures, search=search if brochures else None), \
                patch.dict(op.CONFIG["generation"], context_profile=profile):
            if brochures:
                settings = B.search_settings()
                self.assertEqual(settings["asked_model_cells"], True if cells is None else cells)
                self.assertEqual(settings["merge"], merge or "tail")
            fake = CiteFake(cite_group)
            with patch.dict(sys.modules, {"openai": fake}):
                generator = op._generator.__wrapped__()
            op._vector()
            if brochures:
                (op._vector_brochures if B.search_settings()["merge"] == "tail" else op._vector_all)()
            used, real = [], op._generate_grounded

            def grounded(*args, **kwargs):
                out = real(*args, **kwargs)
                used.append(list(out["used_evidence"]))
                return out

            with patch.object(op, "_generator", return_value=generator), \
                    patch.object(op, "_generate_grounded", side_effect=grounded):
                result = op.answer({"question": Q_GROUP, "question_id": "q"}, Trace())
        self.assertTrue(fake.requests)
        return result, fake.requests, used

    def check(self, profile: str, merge: str | None = None):
        on_result, on_requests, on_used = self.run_case(profile, merge)
        cells_result, cells_requests, cells_used = self.run_case(profile, merge, cells=False)
        _, off_requests, _ = self.run_case(profile, brochures=False)
        on_lines = [line for r in on_requests for line in r["input"].split("\n")]
        cells_lines = [line for r in cells_requests for line in r["input"].split("\n")]
        # 질문 모델 칸은 보내고 다른 모델 칸은 보내지 않는다
        self.assertIn(ASKED, on_lines)
        self.assertNotIn(OTHER, dumps(on_requests))
        # 설정 파일에서 asked_model_cells: false → 행을 그대로 보낸다
        self.assertIn(FULL, cells_lines)
        self.assertNotIn(ASKED, cells_lines)
        self.assertEqual(len(on_requests), len(cells_requests))
        for on, cells in zip(on_requests, cells_requests):
            on_blocks, cells_blocks = blocks(on["input"]), blocks(cells["input"])
            # 근거 번호·머리 줄이 같다
            self.assertEqual([(n, text.split("\n", 1)[0]) for n, text in on_blocks],
                             [(n, text.split("\n", 1)[0]) for n, text in cells_blocks])
            # 브로슈어 근거 글은 다른 모델 칸만 빠진다
            self.assertEqual([text for _, text in on_blocks if is_brochure_block(text)],
                             ["\n".join(cb._asked_cells_line(line, {"DCP-T830DW"}) for line in text.split("\n"))
                              for _, text in cells_blocks if is_brochure_block(text)])
            self.assertEqual(on["instructions"], cells["instructions"])
        # 설명서 근거 글은 칸 거르기를 끈 때, 브로슈어를 끈 때와 같다
        manual = lambda requests: [[text for _, text in blocks(r["input"]) if not is_brochure_block(text)]  # noqa: E731
                                   for r in requests]
        self.assertTrue(manual(on_requests)[-1])
        self.assertEqual(manual(on_requests), manual(cells_requests))
        self.assertEqual(manual(on_requests), manual(off_requests))
        # used_evidence 번호·인용은 칸 거르기를 끈 때와 같고, 답이 브로슈어 근거('그룹 다이얼' 행)를 가리킨다
        self.assertEqual(on_used, cells_used)
        self.assertEqual(on_result["citations"], cells_result["citations"])
        self.assertIn(("BRO-INKJET-T830", 7), [(c["document_id"], c["pdf_page"]) for c in on_result["citations"]])
        self.assertEqual(on_result["status"], "answered")

    def test_tail_budget_default_service_path(self):   # official_pipeline: 꼬리 병합 budget(브로슈어 근거 더한 뒤)
        self.assertEqual(op.CONFIG["generation"]["context_profile"], "budget")   # 저장소 기본 profile
        self.check("budget")                                                     # search 는 파일 그대로(tail + append)

    def test_tail_standard(self):   # 꼬리 병합 budget 이 아닌 profile(send)
        self.check("standard", "tail")

    def test_unified_budget(self):   # 한 색인 budget
        self.check("budget", "unified")

    def test_unified_standard(self):   # 한 색인 budget 이 아닌 profile(send)
        self.check("standard", "unified")


if __name__ == "__main__":
    unittest.main()
