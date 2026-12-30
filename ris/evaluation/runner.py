"""Run the whole system on the labeled resumes and questions, and write every metric to one file.

Each split goes through the same functions as `extract`, `index` and `ask`, in a folder of its own.
What the error analysis needs (extracted records, answers, search results) stays in that folder.
"""

import json
import logging
import shutil
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

from ris.answer import AnswerTrace, answer_file
from ris.config import BASELINE, PipelineConfig
from ris.embed import Embedder
from ris.evaluation.ie import score_ie
from ris.evaluation.qa import (
    VERDICTS,
    answer_scores,
    citation_scores,
    judge_agreement,
    judge_answer,
    refusal_rates,
)
from ris.evaluation.retrieval import retrieval_scores
from ris.extract import extract_dir
from ris.index import build_index, load_index
from ris.llm import LLMClient, Meter
from ris.schema import Resume

log = logging.getLogger(__name__)

# Each variant changes one setting of the baseline; `rerank_full_text` changes one of `full_text`.
# The variants of the first round (docs/experiments.md) were measured at commit d82fb9b
FULL_TEXT = replace(BASELINE, candidates="filtered_full_text")
VARIANTS: dict[str, PipelineConfig] = {
    "baseline": BASELINE,
    "full_text": FULL_TEXT,
    "rerank_full_text": replace(FULL_TEXT, rerank=True),
    "cite_entries": replace(BASELINE, citing="entries"),
    "tesseract": replace(BASELINE, vision="tesseract"),
}
# Years of experience are counted up to this month, so the answers do not change with the calendar
TODAY = "December 2026"
GROUPS = ("type", "layout", "language")


def run_eval(
    labels_dir: Path,
    output: Path,
    llm: LLMClient,
    make_embedder: Callable[[str], Embedder],
    work_dir: Path,
    jd: str | None,
    models: Mapping[str, str],
    workers: int = 4,
) -> dict:
    """The test split is left out until `test_locked` is true in splits.json. A question that fails
    counts as wrong. When the judge fails there is no fair score, so nothing is written."""
    info = _read_json(labels_dir / "splits.json")
    labels = _read_json(labels_dir / "ie_gold.json")
    questions = _read_questions(labels_dir / "qa_gold.jsonl")
    human = _read_human_grades(labels_dir / "judge_human.jsonl")
    splits = ["dev", "test"] if info["test_locked"] else ["dev"]
    if not info["test_locked"]:
        log.warning("the test split is not locked yet, so only dev is measured")

    metrics = {
        "test_locked": info["test_locked"],
        "today": TODAY,
        "models": dict(models),
        "variants": {name: asdict(cfg) for name, cfg in VARIANTS.items()},
        "judge_check": _check_judge(human, llm, workers),
        "splits": {},
    }
    for split in splits:
        about = {i: item for i, item in info["resumes"].items() if item["split"] == split}
        gold = {i: labels[i] for i in about}
        asked = {q["id"]: q for q in questions if q["split"] == split}
        resumes_dir = labels_dir.resolve().parent / "data" / "resumes" / split
        _require_files(resumes_dir, set(about))
        metrics["splits"][split] = {}
        for name, cfg in VARIANTS.items():
            log.info("measuring %s on %s", name, split)
            folder = work_dir / split / name
            shutil.rmtree(folder, ignore_errors=True)
            records, traces = _run_system(
                resumes_dir, asked, folder, llm, cfg, make_embedder(cfg.embedding), jd, workers
            )
            verdicts, judge_cost = _judge(asked, traces, llm, workers)
            _write_details(folder / "details.jsonl", asked, traces, verdicts)
            metrics["splits"][split][name] = _scores(
                about, gold, asked, records, traces, verdicts, judge_cost
            )
    metrics = _rounded(metrics)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metrics


def _run_system(
    resumes_dir: Path,
    asked: dict[str, dict],
    folder: Path,
    llm: LLMClient,
    cfg: PipelineConfig,
    embedder: Embedder,
    jd: str | None,
    workers: int,
) -> tuple[dict[str, Resume], dict[str, AnswerTrace]]:
    extracted = folder / "extracted"
    extract_dir(resumes_dir, extracted, llm, cfg, workers)
    records = {
        path.stem: Resume.model_validate_json(path.read_bytes())
        for path in sorted(extracted.glob("*.json"))
    }
    build_index(extracted, folder / "index", llm, cfg, embedder, workers)
    index = load_index(folder / "index", embedder)

    # The system gets the questions only, never the expected answers
    questions = folder / "questions.jsonl"
    _write_lines(questions, [{"id": q["id"], "question": q["question"]} for q in asked.values()])
    traces = answer_file(questions, folder / "answers.jsonl", index, llm, cfg, jd, TODAY, workers)
    return records, {trace.answer["id"]: trace for trace in traces}


def _judge(
    asked: dict[str, dict], traces: dict[str, AnswerTrace], llm: LLMClient, workers: int
) -> tuple[dict[str, str], float]:
    """A verdict for each question, or `error` when the system gave no answer."""

    def judge(question_id: str) -> tuple[str, float]:
        if traces[question_id].error:
            return "error", 0.0
        label = asked[question_id]
        meter = Meter(llm)
        answer = traces[question_id].answer["answer"]
        verdict = judge_answer(label["question"], label["expected_answer"], answer, meter)
        return verdict, meter.cost_usd

    with ThreadPoolExecutor(workers) as pool:
        judged = dict(zip(asked, pool.map(judge, asked), strict=True))
    return {q: verdict for q, (verdict, _) in judged.items()}, sum(c for _, c in judged.values())


def _check_judge(human: list[dict], llm: LLMClient, workers: int) -> dict | None:
    """How often the judge agrees with a person on the same recorded answers."""
    if not human:
        return None
    with ThreadPoolExecutor(workers) as pool:
        verdicts = pool.map(
            lambda g: judge_answer(g["question"], g["expected_answer"], g["answer"], llm), human
        )
        judge = dict(zip([g["id"] for g in human], verdicts, strict=True))
    person = {g["id"]: g["verdict"] for g in human}
    return judge_agreement(judge, person) | {
        "disagreements": {
            q: {"human": person[q], "judge": judge[q]} for q in person if person[q] != judge[q]
        }
    }


def _scores(
    about: dict[str, dict],
    gold: dict[str, dict],
    asked: dict[str, dict],
    records: dict[str, Resume],
    traces: dict[str, AnswerTrace],
    verdicts: dict[str, str],
    judge_cost: float,
) -> dict:
    answers = {q: None if trace.error else trace.answer for q, trace in traces.items()}
    pages = {resume_id: record.source.pages for resume_id, record in records.items()}
    extraction_costs = [record.meta.cost_usd for record in records.values()]
    question_costs = [trace.cost_usd for trace in traces.values()]
    return {
        "extraction": _extraction_scores(about, gold, records),
        "retrieval": retrieval_scores(
            {q: [(h.chunk.resume_id, h.chunk.page) for h in t.hits] for q, t in traces.items()},
            {q: trace.context for q, trace in traces.items()},
            asked,
        ),
        "answers": _answer_scores(asked, verdicts),
        "citations": citation_scores(answers, asked, pages),
        "refusals": refusal_rates(answers, asked),
        "cost_usd": {
            "per_resume": sum(extraction_costs) / len(extraction_costs),
            "per_question": sum(question_costs) / len(question_costs),
            "system": sum(extraction_costs) + sum(question_costs),
            "judge": judge_cost,
        },
        "seconds": {
            "per_resume": _spread([record.meta.latency_s for record in records.values()]),
            "per_question": _spread([trace.latency_s for trace in traces.values()]),
        },
        "verdicts": verdicts,
    }


def _extraction_scores(
    about: dict[str, dict], gold: dict[str, dict], records: dict[str, Resume]
) -> dict:
    predicted = {resume_id: record.model_dump(mode="json") for resume_id, record in records.items()}
    scores = {"n": len(gold)} | score_ie(gold, predicted)
    scores["errors"] = sum(bool(record.meta.errors) for record in records.values())
    scores["by"] = {}
    for group in GROUPS:
        scores["by"][group] = {}
        for value in dict.fromkeys(item[group] for item in about.values()):
            part = {i: gold[i] for i, item in about.items() if item[group] == value}
            result = score_ie(part, predicted)
            scores["by"][group][value] = {
                "n": len(part),
                "f1": result["micro"]["f1"],
                "mean_resume_f1": result["mean_resume_f1"],
            }
    return scores


def _answer_scores(asked: dict[str, dict], verdicts: dict[str, str]) -> dict:
    judged = {q: verdict for q, verdict in verdicts.items() if verdict != "error"}
    types = dict.fromkeys(label["type"] for label in asked.values())
    return answer_scores(judged, asked) | {
        "by_type": {
            kind: answer_scores(judged, {q: x for q, x in asked.items() if x["type"] == kind})
            for kind in types
        }
    }


def _write_details(
    path: Path, asked: dict[str, dict], traces: dict[str, AnswerTrace], verdicts: dict[str, str]
) -> None:
    _write_lines(
        path,
        [
            label
            | traces[q].answer
            | {
                "verdict": verdicts[q],
                "error": traces[q].error,
                "plan": asdict(traces[q].plan) if traces[q].plan else None,
                "search": [(hit.chunk.resume_id, hit.chunk.page) for hit in traces[q].hits],
                "context": traces[q].context,
                "labeled_answerable": label["answerable"],
            }
            for q, label in asked.items()
        ],
    )


def _require_files(folder: Path, resume_ids: set[str]) -> None:
    missing = resume_ids - {path.stem for path in folder.glob("*.*")}
    if missing:
        raise FileNotFoundError(f"no file in {folder} for {', '.join(sorted(missing))}")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_questions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


def _read_human_grades(path: Path) -> list[dict]:
    """Answers graded by a person. Those without a verdict are not graded yet."""
    grades = [g for g in _read_questions(path) if g["verdict"]] if path.exists() else []
    for grade in grades:
        if grade["verdict"] not in VERDICTS:
            raise ValueError(f"{path.name}: {grade['id']} has verdict {grade['verdict']!r}")
    return grades


def _write_lines(path: Path, items: list[dict]) -> None:
    text = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items)
    path.write_text(text, encoding="utf-8")


def _spread(values: list[float]) -> dict:
    return {"mean": sum(values) / len(values), "max": max(values)}


def _rounded(value):
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    return round(value, 4) if isinstance(value, float) else value
