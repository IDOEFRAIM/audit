"""Comparaison de versions de balance (V1/V2) et feuilles de travail périmées : valeurs calculées à la main."""

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_analysis_api import load as load_any
from tests.test_audit import journal, load, mission, run
from tests.test_audit_mission import bal_csv

D = Decimal

N1 = [("101000", 0, 1000, 0, 0, 0, 1000), ("521000", 1000, 0, 0, 0, 1000, 0)]
# V1 de la balance N (équilibrée : 1 550 / 1 550)
V1 = [
    ("101000", 0, 1000, 0, 0, 0, 1000),
    ("521000", 900, 0, 500, 200, 1300, 0),
    ("601000", 0, 0, 200, 0, 200, 0),
    ("701000", 0, 0, 0, 550, 0, 550),
    ("411000", 0, 0, 50, 0, 50, 0),
]
# V2 : 521000 1 300 → 1 250 ; 701000 −550 → −580 ; 411000 supprimé ; 622000 créé (130). Équilibrée : 1 580 / 1 580.
V2 = [
    ("101000", 0, 1000, 0, 0, 0, 1000),
    ("521000", 900, 0, 500, 250, 1250, 0),
    ("601000", 0, 0, 200, 0, 200, 0),
    ("701000", 0, 0, 0, 580, 0, 580),
    ("622000", 0, 0, 130, 0, 130, 0),
]


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def base(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}"


def setup(client: TestClient, org: str, imp: Importer) -> tuple[str, str]:
    load_any(imp, "trial_balance", "n1.csv", bal_csv("2023-12", N1))
    n_id = load_any(imp, "trial_balance", "n.csv", bal_csv("2024-12", V1))
    j = journal(
        [
            ("P1", "2024-03-01", "601000", "200", "", "achat"),
            ("P1", "2024-03-01", "521000", "", "200", "achat"),
            ("P2", "2024-06-01", "521000", "500", "", "vente"),
            ("P2", "2024-06-01", "701000", "", "500", "vente"),
        ]
    )
    staged, opts, _ = imp.run("journal", "j.csv", j)
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    return mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100"), n_id


def replace_balance(imp: Importer, n_id: str, rows: list[tuple[int | str, ...]] = V2) -> None:
    staged, opts, rep = imp.run(
        "trial_balance",
        "n_v2.csv",
        bal_csv("2024-12", rows),
        mode="replace",
        replaces_batch_id=n_id,  # type: ignore[arg-type]
    )
    assert rep["can_commit"], rep
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200


def conclude(client: TestClient, org: str, aid: str, wid: str) -> None:
    r = client.post(
        f"{base(org, aid)}/workpapers/{wid}/reviews",
        json={"status": "explained", "text": "Revue effectuée.", "reviewer": "A. Auditeur"},
    )
    assert r.status_code == 201, r.text


def sheets(client: TestClient, org: str, aid: str) -> dict[str, dict[str, Any]]:
    return {w["id"]: w for w in client.get(f"{base(org, aid)}/workpapers").json()}


def test_balance_diff_v1_v2(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    replace_balance(imp, n_id)
    d = client.get(f"{base(org, aid)}/versions/compare").json()  # version précédente → version courante
    assert d["status"] == "completed" and d["period"] == "2024-12"
    rows = {r["account"]: r for r in d["accounts"]}
    assert set(rows) == {"521000", "701000", "411000", "622000"}  # 101000 et 601000 inchangés : absents
    assert (
        rows["521000"]["status"] == "changed"
        and (rows["521000"]["old_closing"], rows["521000"]["new_closing"]) == ("1300.0000", "1250.0000")
        and D(rows["521000"]["delta"]) == D(-50)
    )
    assert rows["701000"]["status"] == "changed" and D(rows["701000"]["delta"]) == D(-30)
    assert rows["411000"]["status"] == "removed" and rows["411000"]["new_closing"] is None
    assert D(rows["411000"]["delta"]) == D(-50)  # supprimé : 50 → 0
    assert rows["622000"]["status"] == "created" and D(rows["622000"]["delta"]) == D(130)
    s = d["summary"]
    assert (s["created"], s["removed"], s["changed"], s["unchanged"], s["modified_total"]) == (1, 1, 2, 2, 4)
    assert D(s["net_delta"]) == 0  # deux balances équilibrées : la somme des écarts est nulle
    assert D(s["absolute_delta"]) == D(260)
    # seuil de travail 100 : seul le compte créé (130) le dépasse ; tri par écart absolu décroissant
    assert d["working_threshold"] == "100.0000" and s["over_threshold"] == 1
    assert d["accounts"][0]["account"] == "622000" and rows["622000"]["over_threshold"] is True
    # résultat = produits − charges : V1 = 550 − 200 = 350 ; V2 = 580 − 200 − 130 = 250 → −100
    imp_res = s["result_impact"]
    assert (imp_res["old_result"], imp_res["new_result"]) == ("350.0000", "250.0000") and D(
        imp_res["value"]
    ) == D(-100)
    # les imports en cause sont listés (version précédente et nouvelle : le fichier de balance a changé)
    assert d["imports"]["identical"] is False and d["from_version"]["number"] + 1 == d["to_version"]["number"]
    # période absente des versions : insuffisant, jamais un tableau vide trompeur
    none = client.get(f"{base(org, aid)}/versions/compare", params={"period": "1999-01"}).json()
    assert none["status"] == "insufficient" and "2024-12" in none["available_periods"]


def test_compare_needs_two_versions(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    r = client.get(f"{base(org, aid)}/versions/compare").json()
    assert r["status"] == "unavailable" and "Une seule version" in r["reason"]
    vs = client.get(f"{base(org, aid)}/versions").json()
    assert len(vs["versions"]) == 1 and vs["current_id"] == vs["versions"][0]["id"]
    same = client.get(
        f"{base(org, aid)}/versions/compare", params={"from_id": vs["current_id"], "to_id": vs["current_id"]}
    ).json()
    assert same["status"] == "unavailable" and "identiques" in same["reason"]


def test_stale_sheets_block_only_when_impacted(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    test_w = run(client, org, aid, "above_materiality")  # feuille de journal
    lead_w = client.post(f"{b}/lead-schedule/freeze", json={"created_by": "A"}).json()  # feuille de balance
    conclude(client, org, aid, test_w["id"])
    conclude(client, org, aid, lead_w["id"])
    assert all(s["impact"]["state"] == "current" for s in sheets(client, org, aid).values())
    assert not any("antérieure" in x for x in client.get(f"{b}/dashboard").json()["blockers"])

    replace_balance(imp, n_id)  # seule la balance change : le journal est identique
    s = sheets(client, org, aid)
    assert s[test_w["id"]]["stale"] is True and s[test_w["id"]]["impact"]["state"] == "unaffected"
    assert "identiques" in s[test_w["id"]]["impact"]["reasons"][0]
    assert s[lead_w["id"]]["impact"]["state"] == "impacted"
    reason = " ".join(s[lead_w["id"]]["impact"]["reasons"])
    assert "balance 2024-12" in reason and "411000" in reason and "622000" in reason
    blockers = client.get(f"{b}/dashboard").json()["blockers"]
    assert not any(
        test_w["title"] in x for x in blockers
    )  # la feuille de journal non impactée ne bloque plus
    assert any(lead_w["title"] in x and "antérieure" in x and "411000" in x for x in blockers)
    refused = client.post(
        f"{b}/close", json={"closed_by": "A. Auditeur", "conclusion": "Conclusion de test."}
    )
    assert refused.status_code == 409 and "antérieure" in refused.json()["error"]["message"]

    # on refait la feuille maîtresse sur la version courante : l'ancienne est remplacée, reste consultable
    lead2 = client.post(f"{b}/lead-schedule/freeze", json={"created_by": "A"}).json()
    s = sheets(client, org, aid)
    assert (
        s[lead_w["id"]]["impact"]["state"] == "superseded"
        and s[lead_w["id"]]["impact"]["superseded_by"] == lead2["id"]
    )
    assert (
        s[lead_w["id"]]["result"]["period_n"] == "2024-12"
    )  # l'ancienne feuille reste intacte et consultable
    blockers = client.get(f"{b}/dashboard").json()["blockers"]
    assert any(
        f"{lead2['title']} : sans conclusion" in x for x in blockers
    )  # la nouvelle feuille doit conclure
    assert not any("antérieure" in x for x in blockers)  # l'ancienne ne bloque plus
    conclude(client, org, aid, lead2["id"])
    assert not any(x.startswith(lead2["title"]) for x in client.get(f"{b}/dashboard").json()["blockers"])


def test_journal_change_impacts_tests_and_rerun_supersedes(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    w = run(client, org, aid, "above_materiality")
    conclude(client, org, aid, w["id"])
    load(
        imp,
        [("P100", "2024-03-09", "601000", "1", "", "n"), ("P100", "2024-03-09", "401000", "", "1", "n")],
        "j2.csv",
        mode="complete",
    )
    s = sheets(client, org, aid)[w["id"]]
    assert s["impact"]["state"] == "impacted" and "601000" in " ".join(s["impact"]["reasons"])
    assert any(w["title"] in x and "antérieure" in x for x in client.get(f"{b}/dashboard").json()["blockers"])
    # même test, mêmes paramètres, sur la version courante : l'ancienne feuille est remplacée
    w2 = run(client, org, aid, "above_materiality")
    s = sheets(client, org, aid)
    assert s[w["id"]]["impact"]["state"] == "superseded" and s[w2["id"]]["impact"]["state"] == "current"
    assert not any("antérieure" in x for x in client.get(f"{b}/dashboard").json()["blockers"])
    # un test de paramètres différents ne remplace pas l'ancien : la feuille impactée reste bloquante
    w3 = run(client, org, aid, "round_amounts", round_base=1000)
    assert sheets(client, org, aid)[w3["id"]]["impact"]["state"] == "current"
    load(
        imp,
        [("P101", "2024-04-09", "601000", "2", "", "n"), ("P101", "2024-04-09", "401000", "", "2", "n")],
        "j3.csv",
        mode="complete",
    )
    conclude(client, org, aid, w3["id"])
    s = sheets(client, org, aid)
    assert s[w3["id"]]["impact"]["state"] == "impacted"
    run(client, org, aid, "above_materiality")  # rejouer un AUTRE test ne remplace pas round_amounts
    assert sheets(client, org, aid)[w3["id"]]["impact"]["state"] == "impacted"
    assert any(w3["title"] in x for x in client.get(f"{b}/dashboard").json()["blockers"])
