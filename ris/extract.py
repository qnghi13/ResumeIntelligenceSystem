"""Turn resume files into structured records, one JSON file each."""

import json
import logging
import re
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ris import prompts
from ris.config import PipelineConfig
from ris.grounding import find_quote
from ris.ingest import SourceFile, discover, read_pages
from ris.llm import LLMClient, LLMResult
from ris.normalize import (
    fold,
    is_present_word,
    nfc,
    normalize_date,
    normalize_email,
    normalize_phone,
)
from ris.schema import Meta, PageText, Resume, ResumeFields, Source, extraction_schema

log = logging.getLogger(__name__)

_VIETNAMESE = re.compile(r"[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]")
_ENGLISH = {"the", "and", "of", "for", "with", "to", "in", "a", "on", "from", "at", "by", "that"}
MIN_VIETNAMESE = 0.2  # share of words with Vietnamese letters; names alone stay below it
MIN_ENGLISH = 0.08  # share of common English words


@dataclass(frozen=True)
class ExtractSummary:
    ok: int
    failed: int
    cost_usd: float


class _Meter:
    """Passes calls on and adds up what one resume cost."""

    def __init__(self, llm: LLMClient):
        self._llm = llm
        self.cost_usd = 0.0
        self.models: list[str] = []

    def complete(self, *args, **options) -> LLMResult:
        result = self._llm.complete(*args, **options)
        self.cost_usd += result.cost_usd
        if result.model and result.model not in self.models:
            self.models.append(result.model)
        return result


def extract_dir(
    input_dir: Path, output_dir: Path, llm: LLMClient, cfg: PipelineConfig, workers: int = 4
) -> ExtractSummary:
    """Write one record per resume. A resume that fails gets an empty record with the reason."""
    output_dir.mkdir(parents=True, exist_ok=True)
    sources = discover(input_dir)
    ok = 0
    cost = 0.0
    with ThreadPoolExecutor(workers) as pool:
        waiting = {pool.submit(extract_resume, source, llm, cfg): source for source in sources}
        for number, done in enumerate(as_completed(waiting), 1):
            resume = done.result()
            text = json.dumps(resume.model_dump(mode="json"), ensure_ascii=False, indent=2)
            path = output_dir / f"{waiting[done].resume_id}.json"
            path.write_text(text + "\n", encoding="utf-8")
            ok += not resume.meta.errors
            cost += resume.meta.cost_usd
            status = "; ".join(resume.meta.errors) or "ok"
            log.info("[%d/%d] %s: %s", number, len(sources), path.stem, status)
    return ExtractSummary(ok=ok, failed=len(sources) - ok, cost_usd=cost)


def extract_resume(src: SourceFile, llm: LLMClient, cfg: PipelineConfig) -> Resume:
    """Never raises: problems are written to `meta.errors` of an otherwise empty record."""
    started = time.monotonic()
    meter = _Meter(llm)
    source = Source(resume_id=src.resume_id, file=src.path.name, sha256=src.sha256)
    fields, meta = ResumeFields(), Meta()
    try:
        source.pages = read_pages(src, meter, cfg)
        text = "\n".join(page.text for page in source.pages)
        if not text.strip():
            raise ValueError("no text found on any page")
        meta.languages = detect_languages(text)
        fields = _clean(_ask_model(source.pages, meter))
        meta.warnings = list(_ungrounded(fields, source.pages))
    except Exception as error:  # one bad resume must not stop the others
        log.debug("%s failed", src.resume_id, exc_info=True)
        meta.errors = [f"{type(error).__name__}: {error}"]
    meta.models = meter.models
    meta.cost_usd = round(meter.cost_usd, 6)
    meta.latency_s = round(time.monotonic() - started, 2)
    return Resume(**fields.model_dump(), source=source, meta=meta)


def _ask_model(pages: list[PageText], llm: _Meter) -> ResumeFields:
    user = prompts.extract_user(pages)
    schema = extraction_schema()
    first = llm.complete("text", prompts.EXTRACT_SYSTEM, user, schema=schema)
    try:
        return ResumeFields.model_validate(first.data)
    except ValidationError as error:
        repair = prompts.EXTRACT_REPAIR.format(problem=error, previous=first.text)
    second = llm.complete("text", prompts.EXTRACT_SYSTEM, f"{user}\n\n{repair}", schema=schema)
    return ResumeFields.model_validate(second.data)


def _clean(fields: ResumeFields) -> ResumeFields:
    data = _tidy(fields.model_dump())
    data["email"] = normalize_email(data["email"])
    data["phone"] = data["phone"] if normalize_phone(data["phone"]) else None
    data["skills"] = _unique(data["skills"])
    for project in data["projects"]:
        project["technologies"] = _unique(project["technologies"])
    for job in data["experience"]:
        # The two fields say the same thing, so they must agree
        job["is_current"] = is_present_word(job["end_date"]) or (
            job["is_current"] and not normalize_date(job["end_date"])
        )
    for name in ("education", "experience", "projects", "certifications"):
        for entry in data[name]:
            for key in entry.keys() & {"date", "start_date", "end_date"}:
                entry[key] = normalize_date(entry[key])
        data[name] = [entry for entry in data[name] if any(entry.values())]
    return ResumeFields.model_validate(data)


def _tidy(value):
    """Composed Unicode, no outer spaces, and null instead of an empty string."""
    if isinstance(value, dict):
        return {key: _tidy(child) for key, child in value.items()}
    if isinstance(value, list):
        return [tidy for child in value if (tidy := _tidy(child)) is not None]
    return (nfc(value).strip() or None) if isinstance(value, str) else value


def _unique(values: list[str]) -> list[str]:
    return list({fold(value): value for value in reversed(values)}.values())[::-1]


def _ungrounded(fields: ResumeFields, pages: list[PageText]) -> Iterator[str]:
    """Values that do not appear in the text. Descriptions are too long to check this way."""
    text = "\n".join(page.text for page in pages)
    digits = re.sub(r"\D", "", text)

    def visit(value, path: str) -> Iterator[str]:
        key = path.split(".")[-1]
        if isinstance(value, dict):
            for name, child in value.items():
                yield from visit(child, f"{path}.{name}" if path else name)
        elif isinstance(value, list):
            for number, child in enumerate(value):
                yield from visit(child, f"{path}[{number}]")
        elif isinstance(value, str) and key != "description":
            if key == "phone":
                found = re.sub(r"\D", "", value) in digits
            elif key in {"date", "start_date", "end_date"}:
                found = value[:4] in text
            else:
                found = find_quote(value, pages) is not None
            if not found:
                yield f"{path} not found in the text: {value}"

    yield from visit(fields.model_dump(), "")


def detect_languages(text: str) -> list[str]:
    words = re.findall(r"[^\W\d_]+", nfc(text).lower())
    if not words:
        return []
    vietnamese = sum(bool(_VIETNAMESE.search(word)) for word in words) / len(words)
    english = sum(word in _ENGLISH for word in words) / len(words)
    return ["en"] * (english >= MIN_ENGLISH) + ["vi"] * (vietnamese >= MIN_VIETNAMESE)
