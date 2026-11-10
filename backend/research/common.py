import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from backend.settings import ARTIFACTS, ROOT

HOME = ARTIFACTS / 'research'
DATASETS = HOME / 'datasets'
RUNS = HOME / 'runs'
PROTOCOLS = HOME / 'protocols'
CONDITIONS = ('repetition', 'augmentation', 'full_data')


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    data = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def read_lines(path):
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def append_line(path, item):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # One append and fsync per record; recover only complete JSON lines.
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def model_registry():
    path = ROOT / 'research' / 'models.json'
    return read_json(path) if path.exists() else {}


def model_path(role):
    registry = model_registry()
    if role not in registry or not Path(registry[role]['path']).is_dir():
        raise ValueError('Run .venv-research/bin/python scripts/research_setup.py first')
    return registry[role]['path']


def checked_directory(root, identifier):
    if not identifier or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in identifier):
        raise ValueError('Invalid identifier')
    path = root / identifier
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Invalid path')
    if not path.is_dir():
        raise ValueError('Not found')
    return path


def qa_messages(item, answer=False):
    # Source passage is provided at both training and inference; this is reading comprehension.
    messages = [{'role': 'user', 'content': 'Answer the question using only the passage. '
                 'Reply with the shortest exact answer copied from the passage, without explanation.\n\n'
                 f"Passage: {item['context']}\n\nQuestion: {item['question']}"}]
    if answer:
        messages.append({'role': 'assistant', 'content': item['answer']})
    return messages


def text_key(value):
    import re
    import unicodedata
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value).casefold()).strip()
