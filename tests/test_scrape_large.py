from src.scrape_large import relevant_subcategory, resolved_topic


def test_category_topic_is_only_a_fallback() -> None:
    assert resolved_topic("Yangon", "History", "geography") == "history"
    assert resolved_topic("Yangon", "Lead", "geography") == "geography"


def test_recursive_categories_remain_myanmar_specific() -> None:
    assert relevant_subcategory("Category:Kachin culture")
    assert relevant_subcategory("Category:History of Myanmar by period")
    assert not relevant_subcategory("Category:Naga people")
    assert not relevant_subcategory("Category:Meitei people")
    assert not relevant_subcategory("Category:Chinese culture")
