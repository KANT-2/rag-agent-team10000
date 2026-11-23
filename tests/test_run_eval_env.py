"""공식 평가 실행기가 .env를 API 호출 전에 읽는지 확인한다 (외부 요청 없음)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_eval  # noqa: E402


class EvalDotenvTest(unittest.TestCase):
    def test_loads_project_env_before_questions_and_warmup(self):
        events = []

        def fake_load_dotenv(path, *, override):
            self.assertEqual(path, ROOT / ".env")
            self.assertFalse(override)  # 이미 설정된 키를 덮어쓰지 않는다.
            events.append("dotenv")
            return True

        def fake_load_questions(*_args):
            self.assertEqual(events, ["dotenv"])
            return [], 0  # 실제 생성·임베딩 호출 전에 종료

        with patch.object(run_eval, "load_dotenv", side_effect=fake_load_dotenv), \
             patch.object(run_eval, "load_questions", side_effect=fake_load_questions), \
             patch.object(sys, "argv", ["run_eval.py", "--questions", "eval/dev_questions.jsonl"]):
            self.assertEqual(run_eval.main(), 1)

        self.assertEqual(events, ["dotenv"])


if __name__ == "__main__":
    unittest.main()
