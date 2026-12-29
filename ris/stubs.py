"""Placeholder commands with valid output. Each one is replaced by a later task in docs/plan.md."""

import hashlib
import json
from pathlib import Path

from ris.config import Settings
from ris.schema import Resume, Source

RESUME_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png"}
NOT_IMPLEMENTED = "not implemented yet"


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract(input_dir: Path, output_dir: Path) -> int:  # Task 6
    output_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(input_dir.iterdir()):
        if path.suffix.lower() not in RESUME_SUFFIXES:
            continue
        source = Source(
            resume_id=path.stem,
            file=path.name,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        record = Resume.empty(source, NOT_IMPLEMENTED)
        _write_json(output_dir / f"{path.stem}.json", record.model_dump(mode="json"))
    return 0


def index(input_dir: Path) -> int:  # Task 8
    ids = sorted(
        p.stem for p in input_dir.iterdir() if p.suffix.lower() in RESUME_SUFFIXES | {".json"}
    )
    _write_json(Settings.load().index_dir / "index.json", {"resume_ids": ids})
    return 0


def ask(questions: Path, output: Path) -> int:  # Task 9
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as out:
        for line in questions.read_text(encoding="utf-8").splitlines():
            answer = {
                "id": json.loads(line)["id"],
                "answer": NOT_IMPLEMENTED,
                "citations": [],
                "answerable": False,
            }
            out.write(json.dumps(answer, ensure_ascii=False) + "\n")
    return 0


def evaluate(labels: Path, output: Path) -> int:  # Task 10
    _write_json(output, {"status": NOT_IMPLEMENTED})
    return 0
