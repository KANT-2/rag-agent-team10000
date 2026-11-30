import unittest
from unittest.mock import patch

from app.screen_b import comparison_compatibility, render_report_trend, report_time, report_trend, report_version


class ReportComparisonTests(unittest.TestCase):
    def meta(self):
        return {"questions_sha256": "abc", "question_ids": ["Q1", "Q2"],
                "eval_config": {"timeout_s": 60, "max_retries": 1, "hit_k": 5},
                "config_hash": "pipeline-a"}

    def test_same_evaluation_conditions_allow_pipeline_comparison(self):
        left, right = self.meta(), self.meta()
        right["config_hash"] = "pipeline-b"
        self.assertTrue(comparison_compatibility(left, right)[0])

    def test_different_or_unknown_evaluation_conditions_are_blocked(self):
        for change in (
            lambda value: value.update(questions_sha256="different"),
            lambda value: value.update(question_ids=["Q2", "Q1"]),
            lambda value: value.update(eval_config={"timeout_s": 30}),
            lambda value: value.update(grading_version="manual-v2"),
            lambda value: value.pop("questions_sha256"),
        ):
            left, right = self.meta(), self.meta()
            change(right)
            self.assertFalse(comparison_compatibility(left, right)[0])

    def test_report_date_uses_kst_and_version_uses_saved_metadata(self):
        self.assertEqual(report_time({"started_at": "2026-11-23T17:00:00Z"}).date().isoformat(), "2026-11-24")
        self.assertIsNone(report_time({"started_at": "invalid"}))
        self.assertEqual(report_version({"git": {"commit": "git-sha"}, "config_hash": "cfg"}), "git-sha")
        self.assertEqual(report_version({"config_hash": "cfg"}), "cfg")
        self.assertEqual(report_version({}), "미확인")

    def test_trend_uses_only_matching_dated_records_and_keeps_missing_values(self):
        files = {
            "new": {"answer_accuracy": .9, "hit_at_5": 1.0},
            "old": {"answer_accuracy": 0, "evidence_accuracy": .8},
            "missing": {"answer_accuracy": .4},
            "different": {"answer_accuracy": .1},
            "no_metrics": {},
        }
        metadata = {name: self.meta() for name in files}
        metadata["new"]["started_at"] = "2026-11-29T12:00:00+09:00"
        metadata["old"]["started_at"] = "2026-11-28T12:00:00+09:00"
        metadata["different"].update(started_at=metadata["old"]["started_at"], grading_version="different")
        metadata["no_metrics"]["started_at"] = metadata["old"]["started_at"]
        points = report_trend(files, metadata, list(files), "new")
        self.assertEqual([point["실행 ID"] for point in points], ["old", "new"])
        self.assertEqual(points[0]["답변 정확도"], 0)
        self.assertIsNone(points[0]["Hit@5"])
        self.assertIsNone(points[1]["근거 정확도"])
        with patch("app.screen_b.st.altair_chart") as render, patch("app.screen_b.st.markdown"), patch("app.screen_b.st.caption"):
            render_report_trend(points)
            spec = render.call_args.args[0].to_dict()
        plotted = spec["data"]["values"]
        self.assertEqual([point["비율"] for point in plotted], [0, .9])
        self.assertEqual({point["지표"] for point in plotted}, {"답변 정확도"})


if __name__ == "__main__":
    unittest.main()
