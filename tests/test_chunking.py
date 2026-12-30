from ris.chunking import OVERLAP, SIZE, chunk_resume
from ris.config import PipelineConfig
from ris.schema import PageText, Resume, Source

CFG = PipelineConfig()


def resume(*texts, name="Nguyễn Văn An") -> Resume:
    pages = [PageText(page=n, text=text, method="native") for n, text in enumerate(texts, 1)]
    return Resume(name=name, source=Source(resume_id="cv", file="cv.pdf", sha256="0", pages=pages))


def words(start, count):
    return " ".join(f"w{n}" for n in range(start, start + count))


def test_short_page_is_one_chunk_with_its_exact_text():
    text = "Nguyễn Văn An\n• Python, C++ (5 years)\n\nnguyen.an@example.com"
    [chunk] = chunk_resume(resume(text), CFG)
    assert chunk.text == text
    assert (chunk.resume_id, chunk.page) == ("cv", 1)


def test_long_page_is_cut_with_an_overlap():
    chunks = chunk_resume(resume(words(0, 400)), CFG)
    step = SIZE - OVERLAP
    assert [chunk.text for chunk in chunks] == [
        words(0, SIZE),
        words(step, SIZE),
        words(2 * step, 400 - 2 * step),
    ]


def test_last_chunk_is_never_a_repetition():
    assert len(chunk_resume(resume(words(0, SIZE)), CFG)) == 1
    chunks = chunk_resume(resume(words(0, SIZE + 1)), CFG)
    assert len(chunks) == 2
    assert chunks[1].text.endswith(f"w{SIZE}")


def test_chunk_never_crosses_page():
    chunks = chunk_resume(resume(words(0, 30), words(1000, 30)), CFG)
    assert [(chunk.page, chunk.text) for chunk in chunks] == [
        (1, words(0, 30)),
        (2, words(1000, 30)),
    ]


def test_blank_page_gives_no_chunk_and_ids_are_unique():
    chunks = chunk_resume(resume(words(0, 400), "", words(0, 10)), CFG)
    assert [chunk.page for chunk in chunks] == [1, 1, 1, 3]
    assert len({chunk.chunk_id for chunk in chunks}) == 4


def test_every_chunk_is_embedded_with_the_candidate_name():
    chunks = chunk_resume(resume(words(0, 400)), CFG)
    assert all(chunk.embedded_text.startswith("Nguyễn Văn An\n") for chunk in chunks)
    [nameless] = chunk_resume(resume("Python", name=None), CFG)
    assert nameless.embedded_text == "Python"
