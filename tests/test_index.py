import pytest

from ris.config import PipelineConfig, Settings
from ris.index import IndexMissing, NothingToIndex, build_index, load_index
from ris.schema import Meta, PageText, Resume, ResumeFields, Source
from tests.fakes import FakeEmbedder, FakeLLM
from tests.pdfs import make_pdf
from tests.test_llm import Server, reply

CFG = PipelineConfig()
TEXT = {
    "an": "Nguyen Van An builds invoicing APIs with Python and PostgreSQL",
    "binh": "Tran Thi Binh teaches English at a secondary school in Da Nang",
    "chi": "Le Minh Chi keeps the accounts of a logistics company in Excel",
}


def record(resume_id, text=None, sha="", **fields) -> Resume:
    pages = [PageText(page=1, text=text or TEXT[resume_id], method="native")]
    source = Source(resume_id=resume_id, file=f"{resume_id}.pdf", sha256=sha, pages=pages)
    return Resume(source=source, **fields)


def save(folder, *records):
    folder.mkdir(exist_ok=True)
    for item in records:
        path = folder / f"{item.source.resume_id}.json"
        path.write_text(item.model_dump_json(), encoding="utf-8")


def save_pdf(folder, name, text):
    folder.mkdir(exist_ok=True)
    (folder / name).write_bytes(make_pdf([(40, 700, text)]))


@pytest.fixture
def where(tmp_path):
    return tmp_path / "in", tmp_path / "state" / "index"


def build(where, llm=None, cfg=CFG):
    return build_index(*where, llm or FakeLLM([]), cfg, FakeEmbedder())


def load(where):
    return load_index(where[1], FakeEmbedder())


def best(index, query, **options):
    return [hit.chunk.resume_id for hit in index.search([query], 3, **options)]


def test_index_from_json_dir_without_originals(where):
    save(where[0], record("an", name="Nguyen Van An"), record("binh"))
    assert build(where) == 2
    index = load(where)
    assert set(index.resumes) == {"an", "binh"}
    assert index.resumes["an"].name == "Nguyen Van An"
    assert best(index, "who teaches English at school")[0] == "binh"


def test_hits_are_sorted_and_carry_their_page(where):
    save(where[0], *(record(name) for name in TEXT))
    build(where)
    hits = load(where).search(["Python and PostgreSQL"], 2)
    assert len(hits) == 2
    assert hits[0].score > hits[1].score
    assert (hits[0].chunk.resume_id, hits[0].chunk.page) == ("an", 1)
    assert hits[0].chunk.text == TEXT["an"]


def test_search_can_be_limited_to_some_candidates(where):
    save(where[0], *(record(name) for name in TEXT))
    build(where)
    index = load(where)
    assert set(best(index, "Python and PostgreSQL", resume_ids={"binh", "chi"})) == {"binh", "chi"}
    assert best(index, "Python", resume_ids=set()) == []


def test_several_queries_keep_the_best_score_of_each_chunk(where):
    save(where[0], *(record(name) for name in TEXT))
    build(where)
    index = load(where)
    hits = index.search(["Python and PostgreSQL", "teaches English at school"], 2)
    assert {hit.chunk.resume_id for hit in hits} == {"an", "binh"}
    assert index.search([], 2) == []


def test_index_from_raw_dir_reuses_cache(where, tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "key")
    monkeypatch.setenv("RIS_STATE_DIR", str(tmp_path / "state"))
    save_pdf(where[0], "an.pdf", TEXT["an"])
    server = Server(reply(ResumeFields(name="Nguyen Van An").model_dump_json()))
    for _ in range(2):
        assert build(where, server.client(Settings.load())) == 1
        assert load(where).resumes["an"].name == "Nguyen Van An"
    assert len(server.requests) == 1


def test_mixed_dir_has_no_duplicates(where):
    from ris.ingest import discover

    save_pdf(where[0], "an.pdf", TEXT["an"])
    [source] = discover(where[0])
    save(where[0], record("an", sha=source.sha256, name="From JSON"), record("binh"))
    assert build(where, FakeLLM([])) == 2  # the model is not needed
    assert load(where).resumes["an"].name == "From JSON"


def test_stale_json_gives_way_to_the_changed_original(where):
    save(where[0], record("an", sha="of an older file", name="Old"))
    save_pdf(where[0], "an.pdf", TEXT["an"])
    assert build(where, FakeLLM([ResumeFields(name="New").model_dump()])) == 1
    assert load(where).resumes["an"].name == "New"


def test_stale_json_is_not_used_when_the_changed_original_is_broken(where):
    save(where[0], record("an", sha="of an older file"), record("binh"))
    (where[0] / "an.pdf").write_bytes(b"broken")
    assert build(where) == 1
    assert set(load(where).resumes) == {"binh"}


def test_reindex_replaces_old_candidates(where, tmp_path):
    save(where[0], record("an"), record("binh"))
    build(where)
    save(tmp_path / "other", record("chi"))
    build((tmp_path / "other", where[1]))
    index = load(where)
    assert set(index.resumes) == {"chi"}
    assert best(index, "Python and PostgreSQL") == ["chi"]


def test_failed_build_keeps_old_index(where, tmp_path):
    save(where[0], record("an"))
    build(where)

    class Broken(FakeEmbedder):
        def encode(self, texts, kind):
            raise RuntimeError("out of memory")

    save(where[0], record("binh"))
    with pytest.raises(RuntimeError):
        build_index(*where, FakeLLM([]), CFG, Broken())
    (tmp_path / "empty").mkdir()
    with pytest.raises(NothingToIndex):
        build((tmp_path / "empty", where[1]))
    assert set(load(where).resumes) == {"an"}
    assert [path.name for path in where[1].iterdir()] == ["index.npz"]


def test_unreadable_resumes_and_other_json_are_left_out(where):
    unreadable = Resume(
        source=Source(resume_id="bad", file="bad.pdf", sha256=""), meta=Meta(errors=["broken"])
    )
    save(where[0], record("an"), unreadable)
    (where[0] / "package.json").write_text('{"name": "something else"}')
    (where[0] / "list.json").write_text("[1, 2]")
    (where[0] / "torn.json").write_text('{"name": ')
    assert build(where) == 1


def test_resume_that_was_read_but_not_extracted_is_still_searchable(where):
    item = record("an")
    item.meta.errors = ["the model failed"]
    save(where[0], item)
    assert build(where) == 1
    assert best(load(where), "Python") == ["an"]


def test_missing_or_damaged_index(where):
    with pytest.raises(IndexMissing, match="run.py index"):
        load(where)
    where[1].mkdir(parents=True)
    (where[1] / "index.npz").write_bytes(b"damaged")
    with pytest.raises(IndexMissing):
        load(where)


def test_index_of_another_embedding_model_is_refused(where):
    save(where[0], record("an"))
    build(where)
    other = FakeEmbedder()
    other.name = "other"
    with pytest.raises(IndexMissing, match="other"):
        load_index(where[1], other)
