import unicodedata

import pytest

from ris.grounding import find_quote
from ris.schema import PageText


def pages(*texts):
    return [PageText(page=n, text=text, method="native") for n, text in enumerate(texts, 1)]


CV = pages(
    "Backend Engineer at Lotus Ledger\nfrom 04/2019 to 03/2021",
    "Lập trình viên tại Công ty Sao Mai\nSkills: JavaScript, MySQL, C++",
)


def test_exact_quote_gives_its_page():
    match = find_quote("Công ty Sao Mai", CV)
    assert (match.page, match.score) == (2, 100)


def test_quote_may_cross_a_line_break_and_change_case():
    assert find_quote("lotus ledger from 04/2019", CV).page == 1


def test_find_quote_tolerates_ocr_noise_but_not_other_number():
    page = pages("Backend Enginear at Lotus Ledger since 2019")
    assert find_quote("Backend Engineer at Lotus Ledger since 2019", page).page == 1
    assert find_quote("Backend Engineer at Lotus Ledger since 2021", page) is None


def test_right_number_is_found_after_a_similar_phrase_with_another_number():
    page = pages("Senior software engineer 2019. Later: Senior softwere enginear 2021.")
    assert find_quote("Senior software engineer 2021", page).page == 1


def test_number_must_not_be_part_of_a_longer_number():
    assert find_quote("Saved 20 hours every month for the team",
                      pages("Saved 200 hours every month for the team")) is None  # fmt: skip


@pytest.mark.parametrize("quote", ["Java", "SQL"])
def test_part_of_a_word_is_not_a_quote(quote):
    assert find_quote(quote, CV) is None


def test_quote_ending_in_a_symbol():
    assert find_quote("C++", CV).page == 2


@pytest.mark.parametrize("quote", ["", "  ", "...", "Kubernetes administrator in Singapore"])
def test_no_match(quote):
    assert find_quote(quote, CV) is None


def test_decomposed_quote_and_typographic_signs():
    page = pages("• Nguyễn Văn An – the team’s lead")
    quote = unicodedata.normalize("NFD", "Nguyễn Văn An - the team's lead")
    assert find_quote(quote, page).score == 100


def test_best_page_wins():
    found = find_quote("Python developer at Riverstone Labs", pages(
        "Pythom developer at Riverstone Lab", "Python developer at Riverstone Labs"))  # fmt: skip
    assert found.page == 2
