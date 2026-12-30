"""Find resume files and turn every page into text."""

import hashlib
import io
import logging
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pypdfium2
import pypdfium2.raw as pdfium
import pytesseract
from PIL import Image, ImageOps

from ris import prompts
from ris.config import PipelineConfig
from ris.layout import page_text
from ris.llm import ImageInput, LLMClient, LLMUnavailable
from ris.normalize import nfc
from ris.schema import PageText

log = logging.getLogger(__name__)

KINDS = {".pdf": "pdf", ".jpg": "image", ".jpeg": "image", ".png": "image"}
MIN_TEXT_CHARS = 50
MIN_PRINTABLE = 0.9
SCAN_COVERAGE = 0.8
RENDER_DPI = 200
MAX_SIDE_PX = 2400  # phone scans can declare pages several times larger than A4
TESSERACT_TIMEOUT_S = 120

_pdfium_lock = threading.Lock()  # PDFium is not thread-safe


@dataclass(frozen=True)
class SourceFile:
    resume_id: str
    path: Path
    sha256: str
    kind: Literal["pdf", "image"]


def discover(input_dir: Path) -> list[SourceFile]:
    """All resumes below a folder. The id is the file name, made longer only when it is taken."""
    paths = sorted(
        path
        for path in input_dir.rglob("*")
        if path.suffix.lower() in KINDS and not path.name.startswith(".") and path.is_file()
    )

    def stem(path: Path) -> str:
        return nfc(path.stem)

    def with_suffix(path: Path) -> str:
        return f"{stem(path)}_{path.suffix[1:].lower()}"

    def with_folder(path: Path) -> str:
        return "_".join(nfc(part) for part in path.relative_to(input_dir).with_suffix("").parts)

    def full(path: Path) -> str:
        return f"{with_folder(path)}_{path.suffix[1:].lower()}"

    ids: dict[Path, str] = {}
    remaining = paths
    for name in (stem, with_suffix, with_folder, full):
        # Ids become file names, and some file systems ignore case
        used = Counter(name(path).casefold() for path in remaining)
        taken = {resume_id.casefold() for resume_id in ids.values()}
        for path in remaining:
            if used[name(path).casefold()] == 1 and name(path).casefold() not in taken:
                ids[path] = name(path)
        remaining = [path for path in remaining if path not in ids]
    for number, path in enumerate(remaining, 1):
        ids[path] = f"{full(path)}_{number}"
    return [
        SourceFile(
            resume_id=ids[path],
            path=path,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            kind=KINDS[path.suffix.lower()],
        )
        for path in paths
    ]


def read_pages(src: SourceFile, llm: LLMClient, cfg: PipelineConfig) -> list[PageText]:
    """Raises when the file cannot be opened. A page the model cannot read goes to Tesseract."""
    contents = [_open_image(src.path)] if src.kind == "image" else _open_pdf(src.path)
    pages = []
    for number, content in enumerate(contents, 1):
        if isinstance(content, str):
            pages.append(PageText(page=number, text=content, method="native"))
        else:
            pages.append(_read_image(src, number, content, llm, cfg))
    return pages


def _open_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info:
            layer = image.convert("RGBA")
            image = Image.new("RGBA", layer.size, "white")
            image.alpha_composite(layer)
        image = image.convert("RGB")
        image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
        return image


def _open_pdf(path: Path) -> list[str | Image.Image]:
    """The text of each page, or its picture when the text cannot be used."""
    contents: list[str | Image.Image] = []
    with _pdfium_lock, pypdfium2.PdfDocument(path) as document:
        for page in document:
            raw = page_text(page)
            if _is_usable(raw) and _image_coverage(page) < SCAN_COVERAGE:
                contents.append(_clean(raw))
            else:
                scale = min(RENDER_DPI / 72, MAX_SIDE_PX / max(page.get_size()))
                image = page.render(scale=scale).to_pil().convert("RGB")
                image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
                contents.append(image)
    return contents


def _is_usable(text: str) -> bool:
    characters = "".join(text.split())
    if len(characters) < MIN_TEXT_CHARS:
        return False
    return sum(_is_printable(char) for char in characters) >= MIN_PRINTABLE * len(characters)


def _is_printable(char: str) -> bool:
    return char != "\ufffd" and unicodedata.category(char) not in {"Cc", "Cn", "Co", "Cs"}


def _image_coverage(page: pypdfium2.PdfPage) -> float:
    """Share of the page under images. Scanners may cut one page into several strips."""
    width, height = page.get_size()
    area = 0.0
    for image in page.get_objects(filter=[pdfium.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = image.get_bounds()
        area += max(0, min(right, width) - max(left, 0)) * max(0, min(top, height) - max(bottom, 0))
    return area / (width * height)


def _read_image(
    src: SourceFile, number: int, image: Image.Image, llm: LLMClient, cfg: PipelineConfig
) -> PageText:
    if cfg.vision == "llm":
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=90)
        page = ImageInput(buffer.getvalue(), cache_id=f"{src.sha256}:{number}")
        try:
            answer = llm.complete(
                "vision", prompts.TRANSCRIBE_SYSTEM, prompts.TRANSCRIBE_USER, [page]
            )
            if text := _clean(_without_fence(answer.text)):
                return PageText(page=number, text=text, method="vision")
            log.warning("%s page %d: the model returned no text", src.resume_id, number)
        except LLMUnavailable as error:
            log.warning("%s page %d: %s; using Tesseract", src.resume_id, number, error)
    text = pytesseract.image_to_string(image, lang="eng+vie", timeout=TESSERACT_TIMEOUT_S)
    return PageText(page=number, text=_clean(text), method="tesseract")


def _without_fence(text: str) -> str:
    match = re.fullmatch(r"\s*```\w*\n(.*?)\n?```\s*", text, re.DOTALL)
    return match[1] if match else text


def _clean(text: str) -> str:
    text = "".join(char for char in nfc(text) if char == "\n" or _is_printable(char))
    lines = (" ".join(line.split()) for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
