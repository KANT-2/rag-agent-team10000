"""빠른 설정 가이드 스위치(retrieval.include_companion_documents)를 실제 경로로 통과시키는 테스트.

임시 폴더의 가짜 조각 파일과 가짜 임베딩으로 _vector / retrieve / answer 를 돌린다 (API 키·원문 불필요).
확인하는 것 (2026-11-25 코드 검토에서 "고장 나도 테스트가 못 잡는다"고 지적된 네 가지):
- 스위치를 켜도 설명서 임베딩 저장본의 이름·내용이 그대로이고, 가이드는 별도 저장본을 쓴다.
- 모델이 있는 질문은 같은 제품군의 설명서 + 가이드에서만 찾는다. 스위치가 꺼져 있으면 가이드는 전혀 보이지 않는다.
- 가이드 조각을 인용하면 공식 문서 ID(QSG-...)와 가이드 쪽 번호가 나간다.
- 환경 변수로 켤 때 true/false 가 아닌 값은 거절한다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from brag import official_pipeline as op  # noqa: E402
from brag.models import detect_models  # noqa: E402
from brag.tracing import Trace  # noqa: E402

CACHED = ("_main_chunks", "_companion_chunks", "_brochure_chunks", "_chunks", "_bm25", "_bm25_all", "_vector",
          "_vector_all", "_page_index", "_spec_bm25", "_spec_bm25_all", "_section_bm25", "_question_bm25",
          "_procedure_index", "_spec_row_label_patterns", "_brochure_drop_ids", "_embedder")


def clear():
    for name in CACHED:
        getattr(op, name).cache_clear()


def chunk(doc, page, seq, text, models, **extra):
    return {"chunk_id": f"{doc}:p{page:04d}:{seq:03d}", "document_id": doc, "page_pdf": page, "page_pdf_end": page,
            "chunk_type": "text", "section_path": ["설치"], "section_title": "설치", "subsection": "",
            "applicable_models": models, "models_source": "document_default", "text": text,
            "title": "t", "source_url": "https://example.invalid/x.pdf", **extra}


INK = ["DCP-T530DW", "DCP-T730DW", "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"]
LAS = ["HL-L2464DW", "DCP-L2605DW", "DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"]
MANUAL = [
    chunk("inkjet_ko", 10, 1, "설치\n잉크 탱크에 잉크를 채우는 방법 설명서", INK),
    chunk("inkjet_ko", 11, 1, "설치\n용지 넣기 설명서 본문", INK),
    chunk("laser_ko", 20, 1, "설치\n토너 카트리지 설치 방법 설명서", LAS),
    chunk("laser_ko", 21, 1, "설치\n용지 넣기 레이저 설명서 본문", LAS),
]
GUIDE = [
    chunk("inkjet_qsg_ko", 3, 1, "설치\n잉크 탱크에 잉크를 채우는 방법 빠른 설정 가이드 단계", INK),
    chunk("laser_qsg_ko", 2, 1, "설치\n토너 카트리지 설치 방법 빠른 설정 가이드 단계", LAS),
]


def fake_encode(texts, **_):
    keys = ["잉크", "토너", "용지", "가이드"]
    rows = [[float(k in t) for k in keys] + [0.05] for t in texts]
    m = np.array(rows, dtype="float32")
    return m / np.linalg.norm(m, axis=1, keepdims=True)


class Sandbox:
    """임시 폴더에 조각 파일을 만들고 op 의 경로를 그쪽으로 돌린다(실제 data/, indexes/ 는 건드리지 않는다)."""

    def __init__(self, companions: bool, write_companion_file: bool = True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        processed = self.root / "data" / "processed"
        processed.mkdir(parents=True)
        self.chunks = processed / "chunks.jsonl"
        self.companion = processed / "companion_chunks.jsonl"
        self.chunks.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in MANUAL), encoding="utf-8")
        if write_companion_file:
            self.companion.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in GUIDE),
                                      encoding="utf-8")
        self.patches = [
            patch.object(op, "ROOT", self.root),
            patch.object(op, "CHUNKS_PATH", self.chunks),
            patch.object(op, "COMPANION_CHUNKS_PATH", self.companion),
            # 가이드 스위치만 본다. 브로슈어(2026-11-27부터 기본 켬)는 tests/test_brochure_pipeline.py 에서 따로 시험한다.
            patch.dict(op.CONFIG["retrieval"], include_companion_documents=companions, include_brochure_documents=False),
            patch.object(op, "_embedder", return_value=fake_encode),
        ]

    def __enter__(self):
        clear()
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()
        clear()
        self.tmp.cleanup()


def all_candidate_docs(trace):
    docs = set()
    for name, items in trace.retrieval["candidates"].items():
        for item in items:
            docs.add(item["chunk_id"].split(":")[0])
    return docs


class EnvOverride(unittest.TestCase):
    def run_import(self, value):
        env = dict(os.environ, BRAG_OFFICIAL_RETRIEVAL=value, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        code = ("import sys; sys.path.insert(0, 'src'); from brag import official_pipeline as op; "
                "print(op._use_companions(), op.CONFIG['retrieval']['include_companion_documents'])")
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def test_env_true_turns_on(self):
        out = self.run_import('{"include_companion_documents": true}')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "True True")

    def test_default_is_on(self):
        # 2026-11-25 실제 API 실측(끔 59.9 → 켬 76.2) 뒤 configs/official.yaml 기본값을 true 로 바꿨다.
        out = self.run_import("{}")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "True True")

    def test_env_false_turns_off(self):
        out = self.run_import('{"include_companion_documents": false}')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "False False")

    def test_missing_guide_file_stops_with_instructions(self):
        # 켠 상태에서 가이드 조각 파일이 없으면 조용히 설명서만 쓰지 않고, 만드는 방법을 알려 주며 멈춘다.
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "companion_chunks.jsonl"
            op._companion_chunks.cache_clear()
            try:
                with patch.dict(op.CONFIG["retrieval"], include_companion_documents=True), \
                        patch.object(op, "COMPANION_CHUNKS_PATH", missing):
                    with self.assertRaises(FileNotFoundError) as caught:
                        op._companion_chunks()
            finally:
                op._companion_chunks.cache_clear()
        self.assertIn("--companions-only", str(caught.exception))

    def test_string_true_rejected(self):
        for value in ('{"include_companion_documents": "true"}', '{"include_companion_documents": 1}',
                      '{"include_companion_documents": null}'):
            out = self.run_import(value)
            self.assertNotEqual(out.returncode, 0, (value, out.stdout))
            self.assertIn("include_companion_documents", out.stderr)


class VectorCaches(unittest.TestCase):
    def test_main_cache_name_same_on_and_off_and_companion_separate(self):
        with Sandbox(False):
            off_path = op._vector_cache_path()
            v_off = op._vector()
            self.assertEqual(v_off.matrix.shape[0], len(MANUAL))
            off_files = sorted(p.name for p in off_path.parent.iterdir())
            off_bytes = off_path.read_bytes()
        with Sandbox(True):
            on_path = op._vector_cache_path()
            self.assertEqual(on_path.name, off_path.name)
            v_on = op._vector()
            self.assertEqual(v_on.matrix.shape[0], len(MANUAL) + len(GUIDE))
            comp_path = op._vector_cache_path(op.COMPANION_CHUNKS_PATH)
            self.assertTrue(comp_path.exists())
            self.assertNotEqual(comp_path.name, on_path.name)
            self.assertEqual(on_path.read_bytes(), off_bytes)
            self.assertEqual(json.loads(Path(str(comp_path) + ".ids.json").read_text()), [c["chunk_id"] for c in GUIDE])
            self.assertEqual(list(v_on.doc_of), [c["document_id"] for c in MANUAL + GUIDE])
        self.assertEqual(len(off_files), 2)

    def test_off_never_touches_companion_file(self):
        with Sandbox(False, write_companion_file=False):
            chunks, by_id = op._chunks()
            self.assertEqual(len(chunks), len(MANUAL))
            self.assertEqual(op._companion_chunks(), [])
            self.assertEqual(op._vector().matrix.shape[0], len(MANUAL))

    def test_on_without_companion_file_fails_loudly(self):
        with Sandbox(True, write_companion_file=False):
            with self.assertRaises(FileNotFoundError):
                op._chunks()


class Retrieve(unittest.TestCase):
    def retrieve(self, question, companions):
        with Sandbox(companions):
            trace = Trace()
            with patch.object(op, "_spec_label_weight", return_value=0):
                final = op.retrieve(question, detect_models(question), trace)
            return final, trace

    def test_off_has_no_guides_and_no_new_log_key(self):
        final, trace = self.retrieve("DCP-T830DW 잉크 채우는 방법", False)
        self.assertNotIn("search_documents", trace.retrieval)
        self.assertEqual(all_candidate_docs(trace), {"inkjet_ko"})

    def test_on_inkjet_model_searches_inkjet_manual_and_guide_only(self):
        final, trace = self.retrieve("DCP-T830DW 잉크 채우는 방법", True)
        self.assertEqual(trace.retrieval["documents"], ["inkjet_ko"])
        self.assertEqual(trace.retrieval["search_documents"], ["inkjet_ko", "inkjet_qsg_ko"])
        self.assertEqual(all_candidate_docs(trace), {"inkjet_ko", "inkjet_qsg_ko"})
        self.assertIn("inkjet_qsg_ko:p0003:001", [i["chunk_id"] for i in final])
        guide = next(i for i in final if i["chunk_id"].startswith("inkjet_qsg_ko"))
        self.assertEqual(guide["page_pdf"], 3)

    def test_on_laser_model_never_sees_inkjet_guide(self):
        final, trace = self.retrieve("MFC-L2805DW 토너 카트리지 설치 방법", True)
        self.assertEqual(all_candidate_docs(trace), {"laser_ko", "laser_qsg_ko"})

    def test_on_no_model_searches_everything(self):
        final, trace = self.retrieve("잉크 채우는 방법과 토너 설치", True)
        self.assertEqual(trace.retrieval["search_documents"], [])
        self.assertEqual(all_candidate_docs(trace), {"inkjet_ko", "inkjet_qsg_ko", "laser_ko", "laser_qsg_ko"})

    def test_on_two_family_question(self):
        final, trace = self.retrieve("DCP-T830DW와 MFC-L2805DW의 용지 넣기 방법을 각각 알려 주세요", True)
        self.assertEqual(trace.retrieval["documents"], ["inkjet_ko", "laser_ko"])
        self.assertEqual(trace.retrieval["search_documents"],
                         ["inkjet_ko", "inkjet_qsg_ko", "laser_ko", "laser_qsg_ko"])

    def test_off_ranks_only_the_manual(self):
        final_off, _ = self.retrieve("DCP-T830DW 잉크 채우는 방법", False)
        self.assertEqual([i["chunk_id"] for i in final_off], ["inkjet_ko:p0010:001", "inkjet_ko:p0011:001"][:len(final_off)])


class AnswerAndApi(unittest.TestCase):
    def test_guide_citation_end_to_end(self):
        from app import team_agent_api as api

        with Sandbox(True):
            generator = Mock()

            def generate(question, contexts, models, trace):
                trace.add_call("gpt-6-luna", 10, 5, measured=True) if hasattr(trace, "add_call") else None
                idx = next((n for n, c in enumerate(contexts, 1) if c["document_id"] == "inkjet_qsg_ko"), None)
                if idx is None:
                    idx = next((n for n, c in enumerate(contexts, 1)
                                if any(cid.startswith("inkjet_qsg_ko") for cid in c.get("citation_chunk_ids", []))), 1)
                return {"status": "answered", "answer": "가이드에 따라 채웁니다.", "used_evidence": [idx],
                        "served_model": "gpt-6-luna"}

            generator.generate.side_effect = generate
            trace = Trace()
            with patch.object(op, "_generator", return_value=generator), \
                    patch.object(op, "_spec_label_weight", return_value=0), \
                    patch.dict(op.CONFIG["retrieval"], structured_spec_context=False):
                result = op.answer({"question": "DCP-T830DW 잉크 채우는 방법", "question_id": "q"}, trace)
            self.assertEqual(result["status"], "answered")
            docs = [(c["document_id"], c["pdf_page"], c["chunk_id"]) for c in result["citations"]]
            self.assertIn(("QSG-INKJET-CVT830", 3, "inkjet_qsg_ko:p0003:001"), docs)
            ids = [api._official_chunk_id(i["chunk_id"]) for i in trace.retrieval["final_ranking"]]
            self.assertIn("QSG-INKJET-CVT830#p3#01", ids)
            for c in result["citations"]:
                api.Evidence.model_validate(c)
            # 같은 답을 채점 지표로 보았을 때: 같은 제품군 가이드는 '다른 문서 인용'이 아니다
            from brag import metrics as M
            rec = {"citations": result["citations"]}
            self.assertIn(("inkjet_qsg_ko", 3), M.cited_pages(rec))
            m2d = M.model_to_doc(ROOT / "configs" / "sources.yaml")
            self.assertFalse(M.cross_doc_citation(rec, ["DCP-T830DW"], m2d))
            self.assertTrue(M.cross_doc_citation(rec, ["MFC-L2805DW"], m2d))


class RunEvalIdentity(unittest.TestCase):
    def test_companion_identity(self):
        from scripts import run_eval

        with Sandbox(True):
            op._vector()
            ident = run_eval.collect_data_identity(op.CHUNKS_PATH, op._vector_cache_path())
            comp = run_eval.collect_data_identity(op.COMPANION_CHUNKS_PATH,
                                                  op._vector_cache_path(op.COMPANION_CHUNKS_PATH))
            self.assertEqual(comp["document_ids"], ["inkjet_qsg_ko", "laser_qsg_ko"])
            self.assertEqual(comp["chunk_count"], 2)
            self.assertNotEqual(comp["index_file"], ident["index_file"])


if __name__ == "__main__":
    unittest.main()
