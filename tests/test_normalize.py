import pytest

from ris.normalize import (
    fold,
    is_present_word,
    nfc,
    normalize_date,
    normalize_email,
    normalize_phone,
)


@pytest.mark.parametrize(
    "raw,want",
    [
        ("Tháng 3/2021", "2021-03"),
        ("Tháng 03 năm 2021", "2021-03"),
        ("T3/2021", "2021-03"),
        ("Thg 3, 2021", "2021-03"),
        ("03/2021", "2021-03"),
        ("3.2021", "2021-03"),
        ("2021-03", "2021-03"),
        ("2021-03-15", "2021-03"),
        ("Mar 2021", "2021-03"),
        ("Sept. 2021", "2021-09"),
        ("March 15, 2021", "2021-03"),
        ("15 March 2021", "2021-03"),
        ("2021", "2021"),
        ("Expected 2025", "2025"),
        ("15/03/2021", "2021-03"),
        ("Hiện tại", None),
        ("Present", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_date(raw, want):
    assert normalize_date(raw) == want


def test_us_day_order_is_used_when_the_middle_number_cannot_be_a_month():
    assert normalize_date("03/15/2021") == "2021-03"


def test_impossible_month_falls_back_to_the_year():
    assert normalize_date("13/2021") == "2021"


def test_date_range_is_not_one_date():
    assert normalize_date("2018 - 2022") is None
    assert normalize_date("03/2018 - 05/2022") is None


def test_decomposed_vietnamese_date():
    assert normalize_date("Tha\u0301ng 3/2021") == "2021-03"


@pytest.mark.parametrize(
    "raw",
    ["+84 912 345 678", "(+84) 912 345 678", "0084 912345678", "84912345678", "+84 (0)912345678"],
)
def test_phone_vn_prefix(raw):
    assert normalize_phone(raw) == normalize_phone("0912.345.678") == "0912345678"


def test_foreign_phone_keeps_its_digits():
    assert normalize_phone("+1 555-0100") == "15550100"
    assert normalize_phone("(841) 555-1234") == "8415551234"


@pytest.mark.parametrize("raw", [None, "", "N/A", "123"])
def test_phone_without_a_number(raw):
    assert normalize_phone(raw) is None


@pytest.mark.parametrize(
    "raw,want",
    [
        (" An.Nguyen@Example.com ", "an.nguyen@example.com"),
        ("mailto:an@example.com", "an@example.com"),
        ("an@example.com.", "an@example.com"),
        ("an at example", None),
        (None, None),
    ],
)
def test_normalize_email(raw, want):
    assert normalize_email(raw) == want


def test_nfd_equals_nfc():
    assert nfc("Nguye\u0302\u0303n") == "Nguyễn"


def test_fold():
    assert fold("Đặng Văn Ấn") == "dang van an"
    assert fold("Nguye\u0302\u0303n") == "nguyen"


@pytest.mark.parametrize("raw", ["Hiện tại", "hiện nay", "Nay", "PRESENT", "Current", "now."])
def test_present_word(raw):
    assert is_present_word(raw)


@pytest.mark.parametrize("raw", [None, "", "2021", "Presentation"])
def test_not_a_present_word(raw):
    assert not is_present_word(raw)
