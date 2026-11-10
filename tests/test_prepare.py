from src.prepare import article_is_relevant, normalized_text, split_for


def test_normalized_text_removes_case_and_punctuation() -> None:
    assert normalized_text("Myanmar's HISTORY!") == "myanmar s history"


def test_article_relevance_is_auditable() -> None:
    records = [{"text": "Myanmar is also known as Burma."}]
    relevant, audit = article_is_relevant("A regional article", records, 2, 0.5)
    assert relevant
    assert audit["relevance_tier"] == "contextual"

    relevant, audit = article_is_relevant(
        "Unrelated subject", [{"text": "No geographic connection here."}], 2, 0.5
    )
    assert not relevant
    assert audit["relevance_tier"] == "weak"


def test_split_is_deterministic() -> None:
    splits = {"train": 0.9, "validation": 0.05, "test": 0.05}
    assert split_for("Myanmar", 2026, splits) == split_for("Myanmar", 2026, splits)
