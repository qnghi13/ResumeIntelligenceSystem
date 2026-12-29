"""List label values that cannot be found in the resume text, to guide manual review.

Usage: uv run python -m tools.check_labels
"""

import json
import re
import unicodedata
from pathlib import Path

import pypdfium2

ORIGINALS = Path("data/originals")
DATE = re.compile(r"(\d{4})(?:-(\d{2}))?")
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _squash(text: str) -> str:
    """Ignore case, spacing, line-end hyphens and quote style, which layouts change freely."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("\u2019", "'")
    return re.sub(r"[\s\-‐‑–—]+", "", text)


def _date_forms(value: str) -> list[str]:
    year, month = DATE.fullmatch(value).groups()
    if month is None:
        return [year]
    number = int(month)
    return [
        f"{month}/{year}",
        f"{number}/{year}",
        f"{month}.{year}",
        f"{year}-{month}",
        f"tháng {number}/{year}",
        f"tháng {month}/{year}",
        f"tháng {number} năm {year}",
    ] + [f"{MONTHS[number - 1]}{rest} {year}" for rest in _month_endings(number)]


def _month_endings(number: int) -> list[str]:
    full = [
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    ][number - 1]
    return ["", ".", full[3:], full[3:4]]


def missing_values(label: dict, text: str) -> list[str]:
    page = _squash(text)
    missing = []

    def visit(value, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            for number, child in enumerate(value):
                visit(child, f"{path}[{number}]")
        elif isinstance(value, str):
            is_date = path.endswith("date") and DATE.fullmatch(value)
            forms = _date_forms(value) if is_date else [value]
            # Descriptions are checked line by line: bullets sit between the lines.
            parts = [forms] if is_date else [[line] for line in value.splitlines()]
            if not all(any(_squash(form) in page for form in part) for part in parts):
                missing.append(f"{path}: {value}")

    visit(label, "")
    return missing


def original_text(resume_id: str) -> str | None:
    """Text of the clean original, which also exists for resumes we later scanned."""
    text = ORIGINALS / f"{resume_id}.txt"
    if text.exists():
        return text.read_text(encoding="utf-8")
    pdf = ORIGINALS / f"{resume_id}.pdf"
    if not pdf.exists():
        return None
    # PDFium keeps separately drawn Vietnamese tone marks on their letters; pdfplumber does not
    with pypdfium2.PdfDocument(pdf) as document:
        return "\n".join(page.get_textpage().get_text_range() for page in document)


def main() -> None:
    labels = json.loads(Path("labels/ie_gold.json").read_text(encoding="utf-8"))
    total = 0
    for resume_id, label in labels.items():
        text = original_text(resume_id)
        if text is None:
            print(f"{resume_id}: no original text, check by eye")
            continue
        problems = missing_values(label, text)
        total += len(problems)
        print(f"{resume_id}: {len(problems)} value(s) not found")
        for problem in problems:
            print(f"    {problem[:150]}")
    print(f"total: {total}")


if __name__ == "__main__":
    main()
