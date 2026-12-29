"""Import resumes from sukhrobnurali/resume-parsing-vision (CC BY 4.0) into our schema.

Usage: uv run python -m tools.import_rpv
Page images and text go to data/originals/; labels are added by tools.build_dataset.
"""

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from ris.schema import ResumeFields

DATASET = "sukhrobnurali/resume-parsing-vision"
ORIGINALS = Path("data/originals")
# All from the `validation` split; the `test` split is kept for the secondary check.
CHOSEN = {
    "cv_04": "r00816",
    "cv_07": "r00503",
    "cv_17": "r00472",
    "cv_20": "r00520",
    "cv_24": "r00201",
}
MONTH = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}")
YEAR = re.compile(r"\b(19|20)\d{2}\b")


def convert_labels(truth: dict, resume_text: str) -> dict:
    lines = [line.strip() for line in resume_text.splitlines()]

    def trim(anchor: str, *dates: str | None) -> list[str | None]:
        """Cut ISO dates to the precision of the first date line after `anchor`."""
        start = lines.index(anchor)
        printed = next(line for line in lines[start + 1 :] if YEAR.search(line))
        length = 7 if MONTH.search(printed) else 4
        return [date[:length] if date else None for date in dates]

    education = []
    for item in truth["educations"]:
        start, end = trim(
            f"{item['degree']} in {item['programme']}", item["date_from"], item["date_to"]
        )
        education.append(
            {
                "institution": item["name"],
                "degree": item["degree"],
                "field": item["programme"],
                "start_date": start,
                "end_date": end,
            }
        )
    experience = []
    for item in truth["experiences"]:
        start, end = trim(
            f"{item['job']} — {item['company_name']}", item["date_from"], item["date_to"]
        )
        experience.append(
            {
                "company": item["company_name"],
                "title": item["job"],
                "start_date": start,
                "end_date": end,
                "is_current": end is None,
                "description": item["description"],
            }
        )
    fields = {
        "name": f"{truth['first_name']} {truth['last_name']}",
        "email": truth["email"],
        "phone": truth["phone"],
        "education": education,
        "experience": experience,
        "skills": [skill["skill_name"] for skill in truth["skills"]],
        # The source also has a role per project, but the resumes do not print it.
        "projects": [
            {
                "name": item["title"],
                "description": item["summary"],
                "technologies": item["used_technologies"],
            }
            for item in truth["projects"] or []
        ],
        # `certificate_programme` is a track name, not an issuer.
        "certifications": [
            {
                "name": item["certificate_name"],
                "date": trim(item["certificate_name"], item["issuing_date"])[0],
            }
            for item in truth["certificates"] or []
        ],
    }
    return ResumeFields.model_validate(fields).model_dump()


def fetch_rows() -> dict[str, dict]:
    query = urllib.parse.urlencode(
        {
            "dataset": DATASET,
            "config": "default",
            "split": "validation",
            "offset": 0,
            "length": 75,
        }
    )
    url = f"https://datasets-server.huggingface.co/rows?{query}"
    with urllib.request.urlopen(url, timeout=90) as response:
        rows = [row["row"] for row in json.load(response)["rows"]]
    return {row["sample_id"]: row for row in rows}


def main() -> None:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    rows = fetch_rows()
    for resume_id, sample_id in CHOSEN.items():
        row = rows[sample_id]
        label = convert_labels(json.loads(row["ground_truth"]), row["resume_text"])
        (ORIGINALS / f"{resume_id}.txt").write_text(row["resume_text"], encoding="utf-8")
        (ORIGINALS / f"{resume_id}.label.json").write_text(
            json.dumps(label, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        for number, image in enumerate(row["images"], 1):
            with urllib.request.urlopen(image["src"], timeout=60) as response:
                (ORIGINALS / f"{resume_id}_p{number}.jpg").write_bytes(response.read())
        print(resume_id, sample_id, row["template_id"], f"{len(row['images'])} page(s)")


if __name__ == "__main__":
    main()
