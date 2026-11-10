from src.scrape import clean_text, extract_paragraphs, topic_for


def test_clean_text_preserves_myanmar_unicode() -> None:
    assert clean_text("မြန်မာနိုင်ငံ  သည် [12] လှပသည်။") == "မြန်မာနိုင်ငံ သည် လှပသည်။"
    assert clean_text("Myanmar , [ e ] officially ( a country ) .") == (
        "Myanmar, officially (a country)."
    )


def test_topic_uses_page_and_section() -> None:
    assert topic_for("Myanmar", "History") == "history"
    assert topic_for("Economy of Myanmar", "Lead") == "economy"
    assert topic_for("Myanmar", "Lead") == "overview"
    assert topic_for("Myanmar", "Taungoo and Konbaung dynasties") == "history"
    assert topic_for("Myanmar", "Early city-states") == "history"


def test_extracts_long_prose_and_skips_references() -> None:
    long_text = " ".join(["Myanmar has varied landscapes and a complex past."] * 6)
    html = f"""
        <div>
          <p>Too short.</p>
          <h2><span class="mw-headline">Geography</span></h2>
          <p>{long_text}</p>
          <h2><span class="mw-headline">References</span></h2>
          <p>{long_text}</p>
        </div>
    """
    assert extract_paragraphs(html, min_words=20) == [("Geography", long_text)]
