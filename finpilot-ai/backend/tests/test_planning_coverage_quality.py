"""Qualification de la couverture : un lien technique objectif→travail ne vaut pas couverture. On vérifie, assertion par
assertion, que le modèle du travail traite réellement ce que l'objectif demande (bibliothèque complète, 14 cycles)."""

import pytest
from fastapi.testclient import TestClient

from app.planning import library as lib
from tests.conftest import Importer
from tests.test_planning import A, base, include, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def test_library_every_objective_assertion_has_a_task_template_that_covers_it() -> None:
    n_obj = 0
    for cyc, objs in lib.OBJECTIVE_TEMPLATES.items():
        covered = {a for row in lib.CYCLE_TASKS[cyc] for a in row[6]}
        for key, title, assertions, _prio, _why in objs:
            n_obj += 1
            assert assertions and set(assertions) <= set(lib.ASSERTIONS), key
            assert set(assertions) <= covered, f"{cyc}/{key} « {title} » : assertion sans modèle de travail"
        for row in lib.CYCLE_TASKS[cyc]:
            assert row[6] and set(row[6]) <= set(lib.ASSERTIONS), (cyc, row[0])
    assert n_obj == 43 and set(lib.OBJECTIVE_TEMPLATES) == {c["key"] for c in lib.CYCLES}
    for tpl in lib.RISK_TASKS:
        assert set(tpl["assertions"]) <= set(lib.ASSERTIONS) and tpl["documents"] and tpl["deliverable"]


def test_full_library_generates_no_uncovered_or_partial_objective(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, *[c["key"] for c in lib.CYCLES])
    ok(client.post(f"{b}/objectives/generate", json={"author": A, "scope": "all"}), 201)
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    tasks = {t["template_key"]: t for t in ok(client.get(f"{b}/tasks"))["tasks"]}
    assert tasks["x_knowledge"]["depends_on"] == [tasks["x_documents"]["id"]]  # la collecte précède la prise de connaissance
    cov = ok(client.get(f"{b}/coverage"))
    assert cov["summary"]["objectives"] == 43
    assert cov["totals"]["uncovered"] == 0 and cov["totals"]["partial"] == 0, cov["totals"]
    objs = [o for c in cov["cycles"] for o in c["objectives"]]
    assert all(o["assertion_gaps"] == [] and o["links"] for o in objs)
    # un travail unique pour plusieurs objectifs : jamais « tous les objectifs d'un cycle » artificiellement liés
    by_cycle = {c["cycle_key"]: c for c in cov["cycles"]}
    sales = by_cycle["sales"]["objectives"]
    occ = next(o for o in sales if "occurrence" in o["assertions"])
    cut = next(o for o in sales if o["assertions"] == ["cutoff"])
    assert {k["task"] for k in occ["links"]}.isdisjoint({k["task"] for k in cut["links"]})
    # qualification : justification, documents et limites sont renseignés pour chaque lien
    for o in objs:
        for lk in o["links"]:
            assert lk["justification"] and lk["documents"] and "limits" in lk and lk["assertions_covered"]
    wide = [lk for o in objs for lk in o["links"] if any("Couverture large" in x for x in lk["limits"])]
    assert wide  # les travaux à large couverture sont signalés (étendue à préciser)


def test_partial_coverage_unverifiable_manual_link_and_not_applicable(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    # objectif personnalisé : « présentation » n'est traitée par aucun modèle du cycle ventes
    man = ok(client.post(f"{b}/objectives", json={"author": A, "title": "Examiner la présentation des produits",
                                                  "cycle_key": "sales", "assertions": ["occurrence", "presentation"]}), 201)
    sal = next(t for t in ok(client.get(f"{b}/tasks"))["tasks"] if t["template_key"] == "sales:sal_occ")
    ok(client.patch(f"{b}/tasks/{sal['id']}", json={"author": A, "objective_ids": [*sal["objective_ids"], man["id"]]}))
    cov = ok(client.get(f"{b}/coverage"))
    o = next(o for c in cov["cycles"] for o in c["objectives"] if o["id"] == man["id"])
    assert o["state"] == "partial" and o["assertion_gaps"] == ["presentation"]
    v = ok(client.get(f"{b}/validation"))
    iss = next(i for i in v["issues"] if i["code"] == "objective_assertion_uncovered")
    assert iss["severity"] == "warning"
    # un travail manuel lié : non vérifiable (jamais présumé couvrant)
    mt = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Examen de la présentation", "cycle_keys": ["sales"],
                                            "objective_ids": [man["id"]]}), 201)
    cov = ok(client.get(f"{b}/coverage"))
    o = next(o for c in cov["cycles"] for o in c["objectives"] if o["id"] == man["id"])
    assert "presentation" in o["assertions_unverifiable"] or o["assertion_gaps"] == []
    lk = next(k for k in o["links"] if k["task_id"] == mt["id"])
    assert "manuellement" in lk["justification"]
    # décision documentée : n'est plus « partielle »
    ok(client.post(f"{b}/objectives/{man['id']}/coverage", json={"author": A, "status": "not_applicable",
                                                                 "note": "Présentation traitée dans la mission de revue des états financiers."}))
    o = next(o for c in ok(client.get(f"{b}/coverage"))["cycles"] for o in c["objectives"] if o["id"] == man["id"])
    assert o["state"] == "not_applicable"
