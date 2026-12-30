import pytest

from ris.evaluation.retrieval import (
    context_recall,
    mrr,
    normalized_recall,
    retrieval_scores,
)

A1, A2, B1, C1 = ("cv_a", 1), ("cv_a", 2), ("cv_b", 1), ("cv_c", 1)


def test_one_of_two_pages_in_the_top_three():
    assert normalized_recall([B1, A1, C1, A2], {A1, A2}, 3) == 0.5


def test_a_perfect_ranking_scores_one_at_every_k():
    relevant = {A1, A2, B1, C1, ("cv_d", 1)}
    assert [normalized_recall(sorted(relevant), relevant, k) for k in (1, 3, 5)] == [1, 1, 1]


def test_score_is_divided_by_what_fits_in_k():
    # Five pages are needed, three fit, two of those three are right
    relevant = {A1, A2, B1, ("cv_d", 1), ("cv_e", 1)}
    assert normalized_recall([A1, C1, A2, B1], relevant, 3) == pytest.approx(2 / 3)


def test_right_resume_on_the_wrong_page_does_not_count():
    assert normalized_recall([A2], {A1}, 5) == 0


def test_two_chunks_of_one_page_take_one_place():
    assert normalized_recall([B1, B1, B1, A1], {A1}, 2) == 1
    assert mrr([B1, B1, A1], {A1}) == 0.5


def test_first_right_page_at_rank_two():
    assert mrr([B1, A1, A2], {A1, A2}) == 0.5


def test_right_page_never_found():
    assert mrr([B1], {A1}) == 0
    assert mrr([], {A1}) == 0


def test_context_recall_counts_only_what_the_model_read():
    # The example of question d08: the sixth chunk is right but only five are sent
    chunks = [("cv_10", 1), ("cv_10", 1), ("cv_02", 1), ("cv_10", 2), ("cv_10", 1), ("cv_10", 3)]
    relevant = {("cv_02", 1), ("cv_10", 3)}
    assert context_recall(chunks[:5], relevant) == 0.5
    assert normalized_recall(chunks, relevant, 5) == 1
    assert context_recall(chunks, relevant) == 1


@pytest.mark.parametrize(
    "metric", [mrr, context_recall, lambda ranked, pages: normalized_recall(ranked, pages, 1)]
)
def test_question_without_sources_cannot_be_scored(metric):
    with pytest.raises(ValueError):
        metric([A1], set())


def question(*sources, answerable=True, kind="single"):
    pages = [{"resume_id": resume_id, "page": page} for resume_id, page in sources]
    return {"answerable": answerable, "type": kind, "sources": pages}


NAMES = {"n", "recall@1", "recall@3", "recall@5", "recall@10", "mrr", "context_recall"}


def test_scores_average_answerable_questions_only():
    gold = {"q1": question(A1), "q2": question(B1), "q3": question(answerable=False)}
    ranked = {"q1": [A1], "q2": [A1, B1], "q3": [C1]}
    scores = retrieval_scores(ranked, {"q1": [A1], "q2": [A1]}, gold)
    assert set(scores) == NAMES | {"by_type"}
    assert (scores["n"], scores["recall@1"], scores["recall@3"]) == (2, 0.5, 1)
    assert (scores["mrr"], scores["context_recall"]) == (0.75, 0.5)


def test_recall_at_ten_reaches_the_tenth_page():
    ranked = {"q": [(f"cv_{n}", 1) for n in range(9)] + [A1]}
    scores = retrieval_scores(ranked, {}, {"q": question(A1)})
    assert (scores["recall@5"], scores["recall@10"], scores["mrr"]) == (0, 1, 0.1)


def test_scores_are_split_by_question_type():
    gold = {"q1": question(A1), "q2": question(A1, B1, kind="multi")}
    ranked = {"q1": [A1], "q2": [C1, B1]}
    by_type = retrieval_scores(ranked, ranked, gold)["by_type"]
    assert set(by_type) == {"single", "multi"}
    assert set(by_type["single"]) == NAMES
    assert (by_type["single"]["n"], by_type["single"]["mrr"]) == (1, 1)
    assert (by_type["multi"]["n"], by_type["multi"]["mrr"]) == (1, 0.5)


def test_question_that_failed_counts_as_nothing_found():
    scores = retrieval_scores({"q1": [A1]}, {}, {"q1": question(A1), "q2": question(B1)})
    assert (scores["n"], scores["mrr"], scores["context_recall"]) == (2, 0.5, 0)


def test_no_answerable_question_has_no_score():
    scores = retrieval_scores({}, {}, {"q": question(answerable=False)})
    assert (scores["n"], scores["mrr"], scores["recall@5"], scores["by_type"]) == (
        0,
        None,
        None,
        {},
    )
