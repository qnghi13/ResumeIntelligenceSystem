"""Download the embedding model. `python -m ris.model_files` does it at Docker build time.

Only the standard library is used, so the Docker layer does not depend on the rest of the code.
"""

import hashlib
import os
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelFile:
    remote: str
    local: str
    sha256: str


@dataclass(frozen=True)
class ModelFiles:
    repo: str
    revision: str
    files: list[ModelFile]


MODELS = {
    "e5-small": ModelFiles(  # MIT license
        repo="intfloat/multilingual-e5-small",
        revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
        files=[
            ModelFile(
                "onnx/tokenizer.json",
                "tokenizer.json",
                "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
            ),
            ModelFile(
                "onnx/model.onnx",
                "model.onnx",
                "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
            ),
        ],
    ),
}


def model_dir() -> Path:
    return Path(os.getenv("RIS_MODEL_DIR", "").strip() or ".ris/models")


def ensure_model(name: str) -> Path:
    """Folder of the model, downloaded on first use. Files are checked before they are kept."""
    model = MODELS[name]
    folder = model_dir() / name
    for file in model.files:
        target = folder / file.local
        if target.exists():
            continue
        folder.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{model.repo}/resolve/{model.revision}/{file.remote}"
        print(f"downloading {url}", file=sys.stderr)
        partial = target.with_suffix(f".{os.getpid()}.part")
        try:
            _fetch(url, partial)
            with partial.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != file.sha256:
                    raise RuntimeError(f"wrong checksum for {url}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
    return folder


def _fetch(url: str, target: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as response, target.open("wb") as out:
        while block := response.read(1 << 20):
            out.write(block)


if __name__ == "__main__":
    for model_name in sys.argv[1:] or ["e5-small"]:
        print(ensure_model(model_name))
