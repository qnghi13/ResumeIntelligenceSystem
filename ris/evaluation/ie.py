"""Extraction metrics: precision, recall and F1 for each resume field.

Every labeled value is one unit. A wrong value is one false positive and one false negative; a value
empty in both label and prediction is not counted. `is_current` counts as a value only when true.
`micro` pools the values of all resumes, so long resumes weigh more; `mean_resume_f1` averages the
scores of single resumes, so each weighs the same.
List entries are first paired with labeled entries, then compared field by field; an entry without a
partner is wrong in every value it holds.
"""

from collections import Counter, defaultdict
from collections.abc import Callable

import numpy as np
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

from ris.normalize import fold, nfc, normalize_date, normalize_email, normalize_phone
from ris.schema import Certification, Education, Experience, Project, ResumeFields

ENTRY_THRESHOLD = 80
TEXT_THRESHOLD = 90
DESCRIPTION_THRESHOLD = 80

# Entry model, and the fields that say which entry it is
ENTRIES = {
    "education": (Education, ("institution", "degree")),
    "experience": (Experience, ("company", "title")),
    "projects": (Project, ("name",)),
    "certifications": (Certification, ("name",)),
}


def score_ie(gold: dict[str, dict], pred: dict[str, dict]) -> dict:
    """Score the resumes in `gold`. A resume missing from `pred` counts as an empty prediction."""
    counts: dict[str, Counter] = defaultdict(Counter)
    resumes = {}
    for resume_id, label in gold.items():
        own: dict[str, Counter] = defaultdict(Counter)
        _score_resume(label, pred.get(resume_id) or {}, own)
        resumes[resume_id] = _rates(sum(own.values(), Counter()))
        for path, count in own.items():
            counts[path] += count

    fields = {}
    for field in ResumeFields.model_fields:
        paths = [path for path in counts if path.split(".")[0] == field]
        fields[field] = sum((counts[path] for path in paths), Counter())
    scores = [rates["f1"] for rates in resumes.values() if rates["f1"] is not None]
    return {
        "micro": _rates(sum(fields.values(), Counter())),
        "mean_resume_f1": sum(scores) / len(scores) if scores else None,
        "resumes": resumes,
        "fields": {field: _rates(count) for field, count in fields.items()},
        "subfields": {path: _rates(count) for path, count in counts.items() if "." in path},
    }


def _rates(count: Counter) -> dict:
    tp, fp, fn = count["tp"], count["fp"], count["fn"]
    scored = tp + fp + fn > 0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": (tp / (tp + fp) if tp + fp else 0.0) if scored else None,
        "recall": (tp / (tp + fn) if tp + fn else 0.0) if scored else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if scored else None,
    }


def _score_resume(label: dict, pred: dict, counts: dict[str, Counter]) -> None:
    for field in ("name", "email", "phone"):
        counts[field] += _compare(field, label.get(field), pred.get(field))
    counts["skills"] += _compare("skills", label.get("skills"), pred.get("skills"))

    for field, (model, keys) in ENTRIES.items():
        gold_entries, pred_entries = label.get(field) or [], pred.get(field) or []
        paths = {name: f"{field}.{name}" for name in model.model_fields}
        pairs = _pair_entries(gold_entries, pred_entries, paths, keys)
        paired_gold = {row for row, _ in pairs}
        paired_pred = {column for _, column in pairs}
        compared = [(gold_entries[row], pred_entries[column]) for row, column in pairs]
        compared += [(entry, {}) for i, entry in enumerate(gold_entries) if i not in paired_gold]
        compared += [({}, entry) for i, entry in enumerate(pred_entries) if i not in paired_pred]
        for gold_entry, pred_entry in compared:
            for name, path in paths.items():
                counts[path] += _compare(path, gold_entry.get(name), pred_entry.get(name))


def _compare(path: str, gold, pred) -> Counter:
    """`path` is a field of the resume (`name`) or of an entry (`projects.name`)."""
    if path.split(".")[-1] in {"skills", "technologies"}:
        gold, pred = gold or [], pred or []
        matched = len(_pair(gold, pred, _skill_similarity, TEXT_THRESHOLD))
        return Counter(tp=matched, fp=len(pred) - matched, fn=len(gold) - matched)
    if gold and pred and _same_value(path, gold, pred):
        return Counter(tp=1)
    return Counter(fp=int(bool(pred)), fn=int(bool(gold)))


def _same_value(path: str, gold, pred) -> bool:
    field = path.split(".")[-1]
    if field == "is_current":
        return gold == pred
    # A value that cannot be normalized is compared as written
    if field == "email":
        return (normalize_email(gold) or gold) == (normalize_email(pred) or pred)
    if field == "phone":
        return (normalize_phone(gold) or gold) == (normalize_phone(pred) or pred)
    if field in {"date", "start_date", "end_date"}:
        return (normalize_date(gold) or gold) == (normalize_date(pred) or pred)
    gold, pred = _plain(gold), _plain(pred)
    if path == "name":  # the person, not a project or certification
        return gold == pred
    if field == "gpa":
        return gold.replace(" ", "") == pred.replace(" ", "")
    if field == "description":
        return fuzz.token_sort_ratio(gold, pred) >= DESCRIPTION_THRESHOLD
    return fuzz.ratio(gold, pred) >= TEXT_THRESHOLD


def _plain(text: str) -> str:
    return " ".join(nfc(text).casefold().split())


def _skill_similarity(gold: str, pred: str) -> float:
    return fuzz.ratio(" ".join(fold(gold).split()), " ".join(fold(pred).split()))


def _pair_entries(
    gold: list[dict], pred: list[dict], paths: dict[str, str], keys: tuple[str, ...]
) -> list[tuple[int, int]]:
    def key_similarity(gold_entry: dict, pred_entry: dict) -> float:
        # Only parts present on both sides, so a missing degree costs the degree, not the entry
        shared = [key for key in keys if gold_entry.get(key) and pred_entry.get(key)]
        texts = [" ".join(fold(entry[key]) for key in shared) for entry in (gold_entry, pred_entry)]
        return fuzz.token_sort_ratio(*texts) if shared else 0

    def agreement(gold_entry: dict, pred_entry: dict) -> float:
        # Tells apart entries with the same key, such as one job held twice
        results = [
            _compare(path, gold_entry.get(name), pred_entry.get(name))
            for name, path in paths.items()
        ]
        return sum(result["tp"] > 0 for result in results) / len(paths)

    return _pair(gold, pred, key_similarity, ENTRY_THRESHOLD, agreement)


def _pair(
    gold: list,
    pred: list,
    similarity: Callable[..., float],
    threshold: float,
    tie_break: Callable[..., float] | None = None,
) -> list[tuple[int, int]]:
    """One-to-one pairs with the highest total similarity, none below the threshold."""
    if not gold or not pred:
        return []
    weights = np.zeros((len(gold), len(pred)))
    for row, gold_item in enumerate(gold):
        for column, pred_item in enumerate(pred):
            value = similarity(gold_item, pred_item)
            if value >= threshold:
                weights[row, column] = value + (tie_break(gold_item, pred_item) if tie_break else 0)
    rows, columns = linear_sum_assignment(weights, maximize=True)
    return [(int(r), int(c)) for r, c in zip(rows, columns, strict=True) if weights[r, c] > 0]
