"""Build a resumable, category-discovered Wikipedia corpus near a token target."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from collections import Counter, deque
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import requests

from src.scrape import (
    DEFAULT_USER_AGENT,
    LICENSE,
    WikipediaClient,
    extract_paragraphs,
    load_config,
    make_record,
    topic_for,
)

MYANMAR_CATEGORY_TERMS = {
    "myanmar", "burma", "burmese", "bamar", "kachin", "karen", "kayin",
    "kayah", "chin", "mon", "rakhine", "rohingya", "shan", "kokang",
    "palaung", "pa'o", "arakan", "yangon", "mandalay", "naypyidaw",
    "ayeyarwady", "irrawaddy", "sagaing", "tanintharyi", "taungoo",
    "konbaung", "bagan", "pagan", "pyu", "hanthawaddy",
}


def relevant_subcategory(title: str) -> bool:
    """Prevent recursive category traversal from drifting outside Myanmar."""
    value = title.removeprefix("Category:").casefold()
    return any(re.search(rf"\b{re.escape(term)}\b", value) for term in MYANMAR_CATEGORY_TERMS)


def category_members(client: WikipediaClient, category: str) -> list[dict[str, Any]]:
    """Read every article and subcategory in one MediaWiki category."""
    members: list[dict[str, Any]] = []
    continuation: str | None = None
    while True:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": category,
            "cmnamespace": "0|14",
            "cmlimit": "max",
            "format": "json",
            "formatversion": "2",
        }
        if continuation:
            params["cmcontinue"] = continuation
        response = client.session.get(
            client.api_url, params=params, timeout=client.timeout
        )
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise ValueError(payload["error"].get("info", str(payload["error"])))
        members.extend(payload["query"]["categorymembers"])
        continuation = payload.get("continue", {}).get("cmcontinue")
        if not continuation:
            return members


def discover_pages(
    client: WikipediaClient,
    categories: dict[str, list[str]],
    max_depth: int,
    delay: float,
) -> list[dict[str, str]]:
    """BFS category trees and retain the first topic provenance for each article."""
    pages: dict[str, str] = {}
    seen_categories: set[str] = set()
    queue = deque(
        (category, topic, 0)
        for topic, roots in categories.items()
        for category in roots
    )
    while queue:
        category, root_topic, depth = queue.popleft()
        if category in seen_categories:
            continue
        seen_categories.add(category)
        try:
            members = category_members(client, category)
        except (requests.RequestException, ValueError, KeyError) as exc:
            print(f"[discover] {category}: ERROR {exc}", flush=True)
            continue
        for member in members:
            title = member["title"]
            if int(member["ns"]) == 0:
                pages.setdefault(title, root_topic)
            elif depth < max_depth and relevant_subcategory(title):
                queue.append((title, root_topic, depth + 1))
        print(
            f"[discover] depth={depth} categories={len(seen_categories)} "
            f"pages={len(pages)} {category}",
            flush=True,
        )
        time.sleep(delay)
    return [{"title": title, "fallback_topic": topic} for title, topic in pages.items()]


def resolved_topic(title: str, section: str, fallback_topic: str) -> str:
    topic = topic_for(title, section)
    return fallback_topic if topic == "other" else topic


def write_manifest(
    *, output_dir: Path, config: dict[str, Any], pages_found: int,
    completed: set[str], seen_page_ids: set[int],
    errors: list[dict[str, str]], paragraph_count: int,
    words: int, characters: int, topic_counts: Counter[str], started_at: str,
) -> dict[str, Any]:
    records_path = output_dir / "paragraphs.jsonl"
    manifest = {
        "source": "Wikipedia",
        "language": config.get("language", "en"),
        "license": LICENSE,
        "started_at": started_at,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "discovered_pages": pages_found,
        "completed_pages": len(completed),
        "paragraphs": paragraph_count,
        "words": words,
        "characters": characters,
        "estimated_tokens": characters // 4,
        "target_estimated_tokens": int(config["target_estimated_tokens"]),
        "topic_counts": dict(sorted(topic_counts.items())),
        "errors": errors,
        "sha256": hashlib.sha256(records_path.read_bytes()).hexdigest(),
        "estimate_note": "characters/4; exact count requires the trained tokenizer",
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    state = {
        "started_at": started_at,
        "completed_titles": sorted(completed),
        "seen_page_ids": sorted(seen_page_ids),
        "errors": errors,
        "paragraphs": paragraph_count,
        "words": words,
        "characters": characters,
        "topic_counts": dict(topic_counts),
    }
    (output_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def collect_large(config: dict[str, Any], user_agent: str) -> dict[str, Any]:
    language = str(config.get("language", "en"))
    delay = float(config.get("delay_seconds", 0.2))
    min_words = int(config.get("min_words", 35))
    max_pages = int(config.get("max_pages", 10000))
    target = int(config.get("target_estimated_tokens", 10_000_000))
    output_dir = Path(config.get("output_dir", "data/raw/wikipedia_10m"))
    output_dir.mkdir(parents=True, exist_ok=True)
    records_path = output_dir / "paragraphs.jsonl"
    pages_path = output_dir / "discovered_pages.json"
    state_path = output_dir / "state.json"
    client = WikipediaClient(language, user_agent)

    if pages_path.exists():
        pages = json.loads(pages_path.read_text(encoding="utf-8"))
        print(f"[resume] loaded {len(pages)} discovered pages", flush=True)
    else:
        categories = config.get("categories")
        if not isinstance(categories, dict):
            raise ValueError("Large config requires a 'categories' mapping")
        pages = discover_pages(
            client, categories, int(config.get("category_depth", 3)), delay
        )
        pages_path.write_text(
            json.dumps(pages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"[discover] saved {len(pages)} article titles", flush=True)

    if state_path.exists() and records_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        completed = set(state["completed_titles"])
        seen_page_ids = {int(value) for value in state.get("seen_page_ids", [])}
        errors = list(state.get("errors", []))
        paragraph_count = int(state["paragraphs"])
        words = int(state["words"])
        characters = int(state["characters"])
        topic_counts = Counter(state["topic_counts"])
        started_at = state["started_at"]
        mode = "a"
        print(
            f"[resume] pages={len(completed)} estimated_tokens={characters // 4:,}",
            flush=True,
        )
    else:
        completed, seen_page_ids, errors = set(), set(), []
        paragraph_count = words = characters = 0
        topic_counts: Counter[str] = Counter()
        started_at = datetime.now(timezone.utc).isoformat()
        mode = "w"

    candidates = pages[:max_pages]
    with records_path.open(mode, encoding="utf-8") as handle:
        for position, candidate in enumerate(candidates, start=1):
            requested_title = candidate["title"]
            if requested_title in completed:
                continue
            if characters // 4 >= target:
                break
            try:
                page = client.fetch(requested_title)
                title = page["title"]
                page_id = int(page["pageid"])
                if page_id in seen_page_ids:
                    completed.add(requested_title)
                    print(
                        f"[{position}/{len(candidates)}] {requested_title}: "
                        f"duplicate redirect -> {title}; skipped",
                        flush=True,
                    )
                    continue
                extracted = extract_paragraphs(page["text"], min_words)
                retrieved_at = datetime.now(timezone.utc).isoformat()
                for index, (section, text) in enumerate(extracted):
                    record = make_record(
                        title=title,
                        page_id=page_id,
                        revision_id=int(page["revid"]),
                        index=index,
                        section=section,
                        text=text,
                        language=language,
                        retrieved_at=retrieved_at,
                    )
                    topic = resolved_topic(title, section, candidate["fallback_topic"])
                    data = asdict(record)
                    data["topic"] = topic
                    data["control_token"] = f"<topic:{topic}>"
                    serialized = json.dumps(data, ensure_ascii=False)
                    handle.write(serialized + "\n")
                    paragraph_count += 1
                    words += record.words
                    characters += len(f"<topic:{topic}> {text}")
                    topic_counts[topic] += 1
                handle.flush()
                completed.add(requested_title)
                seen_page_ids.add(page_id)
                print(
                    f"[{position}/{len(candidates)}] {title}: {len(extracted)} paras; "
                    f"~{characters // 4:,}/{target:,} tokens",
                    flush=True,
                )
            except (requests.RequestException, ValueError, KeyError) as exc:
                errors.append({"title": requested_title, "error": str(exc)})
                completed.add(requested_title)
                print(f"[{position}] {requested_title}: ERROR {exc}", flush=True)
            if len(completed) % 25 == 0:
                write_manifest(
                    output_dir=output_dir, config=config, pages_found=len(pages),
                    completed=completed, seen_page_ids=seen_page_ids, errors=errors,
                    paragraph_count=paragraph_count, words=words,
                    characters=characters, topic_counts=topic_counts,
                    started_at=started_at,
                )
            time.sleep(delay)

    return write_manifest(
        output_dir=output_dir, config=config, pages_found=len(pages),
        completed=completed, seen_page_ids=seen_page_ids, errors=errors,
        paragraph_count=paragraph_count,
        words=words, characters=characters, topic_counts=topic_counts,
        started_at=started_at,
    )


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/data_large.yaml"))
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    manifest = collect_large(
        config, os.environ.get("WIKIMEDIA_USER_AGENT", DEFAULT_USER_AGENT)
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
