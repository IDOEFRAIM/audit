"""Grille qualitative RI/RC → RND : configurable, versionnée, jamais appliquée rétroactivement aux risques validés."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_planning import A, base, include, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def test_risk_grid_versions_are_not_retroactive(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    g = ok(client.get("/api/planning/risk-grid"))
    assert g["current"]["version"] == 0 and g["current"]["mapping"] == {"low": "high", "moderate": "moderate", "high": "low"}
    r = ok(client.post(f"{b}/risks", json={"author": A, "title": "Risque test", "cycle_key": "sales", "inherent_level": "moderate",
                                          "rationale": "Évaluation de test (fictive)."}), 201)
    ok(client.post(f"{b}/risks/{r['id']}/decision", json={"author": A, "status": "validated"}))
    row = next(x for x in ok(client.get(f"{b}/risks"))["risks"] if x["id"] == r["id"])
    assert row["detection_suggestion"]["suggested"] == "moderate" and row["detection_suggestion"]["grid_version"] == 0
    # grille invalide : incomplète, incohérente (plus de risque ⇒ RND plus élevé), justification trop courte, identique
    put = lambda m, why="Grille plus prudente décidée par le responsable.": client.put("/api/planning/risk-grid", json={"author": A, "mapping": m, "rationale": why})  # noqa: E731
    assert put({"low": "high"}).status_code == 422
    assert put({"low": "low", "moderate": "moderate", "high": "high"}).status_code == 422
    assert put({"low": "high", "moderate": "low", "high": "low"}, "court").status_code == 422
    assert put({"low": "high", "moderate": "moderate", "high": "low"}).status_code == 422
    v1 = ok(put({"low": "moderate", "moderate": "low", "high": "low"}))
    assert v1["current"]["version"] == 1 and v1["versions"][-1]["author"] == A and v1["versions"][-1]["rationale"]
    # le risque VALIDÉ garde la grille 0 ; un nouveau risque non validé suit la grille en vigueur
    row = next(x for x in ok(client.get(f"{b}/risks"))["risks"] if x["id"] == r["id"])
    assert row["detection_suggestion"]["suggested"] == "moderate" and row["detection_suggestion"]["grid_version"] == 0
    r2 = ok(client.post(f"{b}/risks", json={"author": A, "title": "Autre", "cycle_key": "sales", "inherent_level": "moderate"}), 201)
    row2 = next(x for x in ok(client.get(f"{b}/risks"))["risks"] if x["id"] == r2["id"])
    assert row2["detection_suggestion"]["suggested"] == "low" and row2["detection_suggestion"]["grid_version"] == 1
    # missions concernées par version
    hist = ok(client.get("/api/planning/risk-grid"))
    v0 = next(v for v in hist["versions"] if v["version"] == 0)
    assert v0["missions"] and v0["missions"][0]["validated_risks"] == 1
