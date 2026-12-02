"""Grand livre d'un compte dans la mission d'audit : lecture seule, solde cumulé en Decimal, valeurs calculées à la main."""

from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit import load, mission


def test_ledger_running_balance_and_limits(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    url = f"/api/organizations/{org_id}/audits/{aid}/ledger"
    # 521000 : D 250 000 (P002, 15/01) ; C 1 000 000 (P001, 10/01) ; C 1 500 000 (P005, 31/01) ; C 7 000 x2 (12/01)
    r = client.get(url, params={"account": "521000"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "completed" and d["count"] == 5 and d["truncated"] is False
    assert [x["entry_date"] for x in d["lines"]] == [
        "2024-01-10",
        "2024-01-12",
        "2024-01-12",
        "2024-01-15",
        "2024-01-31",
    ]
    assert [x["balance"] for x in d["lines"]] == [
        "-1000000.0000",
        "-1007000.0000",
        "-1014000.0000",
        "-764000.0000",
        "-2264000.0000",
    ]
    assert (
        d["total_debit"] == "250000.0000"
        and d["total_credit"] == "2514000.0000"
        and d["balance"] == "-2264000.0000"
    )
    assert "ouverture" in d["limits"]
    # compte sans mouvement : liste vide, jamais une erreur ni un faux zéro caché
    empty = client.get(url, params={"account": "999999"}).json()
    assert empty["status"] == "completed" and empty["count"] == 0 and empty["lines"] == []
    assert client.get(url).status_code == 422  # le compte est obligatoire


def test_ledger_unavailable_without_journal(client: TestClient, org_id: str) -> None:
    aid = mission(client, org_id)
    d = client.get(f"/api/organizations/{org_id}/audits/{aid}/ledger", params={"account": "521000"}).json()
    assert d["status"] == "unavailable" and d["lines"] == [] and "Aucune donnée" in d["reason"]
