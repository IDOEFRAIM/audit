"""Signaux du journal : observation descriptive / signal inhabituel / anomalie potentielle ; pertinence qualitative sous le
seuil ; critères et données justificatives. Jeu DISTINCT de ceux ayant servi à concevoir les règles (cabinet de négoce fictif)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.qual_data import Dossier
from tests.test_planning import A, ok
from tests.test_planning_qualification import load


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def dossier() -> Dossier:
    ds = Dossier("signals", bs0={"411000": 50_000_000, "521000": 80_000_000, "401000": -30_000_000, "101000": -50_000_000},
                 pl1={"706000": -200_000_000, "622000": 60_000_000, "661000": 40_000_000, "681000": 5_000_000, "624000": 3_000_000})
    for m in range(1, 13):  # loyer rond, mensuel : régularité
        ds.add(f"LO-2024-{m:04d}", date(2024, m, 5) if date(2024, m, 5).weekday() < 5 else date(2024, m, 6), [("622000", 5_000_000), ("521000", -5_000_000)], "Loyer")
    for m in range(1, 13):  # honoraires non ronds
        ds.add(f"FA-2024-{m:04d}", date(2024, m, 12) if date(2024, m, 12).weekday() < 5 else date(2024, m, 14), [("411000", 17_345_123 + m * 1_117), ("706000", -(17_345_123 + m * 1_117))], "Honoraires")
    ds.add("RG-2024-0001", date(2024, 12, 30), [("521000", 17_000_000), ("411000", -17_000_000)], "Règlement client")
    ds.add("EX-2024-0001", date(2024, 7, 23), [("624000", 12_000_000), ("521000", -12_000_000)], "Frais")  # rond isolé
    ds.add("WK-2024-0001", date(2024, 3, 9), [("624000", 3_100_000), ("521000", -3_100_000)], "Frais du samedi")  # sous le seuil
    ds.add("WK-2024-0002", date(2024, 3, 10), [("624000", 8_800_000), ("521000", -8_800_000)], "Frais du dimanche")  # au-dessus
    ds.add("CL-2024-0001", date(2024, 12, 31), [("681000", 6_000_000), ("521000", -6_000_000)], "Dotation aux amortissements")
    ds.add("CL-2024-0002", date(2024, 12, 31), [("624000", 9_900_000), ("401000", -9_900_000)], "Divers")  # clôture sans libellé usuel
    return ds


def test_signal_levels_criteria_and_sub_threshold_observation(client: TestClient, org: str, imp: Importer) -> None:
    ds = dossier()
    _aid, b, _j = load(client, org, imp, ds)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    plan = {"benchmark": "manual", "benchmark_value": "300000000", "pct": "2", "justification": "Repère de test (fictif).", "decided_by": A}
    ok(client.put(f"{b}/materiality", json={"author": A, "plan": plan}))  # global 6 M ; travail 4,5 M ; négligeable 0,3 M
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    jt = {s["facts"]["test"]: s for s in a["signals"] if s["kind"] == "journal_test"}
    # montants ronds : le loyer mensuel est une régularité (observation), le rond isolé de 12 M est un signal inhabituel
    r = jt["round_amounts"]
    assert r["facts"]["recurring_groups"] and r["facts"]["non_recurring"] >= 1 and r["level"] == "unusual"
    assert any(x["amount"].startswith("12000000") for x in r["facts"]["evidence"])
    # fin de période : une écriture sans libellé usuel => signal inhabituel (pas une observation) ; compte les libellés usuels
    pe = jt["period_end"]
    assert pe["level"] == "unusual" and pe["facts"]["closing_like"] >= 1
    # week-end : le dimanche de 8,8 M est retenu ; le samedi de 3,1 M (sous le seuil de travail) fait l'objet d'UNE observation agrégée
    amounts = {x["amount"][:7] for x in jt["weekend_entries"]["facts"]["evidence"]}
    assert "8800000" in amounts and "3100000" not in amounts  # le samedi sous le seuil n'est pas dans la liste d'exceptions
    low = jt["weekend_entries_low"]
    assert low["level"] == "descriptive" and low["facts"]["exceptions"] >= 1 and "seuil de travail" in low["facts"]["criteria"]
    assert any(x["amount"].startswith("3100000") for x in low["facts"]["evidence"])
    # critères, limites et données justificatives présents sur chaque signal du journal
    for s in jt.values():
        assert s["facts"]["criteria"] and s["facts"]["limits"] and s["facts"]["evidence"]
    # une observation descriptive ne devient jamais un risque proposé
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    rp = next(p for p in run["proposals"] if p["kind"] == "risks")
    titles = " ".join(i["title"] for i in rp["payload"]["items"])
    assert "sous le seuil de travail" not in titles
    # pas de flot d'alertes : au plus quelques signaux de journal sur ce jeu
    assert len(jt) <= 6
