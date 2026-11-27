"""화면(app/screen_b.py)의 DOC_ID 매핑: eval/ 문항 파일의 정답 문서 ID 가 모두 공식 ID(DOC_NAME)로 이어져야
[근거 쪽 일치] 자동 확인이 '불일치'로 잘못 보이지 않는다(2026-11-27 조영우 리뷰 제안)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class ScreenDocIds(unittest.TestCase):
    def test_every_gold_document_id_maps_to_an_official_name(self):
        from app import screen_b
        unmapped = set()
        for path in sorted((ROOT / "eval").glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                for item in json.loads(line).get("gold_evidence") or []:
                    doc = item.get("document_id") if isinstance(item, dict) else None
                    if doc and screen_b.DOC_ID.get(doc, doc) not in screen_b.DOC_NAME:
                        unmapped.add((path.name, doc))
        self.assertEqual(unmapped, set())


if __name__ == "__main__":
    unittest.main()
