from datetime import date
from decimal import Decimal

from app.anomalies.rules import AnomalyConfig, EntryLine, detect_statistical

TODAY = date(2025, 1, 1)


def line(row: int, amount: str, account: str = "601000", d: date = date(2024, 1, 9)) -> EntryLine:
    return EntryLine(row, f"E{row}", d, account, Decimal(amount), Decimal(0))


def test_too_few_samples_no_statistical_alert() -> None:
    lines = [line(i, str(a)) for i, a in enumerate([10, 11, 9, 10, 1000], start=2)]
    alerts = detect_statistical(lines, AnomalyConfig(), "b", TODAY)
    assert not [a for a in alerts if a.kind == "atypical_amount"]


def test_zero_mad_gives_no_division_by_zero() -> None:
    lines = [line(i, "100") for i in range(2, 12)] + [line(12, "100000")]
    alerts = detect_statistical(lines, AnomalyConfig(), "b", TODAY)
    assert not [a for a in alerts if a.kind == "atypical_amount"]  # MAD = 0 : on ne conclut pas


def test_outlier_detected_with_exact_observed_values() -> None:
    amounts = ["100", "102", "98", "101", "99", "103", "97", "100", "100000"]
    lines = [line(i, a) for i, a in enumerate(amounts, start=2)]
    (a,) = [x for x in detect_statistical(lines, AnomalyConfig(), "b", TODAY) if x.kind == "atypical_amount"]
    assert a.source_rows == [10] and a.observed["median"] == "100" and a.observed["amount"] == "100000"
    assert a.severity == "medium" and "pas en soi une irrégularité" in a.description


def test_alert_ids_are_stable_and_batch_scoped() -> None:
    lines = [
        line(i, a)
        for i, a in enumerate(["100", "102", "98", "101", "99", "103", "97", "100", "5000"], start=2)
    ]
    a1 = detect_statistical(lines, AnomalyConfig(), "b1", TODAY)
    a2 = detect_statistical(lines, AnomalyConfig(), "b1", TODAY)
    a3 = detect_statistical(lines, AnomalyConfig(), "b2", TODAY)
    assert [x.id for x in a1] == [x.id for x in a2] and [x.id for x in a1] != [x.id for x in a3]


def test_forbidden_prefix_and_defaults() -> None:
    cfg = AnomalyConfig(forbidden_prefixes=["47"], flag_weekends=False, expected_side={})
    lines = [line(2, "10", "471000"), line(3, "10", "601000")]
    alerts = detect_statistical(lines, cfg, "b", TODAY)
    assert [a.rule for a in alerts] == ["forbidden_account_movement"] and alerts[0].source_rows == [2]


def test_empty_input() -> None:
    assert detect_statistical([], AnomalyConfig(), "b", TODAY) == []
