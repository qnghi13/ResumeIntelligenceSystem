from dataclasses import replace
from pathlib import Path

import pytest

from ris.config import BASELINE, FINAL, PipelineConfig, Settings


def test_baseline_filters_on_metadata_and_answers_from_fields():
    assert (
        PipelineConfig(
            chunking="section",
            retrieval="dense",
            vision="llm",
            rerank=False,
            top_k=5,
            planning="filter",
            candidates="filtered",
            citing="quotes",
        )
        == BASELINE
    )


def test_final_also_shows_the_whole_resumes():
    assert replace(BASELINE, candidates="filtered_full_text") == FINAL


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("RIS_INDEX_DIR", "/data/index")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    settings = Settings.load()

    assert settings.index_dir == Path("/data/index")
    assert settings.provider == "gemini"


def test_empty_budget_means_no_limit(monkeypatch):
    monkeypatch.setenv("RIS_MAX_COST_USD", "")
    assert Settings.load().max_cost_usd is None

    monkeypatch.setenv("RIS_MAX_COST_USD", "4")
    assert Settings.load().max_cost_usd == 4.0


def test_provider_selects_key_url_and_models(monkeypatch):
    for name in ("TEXT_MODEL", "VISION_MODEL", "JUDGE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "groq-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    groq = Settings.load()
    assert groq.api_key == "groq-key"
    assert groq.models == {
        "text": "openai/gpt-oss-120b",
        "vision": "qwen/qwen3.8-27b",
        "judge": "qwen/qwen3.8-27b",
    }

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("TEXT_MODEL", "my-model")
    gemini = Settings.load()
    assert gemini.api_key == "gemini-key"
    assert gemini.models["text"] == "my-model"
    assert "googleapis" in gemini.base_url


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "acme")
    with pytest.raises(ValueError, match="acme"):
        Settings.load()
