"""Scénario du protocole d'évaluation (docs/evaluation-comptable.md) : les chiffres annoncés au comptable
sont vérifiés ici, jamais supposés. Données fictives : fixtures/evaluation/."""

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import FIXTURES, Importer

EV = FIXTURES / "evaluation"


def commit(imp: Importer, name: str, **extra: object) -> dict:  # type: ignore[type-arg]
    staged, opts, rep = imp.run("journal", name, (EV / name).read_bytes(), **extra)
    assert rep["can_commit"], rep
    r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
    assert r.status_code == 200, r.text
    return {"batch_id": staged["batch_id"], **r.json()}


def inv(client: TestClient, org: str, aggregate: str = "expenses") -> dict:  # type: ignore[type-arg]
    r = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": aggregate, "period_a": "2024-01", "period_b": "2024-02"},
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_protocol_scenario_figures(client: TestClient, org_id: str, imp: Importer) -> None:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    commit(imp, "journal_2024-01.csv")
    feb = commit(imp, "journal_2024-02.csv")
    assert feb["data_version"]["number"] == 2

    # S2 : investigation des charges (chiffres annoncés au protocole)
    r = inv(client, org_id)
    assert (Decimal(r["total_a"]), Decimal(r["total_b"]), Decimal(r["total_change"])) == (
        Decimal(3200000),
        Decimal(5550000),
        Decimal(2350000),
    )
    assert Decimal(r["total_change_pct"]) == Decimal("73.4375")
    contrib = {c["account_code"]: Decimal(c["delta"]) for c in r["contributions"]}
    assert contrib == {
        "601000": Decimal(1600000),
        "625000": Decimal(750000),
        "622000": Decimal(0),
        "661000": Decimal(0),
    }  # comptes inchangés : contribution nulle
    assert r["reconciliation"]["reconciled"] is True and r["data_version"]["number"] == 2
    run_v2 = r["run_id"]

    # S3 : correction de la facture A2 -> nouvelle version, ancienne analyse obsolète
    fixed = commit(
        imp,
        "journal_2024-02_corrige.csv",
        mode="correct",
        replaces_batch_id=feb["batch_id"],
        change_note="Facture A2 rectifiée",
    )
    assert fixed["data_version"]["number"] == 3
    run = client.get(f"/api/organizations/{org_id}/runs/{run_v2}").json()
    assert run["status"] == "obsolete"
    again = client.post(f"/api/organizations/{org_id}/runs/{run_v2}/recompute").json()
    assert again["status"] == "current" and again["data_version"]["number"] == 3
    res = again["result"]
    assert (Decimal(res["total_b"]), Decimal(res["total_change"])) == (Decimal(5150000), Decimal(1950000))
    assert Decimal(res["total_change_pct"]) == Decimal("60.9375")
    nonzero = {
        c["account_code"]: Decimal(c["delta"]) for c in res["contributions"] if Decimal(c["delta"]) != 0
    }
    assert nonzero == {"601000": Decimal(1200000), "625000": Decimal(750000)}
    # l'ancienne analyse reste telle qu'elle a été produite
    old = client.get(f"/api/organizations/{org_id}/runs/{run_v2}").json()
    assert Decimal(old["result"]["total_change"]) == Decimal(2350000)

    # S4 : rapport éditable sur la version courante
    d = client.post(
        f"/api/organizations/{org_id}/report-drafts", json={"investigation_run_ids": [again["id"]]}
    ).json()
    assert d["data_version"]["number"] == 3 and not d["stale"]
    assert any(s["kind"] == "investigation" for s in d["sections"])
