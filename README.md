# Model Studio: Data-Efficiency Research

The default app is now a local research workspace comparing **repetition of limited
Myanmar-domain data against synthetic question augmentation**, with a fixed
fine-tuning token budget. It uses pretrained models and source-grounded reading
comprehension, rather than claiming to train a useful language model from scratch.
The original byte-level training studio remains available at `/legacy`.

## Research workflow

Use an Apple Silicon Mac for the MLX research engine. Keep its dependencies
separate from the original backend runtime. From the project root, for first setup:

```bash
python3.12 -m venv .venv-research
.venv-research/bin/python -m pip install -r requirements-research.txt
.venv-research/bin/python scripts/research_setup.py
```

Setup downloads public student and teacher weights; it does not use a paid
inference API. The setup script resolves and records model revisions in
`research/models.json`. Reuse the existing registry and downloaded weights for
reproduction; running setup again may resolve newer upstream revisions. Training,
generation, and evaluation then run locally. Resolved runtime versions are
recorded in `research/environment.txt`.

Start the backend and frontend using the commands in **Start the app** below.
Open **http://127.0.0.1:3000/** for research data, immutable experiment protocols,
results, prediction audits, model generation, paper downloads, and app job logs.
Open **http://127.0.0.1:3000/legacy** for the preserved from-scratch studio.

In **Model**, choose **SmolLM2** or **Qwen**, enter a prompt, then select **Generate**.
Trained SmolLM2 checkpoints are also available. Optional source text switches to
short, passage-grounded answers. Output length is capped at 256 tokens by default
(adjustable to 1,024). Generation runs locally and does not change research results.

The equivalent CLI flow is below. Replace `qa-...` and `exp-...` with the IDs
printed by the preceding command. A prepared article corpus is required.

```bash
.venv-research/bin/python scripts/research.py prepare --train 160 --validation 40 --test 80
.venv-research/bin/python scripts/research.py register --dataset qa-... --stage pilot --budget 16384 --seeds 17
.venv-research/bin/python scripts/research.py run --protocol exp-... --condition all
# After validation-only feasibility checks, register a separate frozen main protocol:
.venv-research/bin/python scripts/research.py register --dataset qa-... --stage main --budget 262144 --seeds 17,42,2026
.venv-research/bin/python scripts/research_suite.py --protocol exp-...
```

`research_suite.py` runs each condition/seed in a fresh Python process, rotates
condition order across seeds, retains an execution plan, skips completed runs,
and stops on failure. Logs are saved under each run's `execution.log` in
`artifacts/research/runs/`. Do not launch app GPU work while a CLI experiment is
running: a shared process lock rejects overlapping model operations from the app
and CLI (including original-studio training/inference). The app job list still
tracks app-launched jobs only, not CLI processes. The suite releases the lock
between isolated runs, so avoid starting unrelated work until the suite ends.
Completed CLI artifacts still appear in the research dataset/result views.

Datasets, protocols, adapters, metrics, and predictions live in
`artifacts/research/`. In **Results & evidence**, CSV exports report completed
runs and JSON exports retain the protocol, runs, summaries, and paired
comparisons. The primary `primary_paired_comparison` is exact match; the existing
`paired_comparison` reports secondary token F1. Pilot validation results remain
separate from main-test summaries. API exports are at
`/api/research/protocols/<experiment-id>/export`, with `?format=csv` for CSV.

**Evidence limits:** original QA labels and paraphrases are generated locally,
not human annotated. Answer-span containment, split-disjointness, and automatic
round-trip checks do not establish semantic correctness or human factuality.
Filtering may retain fewer than two paraphrases per eligible training example.
Inspect the actual dataset audit, retained counts, and predictions. Do not
present pilot scores or incomplete runs as final main-experiment findings.

### Verification checkpoint (2026-11-10)

- Python regression suite: **72 passed**, including isolated API search,
  pagination, pilot separation, exact-match/F1 exports, and cross-process model
  operation exclusion.
- Frontend TypeScript check and Next.js 16.4.6 production build: passed for `/`
  and `/legacy`.
- Live frontend/API proxy: HTTP 200 for both app routes, research state,
  literature, limited-data pagination, empty search results, and main JSON/CSV
  exports (10 completed runs). A held model lock returned HTTP 409 from the
  answer endpoint without starting a job.
- Native Chrome displayed the experiment screen and registered pilot correctly.
  Full interactive browser QA is **not complete**: native navigation became
  unavailable (`noWindowsAvailable`). Loading races and repeated-submit guards
  were code-reviewed and typechecked, not confirmed through a full browser flow.
- Backend was safely restarted only after confirming it owned no active jobs;
  external command-line work and the original frontend were preserved. Final
  tests used isolated tiny legacy CPU-training fixtures, not extra research runs.

The sections below describe startup and the original `/legacy` workflow.

## Start the app

Install [uv](https://docs.astral.sh/uv/) and Node.js 20.9 or newer.
From the project root, start the backend:

```bash
uv run main.py
```

No virtual environment activation or separate dependency installation is needed.
The script declares its Python 3.12 requirement and runtime dependencies using
[uv's inline script metadata](https://docs.astral.sh/uv/guides/scripts/). uv
prepares the environment automatically; the first run may download Python and
packages. Worker processes use the same environment, including PyTorch.

The backend runs at **http://127.0.0.1:8000**. Interactive API documentation is at
**http://127.0.0.1:8000/docs**. Ctrl+C stops the backend and active worker jobs.
It runs one process without automatic reload to avoid interrupting training
when Python files change.

In a second terminal, start the frontend:

```bash
npm ci --prefix frontend  # first setup, or after dependency changes
npm run dev --prefix frontend
```

Open **http://127.0.0.1:3000**.

For a different backend port:

```bash
uv run main.py --port 8001
```

Next.js proxies `/api/*` to FastAPI. If the backend address changes, copy
`frontend/.env.example` to `frontend/.env.local`, set
`BACKEND_URL=http://127.0.0.1:8001`, and restart Next.js.

### Optional combined launcher

The existing launcher can still start both services using the installed project
environment:

```bash
.venv-web/bin/python scripts/dev.py
```

It accepts `--frontend-port` and `--backend-port`, reuses an existing default
Model Studio frontend, and stops only services it starts. For manual Python
setup, create a Python 3.12 environment and install `requirements.txt`.
Both services are intended for local, single-user development; a hosted
installation would need authentication and a dedicated worker queue.

## Workflow

1. **Datasets:** inspect the existing corpus and its topic distribution, preview
   paragraphs, or select **View full dataset** to browse complete records and
   metadata with pagination, search, topic filters, and prepared split selection
   (including quarantine). Upload a UTF-8 `.txt` file up to 25 MB. Separate distinct
   paragraphs with blank lines. Choose a dataset with **Train**.
2. **Training:** choose **New model** or **Continue existing model**. New models
   need a name, dataset, and training step count; optional model settings are
   collapsed. For an existing model, select a saved revision and continue with
   its original dataset, tokenizer, and settings automatically. Each continuation
   runs the saved number of additional steps and saves a new revision. Follow
   progress, training loss, validation loss, and worker logs.
3. **Generate:** choose a completed model, select a topic, and supply opening
   text. Adjust sampling temperature, top-k, token limit, and seed. Copy or
   download the resulting model-generated text.
   Models with a saved demo include **Load demo prompt**; it fills in the prompt
   and sampling controls, then **Generate text** runs fresh checkpoint inference.
   Sampling applies a mild repetition penalty and blocks repeated token trigrams.
4. **Web scraping:** choose Quick start, Myanmar essentials, Culture & language,
   History, Geography, or Broad collection, then select **Start scraping**.
   Presets fill in article/category sources, limits, paragraph length, and request
   delay. Expand **Customize settings** for overrides or select **Custom collection**.
   The app supplies a user agent automatically; set `WIKIMEDIA_USER_AGENT` once
   to include your project/contact details, or override it in custom settings. The
   completed collection becomes a new raw dataset without replacing earlier
   corpora. Failed article requests appear in the job result and logs.
5. **Activity & logs:** inspect persisted job history, view logs, revisit model
   output or training metrics, and cancel active jobs.

The dashboard displays actual local data and job state. Training, collection,
and generation run in subprocesses, so a slow job does not block API requests.
One job of each kind may run at a time. Jobs survive a browser refresh; stopping
or restarting the backend interrupts active jobs rather than resuming them.
Completed model checkpoints and job history remain available after restart.
Scraping progress also streams to the backend terminal running `uv run main.py`,
including article names, paragraph/word counts, errors, and the saved dataset path.
The same worker output remains available in the dashboard's job logs.

## Data and training

Selectable “datasets” are text corpora, not external database connections.
SQLite stores the dashboard's job history only.

- `data/processed/<name>/train.txt`: a prepared training corpus, paired with
  `validation.txt` and optionally `test.txt` in the same directory.
- `data/raw/<name>/paragraphs.jsonl`: Wikipedia records with topics, article
  titles, revision IDs, URLs, license metadata, and cleaned text.
- `data/uploads/*.txt`: user-uploaded plain text corpora.

Prepared corpora use their existing splits. Before training on raw Wikipedia
records, the original preparation pipeline validates records, quarantines weakly
Myanmar-related articles, removes duplicate IDs and normalized exact duplicate
text, and creates deterministic article-level train/validation/test splits.
These derived files are saved inside the training run's artifacts, preserving
the source corpus and existing prepared datasets.

Uploaded text is deduplicated by normalized paragraph text and split into
training and held-out paragraphs. It needs at least three distinct paragraphs;
each training and validation split must also contain more tokens than the
chosen context length. Uploaded plain text receives `<topic:other>` prefixes.
Unlike Wikipedia data, uploaded paragraphs do not carry article provenance or
article-level split guarantees.

Each run trains a byte-level BPE tokenizer **on training text only**, including
reserved `<bos>`, `<eos>`, and topic tokens. A small decoder-only Transformer
then learns next-token prediction with causal attention and AdamW. Defaults are
3 layers, 128-dimensional embeddings, 4 attention heads, 128-token context,
and a target vocabulary of 4,000 tokens. This is a deliberately small starting
model; 300 steps are a workflow experiment, not a quality guarantee.

The best validation-loss checkpoint is saved. Validation loss uses three fixed
sampled batches for run comparison; it is not a comprehensive evaluation of the
entire held-out corpus. Test text is kept separate and is not used for model
selection. Full test-set evaluation and memorization checks remain future work.

Auto device selects CUDA when available, otherwise CPU. Apple Silicon MPS can
be selected explicitly on supported machines. Generation currently runs on CPU.

Topic tokens: `overview`, `history`, `geography`, `culture`, `people`, `economy`,
`politics`, `nature`, and `other`. A topic prefix such as `<topic:history>` guides
the model; this learning-sized model may produce repetitive or inaccurate text.

## Structure

```text
first_ml_model/
├── frontend/
│   ├── app/                 # Next.js App Router, layout, and styles
│   ├── components/          # Dashboard and training loss chart
│   ├── lib/api.ts           # Typed frontend API client
│   └── next.config.ts       # FastAPI proxy
├── backend/
│   ├── app.py               # FastAPI endpoints and worker lifecycle
│   ├── schemas.py           # Validated job settings
│   ├── datasets.py          # Safe corpus discovery and statistics
│   ├── store.py             # SQLite job history and progress
│   ├── engine.py            # Tokenizer training, model training, generation
│   ├── worker.py            # Isolated background job entry point
│   └── settings.py          # Project paths and topics
├── src/
│   ├── scrape.py            # Original Wikipedia client and small collector
│   ├── scrape_large.py      # Original resumable category crawler
│   ├── prepare.py           # Filtering, deduplication, article splits
│   └── model.py             # Causal Transformer architecture
├── configs/                 # Original CLI collection/preparation settings
├── data/                    # Raw, prepared, and uploaded text (ignored)
├── artifacts/
│   ├── studio/              # SQLite history and worker logs (ignored)
│   └── models/<run-id>/      # Tokenizer, checkpoint, and model metadata
├── scripts/dev.py           # Start and stop both local services
├── tests/                   # Collection, preparation, API, model/worker tests
├── main.py                  # FastAPI entry point: uv run main.py
└── requirements.txt
```

A completed model directory contains `checkpoint.pt` (best validation weights),
`last.pt` (latest training state), `tokenizer.json`, and `model.json`.
Metadata records model architecture, dataset ID, seed, all training
settings, token counts, dataset hashes, best validation loss, perplexity, and
parameter count, parent model ID, revision, and cumulative step count. All new
runs retain exact text splits under `data/` inside their model directory.
Continuation restores weights, optimizer state, and random generator state from
`last.pt`, reuses the saved tokenizer and text splits, and preserves the previous
best checkpoint if validation does not improve. The original revision remains
unchanged. Older weights-only models continue from their best checkpoint with a
fresh optimizer; they require the original dataset to still match its saved
hashes. A completed run is required before a model appears in the generation
and continuation selectors. Cancelled runs do not appear as saved models.

`STUDIO_DATA` and `STUDIO_ARTIFACTS` optionally override the data and artifact
roots. They must be set consistently for the backend and its workers; subprocesses
inherit them automatically.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Service health and topic list |
| `GET /api/overview` | Datasets, models, jobs, and topics |
| `GET /api/datasets` | Discovered corpora and sample paragraphs |
| `GET /api/datasets/{id}/records` | Complete records; `offset`, `limit` (1–100), `q`, `topic`, `split` |
| `POST /api/datasets/upload` | Multipart `.txt` upload (`file`) |
| `POST /api/train` | New model settings, or only `model_id` to continue saved settings; returns a job (`202`) |
| `POST /api/train/finetune` | Existing `model_id`, selected `dataset_id`, optional name/steps/evaluation interval; reuses tokenizer and architecture |
| `POST /api/scrape` | Start Wikipedia collection; returns a job (`202`) |
| `GET /api/scrape/presets` | Ready-made Wikipedia collection settings |
| `POST /api/generate` | Start checkpoint inference; returns a job (`202`) |
| `GET /api/models` | Completed model metadata |
| `GET /api/jobs` | Active jobs and recent history (up to 100) |
| `GET /api/jobs/{id}` | Progress, metrics, result, and errors |
| `GET /api/jobs/{id}/logs` | Latest 24 KB of worker output |
| `POST /api/jobs/{id}/cancel` | Terminate an active worker |

Clients select discovered dataset/model IDs rather than submitting arbitrary
filesystem paths. See `/docs` for all request settings and validation limits.

## Original command-line tools

The original collection and preparation commands continue to work:

```bash
.venv-web/bin/python -m src.scrape --max-pages 3
.venv-web/bin/python -m src.scrape_large
.venv-web/bin/python -m src.prepare
```

Settings are in `configs/data.yaml`, `configs/data_large.yaml`, and
`configs/prepare.yaml`. The large **CLI** crawler retains checkpoint/resume
support. Dashboard collection jobs write new datasets and are not resumable.
The small CLI collector and preparation CLI replace files in their configured
output directories. Set a real project/contact user agent for CLI collection:

```bash
export WIKIMEDIA_USER_AGENT="MyProject/0.1 (contact: your@email.com)"
```

## Verification

```bash
.venv-web/bin/python -m pytest -q
npm run typecheck --prefix frontend
npm run build --prefix frontend
```

Tests include real subprocess training and checkpoint inference, cancellation,
restart handling, dataset/path validation, deduplication before splitting,
causal attention, and Wikipedia provenance extraction using a mocked API.

## Attribution

Wikipedia text retains its source license, CC BY-SA 4.0. Preserve article URLs,
revision IDs, and attribution metadata when distributing corpora or derived
materials. Project code needs its own license before distribution.

## Small augmentation-quality iteration

The separate `new_fact_augmentation_v1` dataset adds up to two accepted factual
questions on each of the same 40 limited training passages. These are **additional
source-grounded QA**, not paraphrases: answers may differ from the original but
must be exact spans in the unchanged passage. Same-teacher blind checks are
correlated and provide no human semantic guarantee.

The app recognizes this schema in the dataset explorer and routes registered
`mlx_quality_v1` experiments to the quality runner. The generic protocol form
does not register these datasets. Use the fixed registration step instead:

```bash
.venv-research/bin/python scripts/research_quality.py freeze --dataset <quality-dataset-id>
```

The resulting protocol is a two-condition, seed-17, validation-only iteration.
Select it under Experiments or Results to inspect its recorded runs. It does not
add a baseline or full-data run, and its validation scores do not enter the main
test summary. This is a practical development comparison, not a new held-out
claim. No new test/holdout evaluation is part of this app integration.

### Recorded practical results

- Iteration 1 (`exp-4806632d2eb0`): 18 additional questions across 16 parents.
- Iteration 2 (`exp-f23a4b3ade19`): answer-anchored generation retained those 18
  and added 44, producing 62 questions across 35 parents.
- Both single-seed validation attempts scored 55.0% exact match, below the
  matched repetition result of 57.5%. Neither is a demonstrated improvement.
- The separate 160-item fresh holdout was reserved but not evaluated.

Select the existing protocols to inspect the preserved results. To reproduce
registration of an answer-anchored dataset, use its matching generator module,
not the first-pass registration command:

```bash
.venv-research/bin/python -m backend.research.quality_anchors freeze --dataset <dataset-id>
```

The four-strategy sampling/curriculum grid in `research_improve.py` was implemented
but never launched. It is not part of the reported empirical evidence.
