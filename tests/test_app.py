"""Streamlit 화면 뼈대 테스트 (브라우저 없이 실행). 실행: python -m unittest discover -s tests -v
streamlit 이 설치돼 있지 않으면 건너뛴다.
"""
import os
import unittest
from pathlib import Path

# 화면 테스트는 빠르게 BM25 로 돈다 (기본 C 구성은 큰 모델이 필요)
os.environ.setdefault("BRAG_RETRIEVER", "bm25")

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
CHUNKS = Path(__file__).resolve().parents[1] / "data" / "processed" / "chunks.jsonl"

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None


@unittest.skipIf(AppTest is None, "streamlit 미설치")
class StreamlitApp(unittest.TestCase):
    def run_app(self, pipeline_index, text):
        at = AppTest.from_file(APP, default_timeout=30).run()
        at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[pipeline_index]).run()
        at.text_area[0].input(text).run()
        at.button[0].click().run()
        self.assertFalse(at.exception, at.exception)
        return at

    def test_demo_answer_shows_status_and_citation(self):
        at = self.run_app(1, "DCP-T830DW에 다용도 용지함이 있나요?")
        self.assertIn("정상 답변", " ".join(s.value for s in at.success))
        self.assertEqual(len(at.dataframe), 1)

    def test_real_pipeline_shows_search_result_or_clear_error(self):
        at = self.run_app(0, "T830 잉크 충전 방법")
        if CHUNKS.exists():   # 조각이 있으면 실제 근거 표가 나온다 (생성 모델은 아직 미연결)
            self.assertIn("정상 답변", " ".join(s.value for s in at.success))
            self.assertEqual(len(at.dataframe), 1)
        else:
            self.assertIn("검색 오류", " ".join(e.value for e in at.error))

    def test_out_of_scope_model(self):
        at = self.run_app(0, "DCP-T735DW 잉크 충전 방법")
        self.assertIn("근거 부족", " ".join(w.value for w in at.warning))


if __name__ == "__main__":
    unittest.main()
