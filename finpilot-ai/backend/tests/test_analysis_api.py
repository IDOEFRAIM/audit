from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FIXTURES, Importer

J_HEADER = "entry_id,entry_date,account_code,debit,credit,currency\n"


def metric(res: dict, code: str, period: str) -> dict:  # type: ignore[type-arg]
    (m,) = [m for m in res["metrics"] if m["code"] == code and m["period"] == period]
    return m  # type: ignore[no-any-return]


def val(res: dict, code: str, period: str) -> Decimal:  # type: ignore[type-arg]
    v = metric(res, code, period)["value"]
    assert v is not None, metric(res, code, period)
    return Decimal(v)


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    r = client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "syscohada"})
    assert r.status_code == 200 and r.json()["chart_of_accounts"] == "SYSCOHADA"
    return org_id


def load(imp: Importer, kind: str, name: str, content: bytes) -> str:
    staged, opts, rep = imp.run(kind, name, content)
    assert rep["can_commit"], rep
    r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
    assert r.status_code == 200, r.text
    return str(staged["batch_id"])


def analysis(client: TestClient, org: str, **params: object) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/api/organizations/{org}/analysis", params=params)  # type: ignore[arg-type]
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


# ---------- referentiel ----------


def test_chart_must_be_chosen_explicitly(client: TestClient, org_id: str) -> None:
    r = client.get(f"/api/organizations/{org_id}/analysis")
    assert r.status_code == 422 and "Référentiel" in r.json()["error"]["message"]
    assert client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "PCG"}).status_code == 422


def test_no_data_is_explicit_not_zero(client: TestClient, org: str) -> None:
    res = analysis(client, org)
    assert res["no_data"] is True and res["metrics"] == [] and res["series"] == []


# ---------- journal : valeurs de reference ----------


def test_journal_reference_values(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    res = analysis(client, org)
    assert (
        res["source"] == "journal" and res["currency"] == "XOF" and res["periods"] == ["2024-01", "2024-02"]
    )

    assert val(res, "revenue", "2024-01") == Decimal("1000000")
    assert val(res, "expenses", "2024-01") == Decimal("400000")
    assert val(res, "result", "2024-01") == Decimal("600000")
    assert val(res, "net_margin_rate", "2024-01") == Decimal("60")
    assert val(res, "commercial_margin", "2024-01") == Decimal("600000")
    assert val(res, "commercial_margin_rate", "2024-01") == Decimal("60")

    # fevrier : comptes 6/7 presents dans le jeu de donnees, aucun mouvement => 0 justifie
    assert val(res, "revenue", "2024-02") == 0 and val(res, "expenses", "2024-02") == 0
    assert any("sans mouvement" in a for a in metric(res, "revenue", "2024-02")["assumptions"])
    # division par zero => donnees insuffisantes, jamais 0 ni infini
    for code in ("net_margin_rate", "commercial_margin_rate"):
        m = metric(res, code, "2024-02")
        assert m["value"] is None and m["status"] == "insufficient_data" and "zéro" in m["reason"]
    # Regression (defaut C) : une periode SANS mouvement n'est pas un zero confirme ; la
    # variation « -100 % » n'est donc PAS presentee comme une baisse reelle.
    for code in ("revenue_growth", "expenses_growth"):
        g = metric(res, code, "2024-02")
        assert g["value"] is None and g["status"] == "insufficient_data" and "sans mouvement" in g["reason"]
    assert any("zéro confirmé" in w for w in metric(res, "revenue", "2024-02")["warnings"])

    # traçabilite
    m = metric(res, "revenue", "2024-01")
    assert m["source_accounts"] == ["701000"] and m["formula"] and m["source_batches"]
    assert m["source_row_count"] == 5 and m["unit"] == "XOF"

    # bilan impossible depuis un journal seul
    for code in ("receivables", "payables", "treasury", "working_capital", "operating_wcr", "current_ratio"):
        m = metric(res, code, "global")
        assert m["value"] is None and "balance" in m["reason"]

    assert res["series"][0] == {
        "period": "2024-01",
        "revenue": "1000000.0000",
        "expenses": "400000.0000",
        "result": "600000.0000",
    }
    assert [(b["key"], Decimal(b["amount"]), Decimal(b["share_pct"])) for b in res["expense_breakdown"]] == [
        ("60", Decimal("400000"), Decimal("100"))
    ]
    assert res["expense_breakdown"][0]["label"] == "Achats et variations de stocks"
    tops = {(t["account_code"], t["kind"]): Decimal(t["amount"]) for t in res["top_accounts"]}
    assert tops == {("701000", "revenue"): Decimal("1000000"), ("601000", "expense"): Decimal("400000")}
    assert res["data_quality"]["batches"][0]["row_count"] == 7


def test_period_filters(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    assert analysis(client, org, period_from="2024-02")["periods"] == ["2024-02"]
    assert analysis(client, org, period_to="2024-01")["periods"] == ["2024-01"]
    assert analysis(client, org, year=2023)["no_data"] is True
    assert analysis(client, org, year=2024)["periods"] == ["2024-01", "2024-02"]


# ---------- balance : valeurs de reference ----------


def test_balance_reference_values(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "trial_balance", "b.csv", (FIXTURES / "balance_demo.csv").read_bytes())
    res = analysis(client, org)
    p = "2024-12"
    assert res["source"] == "trial_balance"
    assert val(res, "revenue", p) == Decimal("4000000")
    assert val(res, "expenses", p) == Decimal("4300000")
    assert val(res, "result", p) == Decimal("-300000")
    assert val(res, "net_margin_rate", p) == Decimal("-7.5")
    assert val(res, "receivables", p) == Decimal("900000")
    assert val(res, "payables", p) == Decimal("700000")
    assert val(res, "treasury", p) == Decimal("1400000")
    assert val(res, "working_capital", p) == Decimal("2200000")
    assert val(res, "operating_wcr", p) == Decimal("800000")
    # identite : FRNG - BFR = tresorerie
    assert val(res, "working_capital", p) - val(res, "operating_wcr", p) == val(res, "treasury", p)
    # ratio de liquidite : dettes a court terme non configurees => insuffisant
    m = metric(res, "current_ratio", p)
    assert m["value"] is None and "configuré" in m["reason"]
    # marge commerciale : 4 000 000 - 2 500 000 (variation de stocks absente => avertissement)
    assert val(res, "commercial_margin", p) == Decimal("1500000")
    assert metric(res, "commercial_margin", p)["warnings"]
    assert {b["key"] for b in res["expense_breakdown"]} == {"60", "66"}


def test_mapping_override_enables_liquidity_ratio(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "trial_balance", "b.csv", (FIXTURES / "balance_demo.csv").read_bytes())
    r = client.post(
        f"/api/organizations/{org}/analysis", json={"mapping": {"current_liabilities_prefixes": ["401"]}}
    )
    assert r.status_code == 200
    # (stocks 600 000 + clients 900 000 + tresorerie 1 400 000) / 700 000 = 4.142857...
    assert val(r.json(), "current_ratio", "2024-12") == Decimal("4.1429")
    assert metric(r.json(), "current_ratio", "2024-12")["unit"] == "ratio"


def test_unbalanced_balance_blocks_working_capital(client: TestClient, org: str, imp: Importer) -> None:
    text = (FIXTURES / "balance_demo.csv").read_text(encoding="utf-8")
    text = text.replace("521000;Banque;0;0;1400000;0;1400000;0", "521000;Banque;0;0;1400000;0;1300000;0")
    load(imp, "trial_balance", "b.csv", text.encode())
    res = analysis(client, org)
    m = metric(res, "working_capital", "2024-12")
    assert m["value"] is None and "déséquilibrée" in m["reason"]
    assert val(res, "treasury", "2024-12") == Decimal("1300000")  # les autres indicateurs restent calcules


def test_movement_only_balance_has_no_balance_sheet(client: TestClient, org: str, imp: Importer) -> None:
    content = (
        b"compte,mouvement debit,mouvement credit,periode,devise\n"
        b"601000,100,0,2024-01,XOF\n701000,0,300,2024-01,XOF\n"
    )
    load(imp, "trial_balance", "b.csv", content)
    res = analysis(client, org)
    assert val(res, "result", "2024-01") == Decimal("200")
    m = metric(res, "receivables", "2024-01")
    assert m["value"] is None and m["status"] == "insufficient_data"


def test_missing_class_7_is_insufficient_not_zero(client: TestClient, org: str, imp: Importer) -> None:
    content = (J_HEADER + "P1,2024-01-05,601000,50,,XOF\nP1,2024-01-05,401000,,50,XOF\n").encode()
    load(imp, "journal", "j.csv", content)
    res = analysis(client, org)
    m = metric(res, "revenue", "2024-01")
    assert m["value"] is None and "classe 7" in m["reason"]
    assert metric(res, "result", "2024-01")["value"] is None
    assert val(res, "expenses", "2024-01") == Decimal("50")


# ---------- devises ----------


def test_currencies_are_never_mixed(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "a.csv",
        (J_HEADER + "A1,2024-01-05,701000,,100,XOF\nA1,2024-01-05,521000,100,,XOF\n").encode(),
    )
    load(
        imp,
        "journal",
        "b.csv",
        (J_HEADER + "B1,2024-01-05,701000,,7,EUR\nB1,2024-01-05,521000,7,,EUR\n").encode(),
    )
    r = client.get(f"/api/organizations/{org}/analysis")
    assert r.status_code == 422 and r.json()["error"]["details"]["currencies"] == ["EUR", "XOF"]
    assert val(analysis(client, org, currency="xof"), "revenue", "2024-01") == Decimal("100")
    assert val(analysis(client, org, currency="EUR"), "revenue", "2024-01") == Decimal("7")
    assert client.get(f"/api/organizations/{org}/analysis", params={"currency": "USD"}).status_code == 404


# ---------- comparaison ----------

TWO_MONTHS = (
    J_HEADER + "M1,2024-01-10,701000,,1000,XOF\nM1,2024-01-10,601000,400,,XOF\n"
    "M1,2024-01-10,661000,100,,XOF\nM1,2024-01-10,521000,500,,XOF\n"
    "M2,2024-02-10,701000,,900,XOF\nM2,2024-02-10,601000,600,,XOF\n"
    "M2,2024-02-10,661000,100,,XOF\nM2,2024-02-10,521000,200,,XOF\n"
).encode()


def test_compare_periods_and_account_impacts(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", TWO_MONTHS)
    r = client.get(
        f"/api/organizations/{org}/analysis/compare", params={"period_a": "2024-01", "period_b": "2024-02"}
    )
    assert r.status_code == 200
    c = r.json()
    d = {x["name"]: x for x in c["deltas"]}
    assert (Decimal(d["result"]["value_a"]), Decimal(d["result"]["value_b"])) == (500, 200)
    assert Decimal(d["result"]["delta"]) == -300 and Decimal(d["result"]["delta_pct"]) == -60
    assert Decimal(d["revenue"]["delta_pct"]) == -10
    assert Decimal(d["expenses"]["delta_pct"]) == Decimal("40")  # 500 -> 700
    imp_ = [(i["account_code"], Decimal(i["impact_on_result"])) for i in c["account_impacts"]]
    assert imp_ == [("601000", Decimal("-200")), ("701000", Decimal("-100"))]  # 661000 inchange : absent
    assert sum(v for _, v in imp_) == Decimal(d["result"]["delta"])  # les impacts expliquent l'ecart
    assert c["formula"]


def test_compare_unknown_period_and_zero_reference(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    base = f"/api/organizations/{org}/analysis/compare"
    assert client.get(base, params={"period_a": "2024-01", "period_b": "2030-01"}).status_code == 404
    c = client.get(base, params={"period_a": "2024-02", "period_b": "2024-01"}).json()
    rev = next(x for x in c["deltas"] if x["name"] == "revenue")
    assert rev["status"] == "period_without_movement" and rev["delta_pct"] is None
    assert "sans mouvement" in rev["reason"] and "2024-02" in rev["reason"]


# ---------- anomalies statistiques ----------


def _anomaly_journal() -> bytes:
    lines = []
    amounts = [100, 102, 98, 101, 99, 103, 97, 100, 100000]
    for i, a in enumerate(amounts):
        lines += [f"A{i},2024-01-{8 + i:02d},601000,{a},,XOF", f"A{i},2024-01-{8 + i:02d},401000,,{a},XOF"]
    lines += ["W1,2024-01-06,601000,5,,XOF", "W1,2024-01-06,401000,,5,XOF"]  # samedi
    lines += ["F1,2099-01-02,601000,5,,XOF", "F1,2099-01-02,401000,,5,XOF"]  # futur
    lines += ["R1,2024-01-20,401000,5,,XOF", "R1,2024-01-20,601000,,5,XOF"]  # credit sur 6xx
    lines += ["V1,2024-02-12,601000,3000,,XOF", "V1,2024-02-12,401000,,3000,XOF"]  # variation mensuelle
    return (J_HEADER + "\n".join(lines) + "\n").encode()


def test_statistical_anomalies_trace_to_source_lines(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", _anomaly_journal())
    base = f"/api/organizations/{org}/anomalies"
    r = client.post(f"{base}/detect")
    assert r.status_code == 200 and r.json()["new_anomalies"] == r.json()["total_detected"] > 0

    items = client.get(base).json()
    kinds = {a["kind"] for a in items}
    assert {"atypical_amount", "period_variation", "unusual_date", "unexpected_movement"} <= kinds
    rules = {a["rule"] for a in items}
    assert {
        "robust_zscore_per_account",
        "month_over_month_variation",
        "weekend_entry_date",
        "future_entry_date",
        "movement_opposite_to_expected_side",
    } <= rules
    stat = [a for a in items if a["rule"] in rules - {"single_currency_per_import", "span_at_most_one_year"}]
    assert stat and all(a["status"] == "open" and a["source_rows"] for a in stat)
    # l'alerte d'import "periode > 1 an" porte sur le jeu entier : pas de ligne unique a citer
    assert any(a["rule"] == "span_at_most_one_year" and a["source_rows"] == [] for a in items)
    assert all(
        "pas en soi une irrégularité" in a["description"] for a in items if a["kind"] == "atypical_amount"
    )

    big = next(
        a
        for a in items
        if a["kind"] == "atypical_amount"
        and a["observed"]["amount"] == "100000.0000"
        and a["observed"]["account"] == "601000"
    )
    lines = client.get(f"{base}/{big['id']}/lines").json()
    assert len(lines) == 1 and lines[0]["debit"] == "100000.0000" and lines[0]["account_code"] == "601000"
    assert lines[0]["source_row"] == big["source_rows"][0]

    # idempotence + conservation du statut de traitement
    assert client.patch(f"{base}/{big['id']}", json={"status": "reviewed"}).json()["status"] == "reviewed"
    again = client.post(f"{base}/detect").json()
    assert again["new_anomalies"] == 0
    assert client.get(base, params={"status": "reviewed"}).json()[0]["id"] == big["id"]
    assert client.patch(f"{base}/{big['id']}", json={"status": "fraud"}).status_code == 422


def test_anomaly_thresholds_are_configurable(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", _anomaly_journal())
    cfg = {
        "zscore_threshold": "1000000",
        "flag_weekends": False,
        "flag_future_dates": False,
        "variation_pct": "100000",
        "expected_side": {},
    }
    r = client.post(f"/api/organizations/{org}/anomalies/detect", json=cfg)
    assert r.status_code == 200 and r.json()["total_detected"] == 0


def test_anomaly_isolation_between_orgs(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", _anomaly_journal())
    client.post(f"/api/organizations/{org}/anomalies/detect")
    a = client.get(f"/api/organizations/{org}/anomalies").json()[0]
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    assert client.get(f"/api/organizations/{other}/anomalies").json() == []
    assert client.get(f"/api/organizations/{other}/anomalies/{a['id']}/lines").status_code == 404
    assert (
        client.patch(
            f"/api/organizations/{other}/anomalies/{a['id']}", json={"status": "dismissed"}
        ).status_code
        == 404
    )
