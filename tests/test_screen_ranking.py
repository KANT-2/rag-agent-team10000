
import unittest

from app.screen_question import returned_ranking_metrics


def record(ids, gold):
    return {
        "body": {"retrieved_chunk_ids": ids},
        "reference": {"gold": gold},
    }


class ReturnedRankingTests(unittest.TestCase):

    def test_correct_metrics(self):
        r = record(
            ["A#p1#01", "A#p2#01", "A#p3#01",
             "B#p7#01", "B#p9#01"],
            [["A", 2], ["B", 7], ["B", 8]],
        )
        m = returned_ranking_metrics(r)
        self.assertEqual(m["hit_at_5"], 1)
        self.assertAlmostEqual(m["recall_at_5"], 2 / 3)
        self.assertAlmostEqual(m["precision_at_5"], 2 / 5)
        self.assertEqual(m["rr_at_20"], .5)

    def test_duplicate_pages(self):
        r = record(
            ["A#p1#01", "A#p1#02", "A#p2#01",
             "A#p9#01", "B#p7#01"],
            [["A", 2], ["B", 7]],
        )
        m = returned_ranking_metrics(r)
        self.assertEqual(m["recall_at_5"], 1)
        self.assertEqual(m["precision_at_5"], .5)
        self.assertAlmostEqual(m["rr_at_20"], 1 / 3)

    def test_hit_at_rank_six(self):
        ids = [f"A#p{i}#01" for i in range(1, 7)]
        m = returned_ranking_metrics(
            record(ids, [["A", 6]])
        )
        self.assertEqual(m["hit_at_5"], 0)
        self.assertEqual(m["recall_at_5"], 0)
        self.assertEqual(m["precision_at_5"], 0)
        self.assertAlmostEqual(m["rr_at_20"], 1 / 6)

    def test_rank_limit_twenty(self):
        ids = [f"A#p{i}#01" for i in range(1, 22)]
        m = returned_ranking_metrics(
            record(ids, [["A", 21]])
        )
        self.assertEqual(m["rr_at_20"], 0)

    def test_missing_gold(self):
        self.assertEqual(
            returned_ranking_metrics(
                record(["A#p1#01"], [])
            ),
            {},
        )

    def test_invalid_chunk_id(self):
        for cid in ["invalid", "A#p0#01", "A#p1#bad"]:
            with self.subTest(cid=cid):
                self.assertEqual(
                    returned_ranking_metrics(
                        record([cid], [["A", 1]])
                    ),
                    {},
                )


if __name__ == "__main__":
    unittest.main()
