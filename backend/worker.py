"""Subprocess worker for collection, training, and inference."""
import json
import sys
import time
import traceback
from contextlib import nullcontext
from collections import Counter
from dataclasses import asdict

from backend import store
from backend.settings import DATA
from backend.scraping_presets import CATEGORY_TOPICS


def scrape(job):
    from src.scrape import WikipediaClient, extract_paragraphs, make_record
    from src.scrape_large import discover_pages, resolved_topic

    config = job["config"]
    print(f"Starting {config['name']} · {config['mode']} · up to {config['max_pages']} articles", flush=True)
    client = WikipediaClient("en", config["user_agent"])
    if config["mode"] == "categories":
        store.update(job["id"], message="Discovering Wikipedia articles through categories")
        categories = {}
        for category in config["pages"]:
            categories.setdefault(CATEGORY_TOPICS.get(category, "overview"), []).append(category)
        candidates = discover_pages(client, categories, config["category_depth"], config["delay_seconds"])
    else:
        candidates = [{"title": title, "fallback_topic": "other"} for title in config["pages"]]
    candidates = candidates[:config["max_pages"]]
    if not candidates:
        raise ValueError("No articles found for the supplied categories")
    directory = DATA / "raw" / f"{config['name']}-{job['id'][:8]}"
    directory.mkdir(parents=True, exist_ok=True)
    partial = directory / "paragraphs.partial"
    counts = Counter()
    words = paragraphs = 0
    errors, seen = [], set()
    with partial.open("w", encoding="utf-8") as handle:
        for position, candidate in enumerate(candidates, start=1):
            if store.get(job["id"])["cancel_requested"]:
                raise InterruptedError("Collection cancelled")
            title = candidate["title"]
            store.update(job["id"], message=f"Collecting {title} ({position}/{len(candidates)})",
                         progress=(position - 1) / len(candidates))
            print(f"[{position}/{len(candidates)}] Collecting {title}…", flush=True)
            try:
                page = client.fetch(title)
                if page["pageid"] in seen:
                    print(f"[{position}/{len(candidates)}] Skipped duplicate redirect: {title}", flush=True)
                    continue
                seen.add(page["pageid"])
                extracted = extract_paragraphs(page["text"], config["min_words"])
                for index, (section, text) in enumerate(extracted):
                    record = asdict(make_record(title=page["title"], page_id=page["pageid"], revision_id=page["revid"],
                                    index=index, section=section, text=text, language="en", retrieved_at=store.now()))
                    topic = resolved_topic(page["title"], section, candidate["fallback_topic"])
                    record.update(topic=topic, control_token=f"<topic:{topic}>")
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                    counts[topic] += 1
                    words += record["words"]
                    paragraphs += 1
                print(f"[{position}/{len(candidates)}] {title}: {len(extracted)} paragraphs · {paragraphs:,} total · {words:,} words", flush=True)
            except Exception as exc:
                errors.append({"title": title, "error": str(exc)})
                print(f"Failed {title}: {exc}", flush=True)
            handle.flush()
            store.update(job["id"], progress=position / len(candidates),
                         result={"paragraphs": paragraphs, "words": words, "errors": errors})
            if position < len(candidates):
                time.sleep(config["delay_seconds"])
    if not paragraphs:
        raise ValueError(f"No paragraphs collected. Check titles and network access. Errors: {errors[:3]}")
    partial.replace(directory / "paragraphs.jsonl")
    manifest = {"source": "Wikipedia", "language": "en", "license": "CC BY-SA 4.0", "paragraphs": paragraphs,
                "words": words, "topic_counts": dict(counts), "errors": errors, "created_at": store.now(),
                "configuration": config}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Completed: {paragraphs:,} paragraphs · {words:,} words · {len(errors)} errors\nSaved dataset: {directory}", flush=True)
    return {"dataset_id": f"raw:{directory.name}", **manifest}


def main():
    identifier = sys.argv[1]
    job = store.get(identifier)
    if not job or job["cancel_requested"]:
        return
    try:
        store.update(identifier, status="running", message="Starting worker")
        from backend.research.operation_lock import model_operation
        with model_operation() if job["kind"] in {"research", "train", "generate"} else nullcontext():
            if job["kind"] == "research":
                from backend.research.worker import execute
                result = execute(job)
            elif job["kind"] == "scrape":
                result = scrape(job)
            else:
                from backend.engine import generate, train
                result = train(job) if job["kind"] == "train" else generate(job)
        if store.get(identifier)["cancel_requested"]:
            store.update(identifier, status="cancelled", message="Cancelled")
        else:
            store.update(identifier, status="completed", progress=1, result=result, message="Completed")
    except InterruptedError:
        store.update(identifier, status="cancelled", message="Cancelled")
    except Exception as exc:
        traceback.print_exc()
        store.update(identifier, status="failed", error=str(exc), message=str(exc))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
