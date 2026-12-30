"""Placeholder commands with valid output. Each one is replaced by a later task in docs/plan.md."""

import json
from pathlib import Path

NOT_IMPLEMENTED = "not implemented yet"


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def evaluate(labels: Path, output: Path) -> int:  # Task 10
    _write_json(output, {"status": NOT_IMPLEMENTED})
    return 0
