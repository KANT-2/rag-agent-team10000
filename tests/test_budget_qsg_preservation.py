import pytest

from brag import official_pipeline as op


@pytest.mark.parametrize(
    "document, count, selected, expected",
    [
        ("laser_qsg_ko", 5, [0, 1, 2, 4], [0, 1, 2, 3, 4]),
        ("inkjet_qsg_ko", 5, [0, 1, 2], [0, 1, 2, 3]),
        ("laser_ko", 5, [0, 1, 2, 4], [0, 1, 2, 4]),
        ("laser_bro_ko", 5, [0, 1, 2], [0, 1, 2]),
        ("laser_qsg_ko", 5, [0, 1, 2, 3], [0, 1, 2, 3]),
        ("laser_qsg_ko", 3, [0, 1, 2], [0, 1, 2]),
    ],
)
def test_preserve_qsg_context(
    monkeypatch, document, count, selected, expected
):
    contexts = [
        {"document_id": "laser_ko"}
        for _ in range(count)
    ]

    if count >= 4:
        contexts[3]["document_id"] = document

    monkeypatch.setattr(
        op,
        "_budget_context_indices_base",
        lambda *args: selected.copy(),
    )

    assert op._budget_context_indices(
        "test question", contexts, []
    ) == expected
