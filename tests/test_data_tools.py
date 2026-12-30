import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from PIL import Image

from ris.schema import ResumeFields
from tools.build_dataset import merge_labels
from tools.check_labels import missing_values, original_text
from tools.dataset import SLOTS
from tools.degrade import photo_page, scan_page
from tools.import_rpv import convert_labels
from tools.judge_sheet import sheet
from tools.personas import label_from_persona

ROOT = Path(__file__).resolve().parents[1]

RESUME_TEXT = """Trent Whitlock
Experience
Junior Administrator — Brightpath Group
Jul 2025 - Present
Columbus, US
Support servers.
Support Technician — Cedarline
Jan 2018 - Jul 2025
Dayton
Fix laptops.
Projects
Provisioning Toolkit
Helped the Data Specialist team.
Tech: Delphi, Spring
Education
Bachelor of Science in Information Technology
2018 - 2022
Riverbend College, Columbus, US
Skills
Linux
Certificates
Foundations of Administration
Apr 2026 – Apr 2029
Riverbend Track
"""


@pytest.fixture
def ground_truth():
    return {
        "first_name": "Trent",
        "last_name": "Whitlock",
        "email": "t@example.com",
        "phone": "+1 555-0103",
        "skills": [{"skill_name": "Linux", "level": 3}],
        "experiences": [
            {
                "company_name": "Brightpath Group",
                "job": "Junior Administrator",
                "date_from": "2025-07-01",
                "date_to": None,
                "description": "Support servers.",
            },
            {
                "company_name": "Cedarline",
                "job": "Support Technician",
                "date_from": "2018-01-01",
                "date_to": "2025-07-01",
                "description": "Fix laptops.",
            },
        ],
        "educations": [
            {
                "name": "Riverbend College",
                "degree": "Bachelor of Science",
                "programme": "Information Technology",
                "date_from": "2018-01-01",
                "date_to": "2022-12-31",
            }
        ],
        "projects": [
            {
                "title": "Provisioning Toolkit",
                "summary": "Helped the Data Specialist team.",
                "used_technologies": ["Delphi", "Spring"],
                "role": "Data Specialist",
            }
        ],
        "certificates": [
            {
                "certificate_name": "Foundations of Administration",
                "certificate_programme": "Riverbend Track",
                "issuing_date": "2026-04-01",
                "expiring_date": "2029-04-01",
            }
        ],
    }


def test_rpv_name_and_skills(ground_truth):
    label = convert_labels(ground_truth, RESUME_TEXT)
    assert label["name"] == "Trent Whitlock"
    assert label["skills"] == ["Linux"]


def test_rpv_year_only_dates_are_trimmed(ground_truth):
    education = convert_labels(ground_truth, RESUME_TEXT)["education"][0]
    assert (education["start_date"], education["end_date"]) == ("2018", "2022")
    assert education["gpa"] is None


def test_rpv_month_dates_are_trimmed(ground_truth):
    job = convert_labels(ground_truth, RESUME_TEXT)["experience"][1]
    assert (job["start_date"], job["end_date"], job["is_current"]) == ("2018-01", "2025-07", False)


def test_rpv_open_end_sets_is_current(ground_truth):
    job = convert_labels(ground_truth, RESUME_TEXT)["experience"][0]
    assert (job["end_date"], job["is_current"]) == (None, True)


def test_rpv_role_is_null_when_not_printed(ground_truth):
    # "Data Specialist" appears in the prose, but not as the candidate's role.
    assert convert_labels(ground_truth, RESUME_TEXT)["projects"][0]["role"] is None


def test_rpv_certificate_programme_is_not_an_issuer(ground_truth):
    certificate = convert_labels(ground_truth, RESUME_TEXT)["certifications"][0]
    assert certificate == {
        "name": "Foundations of Administration",
        "issuer": None,
        "date": "2026-04",
    }


def test_persona_label_keeps_only_schema_fields():
    label = label_from_persona(
        {
            "name": "An",
            "email": None,
            "phone": "1",
            "headline": "Dev",
            "hobbies": ["chess"],
            "skills": {"Languages": ["Python"], "Tools": ["Git"]},
            "experience": [
                {
                    "company": "X",
                    "title": "Dev",
                    "location": "HCM",
                    "start_date": "2021-03",
                    "is_current": True,
                    "bullets": ["Built A.", "Ran B."],
                }
            ],
        }
    )
    ResumeFields.model_validate(label)
    assert label["skills"] == ["Python", "Git"]
    assert label["experience"][0]["description"] == "Built A.\nRan B."
    assert label["education"] == []
    assert "hobbies" not in label


def test_check_labels_reports_values_absent_from_the_resume():
    label = {
        "name": "Nguyễn An",
        "email": None,
        "skills": ["Python", "COBOL"],
        "experience": [{"company": "Ánh Dương", "start_date": "2021-03", "is_current": True}],
    }
    text = "NGUYỄN AN\nCông ty Ánh Dương\n03/2021 - nay\nPython"

    assert missing_values(label, text) == ["skills[1]: COBOL"]


def test_check_labels_accepts_typographic_apostrophes():
    assert missing_values({"name": "the team's list"}, "the team\u2019s list") == []


def test_separately_drawn_vietnamese_tone_marks_are_still_found():
    # The font of cv_02 draws tone marks as their own glyphs. pdfplumber detaches or moves them.
    assert missing_values(load("ie_gold.json")["cv_02"], original_text("cv_02")) == []


# --- the dataset itself ---------------------------------------------------------------------


def load(name):
    return json.loads((ROOT / "labels" / name).read_text(encoding="utf-8"))


def test_every_label_matches_schema():
    for resume_id, label in load("ie_gold.json").items():
        assert set(label) == set(ResumeFields.model_fields), resume_id
        ResumeFields.model_validate(label)


def test_every_resume_has_a_file_a_label_and_a_split():
    resumes = load("splits.json")["resumes"]
    files = {p.stem: p.parent.name for p in (ROOT / "data/resumes").glob("*/*.*")}
    assert files == {resume_id: info["split"] for resume_id, info in resumes.items()}
    assert set(load("ie_gold.json")) == set(resumes)


def test_no_template_in_both_splits():
    splits = defaultdict(set)
    for info in load("splits.json")["resumes"].values():
        splits[info["template"]].add(info["split"])
    assert {t: s for t, s in splits.items() if len(s) > 1} == {}


def load_questions():
    lines = (ROOT / "labels/qa_gold.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


@pytest.mark.parametrize("split", ["dev", "test"])
def test_each_split_has_the_agreed_questions(split):
    questions = [q for q in load_questions() if q["split"] == split]
    assert [q["id"] for q in questions] == [f"{split[0]}{n:02d}" for n in range(1, 41)]
    types = Counter(q["type"] for q in questions)
    assert types == {"single": 7, "unanswerable": 4, "multi": 15, "compare": 8, "jd": 6}


def test_every_question_is_well_formed():
    questions = load_questions()
    assert len({q["question"] for q in questions}) == len(questions)
    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert q["answerable"] == (q["type"] != "unanswerable") == bool(q["sources"]), q["id"]
        for source in q["sources"]:
            assert SLOTS[source["resume_id"]].split == q["split"], q["id"]


def test_degraded_pages_are_repeatable_and_different_from_the_original():
    page = Image.new("RGB", (400, 560), "white")
    for effect in (scan_page, photo_page):
        first, second = effect(page, seed=3), effect(page, seed=3)
        assert first.tobytes() == second.tobytes()
        assert first.convert("L").getextrema() != (255, 255)


def test_building_again_keeps_reviewed_labels():
    reviewed = {"cv_01": {"name": "Corrected by hand"}}
    drafts = {"cv_01": {"name": "Draft"}, "cv_02": {"name": "New"}}
    assert merge_labels(reviewed, drafts) == {
        "cv_01": {"name": "Corrected by hand"},
        "cv_02": {"name": "New"},
    }


def test_the_sheet_for_grading_hides_the_verdicts_of_the_judge(tmp_path):
    for name in ("full_text", "baseline"):
        (tmp_path / name).mkdir()
        items = [
            {"id": f"t{n}", "question": "q", "expected_answer": "e", "answer": name, "verdict": "x"}
            for n in range(1, 5)
        ]
        lines = "".join(json.dumps(item) + "\n" for item in items)
        (tmp_path / name / "details.jsonl").write_text(lines)

    rows = sheet(tmp_path)

    assert [(row["id"], row["answer"]) for row in rows] == [("t1", "full_text"), ("t3", "baseline")]
    assert all(row["verdict"] is None for row in rows)
