"""The search index: candidates, their text chunks and one vector per chunk, in a single file."""

import io
import json
import logging
import os
import zipfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from pydantic import ValidationError

from ris.chunking import Chunk, chunk_resume
from ris.config import PipelineConfig
from ris.embed import Embedder
from ris.extract import extract_resume
from ris.ingest import discover
from ris.llm import LLMClient
from ris.schema import Resume

log = logging.getLogger(__name__)

FILE_NAME = "index.npz"
ADVICE = "run `python run.py index --input <dir>` first"


class IndexMissing(RuntimeError):
    """There is no index that can be used."""


class NothingToIndex(RuntimeError):
    """The input has no readable resume. The previous index is kept."""


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class Index:
    def __init__(
        self,
        resumes: dict[str, Resume],
        chunks: list[Chunk],
        vectors: np.ndarray,
        embedder: Embedder,
    ):
        self.resumes = resumes
        self.chunks = chunks
        self._vectors = vectors
        self._embedder = embedder

    def search(self, queries: list[str], k: int, resume_ids: set[str] | None = None) -> list[Hit]:
        """The k best chunks. With several queries, a chunk keeps its best score."""
        rows = [
            row
            for row, chunk in enumerate(self.chunks)
            if resume_ids is None or chunk.resume_id in resume_ids
        ]
        if not queries or not rows:
            return []
        scores = self._vectors[rows] @ self._embedder.encode(queries, "query").T
        best = scores.max(axis=1)
        order = np.argsort(-best, kind="stable")[:k]
        return [Hit(self.chunks[rows[position]], float(best[position])) for position in order]


def build_index(
    input_dir: Path,
    index_dir: Path,
    llm: LLMClient,
    cfg: PipelineConfig,
    embedder: Embedder,
    workers: int = 4,
) -> int:
    """Index extracted JSON files, original resumes, or both. Replaces the previous index only
    after everything has worked. Returns the number of candidates."""
    resumes = {
        resume.source.resume_id: resume
        for resume in _collect(input_dir, llm, cfg, workers)
        if _is_readable(resume)
    }
    if not resumes:
        raise NothingToIndex(f"nothing to index in {input_dir}")
    chunks = [chunk for resume in resumes.values() for chunk in chunk_resume(resume, cfg)]
    vectors = embedder.encode([chunk.embedded_text for chunk in chunks], "passage")
    content = {
        "embedding": embedder.name,
        "resumes": [resume.model_dump(mode="json") for resume in resumes.values()],
        "chunks": [asdict(chunk) for chunk in chunks],
    }
    _save(index_dir, content, vectors)
    return len(resumes)


def require_index(index_dir: Path) -> Path:
    """Checked before the embedding model is loaded, which may be a long download."""
    path = index_dir / FILE_NAME
    if not path.exists():
        raise IndexMissing(f"no index in {index_dir}; {ADVICE}")
    return path


def load_index(index_dir: Path, embedder: Embedder) -> Index:
    path = require_index(index_dir)
    try:
        with np.load(path, allow_pickle=False) as stored:
            vectors = stored["vectors"]
            content = json.loads(stored["content"].tobytes())
        resumes = [Resume.model_validate(item) for item in content["resumes"]]
        chunks = [Chunk(**item) for item in content["chunks"]]
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        raise IndexMissing(f"the index in {index_dir} cannot be read; {ADVICE}") from error
    if content["embedding"] != embedder.name:
        raise IndexMissing(
            f"the index was built with {content['embedding']}, not {embedder.name}; {ADVICE}"
        )
    return Index({resume.source.resume_id: resume for resume in resumes}, chunks, vectors, embedder)


def _collect(
    input_dir: Path, llm: LLMClient, cfg: PipelineConfig, workers: int
) -> Iterable[Resume]:
    """Extracted records, plus the originals that have no up-to-date record."""
    records = list(_read_records(input_dir))
    known = {record.source.sha256 for record in records}
    originals = [source for source in discover(input_dir) if source.sha256 not in known]
    changed = {source.resume_id for source in originals}
    for record in records:
        if record.source.resume_id in changed:
            log.warning("%s: the JSON does not match the original", record.source.resume_id)
        else:
            yield record
    with ThreadPoolExecutor(workers) as pool:
        yield from pool.map(lambda source: extract_resume(source, llm, cfg), originals)


def _read_records(input_dir: Path) -> Iterable[Resume]:
    for path in sorted(input_dir.rglob("*.json")):
        try:
            yield Resume.model_validate_json(path.read_bytes())
        except ValidationError:
            log.warning("%s: not an extracted resume, skipped", path.name)


def _is_readable(resume: Resume) -> bool:
    readable = any(page.text.strip() for page in resume.source.pages)
    if not readable:
        reason = "; ".join(resume.meta.errors) or "no page text"
        log.warning("%s: left out of the index (%s)", resume.source.resume_id, reason)
    return readable


def _save(index_dir: Path, content: dict, vectors: np.ndarray) -> None:
    buffer = io.BytesIO()
    text = json.dumps(content, ensure_ascii=False).encode()
    np.savez(buffer, vectors=vectors, content=np.frombuffer(text, dtype=np.uint8))
    index_dir.mkdir(parents=True, exist_ok=True)
    temporary = index_dir / f"{FILE_NAME}.{os.getpid()}.tmp"
    try:
        temporary.write_bytes(buffer.getvalue())
        temporary.replace(index_dir / FILE_NAME)
    finally:
        temporary.unlink(missing_ok=True)
