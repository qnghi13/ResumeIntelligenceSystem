"""Retrieval metrics over (resume, page) pairs, best result first."""

from collections.abc import Mapping, Sequence

Page = tuple[str, int]
CUTOFFS = (1, 3, 5, 10)


def recall_at_k(ranked: Sequence[Page], relevant: set[Page], k: int) -> float:
    """Share of the relevant pages among the first k different pages."""
    _require(relevant)
    return len(set(_distinct(ranked)[:k]) & relevant) / len(relevant)


def mrr(ranked: Sequence[Page], relevant: set[Page]) -> float:
    """1 / rank of the first relevant page, or 0. The mean over questions is the MRR."""
    _require(relevant)
    for rank, page in enumerate(_distinct(ranked), 1):
        if page in relevant:
            return 1 / rank
    return 0.0


def retrieval_scores(ranked: Mapping[str, Sequence[Page]], gold: Mapping[str, dict]) -> dict:
    """Means over the answerable questions. A question missing from `ranked` found nothing."""
    pairs = [
        (ranked.get(question_id) or [], source_pages(label))
        for question_id, label in gold.items()
        if label["answerable"]
    ]

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    recalls = {
        f"recall@{k}": mean([recall_at_k(found, relevant, k) for found, relevant in pairs])
        for k in CUTOFFS
    }
    return {
        "n": len(pairs),
        **recalls,
        "mrr": mean([mrr(found, relevant) for found, relevant in pairs]),
    }


def source_pages(label: dict) -> set[Page]:
    return {(source["resume_id"], source["page"]) for source in label["sources"]}


def _distinct(ranked: Sequence[Page]) -> list[Page]:
    """Several chunks of one page take the place of the best one."""
    return list(dict.fromkeys(ranked))


def _require(relevant: set[Page]) -> None:
    if not relevant:
        raise ValueError("a question without source pages has no retrieval score")
