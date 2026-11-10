"""Discover text corpora without trusting client-supplied filesystem paths."""
import json
from functools import lru_cache
from pathlib import Path

from backend.settings import DATA


@lru_cache(maxsize=64)
def stats(path_string, modified, size):
    path = Path(path_string)
    paragraphs = words = 0
    topics = {}
    sample = []
    with path.open(encoding="utf-8") as stream:
        if path.parent.name == "uploads":
            content = stream.read()
            lines = [" ".join(part.split()) for part in content.split("\n\n") if part.strip()]
            if len(lines) < 3:
                lines = [line.strip() for line in content.splitlines() if line.strip()]
        else:
            lines = stream
        for line in lines:
            if not line.strip():
                continue
            if path.suffix == ".jsonl":
                try:
                    record = json.loads(line)
                    text = record.get("text", "")
                    if not isinstance(text, str) or not text.strip():
                        continue
                    topic = str(record.get("topic", "other"))
                except (ValueError, AttributeError):
                    continue
            else:
                text, topic = line.strip(), "other"
                if text.startswith("<topic:") and ">" in text:
                    topic = text[7:text.index(">")]
            paragraphs += 1
            words += len(text.split())
            topics[topic] = topics.get(topic, 0) + 1
            if len(sample) < 3:
                sample.append({"text": text[:700], "topic": topic})
    return {"paragraphs": paragraphs, "words": words, "topics": topics, "sample": sample}


def list_datasets():
    candidates = []
    for directory in sorted((DATA / "processed").glob("*")):
        if (directory / "train.txt").is_file():
            candidates.append((f"processed:{directory.name}", directory, directory / "train.txt", "prepared"))
    for directory in sorted((DATA / "raw").glob("*")):
        if (directory / "paragraphs.jsonl").is_file():
            candidates.append((f"raw:{directory.name}", directory, directory / "paragraphs.jsonl", "raw"))
    for path in sorted((DATA / "uploads").glob("*.txt")):
        candidates.append((f"upload:{path.stem}", path.parent, path, "uploaded"))
    result = []
    for identifier, directory, path, kind in candidates:
        # Do not follow corpus symlinks outside the project data directory.
        if not path.resolve().is_relative_to(DATA.resolve()):
            continue
        stat = path.stat()
        info = stats(str(path), stat.st_mtime_ns, stat.st_size)
        result.append({"id": identifier, "name": path.stem if kind == "uploaded" else directory.name,
                       "kind": kind, "size_bytes": stat.st_size,
                       "modified_at": stat.st_mtime, **info})
    return result


def get_dataset(identifier):
    for item in list_datasets():
        if item["id"] == identifier:
            return item
    raise ValueError("Dataset not found")


def dataset_path(identifier):
    item = get_dataset(identifier)
    kind, name = identifier.split(":", 1)
    if kind == "processed":
        return DATA / "processed" / name / "train.txt", item
    if kind == "raw":
        return DATA / "raw" / name / "paragraphs.jsonl", item
    return DATA / "uploads" / f"{name}.txt", item


def dataset_sources(identifier):
    path, dataset = dataset_path(identifier)
    if dataset["kind"] != "prepared":
        return [("corpus", path)]
    sources = []
    for split in ("train", "validation", "test", "quarantine"):
        for suffix in ("jsonl", "txt"):
            candidate = path.parent / f"{split}.{suffix}"
            if candidate.is_file() and candidate.resolve().is_relative_to(DATA.resolve()):
                sources.append((split, candidate))
                break
    return sources


def iter_dataset_records(path):
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                    if not isinstance(record, dict) or not isinstance(record.get("text"), str) or not record["text"].strip():
                        continue
                    yield {**record, "topic": str(record.get("topic", "other"))}
                except ValueError:
                    continue
        return
    with path.open(encoding="utf-8") as stream:
        if path.parent.name == "uploads":
            content = stream.read()
            paragraphs = [" ".join(part.split()) for part in content.split("\n\n") if part.strip()]
            if len(paragraphs) < 3:
                paragraphs = [line.strip() for line in content.splitlines() if line.strip()]
        else:
            paragraphs = stream
        for paragraph in paragraphs:
            text = paragraph.strip()
            if not text:
                continue
            record = {"text": text, "topic": "other"}
            if text.startswith("<topic:") and ">" in text:
                record["topic"] = text[7:text.index(">")]
                record["control_token"] = text[:text.index(">") + 1]
            yield record


def browse_dataset(identifier, *, offset=0, limit=25, query="", topic="", split="all"):
    sources = dataset_sources(identifier)
    available = [name for name, _ in sources]
    if split != "all" and split not in available:
        raise ValueError("This dataset does not contain the selected split")
    items, total, ordinal = [], 0, 0
    query = query.strip().casefold()
    for name, path in sources:
        if split != "all" and name != split:
            continue
        for record in iter_dataset_records(path):
            ordinal += 1
            if topic and record["topic"] != topic:
                continue
            if query and query not in " ".join(str(record.get(key, "")) for key in ("text", "title", "section")).casefold():
                continue
            if offset <= total < offset + limit:
                items.append({"number": ordinal, "split": name, "data": record})
            total += 1
    return {"dataset_id": identifier, "items": items, "total": total, "offset": offset,
            "limit": limit, "available_splits": available}
