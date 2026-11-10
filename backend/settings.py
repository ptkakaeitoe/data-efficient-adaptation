import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("STUDIO_DATA", str(ROOT / "data"))).resolve()
ARTIFACTS = Path(os.environ.get("STUDIO_ARTIFACTS", str(ROOT / "artifacts"))).resolve()
RUNTIME = ARTIFACTS / "studio"
MODELS = ARTIFACTS / "models"
TOPICS = ["overview", "history", "geography", "culture", "people", "economy", "politics", "nature", "other"]
