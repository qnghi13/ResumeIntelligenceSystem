import json
from dataclasses import asdict, replace

import pytest

import run
from ris.config import BASELINE, FINAL, Settings
from ris.evaluation import runner
from ris.evaluation.runner import VARIANTS, run_eval
from ris.llm import LLMResult, LLMUnavailable
from ris.schema import ResumeFields
from run import main
from tests.fakes import FakeEmbedder
from tests.pdfs import make_pdf

NAMES = {"cv_a": "Daniel Tran", "cv_b": "Margaret Lim", "cv_t": "Hoang Duc Long"}


class PipelineLLM:
    """Plays every model of the system. A resume is read correctly, a question is answered with the
    name in it, and the judge says `correct` unless told otherwise."""

    live_calls = replayed_calls = 0

    def __init__(self, verdicts=(), broken=()):
        self.verdicts = dict(verdicts)
        self.broken = broken
        self.seen = []

    def complete(self, role, system, user, images=(), schema=None):
        self.live_calls += 1
        self.seen.append(user)
        fields = schema["properties"]
        name = next((name for name in NAMES.values() if name in user), None)
        if any(text in user for text in self.broken):
            raise LLMUnavailable("down")
        if role == "judge":
            verdict = next((v for text, v in self.verdicts.items() if text in user), "correct")
            data = {"reason": "", "verdict": verdict}
        elif "kind" in fields:
            data = {"language": "en", "kind": "single", "resume_ids": [], "queries": []}
        elif "conditions" in fields:
            data = {"resume_ids": [], "everyone": False, "conditions": []}
        elif "answerable" in fields:
            asked = next(n for n in NAMES.values() if f"Where does {n} work" in user)
            resume_id = next(i for i, n in NAMES.items() if n == asked)
            quote = {"resume_id": resume_id, "quote": f"{asked} works at Lotus Ledger"}
            data = {"citations": [quote], "answer": "Lotus Ledger", "answerable": True}
        else:
            data = ResumeFields(name=name, skills=["Python"]).model_dump()
        return LLMResult(json.dumps(data), data, 0.01, 2.0, replayed=True, model=role)


def question(qid, split, resume_id):
    return {
        "id": qid, "split": split, "type": "single", "answerable": True,
        "question": f"Where does {NAMES[resume_id]} work?", "expected_answer": "SECRET",
        "sources": [{"resume_id": resume_id, "page": 1}],
    }  # fmt: skip


@pytest.fixture
def labels(tmp_path):
    about = {
        "cv_a": {"split": "dev", "type": "text_pdf", "layout": "designed", "language": "en"},
        "cv_b": {"split": "dev", "type": "scanned_pdf", "layout": "designed", "language": "vi"},
        "cv_t": {"split": "test", "type": "text_pdf", "layout": "designed", "language": "en"},
    }
    for resume_id, info in about.items():
        folder = tmp_path / "data/resumes" / info["split"]
        folder.mkdir(parents=True, exist_ok=True)
        text = f"{NAMES[resume_id]} works at Lotus Ledger. " * 3
        (folder / f"{resume_id}.pdf").write_bytes(make_pdf([(40, 700, text)]))
    gold = {i: ResumeFields(name=NAMES[i], skills=["Python"]).model_dump() for i in about}
    gold["cv_b"]["skills"] = ["Python", "SQL"]
    asked = [
        question("d01", "dev", "cv_a"),
        question("d02", "dev", "cv_b"),
        question("t01", "test", "cv_t"),
    ]
    folder = tmp_path / "labels"
    folder.mkdir()
    write_splits(folder, about, locked=False)
    (folder / "ie_gold.json").write_text(json.dumps(gold), encoding="utf-8")
    (folder / "qa_gold.jsonl").write_text("".join(json.dumps(q) + "\n" for q in asked))
    return folder


def write_splits(folder, about, locked):
    content = {"test_locked": locked, "resumes": about}
    (folder / "splits.json").write_text(json.dumps(content), encoding="utf-8")


@pytest.fixture(autouse=True)
def only_the_baseline(monkeypatch):
    monkeypatch.setattr(runner, "VARIANTS", {"baseline": BASELINE})


@pytest.fixture
def evaluate(labels, tmp_path):
    def evaluate(llm=None):
        return run_eval(
            labels, tmp_path / "metrics.json", llm or PipelineLLM(), lambda name: FakeEmbedder(),
            tmp_path / "state/eval", jd=None, models={},
        )  # fmt: skip

    return evaluate


def test_every_metric_of_the_baseline_is_written(evaluate, tmp_path):
    metrics = evaluate()

    assert json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8")) == metrics
    assert list(metrics["splits"]["dev"]) == ["baseline"]
    scores = metrics["splits"]["dev"]["baseline"]
    assert scores["extraction"]["micro"]["f1"] == pytest.approx(8 / 9, abs=1e-4)
    assert scores["retrieval"]["mrr"] == 1
    assert scores["answers"]["correct"] == 1
    assert scores["citations"]["accuracy"] == 1
    assert scores["refusals"]["false_refusal"] == 0
    assert scores["verdicts"] == {"d01": "correct", "d02": "correct"}


def test_every_variant_changes_one_thing():
    def changed(name, base):
        return {k for k, v in asdict(VARIANTS[name]).items() if v != getattr(VARIANTS[base], k)}

    assert VARIANTS["baseline"] == BASELINE
    assert VARIANTS["full_text"] == FINAL  # what is handed in has been measured
    assert changed("full_text", "baseline") == {"candidates"}
    assert changed("rerank_full_text", "full_text") == {"rerank"}
    assert changed("cite_entries", "baseline") == {"citing"}
    assert changed("tesseract", "baseline") == {"vision"}


def test_every_variant_is_measured(evaluate, monkeypatch):
    monkeypatch.setattr(runner, "VARIANTS", VARIANTS)
    scores = evaluate()["splits"]["dev"]
    assert list(scores) == [
        "baseline", "full_text", "rerank_full_text", "cite_entries", "tesseract"
    ]  # fmt: skip
    assert all(variant["answers"]["correct"] == 1 for variant in scores.values())


def test_ie_breakdown_by_type_layout_language(evaluate):
    scores = evaluate()["splits"]["dev"]["baseline"]["extraction"]

    assert {name: list(groups) for name, groups in scores["by"].items()} == {
        "type": ["text_pdf", "scanned_pdf"],
        "layout": ["designed"],
        "language": ["en", "vi"],
    }
    assert scores["by"]["type"]["text_pdf"] == {"n": 1, "f1": 1, "mean_resume_f1": 1}
    assert scores["by"]["language"]["vi"]["f1"] == 0.8
    assert scores["by"]["layout"]["designed"]["n"] == 2


def test_test_split_refused_when_unlocked(evaluate):
    llm = PipelineLLM()
    metrics = evaluate(llm)

    assert metrics["test_locked"] is False
    assert list(metrics["splits"]) == ["dev"]
    assert not any(NAMES["cv_t"] in prompt for prompt in llm.seen)


def test_test_split_is_measured_once_locked(evaluate, labels):
    about = json.loads((labels / "splits.json").read_text())["resumes"]
    write_splits(labels, about, locked=True)

    metrics = evaluate()

    assert list(metrics["splits"]) == ["dev", "test"]
    assert metrics["splits"]["test"]["baseline"]["verdicts"] == {"t01": "correct"}


def graded(qid, answer, verdict):
    return {"id": qid, "question": "Who?", "expected_answer": "An", "answer": answer,
            "verdict": verdict}  # fmt: skip


def test_the_judge_is_compared_with_a_person(evaluate, labels):
    lines = [graded("t01", "An", "correct"), graded("t03", "Binh", "correct"),
             graded("t05", "Chi", None)]  # fmt: skip
    (labels / "judge_human.jsonl").write_text("\n".join(map(json.dumps, lines)) + "\n")

    check = evaluate(PipelineLLM({"Binh": "incorrect"}))["judge_check"]

    assert (check["n"], check["agreement"]) == (2, 0.5)  # t05 is not graded yet
    assert check["disagreements"] == {"t03": {"human": "correct", "judge": "incorrect"}}


def test_no_human_grades_means_no_judge_check(evaluate):
    assert evaluate()["judge_check"] is None


def test_an_unknown_human_grade_is_reported(evaluate, labels):
    (labels / "judge_human.jsonl").write_text(json.dumps(graded("t01", "An", "ok")) + "\n")
    with pytest.raises(ValueError, match="t01"):
        evaluate()


def test_expected_answers_reach_only_the_judge(evaluate):
    llm = PipelineLLM()
    evaluate(llm)

    assert all("<expected>" in prompt for prompt in llm.seen if "SECRET" in prompt)


def test_answers_are_scored_by_question_type_and_verdict(evaluate):
    scores = evaluate(PipelineLLM({"Margaret": "partial"}))["splits"]["dev"]["baseline"]

    assert scores["answers"]["correct"] == scores["answers"]["partial"] == 0.5
    assert scores["answers"]["by_type"] == {
        "single": {"n": 2, "correct": 0.5, "partial": 0.5, "incorrect": 0}
    }
    assert scores["verdicts"]["d02"] == "partial"


def test_a_technical_error_counts_as_wrong_and_is_not_judged(evaluate):
    llm = PipelineLLM(broken=["Where does Margaret Lim work"])
    scores = evaluate(llm)["splits"]["dev"]["baseline"]

    assert scores["verdicts"] == {"d01": "correct", "d02": "error"}
    assert scores["answers"]["incorrect"] == 0.5
    assert scores["refusals"]["errors"] == 1
    assert scores["refusals"]["false_refusal"] == 0
    assert sum("<expected>" in prompt for prompt in llm.seen) == 1


def test_a_failing_judge_stops_the_run_and_keeps_the_old_metrics(evaluate, tmp_path):
    (tmp_path / "metrics.json").write_text("old")

    with pytest.raises(LLMUnavailable):
        evaluate(PipelineLLM(broken=["<expected>"]))
    assert (tmp_path / "metrics.json").read_text() == "old"


def test_cost_and_time_do_not_shrink_when_answers_are_cached(evaluate):
    scores = evaluate()["splits"]["dev"]["baseline"]

    # One extraction call per resume and two calls per question: conditions and answer
    assert scores["cost_usd"] == {
        "per_resume": 0.01, "per_question": 0.02, "system": 0.06, "judge": 0.02
    }  # fmt: skip
    assert scores["seconds"]["per_question"] == {"mean": 4, "max": 4}
    assert 2 <= scores["seconds"]["per_resume"]["mean"] < 4


def test_details_for_the_error_analysis_are_kept_outside_the_metrics(evaluate, tmp_path):
    evaluate()

    lines = (tmp_path / "state/eval/dev/baseline/details.jsonl").read_text(encoding="utf-8")
    first = json.loads(lines.splitlines()[0])
    assert (first["id"], first["expected_answer"], first["verdict"]) == ("d01", "SECRET", "correct")
    assert first["answer"] == "Lotus Ledger"
    assert first["search"][0] == ["cv_a", 1]


def test_a_second_run_leaves_nothing_of_the_first(evaluate, labels, tmp_path):
    evaluate()
    about = json.loads((labels / "splits.json").read_text())["resumes"]
    del about["cv_b"]
    write_splits(labels, about, locked=False)
    (tmp_path / "data/resumes/dev/cv_b.pdf").unlink()
    kept = (labels / "qa_gold.jsonl").read_text().splitlines()
    (labels / "qa_gold.jsonl").write_text(kept[0] + "\n")

    scores = evaluate()["splits"]["dev"]["baseline"]

    assert scores["extraction"]["n"] == 1
    extracted = tmp_path / "state/eval/dev/baseline/extracted"
    assert [path.name for path in extracted.iterdir()] == ["cv_a.json"]


def test_a_missing_resume_file_is_reported(evaluate, tmp_path):
    (tmp_path / "data/resumes/dev/cv_b.pdf").unlink()

    with pytest.raises(FileNotFoundError, match="cv_b"):
        evaluate()


# The command


@pytest.fixture
def command(labels, tmp_path, monkeypatch):
    monkeypatch.setenv("RIS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("RIS_INDEX_DIR", str(tmp_path / "state/index"))
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "key")
    monkeypatch.setattr(run, "Embedder", lambda name: FakeEmbedder())
    clients = []

    def client(settings, record_dir=None):
        clients.append(record_dir)
        return PipelineLLM()

    monkeypatch.setattr(run, "LLMClient", client)
    argv = ["eval", "--labels", str(labels), "--output", str(tmp_path / "metrics.json")]
    return argv, clients


def test_eval_does_not_touch_user_index(command, tmp_path):
    index = tmp_path / "state/index/index.npz"
    index.parent.mkdir(parents=True)
    index.write_bytes(b"index of the user")

    assert main(command[0]) == 0
    assert index.read_bytes() == b"index of the user"


def test_eval_without_a_key_says_so(command, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY")

    assert main(command[0]) == 2
    assert "GROQ_API_KEY" in capsys.readouterr().err
    assert not (tmp_path / "metrics.json").exists()


def test_a_failing_judge_gives_exit_code_1_and_advice(command, tmp_path, monkeypatch, capsys):
    broken = PipelineLLM(broken=["<expected>"])
    monkeypatch.setattr(run, "LLMClient", lambda settings, record_dir=None: broken)

    assert main(command[0]) == 1
    assert "reuses finished answers" in capsys.readouterr().err
    assert not (tmp_path / "metrics.json").exists()


def test_fresh_ignores_cached_answers(command):
    argv, record_dirs = command

    main(argv)
    main([*argv, "--fresh"])

    assert record_dirs[0] is None
    assert record_dirs[1] is not None
    assert not record_dirs[1].exists()  # temporary


def test_eval_names_the_models_and_settings(command, tmp_path):
    main(command[0])

    metrics = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["models"] == Settings.load().models
    assert metrics["today"] == runner.TODAY
    assert metrics["variants"]["baseline"]["top_k"] == BASELINE.top_k
    assert replace(BASELINE, **metrics["variants"]["baseline"]) == BASELINE
