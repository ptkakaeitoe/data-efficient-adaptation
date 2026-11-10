"""Training and generation run in workers, keeping heavy imports out of the API."""
import hashlib
import json
import math
import shutil
import time
from pathlib import Path

from backend import store
from backend.datasets import dataset_path
from backend.settings import MODELS, TOPICS


def prepare_training_files(dataset_id, directory):
    path, dataset = dataset_path(dataset_id)
    if dataset["kind"] == "prepared":
        validation = path.parent / "validation.txt"
        if not validation.is_file():
            raise ValueError("This prepared dataset is missing validation.txt")
        return path, validation
    prepared = directory / "data"
    prepared.mkdir(parents=True, exist_ok=True)
    if dataset["kind"] == "raw":
        from src.prepare import prepare
        prepare({"input": str(path), "output_dir": str(prepared), "seed": 2026,
                 "splits": {"train": 0.9, "validation": 0.05, "test": 0.05},
                 "minimum_article_mentions": 2, "minimum_mentions_per_1000_words": 0.5})
    else:
        # A paragraph is the split unit for uploaded plain text; identical paragraphs
        # stay together and are deduplicated before splitting.
        from src.prepare import normalized_text
        text = path.read_text(encoding="utf-8")
        paragraphs = [" ".join(part.split()) for part in text.split("\n\n") if part.strip()]
        if len(paragraphs) < 3:
            paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
        unique = {}
        for paragraph in paragraphs:
            key = normalized_text(paragraph)
            if key:
                unique.setdefault(key, paragraph)
        paragraphs = sorted(unique.values(), key=lambda value: hashlib.sha256(value.encode()).hexdigest())
        if len(paragraphs) < 3:
            raise ValueError("Provide at least three distinct paragraphs, separated by blank lines, for train/validation/test splits.")
        held_out = max(1, math.floor(len(paragraphs) * 0.05))
        splits = {"validation": paragraphs[:held_out], "test": paragraphs[held_out:2 * held_out],
                  "train": paragraphs[2 * held_out:]}
        for name, items in splits.items():
            (prepared / f"{name}.txt").write_text("\n\n".join(f"<topic:other> {p}" for p in items), encoding="utf-8")
    return prepared / "train.txt", prepared / "validation.txt"


def device_for(requested):
    import torch
    if requested == "auto":
        # CPU is a portable default. MPS is available explicitly for supported Macs.
        return "cuda" if torch.cuda.is_available() else "cpu"
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA is unavailable. Choose CPU or Auto.")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise ValueError("Apple MPS is unavailable. Choose CPU or Auto.")
    return requested


def train(job):
    import torch
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    from src.model import LanguageModel, ModelConfig

    config, identifier = job["config"], job["id"]
    torch.set_num_threads(4)
    torch.manual_seed(config["seed"])
    directory = MODELS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    parent_id = config.get("model_id")
    parent = parent_directory = checkpoint = None
    optimizer_restored = False
    fine_tuning = False
    best_step = None
    best = math.inf
    start_step = 0
    if parent_id:
        parent_directory = MODELS / parent_id
        parent = json.loads((parent_directory / "model.json").read_text(encoding="utf-8"))
        fine_tuning = config["dataset_id"] != parent["dataset_id"]
        store.update(identifier, message=f"Loading saved model: {parent['name']}")
        source = parent_directory / "last.pt"
        if not source.exists():
            source = parent_directory / "checkpoint.pt"
        checkpoint = torch.load(source, map_location="cpu", weights_only=True)
        start_step = int(checkpoint.get("step", parent["steps"]))
        if not fine_tuning:
            best = float(parent["validation_loss"])
            best_checkpoint = torch.load(parent_directory / "checkpoint.pt", map_location="cpu", weights_only=True)
            best = float(best_checkpoint.get("validation_loss", best))
            best_step = best_checkpoint.get("step")
            del best_checkpoint
            shutil.copy2(parent_directory / "checkpoint.pt", directory / "checkpoint.pt")
        shutil.copy2(parent_directory / "tokenizer.json", directory / "tokenizer.json")
        tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        saved_data = parent_directory / "data"
        if not fine_tuning and (saved_data / "train.txt").is_file() and (saved_data / "validation.txt").is_file():
            train_path, validation_path = saved_data / "train.txt", saved_data / "validation.txt"
        else:
            train_path, validation_path = prepare_training_files(config["dataset_id"], directory)
    else:
        store.update(identifier, message="Preparing dataset and article splits")
        train_path, validation_path = prepare_training_files(config["dataset_id"], directory)
        tokenizer = Tokenizer(models.BPE(unk_token="<unk>"))
        tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        tokenizer.decoder = decoders.ByteLevel()
        special = ["<unk>", "<bos>", "<eos>"] + [f"<topic:{topic}>" for topic in TOPICS]
        store.update(identifier, message="Training a byte-level BPE tokenizer on training text only")
        tokenizer.train([str(train_path)], trainers.BpeTrainer(vocab_size=config["vocab_size"],
                         min_frequency=2, special_tokens=special,
                         initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=False))
        tokenizer.save(str(directory / "tokenizer.json"))

    if not train_path.stat().st_size or not validation_path.stat().st_size:
        raise ValueError("The dataset needs nonempty training and validation splits. Choose a larger corpus.")
    hashes = {"train_sha256": hashlib.sha256(train_path.read_bytes()).hexdigest(),
              "validation_sha256": hashlib.sha256(validation_path.read_bytes()).hexdigest()}
    if parent and not fine_tuning and any(parent.get(key) and parent[key] != value for key, value in hashes.items()):
        raise ValueError("The original dataset changed. Start a new model for this dataset.")
    # Retain the exact text used by each model so future continuation is independent
    # of a collector replacing or removing its source files.
    snapshot_directory = directory / "data"
    snapshot_directory.mkdir(exist_ok=True)
    for source_path in (train_path, validation_path, train_path.parent / "test.txt"):
        destination = snapshot_directory / source_path.name
        if source_path.is_file() and source_path.resolve() != destination.resolve():
            shutil.copy2(source_path, destination)
    train_path, validation_path = snapshot_directory / "train.txt", snapshot_directory / "validation.txt"

    def encode_file(path):
        values = []
        for paragraph in path.read_text(encoding="utf-8").split("\n\n"):
            if paragraph.strip():
                values.extend([tokenizer.token_to_id("<bos>"), *tokenizer.encode(paragraph.strip()).ids,
                               tokenizer.token_to_id("<eos>")])
        return torch.tensor(values, dtype=torch.long)

    training, validation = encode_file(train_path), encode_file(validation_path)
    block = config["block_size"]
    if min(len(training), len(validation)) <= block:
        raise ValueError(f"Both splits need more than {block} tokens. Choose a larger dataset or shorter context length.")
    device = device_for(config["device"])
    architecture = ModelConfig(**checkpoint["config"]) if checkpoint else ModelConfig(
        vocab_size=tokenizer.get_vocab_size(), block_size=block, embedding_dim=config["embedding_dim"],
        layers=config["layers"], heads=config["heads"])
    if tokenizer.get_vocab_size() != architecture.vocab_size:
        raise ValueError("The saved tokenizer does not match the model vocabulary")
    model = LanguageModel(architecture).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["learning_rate"], weight_decay=0.01)
    if checkpoint:
        model.load_state_dict(checkpoint["state_dict"])
        if "optimizer_state_dict" in checkpoint:
            optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
            optimizer_restored = True
        if "rng_state" in checkpoint:
            torch.set_rng_state(checkpoint["rng_state"])
        if device == "cuda" and "cuda_rng_state" in checkpoint:
            torch.cuda.set_rng_state_all(checkpoint["cuda_rng_state"])
        if device == "mps" and "mps_rng_state" in checkpoint:
            torch.mps.set_rng_state(checkpoint["mps_rng_state"])
        print(f"Continuing {parent['name']} from step {start_step} · optimizer {'restored' if optimizer_restored else 'initialized for legacy checkpoint'}", flush=True)
        del checkpoint
    parameters = sum(p.numel() for p in model.parameters())
    metrics = []
    start = time.monotonic()
    end_step = start_step + config["steps"]
    evaluation_generator = torch.Generator().manual_seed(config["seed"] + 1)
    fixed_starts = torch.randint(len(validation) - block, (config["batch_size"] * 3,), generator=evaluation_generator)

    def batch(data, starts=None):
        if starts is None:
            starts = torch.randint(len(data) - block, (config["batch_size"],))
        x = torch.stack([data[i:i + block] for i in starts]).to(device)
        y = torch.stack([data[i + 1:i + block + 1] for i in starts]).to(device)
        return x, y

    def cpu_state(value):
        if isinstance(value, torch.Tensor):
            return value.detach().cpu()
        if isinstance(value, dict):
            return {key: cpu_state(item) for key, item in value.items()}
        if isinstance(value, list):
            return [cpu_state(item) for item in value]
        if isinstance(value, tuple):
            return tuple(cpu_state(item) for item in value)
        return value

    def save_checkpoint(filename, step, validation_loss):
        state = {"config": model.configuration(), "state_dict": cpu_state(model.state_dict()),
                 "optimizer_state_dict": cpu_state(optimizer.state_dict()), "step": step,
                 "validation_loss": validation_loss, "rng_state": torch.get_rng_state()}
        if device == "cuda":
            state["cuda_rng_state"] = torch.cuda.get_rng_state_all()
        if device == "mps":
            state["mps_rng_state"] = torch.mps.get_rng_state()
        temporary = directory / f"{filename}.tmp"
        torch.save(state, temporary)
        temporary.replace(directory / filename)

    for run_step in range(1, config["steps"] + 1):
        step = start_step + run_step
        if store.get(identifier)["cancel_requested"]:
            raise InterruptedError("Training cancelled")
        model.train()
        x, y = batch(training)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if run_step == 1 or run_step % config["eval_interval"] == 0 or run_step == config["steps"]:
            model.eval()
            with torch.no_grad():
                validation_loss = sum(model(*batch(validation, part))[1].item()
                                      for part in fixed_starts.split(config["batch_size"])) / 3
            point = {"step": step, "train_loss": round(loss.item(), 4),
                     "validation_loss": round(validation_loss, 4), "elapsed_seconds": round(time.monotonic() - start, 1)}
            metrics.append(point)
            print(json.dumps(point), flush=True)
            if validation_loss < best:
                best, best_step = validation_loss, step
                save_checkpoint("checkpoint.pt", step, validation_loss)
            if run_step == config["steps"]:
                save_checkpoint("last.pt", step, validation_loss)
            store.update(identifier, progress=run_step / config["steps"], metrics=metrics,
                         message=f"Step {step}/{end_step} · validation loss {validation_loss:.3f}")
        elif run_step % 5 == 0:
            store.update(identifier, progress=run_step / config["steps"], message=f"Step {step}/{end_step}")

    metadata = {"id": identifier, "name": config["name"], "dataset_id": config["dataset_id"],
                "created_at": store.now(), "parameters": parameters, "steps": end_step,
                "run_steps": config["steps"], "start_step": start_step, "checkpoint_step": best_step,
                "revision": (int(parent.get("revision", 1)) + 1) if parent else 1,
                "parent_model_id": parent_id, "optimizer_restored": optimizer_restored,
                "training_kind": "fine_tune" if fine_tuning else "continue" if parent else "new",
                "validation_loss": round(best, 4), "perplexity": round(math.exp(min(best, 50)), 2),
                "device": device, "architecture": model.configuration(), "training_config": config,
                "train_tokens": len(training), "validation_tokens": len(validation), **hashes}
    (directory / "model.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return {"model_id": identifier, **metadata}


def generate(job):
    import torch
    from tokenizers import Tokenizer
    from src.model import LanguageModel, ModelConfig

    config = job["config"]
    directory = MODELS / config["model_id"]
    torch.set_num_threads(4)
    torch.manual_seed(config["seed"])
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    checkpoint = torch.load(directory / "checkpoint.pt", map_location="cpu", weights_only=True)
    model = LanguageModel(ModelConfig(**checkpoint["config"]))
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    prefix = f"<topic:{config['topic']}> {config['prompt']}"
    ids = [tokenizer.token_to_id("<bos>"), *tokenizer.encode(prefix).ids]
    tokens = torch.tensor([ids], dtype=torch.long)
    generated = []
    suppressed = [tokenizer.token_to_id(value) for value in ["<unk>", "<bos>", *[f"<topic:{topic}>" for topic in TOPICS]]]
    with torch.no_grad():
        for index in range(config["max_tokens"]):
            if store.get(job["id"])["cancel_requested"]:
                raise InterruptedError("Generation cancelled")
            logits, _ = model(tokens[:, -model.config.block_size:])
            logits = logits[:, -1, :]
            penalty = config.get("repetition_penalty", 1.12)
            recent = tokens[0, -64:].unique()
            seen_logits = logits[:, recent]
            logits[:, recent] = torch.where(seen_logits < 0, seen_logits * penalty, seen_logits / penalty)
            ngram_size = config.get("no_repeat_ngram_size", 3)
            if ngram_size and tokens.shape[1] >= ngram_size:
                history = tokens[0].tolist()
                suffix = history[-(ngram_size - 1):] if ngram_size > 1 else []
                banned = {history[start + ngram_size - 1] for start in range(len(history) - ngram_size + 1)
                          if history[start:start + ngram_size - 1] == suffix}
                if banned:
                    logits[:, list(banned)] = -float("inf")
            logits = logits / config["temperature"]
            logits[:, suppressed] = -float("inf")
            values, _ = torch.topk(logits, min(config["top_k"], logits.shape[-1]))
            logits[logits < values[:, [-1]]] = -float("inf")
            next_token = torch.multinomial(torch.softmax(logits, dim=-1), 1)
            value = next_token.item()
            if value == tokenizer.token_to_id("<eos>"):
                break
            generated.append(value)
            tokens = torch.cat((tokens, next_token), dim=1)
            if index % 16 == 0:
                store.update(job["id"], progress=(index + 1) / config["max_tokens"], message=f"Generated {index + 1} tokens")
    return {"text": config["prompt"] + tokenizer.decode(generated), "completion": tokenizer.decode(generated),
            "tokens": len(generated), "model_id": config["model_id"], "topic": config["topic"]}
