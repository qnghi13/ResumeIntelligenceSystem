import hashlib
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from ris import model_files
from ris.embed import Embedder
from ris.model_files import MODELS, ModelFile, ModelFiles, ensure_model, model_dir

INSTALLED = (model_dir() / "e5-small" / "model.onnx").exists()
needs_model = pytest.mark.skipif(not INSTALLED, reason="embedding model is not downloaded")


@pytest.fixture
def tiny(monkeypatch, tmp_path):
    """A one-file model served from memory."""
    files = [ModelFile("model.onnx", "model.onnx", hashlib.sha256(b"weights").hexdigest())]
    monkeypatch.setitem(MODELS, "tiny", ModelFiles("someone/tiny", "abc", files))
    monkeypatch.setenv("RIS_MODEL_DIR", str(tmp_path))
    urls = []

    def serve(body):
        def fetch(url, target: Path):
            urls.append(url)
            target.write_bytes(body)

        monkeypatch.setattr(model_files, "_fetch", fetch)

    serve(b"weights")
    return serve, urls


def test_model_is_downloaded_once_from_a_pinned_revision(tiny, tmp_path):
    _, urls = tiny
    for _ in range(2):
        folder = ensure_model("tiny")
    assert folder == tmp_path / "tiny"
    assert (folder / "model.onnx").read_bytes() == b"weights"
    assert urls == ["https://huggingface.co/someone/tiny/resolve/abc/model.onnx"]


def test_changed_download_is_refused(tiny, tmp_path):
    serve, _ = tiny
    serve(b"something else")
    with pytest.raises(RuntimeError, match="checksum"):
        ensure_model("tiny")
    assert not (tmp_path / "tiny" / "model.onnx").exists()


@pytest.fixture(scope="module")
def embedder():
    return Embedder("e5-small")


@needs_model
def test_vectors_have_length_one_and_do_not_depend_on_the_batch(embedder):
    texts = ["Python", "Kỹ sư phần mềm tại Hà Nội " * 20, "Accountant"]
    together = embedder.encode(texts, "passage")
    assert together.shape == (3, 384)
    assert np.linalg.norm(together, axis=1) == pytest.approx(1, abs=1e-5)
    alone = np.vstack([embedder.encode([text], "passage") for text in texts])
    assert together == pytest.approx(alone, abs=1e-4)
    assert embedder.encode([], "query").shape == (0, 384)


@needs_model
def test_vietnamese_question_finds_the_english_passage(embedder):
    passages = [
        "Registered nurse in the intensive care unit of a general hospital",
        "Backend engineer who builds REST services in Python",
        "Accountant responsible for month-end closing and tax returns",
    ]
    queries = ["Ai là điều dưỡng?", "Ứng viên nào biết lập trình backend?", "Ai làm kế toán?"]
    scores = embedder.encode(queries, "query") @ embedder.encode(passages, "passage").T
    assert scores.argmax(axis=1).tolist() == [0, 1, 2]


def test_usage_reporting_of_the_runtime_is_off_before_it_loads(tmp_path):
    # onnxruntime reports usage to Microsoft unless this is set before the import
    (tmp_path / "onnxruntime.py").write_text(
        "import os; print(os.environ.get('ORT_DISABLE_TELEMETRY'))"
    )
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), os.getcwd()])
    command = [sys.executable, "-c", "import ris.embed"]
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "1"
