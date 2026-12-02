from datetime import date
from decimal import Decimal

import pytest

from app.imports.parsing import parse_amount, parse_date


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1234.56", "1234.56"),
        ("1 234,56", "1234.56"),
        ("1 234,56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("1 180 000,00", "1180000.00"),
        ("1.234.567", "1234567"),
        ("(123,45)", "-123.45"),
        ("-12", "-12"),
        ("0,500", "0.500"),
        ("0", "0"),
    ],
)
def test_parse_amount_valid(raw: str, expected: str) -> None:
    assert parse_amount(raw) == Decimal(expected)


def test_parse_amount_empty_is_none_not_zero() -> None:
    assert parse_amount("") is None
    assert parse_amount("  ") is None


@pytest.mark.parametrize(
    "raw", ["abc", "12a", "1,234", "1.234", "1,2,3", "--5", "1.2.3,4", "NaN", "€12", ".5", "5."]
)
def test_parse_amount_invalid_or_ambiguous(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_amount(raw)


def test_parse_amount_precision() -> None:
    assert parse_amount("0,1") + parse_amount("0,2") == Decimal("0.3000")  # type: ignore[operator]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2024-01-05", date(2024, 1, 5)),
        ("05/01/2024", date(2024, 1, 5)),
        ("05-01-2024", date(2024, 1, 5)),
        ("05.01.2024", date(2024, 1, 5)),
        ("2024-01-05T00:00:00", date(2024, 1, 5)),
    ],
)
def test_parse_date_valid(raw: str, expected: date) -> None:
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["", "2024-13-01", "31/02/2024", "hier", "5/1/24"])
def test_parse_date_invalid(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_date(raw)
