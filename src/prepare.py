"""Validate, filter, deduplicate, and split raw paragraphs by Wikipedia article."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

import yaml

REQUIRED_FIELDS = {
    "id", "topic", "control_token", "title", "url", "revision_id", "text",
}
VALID_TOPICS = {
    "overview", "history", "geography", "culture", "people", "economy",
    "politics", "nature", "other",
}
RELEVANCE_TERMS = (
    "myanmar", "burma", "burmese", "bamar", "yangon", "rangoon", "mandalay",
    "naypyidaw", "ayeyarwady", "irrawaddy", "kachin", "karen", "kayin",
    "kayah", "chin", "mon state", "rakhine", "arakan", "shan state",
    "sagaing", "tanintharyi", "taungoo", "konbaung", "bagan", "pagan kingdom",
    "pyu", "hanthawaddy", "tatmadaw", "rohingya",
)
WORD = re.compile(r"[^\W_]+", re.UNICODE)


def normalized_text(text: str) -> str:
    """Normalize case and punctuation for conservative exact deduplication."""
    return " ".join(WORD.findall(text.casefold()))


def relevance_mentions(text: str) -> int:
    value = text.casefold()
    return sum(len(re.findall(rf"\b{re.escape(term)}\b", value)) for term in RELEVANCE_TERMS)


def article_is_relevant(
    title: str,
    records: list[dict[str, Any]],
    minimum_mentions: int,
    minimum_density: float,
) -> tuple[bool, dict[str, float | int | str]]:
    """Classify article relevance and return auditable scoring information."""
    title_mentions = relevance_mentions(title)
    text = " ".join(str(record["text"]) for record in records)
    mentions = relevance_mentions(text)
    words = max(1, len(text.split()))
    density = mentions * 1000 / words
    if title_mentions:
        tier = "strong_title"
    elif mentions >= minimum_mentions and density >= minimum_density:
        tier = "contextual"
    else:
        tier = "weak"
    return tier != "weak", {
        "relevance_tier": tier,
        "relevance_mentions": mentions,
        "mentions_per_1000_words": round(density, 3),
    }


def split_for(title: str, seed: int, splits: dict[str, float]) -> str:
    """Deterministically assign all paragraphs from an article to one split."""
    number = int.from_bytes(
        hashlib.sha256(f"{seed}:{title}".encode()).digest()[:8], "big"
    ) / 2**64
    train_edge = float(splits["train"])
    validation_edge = train_edge + float(splits["validation"])
    if number < train_edge:
        return "train"
    if number < validation_edge:
        return "validation"
    return "test"


def validate_config(config: dict[str, Any]) -> None:
    splits = config.get("splits", {})
    if set(splits) != {"train", "validation", "test"}:
        raise ValueError("splits must contain train, validation, and test")
    if abs(sum(float(value) for value in splits.values()) - 1.0) > 1e-9:
        raise ValueError("split proportions must sum to 1.0")


def load_records(path: Path) -> tuple[list[dict[str, Any]], int]:
    records: list[dict[str, Any]] = []
    invalid = 0
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError('record must be a JSON object')
                missing = REQUIRED_FIELDS - record.keys()
                if missing:
                    raise ValueError(f"missing fields: {sorted(missing)}")
                if record["topic"] not in VALID_TOPICS:
                    raise ValueError(f"unknown topic: {record['topic']}")
                if not str(record["text"]).strip():
                    raise ValueError("empty text")
                records.append(record)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                invalid += 1
                print(f"invalid line {line_number}: {exc}")
    return records, invalid


def prepare(config: dict[str, Any]) -> dict[str, Any]:
    validate_config(config)
    input_path = Path(config["input"])
    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    records, invalid = load_records(input_path)

    unique_records: list[dict[str, Any]] = []
    records_by_id: dict[str, dict[str, Any]] = {}
    duplicate_ids = 0
    conflicting_duplicate_ids = 0
    for record in records:
        record_id = str(record["id"])
        previous = records_by_id.get(record_id)
        if previous is not None:
            duplicate_ids += 1
            if normalized_text(str(previous["text"])) != normalized_text(
                str(record["text"])
            ):
                conflicting_duplicate_ids += 1
            continue
        records_by_id[record_id] = record
        unique_records.append(record)

    by_article: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in unique_records:
        by_article[str(record["title"])].append(record)

    accepted: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    relevance_tiers: Counter[str] = Counter()
    for title, article_records in by_article.items():
        relevant, audit = article_is_relevant(
            title,
            article_records,
            int(config.get("minimum_article_mentions", 2)),
            float(config.get("minimum_mentions_per_1000_words", 0.5)),
        )
        relevance_tiers[str(audit["relevance_tier"])] += 1
        for record in article_records:
            enriched = {**record, **audit}
            (accepted if relevant else quarantined).append(enriched)

    seen_fingerprints: set[str] = set()
    deduplicated: list[dict[str, Any]] = []
    duplicate_count = 0
    for record in accepted:
        fingerprint = hashlib.sha256(
            normalized_text(str(record["text"])).encode()
        ).hexdigest()
        if fingerprint in seen_fingerprints:
            duplicate_count += 1
            continue
        seen_fingerprints.add(fingerprint)
        deduplicated.append({**record, "text_sha256": fingerprint})

    seed = int(config.get("seed", 2026))
    splits = config["splits"]
    split_records: dict[str, list[dict[str, Any]]] = {
        "train": [], "validation": [], "test": []
    }
    for record in deduplicated:
        split_records[split_for(str(record["title"]), seed, splits)].append(record)

    split_stats: dict[str, Any] = {}
    for split, items in split_records.items():
        jsonl_path = output_dir / f"{split}.jsonl"
        text_path = output_dir / f"{split}.txt"
        with jsonl_path.open("w", encoding="utf-8") as jsonl, text_path.open(
            "w", encoding="utf-8"
        ) as text_file:
            for item in items:
                jsonl.write(json.dumps(item, ensure_ascii=False) + "\n")
                text_file.write(f"{item['control_token']} {item['text']}\n\n")
        split_stats[split] = {
            "articles": len({item["title"] for item in items}),
            "paragraphs": len(items),
            "words": sum(len(str(item["text"]).split()) for item in items),
            "characters_with_control_tokens": sum(
                len(f"{item['control_token']} {item['text']}") for item in items
            ),
            "topic_counts": dict(sorted(Counter(item["topic"] for item in items).items())),
            "sha256": hashlib.sha256(jsonl_path.read_bytes()).hexdigest(),
        }

    quarantine_path = output_dir / "quarantine.jsonl"
    with quarantine_path.open("w", encoding="utf-8") as handle:
        for record in quarantined:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    manifest = {
        "input": str(input_path),
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "raw_records": len(records),
        "invalid_records": invalid,
        "unique_record_ids": len(unique_records),
        "duplicate_record_ids_removed": duplicate_ids,
        "conflicting_duplicate_record_ids": conflicting_duplicate_ids,
        "raw_articles": len(by_article),
        "accepted_records_before_deduplication": len(accepted),
        "normalized_exact_duplicates_removed": duplicate_count,
        "quarantined_records": len(quarantined),
        "quarantined_articles": len({record["title"] for record in quarantined}),
        "article_relevance_tiers": dict(sorted(relevance_tiers.items())),
        "seed": seed,
        "splits": split_stats,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/prepare.yaml"))
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    with args.config.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    manifest = prepare(config)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
