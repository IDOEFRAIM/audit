"""Règles d'affectation : compétence obligatoire / souhaitable / vérifiée / inconnue, niveau minimal d'expérience,
supervision, capacité prévisionnelle sans calendrier. Règles configurables, hypothèses soumises à validation."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_planning import A, base, mk_auditor, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def team(client: TestClient, b: str, *members: tuple[dict, str]) -> None:
    for a_, role in members:
        ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": role}), 201)


def task(client: TestClient, b: str, title: str, **k: object) -> dict:
    return ok(client.post(f"{b}/tasks", json={"author": A, "title": title, "hours": "8", **k}), 201)  # type: ignore[no-any-return]


def test_unknown_skill_never_satisfies_mandatory_and_verified_is_distinct(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    bad = client.post("/api/planning/auditors", json={"name": "X", "skills": ["a"], "verified_skills": ["b"]})
    assert bad.status_code == 422  # une compétence vérifiée est forcément déclarée
    nobody = mk_auditor(client, name="Inconnue")  # aucune compétence renseignée
    declared = mk_auditor(client, name="Declaree", skills=["ventes"])
    verified = mk_auditor(client, name="Verifiee", skills=["ventes"], verified_skills=["ventes"])
    team(client, b, (nobody, "senior"), (declared, "senior"), (verified, "senior"))
    t = task(client, b, "Test ventes", required_skills=["ventes"])
    alloc = ok(client.get(f"{b}/allocation"))
    p = next(x for x in alloc["proposals"] if x["task_id"] == t["id"])
    assert p["owner_id"] == verified["id"]  # vérifiée préférée à déclarée ; inconnue jamais
    # seule la personne sans compétence renseignée : aucune proposition (jamais présumée)
    b2 = base(org, aid)
    t2 = task(client, b2, "Autre test", required_skills=["paie"])
    alloc = ok(client.get(f"{b}/allocation"))
    un = next(u for u in alloc["unresolved"] if u["task_id"] == t2["id"])
    assert any("compétence obligatoire non établie" in r for r in un["reasons"])


def test_min_experience_rule_forbid_then_with_supervision(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    jr = mk_auditor(client, name="Jo", experience="junior", skills=["ventes"])
    team(client, b, (jr, "junior"))
    t = task(client, b, "Travail complexe", min_experience="senior", review_required=True)
    t_nosup = task(client, b, "Complexe sans revue", min_experience="senior", review_required=False)
    alloc = ok(client.get(f"{b}/allocation"))
    assert not alloc["proposals"] and all(any("inférieure au niveau minimal" in r for r in u["reasons"]) for u in alloc["unresolved"])
    # affectation MANUELLE : décision du chef de mission, avertie
    manual = task(client, b, "Travail complexe manuel", min_experience="senior", review_required=True)
    res = ok(client.post(f"{b}/tasks/{manual['id']}/assign", json={"author": A, "owner_id": jr["id"]}))
    assert "experience_below_min" in {w["code"] for w in res["warnings"]}
    # règle configurée : sous supervision (revue requise) → autorisé ; sans revue → toujours refusé
    ok(client.put(f"{b}/header", json={"author": A, "settings": {"assignment_rules": {"below_min_experience": "with_supervision"}}}))
    alloc = ok(client.get(f"{b}/allocation"))
    p = next(x for x in alloc["proposals"] if x["task_id"] == t["id"])
    assert p["supervised"] is True and any("sous supervision" in w for w in p["why"])
    assert any(u["task_id"] == t_nosup["id"] for u in alloc["unresolved"])
    # règle invalide
    assert client.put(f"{b}/header", json={"author": A, "settings": {"assignment_rules": {"below_min_experience": "x"}}}).status_code == 422
    # une expérience inconnue ne satisfait jamais un minimum
    unk = mk_auditor(client, name="NSP", experience="unknown", skills=["ventes"])
    team(client, b, (unk, "junior"))
    ok(client.put(f"{b}/header", json={"author": A, "settings": {"assignment_rules": {"below_min_experience": "forbid"}}}))
    alloc = ok(client.get(f"{b}/allocation"))
    assert not any(x["owner_id"] == unk["id"] for x in alloc["proposals"])


def test_desirable_skill_is_only_a_preference(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    a1 = mk_auditor(client, name="Aucune", skills=["achats"])
    a2 = mk_auditor(client, name="Avec", skills=["achats", "stocks"])
    team(client, b, (a1, "senior"), (a2, "senior"))
    t = task(client, b, "Revue achats", required_skills=["achats"], desirable_skills=["stocks"])
    p = next(x for x in ok(client.get(f"{b}/allocation"))["proposals"] if x["task_id"] == t["id"])
    assert p["owner_id"] == a2["id"]
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2025-01-10"}))
    ok(client.patch(f"/api/planning/auditors/{a2['id']}", json={"unavailability": [{"from": "2020-01-01", "to": "2099-01-01", "reason": "x"}]}))
    p = next(x for x in ok(client.get(f"{b}/allocation"))["proposals"] if x["task_id"] == t["id"])
    assert p["owner_id"] == a1["id"]  # souhaitable manquante : jamais bloquant


def test_forecast_capacity_before_any_date(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    solo = mk_auditor(client, name="Solo", skills=["ventes"])
    team(client, b, (solo, "senior"))
    # sans échéance : capacité non évaluable, dite
    alloc = ok(client.get(f"{b}/allocation"))
    assert "non évaluable" in alloc["capacity"]["note"] and alloc["capacity"]["window"] is None
    # échéance 2025-01-10 : du 2024-12-31 au 2025-01-10 = 9 jours ouvrés = 72 h (aucun calendrier de tâche)
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2025-01-10"}))
    t1, t2 = task(client, b, "A", hours="40"), task(client, b, "B", hours="40")
    alloc = ok(client.get(f"{b}/allocation"))
    assert len(alloc["proposals"]) == 1 and len(alloc["unresolved"]) == 1  # 80 h > 72 h : signalé AVANT tout calendrier
    assert alloc["proposals"][0]["feasibility"] == "forecast"  # allocation prévisionnelle, pas une faisabilité confirmée
    assert any("capacité prévisionnelle insuffisante" in r for r in alloc["unresolved"][0]["reasons"])
    cap = alloc["capacity"]["people"][0]
    assert float(cap["capacity_hours"]) == 72
    assert t1["id"] and t2["id"]
    # une indisponibilité déclarée réduit la capacité
    ok(client.patch(f"/api/planning/auditors/{solo['id']}", json={"unavailability": [{"from": "2025-01-06", "to": "2025-01-10", "reason": "congé"}]}))
    cap = ok(client.get(f"{b}/allocation"))["capacity"]["people"][0]
    assert float(cap["capacity_hours"]) == 32  # 4 jours ouvrés
