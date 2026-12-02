"""Emplois et ressources (variation de bilan). Valeurs attendues calculées ici, avec Decimal, sans le moteur.
Données fictives. Aucun appel LLM."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.diagnostic import funds
from app.diagnostic.models import BalanceReading
from tests.conftest import Importer
from tests.test_analysis_api import load
from tests.test_balance_diagnostic import (
    FULL,
    REF23,
    REF24,
    bal_rows,
    classify,
    csv,
    diag,
    org,  # noqa: F401, F811  (fixture)
    two_years,
)

D = Decimal


def flow(d: dict) -> dict:  # type: ignore[type-arg]
    (f,) = d["balance"]["funds"]
    return f  # type: ignore[no-any-return]


def line(f: dict, key: str) -> dict:  # type: ignore[type-arg]
    return next(x for x in f["lines"] if x["key"] == key)


def test_reference_flow_is_exact_and_reconciled(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    two_years(imp, REF23, REF24)
    classify(client, org)
    f = flow(diag(client, org))
    # variations calculées à la main : actif +hausse = emploi ; passif +hausse = ressource
    expected = {
        "equity": ("use", D(1_000_000)),
        "stocks": ("use", D(200_000)),
        "operating_receivables": ("use", D(100_000)),
        "treasury_assets": ("resource", D(800_000)),
        "operating_payables": ("resource", D(200_000)),
        "short_term_financial_debt": ("resource", D(300_000)),
        "long_term_financial_debt": ("neutral", D(0)),
        "fixed_assets_net": ("neutral", D(0)),
    }
    for k, (kind, amt) in expected.items():
        assert line(f, k)["kind"] == kind and D(line(f, k)["amount"]) == amt, k
    assert D(f["total_uses"]) == D(1_300_000) == D(f["total_resources"])
    assert f["reconciled"] is True and f["consecutive"] is False  # clôtures annuelles
    assert "pas pourquoi" in f["limits"] and "interne ou externe" in f["limits"]
    # structure des ressources 2024-12 : capitaux 4 M sur 10 M ; emprunts LT 3 M ; immobilisations 5,5 M sur 10 M
    assert D(f["shares_b"]["equity"]) == D(40) and D(f["shares_b"]["long_term_financial_debt"]) == D(30)
    assert D(f["shares_b"]["fixed_assets_net"]) == D(55)
    assert D(f["shares_a"]["equity"]) == (D(5_000_000) / D(10_500_000) * 100).quantize(
        D("0.0001")
    )  # 5 M sur 10,5 M


def test_partial_classification_gives_lines_without_totals(
    client: TestClient, org: str, imp: Importer  # noqa: F811
) -> None:
    two_years(imp, REF23, REF24)
    part = {"equity": ["10"], "fixed_assets_net": ["24", "28"], "confirmed_by": "Test"}
    assert classify(client, org, part).status_code == 200
    f = flow(diag(client, org))
    assert {x["key"] for x in f["lines"]} == {"equity", "fixed_assets_net"}
    assert f["total_uses"] is None and f["total_resources"] is None and f["reconciled"] is None
    assert any("non renseignées" in n for n in f["notes"])  # jamais de total inventé


def test_result_is_split_when_both_balances_contain_it(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    pl = [("701000", -1_500_000), ("601000", 500_000)]  # résultat 1 M
    a = bal_rows("2023-12", **dict(REF23, eq=4_000_000), extra=pl)
    b = bal_rows("2024-12", **dict(REF24, eq=2_500_000), extra=[("701000", -2_000_000), ("601000", 500_000)])
    load(imp, "trial_balance", "b1.csv", csv("2023-12", a))
    load(imp, "trial_balance", "b2.csv", csv("2024-12", b))
    classify(client, org)
    f = flow(diag(client, org))
    # capitaux hors résultat : 2,5 M − 4 M = −1,5 M (emploi) ; résultat : 1,5 M − 1 M = +0,5 M (ressource)
    assert line(f, "equity_other")["kind"] == "use" and D(line(f, "equity_other")["amount"]) == D(1_500_000)
    assert line(f, "result")["kind"] == "resource" and D(line(f, "result")["amount"]) == D(500_000)
    assert "equity" not in {x["key"] for x in f["lines"]}


def test_mixed_presentation_keeps_result_inside_equity(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    b = bal_rows("2024-12", **dict(REF24, eq=3_000_000), extra=[("701000", -1_500_000), ("601000", 500_000)])
    load(imp, "trial_balance", "b1.csv", csv("2023-12", bal_rows("2023-12", **REF23)))
    load(imp, "trial_balance", "b2.csv", csv("2024-12", b))
    classify(client, org)
    f = flow(diag(client, org))
    assert "equity" in {x["key"] for x in f["lines"]} and "result" not in {x["key"] for x in f["lines"]}
    assert any("avant/après affectation" in n for n in f["notes"])
    assert D(f["total_uses"]) == D(f["total_resources"])


def test_unreconciled_when_identity_gap_non_zero(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    # un compte de bilan non classé casse le rapprochement : pas de totaux
    a = bal_rows("2023-12", **REF23)
    b = bal_rows("2024-12", **dict(REF24, ta=800_000), extra=[("271000", 100_000)])
    load(imp, "trial_balance", "b1.csv", csv("2023-12", a))
    load(imp, "trial_balance", "b2.csv", csv("2024-12", b))
    classify(client, org)
    f = flow(diag(client, org))
    assert f["total_uses"] is None and f["reconciled"] is None
    assert any("non nul" in n for n in f["notes"])


def test_single_period_has_no_flow(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    load(imp, "trial_balance", "b.csv", csv("2024-12", bal_rows("2024-12", **REF24)))
    classify(client, org)
    assert diag(client, org)["balance"]["funds"] == []


def test_non_consecutive_periods_are_flagged() -> None:
    def reading(p: str, eq: int, ta: int) -> BalanceReading:
        am = {k: D(0) for k in FULL if k != "confirmed_by"}
        am["equity"], am["treasury_assets"] = D(eq), D(ta)
        return BalanceReading(period=p, usable=True, amounts=am, identity_gap=D(0))

    f = funds.funds_flow(reading("2022-12", 10, 10), reading("2024-12", 12, 12), consecutive=False)
    assert f.reconciled is True and any("non consécutives" in n for n in f.notes)
    assert f.total_uses == f.total_resources == D(2)


def test_report_includes_the_funds_table(client: TestClient, org: str, imp: Importer) -> None:  # noqa: F811
    from io import BytesIO

    from pypdf import PdfReader

    two_years(imp, REF23, REF24)
    classify(client, org)
    r = diag(client, org)
    assert r["run_id"]
    base = f"/api/organizations/{org}"
    draft = client.post(f"{base}/report-drafts", json={"diagnostic_run_ids": [r["run_id"]]}).json()
    fin = client.post(
        f"{base}/report-drafts/{draft['id']}/finalize", json={"expected_revision": draft["revision"]}
    ).json()
    pdf = client.get(f"{base}/reports/{fin['report_id']}/pdf").content
    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    assert "Emplois et ressources" in text and "2023-12" in text
    assert "Total emplois" in text and "réconcilié" in text
