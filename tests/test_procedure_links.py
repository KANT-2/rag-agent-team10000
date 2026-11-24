"""Regression tests for error procedure linking."""

import unittest

from brag.context_builder import PageIndex
from brag.procedure_links import find_procedure_link, matches_action


MODEL = "DCP-L2640DW"
OTHER = "MFC-L2885DW"

TITLE = "\ub4dc\ub7fc \uce74\uc6b4\ud130 \uc7ac\uc124\uc815"
MESSAGE = "\ub4dc\ub7fc \uad50\uccb4"
ACTION = "\ub4dc\ub7fc \uc720\ub2c8\ud2b8 \uce74\uc6b4\ud130\ub97c \uc7ac\uc124\uc815\ud558\uc2ed\uc2dc\uc624."

ERROR_LABEL = "\uc624\ub958 \uba54\uc2dc\uc9c0:"
ACTION_LABEL = "\uc870\uce58:"


def chunk(cid, page, text, models=None, scope="model_group"):
    return {
        "chunk_id": cid,
        "document_id": "test_doc",
        "page_pdf": page,
        "text": text,
        "applicable_models": models if models is not None else [MODEL],
        "models_source": scope,
    }


class ProcedureLinkTests(unittest.TestCase):

    def setUp(self):
        self.chunks = [
            chunk("error", 1, f"Error\n{ERROR_LABEL} [{MESSAGE}] | {ACTION_LABEL} {ACTION}"),
            chunk("other1", 2, "Other"),
            chunk("other2", 3, "Other"),
            chunk("other3", 4, "Other"),
            chunk("other4", 5, "Other"),
            chunk("heading", 6, TITLE + "\nIntroduction"),
            chunk("correct", 6, TITLE + "\n1. Step A\n2. Step B"),
            chunk("wrong", 6, TITLE + "\n1. Step C\n2. Step D", [OTHER]),
        ]

        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self.final = [
            {"chunk_id": c["chunk_id"], "rank": i}
            for i, c in enumerate(self.chunks[:5], 1)
        ]
        self.fused = self.final + [
            {"chunk_id": "heading", "rank": 6}
        ]
        self.question = f"{MODEL} [{MESSAGE}]"

    def link(self, question=None, models=None):
        return find_procedure_link(
            question if question is not None else self.question,
            models if models is not None else [MODEL],
            self.final,
            self.fused,
            self.by_id,
            PageIndex(self.chunks),
        )

    def test_correct_model_procedure(self):
        result = self.link()
        self.assertIsNotNone(result)
        self.assertEqual(result["procedure_ids"], ["correct"])
        self.assertEqual(result["source_id"], "error")

    def test_other_model_rejected(self):
        self.by_id["correct"]["applicable_models"] = [OTHER]
        self.assertIsNone(self.link())

    def test_unresolved_scope_rejected(self):
        self.by_id["correct"]["models_source"] = "unresolved"
        self.assertIsNone(self.link())

    def test_numbered_steps_required(self):
        self.by_id["correct"]["text"] = TITLE + "\nIntroduction"
        self.assertIsNone(self.link())

    def test_multiple_models_not_linked(self):
        self.assertIsNone(self.link(models=[MODEL, OTHER]))

    def test_different_error_not_linked(self):
        self.assertIsNone(self.link(question=f"{MODEL} [Other error]"))

    def test_action_must_match_final_operation(self):
        self.assertTrue(matches_action(TITLE, ACTION))
        self.assertFalse(
            matches_action(
                TITLE,
                ACTION + " \ubb38\uc758\ud558\uc2ed\uc2dc\uc624."
            )
        )


if __name__ == "__main__":
    unittest.main()
