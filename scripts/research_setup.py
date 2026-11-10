"""Download pinned public weights without executing model repository code."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('HF_HOME', str(ROOT / 'artifacts' / 'huggingface'))
os.environ.setdefault('HF_HUB_DISABLE_XET', '1')


def main():
    from huggingface_hub import HfApi, snapshot_download
    records = {}
    # Frozen study revisions; do not silently switch to today's repository HEAD.
    models = [
        ('student', 'HuggingFaceTB/SmolLM2-135M-Instruct', '12fd25f77366fa6b3b4b768ec3050bf629380bac'),
        ('teacher', 'mlx-community/Qwen2.5-1.5B-Instruct-4bit', '8b403126fc14f14cfc99bb4cfa72ecbc129ea677'),
    ]
    for role, repo, revision in models:
        api = HfApi()
        info = api.model_info(repo, revision=revision)
        destination = ROOT / 'artifacts' / 'base_models' / repo.split('/')[-1]
        print(f'Downloading {role}: {repo}@{info.sha}', flush=True)
        snapshot_download(repo, revision=info.sha, local_dir=destination,
                          allow_patterns=['*.json', '*.safetensors', '*.model', '*.txt', '*.jinja', 'LICENSE*', 'README.md'])
        records[role] = {'repository': repo, 'revision': info.sha, 'path': str(destination),
                         'license': 'apache-2.0', 'downloaded_at': datetime.now(timezone.utc).isoformat()}
        print(f'Ready: {destination}', flush=True)
    path = ROOT / 'research' / 'models.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(records, indent=2))


if __name__ == '__main__':
    main()
