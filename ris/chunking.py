"""Cut resume pages into the pieces that are searched and shown to the model."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ris.config import PipelineConfig
from ris.schema import Resume

SIZE = 200
OVERLAP = 40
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
    if cfg.chunking != "tokens":
        raise NotImplementedError(f"chunking={cfg.chunking!r}")
    resume_id = resume.source.resume_id
    return [
        Chunk(f"{resume_id}:{page.page}:{number}", resume_id, page.page, resume.name or "", text)
        for page in resume.source.pages
        for number, text in enumerate(_windows(page.text))
    ]


def _windows(text: str) -> Iterator[str]:
    tokens = list(_TOKEN.finditer(text))
    for start in range(0, len(tokens), SIZE - OVERLAP):
        window = tokens[start : start + SIZE]
        yield text[window[0].start() : window[-1].end()]
        if start + SIZE >= len(tokens):
            return
