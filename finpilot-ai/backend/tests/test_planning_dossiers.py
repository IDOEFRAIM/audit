"""Priorité 8 : dossiers de qualification synthétiques DISTINCTS du jeu de développement (sans LLM).
B : entreprise de services (aucun stock) ; D : informations insuffisantes ; E : mission complexe à ressources limitées.
(A commercial et C industriel : voir test_planning_scenario.py ; F modification d'une planification validée : scénario C.)
Les scénarios impossibles doivent être identifiés comme impossibles, jamais rendus artificiellement faisables."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.planning import library as lib
from tests.conftest import Importer
from tests.test_analysis_api import load as load_any
from tests.test_audit import mission
from tests.test_audit_mission import bal_csv
from tests.test_planning import A, base, mk_auditor, ok


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


# Dossier B : cabinet de conseil (aucun stock) — équilibrée 12 700 / 12 700 ; N-1 10 460 / 10 460
B_N = [("411000", 0, 0, 0, 0, 3000, 0), ("661000", 0, 0, 0, 0, 5000, 0), ("521000", 0, 0, 0, 0, 2500, 0), ("622000", 0, 0, 0, 0, 700, 0),
       ("244000", 0, 0, 0, 0, 1500, 0), ("706000", 0, 0, 0, 0, 0, 9000), ("421000", 0, 0, 0, 0, 0, 800), ("401000", 0, 0, 0, 0, 0, 1200),
       ("101000", 0, 0, 0, 0, 0, 1700)]
B_N1 = [("411000", 0, 0, 0, 0, 2400, 0), ("661000", 0, 0, 0, 0, 4000, 0), ("521000", 0, 0, 0, 0, 2000, 0), ("622000", 0, 0, 0, 0, 560, 0),
        ("244000", 0, 0, 0, 0, 1500, 0), ("706000", 0, 0, 0, 0, 0, 7200), ("421000", 0, 0, 0, 0, 0, 640), ("401000", 0, 0, 0, 0, 0, 960),
        ("101000", 0, 0, 0, 0, 0, 1660)]


def _mission(client: TestClient, org: str, **kw: str) -> tuple[str, str]:
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="500", **kw)
    return aid, base(org, aid)


def test_dossier_b_services_company_without_stock(client: TestClient, org: str, imp: Importer) -> None:
    load_any(imp, "trial_balance", "b1.csv", bal_csv("2023-12", B_N1))
    load_any(imp, "trial_balance", "b.csv", bal_csv("2024-12", B_N))
    _aid, b = _mission(client, org)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    m = ok(client.get(f"{b}/mapping"))
    by = {c["key"]: c for c in m["cycles"]}
    assert by["inventory"]["accounts_count"] == 0 and by["payroll"]["accounts_count"] == 2  # 661, 421
    # le logiciel propose d'inclure les cycles qui ont des comptes ; il n'inclut PAS le cycle des stocks sans compte
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    cp = next(p for p in run["proposals"] if p["kind"] == "cycles")
    included = {i["key"] for i in cp["payload"]["items"] if i.get("suggested_status") == "included"}
    assert "sales" in included and "payroll" in included and "inventory" not in included
    for k in ("sales", "payroll", "purchases", "treasury", "fixed_assets"):
        ok(client.patch(f"{b}/cycles/{k}", json={"author": A, "status": "included"}))
    # produits de services : l'analyse chiffre les variations sans journal (indisponible, pas zéro)
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert any("journal" in u["reason"].lower() for u in a["unavailable"])
    s706 = next(s for s in a["signals"] if s["facts"].get("account") == "706000")
    assert Decimal(s706["facts"]["closing_n"]) == -9000 and Decimal(s706["facts"]["closing_n1"]) == -7200  # +25 % (lu en sens naturel)
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    cov = ok(client.get(f"{b}/coverage"))
    assert cov["totals"]["uncovered"] == 0 and cov["totals"]["partial"] == 0
    assert not any(t["template_key"] and t["template_key"].startswith("inventory:") for t in ok(client.get(f"{b}/tasks"))["tasks"])  # aucun travail de stock


def test_dossier_d_insufficient_information_is_explicit(client: TestClient, org: str, imp: Importer) -> None:
    load_any(imp, "trial_balance", "d.csv", bal_csv("2024-12", B_N))  # N seulement : ni N-1 ni journal
    _aid, b = _mission(client, org)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    ok(client.patch(f"{b}/cycles/sales", json={"author": A, "status": "included"}))
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    reasons = " ".join(u["reason"] for u in a["unavailable"]).lower()
    assert "n-1" in reasons or "balance" in reasons and "journal" in reasons  # motifs explicites, aucune valeur inventée
    assert all(s["kind"] != "journal_test" for s in a["signals"])  # aucun test d'écritures sans journal
    assert not any(s["kind"] == "account_variation" for s in a["signals"])  # aucune variation sans N-1
    v = ok(client.get(f"{b}/validation"))
    assert not v["can_validate"] and v["counts"]["error"] >= 1
    sc = ok(client.get(f"{b}/scope"))
    assert sc["missing"] and any("Raison sociale" in x for x in sc["missing"])  # fiche d'entité vide : signalée
    # le calendrier n'est pas proposé sans budget horaire : explication, pas un planning inventé
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    t = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test sans heures"}), 201)
    prop = ok(client.post(f"{b}/schedule/propose"))
    assert prop["feasible"] is False and "Budget horaire manquant" in " ".join(prop["reasons"]) and t["id"]


def test_dossier_e_complex_mission_limited_resources_is_impossible_not_forced(client: TestClient, org: str, imp: Importer) -> None:
    load_any(imp, "trial_balance", "e1.csv", bal_csv("2023-12", B_N1))
    load_any(imp, "trial_balance", "e.csv", bal_csv("2024-12", B_N))
    _aid, b = _mission(client, org)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    for c in lib.CYCLES:
        ok(client.patch(f"{b}/cycles/{c['key']}", json={"author": A, "status": "included"}))
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2025-01-17"}))  # trois semaines après la clôture
    ok(client.post(f"{b}/objectives/generate", json={"author": A, "scope": "all"}), 201)
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    junior = mk_auditor(client, name="Jo", experience="junior")
    senior = mk_auditor(client, name="Sam", skills=["ventes"])
    for a_, r in ((junior, "junior"), (senior, "senior")):
        ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": r}), 201)
    alloc = ok(client.get(f"{b}/allocation"))
    # limite connue : sans dates, l'affectation ne mesure pas la capacité ; c'est le calendrier qui révèle l'impossibilité
    assert len(alloc["proposals"]) > 0
    for p in alloc["proposals"]:
        ok(client.post(f"{b}/tasks/{p['task_id']}/assign", json={"author": A, "owner_id": p["owner_id"]}))
    prop = ok(client.post(f"{b}/schedule/propose"))
    assert prop["feasible"] is False and prop["reasons"]  # échéance impossible : dit et expliqué
    v = ok(client.get(f"{b}/validation"))
    assert not v["can_validate"]
    assert any("après l'échéance" in r for r in prop["reasons"])  # motif précis, tâche par tâche
    rv = ok(client.get(f"{b}/reviewers"))
    assert all(p["reviewer_id"] != junior["id"] for p in rv["proposals"])  # un junior ne supervise pas
