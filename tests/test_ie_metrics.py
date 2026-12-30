import copy
import json
from pathlib import Path

import pytest

from ris.evaluation.ie import score_ie

RESUME = {
    "name": "Nguyễn Văn An",
    "email": "an@example.com",
    "phone": "0912 345 678",
    "education": [
        {
            "institution": "Ho Chi Minh City University of Technology",
            "degree": "Bachelor of Engineering",
            "field": "Computer Science",
            "start_date": "2018-09",
            "end_date": "2022",
            "gpa": "3.12/4.0",
        }
    ],
    "experience": [
        {
            "company": "Lotus Ledger",
            "title": "Backend Engineer",
            "start_date": "2023-04",
            "end_date": None,
            "is_current": True,
            "description": "Own the invoicing API.\nMoved nightly exports to Celery workers.\n"
            "Review five pull requests a week.\nWrote the checklist for migrations.",
        },
        {
            "company": "Riverstone Labs",
            "title": "Junior Python Developer",
            "start_date": "2022-07",
            "end_date": "2023-03",
            "is_current": False,
            "description": "Built REST endpoints in Flask.",
        },
    ],
    "skills": ["Python", "SQL", "Docker", "Git"],
    "projects": [
        {
            "name": "Bus Stop Finder",
            "role": None,
            "description": "Returns the nearest bus stops.",
            "technologies": ["FastAPI", "PostGIS"],
            "start_date": None,
            "end_date": None,
        }
    ],
    "certifications": [{"name": "IELTS 6.5", "issuer": None, "date": "2023"}],
}


@pytest.fixture
def pred():
    return copy.deepcopy(RESUME)


def score(pred, gold=RESUME):
    return score_ie({"cv": gold}, {"cv": pred})


def counts(result):
    return result["tp"], result["fp"], result["fn"]


def test_perfect_prediction(pred):
    result = score(pred)
    assert result["micro"]["f1"] == 1.0
    assert set(result["fields"]) == set(RESUME)
    assert all(field["f1"] == 1.0 for field in result["fields"].values())


def test_micro_adds_up_every_field(pred):
    pred["skills"] = ["Python", "Cobol"]
    pred["email"] = None
    result = score(pred)
    for key in ("tp", "fp", "fn"):
        assert result["micro"][key] == sum(field[key] for field in result["fields"].values())


def test_missing_skill(pred):
    pred["skills"].remove("Git")
    skills = score(pred)["fields"]["skills"]
    assert (skills["recall"], skills["precision"]) == (0.75, 1.0)


def test_extra_skill(pred):
    pred["skills"].append("Cobol")
    skills = score(pred)["fields"]["skills"]
    assert (skills["recall"], skills["precision"]) == (1.0, 0.8)


def test_repeated_skill_counts_once(pred):
    pred["skills"].append("Python")
    assert counts(score(pred)["fields"]["skills"]) == (4, 1, 0)


def test_skill_ignores_case_and_accents():
    result = score({"skills": ["ke toan"]}, {"skills": ["Kế toán"]})
    assert counts(result["fields"]["skills"]) == (1, 0, 0)


def test_similar_skills_stay_different():
    result = score({"skills": ["JavaScript", "C++"]}, {"skills": ["Java", "C#"]})
    assert counts(result["fields"]["skills"]) == (0, 2, 2)


def test_order_of_entries_does_not_matter(pred):
    pred["experience"].reverse()
    assert score(pred)["micro"]["f1"] == 1.0


def test_same_job_held_twice_is_paired_by_its_dates():
    job = {"company": "Lotus Ledger", "title": "Intern"}
    first = job | {"start_date": "2020-01", "end_date": "2020-06"}
    second = job | {"start_date": "2021-01", "end_date": "2021-06"}
    result = score({"experience": [second, first]}, {"experience": [first, second]})
    assert result["micro"]["f1"] == 1.0


def test_invented_email_is_a_false_positive(pred):
    gold = RESUME | {"email": None}
    assert counts(score(pred, gold)["fields"]["email"]) == (0, 1, 0)


def test_wrong_email_is_both_errors(pred):
    pred["email"] = "binh@example.com"
    assert counts(score(pred)["fields"]["email"]) == (0, 1, 1)


def test_malformed_email_is_still_a_false_positive(pred):
    pred["email"] = "an at example"
    assert counts(score(pred)["fields"]["email"]) == (0, 1, 1)


def test_missing_resume_makes_every_label_a_false_negative():
    result = score_ie({"cv": RESUME}, {})
    perfect = score(RESUME)
    assert counts(result["micro"]) == (0, 0, perfect["micro"]["tp"])
    assert result["micro"]["f1"] == 0.0


def test_field_empty_on_both_sides_has_no_score():
    result = score({"email": None, "skills": []}, {"email": None, "skills": []})
    assert result["fields"]["email"]["f1"] is None
    assert counts(result["micro"]) == (0, 0, 0)


def test_name_ignores_case_but_not_accents(pred):
    pred["name"] = "NGUYỄN  VĂN AN"
    assert score(pred)["fields"]["name"]["f1"] == 1.0
    pred["name"] = "Nguyen Van An"
    assert score(pred)["fields"]["name"]["f1"] == 0.0


def test_one_wrong_accent_makes_a_long_name_wrong():
    result = score({"name": "Trần Thị Thanh Hường"}, {"name": "Trần Thị Thanh Hương"})
    assert counts(result["fields"]["name"]) == (0, 1, 1)


def test_decomposed_name_is_the_same_name(pred):
    pred["name"] = "Nguye\u0302\u0303n Va\u0306n An"
    assert score(pred)["fields"]["name"]["f1"] == 1.0


def test_phone_format_does_not_matter(pred):
    pred["phone"] = "+84 912.345.678"
    assert score(pred)["fields"]["phone"]["f1"] == 1.0


def test_wrong_date_only_costs_that_date(pred):
    pred["experience"][1]["end_date"] = "2023-04"
    result = score(pred)
    assert counts(result["subfields"]["experience.end_date"]) == (0, 1, 1)
    assert counts(result["micro"])[1:] == (1, 1)


def test_year_is_not_a_month(pred):
    pred["education"][0]["start_date"] = "2018"
    assert counts(score(pred)["subfields"]["education.start_date"]) == (0, 1, 1)


def test_missed_current_job(pred):
    pred["experience"][0]["is_current"] = False
    assert counts(score(pred)["subfields"]["experience.is_current"]) == (0, 0, 1)


def test_entry_without_its_degree_is_still_the_same_entry(pred):
    pred["education"][0]["degree"] = None
    result = score(pred)
    assert counts(result["subfields"]["education.degree"]) == (0, 0, 1)
    assert counts(result["subfields"]["education.institution"]) == (1, 0, 0)


def test_unrelated_entry_is_wrong_in_every_field(pred):
    pred["certifications"] = [{"name": "Kubernetes Administrator", "date": "2023"}]
    assert counts(score(pred)["fields"]["certifications"]) == (0, 2, 2)


def test_gpa_must_be_equal(pred):
    pred["education"][0]["gpa"] = "3.2/4.0"
    assert counts(score(pred)["subfields"]["education.gpa"]) == (0, 1, 1)
    pred["education"][0]["gpa"] = "3.12 / 4.0"
    assert counts(score(pred)["subfields"]["education.gpa"]) == (1, 0, 0)


def test_description_allows_small_reading_errors(pred):
    pred["experience"][0]["description"] = (
        "Own the invoicing AP1. Moved nightly exports to Celery workers. "
        "Review five pull request a week. Wrote the check list for migrations."
    )
    assert score(pred)["micro"]["f1"] == 1.0


def test_one_bullet_of_four_is_not_the_description(pred):
    pred["experience"][0]["description"] = "Own the invoicing API."
    assert counts(score(pred)["subfields"]["experience.description"]) == (1, 1, 1)


def test_technologies_are_scored_one_by_one(pred):
    pred["projects"][0]["technologies"] = ["PostGIS", "Redis"]
    assert counts(score(pred)["subfields"]["projects.technologies"]) == (1, 1, 1)


def test_prediction_without_a_label_is_ignored(pred):
    result = score_ie({"cv": RESUME}, {"cv": pred, "other": pred})
    assert result["micro"]["f1"] == 1.0


def test_each_resume_has_its_own_score_and_weighs_the_same_in_the_mean():
    short, long = {"name": "An", "email": "an@example.com"}, {"skills": ["A1", "B2", "C3", "D4"]}
    result = score_ie({"short": short, "long": long}, {"long": long})
    assert counts(result["resumes"]["short"]) == (0, 0, 2)
    assert result["resumes"]["long"]["f1"] == 1.0
    assert result["mean_resume_f1"] == 0.5
    assert result["micro"]["f1"] == pytest.approx(0.8)


def test_resume_without_any_value_does_not_change_the_mean():
    result = score_ie({"empty": {}, "full": {"name": "An"}}, {"full": {"name": "An"}})
    assert result["resumes"]["empty"]["f1"] is None
    assert result["mean_resume_f1"] == 1.0


def test_no_resumes_have_no_mean():
    assert score_ie({}, {})["mean_resume_f1"] is None


def test_real_labels_agree_with_themselves():
    labels = json.loads(Path("labels/ie_gold.json").read_text(encoding="utf-8"))
    shuffled = copy.deepcopy(labels)
    for label in shuffled.values():
        for value in label.values():
            if isinstance(value, list):
                value.reverse()
    result = score_ie(labels, shuffled)
    assert counts(result["micro"])[1:] == (0, 0)
