"""Assemble data/resumes/ and draft labels from data/originals/.

Reviewed labels are never overwritten: only resumes without a label get a draft. Slots marked
`manual` are included once their file exists in data/resumes/<split>/.

Usage: uv run python -m tools.build_dataset
"""

import json
import shutil
from dataclasses import asdict
from pathlib import Path

import pypdfium2
from PIL import Image

from tools.dataset import SLOTS, Slot
from tools.degrade import photo_page, scan_page
from tools.personas import label_from_persona, load_personas

ORIGINALS = Path("data/originals")
RESUMES = Path("data/resumes")
LABELS = Path("labels/ie_gold.json")
SPLITS = Path("labels/splits.json")
DPI = 170


def merge_labels(reviewed: dict, drafts: dict) -> dict:
    return dict(sorted({**drafts, **reviewed}.items()))


def _pages(resume_id: str) -> list[Image.Image]:
    images = sorted(ORIGINALS.glob(f"{resume_id}_p*.jpg"))
    if images:
        return [Image.open(path).convert("RGB") for path in images]
    with pypdfium2.PdfDocument(ORIGINALS / f"{resume_id}.pdf") as document:
        return [page.render(scale=DPI / 72).to_pil().convert("RGB") for page in document]


def _find(resume_id: str, split: str) -> Path | None:
    return next((RESUMES / split).glob(f"{resume_id}.*"), None)


def make_file(resume_id: str, slot: Slot) -> None:
    target = RESUMES / slot.split / resume_id
    seed = int(resume_id.split("_")[1])
    if slot.output == "copy" and slot.type == "text_pdf":
        shutil.copy(ORIGINALS / f"{resume_id}.pdf", target.with_suffix(".pdf"))
        return
    pages = _pages(resume_id)
    if slot.output == "scan":
        scans = [scan_page(page, seed * 100 + number) for number, page in enumerate(pages)]
        scans[0].save(
            target.with_suffix(".pdf"), save_all=True, append_images=scans[1:], resolution=DPI
        )
        return
    if len(pages) != 1:
        raise ValueError(f"{resume_id}: an image resume must have one page, got {len(pages)}")
    if slot.output == "copy":
        shutil.copy(ORIGINALS / f"{resume_id}_p1.jpg", target.with_suffix(".jpg"))
    elif slot.output == "photo":
        photo_page(pages[0], seed).save(target.with_suffix(".jpg"), quality=82)
    elif slot.output == "png":
        pages[0].save(target.with_suffix(".png"), optimize=True)


def main() -> None:
    personas = load_personas()
    drafts, included, waiting = {}, {}, []
    for resume_id, slot in SLOTS.items():
        (RESUMES / slot.split).mkdir(parents=True, exist_ok=True)
        if slot.output != "manual" and _find(resume_id, slot.split) is None:
            make_file(resume_id, slot)
        if _find(resume_id, slot.split) is None:
            waiting.append(resume_id)
            continue
        info = asdict(slot)
        info.pop("output")
        included[resume_id] = info
        imported = ORIGINALS / f"{resume_id}.label.json"
        if resume_id in personas:
            drafts[resume_id] = label_from_persona(personas[resume_id])
        elif imported.exists():
            drafts[resume_id] = json.loads(imported.read_text(encoding="utf-8"))

    LABELS.parent.mkdir(exist_ok=True)
    reviewed = json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}
    locked = SPLITS.exists() and json.loads(SPLITS.read_text(encoding="utf-8"))["test_locked"]
    for path, value in (
        (LABELS, merge_labels(reviewed, drafts)),
        (SPLITS, {"test_locked": locked, "resumes": included}),
    ):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"included {len(included)}, waiting for the author: {', '.join(waiting) or 'none'}")


if __name__ == "__main__":
    main()
