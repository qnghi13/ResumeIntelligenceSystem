"""Write the tables of REPORT.md from metrics.json, so no number is typed by hand.

Usage: uv run python -m tools.report_tables
"""

import json
import re
from pathlib import Path

FINAL = "full_text"
NAMES = ["baseline", "full_text", "tesseract"]


def tables(metrics: dict) -> dict[str, str]:
    return {
        "results": _results(metrics["splits"]),
        "fields": _fields(metrics["splits"]["test"][FINAL]["extraction"]),
        "questions": _questions(metrics["splits"]),
        "experiments": _experiments(metrics["splits"]),
    }


def fill(report: str, made: dict[str, str]) -> str:
    def new(match: re.Match) -> str:
        return f"{match[1]}\n{made[match[2]]}\n<!-- end -->"

    return re.sub(r"(<!-- table: (\w+) -->)\n(?:\|.*\n)*<!-- end -->", new, report)


def _table(head: list, rows: list[list]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)


def _count(scores: dict, verdict: str) -> int:
    return list(scores["verdicts"].values()).count(verdict)


def _of(share: float, n: int) -> str:
    return f"{round(share * n)} of {n}"


def _results(splits: dict) -> str:
    dev, test = (splits[name][FINAL] for name in ("dev", "test"))

    def row(name, value):
        return [name, value(test), value(dev)]

    def three(x):
        return f"{x:.3f}"

    return _table(
        ["Metric", "Test", "Dev"],
        [
            row(
                "Extraction precision / recall / **F1**",
                lambda s: " / ".join(
                    three(s["extraction"]["micro"][k]) for k in ("precision", "recall", "f1")
                ),
            ),
            row("Mean F1 per resume", lambda s: three(s["extraction"]["mean_resume_f1"])),
            row(
                "Recall@1 / @3 / @5 / @10",
                lambda s: " / ".join(three(s["retrieval"][f"recall@{k}"]) for k in (1, 3, 5, 10)),
            ),
            row("MRR", lambda s: three(s["retrieval"]["mrr"])),
            row(
                "Answers correct / partial / incorrect",
                lambda s: " / ".join(
                    str(_count(s, v)) for v in ("correct", "partial", "incorrect")
                ),
            ),
            row("Citation accuracy", lambda s: three(s["citations"]["accuracy"])),
            row("Labeled sources cited", lambda s: three(s["citations"]["source_recall"])),
            row(
                "Correct refusals",
                lambda s: _of(s["refusals"]["correct_refusal"], s["refusals"]["n_unanswerable"]),
            ),
            row(
                "False refusals",
                lambda s: _of(s["refusals"]["false_refusal"], s["refusals"]["n_answerable"]),
            ),
            row(
                "USD per resume / per question",
                lambda s: "{per_resume:.4f} / {per_question:.4f}".format(**s["cost_usd"]),
            ),
            row(
                "Seconds per question, mean / max",
                lambda s: "{mean:.1f} / {max:.1f}".format(**s["seconds"]["per_question"]),
            ),
        ],
    )


def _fields(extraction: dict) -> str:
    fields = extraction["fields"]
    return _table(
        ["", *fields],
        [
            [name, *(f"{field[key]:.3f}" for field in fields.values())]
            for name, key in (("Precision", "precision"), ("Recall", "recall"), ("F1", "f1"))
        ],
    )


def _questions(splits: dict) -> str:
    rows = []
    for kind, scores in splits["test"][FINAL]["answers"]["by_type"].items():
        search = splits["test"][FINAL]["retrieval"]["by_type"].get(kind)
        dev = splits["dev"][FINAL]["answers"]["by_type"][kind]
        rows.append(
            [
                kind,
                _of(scores["correct"], scores["n"]),
                _of(dev["correct"], dev["n"]),
                f"{search['recall@3']:.3f}" if search else "–",
                f"{search['mrr']:.3f}" if search else "–",
            ]
        )
    return _table(
        ["Question type", "Correct, test", "Correct, dev", "Recall@3, test", "MRR, test"], rows
    )


def _experiments(splits: dict) -> str:
    rows = [
        ("Extraction F1", lambda s: f"{s['extraction']['micro']['f1']:.3f}"),
        ("Recall@3", lambda s: f"{s['retrieval']['recall@3']:.3f}"),
        (
            "Correct / partial / incorrect",
            lambda s: " / ".join(str(_count(s, v)) for v in ("correct", "partial", "incorrect")),
        ),
        ("Citation accuracy", lambda s: f"{s['citations']['accuracy']:.3f}"),
        (
            "False refusals",
            lambda s: round(s["refusals"]["false_refusal"] * s["refusals"]["n_answerable"]),
        ),
        ("USD per resume", lambda s: f"{s['cost_usd']['per_resume']:.4f}"),
        ("USD per question", lambda s: f"{s['cost_usd']['per_question']:.4f}"),
        ("Seconds per resume", lambda s: f"{s['seconds']['per_resume']['mean']:.1f}"),
        ("Seconds per question", lambda s: f"{s['seconds']['per_question']['mean']:.1f}"),
    ]
    columns = [(split, name) for split in ("dev", "test") for name in NAMES]
    return _table(
        ["", *(f"{split}: {name}" for split, name in columns)],
        [
            [title, *(value(splits[split][name]) for split, name in columns)]
            for title, value in rows
        ],
    )


if __name__ == "__main__":
    path = Path("REPORT.md")
    metrics = json.loads(Path("metrics.json").read_text(encoding="utf-8"))
    path.write_text(fill(path.read_text(encoding="utf-8"), tables(metrics)), encoding="utf-8")
