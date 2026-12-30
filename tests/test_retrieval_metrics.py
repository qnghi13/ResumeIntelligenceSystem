import pytest

from ris.evaluation.retrieval import mrr, recall_at_k, retrieval_scores

A1, A2, B1, C1 = ("cv_a", 1), ("cv_a", 2), ("cv_b", 1), ("cv_c", 1)


def test_one_of_two_pages_in_the_top_three():
    assert recall_at_k([B1, A1, C1, A2], {A1, A2}, 3) == 0.5


def test_recall_grows_with_k():
    ranked = [B1, A1, C1, A2]
    assert [recall_at_k(ranked, {A1, A2}, k) for k in (1, 2, 4, 10)] == [0, 0.5, 1, 1]


def test_right_resume_on_the_wrong_page_does_not_count():
    assert recall_at_k([A2], {A1}, 5) == 0


def test_two_chunks_of_one_page_take_one_place():
    assert recall_at_k([B1, B1, B1, A1], {A1}, 2) == 1
    assert mrr([B1, B1, A1], {A1}) == 0.5


def test_first_right_page_at_rank_two():
    assert mrr([B1, A1, A2], {A1, A2}) == 0.5


def test_right_page_never_found():
    assert mrr([B1], {A1}) == 0
    assert mrr([], {A1}) == 0


def test_question_without_sources_cannot_be_scored():
    with pytest.raises(ValueError):
        recall_at_k([A1], set(), 1)
    with pytest.raises(ValueError):
        mrr([A1], set())


def question(*sources, answerable=True):
    pages = [{"resume_id": resume_id, "page": page} for resume_id, page in sources]
    return {"answerable": answerable, "sources": pages}


def test_scores_average_answerable_questions_only():
    gold = {"q1": question(A1), "q2": question(B1), "q3": question(answerable=False)}
    scores = retrieval_scores({"q1": [A1], "q2": [A1, B1], "q3": [C1]}, gold)
    assert scores["n"] == 2
    assert (scores["recall@1"], scores["recall@3"], scores["mrr"]) == (0.5, 1, 0.75)
    assert set(scores) == {"n", "recall@1", "recall@3", "recall@5", "recall@10", "mrr"}


def test_question_that_failed_counts_as_nothing_found():
    scores = retrieval_scores({"q1": [A1]}, {"q1": question(A1), "q2": question(B1)})
    assert (scores["n"], scores["mrr"]) == (2, 0.5)


def test_no_answerable_question_has_no_score():
    scores = retrieval_scores({}, {"q": question(answerable=False)})
    assert (scores["n"], scores["mrr"], scores["recall@5"]) == (0, None, None)
