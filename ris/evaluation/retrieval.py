"""Retrieval metrics over (resume, page) pairs, best result first.

`recall@k` is normalized: the relevant pages among the first k, divided by how many could fit there.
Questions need one to five pages, so plain recall would punish a perfect ranking at a small k.
`recall@3` is the main number; it was chosen before any search had run.
"""

from collections.abc import Mapping, Sequence

Page = tuple[str, int]
CUTOFFS = (1, 3, 5, 10)


def normalized_recall(ranked: Sequence[Page], relevant: set[Page], k: int) -> float:
    _require(relevant)
    return len(set(_distinct(ranked)[:k]) & relevant) / min(k, len(relevant))


def mrr(ranked: Sequence[Page], relevant: set[Page]) -> float:
    """1 / rank of the first relevant page, or 0. The mean over questions is the MRR."""
    _require(relevant)
    for rank, page in enumerate(_distinct(ranked), 1):
        if page in relevant:
            return 1 / rank
    return 0.0


def context_recall(context: Sequence[Page], relevant: set[Page]) -> float:
    """Share of the relevant pages with a chunk in the prompt. Grows with the prompt size, so it
    shows what the model could know, not how good the ranking is."""
    _require(relevant)
    return len(set(context) & relevant) / len(relevant)


def retrieval_scores(
    ranked: Mapping[str, Sequence[Page]],
    context: Mapping[str, Sequence[Page]],
    gold: Mapping[str, dict],
) -> dict:
    """Means over the answerable questions, for all and for each question type. `ranked` is the
    search result, `context` the pages of the chunks sent to the model. A missing question found
    nothing."""
    answerable = {q: label for q, label in gold.items() if label["answerable"]}

    def means(questions: list[str]) -> dict:
        pairs = [(ranked.get(q) or [], source_pages(gold[q])) for q in questions]
        scores = {
            f"recall@{k}": [normalized_recall(found, pages, k) for found, pages in pairs]
            for k in CUTOFFS
        }
        scores["mrr"] = [mrr(found, pages) for found, pages in pairs]
        scores["context_recall"] = [
            context_recall(context.get(q) or [], source_pages(gold[q])) for q in questions
        ]
        return {"n": len(questions)} | {
            name: sum(values) / len(values) if values else None for name, values in scores.items()
        }

    types = dict.fromkeys(label["type"] for label in answerable.values())
    by_type = {
        kind: means([q for q, label in answerable.items() if label["type"] == kind])
        for kind in types
    }
    return means(list(answerable)) | {"by_type": by_type}


def source_pages(label: dict) -> set[Page]:
    return {(source["resume_id"], source["page"]) for source in label["sources"]}


def _distinct(ranked: Sequence[Page]) -> list[Page]:
    """Several chunks of one page take the place of the best one."""
    return list(dict.fromkeys(ranked))


def _require(relevant: set[Page]) -> None:
    if not relevant:
        raise ValueError("a question without source pages has no retrieval score")
