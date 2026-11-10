from typing import Literal

from pydantic import BaseModel, Field, model_validator
from backend.scraping_presets import default_user_agent, get_preset


class TrainingRequest(BaseModel):
    model_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    name: str = Field(default="Myanmar small transformer", min_length=1, max_length=80)
    dataset_id: str | None = Field(default=None, min_length=1, max_length=200)
    steps: int = Field(default=300, ge=1, le=100000)
    batch_size: int = Field(default=16, ge=1, le=64)
    block_size: Literal[32, 64, 128, 256] = 128
    embedding_dim: Literal[64, 128, 256] = 128
    layers: int = Field(default=3, ge=1, le=6)
    heads: Literal[2, 4, 8] = 4
    learning_rate: float = Field(default=0.0003, ge=0.000001, le=0.01)
    vocab_size: int = Field(default=4000, ge=512, le=16000)
    eval_interval: int = Field(default=25, ge=1, le=1000)
    seed: int = Field(default=2026, ge=0, le=2**31 - 1)
    device: Literal["auto", "cpu", "cuda", "mps"] = "auto"

    @model_validator(mode="after")
    def require_dataset_or_model(self):
        if not self.model_id and not self.dataset_id:
            raise ValueError("Choose a dataset for a new model or a saved model to continue")
        return self


class FineTuningRequest(BaseModel):
    model_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    dataset_id: str = Field(min_length=1, max_length=200)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    steps: int = Field(default=5000, ge=1, le=100000)
    eval_interval: int = Field(default=100, ge=1, le=1000)


class ScrapeRequest(BaseModel):
    preset_id: str | None = None
    name: str = Field(default="wikipedia", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,49}$")
    mode: Literal["pages", "categories"] = "pages"
    pages: list[str] = Field(min_length=1, max_length=100)
    max_pages: int = Field(default=20, ge=1, le=1000)
    min_words: int = Field(default=35, ge=10, le=500)
    delay_seconds: float = Field(default=0.5, ge=0.2, le=10)
    category_depth: int = Field(default=1, ge=0, le=2)
    user_agent: str = Field(default_factory=default_user_agent, min_length=10, max_length=300)

    @model_validator(mode="before")
    @classmethod
    def apply_preset(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        if value.get("preset_id"):
            value = {**get_preset(value["preset_id"])["settings"], **value}
        user_agent = value.get("user_agent")
        if user_agent is None or (isinstance(user_agent, str) and not user_agent.strip()):
            value["user_agent"] = default_user_agent()
        return value

    @model_validator(mode="after")
    def check_titles(self):
        self.pages = list(dict.fromkeys(page.strip() for page in self.pages if page.strip()))
        if not self.pages or any(len(page) > 200 or "\n" in page for page in self.pages):
            raise ValueError("Provide nonempty Wikipedia titles up to 200 characters each")
        if self.mode == "categories" and any(not page.startswith("Category:") for page in self.pages):
            raise ValueError("Category names must begin with Category:")
        if any(ord(character) < 32 for character in self.user_agent):
            raise ValueError("User agent cannot contain control characters")
        return self


class GenerationRequest(BaseModel):
    model_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    topic: Literal["overview", "history", "geography", "culture", "people", "economy", "politics", "nature", "other"] = "history"
    prompt: str = Field(default="Myanmar", max_length=2000)
    max_tokens: int = Field(default=120, ge=1, le=512)
    temperature: float = Field(default=0.8, ge=0.1, le=2)
    top_k: int = Field(default=40, ge=1, le=200)
    repetition_penalty: float = Field(default=1.12, ge=1, le=2)
    no_repeat_ngram_size: int = Field(default=3, ge=0, le=6)
    seed: int = Field(default=2026, ge=0, le=2**31 - 1)
