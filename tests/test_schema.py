import json
from pathlib import Path

import jsonschema

from ris.schema import Resume, Source, extraction_schema, json_schema

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_KEYS = {
    "name",
    "email",
    "phone",
    "education",
    "experience",
    "skills",
    "projects",
    "certifications",
}


def test_schema_file_matches_models():
    committed = json.loads((ROOT / "resume.schema.json").read_text(encoding="utf-8"))
    assert committed == json_schema()


def test_schema_requires_every_key_of_the_assignment():
    assert set(json_schema()["required"]) >= REQUIRED_KEYS


def test_empty_resume_is_valid_and_records_the_error():
    source = Source(resume_id="broken", file="broken.pdf", sha256="0" * 64, pages=[])
    record = Resume.empty(source, "cannot open file").model_dump(mode="json")

    jsonschema.validate(record, json_schema())
    assert record["name"] is None
    assert record["skills"] == []
    assert record["meta"]["errors"] == ["cannot open file"]


def test_llm_schema_has_only_resume_fields():
    schema = extraction_schema()

    assert set(schema["properties"]) == REQUIRED_KEYS == set(schema["required"])
    assert "default" not in json.dumps(schema)
