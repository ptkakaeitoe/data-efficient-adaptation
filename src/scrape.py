"""Collect Myanmar-related paragraphs from Wikipedia through MediaWiki's API."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

import requests
import yaml
from bs4 import BeautifulSoup, Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_TEMPLATE = "https://{language}.wikipedia.org/w/api.php"
LICENSE = "CC BY-SA 4.0"
DEFAULT_USER_AGENT = (
    "MyanmarTopicLM/0.1 (educational corpus builder; "
    "https://github.com/openai/codex)"
)
WHITESPACE = re.compile(r"\s+")
CITATION = re.compile(r"\[\s*(?:\d+|note\s+\d+|[a-z])\s*\]", re.IGNORECASE)
SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([,.;:!?%)\]])")
SPACE_AFTER_OPENING = re.compile(r"([(\[])\s+")

TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "history": (
        "history", "ancient", "colonial", "dynasty", "dynasties", "kingdom",
        "war", "independence", "british burma", "liberalisation", "city-state",
        "conflict", "timeline",
    ),
    "geography": (
        "geography", "location", "boundary", "climate", "river", "mountain",
        "region", "state", "division", "city", "transport",
    ),
    "culture": (
        "culture", "religion", "festival", "literature", "music", "art",
        "cuisine", "food", "sport", "media", "cinema", "film", "internet",
        "custom", "etymology",
    ),
    "people": (
        "demographic", "people", "ethnic", "population", "language",
        "education", "health", "society",
    ),
    "economy": (
        "economy", "economic", "agriculture", "industry", "industries",
        "extractive", "trade", "tourism", "energy", "finance",
        "telecommunication",
    ),
    "politics": (
        "politic", "government", "administration", "constitution", "election",
        "law", "foreign relations", "human rights", "military", "crime",
    ),
    "nature": (
        "biodiversity", "wildlife", "ecology", "environment", "forest", "fauna",
        "flora", "protected area",
    ),
}

SKIP_SECTIONS = {
    "see also", "references", "notes", "citations", "sources", "bibliography",
    "further reading", "external links", "gallery",
}


@dataclass(frozen=True)
class Paragraph:
    id: str
    topic: str
    control_token: str
    title: str
    section: str
    url: str
    source: str
    license: str
    language: str
    revision_id: int
    retrieved_at: str
    words: int
    text: str


def clean_text(text: str) -> str:
    """Normalize prose while preserving Unicode, including Myanmar script."""
    text = WHITESPACE.sub(" ", CITATION.sub("", text)).strip()
    text = SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    return SPACE_AFTER_OPENING.sub(r"\1", text)


def topic_for(title: str, section: str) -> str:
    """Assign one transparent, deterministic topic from page and section names."""
    value = f"{title} {section}".casefold()
    scores = {
        topic: sum(
            (2 if " " in keyword or "-" in keyword else 1)
            for keyword in keywords
            if keyword in value
        )
        for topic, keywords in TOPIC_KEYWORDS.items()
    }
    best_topic, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score:
        return best_topic
    if title.casefold() == "myanmar" and section.casefold() in {"", "lead"}:
        return "overview"
    return "other"


def extract_paragraphs(html: str, min_words: int) -> list[tuple[str, str]]:
    """Return ``(section, paragraph)`` pairs from MediaWiki parser HTML."""
    soup = BeautifulSoup(html, "html.parser")
    output: list[tuple[str, str]] = []
    section = "Lead"
    skip = False

    for element in soup.find_all(["h2", "h3", "h4", "p"]):
        if not isinstance(element, Tag):
            continue
        if element.name in {"h2", "h3", "h4"}:
            headline = element.select_one(".mw-headline")
            section = clean_text((headline or element).get_text(" ", strip=True))
            skip = section.casefold() in SKIP_SECTIONS
            continue
        if skip:
            continue
        text = clean_text(element.get_text(" ", strip=True))
        if len(text.split()) >= min_words:
            output.append((section, text))
    return output


class WikipediaClient:
    def __init__(self, language: str, user_agent: str, timeout: float = 30.0):
        self.language = language
        self.timeout = timeout
        self.api_url = API_TEMPLATE.format(language=language)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        retry = Retry(
            total=4,
            backoff_factor=1.0,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def fetch(self, title: str) -> dict[str, Any]:
        response = self.session.get(
            self.api_url,
            params={
                "action": "parse",
                "page": title,
                "prop": "text|revid",
                "redirects": "1",
                "format": "json",
                "formatversion": "2",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise ValueError(payload["error"].get("info", str(payload["error"])))
        return payload["parse"]


def make_record(
    *, title: str, page_id: int, revision_id: int, index: int, section: str,
    text: str, language: str, retrieved_at: str,
) -> Paragraph:
    topic = topic_for(title, section)
    return Paragraph(
        id=f"{language}wiki-{page_id}-{index}",
        topic=topic,
        control_token=f"<topic:{topic}>",
        title=title,
        section=section,
        url=f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
        source="Wikipedia",
        license=LICENSE,
        language=language,
        revision_id=revision_id,
        retrieved_at=retrieved_at,
        words=len(text.split()),
        text=text,
    )


def collect(config: dict[str, Any], user_agent: str) -> dict[str, Any]:
    language = str(config.get("language", "en"))
    min_words = int(config.get("min_words", 35))
    delay = float(config.get("delay_seconds", 0.5))
    pages = list(config["pages"])[: int(config.get("max_pages", 20))]
    output_dir = Path(config.get("output_dir", "data/raw/wikipedia"))
    output_dir.mkdir(parents=True, exist_ok=True)
    records_path = output_dir / "paragraphs.jsonl"
    manifest_path = output_dir / "manifest.json"
    client = WikipediaClient(language, user_agent)
    retrieved_at = datetime.now(timezone.utc).isoformat()
    records: list[Paragraph] = []
    errors: list[dict[str, str]] = []

    for position, requested_title in enumerate(pages):
        try:
            page = client.fetch(requested_title)
            title = page["title"]
            paragraphs = extract_paragraphs(page["text"], min_words)
            for index, (section, text) in enumerate(paragraphs):
                records.append(make_record(
                    title=title,
                    page_id=int(page["pageid"]),
                    revision_id=int(page["revid"]),
                    index=index,
                    section=section,
                    text=text,
                    language=language,
                    retrieved_at=retrieved_at,
                ))
            print(f"[{position + 1}/{len(pages)}] {title}: {len(paragraphs)} paragraphs")
        except (requests.RequestException, ValueError, KeyError) as exc:
            errors.append({"title": requested_title, "error": str(exc)})
            print(f"[{position + 1}/{len(pages)}] {requested_title}: ERROR {exc}")
        if position + 1 < len(pages):
            time.sleep(delay)

    with records_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")

    topic_counts: dict[str, int] = {}
    for record in records:
        topic_counts[record.topic] = topic_counts.get(record.topic, 0) + 1
    content_hash = hashlib.sha256(records_path.read_bytes()).hexdigest()
    manifest = {
        "source": "Wikipedia",
        "language": language,
        "license": LICENSE,
        "retrieved_at": retrieved_at,
        "requested_pages": len(pages),
        "successful_pages": len(pages) - len(errors),
        "paragraphs": len(records),
        "words": sum(record.words for record in records),
        "topic_counts": dict(sorted(topic_counts.items())),
        "sha256": content_hash,
        "errors": errors,
        "configuration": {
            "min_words": min_words,
            "delay_seconds": delay,
            "pages": pages,
        },
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise ValueError("Config must be a mapping")
    return config


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/data.yaml"))
    parser.add_argument("--max-pages", type=int, help="Override config for a small run")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    if args.max_pages is not None:
        config["max_pages"] = args.max_pages
    user_agent = os.environ.get("WIKIMEDIA_USER_AGENT", DEFAULT_USER_AGENT)
    manifest = collect(config, user_agent)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0 if not manifest["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
