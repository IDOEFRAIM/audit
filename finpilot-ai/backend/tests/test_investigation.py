"""Scenarios metier de l'enquete financiere (donnees synthetiques, deterministes, sans LLM).

Chaque scenario porte : donnees sources, resultat attendu, invariants verifies.
Invariants communs (`check_invariants`) :
  1. somme des contributions par compte == variation totale (reconciliation exacte) ;
  2. totaux == series du moteur d'analyse (memes chiffres que le tableau de bord) ;
  3. la somme de TOUTES les ecritures preuves d'un compte == sa contribution.
"""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FIXTURES, Importer
from tests.test_analysis_api import _anomaly_journal, load

HEADER = "entry_id,entry_date,account_code,account_label,debit,credit,currency\n"
CASH = "521000"


def exp(eid: str, day: str, acc: str, amt: int, ccy: str = "XOF") -> list[str]:
    """Charge : debit du compte 6x, credit banque (ecriture equilibree)."""
    return [f"{eid},{day},{acc},Libellé {acc},{amt},,{ccy}", f"{eid},{day},{CASH},Banque,,{amt},{ccy}"]


def rev(eid: str, day: str, acc: str, amt: int, ccy: str = "XOF") -> list[str]:
    """Produit : credit du compte 7x, debit banque."""
    return [f"{eid},{day},{acc},Libellé {acc},,{amt},{ccy}", f"{eid},{day},{CASH},Banque,{amt},,{ccy}"]


def csv(*groups: list[str]) -> bytes:
    return (HEADER + "\n".join(line for g in groups for line in g) + "\n").encode()


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def investigate(client: TestClient, org: str, aggregate: str, a: str, b: str, **kw: object) -> dict:  # type: ignore[type-arg]
    r = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": aggregate, "period_a": a, "period_b": b, **kw},
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def D(x: object) -> Decimal:
    return Decimal(str(x))


def check_invariants(client: TestClient, org: str, res: dict) -> None:  # type: ignore[type-arg]
    assert res["status"] == "completed", res
    rec = res["reconciliation"]
    assert rec["reconciled"] is True and D(rec["residual"]) == 0
    total = sum((D(c["delta"]) for c in res["contributions"]), Decimal(0)) + D(res["other_accounts_change"])
    assert total == D(res["total_change"]) == D(res["total_b"]) - D(res["total_a"])
    series = {p["period"]: p for p in client.get(f"/api/organizations/{org}/analysis").json()["series"]}
    field = {"expenses": "expenses", "revenue": "revenue", "result": "result"}[res["scope"]["aggregate"]]
    for period, key in ((res["scope"]["period_a"], "total_a"), (res["scope"]["period_b"], "total_b")):
        if (
            series[period][field] is not None
            and res["diagnostics"][0 if key == "total_a" else 1]["state"] != "no_movement"
        ):
            assert D(series[period][field]) == D(res[key]), (period, field)
    for ev in res["evidence"]:
        assert ev["matches_contribution"] is True
    assert res["sign_convention"] and res["missing_information"]
    # jamais de cause economique affirmee
    assert any(f["kind"] == "no_cause" for f in res["findings"])


# ---------- 1 & 2 : exercice beneficiaire / deficitaire ----------


def test_profitable_period(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            rev("R1", "2024-01-10", "701000", 1000),
            exp("E1", "2024-01-11", "601000", 400),
            rev("R2", "2024-02-10", "701000", 1200),
            exp("E2", "2024-02-11", "601000", 500),
        ),
    )
    res = investigate(client, org, "result", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert (D(res["total_a"]), D(res["total_b"]), D(res["total_change"])) == (600, 700, 100)
    by = {c["account_code"]: D(c["delta"]) for c in res["contributions"]}
    assert by == {"701000": 200, "601000": -100}  # produits +200, charges -100 => resultat +100
    assert res["variation_status"] == "defined" and D(res["total_change_pct"]) == D("16.6667")


def test_loss_period(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            rev("R1", "2024-01-10", "701000", 300),
            exp("E1", "2024-01-11", "601000", 500),
            rev("R2", "2024-02-10", "701000", 300),
            exp("E2", "2024-02-11", "601000", 800),
        ),
    )
    res = investigate(client, org, "result", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert (D(res["total_a"]), D(res["total_b"])) == (-200, -500)
    # reference negative : pourcentage calcule sur |A| (convention explicite dans la formule)
    assert D(res["total_change_pct"]) == D("-150")


# ---------- 3 : forte hausse des charges (+ compte nouveau) ----------


def expense_rise(imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            exp("E1", "2024-01-05", "601000", 400),
            exp("E2", "2024-01-06", "622000", 100),
            exp("E3", "2024-02-05", "601000", 900),
            exp("E4", "2024-02-06", "622000", 100),
            exp("E5", "2024-02-07", "661000", 300),
        ),
    )


def test_strong_expense_increase_decomposed_and_sourced(client: TestClient, org: str, imp: Importer) -> None:
    expense_rise(imp)
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert (D(res["total_a"]), D(res["total_b"]), D(res["total_change"])) == (500, 1300, 800)
    assert D(res["total_change_pct"]) == 160
    top = res["contributions"][0]
    assert (
        top["account_code"] == "601000"
        and D(top["delta"]) == 500
        and D(top["share_of_change_pct"]) == D("62.5")
    )
    new = next(c for c in res["contributions"] if c["account_code"] == "661000")
    assert new["scope"] == "only_b" and D(new["delta"]) == 300
    assert any(
        f["kind"] == "scope" and "661000" in f["text"] for f in res["findings"]
    )  # perimetre different signale
    assert any(f["kind"] == "concentration" for f in res["findings"])  # 62,5 % >= 50 %
    # preuves : les ecritures sources des comptes contributeurs
    ev = next(e for e in res["evidence"] if e["account_code"] == "601000" and e["period"] == "2024-02")
    assert ev["line_count"] == 1 and ev["lines"][0]["entry_id"] == "E3" and D(ev["total_effect"]) == 900
    assert ev["lines"][0]["source_row"] > 0 and ev["lines"][0]["batch_id"]
    assert res["data_basis"][0]["sha256"] and res["data_basis"][0]["original_name"] == "j.csv"
    # hypotheses toujours "non demontrees" et rattachees a un constat
    assert res["hypotheses"] and all(
        h["status"] == "non_demontree" and h["basis"] and h["verification"] for h in res["hypotheses"]
    )


def test_findings_never_cite_accounts_that_do_not_exist(client: TestClient, org: str, imp: Importer) -> None:
    """Regression defaut B : aucun « compte cite » sans compte reel dans les constats."""
    expense_rise(imp)
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    known = {c["account_code"] for c in res["contributions"]}
    for f in res["findings"]:
        assert set(f["accounts"]) <= known


# ---------- 4 : forte hausse du chiffre d'affaires ----------


def test_revenue_increase(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(rev("R1", "2024-01-10", "701000", 1000), rev("R2", "2024-02-10", "701000", 2500)),
    )
    res = investigate(client, org, "revenue", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert D(res["total_change"]) == 1500 and D(res["total_change_pct"]) == 150
    assert res["contributions"][0]["effect"] == "raises"


# ---------- 5 & 10 : baisse de marge / contributions contradictoires ----------


def test_margin_drop_with_offsetting_accounts(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            rev("R1", "2024-01-10", "701000", 1000),
            exp("E1", "2024-01-11", "601000", 500),
            rev("R2", "2024-02-10", "701000", 1100),
            exp("E2", "2024-02-11", "601000", 900),
        ),
    )
    res = investigate(client, org, "result", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert (D(res["total_a"]), D(res["total_b"])) == (500, 200)
    by = {c["account_code"]: (D(c["delta"]), c["effect"]) for c in res["contributions"]}
    assert by["701000"] == (100, "raises") and by["601000"] == (-400, "lowers")
    assert any(f["kind"] == "offset" for f in res["findings"])  # contributions de sens oppose signalees


# ---------- 6 & 9 : periode absente / comparaison impossible ----------


@pytest.mark.parametrize(
    ("a", "b", "needle"),
    [
        ("2024-01", "2024-03", "absente"),  # periode absente != periode a zero
        ("2024-01", "2024-01", "identiques"),
        ("2024", "2024-01", "granularité"),
    ],
)
def test_impossible_comparisons_are_explicit(
    client: TestClient, org: str, imp: Importer, a: str, b: str, needle: str
) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(exp("E1", "2024-01-05", "601000", 400), exp("E2", "2024-02-05", "601000", 100)),
    )
    res = investigate(client, org, "expenses", a, b)
    assert res["status"] == "impossible" and needle in res["impossible_reason"]
    assert res["total_a"] is None and res["total_change"] is None and res["contributions"] == []


def test_no_data_and_unconfigured_chart(client: TestClient, org: str, org_id: str) -> None:
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    assert res["status"] == "impossible" and "Aucune donnée" in res["impossible_reason"]
    other = client.post("/api/organizations", json={"name": "Sans référentiel"}).json()["id"]
    r = client.post(
        f"/api/organizations/{other}/investigations",
        json={"aggregate": "expenses", "period_a": "2024-01", "period_b": "2024-02"},
    )
    assert r.status_code == 422 and "Référentiel" in r.json()["error"]["message"]


# ---------- 8 : zero confirme ----------


def test_confirmed_zero_is_not_confused_with_no_movement(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            exp("E1", "2024-01-05", "601000", 100),
            exp("E2", "2024-02-05", "601000", 100),
            # extourne le meme mois : lignes presentes, total nul
            ["X1,2024-02-06,601000,Libellé 601000,,100,XOF", f"X1,2024-02-06,{CASH},Banque,100,,XOF"],
        ),
    )
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert [d["state"] for d in res["diagnostics"]] == ["ok", "confirmed_zero"]
    assert (
        res["variation_status"] == "defined" and D(res["total_change_pct"]) == -100
    )  # baisse reelle, confirmee
    assert any("zéro confirmé" in f["text"] for f in res["findings"])


# ---------- 12 (defaut C) : periode sans mouvement ----------


def test_period_without_movement_is_not_a_real_drop(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    res = investigate(client, org, "revenue", "2024-01", "2024-02")
    assert res["status"] == "completed"
    assert [d["state"] for d in res["diagnostics"]] == ["ok", "no_movement"]
    assert res["variation_status"] == "period_without_movement" and res["total_change_pct"] is None
    attention = [f for f in res["findings"] if f["kind"] == "data_state" and f["severity"] == "attention"]
    assert attention and "pas un zéro confirmé" in attention[0]["text"]
    assert "-100" not in " ".join(f["text"] for f in res["findings"])  # jamais de « -100 % » trompeur
    assert res["reconciliation"]["reconciled"] is True  # l'arithmetique reste exacte


# ---------- 7 & 13 : periode incomplete / ecritures desequilibrees ----------


def test_unbalanced_entries_mark_period_incomplete(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            exp("E1", "2024-01-05", "601000", 400),
            exp("E2", "2024-02-05", "601000", 600),
            ["U1,2024-02-09,601000,Libellé 601000,250,,XOF"],
        ),
    )  # piece partielle : pas de contrepartie
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    assert [d["state"] for d in res["diagnostics"]] == ["ok", "incomplete"]
    assert "déséquilibrée" in res["diagnostics"][1]["notes"][0]
    assert any(f["kind"] == "data_state" and "incomplète" in f["text"] for f in res["findings"])
    assert D(res["total_b"]) == 850 and res["reconciliation"]["reconciled"] is True


# ---------- 11 : montants atypiques relies aux ecritures ----------


def test_atypical_amount_anomaly_is_linked_to_the_investigation(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(imp, "journal", "j.csv", _anomaly_journal())
    client.post(f"/api/organizations/{org}/anomalies/detect")
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    kinds = {a["kind"] for a in res["related_anomalies"]}
    assert "atypical_amount" in kinds
    assert all(a["reason"] and a["source_rows"] is not None for a in res["related_anomalies"])
    assert any(f["kind"] == "anomaly" and "pas des preuves" in f["text"] for f in res["findings"])
    ev = next(e for e in res["evidence"] if e["account_code"] == "601000" and e["period"] == "2024-01")
    assert D(ev["lines"][0]["effect"]) == 100000 and ev["line_count"] > len(ev["lines"]) - 1


# ---------- 14 : devises ----------


def test_mixed_currency_requires_explicit_choice(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "xof.csv",
        csv(exp("E1", "2024-01-05", "601000", 400), exp("E2", "2024-02-05", "601000", 900)),
    )
    load(
        imp,
        "journal",
        "eur.csv",
        csv(exp("F1", "2024-01-05", "601000", 7, "EUR"), exp("F2", "2024-02-05", "601000", 9, "EUR")),
    )
    r = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": "expenses", "period_a": "2024-01", "period_b": "2024-02"},
    )
    assert r.status_code == 422 and "devises" in r.json()["error"]["message"].lower()
    eur = investigate(client, org, "expenses", "2024-01", "2024-02", currency="EUR")
    xof = investigate(client, org, "expenses", "2024-01", "2024-02", currency="XOF")
    assert (D(eur["total_change"]), eur["currency"]) == (2, "EUR")  # aucune conversion, aucun melange
    assert (D(xof["total_change"]), xof["currency"]) == (500, "XOF")


# ---------- balance (soldes de periode) ----------


def test_trial_balance_source(client: TestClient, org: str, imp: Importer) -> None:
    head = "Compte;Libellé;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise\n"
    rows = (
        "601000;Achats;100;0;100;0;2024-01;XOF\n701000;Ventes;0;300;0;300;2024-01;XOF\n"
        "601000;Achats;250;0;250;0;2024-02;XOF\n701000;Ventes;0;300;0;300;2024-02;XOF\n"
    )
    load(imp, "trial_balance", "b.csv", (head + rows).encode())
    res = investigate(client, org, "expenses", "2024-01", "2024-02")
    check_invariants(client, org, res)
    assert D(res["total_change"]) == 150
    ev = res["evidence"][0]
    assert ev["lines"][0]["entry_id"] is None and ev["lines"][0]["source_row"] > 0  # ligne de balance


def test_investigation_is_isolated_per_organization(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(exp("E1", "2024-01-05", "601000", 400), exp("E2", "2024-02-05", "601000", 900)),
    )
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    client.patch(f"/api/organizations/{other}", json={"chart_of_accounts": "SYSCOHADA"})
    res = investigate(client, other, "expenses", "2024-01", "2024-02")
    assert res["status"] == "impossible" and res["data_basis"] == []
    assert (
        client.post(
            f"/api/organizations/{'0' * 32}/investigations",
            json={"aggregate": "expenses", "period_a": "a", "period_b": "b"},
        ).status_code
        == 404
    )


def test_scope_validation_rejects_injection(client: TestClient, org: str) -> None:
    for bad in (
        {"aggregate": "DROP TABLE", "period_a": "2024-01", "period_b": "2024-02"},
        {"aggregate": "expenses", "period_a": "2024-01; --", "period_b": "2024-02"},
        {"aggregate": "expenses", "period_a": "2024-01", "period_b": "2024-02", "currency": "XOF1"},
    ):
        assert client.post(f"/api/organizations/{org}/investigations", json=bad).status_code == 422
