"""Fictional people behind the generated resumes: `data/personas/<resume_id>.yaml`."""

from pathlib import Path

import yaml

from ris.schema import ResumeFields

PERSONA_DIR = Path("data/personas")


def load_personas(folder: Path = PERSONA_DIR) -> dict[str, dict]:
    return {
        path.stem: yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.yaml"))
    }


def label_from_persona(persona: dict) -> dict:
    """Draft label: the persona's schema fields, exactly as the templates print them."""

    def pick(item: dict, *names: str) -> dict:
        return {name: item[name] for name in names if name in item}

    def prose(item: dict) -> str | None:
        return "\n".join(item["bullets"]) if item.get("bullets") else item.get("description")

    fields = {
        **pick(persona, "name", "email", "phone"),
        "education": [
            pick(e, "institution", "degree", "field", "start_date", "end_date", "gpa")
            for e in persona.get("education", [])
        ],
        "experience": [
            pick(e, "company", "title", "start_date", "end_date", "is_current")
            | {"description": prose(e)}
            for e in persona.get("experience", [])
        ],
        "skills": [s for group in persona.get("skills", {}).values() for s in group],
        "projects": [
            pick(p, "name", "role", "technologies", "start_date", "end_date")
            | {"description": prose(p)}
            for p in persona.get("projects", [])
        ],
        "certifications": [
            pick(c, "name", "issuer", "date") for c in persona.get("certifications", [])
        ],
    }
    return ResumeFields.model_validate(fields).model_dump()
