"""FastAPI service for a local, single-user model development studio."""
import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend import store
from backend.datasets import browse_dataset, get_dataset, list_datasets
from backend.schemas import FineTuningRequest, GenerationRequest, ScrapeRequest, TrainingRequest
from backend.settings import DATA, MODELS, ROOT, TOPICS
from backend.scraping_presets import list_presets
from backend.worker_output import relay_output
from backend.research.api import router as research_router

PROCESSES: dict[str, subprocess.Popen] = {}
OUTPUT_THREADS: dict[str, threading.Thread] = {}
TERMINAL = {"completed", "failed", "cancelled", "interrupted"}


def reconcile():
    for identifier, process in list(PROCESSES.items()):
        code = process.poll()
        if code is not None:
            job = store.get(identifier)
            if job and job["status"] not in TERMINAL:
                store.update(identifier, status="failed", message="Worker exited unexpectedly",
                             error=f"Worker exited with code {code}. Check its log.")
            PROCESSES.pop(identifier, None)
    for identifier, thread in list(OUTPUT_THREADS.items()):
        if identifier not in PROCESSES:
            thread.join(timeout=0.2)
        if not thread.is_alive():
            OUTPUT_THREADS.pop(identifier, None)


async def monitor():
    while True:
        reconcile()
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    for job in store.all_jobs():
        if job["status"] in {"queued", "running"}:
            store.update(job["id"], status="interrupted", cancel_requested=1,
                         message="The backend stopped before this job finished")
    watcher = asyncio.create_task(monitor())
    try:
        yield
    finally:
        watcher.cancel()
        for identifier, process in list(PROCESSES.items()):
            if process.poll() is None:
                store.update(identifier, cancel_requested=1, status="interrupted", message="Backend shutting down")
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=3)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
        PROCESSES.clear()
        for thread in OUTPUT_THREADS.values():
            thread.join(timeout=2)
        OUTPUT_THREADS.clear()


app = FastAPI(title="Myanmar Model Studio", version="0.1.0", lifespan=lifespan)
app.include_router(research_router)
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


def launch(kind, name, config):
    # Preflight gives immediate feedback; the worker acquires again atomically
    # before loading a model, closing the race with concurrently starting CLI work.
    if kind in {'research', 'train', 'generate'}:
        from backend.research.operation_lock import model_operation, OperationBusyError
        try:
            with model_operation():
                pass
        except OperationBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
    reconcile()
    try:
        job = store.create(kind, name, config)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    identifier = job["id"]
    try:
        interpreter = str(ROOT / '.venv-research/bin/python') if kind == 'research' else sys.executable
        command = [interpreter, "-u", "-m", "backend.worker", identifier]
        if kind == "scrape":
            path = store.log_path(identifier)
            path.touch()
            process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                       errors="replace", bufsize=1, start_new_session=True)
            thread = threading.Thread(target=relay_output, args=(process, path, identifier), daemon=True)
            OUTPUT_THREADS[identifier] = thread
            thread.start()
        else:
            with store.log_path(identifier).open("w", encoding="utf-8") as output:
                process = subprocess.Popen(command, cwd=ROOT, stdout=output,
                                           stderr=subprocess.STDOUT, start_new_session=True)
        PROCESSES[identifier] = process
        store.update(identifier, pid=process.pid)
    except Exception as exc:
        store.update(identifier, status="failed", error=str(exc), message="Could not start worker")
        raise HTTPException(500, "Could not start worker") from exc
    return store.get(identifier)


def require_job(identifier):
    job = store.get(identifier)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def list_models():
    result = []
    for path in MODELS.glob("*/model.json"):
        if not path.resolve().is_relative_to(MODELS.resolve()):
            continue
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            job = store.get(path.parent.name)
            if job and job['status'] != 'completed':
                continue
            if (path.parent / "checkpoint.pt").is_file() and (path.parent / "tokenizer.json").is_file():
                result.append(item)
        except (ValueError, OSError):
            continue
    return sorted(result, key=lambda item: item["created_at"], reverse=True)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Myanmar Model Studio", "topics": TOPICS}


@app.get("/api/overview")
def overview():
    reconcile()
    return {"datasets": list_datasets(), "jobs": store.all_jobs(), "models": list_models(), "topics": TOPICS,
            "scrape_presets": list_presets()}


@app.get("/api/datasets")
def datasets():
    return list_datasets()


@app.get("/api/datasets/{identifier}/records")
def dataset_records(identifier: str, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
                    q: str = Query("", max_length=200), topic: str = Query("", max_length=50),
                    split: str = Query("all", max_length=20)):
    try:
        get_dataset(identifier)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    try:
        return browse_dataset(identifier, offset=offset, limit=limit, query=q, topic=topic, split=split)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/datasets/upload", status_code=201)
async def upload(file: UploadFile):
    try:
        if not file.filename or not file.filename.lower().endswith(".txt"):
            raise HTTPException(422, "Upload a UTF-8 .txt file with paragraphs separated by blank lines")
        data = bytearray()
        while chunk := await file.read(1024 * 1024):
            data.extend(chunk)
            if len(data) > 25 * 1024 * 1024:
                raise HTTPException(413, "Maximum upload size is 25 MB")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(422, "The file must use UTF-8 encoding") from exc
        if len(text.strip()) < 200 or "\x00" in text:
            raise HTTPException(422, "Provide a text corpus with at least 200 characters")
        name = re.sub(r"[^a-zA-Z0-9_-]", "-", file.filename[:-4])[:50].strip("-") or "corpus"
        directory = DATA / "uploads"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{name}-{uuid4().hex[:8]}.txt"
        path.write_text(text, encoding="utf-8")
        return get_dataset(f"upload:{path.stem}")
    finally:
        await file.close()


@app.get("/api/jobs")
def jobs():
    reconcile()
    return store.all_jobs()


@app.get("/api/jobs/{identifier}")
def job_detail(identifier: str):
    reconcile()
    return require_job(identifier)


@app.get("/api/jobs/{identifier}/logs")
def job_logs(identifier: str):
    job = require_job(identifier)
    path = store.log_path(job["id"])
    if not path.exists():
        return {"text": ""}
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - 24000))
        return {"text": handle.read().decode("utf-8", errors="replace")}


@app.post("/api/jobs/{identifier}/cancel")
def cancel_job(identifier: str):
    job = require_job(identifier)
    if job["status"] in TERMINAL:
        return job
    store.update(identifier, cancel_requested=1)
    process = PROCESSES.get(identifier)
    if process is not None and process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=3)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
    # Completion may have won the race; preserve finished work in that case.
    current = require_job(identifier)
    if current["status"] not in TERMINAL:
        store.update(identifier, status="cancelled", message="Cancelled by user")
        if current["kind"] == "scrape":
            print(f"[scrape:{identifier[:8]}] Cancelled {current['name']}", flush=True)
    return require_job(identifier)


@app.post("/api/train", status_code=202)
def start_training(request: TrainingRequest):
    if request.model_id:
        parent = next((model for model in list_models() if model["id"] == request.model_id), None)
        if parent is None:
            raise HTTPException(404, "Saved model not found")
        if request.model_fields_set - {"model_id"}:
            raise HTTPException(422, "Existing model settings are fixed. Send only model_id to continue training.")
        saved = parent.get("training_config")
        if not saved or not saved.get("dataset_id"):
            raise HTTPException(422, "This model is missing its saved training settings")
        config = TrainingRequest(**{**saved, "model_id": request.model_id}).model_dump()
        return launch("train", f"{parent['name']} · continuation", config)
    try:
        dataset = get_dataset(request.dataset_id)
        if not dataset["paragraphs"]:
            raise ValueError("The selected dataset is empty")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return launch("train", request.name, request.model_dump())


@app.post("/api/scrape", status_code=202)
def start_scraping(request: ScrapeRequest):
    return launch("scrape", request.name, request.model_dump())


@app.post("/api/train/finetune", status_code=202)
def start_fine_tuning(request: FineTuningRequest):
    parent = next((model for model in list_models() if model["id"] == request.model_id), None)
    if parent is None:
        raise HTTPException(404, "Saved model not found")
    saved = parent.get("training_config")
    if not saved:
        raise HTTPException(422, "This model is missing its saved training settings")
    try:
        dataset = get_dataset(request.dataset_id)
        if not dataset["paragraphs"]:
            raise ValueError("The selected dataset is empty")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    config = TrainingRequest(**{**saved, "model_id": request.model_id, "dataset_id": request.dataset_id,
                               "name": request.name or parent["name"], "steps": request.steps,
                               "eval_interval": request.eval_interval}).model_dump()
    return launch("train", config["name"], config)


@app.get("/api/scrape/presets")
def scraping_presets():
    return list_presets()


@app.get("/api/models")
def models():
    return list_models()


@app.post("/api/generate", status_code=202)
def start_generation(request: GenerationRequest):
    if not any(model["id"] == request.model_id for model in list_models()):
        raise HTTPException(404, "Trained model not found")
    return launch("generate", "Text generation", request.model_dump())
