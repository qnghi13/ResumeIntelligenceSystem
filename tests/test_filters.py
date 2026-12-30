import pytest

from ris.filters import Condition, facts, select, usable
from ris.schema import Certification, Education, Experience, PageText, Project, Resume, Source

TODAY = "December 2026"


def person(resume_id, text="", **fields) -> Resume:
    pages = [PageText(page=1, text=text, method="native")]
    return Resume(source=Source(resume_id=resume_id, file="f", sha256="", pages=pages), **fields)


def where(field, op, *values):
    return Condition(field=field, op=op, values=list(values))


def groups(conditions, *people):
    found = select({p.source.resume_id: p for p in people}, conditions, TODAY)
    return found.meet, found.mention, found.unknown


OLD = person(
    "old",
    education=[
        Education(institution="Anna University", degree="Bachelor of Engineering", end_date="2006"),
        Education(institution="IISc", degree="Master of Engineering", end_date="2018"),
    ],
    experience=[
        Experience(company="A", title="Engineer", start_date="2008-07", end_date="2011-03"),
        Experience(company="B", title="Senior", start_date="2011-04", end_date="2014-05"),
        Experience(company="B", title="Lead", start_date="2014-06", is_current=True),
    ],
)
YOUNG = person(
    "young",
    education=[Education(institution="Đại học Bách khoa Hà Nội", degree="Kỹ sư", end_date="2022")],
    experience=[
        Experience(company="C", title="Thực tập sinh", start_date="2021-01", end_date="2021-07")
    ],
    skills=["JavaScript"],
    projects=[Project(name="P", technologies=["PostgreSQL"])],
)


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (where("skill", "contains", "postgresql"), ["young"]),  # used in a project
        (where("institution", "contains", "Hanoi", "Ha Noi"), ["young"]),
        (where("title", "contains", "intern", "thực tập"), ["young"]),
        (where("degree_level", "contains", "master"), ["old"]),
        (where("degree_level", "contains", "bachelor"), ["old", "young"]),
        (where("degree_year", "=", "2022"), ["young"]),
        (where("company_count", ">=", "2"), ["old"]),  # B counts once
        (where("experience_years", ">", "10"), ["old"]),
        (where("employed", "=", "false"), ["young"]),
        (where("degree", "contains", "Kỹ sư"), ["young"]),
    ],
)
def test_condition_on_the_fields(condition, expected):
    assert groups([condition], OLD, YOUNG)[0] == expected


def test_a_part_of_a_word_is_not_a_match():
    assert groups([where("skill", "contains", "Java")], YOUNG) == ([], [], [])


def test_a_similar_word_is_not_a_misread_one():
    assert groups([where("skill", "contains", "intern")], person("a", skills=["internal"]))[0] == []


def test_conditions_on_one_degree_must_hold_for_the_same_degree():
    before_2015 = where("degree_year", "<", "2015")
    assert groups([where("degree_level", "contains", "bachelor"), before_2015], OLD)[0] == ["old"]
    assert groups([where("degree_level", "contains", "master"), before_2015], OLD)[0] == []


def test_current_job_and_title_must_be_the_same_job():
    current = where("job_current", "=", "true")
    assert groups([where("title", "contains", "lead"), current], OLD)[0] == ["old"]
    assert groups([where("title", "contains", "engineer"), current], OLD)[0] == []


def test_a_misread_letter_is_forgiven_in_long_words():
    scanned = person("scan", certifications=[Certification(name="Toieic 475")])
    assert groups([where("certification", "contains", "TOEIC")], scanned)[0] == ["scan"]


def test_a_word_printed_in_the_resume_keeps_the_person():
    # Extraction missed the language test
    missed = person("a", "English: IELTS 6.5", certifications=[Certification(name="Deep Learning")])
    other = person("b", "nothing", certifications=[Certification(name="Deep Learning")])
    assert groups([where("certification", "contains", "IELTS")], missed, other) == ([], ["a"], [])


def test_an_empty_field_is_unknown_not_a_mismatch():
    empty = person("a")
    undated = person("b", certifications=[Certification(name="X")])
    dated = person("c", certifications=[Certification(name="X", date="2020-01")])
    found = groups([where("certification_year", "=", "2023")], empty, undated, dated)
    assert found == ([], [], ["a", "b"])


def test_missing_and_present():
    graded = person("a", education=[Education(degree="BSc"), Education(degree="MSc", gpa="3.2/4")])
    plain = person("b", education=[Education(degree="BSc")])
    assert groups([where("gpa", "missing")], graded, plain) == (["b"], [], [])
    assert groups([where("gpa", "present")], graded, plain) == (["a"], [], [])


def test_highest_keeps_the_best_five_in_order():
    people = [
        person(
            f"p{n}", experience=[Experience(company="A", start_date=str(2000 + n), end_date="2020")]
        )  # noqa: E501
        for n in range(8)
    ]
    assert groups([where("experience_years", "highest")], *people)[0] == [
        "p0",
        "p1",
        "p2",
        "p3",
        "p4",
    ]  # noqa: E501


def test_gpas_on_different_scales_are_compared():
    a = person("a", education=[Education(gpa="3.2/4.0")])
    b = person("b", education=[Education(gpa="8.5/10")])
    grade = person("c", education=[Education(gpa="Khá")])
    assert groups([where("gpa", "highest")], a, b, grade) == (["b", "a"], [], ["c"])


def test_a_gpa_limit_may_leave_out_its_scale():
    a = person("a", education=[Education(gpa="3.2/4.0")])
    b = person("b", education=[Education(gpa="8.5/10")])
    assert groups([where("gpa", ">", "3.3")], a, b)[0] == ["b"]
    assert groups([where("gpa", ">=", "8")], a, b)[0] == ["a", "b"]
    assert groups([where("gpa", ">", "3.3/4.0")], a, b)[0] == ["b"]


def test_all_conditions_must_hold():
    both = [where("degree_year", ">", "2000"), where("employed", "=", "true")]
    assert groups(both, OLD, YOUNG)[0] == ["old"]


def test_not_contains():
    assert groups([where("skill", "not_contains", "PostgreSQL")], OLD, YOUNG)[0] == ["old"]


@pytest.mark.parametrize(
    "bad",
    [where("degree_year", "<", "soon"), where("skill", "<", "3"), where("degree_year", "<")],
)
def test_a_condition_that_makes_no_sense_is_dropped(bad):
    assert usable([bad]) == []


def test_equals_means_contains_for_texts():
    assert usable([where("degree_level", "=", "master")]) == [
        where("degree_level", "contains", "master")
    ]


def test_overlapping_jobs_are_counted_once():
    jobs = [
        Experience(company="A", start_date="2020-01", end_date="2022-01"),
        Experience(company="B", start_date="2021-01", end_date="2023-01"),
    ]
    assert facts(person("a", experience=jobs), TODAY)["years_of_work"] == 3.0
    assert facts(OLD, TODAY) == {"companies": 2, "years_of_work": 18.2, "has_current_job": True}
