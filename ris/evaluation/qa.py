"""Metrics of the answers: correctness, citations and refusals.

`answers` maps a question id to its output line. A question that is missing, or None, hit a
technical error: it counts as wrong and never as a correct refusal.
"""

from collections import Counter
from collections.abc import Mapping
from typing import Literal, get_args

from ris import prompts
from ris.evaluation.retrieval import source_pages
from ris.grounding import find_quote
from ris.llm import LLMClient
from ris.schema import PageText

Verdict = Literal["correct", "partial", "incorrect"]
VERDICTS = get_args(Verdict)

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},  # first, so the verdict follows from it
        "verdict": {"type": "string", "enum": list(VERDICTS)},
    },
    "required": ["reason", "verdict"],
    "additionalProperties": False,
}


def _share(part: float, whole: int) -> float | None:
    return part / whole if whole else None


def citation_scores(
    answers: Mapping[str, dict | None],
    gold: Mapping[str, dict],
    pages: Mapping[str, list[PageText]],
) -> dict:
    """Over all `n` citations: `quote_found`, the quote is printed on the cited page, and
    `accuracy`, that page is also a labeled source. `source_recall` is the mean share of labeled
    pages that were cited correctly, so leaving citations out does not go unnoticed."""
    total = found = accurate = 0
    recalls = []
    for question_id, label in gold.items():
        sources = source_pages(label)
        cited = set()
        for citation in (answers.get(question_id) or {}).get("citations", []):
            place = (citation["resume_id"], citation["page"])
            page = [p for p in pages.get(place[0], []) if p.page == place[1]]
            total += 1
            if find_quote(citation["quote"], page):
                found += 1
                if place in sources:
                    accurate += 1
                    cited.add(place)
        if sources:
            recalls.append(len(cited) / len(sources))
    return {
        "n": total,
        "accuracy": _share(accurate, total),
        "quote_found": _share(found, total),
        "source_recall": _share(sum(recalls), len(recalls)),
    }


def refusal_rates(answers: Mapping[str, dict | None], gold: Mapping[str, dict]) -> dict:
    refused = {True: 0, False: 0}
    asked = {True: 0, False: 0}
    errors = 0
    for question_id, label in gold.items():
        asked[label["answerable"]] += 1
        answer = answers.get(question_id)
        if answer is None:
            errors += 1
        elif not answer["answerable"]:
            refused[label["answerable"]] += 1
    return {
        "correct_refusal": _share(refused[False], asked[False]),
        "false_refusal": _share(refused[True], asked[True]),
        "n_unanswerable": asked[False],
        "n_answerable": asked[True],
        "errors": errors,
    }


def judge_answer(question: str, expected: str, actual: str, llm: LLMClient) -> Verdict:
    result = llm.complete(
        "judge",
        prompts.JUDGE_SYSTEM,
        prompts.judge_user(question, expected, actual),
        schema=JUDGE_SCHEMA,
    )
    verdict = (result.data or {}).get("verdict")
    if verdict not in VERDICTS:
        raise ValueError(f"the judge gave no valid verdict: {result.text[:200]}")
    return verdict


def answer_scores(verdicts: Mapping[str, Verdict], gold: Mapping[str, dict]) -> dict:
    """Share of each verdict. A question without a verdict is incorrect."""
    counts = Counter(verdicts.get(question_id, "incorrect") for question_id in gold)
    return {"n": len(gold)} | {name: _share(counts[name], len(gold)) for name in VERDICTS}


def judge_agreement(judge: Mapping[str, Verdict], human: Mapping[str, Verdict]) -> dict:
    """Agreement on the questions both have judged. Kappa removes the agreement expected by
    chance, and is None when chance alone would explain everything."""
    shared = [question_id for question_id in human if question_id in judge]
    n = len(shared)
    if not n:
        return {"n": 0, "agreement": None, "kappa": None}
    agreement = sum(judge[q] == human[q] for q in shared) / n
    by_judge, by_human = Counter(judge[q] for q in shared), Counter(human[q] for q in shared)
    chance = sum(by_judge[name] * by_human[name] for name in VERDICTS) / n**2
    kappa = None if chance == 1 else (agreement - chance) / (1 - chance)
    return {"n": n, "agreement": agreement, "kappa": kappa}
