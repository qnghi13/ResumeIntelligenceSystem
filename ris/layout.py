"""Text of a PDF page in reading order, from the characters PDFium finds.

PDFium returns text in the order it is stored, which is nearly always the reading order. Two things
are repaired here: spaces it adds after letters whose tone mark is drawn separately, and pages that
store two columns row by row or lines in no useful order.
"""

import unicodedata
from dataclasses import dataclass, field

import pypdfium2
import pypdfium2.raw as pdfium

MARK_HEIGHT = 0.35  # a letter this low, relative to its neighbor, is measured by its mark only
MIN_SPACE = 0.12  # of the line height
FRAGMENT_GAP = 1.2  # a wider gap, in line heights, may be the space between two columns
MIN_COLUMN_ROWS = 5
MIN_COLUMN_SHARE = 0.15  # of the characters on the page
MAX_CROSSING = 0.15  # lines that may run across both columns, such as the header
MAX_JUMPS = 3


@dataclass
class _Char:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class _Fragment:
    """Characters next to each other on one line."""

    chars: list[_Char] = field(default_factory=list)
    text: str = ""
    new_line: bool = True

    def add(self, char: _Char) -> None:
        self.chars.append(char)
        self.text += char.text

    def measure(self) -> "_Fragment":
        self.x0 = min(char.x0 for char in self.chars)
        self.x1 = max(char.x1 for char in self.chars)
        self.y0 = min(char.y0 for char in self.chars)
        self.y1 = max(char.y1 for char in self.chars)
        return self

    def same_row(self, other: "_Fragment") -> bool:
        overlap = min(self.y1, other.y1) - max(self.y0, other.y0)
        return overlap > 0.5 * min(self.y1 - self.y0, other.y1 - other.y0)


def page_text(page: pypdfium2.PdfPage) -> str:
    fragments = _fragments(page.get_textpage())
    if page.get_rotation() == 0:
        fragments = _reading_order(fragments, page.get_width())
    text = ""
    for fragment in fragments:
        text += ("\n" if fragment.new_line else " ") + fragment.text.strip()
    return text.strip()


def _fragments(textpage: pypdfium2.PdfTextPage) -> list[_Fragment]:
    found: list[_Fragment] = []
    current = _Fragment()
    last: _Char | None = None  # last visible character on this line
    space = ""

    def close(new_line: bool) -> None:
        nonlocal current, last, space
        if current.chars:
            found.append(current.measure())
            current = _Fragment(new_line=new_line)
        elif new_line:
            current.new_line = True
        last, space = None, ""

    for index in range(textpage.count_chars()):
        text = chr(pdfium.FPDFText_GetUnicode(textpage, index))
        if pdfium.FPDFText_IsHyphen(textpage, index):  # a line-end hyphen has a code of its own
            text = "-"
        if text in "\r\n":
            close(new_line=True)
            continue
        if text.isspace():
            space = "added" if pdfium.FPDFText_IsGenerated(textpage, index) else "printed"
            continue
        x0, y0, x1, y1 = textpage.get_charbox(index, loose=True)
        char = _Char(text, x0, y0, x1, y1)
        previous = last
        if previous:
            _restore_letter_box(char, previous, touching=not space)
            height = previous.y1 - previous.y0
            gap = char.x0 - previous.x1
            if gap < -height:  # back to the left: PDFium joined two rows of similar height
                close(new_line=True)
            elif gap > FRAGMENT_GAP * height:
                close(new_line=False)
            elif space == "printed" or (space and gap > MIN_SPACE * height):
                current.text += " "
        current.add(char)
        last, space = char, ""
    close(new_line=True)
    return found


def _restore_letter_box(char: _Char, previous: _Char, touching: bool) -> None:
    """Some fonts draw a letter and its tone mark separately, and PDFium reports only the mark."""
    height = previous.y1 - previous.y0
    has_mark = len(unicodedata.normalize("NFD", char.text)) > 1
    if not has_mark or char.y1 - char.y0 >= MARK_HEIGHT * height:
        return
    # The mark sits in the middle of its letter, and the letter starts where the last one ended
    middle = (char.x0 + char.x1) / 2
    half = middle - previous.x1 if touching else 0.25 * height
    char.x0, char.x1 = middle - half, middle + half
    char.y0, char.y1 = previous.y0, previous.y1


def _reading_order(fragments: list[_Fragment], width: float) -> list[_Fragment]:
    if gutter := _find_gutter(fragments, width):
        sides = [side for f in fragments if (side := _side(f, gutter))]
        switches = sum(a != b for a, b in zip(sides, sides[1:], strict=False))
        if switches > MAX_JUMPS and not _is_table(fragments, gutter):
            return _by_columns(fragments, gutter)
        return fragments
    jumps = sum(b.y0 > a.y1 and b.new_line for a, b in zip(fragments, fragments[1:], strict=False))
    return _by_rows(fragments) if jumps > MAX_JUMPS else fragments


def _side(fragment: _Fragment, gutter: float) -> str:
    """Empty for a line that crosses the gutter."""
    return "left" if fragment.x1 <= gutter else "right" if fragment.x0 >= gutter else ""


def _find_gutter(fragments: list[_Fragment], width: float) -> float | None:
    """Middle of the widest vertical strip that separates two sizable groups of lines."""
    total = sum(len(fragment.text) for fragment in fragments)
    strips: list[tuple[int, list[float]]] = []  # crossing lines, positions
    for step in range(15, 86):
        x = width * step / 100
        sides = [_side(fragment, x) for fragment in fragments]
        crossing = sides.count("")
        sizable = all(
            sides.count(side) >= MIN_COLUMN_ROWS
            and sum(len(f.text) for f, s in zip(fragments, sides, strict=True) if s == side)
            >= MIN_COLUMN_SHARE * total
            for side in ("left", "right")
        )
        if not sizable or crossing > MAX_CROSSING * len(fragments):
            strips.append((-1, []))
        elif strips and strips[-1][0] == crossing:
            strips[-1][1].append(x)
        else:
            strips.append((crossing, [x]))
    strips = [strip for strip in strips if strip[1]]
    if not strips:
        return None
    _, positions = min(strips, key=lambda strip: (strip[0], -len(strip[1])))
    return positions[len(positions) // 2]


def _is_table(fragments: list[_Fragment], gutter: float) -> bool:
    """Rows such as "2019 - 2021 | Company": nearly every line of one side has a partner."""
    left = [f for f in fragments if _side(f, gutter) == "left"]
    right = [f for f in fragments if _side(f, gutter) == "right"]

    def paired(lines, others) -> float:
        def level(line, other):
            return abs(line.y0 - other.y0) < 0.2 * (line.y1 - line.y0)

        return sum(any(level(line, other) for other in others) for line in lines) / len(lines)

    return max(paired(left, right), paired(right, left)) >= 0.8


def _by_columns(fragments: list[_Fragment], gutter: float) -> list[_Fragment]:
    ordered: list[_Fragment] = []
    waiting: dict[str, list[_Fragment]] = {"left": [], "right": []}
    for fragment in sorted(fragments, key=lambda f: -f.y1):
        if side := _side(fragment, gutter):
            waiting[side].append(fragment)
            continue
        ordered += _by_rows(waiting["left"]) + _by_rows(waiting["right"]) + [fragment]
        waiting = {"left": [], "right": []}
    ordered += _by_rows(waiting["left"]) + _by_rows(waiting["right"])
    return ordered


def _by_rows(fragments: list[_Fragment]) -> list[_Fragment]:
    rows: list[list[_Fragment]] = []
    for fragment in sorted(fragments, key=lambda f: -f.y1):
        if rows and rows[-1][0].same_row(fragment):
            rows[-1].append(fragment)
        else:
            rows.append([fragment])
    ordered = []
    for row in rows:
        row.sort(key=lambda f: f.x0)
        for position, fragment in enumerate(row):
            fragment.new_line = position == 0
        ordered += row
    return ordered
