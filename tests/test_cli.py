import json

import jsonschema
import pytest

from ris.schema import json_schema
from run import main


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("RIS_INDEX_DIR", str(tmp_path / "state" / "index"))


@pytest.fixture
def resumes(tmp_path):
    folder = tmp_path / "resumes"
    folder.mkdir()
    (folder / "an.pdf").write_bytes(b"%PDF-1.4 an")
    (folder / "binh.PNG").write_bytes(b"png binh")
    (folder / "notes.txt").write_text("not a resume")
    return folder


def write_questions(path, *questions):
    path.write_text("\n".join(json.dumps(q) for q in questions) + "\n", encoding="utf-8")
    return path


def test_extract_writes_one_valid_json_per_resume(resumes, tmp_path):
    out = tmp_path / "out"

    assert main(["extract", "--input", str(resumes), "--output", str(out)]) == 0

    assert sorted(p.name for p in out.iterdir()) == ["an.json", "binh.json"]
    for path in out.iterdir():
        jsonschema.validate(json.loads(path.read_text(encoding="utf-8")), json_schema())


def test_index_accepts_extracted_or_original_resumes(resumes, tmp_path):
    out = tmp_path / "out"
    main(["extract", "--input", str(resumes), "--output", str(out)])

    assert main(["index", "--input", str(out)]) == 0
    assert main(["index", "--input", str(resumes)]) == 0


def test_ask_outputs_exact_contract_keys(resumes, tmp_path):
    questions = write_questions(
        tmp_path / "q.jsonl",
        {"id": "q1", "question": "Who knows Python?"},
        {"id": "q2", "question": "An học trường nào?"},
    )
    answers = tmp_path / "answers.jsonl"
    main(["index", "--input", str(resumes)])

    assert main(["ask", "--questions", str(questions), "--output", str(answers)]) == 0

    lines = [json.loads(line) for line in answers.read_text(encoding="utf-8").splitlines()]
    assert [line["id"] for line in lines] == ["q1", "q2"]
    for line in lines:
        assert set(line) == {"id", "answer", "citations", "answerable"}


def test_eval_writes_metrics_file(tmp_path):
    labels = tmp_path / "labels"
    labels.mkdir()
    output = tmp_path / "metrics.json"

    assert main(["eval", "--labels", str(labels), "--output", str(output)]) == 0
    assert isinstance(json.loads(output.read_text(encoding="utf-8")), dict)


@pytest.mark.parametrize(
    "argv",
    [
        ["extract", "--input", "missing", "--output", "out"],
        ["index", "--input", "missing"],
        ["eval", "--labels", "missing", "--output", "m.json"],
        ["ask", "--questions", "missing.jsonl", "--output", "a.jsonl"],
    ],
)
def test_missing_input_returns_exit_code_2(argv, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    assert main(argv) == 2
    assert "missing" in capsys.readouterr().err
