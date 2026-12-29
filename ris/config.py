"""Settings come from the environment; pipeline variants are named constants."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class PipelineConfig:
    chunking: Literal["tokens", "section"] = "tokens"
    retrieval: Literal["dense", "hybrid"] = "dense"
    vision: Literal["llm", "tesseract"] = "llm"
    rerank: bool = False
    top_k: int = 5


# BASELINE is frozen once measured. FINAL is what run.py uses.
BASELINE = PipelineConfig()
FINAL = PipelineConfig()


@dataclass(frozen=True)
class Settings:
    provider: str
    index_dir: Path
    max_cost_usd: float | None

    @classmethod
    def load(cls) -> "Settings":
        budget = os.getenv("RIS_MAX_COST_USD", "").strip()
        return cls(
            provider=os.getenv("LLM_PROVIDER", "groq").strip().lower(),
            index_dir=Path(os.getenv("RIS_INDEX_DIR", ".ris/index")),
            max_cost_usd=float(budget) if budget else None,
        )
