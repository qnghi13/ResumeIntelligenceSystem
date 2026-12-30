import io
import unicodedata
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from ris.config import PipelineConfig
from ris.ingest import MAX_SIDE_PX, discover, read_pages
from ris.llm import BudgetExceeded, LLMUnavailable
from tests.fakes import FakeLLM
from tests.pdfs import blank_page, make_pdf

CFG = PipelineConfig()
DEV = Path("data/resumes/dev")


def read(path: Path, llm=None, cfg=CFG):
    [source] = [s for s in discover(path.parent) if s.path == path]
    return read_pages(source, llm or FakeLLM([]), cfg)


def write_pdf(folder: Path, items, **options) -> Path:
    path = folder / "cv.pdf"
    path.write_bytes(make_pdf(items, **options))
    return path


def ids(folder: Path) -> list[str]:
    return [source.resume_id for source in discover(folder)]


# --- discover


def test_same_stem_gets_extension_suffix(tmp_path):
    for name in ("a.pdf", "a.png", "b.pdf"):
        (tmp_path / name).write_bytes(b"x")
    assert ids(tmp_path) == ["a_pdf", "a_png", "b"]


def test_same_file_name_in_two_folders(tmp_path):
    for folder in ("x", "y"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "cv.pdf").write_bytes(folder.encode())
    assert ids(tmp_path) == ["x_cv", "y_cv"]


def test_names_differing_only_in_case_do_not_overwrite_each_other(tmp_path):
    for name in ("An.pdf", "an.png", "an_png.pdf"):
        (tmp_path / name).write_bytes(b"x")
    found = [resume_id.casefold() for resume_id in ids(tmp_path)]
    assert len(set(found)) == 3


def test_uppercase_extension_accepted(tmp_path):
    (tmp_path / "a.PDF").write_bytes(b"x")
    (tmp_path / "b.JPeG").write_bytes(b"x")
    assert [(s.resume_id, s.kind) for s in discover(tmp_path)] == [("a", "pdf"), ("b", "image")]


def test_other_and_hidden_files_are_skipped(tmp_path):
    for name in ("notes.txt", "._a.pdf", ".DS_Store"):
        (tmp_path / name).write_bytes(b"x")
    assert discover(tmp_path) == []


def test_nfd_filename_becomes_nfc(tmp_path):
    (tmp_path / unicodedata.normalize("NFD", "Nguyễn.pdf")).write_bytes(b"x")
    assert ids(tmp_path) == ["Nguyễn"]


# --- text PDFs


LEFT = [f"Left line number {n}" for n in range(12)]
RIGHT = [f"Right line number {n}" for n in range(12)]


def test_text_pdf_needs_no_model(tmp_path):
    [page] = read(write_pdf(tmp_path, [(50, 700, LEFT[0] * 4), (50, 680, LEFT[1])]))
    assert (page.page, page.method) == (1, "native")
    assert page.text == f"{LEFT[0] * 4}\n{LEFT[1]}"


def interleaved(left_x, right_x):
    rows = [(left_x, 700 - 20 * n, LEFT[n]) for n in range(12)]
    rows += [(right_x, 693 - 23 * n, RIGHT[n]) for n in range(12)]
    return sorted(rows, key=lambda row: -row[1])


@pytest.mark.parametrize("left_x,right_x", [(40, 220), (40, 420), (40, 320)])
def test_two_columns_read_in_order(tmp_path, left_x, right_x):
    header = (40, 760, "A name and a summary that run across the whole page " * 2)
    [page] = read(write_pdf(tmp_path, [header, *interleaved(left_x, right_x)]))
    assert page.text.split("\n")[1:] == LEFT + RIGHT
    assert page.text.startswith("A name")


def test_columns_already_stored_in_order_are_kept(tmp_path):
    rows = interleaved(40, 320)
    right_first = sorted(rows, key=lambda row: -row[0])
    [page] = read(write_pdf(tmp_path, right_first))
    assert page.text.split("\n") == RIGHT + LEFT


def test_right_aligned_dates_stay_on_their_line(tmp_path):
    rows = []
    for n in range(12):
        rows += [(40, 700 - 20 * n, f"Company number {n}"), (500, 700 - 20 * n, f"0{n % 9}/2021")]
    [page] = read(write_pdf(tmp_path, rows))
    assert page.text.split("\n")[3] == "Company number 3 03/2021"


def test_dates_in_a_left_column_stay_with_their_entry(tmp_path):
    rows = []
    for n in range(6):
        y = 700 - 60 * n
        rows += [(40, y, f"201{n} - 202{n}"), (200, y, f"Company {n}")]
        rows += [(200, y - 20, f"Did the work {n}"), (200, y - 40, f"Did more work {n}")]
    [page] = read(write_pdf(tmp_path, rows))
    assert page.text.split("\n")[:4] == [
        "2010 - 2020 Company 0",
        "Did the work 0",
        "Did more work 0",
        "2011 - 2021 Company 1",
    ]


def test_scrambled_single_column_is_sorted_from_the_top(tmp_path):
    rows = [(40, 700 - 20 * n, LEFT[n]) for n in range(12)]
    [page] = read(write_pdf(tmp_path, rows[::-1]))
    assert page.text.split("\n") == LEFT


def test_hyphen_at_the_end_of_a_line_is_kept(tmp_path):
    rows = [
        (40, 700, "Five years building the front-"),
        (40, 688, "end of a shop used by many people"),
    ]
    [page] = read(write_pdf(tmp_path, rows))
    assert page.text == "Five years building the front-\nend of a shop used by many people"


def test_separate_tone_marks_do_not_split_words():
    [page] = read(DEV / "cv_02.pdf")
    for text in ("Quận Cầu Giấy, Hà Nội", "Lập trình viên Backend", "Chạy bộ, Cờ vua",
                 "đồng bộ dữ liệu", "06/2022 - Hiện tại", "MỤC TIÊU NGHỀ NGHIỆP"):  # fmt: skip
        assert text in page.text


def test_dev_sidebar_is_not_mixed_with_the_main_column():
    [page] = read(DEV / "cv_12.pdf")
    assert "Badminton, Photography\nNguyen Van An\nMachine Learning Engineer" in page.text


# --- scans and photos


def sent_image(llm: FakeLLM) -> Image.Image:
    [image] = llm.calls[0]["images"]
    return Image.open(io.BytesIO(image.data))


def test_scan_with_hidden_ocr_layer_uses_vision(tmp_path):
    items = [(50, 700 - 20 * n, "bad 0CR t3xt " * 3) for n in range(9)]
    llm = FakeLLM(["Good text"])
    [page] = read(write_pdf(tmp_path, items, image=blank_page(), hidden=True), llm)
    assert (page.text, page.method) == ("Good text", "vision")


def test_page_with_almost_no_text_uses_vision(tmp_path):
    [page] = read(write_pdf(tmp_path, [(50, 700, "Page 1")]), FakeLLM(["All of it"]))
    assert page.method == "vision"


def test_page_with_unreadable_characters_uses_vision(tmp_path):
    items = [(50, 700 - 20 * n, "\x01\x02\x03\x04 ab" * 5) for n in range(9)]
    [page] = read(write_pdf(tmp_path, items), FakeLLM(["Readable"]))
    assert page.method == "vision"


def test_huge_page_is_rendered_within_the_limit(tmp_path):
    llm = FakeLLM(["Text"])
    read(write_pdf(tmp_path, [], image=blank_page(), size=(2175, 3082)), llm)
    assert max(sent_image(llm).size) <= MAX_SIDE_PX


def test_a4_scan_is_rendered_at_200_dpi(tmp_path):
    llm = FakeLLM(["Text"])
    read(write_pdf(tmp_path, [], image=blank_page(), size=(595, 842)), llm)
    assert sent_image(llm).size == pytest.approx((595 / 72 * 200, 842 / 72 * 200), abs=2)


def test_exif_rotated_photo_is_uprighted(tmp_path):
    photo = Image.new("RGB", (400, 200), "white")
    photo.paste("black", (0, 0, 40, 200))  # the stored left edge is the real top
    exif = Image.Exif()
    exif[274] = 6
    photo.save(tmp_path / "cv.jpg", exif=exif)
    llm = FakeLLM(["Text"])
    [page] = read(tmp_path / "cv.jpg", llm)
    image = sent_image(llm).convert("L")
    assert image.size == (200, 400)
    assert image.getpixel((100, 10)) < 50 < 200 < image.getpixel((100, 390))
    assert page.method == "vision"


def test_transparent_png_gets_a_white_background(tmp_path):
    Image.new("RGBA", (300, 300), (0, 0, 0, 0)).save(tmp_path / "cv.png")
    llm = FakeLLM(["Text"])
    read(tmp_path / "cv.png", llm)
    assert sent_image(llm).convert("L").getpixel((150, 150)) > 250


@pytest.fixture
def photo(tmp_path) -> Path:
    image = Image.new("RGB", (900, 200), "white")
    font = ImageFont.load_default(size=48)
    ImageDraw.Draw(image).text((40, 60), "Backend Engineer", fill="black", font=font)
    path = tmp_path / "cv.png"
    image.save(path)
    return path


def test_vision_failure_falls_back_to_tesseract(photo):
    [page] = read(photo, FakeLLM([LLMUnavailable("no key")]))
    assert (page.text, page.method) == ("Backend Engineer", "tesseract")


def test_empty_vision_answer_falls_back_to_tesseract(photo):
    [page] = read(photo, FakeLLM(["  "]))
    assert (page.text, page.method) == ("Backend Engineer", "tesseract")


def test_tesseract_can_be_chosen(photo):
    [page] = read(photo, FakeLLM([]), PipelineConfig(vision="tesseract"))
    assert page.method == "tesseract"


def test_spent_budget_is_not_hidden_by_the_fallback(photo):
    with pytest.raises(BudgetExceeded):
        read(photo, FakeLLM([BudgetExceeded("spent")]))


def test_vision_text_is_cleaned(photo):
    answer = "```text\n" + unicodedata.normalize("NFD", "Nguyễn Văn An") + "\n```"
    [page] = read(photo, FakeLLM([answer]))
    assert page.text == "Nguyễn Văn An"


def test_each_page_has_its_own_recording_key(tmp_path):
    pages = [blank_page(), blank_page()]
    pages[0].save(tmp_path / "cv.pdf", save_all=True, append_images=pages[1:])
    llm = FakeLLM(["One", "Two"])
    assert [(p.page, p.text) for p in read(tmp_path / "cv.pdf", llm)] == [(1, "One"), (2, "Two")]
    assert len({call["images"][0].cache_id for call in llm.calls}) == 2
