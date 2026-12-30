"""Bring names, dates, phones and emails to one form, for storage, search and scoring."""

import re
import unicodedata

_PRESENT = {
    "present", "now", "current", "currently", "today", "to date", "ongoing",
    "nay", "den nay", "hien tai", "hien nay",
}  # fmt: skip
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_YEAR_AFTER = r"((?:19|20)\d\d)(?!\d)"
_YEAR = r"(?<!\d)" + _YEAR_AFTER
_YEAR_MONTH = re.compile(_YEAR + r"\s*[-/.]\s*(\d{1,2})(?!\d)")
_DAY_MONTH_YEAR = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.]" + _YEAR_AFTER)
_MONTH_YEAR = re.compile(r"(?<!\d)(\d{1,2})\s*[-/.]\s*" + _YEAR_AFTER)
_VIETNAMESE_MONTH = re.compile(r"\b(?:thang|thg|t)\.?\s*(\d{1,2})(?!\d)")
_ENGLISH_MONTH = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
)
_EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def fold(text: str) -> str:
    """Lower case without accents, so "Nguyen Van An" finds "Nguyễn Văn Ấn"."""
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(char for char in decomposed if not unicodedata.combining(char))
    return letters.casefold().replace("đ", "d")


def is_present_word(text: str | None) -> bool:
    return " ".join(fold(text or "").split()).strip(" .") in _PRESENT


def normalize_date(text: str | None) -> str | None:
    """`YYYY-MM`, or `YYYY` when no valid month is given. A range or an open end is not a date."""
    text = fold(text or "")
    years = re.findall(_YEAR, text)
    if len(years) != 1:
        return None
    month = _month(text)
    return f"{years[0]}-{month:02d}" if month and 1 <= month <= 12 else years[0]


def _month(text: str) -> int | None:
    if match := _YEAR_MONTH.search(text):
        return int(match[2])
    if match := _DAY_MONTH_YEAR.search(text):
        first, second = int(match[1]), int(match[2])
        return first if second > 12 else second
    if match := _MONTH_YEAR.search(text) or _VIETNAMESE_MONTH.search(text):
        return int(match[1])
    if match := _ENGLISH_MONTH.search(text):
        return _MONTHS.index(match[1][:3]) + 1
    return None


def normalize_phone(text: str | None) -> str | None:
    """Digits only. Vietnamese numbers use the leading 0 instead of the country code."""
    digits = re.sub(r"\D", "", text or "")
    if digits.startswith("00"):
        digits = digits[2:]
    # Vietnamese numbers have 9 or 10 digits after the 84, with an optional extra 0
    if digits.startswith("84") and len(digits) >= 11:
        digits = "0" + digits[2:].removeprefix("0")
    return digits if len(digits) >= 7 else None


def normalize_email(text: str | None) -> str | None:
    match = _EMAIL.search(unicodedata.normalize("NFKC", text or ""))
    return match[0].casefold() if match else None
