import json
from pathlib import Path

from tools.report_tables import fill, tables

ROOT = Path(__file__).resolve().parents[1]


def test_the_tables_of_the_report_come_from_the_metrics():
    metrics = json.loads((ROOT / "metrics.json").read_text(encoding="utf-8"))
    report = (ROOT / "REPORT.md").read_text(encoding="utf-8")

    made = tables(metrics)
    assert all(f"<!-- table: {name} -->" in report for name in made)
    assert fill(report, made) == report  # run `python -m tools.report_tables` after a new eval


def test_a_changed_number_is_noticed():
    text = "a\n<!-- table: x -->\n| 1 |\n<!-- end -->\nb\n"
    assert fill(text, {"x": "| 2 |"}) == text.replace("| 1 |", "| 2 |")


def test_an_empty_table_does_not_swallow_the_text_after_it():
    text = "<!-- table: x -->\n<!-- end -->\nkeep\n<!-- table: y -->\n<!-- end -->\n"
    assert "keep" in fill(text, {"x": "| 1 |", "y": "| 2 |"})
