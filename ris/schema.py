"""Data model of one extracted resume. `resume.schema.json` is generated from it."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "resume.schema.json"


class _Model(BaseModel):
    # We always write every key, so the schema marks fields with a default as required too.
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Education(_Model):
    institution: str | None = None
    degree: str | None = None
    field: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    gpa: str | None = None


class Experience(_Model):
    company: str | None = None
    title: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    description: str | None = None


class Project(_Model):
    name: str | None = None
    role: str | None = None
    description: str | None = None
    technologies: list[str] = []
    start_date: str | None = None
    end_date: str | None = None


class Certification(_Model):
    name: str | None = None
    issuer: str | None = None
    date: str | None = None


class PageText(_Model):
    page: int
    text: str
    method: Literal["native", "vision", "tesseract"]


class Source(_Model):
    """Where the record came from. Page text is kept so citations can be checked."""

    resume_id: str
    file: str
    sha256: str
    pages: list[PageText] = []


class Meta(_Model):
    languages: list[str] = []
    models: list[str] = []
    errors: list[str] = []  # why the record is empty
    warnings: list[str] = []  # values that need a second look
    cost_usd: float = 0.0
    latency_s: float = 0.0


class ResumeFields(_Model):
    """What is read from a resume. Dates are `YYYY-MM` or `YYYY`; missing is null or empty."""

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    education: list[Education] = []
    experience: list[Experience] = []
    skills: list[str] = []
    projects: list[Project] = []
    certifications: list[Certification] = []


class Resume(ResumeFields):
    source: Source
    meta: Meta = Meta()

    @classmethod
    def empty(cls, source: Source, error: str) -> "Resume":
        return cls(source=source, meta=Meta(errors=[error]))


def json_schema() -> dict:
    return Resume.model_json_schema(mode="serialization")


def extraction_schema() -> dict:
    """Schema sent to the LLM: resume fields only, without the `default` and `title` noise."""

    def clean(node, inside_properties=False):
        if isinstance(node, dict):
            return {
                key: clean(value, inside_properties=key in {"properties", "$defs"})
                for key, value in node.items()
                if inside_properties or key not in {"default", "title", "description"}
            }
        return [clean(item) for item in node] if isinstance(node, list) else node

    return clean(ResumeFields.model_json_schema(mode="serialization"))


if __name__ == "__main__":
    SCHEMA_PATH.write_text(
        json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
