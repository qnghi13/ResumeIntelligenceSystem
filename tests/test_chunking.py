from ris.chunking import OVERLAP, SIZE, chunk_resume, entry_lines
from ris.config import PipelineConfig
from ris.schema import Certification, Education, Experience, PageText, Resume, Source

CFG = PipelineConfig()
SECTIONS = PipelineConfig(chunking="section")


def resume(*texts, name="Nguyễn Văn An", **fields) -> Resume:
    pages = [PageText(page=n, text=text, method="native") for n, text in enumerate(texts, 1)]
    source = Source(resume_id="cv", file="cv.pdf", sha256="0", pages=pages)
    return Resume(name=name, source=source, **fields)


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


# One chunk per entry of the extracted record

PAGE = """Nguyễn Văn An
Backend developer, once at Acme Corp
Experience
Senior Developer
Acme Corp
2020 - 2022
Built the billing API
Junior Developer
Beta Ltd
2018 - 2020
Fixed bugs
Education
Hanoi University
Bachelor of Science
Certificates
AWS Cloud Practitioner (2023)
IELTS 7.0"""
RECORD = {
    "experience": [
        Experience(company="Acme Corp", title="Senior Developer", start_date="2020"),
        Experience(company="Beta Ltd", title="Junior Developer", start_date="2018"),
    ],
    "education": [Education(institution="Hanoi University", degree="Bachelor of Science")],
    "certifications": [Certification(name="AWS Cloud Practitioner", date="2023")],
}


def test_each_entry_is_a_chunk_of_original_text():
    chunks = chunk_resume(resume(PAGE, **RECORD), SECTIONS)
    assert [chunk.text.split("\n")[0] for chunk in chunks] == [
        "Nguyễn Văn An",  # the mention of Acme Corp in the summary is not the job
        "Senior Developer",
        "Junior Developer",
        "Hanoi University",
        "AWS Cloud Practitioner (2023)",
    ]
    assert "Built the billing API" in chunks[1].text and "Fixed bugs" not in chunks[1].text
    assert all(chunk.text in PAGE for chunk in chunks)


def test_no_text_is_lost_when_the_record_misses_an_entry():
    chunks = chunk_resume(resume(PAGE, **RECORD), SECTIONS)
    assert "\n".join(chunk.text for chunk in chunks) == PAGE  # IELTS is not in the record
    [whole] = chunk_resume(resume(PAGE), SECTIONS)
    assert whole.text == PAGE


def test_entry_is_embedded_with_the_name_and_what_it_is():
    chunks = chunk_resume(resume(PAGE, **RECORD), SECTIONS)
    assert chunks[0].header == "Nguyễn Văn An"
    assert chunks[1].header == "Nguyễn Văn An - experience: Acme Corp, Senior Developer"
    assert chunks[4].header == "Nguyễn Văn An - certifications: AWS Cloud Practitioner"


def test_skills_are_found_where_most_of_them_are_printed():
    text = "Used Python at Acme\nand more\nand more\nof this\nTechnical\nPython, Go\nSQL, Docker"
    chunks = chunk_resume(resume(text, skills=["Python", "Go", "SQL", "Docker"]), SECTIONS)
    assert [chunk.text for chunk in chunks][-1] == "Python, Go\nSQL, Docker"


def test_long_entry_is_cut_like_a_page():
    text = f"Acme Corp\n{words(0, 400)}"
    chunks = chunk_resume(resume(text, experience=[Experience(company="Acme Corp")]), SECTIONS)
    assert len(chunks) == 3
    assert {chunk.header for chunk in chunks} == {"Nguyễn Văn An - experience: Acme Corp"}
    assert len({chunk.chunk_id for chunk in chunks}) == 3


def test_an_entry_belongs_to_one_page_only():
    record = [Experience(company="Acme Corp", title="Senior Developer")]
    chunks = chunk_resume(
        resume("Acme Corp\nSenior Developer", "Reference: Acme Corp", experience=record), SECTIONS
    )
    assert [(chunk.page, "experience" in chunk.header) for chunk in chunks] == [
        (1, True),
        (2, False),
    ]


def test_a_name_printed_on_two_lines_is_found():
    text = "Skills\nCloud\nCertificates\nAWS Certified Cloud\nPractitioner\n03/2024"
    record = [Certification(name="AWS Certified Cloud Practitioner")]
    chunks = chunk_resume(resume(text, certifications=record), SECTIONS)
    assert chunks[-1].text == "AWS Certified Cloud\nPractitioner\n03/2024"


def test_a_date_stays_with_its_entry():
    below = "Course A\nApr 2026 - Apr 2029\n\nCourse B\nApr 2026"
    record = [Certification(name=f"Course {x}", date="2026-04") for x in "AB"]
    chunks = chunk_resume(resume(below, certifications=record), SECTIONS)
    assert [chunk.text for chunk in chunks] == [
        "Course A\nApr 2026 - Apr 2029",
        "Course B\nApr 2026",
    ]
    tight = chunk_resume(resume(below.replace("\n\n", "\n"), certifications=record), SECTIONS)
    assert [chunk.text for chunk in tight] == [chunk.text for chunk in chunks]

    above = "2020 - 2022\nAcme Corp\nSold tools\n2018 - 2020\nBeta Ltd"
    jobs = [
        Experience(company="Acme Corp", start_date="2020", end_date="2022"),
        Experience(company="Beta Ltd", start_date="2018", end_date="2020"),
    ]
    chunks = chunk_resume(resume(above, experience=jobs), SECTIONS)
    assert [chunk.text for chunk in chunks] == [
        "2020 - 2022\nAcme Corp\nSold tools",
        "2018 - 2020\nBeta Ltd",
    ]


def test_a_similar_title_above_belongs_to_the_job_before():
    text = "Kestrel 2011\nSenior Software Engineer\nMetro 2008\nSoftware Engineer\nFare rules"
    jobs = [
        Experience(company="Kestrel", title="Senior Software Engineer", start_date="2011"),
        Experience(company="Metro", title="Software Engineer", start_date="2008"),
    ]
    chunks = chunk_resume(resume(text, experience=jobs), SECTIONS)
    assert [chunk.text for chunk in chunks] == [
        "Kestrel 2011\nSenior Software Engineer",
        "Metro 2008\nSoftware Engineer\nFare rules",
    ]


def test_a_date_above_may_take_two_lines():
    text = "experience\nMay 2018 -\nPresent\nSenior Accountant\nHarbourline"
    jobs = [Experience(company="Harbourline", title="Senior Accountant", start_date="2018-05")]
    chunks = chunk_resume(resume(text, experience=jobs), SECTIONS)
    assert chunks[-1].text == "May 2018 -\nPresent\nSenior Accountant\nHarbourline"


def test_entry_lines_give_the_key_and_the_date_of_each_entry():
    text = (
        "Lan Tran\nexperience\nMay 2018 -\nPresent\nSenior Accountant\nHarbourline\nClosed books\n"
        "in 2020\nCourses\nCourse A\nApr 2026"
    )
    item = resume(
        text,
        experience=[
            Experience(company="Harbourline", title="Senior Accountant", start_date="2018-05")
        ],
        certifications=[
            Certification(name="Course A", date="2026-04"),
            Certification(name="Not printed", date="2020"),
        ],
    )
    assert entry_lines(item) == {
        "experience.0": (1, "May 2018 - Present Senior Accountant Harbourline"),
        "certifications.0": (1, "Course A Apr 2026"),
    }


def test_entry_lines_stop_before_the_next_entry():
    record = [Certification(name=f"Course {x}", date="2026") for x in "AB"]
    item = resume("Course A\nCourse B\n2026", certifications=record)
    assert entry_lines(item)["certifications.0"] == (1, "Course A")


def test_entry_lines_stop_at_the_first_place_with_the_year():
    record = [Certification(name="TOGAF 9", date="2016-11")]
    item = resume("TOGAF 9, Nov 2016\nSelected Talks\nTraffic, 2016", certifications=record)
    assert entry_lines(item) == {"certifications.0": (1, "TOGAF 9, Nov 2016")}
