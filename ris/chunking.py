"""Cut resume pages into the pieces that are searched and shown to the model."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ris.config import PipelineConfig
from ris.normalize import fold
from ris.schema import Resume

SIZE = 200
OVERLAP = 40
# The fields that say which entry it is
ENTRY_KEYS = {
    "education": ("institution", "degree"),
    "experience": ("company", "title"),
    "projects": ("name",),
    "certifications": ("name",),
}
NEAR = 5  # lines in which the values of one entry are expected
DATE_LETTERS = 12  # a line with a year and few letters is a date, such as "tháng 3/2020 - nay"
# Counting words and signs, not model tokens, keeps chunks the same when the model changes
_TOKEN = re.compile(r"\w+|[^\w\s]")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    resume_id: str
    page: int
    header: str  # says whose text it is; not part of the resume page
    text: str  # exactly as on the page, so it can be quoted

    @property
    def embedded_text(self) -> str:
        return f"{self.header}\n{self.text}" if self.header else self.text


def chunk_resume(resume: Resume, cfg: PipelineConfig) -> list[Chunk]:
    resume_id, name = resume.source.resume_id, resume.name or ""
    starts = _entry_starts(resume) if cfg.chunking == "section" else {}
    chunks = []
    for page in resume.source.pages:
        cuts = sorted(starts.get(page.page, {}).items())
        # What comes before the first entry, or was not extracted, is kept without a label
        pieces = zip([(0, "")] + cuts, [start for start, _ in cuts] + [len(page.text)], strict=True)
        texts = [
            (" - ".join(filter(None, (name, label))), text)
            for (start, label), end in pieces
            for text in _windows(page.text[start:end])
        ]
        chunks += [
            Chunk(f"{resume_id}:{page.page}:{number}", resume_id, page.page, header, text)
            for number, (header, text) in enumerate(texts)
        ]
    return chunks


@dataclass(frozen=True)
class _Line:
    page: int
    start: int
    text: str  # folded


def _entry_starts(resume: Resume) -> dict[int, dict[int, str]]:
    """Where the entries of the extracted record are printed: page -> offset -> label."""
    lines = [
        _Line(page.page, match.start(), " ".join(fold(match[0]).split()))
        for page in resume.source.pages
        for match in re.finditer(r"[^\n]+", page.text)
    ]
    entries = [
        (section, [value for key in keys if (value := getattr(entry, key))], entry)
        for section, keys in ENTRY_KEYS.items()
        for entry in getattr(resume, section)
    ]
    if resume.skills:
        entries.append(("skills", resume.skills, None))
    starts: dict[int, dict[int, str]] = {}
    taken: set[int] = set()
    for section, keys, entry in entries:
        dates = [getattr(entry, name, None) for name in ("start_date", "end_date", "date")]
        row = _find_entry(lines, keys, [date[:4] for date in dates if date], taken)
        if row is not None:
            taken.add(row)
            line = lines[row]
            starts.setdefault(line.page, {})[line.start] = f"{section}: {', '.join(keys)}"
    return starts


def _find_entry(
    lines: list[_Line], keys: list[str], years: list[str], taken: set[int]
) -> int | None:
    """The first line of the place where most values of the entry stand together. A company may also
    be mentioned in a summary, and a skill in a job."""
    patterns = [_pattern(value) for value in keys]
    hints = [_pattern(year) for year in years]

    def key_length(row: int) -> int:
        """Letters of this line that belong to a key, which may go on in the next line."""
        text = lines[row].text
        both = f"{text} {lines[row + 1].text}" if row + 1 < len(lines) else text
        matches = [pattern.search(text) or pattern.search(both) for pattern in patterns]
        return max((min(m.end(), len(text)) - m.start() for m in matches if m), default=0)

    def together(row: int) -> tuple[int, float]:
        near = [line.text for line in lines[row : row + NEAR] if line.page == lines[row].page]
        found = sum(any(p.search(text) for text in near) for p in patterns + hints)
        return found, key_length(row) / len(lines[row].text)

    rows = [row for row in range(len(lines)) if row not in taken and key_length(row) > 0]
    if not rows:
        return None
    best = max(rows, key=together)  # the first one of equals

    def belongs(row: int) -> bool:
        if row < 0 or row in taken or lines[row].page != lines[best].page:
            return False
        letters = sum(char.isalpha() for char in lines[row].text)
        is_date = letters <= DATE_LETTERS and any(hint.search(lines[row].text) for hint in hints)
        return key_length(row) > 0 or is_date

    while belongs(best - 1):
        best -= 1
    return best


def _pattern(value: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(' '.join(fold(value).split()))}(?!\w)")


def _windows(text: str) -> Iterator[str]:
    tokens = list(_TOKEN.finditer(text))
    for start in range(0, len(tokens), SIZE - OVERLAP):
        window = tokens[start : start + SIZE]
        yield text[window[0].start() : window[-1].end()]
        if start + SIZE >= len(tokens):
            return
