"""The planned dataset: what each resume id is, where it comes from and which split it is in."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    split: str  # dev | test
    type: str  # text_pdf | scanned_pdf | image
    layout: str  # single_column | multi_column | designed
    language: str  # en | vi | mixed
    source: str  # generated | public_dataset | public_template | author_made | real
    template: str
    # How the file in data/resumes/ is made from data/originals/:
    # copy | scan | photo | png | manual (printed, photographed or written by the author)
    output: str
    wave: int = 1
    note: str = ""


SLOTS = {
    # dev
    "cv_01": Slot("dev", "text_pdf", "single_column", "en", "public_template", "jakegut", "copy"),
    "cv_02": Slot("dev", "text_pdf", "multi_column", "vi", "generated", "sidebar", "copy"),
    "cv_03": Slot("dev", "text_pdf", "designed", "vi", "author_made", "author_a", "manual"),
    "cv_04": Slot("dev", "scanned_pdf", "single_column", "en", "public_dataset", "classic", "scan"),
    "cv_05": Slot("dev", "scanned_pdf", "multi_column", "vi", "generated", "split", "scan"),
    "cv_06": Slot("dev", "scanned_pdf", "designed", "en", "public_template", "twenty", "manual"),
    "cv_07": Slot("dev", "image", "single_column", "en", "public_dataset", "classic", "copy"),
    "cv_08": Slot("dev", "image", "multi_column", "vi", "real", "real_a", "manual"),
    "cv_09": Slot("dev", "image", "designed", "vi", "generated", "cards", "photo"),
    "cv_10": Slot(
        "dev", "text_pdf", "single_column", "en", "generated", "report", "copy", note="long"
    ),
    "cv_11": Slot(
        "dev",
        "image",
        "single_column",
        "vi",
        "public_template",
        "billryan",
        "manual",
        note="tilted, uneven light",
    ),
    "cv_12": Slot("dev", "text_pdf", "multi_column", "en", "generated", "sidebar", "copy"),
    # test
    "cv_13": Slot("test", "text_pdf", "single_column", "vi", "generated", "plain", "copy"),
    "cv_14": Slot("test", "text_pdf", "multi_column", "en", "public_template", "deedy", "copy"),
    "cv_15": Slot("test", "text_pdf", "designed", "en", "public_template", "latexcv", "copy"),
    "cv_16": Slot("test", "scanned_pdf", "single_column", "vi", "real", "real_b", "manual"),
    "cv_17": Slot(
        "test", "scanned_pdf", "multi_column", "en", "public_dataset", "rpv_sidebar", "scan"
    ),
    "cv_18": Slot("test", "scanned_pdf", "designed", "vi", "generated", "band", "scan"),
    "cv_19": Slot("test", "image", "single_column", "vi", "generated", "form", "png"),
    "cv_20": Slot("test", "image", "multi_column", "en", "public_dataset", "two_column", "copy"),
    "cv_21": Slot("test", "image", "designed", "vi", "author_made", "author_b", "manual"),
    "cv_22": Slot(
        "test",
        "text_pdf",
        "single_column",
        "vi",
        "generated",
        "plain",
        "copy",
        note="missing information",
    ),
    "cv_23": Slot(
        "test",
        "text_pdf",
        "single_column",
        "mixed",
        "public_template",
        "awesome",
        "copy",
        note="mixed languages",
    ),
    "cv_24": Slot("test", "image", "multi_column", "en", "public_dataset", "rpv_sidebar", "copy"),
}
