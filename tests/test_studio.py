"""Verify the actual worker lifecycle and model checkpoint/generation contract."""
import json
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

from backend import app as service
from backend import datasets, settings, store


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    from backend import worker
    data = tmp_path / "data"
    artifacts = tmp_path / "artifacts"
    monkeypatch.setenv("STUDIO_DATA", str(data))
    monkeypatch.setenv("STUDIO_ARTIFACTS", str(artifacts))
    monkeypatch.setattr(datasets, "DATA", data)
    monkeypatch.setattr(settings, "DATA", data)
    monkeypatch.setattr(worker, "DATA", data)
    monkeypatch.setattr(settings, "MODELS", artifacts / "models")
    monkeypatch.setattr(service, "DATA", data)
    monkeypatch.setattr(service, "MODELS", artifacts / "models")
    monkeypatch.setattr(store, "RUNTIME", artifacts / "studio")
    datasets.stats.cache_clear()
    prepared = data / "processed" / "fixture"
    prepared.mkdir(parents=True)
    for split in ("train", "validation", "test"):
        (prepared / f"{split}.txt").write_text(
            (f"<topic:history> Myanmar and Burma have a rich history. The {split} corpus records people, cities, rivers and kingdoms. " * 20) + "\n\n",
            encoding="utf-8",
        )
    yield data
    datasets.stats.cache_clear()


def wait_for_job(client, identifier):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{identifier}").json()
        if job["status"] not in {"queued", "running"}:
            return job
        time.sleep(0.1)
    pytest.fail("Worker did not finish within 60 seconds")


def test_dataset_discovery_and_upload_validation(workspace):
    with TestClient(service.app) as client:
        overview = client.get("/api/overview").json()
        assert overview["datasets"][0]["id"] == "processed:fixture"
        assert overview["datasets"][0]["paragraphs"] == 1
        assert client.post("/api/datasets/upload", files={"file": ("bad.txt", b"\xff" * 300)}).status_code == 422
        assert client.post("/api/datasets/upload", files={"file": ("bad.csv", b"x" * 300)}).status_code == 422
        text = "\n\n".join(f"Paragraph {i}: " + "Myanmar has many rivers and historical places. " * 20 for i in range(4))
        uploaded = client.post("/api/datasets/upload", files={"file": ("../own corpus.txt", text.encode())})
        assert uploaded.status_code == 201
        assert uploaded.json()["paragraphs"] == 4
        assert ".." not in uploaded.json()["id"]
        assert len(client.get("/api/datasets").json()) == 2


def test_train_then_generate_real_checkpoint(workspace):
    with TestClient(service.app) as client:
        response = client.post("/api/train", json={"name": "Integration model", "dataset_id": "processed:fixture",
                               "steps": 4, "eval_interval": 2, "batch_size": 2, "block_size": 32,
                               "embedding_dim": 64, "layers": 1, "vocab_size": 512, "device": "cpu"})
        assert response.status_code == 202, response.text
        identifier = response.json()["id"]
        job = wait_for_job(client, identifier)
        assert job["status"] == "completed", client.get(f"/api/jobs/{identifier}/logs").json()
        assert [point["step"] for point in job["metrics"]] == [1, 2, 4]
        models = client.get("/api/models").json()
        assert models[0]["id"] == identifier
        assert models[0]["validation_loss"] > 0
        assert models[0]["parameters"] > 0
        generated = client.post("/api/generate", json={"model_id": identifier, "prompt": "Myanmar", "topic": "history", "max_tokens": 12})
        assert generated.status_code == 202
        output = wait_for_job(client, generated.json()["id"])
        assert output["status"] == "completed", output
        assert output["result"]["text"].startswith("Myanmar")
        assert output["result"]["tokens"] <= 12
        assert output["result"]["model_id"] == identifier


def test_invalid_paths_and_settings_are_rejected(workspace):
    with TestClient(service.app) as client:
        assert client.post("/api/train", json={"dataset_id": "../../README.md"}).status_code == 422
        assert client.post("/api/train", json={"dataset_id": "processed:fixture", "steps": 0}).status_code == 422
        assert client.post("/api/generate", json={"model_id": "../../other"}).status_code == 422
        assert client.post("/api/generate", json={"model_id": "a" * 32}).status_code == 404
        assert client.get("/api/jobs/unknown/logs").status_code == 404
        assert client.post("/api/scrape", json={"name": "../bad", "pages": ["Myanmar"], "user_agent": "Test project"}).status_code == 422
        assert client.post("/api/scrape", json={"mode": "categories", "pages": ["Myanmar"], "user_agent": "Test project"}).status_code == 422


def test_cancel_terminates_worker_and_history_is_persistent(workspace):
    with TestClient(service.app) as client:
        job = store.create("train", "Long worker", {})
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        service.PROCESSES[job["id"]] = process
        store.update(job["id"], status="running", pid=process.pid)
        duplicate = client.post("/api/train", json={"dataset_id": "processed:fixture"})
        assert duplicate.status_code == 409
        result = client.post(f"/api/jobs/{job['id']}/cancel")
        assert result.json()["status"] == "cancelled"
        assert process.poll() is not None
        assert client.get(f"/api/jobs/{job['id']}").json()["cancel_requested"] == 1
    with TestClient(service.app) as client:
        assert client.get(f"/api/jobs/{job['id']}").json()["status"] == "cancelled"


def test_restart_marks_unfinished_jobs_interrupted(workspace):
    job = store.create("scrape", "Unfinished", {})
    with TestClient(service.app) as client:
        assert client.get(f"/api/jobs/{job['id']}").json()["status"] == "interrupted"


def test_scraping_preserves_provenance_and_publishes_dataset(workspace, monkeypatch):
    from src import scrape as collector
    from backend.worker import scrape

    class FakeClient:
        def __init__(self, *args):
            pass

        def fetch(self, title):
            return {"title": title, "pageid": 1, "revid": 123,
                    "text": "<p>" + "Myanmar has a rich cultural history. " * 20 + "</p>"}

    monkeypatch.setattr(collector, "WikipediaClient", FakeClient)
    config = {"name": "test", "mode": "pages", "pages": ["History of Myanmar"], "max_pages": 1,
              "min_words": 35, "delay_seconds": 0.2, "user_agent": "Tests/1.0 (local test)"}
    job = store.create("scrape", "Test collection", config)
    result = scrape(job)
    assert result["paragraphs"] == 1
    path, _ = datasets.dataset_path(result["dataset_id"])
    record = json.loads(path.read_text())
    assert record["revision_id"] == 123
    assert record["control_token"] == "<topic:history>"
    assert record["license"] == "CC BY-SA 4.0"
    assert record["url"].startswith("https://en.wikipedia.org/")
    assert not path.with_suffix(".partial").exists()


def test_transformer_cannot_see_future_tokens():
    import torch
    from src.model import LanguageModel, ModelConfig

    torch.set_num_threads(1)
    model = LanguageModel(ModelConfig(vocab_size=32, block_size=8, embedding_dim=16, layers=1, heads=2)).eval()
    left = torch.tensor([[1, 2, 3, 4]])
    right = torch.tensor([[1, 2, 9, 10]])
    with torch.no_grad():
        first, _ = model(left)
        second, _ = model(right)
    assert torch.allclose(first[:, :2], second[:, :2], atol=1e-6)


def test_uploaded_paragraphs_are_deduplicated_before_split(workspace):
    from backend import engine

    path = workspace / "uploads" / "fixture.txt"
    path.parent.mkdir(parents=True)
    paragraphs = [f"Unique paragraph {i} about Myanmar. " * 30 for i in range(10)]
    path.write_text("\n\n".join([*paragraphs, *paragraphs]), encoding="utf-8")
    train, validation = engine.prepare_training_files("upload:fixture", workspace / "run")
    test = validation.parent / "test.txt"
    sets = [set(p.strip() for p in file.read_text().split("\n\n") if p.strip()) for file in [train, validation, test]]
    assert sum(len(s) for s in sets) == 10
    assert not sets[0] & sets[1] and not sets[0] & sets[2] and not sets[1] & sets[2]


def test_preset_only_requests_resolve_to_complete_job_config(workspace, monkeypatch):
    launched = []

    def capture(kind, name, config):
        launched.append(config)
        return {"id": "test", "kind": kind, "name": name, "config": config}

    monkeypatch.setattr(service, "launch", capture)
    with TestClient(service.app) as client:
        presets = client.get("/api/scrape/presets").json()
        assert len(presets) == 6
        for preset in presets:
            response = client.post("/api/scrape", json={"preset_id": preset["id"]})
            assert response.status_code == 202, response.text
            config = response.json()["config"]
            assert config["pages"] == preset["settings"]["pages"]
            assert config["min_words"] == 35
            assert config["delay_seconds"] == 0.5
            assert config["user_agent"]
        assert len(launched) == 6
        assert client.post("/api/scrape", json={"preset_id": "missing"}).status_code == 422
        assert client.post("/api/scrape", json={"preset_id": "essentials", "user_agent": 123}).status_code == 422


def test_presets_allow_overrides_and_use_configured_user_agent(workspace, monkeypatch):
    from backend.schemas import ScrapeRequest
    from backend.scraping_presets import get_preset

    monkeypatch.setenv("WIKIMEDIA_USER_AGENT", "MyCorpus/1.0 (contact: owner@example.com)")
    request = ScrapeRequest(preset_id="history", max_pages=12, user_agent="")
    assert request.mode == "categories"
    assert request.max_pages == 12
    assert request.user_agent == "MyCorpus/1.0 (contact: owner@example.com)"
    assert get_preset("history")["settings"]["max_pages"] == 100
    customized = get_preset("essentials")
    customized["settings"]["pages"].clear()
    assert len(get_preset("essentials")["settings"]["pages"]) == 11


def test_category_collection_keeps_topic_fallback(workspace, monkeypatch):
    from backend.worker import scrape
    from backend.schemas import ScrapeRequest
    from src import scrape as collector, scrape_large

    class FakeClient:
        def __init__(self, *args):
            pass

        def fetch(self, title):
            return {"title": title, "pageid": 1, "revid": 123,
                    "text": "<p>" + "Myanmar has many noteworthy places. " * 20 + "</p>"}

    def discover(client, categories, depth, delay):
        assert categories == {"history": ["Category:History of Myanmar"]}
        assert depth == 1
        return [{"title": "A notable event", "fallback_topic": "history"}]

    monkeypatch.setattr(collector, "WikipediaClient", FakeClient)
    monkeypatch.setattr(scrape_large, "discover_pages", discover)
    config = ScrapeRequest(preset_id="history").model_dump()
    job = store.create("scrape", "History preset", config)
    result = scrape(job)
    path, _ = datasets.dataset_path(result["dataset_id"])
    assert json.loads(path.read_text())["topic"] == "history"


def test_scrape_worker_output_reaches_terminal_and_saved_logs(workspace, monkeypatch, capsys):
    real_popen = subprocess.Popen
    script = """
import sys
from backend import store
print('Starting collection', flush=True)
print('[1/3] Collecting Myanmar…', flush=True)
print('Failed article: example error', file=sys.stderr, flush=True)
print('Completed: 12 paragraphs · 800 words', flush=True)
store.update(sys.argv[1], status='completed', progress=1, message='Completed')
"""

    def fake_worker(command, **options):
        return real_popen([sys.executable, "-u", "-c", script, command[-1]], **options)

    monkeypatch.setattr(service.subprocess, "Popen", fake_worker)
    with TestClient(service.app) as client:
        response = client.post("/api/scrape", json={"preset_id": "quick-start"})
        assert response.status_code == 202
        identifier = response.json()["id"]
        process = service.PROCESSES[identifier]
        process.wait(timeout=10)
        service.reconcile()
        assert client.get(f"/api/jobs/{identifier}").json()["status"] == "completed"
        saved = client.get(f"/api/jobs/{identifier}/logs").json()["text"]
        terminal = capsys.readouterr().out
        for message in ("Starting collection", "Collecting Myanmar…", "Failed article: example error", "Completed: 12 paragraphs · 800 words"):
            assert message in saved
            assert f"[scrape:{identifier[:8]}]" in terminal
            assert message in terminal
        assert identifier not in service.OUTPUT_THREADS


def test_full_dataset_pagination_search_and_metadata(workspace):
    raw = workspace / "raw" / "browse"
    raw.mkdir(parents=True)
    records = [{"id": f"record-{i}", "text": "Full paragraph text. " * 60 + f" ending-{i}",
                "topic": "history" if i % 2 == 0 else "geography", "title": f"Article {i}",
                "url": "https://en.wikipedia.org/wiki/Myanmar", "revision_id": 123} for i in range(7)]
    (raw / "paragraphs.jsonl").write_text("invalid json\n[]\n{}\n" + "\n".join(json.dumps(r) for r in records), encoding="utf-8")
    with TestClient(service.app) as client:
        path = "/api/datasets/raw:browse/records"
        page = client.get(path, params={"offset": 4, "limit": 2}).json()
        assert page["total"] == 7
        assert [item["data"]["id"] for item in page["items"]] == ["record-4", "record-5"]
        assert page["items"][0]["data"]["text"] == records[4]["text"]
        assert len(page["items"][0]["data"]["text"]) > 700
        assert page["items"][0]["data"]["revision_id"] == 123
        tail = client.get(path, params={"offset": 6, "limit": 2}).json()
        assert len(tail["items"]) == 1
        assert tail["items"][0]["data"]["id"] == "record-6"
        searched = client.get(path, params={"q": "ENDING-6", "topic": "history"}).json()
        assert searched["total"] == 1
        assert searched["items"][0]["data"]["id"] == "record-6"
        assert client.get(path, params={"q": "Article 1"}).json()["total"] == 1
        assert client.get(path, params={"q": "no matches"}).json()["items"] == []
        assert client.get(path, params={"offset": -1}).status_code == 422
        assert client.get(path, params={"limit": 101}).status_code == 422
        assert client.get(path, params={"split": "train"}).status_code == 422
        assert client.get("/api/datasets/raw:missing/records").status_code == 404


def test_full_prepared_dataset_includes_all_splits_and_provenance(workspace):
    prepared = workspace / "processed" / "fixture"
    (prepared / "train.jsonl").write_text(json.dumps({"text": "Full training paragraph", "topic": "history", "title": "Myanmar", "revision_id": 321}) + "\n", encoding="utf-8")
    (prepared / "quarantine.jsonl").write_text(json.dumps({"text": "A quarantined paragraph", "topic": "other"}) + "\n", encoding="utf-8")
    with TestClient(service.app) as client:
        path = "/api/datasets/processed:fixture/records"
        all_records = client.get(path).json()
        assert all_records["total"] == 4
        assert all_records["available_splits"] == ["train", "validation", "test", "quarantine"]
        assert all_records["items"][0]["data"]["revision_id"] == 321
        assert client.get(path, params={"split": "quarantine"}).json()["items"][0]["data"]["text"] == "A quarantined paragraph"
        validation = client.get(path, params={"split": "validation"}).json()
        assert validation["total"] == 1
        assert validation["items"][0]["data"]["topic"] == "history"
        assert validation["items"][0]["data"]["control_token"] == "<topic:history>"


def test_viewer_does_not_follow_split_symlinks_outside_data(workspace):
    outside = workspace.parent / "private.jsonl"
    outside.write_text(json.dumps({"text": "Private file", "topic": "other"}), encoding="utf-8")
    (workspace / "processed" / "fixture" / "quarantine.jsonl").symlink_to(outside)
    with TestClient(service.app) as client:
        path = "/api/datasets/processed:fixture/records"
        page = client.get(path).json()
        assert "quarantine" not in page["available_splits"]
        assert client.get(path, params={"split": "quarantine"}).status_code == 422


def test_viewer_reads_uploaded_paragraphs_in_full(workspace):
    directory = workspace / "uploads"
    directory.mkdir(parents=True)
    (directory / "browse.txt").write_text("First paragraph\nwith two lines.\n\nSecond paragraph.\n\nThird paragraph.", encoding="utf-8")
    with TestClient(service.app) as client:
        page = client.get("/api/datasets/upload:browse/records", params={"limit": 2}).json()
        assert page["total"] == 3
        assert page["items"][0]["data"]["text"] == "First paragraph with two lines."
        assert page["available_splits"] == ["corpus"]


def small_training_request(steps=2):
    return {"name": "Continuation model", "dataset_id": "processed:fixture", "steps": steps,
            "eval_interval": 1, "batch_size": 2, "block_size": 32, "embedding_dim": 64,
            "layers": 1, "vocab_size": 512, "device": "cpu"}


def complete_training(client, request):
    response = client.post("/api/train", json=request)
    assert response.status_code == 202, response.text
    job = wait_for_job(client, response.json()["id"])
    assert job["status"] == "completed", client.get(f"/api/jobs/{job['id']}/logs").json()
    return job


def test_continuation_restores_optimizer_and_matches_uninterrupted_training(workspace):
    import torch

    with TestClient(service.app) as client:
        original = complete_training(client, small_training_request())
        parent_directory = service.MODELS / original["id"]
        original_checkpoint = (parent_directory / "checkpoint.pt").read_bytes()
        continued = complete_training(client, {"model_id": original["id"]})
        uninterrupted = complete_training(client, small_training_request(steps=4))
        child_directory = service.MODELS / continued["id"]
        child = torch.load(child_directory / "last.pt", weights_only=True)
        full = torch.load(service.MODELS / uninterrupted["id"] / "last.pt", weights_only=True)
        assert child["step"] == 4
        assert all(torch.allclose(child["state_dict"][key], value, atol=1e-7, rtol=1e-6)
                   for key, value in full["state_dict"].items())
        assert all(state["step"].item() == 4 for state in child["optimizer_state_dict"]["state"].values())
        assert (child_directory / "tokenizer.json").read_bytes() == (parent_directory / "tokenizer.json").read_bytes()
        assert (parent_directory / "checkpoint.pt").read_bytes() == original_checkpoint
        assert continued["result"]["parent_model_id"] == original["id"]
        assert continued["result"]["revision"] == 2
        assert continued["result"]["steps"] == 4
        assert continued["result"]["run_steps"] == 2
        assert continued["result"]["optimizer_restored"] is True
        assert [metric["step"] for metric in continued["metrics"]] == [3, 4]
        assert continued["result"]["validation_loss"] <= original["result"]["validation_loss"]
        assert continued["config"]["batch_size"] == original["config"]["batch_size"]
        assert len(client.get("/api/models").json()) == 3
        generated = client.post("/api/generate", json={"model_id": continued["id"], "max_tokens": 4})
        assert wait_for_job(client, generated.json()["id"])["status"] == "completed"


def test_existing_model_settings_are_locked_and_snapshots_survive_source_removal(workspace):
    import shutil

    with TestClient(service.app) as client:
        original = complete_training(client, small_training_request())
        assert client.post("/api/train", json={"model_id": original["id"], "batch_size": 8}).status_code == 422
        assert client.post("/api/train", json={"model_id": original["id"], "dataset_id": "processed:fixture"}).status_code == 422
        assert client.post("/api/train", json={"model_id": "a" * 32}).status_code == 404
        assert client.post("/api/train", json={"model_id": "../../model"}).status_code == 422
        assert client.post("/api/train", json={}).status_code == 422
        shutil.rmtree(workspace / "processed" / "fixture")
        continued = complete_training(client, {"model_id": original["id"]})
        assert continued["result"]["train_sha256"] == original["result"]["train_sha256"]
        assert continued["result"]["validation_sha256"] == original["result"]["validation_sha256"]


def test_legacy_weights_only_models_can_continue(workspace):
    import shutil
    import torch

    with TestClient(service.app) as client:
        original = complete_training(client, small_training_request())
        directory = service.MODELS / original["id"]
        checkpoint = torch.load(directory / "checkpoint.pt", weights_only=True)
        torch.save({"config": checkpoint["config"], "state_dict": checkpoint["state_dict"]}, directory / "checkpoint.pt")
        (directory / "last.pt").unlink()
        shutil.rmtree(directory / "data")
        continued = complete_training(client, {"model_id": original["id"]})
        assert continued["result"]["optimizer_restored"] is False
        assert continued["result"]["steps"] == 4
        assert continued["result"]["parent_model_id"] == original["id"]


def test_fine_tuning_uses_selected_dataset_and_a_new_validation_baseline(workspace):
    import torch

    geography = workspace / "processed" / "geography"
    geography.mkdir(parents=True)
    for split in ("train", "validation", "test"):
        (geography / f"{split}.txt").write_text(
            f"<topic:geography> Myanmar has rivers and mountains. This {split} collection describes borders, climate, and towns. " * 30,
            encoding="utf-8")
    with TestClient(service.app) as client:
        original = complete_training(client, small_training_request())
        parent = service.MODELS / original["id"]
        checkpoint = torch.load(parent / "checkpoint.pt", weights_only=True)
        checkpoint["validation_loss"] = 0.0
        torch.save(checkpoint, parent / "checkpoint.pt")
        response = client.post("/api/train/finetune", json={"model_id": original["id"],
                               "dataset_id": "processed:geography", "name": "Geography demo", "steps": 2, "eval_interval": 1})
        assert response.status_code == 202, response.text
        job = wait_for_job(client, response.json()["id"])
        assert job["status"] == "completed", job
        assert job["result"]["training_kind"] == "fine_tune"
        assert job["result"]["dataset_id"] == "processed:geography"
        assert job["result"]["train_sha256"] != original["result"]["train_sha256"]
        assert job["result"]["validation_loss"] > 0
        assert job["config"]["embedding_dim"] == original["config"]["embedding_dim"]
        child = service.MODELS / job["id"]
        assert (child / "tokenizer.json").read_bytes() == (parent / "tokenizer.json").read_bytes()
        assert (child / "data" / "train.txt").read_text() == (geography / "train.txt").read_text()
        assert job["result"]["checkpoint_step"] > original["result"]["steps"]
        assert client.post("/api/train/finetune", json={"model_id": original["id"], "dataset_id": "missing"}).status_code == 422
