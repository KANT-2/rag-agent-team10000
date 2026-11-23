"""Streamlit 화면 뼈대 테스트 (브라우저 없이 실행). 실행: python -m unittest discover -s tests -v
streamlit 이 설치돼 있지 않으면 건너뛴다.
"""
import os
import unittest
from pathlib import Path
from unittest import mock

# 화면 테스트는 빠르게 BM25 로 돈다 (기본 C 구성은 큰 모델이 필요)
os.environ.setdefault("BRAG_RETRIEVER", "bm25")
os.environ.setdefault("BRAG_GENERATOR", "none")  # 테스트는 생성 API(과금·네트워크)를 부르지 않는다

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
        self.assertIn("적용 모델", list(at.dataframe[0].value.columns))
        self.assertIn("생성 모델", [m.label for m in at.metric])

    def test_generator_picker_explains_locked_models(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):  # Claude 키 없음 → Claude 모델은 잠김
            at = AppTest.from_file(APP, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(len(at.sidebar.multiselect), 1)    # 생성 모델 선택
        captions = " ".join(c.value for c in at.sidebar.caption)
        self.assertIn("사용 불가", captions)
        self.assertIn("Claude", captions)

    def test_two_generators_share_the_same_evidence(self):
        if not CHUNKS.exists():
            self.skipTest("조각 없음")
        at = AppTest.from_file(APP, default_timeout=60).run()
        at.sidebar.multiselect[0].set_value(["none", "extractive"]).run()
        at.text_area[0].input("T830 잉크 충전 방법").run()
        at.button[0].click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(len(at.dataframe), 2)               # 모델별 근거 표 2개
        self.assertIn("같은 근거", " ".join(c.value for c in at.caption))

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
