"""Settings come from the environment; pipeline variants are named constants."""

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class PipelineConfig:
    chunking: Literal["tokens", "section"] = "tokens"
    embedding: str = "e5-small"  # a key of ris.model_files.MODELS
    retrieval: Literal["dense", "hybrid"] = "dense"
    vision: Literal["llm", "tesseract"] = "llm"
    rerank: bool = False  # filtered candidates only: five are enough unless more fit
    top_k: int = 5
    # What decides whom and what to search for: the full names in the question, or a model call that
    # also sorts the question by kind and writes more search phrases, or a model call that writes
    # conditions on the extracted fields
    planning: Literal["names", "llm", "filter"] = "names"
    # What questions about several people get besides the search results: nothing; one table with
    # everyone's fields; the fields of those who pass a screening in small groups; or their text
    # "filtered" replaces the search results: only the fields of the people a question is about.
    # "filtered_full_text" adds the whole text of these people
    candidates: Literal[
        "none", "table", "groups", "groups_full_text", "filtered", "filtered_full_text"
    ] = "none"
    # What proves an answer: words the model copies, or an extracted entry that it names and code
    # finds in the resume
    citing: Literal["quotes", "entries"] = "quotes"


# BASELINE is frozen once measured. FINAL is what run.py uses.
BASELINE = PipelineConfig(chunking="section", planning="filter", candidates="filtered")
FINAL = replace(BASELINE, candidates="filtered_full_text")


@dataclass(frozen=True)
class Provider:
    base_url: str
    key_name: str
    text_model: str
    vision_model: str
    judge_model: str


PROVIDERS = {
    "groq": Provider(
        base_url="https://api.groq.com/openai/v1",
        key_name="GROQ_API_KEY",
        text_model="openai/gpt-oss-120b",
        vision_model="qwen/qwen3.8-27b",
        judge_model="qwen/qwen3.8-27b",
    ),
    "gemini": Provider(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        key_name="GEMINI_API_KEY",
        text_model="gemini-3.5-flash-lite",
        vision_model="gemini-3.5-flash-lite",
        judge_model="gemini-3.5-flash-lite",
    ),
}


@dataclass(frozen=True)
class ModelSpec:
    """USD per million tokens, and the least reasoning the model allows."""

    input_price: float
    output_price: float
    cached_price: float | None = None
    reasoning_effort: str | None = None


# Prices read from the providers' pricing pages on 2026-12-29.
MODELS = {
    "openai/gpt-oss-120b": ModelSpec(0.33, 0.71, 0.17, "low"),
    "openai/gpt-oss-20b": ModelSpec(0.17, 0.36, None, "low"),
    "qwen/qwen3.8-27b": ModelSpec(0.80, 4.00, None, "none"),
    "gemini-3.5-flash-lite": ModelSpec(0.30, 2.50, None, "low"),
}


@dataclass(frozen=True)
class Settings:
    provider: str
    base_url: str
    key_name: str
    api_key: str | None = field(repr=False)
    models: dict[str, str]
    state_dir: Path
    index_dir: Path
    max_cost_usd: float | None
    concurrency: int = 4

    @classmethod
    def load(cls) -> "Settings":
        def env(name: str, default: str = "") -> str:
            return os.getenv(name, "").strip() or default

        name = env("LLM_PROVIDER", "groq").lower()
        if name not in PROVIDERS:
            raise ValueError(f"LLM_PROVIDER must be one of {sorted(PROVIDERS)}, got {name!r}")
        provider = PROVIDERS[name]
        state_dir = Path(env("RIS_STATE_DIR", ".ris"))
        budget = env("RIS_MAX_COST_USD")
        return cls(
            provider=name,
            base_url=provider.base_url,
            key_name=provider.key_name,
            api_key=env(provider.key_name) or None,
            models={
                "text": env("TEXT_MODEL", provider.text_model),
                "vision": env("VISION_MODEL", provider.vision_model),
                "judge": env("JUDGE_MODEL", provider.judge_model),
            },
            state_dir=state_dir,
            index_dir=Path(env("RIS_INDEX_DIR", str(state_dir / "index"))),
            max_cost_usd=float(budget) if budget else None,
            concurrency=max(1, int(env("RIS_CONCURRENCY", "4"))),
        )
