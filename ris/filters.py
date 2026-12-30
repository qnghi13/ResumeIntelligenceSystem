"""Select candidates by conditions on their extracted fields. A model writes the conditions, code
checks them, so numbers and dates are compared exactly and nobody is overlooked."""

import logging
import operator
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import IntEnum
from typing import Literal, get_args

from pydantic.dataclasses import dataclass as checked_dataclass
from rapidfuzz import fuzz

from ris.normalize import fold
from ris.schema import Education, Experience, Resume

log = logging.getLogger(__name__)

BEST = 5  # people kept by "highest" and "lowest"
SIMILAR = 90  # for single words of five letters or more, which a scan may have misread
Field = Literal[
    "skill", "degree", "degree_level", "institution", "degree_year", "gpa", "certification",
    "certification_year", "title", "company", "job_current", "job_start_year", "employed",
    "company_count", "experience_years",
]  # fmt: skip
Op = Literal[
    "contains", "not_contains", "=", "<", "<=", ">", ">=", "highest", "lowest", "missing", "present"
]
_COMPARE: dict[str, Callable] = {
    "=": operator.eq, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge
}  # fmt: skip
_TEXTS = {"skill", "degree", "degree_level", "institution", "certification", "title", "company"}
_YEARS = {"degree_year", "certification_year", "job_start_year"}
_FLAGS = {"job_current", "employed"}
_NUMBERS = {"company_count", "experience_years", "gpa"}
# Conditions on these must hold for one and the same degree, certificate or job
_ENTRY_FIELDS = {
    "education": {"degree", "degree_level", "institution", "degree_year"},
    "certifications": {"certification", "certification_year"},
    "experience": {"title", "company", "job_current", "job_start_year"},
    "skills": {"skill"},
}
_LEVELS = {  # the first one that fits counts
    "doctor": ("phd", "ph.d", "doctor", "tien si"),
    "master": ("master", "msc", "m.sc", "mba", "thac si"),
    "bachelor": ("bachelor", "bsc", "b.sc", "cu nhan", "ky su"),
    "associate": ("associate", "cao dang"),
}


@checked_dataclass(frozen=True)
class Condition:
    field: Field
    op: Op
    values: list[str]


CONDITION_SCHEMA = {
    "type": "object",
    "properties": {
        "field": {"type": "string", "enum": list(get_args(Field))},
        "op": {"type": "string", "enum": list(get_args(Op))},
        "values": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["field", "op", "values"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Selection:
    meet: list[str] = field(default_factory=list)
    mention: list[str] = field(default_factory=list)  # the word is printed, but not in that field
    unknown: list[str] = field(default_factory=list)  # the field is empty


class _Fit(IntEnum):
    NO = 0
    UNKNOWN = 1
    MENTION = 2
    MEET = 3


def select(resumes: Mapping[str, Resume], conditions: list[Condition], today: str) -> Selection:
    """The people who meet all conditions, and those of whom that cannot be ruled out."""
    ranking = [c for c in conditions if c.op in {"highest", "lowest"}]
    checks = [c for c in conditions if c not in ranking]
    fits = {i: _fit(resume, checks, today) for i, resume in resumes.items()}
    groups = {fit: [i for i in resumes if fits[i] == fit] for fit in _Fit}
    for condition in ranking:
        for fit in (_Fit.MEET, _Fit.MENTION):
            values = {i: _number(resumes[i], condition.field, today) for i in groups[fit]}
            known = [i for i, value in values.items() if value is not None]
            known.sort(key=values.__getitem__, reverse=condition.op == "highest")
            groups[_Fit.UNKNOWN] += [i for i, value in values.items() if value is None]
            groups[fit] = known[:BEST]
    return Selection(groups[_Fit.MEET], groups[_Fit.MENTION], groups[_Fit.UNKNOWN])


def usable(conditions: Iterable[Condition]) -> list[Condition]:
    """Without the conditions that make no sense. `select` needs this."""
    kept = []
    for condition in conditions:
        if condition.op == "=" and condition.field in _TEXTS:
            condition = replace(condition, op="contains")
        if _makes_sense(condition):
            kept.append(condition)
        else:
            log.warning("condition ignored: %s", describe([condition]))
    return kept


def describe(conditions: Iterable[Condition]) -> str:
    return "; ".join(f"{c.field} {c.op} {' or '.join(c.values)}".strip() for c in conditions)


def facts(resume: Resume, today: str) -> dict:
    """What follows from the fields by counting, which models do badly."""
    return {
        "companies": _number(resume, "company_count", today),
        "years_of_work": _number(resume, "experience_years", today),
        "has_current_job": any(job.is_current for job in resume.experience),
    }


def _makes_sense(condition: Condition) -> bool:
    name, op, values = condition.field, condition.op, condition.values
    if op in {"missing", "present"}:
        return True
    if op in {"highest", "lowest"}:
        return name in _NUMBERS
    if not values:
        return False
    if op in {"contains", "not_contains"}:
        return name in _TEXTS and all(value.strip() for value in values)
    if name in _FLAGS:
        return op == "=" and values[0].lower() in {"true", "false"}
    return name in _YEARS | _NUMBERS and all(_limit(name, value) is not None for value in values)


def _fit(resume: Resume, conditions: list[Condition], today: str) -> _Fit:
    fits = [_Fit.MEET]
    of_entries = []
    for condition in conditions:
        if condition.op in {"missing", "present"}:
            there = _is_present(resume, condition.field, today)
            fits.append(_Fit.MEET if there == (condition.op == "present") else _Fit.NO)
        elif condition.op == "not_contains":
            positive = replace(condition, op="contains")
            hit = _fit(resume, [positive], today) >= _Fit.MENTION
            fits.append(_Fit.NO if hit else _Fit.MEET)
        elif condition.field == "employed":
            employed = any(job.is_current for job in resume.experience)
            wanted = condition.values[0].lower() == "true"
            fits.append(_Fit.MEET if employed == wanted else _Fit.NO)
        elif condition.field in _NUMBERS:
            value = _number(resume, condition.field, today)
            fits.append(_compared(value, condition))
        else:
            of_entries.append(condition)
    for section, names in _ENTRY_FIELDS.items():
        own = [condition for condition in of_entries if condition.field in names]
        if section == "skills":  # each one may be met by another skill
            fits += [_fit_entries(resume, section, [condition]) for condition in own]
        elif own:
            fits.append(_fit_entries(resume, section, own))
    return min(fits)


def _fit_entries(resume: Resume, section: str, conditions: list[Condition]) -> _Fit:
    entries = _skills(resume) if section == "skills" else getattr(resume, section)
    if not entries:
        best = _Fit.UNKNOWN
    else:
        best = max(min(_fit_entry(entry, c) for c in conditions) for entry in entries)
    if best < _Fit.MEET:
        text = fold(" ".join(page.text for page in resume.source.pages))
        words = [c for c in conditions if c.op == "contains" and c.field != "degree_level"]
        if words and all(_contains(text, c.values) for c in words):
            return _Fit.MENTION
    return best


def _fit_entry(entry, condition: Condition) -> _Fit:
    name = condition.field
    if name in _YEARS:
        date = {
            "degree_year": "end_date", "certification_year": "date", "job_start_year": "start_date"
        }[name]  # fmt: skip
        value = getattr(entry, date)
        return _compared(int(value[:4]) if value else None, condition)
    if name == "job_current":
        wanted = condition.values[0].lower() == "true"
        return _Fit.MEET if entry.is_current == wanted else _Fit.NO
    if name == "degree_level":
        return _Fit.MEET if _level(entry) in map(fold, condition.values) else _Fit.NO
    text = {
        "skill": lambda: entry,
        "degree": lambda: f"{entry.degree or ''} {entry.field or ''}",
        "institution": lambda: entry.institution,
        "certification": lambda: f"{entry.name or ''} {entry.issuer or ''}",
        "title": lambda: entry.title,
        "company": lambda: entry.company,
    }[name]()
    return _Fit.MEET if _contains(fold(text or ""), condition.values) else _Fit.NO


def _compared(value: float | None, condition: Condition) -> _Fit:
    if value is None:
        return _Fit.UNKNOWN
    limits = [_limit(condition.field, wanted) for wanted in condition.values]
    hit = any(_COMPARE[condition.op](value, limit) for limit in limits)
    return _Fit.MEET if hit else _Fit.NO


def _contains(text: str, values: list[str]) -> bool:
    """Whether one of the values is printed in the folded text, as whole words."""
    words = None
    for value in values:
        wanted = " ".join(fold(value).split())
        if re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", text):
            return True
        if len(wanted) >= 5 and wanted.isalpha():
            words = words or set(re.findall(r"\w+", text))
            if any(len(w) >= 5 and fuzz.ratio(w, wanted) >= SIMILAR for w in words):
                return True
    return False


def _skills(resume: Resume) -> list[str]:
    return [*resume.skills, *(tool for project in resume.projects for tool in project.technologies)]


def _level(entry: Education) -> str:
    text = fold(f"{entry.degree or ''} {entry.field or ''}")
    return next((level for level, words in _LEVELS.items() if _contains(text, words)), "other")


def _is_present(resume: Resume, name: str, today: str) -> bool:
    if name == "gpa":
        return any(entry.gpa for entry in resume.education)
    if name in {"company_count", "experience_years", "employed"}:
        return bool(resume.experience)
    section = next(section for section, names in _ENTRY_FIELDS.items() if name in names)
    return bool(getattr(resume, section))


def _number(resume: Resume, name: str, today: str) -> float | None:
    if name == "company_count":
        return len({fold(job.company) for job in resume.experience if job.company})
    if name == "experience_years":
        return _years_of_work(resume.experience, today)
    ratios = [ratio for entry in resume.education if (ratio := _gpa_ratio(entry.gpa)) is not None]
    return max(ratios, default=None)


def _limit(name: str, text: str) -> float | None:
    """The number of a condition. A GPA without a scale is out of 4, or out of 10 when larger."""
    if name == "gpa" and "/" in text:
        return _gpa_ratio(text)
    try:
        number = float(text)
    except ValueError:
        return None
    return number if name != "gpa" else number / (4 if number <= 4 else 10)


def _gpa_ratio(text: str | None) -> float | None:
    match = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*", text or "")
    if not match:
        return None
    value, scale = (float(number.replace(",", ".")) for number in match.groups())
    return value / scale if scale else None


def _years_of_work(jobs: list[Experience], today: str) -> float | None:
    """Time covered by jobs, where months with two jobs count once."""
    months: set[int] = set()
    now = datetime.strptime(today, "%B %Y")
    for job in jobs:
        start = _month(job.start_date)
        end = now.year * 12 + now.month - 1 if job.is_current else _month(job.end_date)
        if start is not None and end is not None:
            months.update(range(start, end))
    return round(len(months) / 12, 1) if months else None


def _month(date: str | None) -> int | None:
    """Months since year 0. A date without a month counts from January."""
    if not date:
        return None
    year, _, month = date.partition("-")
    return int(year) * 12 + int(month or 1) - 1
