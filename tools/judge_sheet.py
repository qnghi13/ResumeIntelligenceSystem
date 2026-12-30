"""Write 20 answers of the last `eval` for a person to grade, without the verdicts of the judge.

Every second test question, alternating between the final system and the baseline. This choice was
made before the test results were known.

Usage: uv run python -m tools.judge_sheet
"""

import json
from pathlib import Path

DETAILS = Path(".ris/eval/test")
OUTPUT = Path("labels/judge_human.jsonl")
SYSTEMS = ("full_text", "baseline")
SHOWN = ("id", "question", "expected_answer", "answer")


def sheet(details: Path) -> list[dict]:
    answers = {
        name: [json.loads(line) for line in _lines(details / name / "details.jsonl")]
        for name in SYSTEMS
    }
    rows = []
    for number, position in enumerate(range(0, len(answers[SYSTEMS[0]]), 2)):
        system = SYSTEMS[number % 2]
        item = answers[system][position]
        rows.append({key: item[key] for key in SHOWN} | {"system": system, "verdict": None})
    return rows


def _lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").split("\n") if line]


if __name__ == "__main__":
    if OUTPUT.exists():
        raise SystemExit(f"{OUTPUT} exists; it may hold grades")
    rows = sheet(DETAILS)
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"{len(rows)} answers in {OUTPUT}")
