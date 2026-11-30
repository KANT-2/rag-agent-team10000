import json
import tempfile
import unittest
from pathlib import Path

from app import screen_sessions as sessions
from app.screen_support import save_result


def record(rid, question, archived=False):
    return {"request_id": rid, "question": question, "created_at": "2026-11-30T10:00:00+09:00",
            "archived": archived, "body": {"answer": "답", "abstained": False, "evidence": [],
            "retrieved_chunk_ids": [], "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}}}


class SessionStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_migration_does_not_modify_results_and_writes_hash_manifest(self):
        r1 = record("screen-old1", "첫 질문")
        r2 = record("screen-old2", "둘째 질문", archived=True)
        for value in (r1, r2):
            save_result(self.root, value)
        before = {p: p.read_bytes() for p in self.root.rglob("result.json")}
        found, skipped = sessions.load_sessions(self.root, [r1, r2])
        self.assertEqual(skipped, 0)
        self.assertEqual(len(found), 2)
        self.assertEqual({r for s in found for r in s["request_ids"]}, {"screen-old1", "screen-old2"})
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("result.json")})
        manifest = json.loads((self.root / "runs/screen_sessions/migration_v1.json").read_text(encoding="utf-8"))
        self.assertTrue(all(row["result_sha256"] for row in manifest["records"]))

    def test_create_auto_title_rename_pin_archive_restore_and_search(self):
        session = sessions.create_session(self.root)
        r = record("screen-new1", "HL-L2464DW의 아주 긴 첫 질문을 자동 제목으로 만들 수 있나요?")
        session = sessions.add_record(self.root, session["session_id"], r)
        self.assertTrue(session["title"].endswith("…"))
        session = sessions.rename_session(self.root, session["session_id"], "  프린터 설정  ")
        self.assertEqual(session["title"], "프린터 설정")
        self.assertTrue(sessions.set_pinned(self.root, session["session_id"], True)["pinned"])
        self.assertTrue(sessions.set_archived(self.root, session["session_id"], True)["archived"])
        self.assertFalse(sessions.set_archived(self.root, session["session_id"], False)["archived"])
        all_sessions, _ = sessions.load_sessions(self.root, [r])
        self.assertEqual(sessions.search_sessions(all_sessions, [r], "2464dw", "전체")[0]["session_id"], session["session_id"])

    def test_orphan_recovery_and_condition_unknown_are_explicit(self):
        existing = sessions.create_session(self.root, "기존")
        orphan = record("screen-orphan", "복구 질문")
        found, _ = sessions.load_sessions(self.root, [orphan])
        recovered = next(s for s in found if s["session_id"] != existing["session_id"])
        self.assertEqual(recovered["origin"], "orphan_recovery")
        self.assertEqual(sessions.condition_summary([orphan])["pipeline_version"], "미확인")


if __name__ == "__main__":
    unittest.main()
