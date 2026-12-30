"""Placeholder commands with valid output. Each one is replaced by a later task in docs/plan.md."""

import json
from pathlib import Path

from ris.config import Settings

RESUME_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png"}
NOT_IMPLEMENTED = "not implemented yet"


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
