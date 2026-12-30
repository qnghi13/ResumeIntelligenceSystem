"""Cut resume pages into the pieces that are searched and shown to the model."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ris.config import PipelineConfig
from ris.normalize import fold, is_present_word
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


@dataclass(frozen=True)
class _Entry:
    id: str  # such as "experience.0", its place in the extracted record
    label: str
    keys: list[str]
    years: list[str]
    row: int  # the line where it begins


def _entry_starts(resume: Resume) -> dict[int, dict[int, str]]:
    """Where the entries of the extracted record are printed: page -> offset -> label."""
    lines, entries = _locate(resume)
    starts: dict[int, dict[int, str]] = {}
    for entry in entries:
        line = lines[entry.row]
        starts.setdefault(line.page, {})[line.start] = entry.label
    return starts


def entry_lines(resume: Resume) -> dict[str, tuple[int, str]]:
    """Where each entry is printed: its page, and its first lines as far as needed to show its
    names and years. Entries that are not found are left out."""
    lines, entries = _locate(resume)
    text = {page.page: page.text for page in resume.source.pages}
    first_rows = {entry.row for entry in entries}
    quotes = {}
    for entry in entries:
        page, end = lines[entry.row].page, entry.row + 1
        while end < min(entry.row + NEAR, len(lines)) and lines[end].page == page:
            if end in first_rows:
                break
            end += 1
        block = lines[entry.row : end]
        patterns = [_pattern(value) for value in entry.keys + entry.years]
        places = ([n for n, x in enumerate(block) if p.search(x.text)] for p in patterns)
        last = max((rows[0] for rows in places if rows), default=0)
        stop = block[last].start + len(text[page][block[last].start :].split("\n", 1)[0])
        quotes[entry.id] = (page, " ".join(text[page][block[0].start : stop].split()))
    return quotes


def _locate(resume: Resume) -> tuple[list[_Line], list[_Entry]]:
    lines = [
        _Line(page.page, match.start(), " ".join(fold(match[0]).split()))
        for page in resume.source.pages
        for match in re.finditer(r"[^\n]+", page.text)
    ]
    record = [
        (
            f"{section}.{number}",
            section,
            [value for key in keys if (value := getattr(entry, key))],
            entry,
        )
        for section, keys in ENTRY_KEYS.items()
        for number, entry in enumerate(getattr(resume, section))
    ]
    if resume.skills:
        record.append(("skills", "skills", resume.skills, None))
    entries = []
    taken: set[int] = set()
    for entry_id, section, keys, entry in record:
        dates = [getattr(entry, name, None) for name in ("start_date", "end_date", "date")]
        years = [date[:4] for date in dates if date]
        row = _find_entry(lines, keys, years, taken)
        if row is not None:
            entries.append(_Entry(entry_id, f"{section}: {', '.join(keys)}", keys, years, row))
    return lines, entries


def _find_entry(
    lines: list[_Line], keys: list[str], years: list[str], taken: set[int]
) -> int | None:
    """The first line of the place where most values of the entry stand together. A company may also
    be mentioned in a summary, and a skill in a job."""
    patterns = [_pattern(value) for value in keys]
    hints = [_pattern(year) for year in years]

    def key_length(pattern: re.Pattern, row: int) -> int:
        """Letters of this line that belong to the key, which may go on in the next line."""
        text = lines[row].text
        both = f"{text} {lines[row + 1].text}" if row + 1 < len(lines) else text
        match = pattern.search(text) or pattern.search(both)
        return max(0, min(match.end(), len(text)) - match.start()) if match else 0

    def below(row: int, count: int) -> list[_Line]:
        return [line for line in lines[row : row + count] if line.page == lines[row].page]

    def together(row: int) -> tuple[int, float]:
        near = below(row, NEAR)
        found = sum(any(p.search(line.text) for line in near) for p in patterns + hints)
        return found, max(key_length(p, row) for p in patterns) / len(lines[row].text)

    rows = [
        row
        for row in range(len(lines))
        if row not in taken and any(key_length(p, row) for p in patterns)
    ]
    if not rows:
        return None
    best = max(rows, key=together)  # the first one of equals
    # A date above the entry is its own only when none follows; else it ends the entry before
    dated = hints and any(all(h.search(x.text) for h in hints) for x in below(best, 3))

    def belongs(row: int) -> bool:
        if row < 0 or row in taken or lines[row].page != lines[best].page:
            return False
        text = lines[row].text
        if any(key_length(p, row) for p in patterns):
            return True
        short = sum(char.isalpha() for char in text) <= DATE_LETTERS
        is_date = short and any(hint.search(text) for hint in hints)
        return not dated and (is_date or (is_present_word(text) and belongs(row - 1)))

    while belongs(best - 1):
        best -= 1
    # A later entry with a similar title must not start at a line of this one
    taken.add(best)
    for pattern in patterns:
        own = (best + n for n, line in enumerate(below(best, NEAR)) if pattern.search(line.text))
        taken.update(list(own)[:1])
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
