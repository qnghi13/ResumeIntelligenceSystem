"""Check that a quote really appears on a resume page."""

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from ris.schema import PageText

MAX_TRIES = 5
_SIGNS = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"', "‐": "-", "‑": "-", "–": "-", "—": "-", "−": "-",
    "•": " ", "●": " ", "▪": " ", "◦": " ", "·": " ",
})  # fmt: skip


@dataclass(frozen=True)
class QuoteMatch:
    page: int
    score: float


def find_quote(quote: str, pages: list[PageText], threshold: int = 90) -> QuoteMatch | None:
    """The page that matches best. Letters may differ a little, as OCR does; digits may not."""
    wanted = _plain(quote)
    if not any(char.isalnum() for char in wanted):
        return None
    best = None
    for page in pages:
        score = _score(wanted, _plain(page.text), threshold)
        if score >= threshold and (best is None or score > best.score):
            best = QuoteMatch(page.page, score)
    return best


def _score(quote: str, text: str, threshold: int) -> float:
    if re.search(rf"(?<!\w){re.escape(quote)}(?!\w)", text):
        return 100.0
    for _ in range(MAX_TRIES):
        found = fuzz.partial_ratio_alignment(quote, text, score_cutoff=threshold)
        if found is None or found.dest_end == found.dest_start:
            return 0.0
        start, end = _whole_words(text, found.dest_start, found.dest_end)
        score = fuzz.ratio(quote, text[start:end])
        if score >= threshold and _digits(quote) == _digits(text[start:end]):
            return score
        # The same words may appear again with the right number, so hide this place and look on
        text = text[:start] + "\0" * (end - start) + text[end:]
    return 0.0


def _whole_words(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    while start > 0 and text[start].isalnum() and text[start - 1].isalnum():
        start -= 1
    while end < len(text) and text[end - 1].isalnum() and text[end].isalnum():
        end += 1
    return start, end


def _digits(text: str) -> str:
    return "".join(re.findall(r"\d", text))


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_SIGNS).casefold()
    return " ".join(text.split())
