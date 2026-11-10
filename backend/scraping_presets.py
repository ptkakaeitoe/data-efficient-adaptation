"""Ready-to-run Wikipedia collections shared by the API and dashboard."""
import os
from copy import deepcopy


def default_user_agent():
    return os.environ.get("WIKIMEDIA_USER_AGENT", "MyanmarModelStudio/0.1 (local educational Wikipedia collector)")


CATEGORY_TOPICS = {
    "Category:Myanmar": "overview",
    "Category:History of Myanmar": "history",
    "Category:Geography of Myanmar": "geography",
    "Category:Culture of Myanmar": "culture",
    "Category:Demographics of Myanmar": "people",
    "Category:Ethnic groups in Myanmar": "people",
    "Category:Economy of Myanmar": "economy",
    "Category:Politics of Myanmar": "politics",
    "Category:Environment of Myanmar": "nature",
    "Category:Fauna of Myanmar": "nature",
}


def preset(identifier, label, description, pages, *, mode="pages", limit=None, depth=0):
    return {"id": identifier, "label": label, "description": description,
            "settings": {"name": f"myanmar-{identifier}", "mode": mode, "pages": pages,
                         "max_pages": limit or len(pages), "min_words": 35,
                         "delay_seconds": 0.5, "category_depth": depth}}


PRESETS = [
    preset("quick-start", "Quick start", "3 core articles", ["Myanmar", "History of Myanmar", "Geography of Myanmar"]),
    preset("essentials", "Myanmar essentials", "11 articles across topics", [
        "Myanmar", "Geography of Myanmar", "History of Myanmar", "Culture of Myanmar",
        "Demographics of Myanmar", "Economy of Myanmar", "Politics of Myanmar",
        "Biodiversity of Myanmar", "Languages of Myanmar", "Burmese cuisine", "Music of Myanmar"]),
    preset("culture", "Culture & language", "4 focused articles", [
        "Culture of Myanmar", "Languages of Myanmar", "Burmese cuisine", "Music of Myanmar"]),
    preset("history", "History", "Up to 100 articles", ["Category:History of Myanmar"], mode="categories", limit=100, depth=1),
    preset("geography", "Geography", "Up to 100 articles", ["Category:Geography of Myanmar"], mode="categories", limit=100, depth=1),
    preset("broad", "Broad collection", "Up to 500 articles across topics", list(CATEGORY_TOPICS), mode="categories", limit=500, depth=1),
]


def list_presets():
    return deepcopy(PRESETS)


def get_preset(identifier):
    for item in PRESETS:
        if item["id"] == identifier:
            return deepcopy(item)
    raise ValueError("Unknown scraping preset")
