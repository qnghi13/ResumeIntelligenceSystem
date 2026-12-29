from pathlib import Path

from ris.config import BASELINE, FINAL, PipelineConfig, Settings


def test_baseline_is_token_chunks_with_dense_search():
    assert (
        PipelineConfig(chunking="tokens", retrieval="dense", vision="llm", rerank=False, top_k=5)
        == BASELINE
    )
    assert FINAL == BASELINE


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
