"""Priorité 3 : fusion / séparation de risques, comparaison avant/après de l'analyse, cas limites du seuil de signification."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit_mission import bal_csv
from tests.test_planning import A, N, base, include, ok, set_materiality, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def mkrisk(client: TestClient, b: str, title: str, cycle: str | None, **f: object) -> dict:
    return ok(client.post(f"{b}/risks", json={"author": A, "title": title, "cycle_key": cycle, **f}), 201)  # type: ignore[no-any-return]


def test_merge_requires_common_basis_justification_and_preserves_everything(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases")
    r1 = mkrisk(client, b, "Produits fictifs", "sales", assertions=["occurrence"], inherent_level="moderate")
    r2 = mkrisk(client, b, "Produits comptabilisés d'avance", "sales", assertions=["occurrence", "cutoff"], inherent_level="high")
    r3 = mkrisk(client, b, "Évaluation des créances", "sales", assertions=["valuation"])
    r4 = mkrisk(client, b, "Achats fictifs", "purchases", assertions=["occurrence"])
    t = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test de réalité des produits", "risk_ids": [r1["id"], r2["id"]]}), 201)
    m = lambda ids, **k: client.post(f"{b}/risks/merge", json={"author": A, "ids": ids, "title": "Risque de réalité des produits",  # noqa: E731
                                                              "justification": "Même assertion et même test de réalité.", **k})
    # même cycle seulement : refusé ; cycles différents : refusé ; justification trop courte : refusé
    assert m([r1["id"], r3["id"]]).status_code == 422
    assert m([r1["id"], r4["id"]]).status_code == 422
    assert client.post(f"{b}/risks/merge", json={"author": A, "ids": [r1["id"], r2["id"]], "title": "x y z", "justification": "court"}).status_code == 422
    res = ok(m([r1["id"], r2["id"]]), 201)
    assert res["status"] == "proposed" and res["inherent_level"] == "high"  # niveau le plus élevé, à réévaluer
    assert sorted(res["assertions"]) == ["cutoff", "occurrence"] and res["lineage"]["merged_from"] == sorted([r1["id"], r2["id"]], key=lambda x: res["lineage"]["merged_from"].index(x))
    assert res["lineage"]["basis"]["assertions"] == ["occurrence"]
    rows = {r["id"]: r for r in ok(client.get(f"{b}/risks"))["risks"]}
    assert rows[r1["id"]]["status"] == "rejected" and rows[r1["id"]]["lineage"]["merged_into"] == res["id"]  # jamais supprimé
    # le travail lié est réassocié, pas perdu
    task = next(x for x in ok(client.get(f"{b}/tasks"))["tasks"] if x["id"] == t["id"])
    assert task["risk_ids"] == [res["id"]]
    # historique conservé ; un risque fusionné ne peut plus être refusionné
    ev = [e for e in ok(client.get(f"{b}/events"))["events"] if e["entity"] == "risk" and e["action"] == "merge"]
    assert ev and ev[0]["justification"] and set(ev[0]["old"]["sources"]) == {r1["id"], r2["id"]}
    assert m([r1["id"], res["id"]]).status_code == 422


def test_split_partitions_evidence_and_reassociates_tasks(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    ok(client.post(f"{b}/analysis/run", json={"author": A}))
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    rp = next(p for p in run["proposals"] if p["kind"] == "risks")
    ok(client.post(f"{b}/proposals/{rp['id']}/decision", json={"author": A, "action": "accept"}))
    big = next(r for r in ok(client.get(f"{b}/risks"))["risks"] if r["cycle_key"] == "sales")
    n_ev = len(big["evidence"])
    assert n_ev >= 1
    t1 = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test A", "risk_ids": [big["id"]]}), 201)
    t2 = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test B", "risk_ids": [big["id"]]}), 201)
    sp = lambda parts: client.post(f"{b}/risks/{big['id']}/split", json={"author": A, "justification": "Deux natures de risque distinctes.", "parts": parts})  # noqa: E731
    # une seule partie / assertion inconnue / preuves non toutes affectées / travail étranger : refusés
    assert sp([{"title": "Seule partie"}]).status_code == 422
    assert sp([{"title": "Partie 1", "assertions": ["zzz"], "evidence_indexes": list(range(n_ev))}, {"title": "Partie 2"}]).status_code == 422
    assert sp([{"title": "Partie 1"}, {"title": "Partie 2"}]).status_code == 422  # preuves non affectées
    assert sp([{"title": "Partie 1", "evidence_indexes": list(range(n_ev)), "task_ids": ["inconnu"]}, {"title": "Partie 2"}]).status_code == 422
    res = ok(sp([{"title": "Réalité des produits", "assertions": ["occurrence"], "evidence_indexes": list(range(n_ev)), "task_ids": [t1["id"]]},
                 {"title": "Séparation des exercices", "assertions": ["cutoff"]}]), 201)["risks"]
    assert [r["assertions"] for r in res] == [["occurrence"], ["cutoff"]] and len(res[0]["evidence"]) == n_ev and res[1]["evidence"] == []
    assert all(r["status"] == "proposed" and r["inherent_level"] == big["inherent_level"] and r["lineage"]["split_from"] == big["id"] for r in res)
    rows = {r["id"]: r for r in ok(client.get(f"{b}/risks"))["risks"]}
    assert rows[big["id"]]["status"] == "rejected" and len(rows[big["id"]]["lineage"]["split_into"]) == 2
    tasks = {x["id"]: x for x in ok(client.get(f"{b}/tasks"))["tasks"]}
    assert tasks[t1["id"]]["risk_ids"] == [res[0]["id"]]  # réassocié explicitement
    assert sorted(tasks[t2["id"]]["risk_ids"]) == sorted(r["id"] for r in res)  # non réparti : toutes les parties (rien perdu)
    assert sp([{"title": "A b c", "evidence_indexes": list(range(n_ev))}, {"title": "D e f"}]).status_code == 422  # déjà séparé


def test_comparison_after_new_data_and_threshold_change(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases")
    assert ok(client.get(f"{b}/analysis/comparison"))["available"] is False  # une seule analyse : rien à comparer
    first = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert ok(client.get(f"{b}/analysis/comparison"))["available"] is False
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    rp = next(p for p in run["proposals"] if p["kind"] == "risks")
    ok(client.post(f"{b}/proposals/{rp['id']}/decision", json={"author": A, "action": "accept"}))
    risk = next(r for r in ok(client.get(f"{b}/risks"))["risks"] if r["cycle_key"] == "sales")
    ok(client.patch(f"{b}/risks/{risk['id']}", json={"author": A, "inherent_level": "high", "rationale": "Évaluation professionnelle (test)."}))
    ok(client.post(f"{b}/risks/{risk['id']}/decision", json={"author": A, "status": "validated"}))
    risk = next(r for r in ok(client.get(f"{b}/risks"))["risks"] if r["id"] == risk["id"])
    # nouvelle balance : 701000 passe de 825 à 1 200 (équilibre conservé)
    n2 = [(c, *r) if c != "701000" else (c, 0, 0, 0, 0, 0, 1200) for c, *r in N]
    n2[1] = ("411000", 0, 0, 0, 0, 500 + 375, 0)
    n2[-1] = ("401000", 0, 0, 0, 0, 0, 175 + 375)
    st, o, rep = imp.run("trial_balance", "v2.csv", bal_csv("2024-12", n2), mode="replace", replaces_batch_id=n_id)  # type: ignore[arg-type]
    assert rep["can_commit"], rep
    assert imp.commit(st["batch_id"], {**o, "accept_invalid_rows": True}).status_code == 200
    second = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    cmp = ok(client.get(f"{b}/analysis/comparison"))
    assert cmp["available"] and cmp["causes"]["data_changed"] and cmp["previous"]["data_version_id"] != cmp["current"]["data_version_id"]
    ch = next(c for c in cmp["changed"] if c["id"] == next(s["id"] for s in first["signals"] if s["facts"].get("account") == "701000"))
    assert Decimal(ch["changes"]["closing_n"]["old"]) == -825 and Decimal(ch["changes"]["closing_n"]["new"]) == -1200
    assert cmp["risks_to_review"] and any(r["id"] == risk["id"] for r in cmp["risks_to_review"])
    # jamais de modification automatique d'une évaluation validée
    same = next(r for r in ok(client.get(f"{b}/risks"))["risks"] if r["id"] == risk["id"])
    assert same["status"] == "validated" and same["inherent_level"] == risk["inherent_level"]
    # changement de seuil de variation : signaux disparus / apparus identifiés, cause = seuil
    third = ok(client.post(f"{b}/analysis/run", json={"author": A, "variation_pct": "500"}))["analysis"]
    cmp2 = ok(client.get(f"{b}/analysis/comparison"))
    assert len(third["signals"]) < len(second["signals"]) and cmp2["disappeared"] and not cmp2["causes"]["data_changed"]


# ---------- cas limites du seuil de signification ----------


def mat(client: TestClient, b: str, **p: object) -> object:
    plan = {"benchmark": "revenue", "pct": "1", "justification": "Choix de test (fictif).", "decided_by": A, **p}
    return client.put(f"{b}/materiality", json={"author": A, "plan": plan})


def test_materiality_edge_cases(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    # repère indisponible ou invalide : refus explicite, jamais un zéro
    r = mat(client, b, benchmark="total_assets")
    assert r.status_code == 409 and "indisponible" in r.text  # type: ignore[attr-defined]
    assert mat(client, b, benchmark="manual").status_code == 422  # type: ignore[attr-defined]
    assert mat(client, b, benchmark="manual", benchmark_value="0").status_code == 422  # type: ignore[attr-defined]
    assert mat(client, b, benchmark="manual", benchmark_value="-100").status_code == 422  # type: ignore[attr-defined]
    assert mat(client, b, benchmark="manual", benchmark_value="1000", pct="0").status_code == 422  # type: ignore[attr-defined]
    # arrondis : 333,33 × 0,5 % = 1,66665 → 1,67 ; seuil de travail 75 % = 1,25 ; insignifiant 5 % = 0,08
    v = ok(mat(client, b, benchmark="manual", benchmark_value="333.33", pct="0.5"))
    assert v["current"] == {"overall": "1.67", "performance": "1.25", "trivial": "0.08"}
    # changement de taux : recalcul exact, ancien et nouveau tracés avec la justification
    v = ok(mat(client, b, benchmark="manual", benchmark_value="20000", pct="1"))
    assert v["current"]["overall"] == "200.00" and v["current"]["performance"] == "150.00"
    ev = [e for e in ok(client.get(f"{b}/events"))["events"] if e["entity"] == "materiality" and e["action"] == "set"]
    assert Decimal(ev[0]["old"]["overall"]) == Decimal("1.67") and Decimal(ev[0]["new"]["overall"]) == 200 and ev[0]["justification"]
    # seuil spécifique : positif et inférieur au global
    sp = lambda amt: client.post(f"{b}/materiality/specific", json={"author": A, "label": "Rémunérations", "prefixes": ["66"],  # noqa: E731
                                                                    "amount": amt, "justification": "Sensibilité des rémunérations."})
    assert sp("0").status_code == 422 and sp("200").status_code == 422 and sp("250").status_code == 422
    assert sp("50").status_code == 201
    # repère « résultat » : valeur absolue, sens exposé (déficit ≠ bénéfice masqué)
    bm = ok(client.get(f"{b}/materiality"))["benchmarks"]["result"]
    assert bm["value"] is not None and bm["result_sign"] in {"bénéfice", "déficit", "nul"}
    # repère issu des données puis nouvelle version : changement signalé, seuils NON recalculés automatiquement
    ok(mat(client, b, benchmark="revenue", pct="1"))
    before = ok(client.get(f"{b}/materiality"))
    assert before["base_changed"] is None
    from tests.test_audit import load as load_journal

    load_journal(imp, [("P009", "2024-02-01", "521000", "100000", "", "Vente"), ("P009", "2024-02-01", "701000", "", "100000", "Vente")], name="j2.csv")
    after = ok(client.get(f"{b}/materiality"))
    assert after["base_changed"] and Decimal(after["base_changed"]["current"]) != Decimal(after["base_changed"]["stored"])
    assert after["current"] == before["current"]  # inchangé : décision du professionnel
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "materiality_base_changed" in codes


def test_negative_or_null_revenue_base_is_unusable(client: TestClient, org: str, imp: Importer) -> None:
    from tests.test_analysis_api import load as load_any
    from tests.test_audit import mission

    rows = [("101000", 0, 0, 0, 0, 0, 1000), ("411000", 0, 0, 0, 0, 1000, 0)]  # aucun produit : base nulle
    load_any(imp, "trial_balance", "n.csv", bal_csv("2024-12", rows))
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    b = base(org, aid)
    bm = ok(client.get(f"{b}/materiality"))["benchmarks"]["revenue"]
    assert bm["value"] is None and "nulle ou négative" in bm["reason"]
    r = mat(client, b, benchmark="revenue")
    assert r.status_code == 409  # type: ignore[attr-defined]
    rows = [("101000", 0, 0, 0, 0, 0, 1000), ("411000", 0, 0, 0, 0, 1000, 0)]
    _ = set_materiality


def test_open_risk_proposals_block_validation_unless_preliminary_and_documented(client: TestClient, org: str, imp: Importer) -> None:
    """Un chef de mission ne peut pas valider en ignorant silencieusement des propositions : évaluer, rejeter avec motif ou
    évaluer provisoirement (groupé possible) ; sinon validation préliminaire explicite, justifiée et visible dans le dossier."""
    from tests.qual_data import DOSSIERS
    from tests.test_planning_qualification import load as load_ds
    from tests.test_planning_qualification import run_planning

    ds = DOSSIERS["commercial"]()
    _aid, b, _j = load_ds(client, org, imp, ds)
    run_planning(client, b, org)
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    rp = next(p for p in run["proposals"] if p["kind"] == "risks")
    ok(client.post(f"{b}/proposals/{rp['id']}/decision", json={"author": A, "action": "accept"}))
    risks = ok(client.get(f"{b}/risks"))["risks"]
    proposed = [r for r in risks if r["status"] == "proposed"]
    assert len(proposed) >= 4
    v = ok(client.get(f"{b}/validation"))
    assert not v["can_validate"] and v["preliminary_possible"]
    assert next(i for i in v["issues"] if i["code"] == "risks_open_proposals")["count"] == len(proposed)
    ok(client.post(f"{b}/submit-review", json={"author": A}))
    assert client.post(f"{b}/validate", json={"author": A, "note": "ok"}).status_code == 409
    assert client.post(f"{b}/validate", json={"author": A, "accept_open": True, "open_justification": "court"}).status_code == 422
    bd = lambda **k: client.post(f"{b}/risks/bulk-decision", json={"author": A, **k})  # noqa: E731
    assert bd(ids=[proposed[0]["id"]], status="validated", comment="Validation groupée interdite.").status_code == 422
    assert bd(ids=[proposed[0]["id"]], status="provisional", comment="Évaluation provisoire commune ici.").status_code == 422
    ok(bd(ids=[r["id"] for r in proposed[:2]], status="rejected", comment="Sans objet pour ce dossier : cycle traité ailleurs."))
    ok(bd(ids=[r["id"] for r in proposed[2:4]], status="provisional", inherent_level="moderate", comment="Provisoire en attente de la balance âgée."))
    after = {r["id"]: r for r in ok(client.get(f"{b}/risks"))["risks"]}
    assert after[proposed[0]["id"]]["status"] == "rejected" and after[proposed[2]["id"]]["status"] == "provisional"
    assert after[proposed[2]["id"]]["inherent_level"] == "moderate"
    left = [r for r in after.values() if r["status"] == "proposed"]
    ok(client.post(f"{b}/validate", json={"author": A, "note": "Version préliminaire.", "accept_open": True,
                                          "open_justification": "Planification préliminaire : balance âgée attendue ; propositions restantes à examiner."}), 201)
    ver = ok(client.get(f"{b}/versions"))["versions"][0]
    assert ver["preliminary"] and ver["open_items"] == len(left)
    snap = ok(client.get(f"{b}/versions/1"))["snapshot"]
    assert snap["preliminary"]["open_items"] and snap["preliminary"]["justification"]
    assert client.get(f"{b}/report.pdf").content[:4] == b"%PDF"
