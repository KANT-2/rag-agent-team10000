"""PDF → 조각 규칙 테스트. 실행: python -m unittest discover -s tests -v

1부: PDF 없이 도우미 함수 규칙만 확인 (항상 실행)
2부: data/processed/chunks.jsonl 이 있으면 실제 결과의 핵심 사실을 확인 (없으면 건너뜀)
     먼저 python scripts/build_chunks.py 를 실행해 두면 2부도 돈다.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brag.ingest import (MARKER_RE, PAREN_MODELS_RE, Section, assign_models, clean_cell,  # noqa: E402
                         is_model_list, join_wrapped, parse_model_list, table_header)

INKJET = ["DCP-T530DW", "DCP-T730DW", "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"]


def sec(related=None):
    return Section(page=1, page_label="1", breadcrumb="Home > A", title="제목", related_models=related)


class TextHelpers(unittest.TestCase):
    def test_join_wrapped(self):
        self.assertEqual(join_wrapped("용지 종", "류를 변경"), "용지 종류를 변경")   # 한글-한글은 붙임
        self.assertEqual(join_wrapped("support.brother.com/faqs을", "방문"), "support.brother.com/faqs을방문")
        self.assertEqual(join_wrapped("Windows", "Mac"), "Windows Mac")
        self.assertEqual(join_wrapped("DCP-T830DW/", "MFC-T930DW"), "DCP-T830DW/MFC-T930DW")
        self.assertEqual(join_wrapped("", "첫 줄"), "첫 줄")

    def test_clean_cell_removes_related_info_links(self):
        self.assertEqual(clean_cell("드럼 유니트를 교체하십시오.\nuu 관련 정보: 드럼 유니트 교체"), "드럼 유니트를 교체하십시오.")

    def test_model_list(self):
        self.assertTrue(is_model_list("HL-L2464DW/DCP-L2605DW/MFC-L2805DW"))
        self.assertTrue(is_model_list("MFC-L2880DW/MFC-L2880DWXL/"))   # 다음 줄로 이어지는 목록
        self.assertFalse(is_model_list("FTP로 스캔 프로파일 설정"))
        self.assertEqual(parse_model_list("관련 모델: DCP-T830DW/MFC-T930DW"), ["DCP-T830DW", "MFC-T930DW"])

    def test_table_header(self):
        self.assertEqual(table_header([["오류 메시지", "원인", "조치"]], 3), ["오류 메시지", "원인", "조치"])
        self.assertIsNone(table_header([["스캔 너비", "최대 210 mm"]], 2))        # 숫자 → 데이터 행
        self.assertIsNone(table_header([["자동 양면 인쇄", None, "예"]], 3))      # 빈 칸 → 데이터 행

    def test_footnote_markers_and_paren_models(self):
        self.assertEqual(MARKER_RE.findall("인쇄 속도 1 2"), ["1", "2"])
        self.assertEqual(MARKER_RE.findall("길이 1:"), ["1"])
        self.assertEqual(MARKER_RE.findall("최대 210 mm"), [])
        self.assertEqual(len(PAREN_MODELS_RE.findall("(DCP-L2605DW/DCP-L2640DW) PCL6")), 1)
        self.assertEqual(len(PAREN_MODELS_RE.findall("• (HL-L2464DW) 28페이지 • (DCP-L2605DW) 30페이지")), 2)


class ModelAssignment(unittest.TestCase):
    def test_out_of_scope_group_records_reason(self):
        result = assign_models(sec(), ["MFC-T935DW"], "본문", INKJET)
        self.assertEqual(result["applicable_models"], [])
        self.assertEqual(result.get("excluded_reason"), "out_of_scope_models_only")

    def test_section_related_models_keep_only_targets(self):
        r = assign_models(sec(["DCP-T830DW", "DCP-T835DW", "MFC-T930DW", "MFC-T935DW"]), None, "본문", INKJET)
        self.assertEqual(r["applicable_models"], ["DCP-T830DW", "DCP-T835DW", "MFC-T930DW"])
        self.assertEqual(r["models_source"], "section_related_models")

    def test_out_of_scope_only_section_is_kept_with_reason(self):
        r = assign_models(sec(["DCP-T735DW", "MFC-T935DW"]), None, "본문", INKJET)
        self.assertEqual((r["applicable_models"], r["excluded_reason"]), ([], "out_of_scope_models_only"))

    def test_group_beats_section(self):
        r = assign_models(sec(["DCP-T530DW", "DCP-T830DW"]), ["DCP-T830DW"], "본문", INKJET)
        self.assertEqual((r["applicable_models"], r["models_source"]), (["DCP-T830DW"], "model_group"))

    def test_table_cell_models_within_section(self):
        r = assign_models(sec(None), None, "LAN | (DCP-T830DW/DCP-T835DW/MFC-T930DW) 10Base-T", INKJET,
                          cell_models=["DCP-T830DW", "DCP-T835DW", "MFC-T930DW"])
        self.assertEqual(r["models_source"], "table_cell_models")
        self.assertNotIn("DCP-T530DW", r["applicable_models"])

    def test_unlabeled_with_mentions_is_unresolved_not_all(self):
        r = assign_models(sec(None), None, "• DCP-T730DW 210mm • DCP-T830DW 148mm", INKJET)
        self.assertEqual(r["models_source"], "unresolved")
        self.assertEqual(r["mentioned_models"], ["DCP-T730DW", "DCP-T830DW"])
        r = assign_models(sec(None), None, "원본 (ADF 모델만 해당)", INKJET)
        self.assertEqual(r["models_source"], "unresolved")

    def test_table_models_cannot_expand_subsection_scope(self):
        r = assign_models(sec(None), None, "사양 표", INKJET,
                          cell_models=["DCP-T830DW", "MFC-T930DW"],
                          subsection_models=["MFC-T930DW", "MFC-T935DW"])
        self.assertEqual((r["applicable_models"], r["models_source"]), (["MFC-T930DW"], "table_cell_models"))

    def test_unlabeled_plain_is_document_default(self):
        r = assign_models(sec(None), None, "용지를 넣습니다.", INKJET)
        self.assertEqual((r["models_source"], r["applicable_models"]), ("document_default", INKJET))


CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"


@unittest.skipUnless(CHUNKS.exists(), "chunks.jsonl 없음 (python scripts/build_chunks.py 먼저 실행)")
class RealChunks(unittest.TestCase):
    """2026-11-20 원문 대조로 확인한 사실이 유지되는지 (조각 규칙을 바꿨을 때 회귀 확인용)."""

    @classmethod
    def setUpClass(cls):
        cls.chunks = [json.loads(l) for l in CHUNKS.read_text(encoding="utf-8").splitlines()]

    def on_page(self, doc, page):
        return [c for c in self.chunks if c["document_id"] == doc and c["page_pdf"] <= page <= c["page_pdf_end"]]

    def test_ids_unique_and_required_fields(self):
        ids = [c["chunk_id"] for c in self.chunks]
        self.assertEqual(len(ids), len(set(ids)))
        for key in ("document_id", "chunk_id", "applicable_models", "document_type", "source_url", "title",
                    "page_pdf", "page_label", "section_path", "version", "collected_at", "text", "models_source"):
            self.assertTrue(all(key in c for c in self.chunks), key)

    def test_multipurpose_tray_section_models(self):  # 잉크젯 PDF 47쪽(인쇄 41) 관련 모델
        c = self.on_page("inkjet_ko", 47)[0]
        self.assertEqual(c["applicable_models"], ["DCP-T830DW", "DCP-T835DW", "MFC-T930DW"])

    def test_adf_excludes_t530(self):  # 잉크젯 64쪽(인쇄 58) ADF 절
        self.assertTrue(all("DCP-T530DW" not in c["applicable_models"] for c in self.on_page("inkjet_ko", 64)))

    def test_inkjet_adf_capacity_uses_loading_section_models(self):
        rows = [c for c in self.on_page("inkjet_ko", 458) if c["chunk_type"] == "table_row"]
        adf_row, = [c for c in rows if c["cells"].get("col1") == "자동 문서 공급장치(ADF)"]
        self.assertEqual(adf_row["applicable_models"], ["DCP-T730DW", "DCP-T830DW", "DCP-T835DW", "MFC-T930DW"])
        self.assertEqual(adf_row["models_source"], "adf_usage_section")
        self.assertEqual(adf_row["models_source_page_pdf"], 64)
        temperature_rows = [c for c in rows if c["cells"].get("col1") == "온도"]
        self.assertTrue(temperature_rows)
        self.assertTrue(all("DCP-T530DW" in c["applicable_models"] for c in temperature_rows))

    def test_ftp_scan_wrapped_related_models(self):  # 레이저 99쪽(인쇄 92) 관련 모델 두 줄
        c = self.on_page("laser_ko", 99)[0]
        self.assertEqual(c["applicable_models"], ["DCP-L2640DW", "MFC-L2805DW", "MFC-L2885DW"])

    def test_lan_row_excludes_hl_l2464dw(self):  # 레이저 627쪽(인쇄 620) 인터페이스 사양 LAN 행
        lan = [c for c in self.on_page("laser_ko", 627) if c["chunk_type"] == "table_row" and c["text"].split("\n")[1].startswith("LAN")]
        self.assertEqual(len(lan), 1)
        self.assertNotIn("HL-L2464DW", lan[0]["applicable_models"])
        self.assertEqual(lan[0]["models_source"], "table_cell_models")

    def test_error_table_rows_have_model_group(self):  # 레이저 442쪽(인쇄 435) 오류 표
        rows = [c for c in self.on_page("laser_ko", 442) if c["chunk_type"] == "table_row"]
        self.assertTrue(rows)
        self.assertTrue(all(c["models_source"] == "model_group" for c in rows))
        self.assertTrue(any("[T1 용지 없음]" in c["text"] for c in rows))

    def test_print_speed_row_has_its_own_footnotes(self):  # 627쪽 인쇄 속도 행 ← 프린터 사양 표 각주
        row = [c for c in self.on_page("laser_ko", 627) if "단면 인쇄" in c["text"] and c["chunk_type"] == "table_row"][0]
        self.assertTrue(any("무선 LAN" in f for f in row["footnotes"]))
        self.assertFalse(any("ADF 모델만" in f for f in row["footnotes"]))  # 스캐너 표 각주가 섞이지 않음

    def test_fax_and_usb_scope_ends_at_next_subsection(self):
        for page, restricted, following in (
            (460, "팩스 사양", "복사 사양"),
            (461, "USB 플래시 드라이브 사양", "스캐너 사양"),
        ):
            with self.subTest(page=page):
                chunks = self.on_page("inkjet_ko", page)
                restricted_chunks = [c for c in chunks if c["subsection"] == restricted]
                self.assertTrue(any(c["chunk_type"] == "table_row" for c in restricted_chunks))
                self.assertTrue(all(c["applicable_models"] == ["MFC-T930DW"] for c in restricted_chunks))
                self.assertTrue(all(c["models_source"] == "subsection_scope" for c in restricted_chunks))
                self.assertTrue(any("DCP-T530DW" in c["applicable_models"] for c in chunks
                                    if c["subsection"] == following))


if __name__ == "__main__":
    unittest.main()
