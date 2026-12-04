"""Priorité 1/2 : corrections manuelles du rattachement des comptes, checklist documentaire, et traitement d'un risque
important rattaché à un cycle exclu (test indépendant : le scénario N'inclut PAS le cycle pour obtenir un test vert)."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit_mission import bal_csv
from tests.test_planning import A, N, base, include, mk_auditor, ok, set_materiality, setup  # noqa: F401


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


WHY = "Compte d'achats de marchandises : rattaché aux stocks (jugement du chef de mission)."


def acct(client: TestClient, b: str, **q: str) -> dict:
    return ok(client.get(f"{b}/mapping/accounts", params=q))  # type: ignore[no-any-return]


def test_mapping_override_search_justification_and_history(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases", "inventory")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    n_obj = len(ok(client.get(f"{b}/objectives"))["objectives"])
    a = acct(client, b)
    assert a["counts"]["auto"] == 7 and a["counts"]["custom"] == a["counts"]["unrecognised"] == 0
    # recherche : numéro, libellé (sans accent ni casse) et filtre par cycle
    assert [x["account"] for x in acct(client, b, q="601")["items"]] == ["601000"]
    assert {x["account"] for x in acct(client, b, cycle="sales")["items"]} == {"411000", "701000"}
    assert acct(client, b, q="zzz-absent")["total"] == 0
    # garde-fous : justification, compte inconnu, cycle inconnu
    put = lambda **k: client.put(f"{b}/mapping/overrides", json={"author": A, **k})  # noqa: E731
    assert put(accounts=["601000"], cycle_key="inventory", justification="court").status_code == 422
    assert put(accounts=["123456"], cycle_key="inventory", justification=WHY).status_code == 422
    assert put(accounts=["601000"], cycle_key="nope", justification=WHY).status_code == 404
    before_weight = {c["key"]: c["weight_pct"] for c in ok(client.get(f"{b}/mapping"))["cycles"]}
    res = ok(put(accounts=["601000"], cycle_key="inventory", justification=WHY))
    assert res["moved_accounts"] == ["601000"] and {c["cycle"] for c in res["cycles"]} == {"purchases", "inventory"}
    purchases = next(c for c in res["cycles"] if c["cycle"] == "purchases")
    assert purchases["accounts_before"] == 2 and purchases["accounts_after"] == 1 and purchases["objectives"] > 0
    assert "aucune décision" in res["note"].lower() or "supprimé" in res["note"].lower()
    # état « personnalisé », prime sur la règle ; les décisions existantes ne sont pas supprimées
    it = acct(client, b, q="601")["items"][0]
    assert it["cycle_key"] == "inventory" and it["mapping_status"] == "custom" and it["override"]["justification"] == WHY
    assert len(ok(client.get(f"{b}/objectives"))["objectives"]) == n_obj
    after_weight = {c["key"]: c["weight_pct"] for c in ok(client.get(f"{b}/mapping"))["cycles"]}
    assert after_weight["inventory"] != before_weight["inventory"] and after_weight["purchases"] != before_weight["purchases"]
    # historique : ancienne et nouvelle valeur, auteur, justification
    ev = ok(client.get(f"{b}/mapping/history", params={"account": "601000"}))["events"]
    assert ev[0]["action"] == "override" and ev[0]["old"]["cycle"] == "purchases" and ev[0]["new"]["cycle"] == "inventory"
    assert ev[0]["author"] == A and ev[0]["justification"] == WHY
    # retour à l'automatique : historisé
    res = ok(client.post(f"{b}/mapping/overrides/clear", json={"author": A, "accounts": ["601000"]}))
    assert res["moved_accounts"] == ["601000"] and acct(client, b, q="601")["items"][0]["mapping_status"] == "auto"
    assert [e["action"] for e in ok(client.get(f"{b}/mapping/history"))["events"]][:2] == ["clear_override", "override"]


def test_override_survives_reimport_and_invalidates_analysis(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases", "inventory")
    first = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert ok(client.get(f"{b}/analysis"))["analysis"]["stale"] is False
    ok(client.put(f"{b}/mapping/overrides", json={"author": A, "accounts": ["601000"], "cycle_key": "inventory", "justification": WHY}))
    stored = ok(client.get(f"{b}/analysis"))["analysis"]
    assert stored["stale"] and any("rattachement" in r for r in stored["stale_reasons"])  # jamais servi comme à jour
    second = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert second["signals"] != first["signals"] or second["cycles"] != first["cycles"]
    # réimportation de la balance (nouvelle version) : la correction est conservée
    n2 = [(c, *r) if c != "701000" else (c, 0, 0, 0, 0, 0, 1200) for c, *r in N]
    n2[1] = ("411000", 0, 0, 0, 0, 500 + 375, 0)
    n2[-1] = ("401000", 0, 0, 0, 0, 0, 175 + 375)
    st, o, rep = imp.run("trial_balance", "v2.csv", bal_csv("2024-12", n2), mode="replace", replaces_batch_id=n_id)  # type: ignore[arg-type]
    assert rep["can_commit"], rep
    assert imp.commit(st["batch_id"], {**o, "accept_invalid_rows": True}).status_code == 200
    it = acct(client, b, q="601")["items"][0]
    assert it["mapping_status"] == "custom" and it["cycle_key"] == "inventory"


def test_provisional_mapping_is_to_confirm_and_flagged(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases", "inventory")
    ok(client.put(f"{b}/mapping/overrides", json={"author": A, "accounts": ["601000"], "cycle_key": "inventory",
                                                  "justification": WHY, "provisional": True}))
    it = acct(client, b, status="to_confirm")["items"]
    assert [x["account"] for x in it] == ["601000"] and it[0]["cycle_key"] == "inventory"
    codes = {(i["code"], i["severity"]) for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert ("mapping_to_confirm", "warning") in codes
    # le choix devient définitif : plus « à confirmer »
    ok(client.put(f"{b}/mapping/overrides", json={"author": A, "accounts": ["601000"], "cycle_key": "inventory", "justification": WHY}))
    assert acct(client, b, status="to_confirm")["total"] == 0


def test_unrecognised_account_is_never_guessed(client: TestClient, org: str, imp: Importer) -> None:
    from tests.test_analysis_api import load as load_any

    rows = [*N[:-1], ("999000", 0, 0, 0, 0, 0, 175)]
    load_any(imp, "trial_balance", "n.csv", bal_csv("2024-12", rows))
    from tests.test_audit import mission

    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    u = acct(client, b, status="unrecognised")["items"]
    assert [x["account"] for x in u] == ["999000"] and u[0]["cycle_key"] is None
    # correction manuelle : rattaché, tracé, plus d'erreur bloquante
    ok(client.put(f"{b}/mapping/overrides", json={"author": A, "accounts": ["999000"], "cycle_key": "other_third",
                                                  "justification": "Compte spécifique du client, tiers divers (confirmé)."}))
    assert acct(client, b, status="unrecognised")["total"] == 0
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "significant_unmapped" not in codes


# ---------- checklist documentaire ----------


def test_document_checklist_rules_and_missing_view(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "treasury")
    n = ok(client.post(f"{b}/checklist/generate", json={"author": A}), 201)["added"]
    cl = ok(client.get(f"{b}/checklist"))
    cycles = {i["cycle_key"] for i in cl["items"]}
    assert cycles == {None, "sales", "treasury"} and cl["total"] == n  # seuls les cycles inclus
    assert ok(client.post(f"{b}/checklist/generate", json={"author": A}), 201)["added"] == 0  # pas de doublon
    assert all(i["status"] == "expected" and i["reason"] for i in cl["items"])
    item = next(i for i in cl["items"] if i["key"] == "treas_statements")
    p = lambda iid, **k: client.patch(f"{b}/checklist/{iid}", json={"author": A, **k})  # noqa: E731
    # demandé : date de demande posée ; reçu : date de réception ; cohérence des dates
    ok(p(item["id"], status="requested", due_date="2024-01-15"))
    row = next(i for i in ok(client.get(f"{b}/checklist"))["items"] if i["id"] == item["id"])
    assert row["requested_on"] and row["due_date"] == "2024-01-15" and row["overdue"]  # échéance passée, non reçu
    assert p(item["id"], status="received", received_on="2000-01-01").status_code == 422
    ok(p(item["id"], status="incomplete", comment="Relevé de décembre manquant."))
    assert next(i for i in ok(client.get(f"{b}/checklist", params={"missing": True}))["items"] if i["id"] == item["id"])["status"] == "incomplete"
    ok(p(item["id"], status="validated"))
    miss = ok(client.get(f"{b}/checklist", params={"missing": True}))
    assert item["id"] not in {i["id"] for i in miss["items"]} and miss["missing"] == n - 1
    # non applicable : commentaire obligatoire
    other = next(i for i in cl["items"] if i["key"] == "treas_confirm")
    assert p(other["id"], status="not_applicable").status_code == 422
    ok(p(other["id"], status="not_applicable", comment="Pas de compte bancaire hors ligne (déclaré)."))
    # document de bibliothèque non supprimable ; ajout manuel supprimable
    assert client.delete(f"{b}/checklist/{other['id']}", params={"author": A}).status_code == 422
    new = ok(client.post(f"{b}/checklist", json={"author": A, "title": "Contrat de bail", "cycle_key": "sales",
                                                  "reason": "Charges locatives à rapprocher"}), 201)
    ok(client.delete(f"{b}/checklist/{new['id']}", params={"author": A}))
    assert all(i["id"] != new["id"] for i in ok(client.get(f"{b}/checklist"))["items"])
    # statut modifié : tracé
    ev = [e for e in ok(client.get(f"{b}/events"))["events"] if e["entity"] == "checklist" and e["entity_id"] == item["id"]]
    assert len(ev) == 3 and ev[0]["author"] == A  # demandé, incomplet, validé (la saisie refusée n'est pas tracée)


# ---------- risque important d'un cycle exclu ----------


def flat(v: dict, code: str) -> list[dict]:
    """Problèmes d'un code, agrégés ou non (les agrégats portent le détail dans `items`)."""
    out = []
    for i in v["issues"]:
        if i["code"] == code:
            out += [{"severity": i["severity"], **x} for x in i["items"]] if "items" in i else [i]
    return out


def _excluded_risk_case(client: TestClient, org: str, imp: Importer) -> tuple[str, str, str]:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    r = ok(client.post(f"{b}/risks", json={"author": A, "title": "Soldes de trésorerie non justifiés", "cycle_key": "treasury",
                                           "inherent_level": "high", "rationale": "Jugement (test)."}), 201)
    ok(client.post(f"{b}/risks/{r['id']}/significant", json={"author": A, "significant": True, "justification": "Jugement (test)."}))
    ok(client.patch(f"{b}/cycles/treasury", json={"author": A, "status": "excluded",
                                                  "justification": "Exclu à tort pour le test de signalement."}))
    return b, r["id"], aid


def test_important_risk_on_excluded_cycle_is_flagged_and_decidable(client: TestClient, org: str, imp: Importer) -> None:
    b, rid, _ = _excluded_risk_case(client, org, imp)
    v = ok(client.get(f"{b}/validation"))
    iss = [i for i in flat(v, "risk_on_excluded_cycle") if i["entity_id"] == rid]
    assert iss and iss[0]["severity"] == "error" and "Réintégrer" in iss[0]["message"] and not v["can_validate"]
    cov = ok(client.get(f"{b}/coverage"))
    assert cov["summary"]["excluded_cycle_risks_to_decide"] == 1 and cov["excluded_cycle_risks"][0]["needs_decision"]
    assert cov["summary"]["risks_without_task"] == 0  # traité à part : pas masqué, pas compté deux fois
    dec = lambda **k: client.post(f"{b}/risks/{rid}/excluded-cycle-decision", json={"author": A, **k})  # noqa: E731
    assert dec(kind="justified", note="court").status_code == 422
    # travail transversal : exige une tâche sans cycle
    cyc_task = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Travail de cycle", "cycle_keys": ["sales"]}), 201)
    assert dec(kind="transversal", note="Réponse transversale documentée ici.").status_code == 422
    assert dec(kind="transversal", note="Réponse transversale documentée ici.", task_id=cyc_task["id"]).status_code == 422
    tr = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Revue transversale de la trésorerie"}), 201)
    ok(dec(kind="transversal", note="Revue transversale couvrant les soldes bancaires.", task_id=tr["id"]))
    assert rid in next(t for t in ok(client.get(f"{b}/tasks"))["tasks"] if t["id"] == tr["id"])["risk_ids"]
    v = ok(client.get(f"{b}/validation"))
    assert not flat(v, "risk_on_excluded_cycle") and flat(v, "risk_on_excluded_cycle_decided")
    # la décision reste visible (jamais effacée silencieusement) et le risque n'est pas supprimé
    assert ok(client.get(f"{b}/coverage"))["excluded_cycle_risks"][0]["decision"]["kind"] == "transversal"


def test_excluded_cycle_risk_can_be_reintegrated_or_justified(client: TestClient, org: str, imp: Importer) -> None:
    b, rid, _ = _excluded_risk_case(client, org, imp)
    ok(client.post(f"{b}/risks/{rid}/excluded-cycle-decision", json={
        "author": A, "kind": "reintegrate", "note": "Le risque justifie de réintégrer la trésorerie."}))
    cyc = next(c for c in ok(client.get(f"{b}/scope"))["cycles"] if c["key"] == "treasury")
    assert cyc["status"] == "included"
    assert not flat(ok(client.get(f"{b}/validation")), "risk_on_excluded_cycle")


def test_excluded_cycle_risk_can_be_justified(client: TestClient, org: str, imp: Importer) -> None:
    b, rid, _ = _excluded_risk_case(client, org, imp)
    ok(client.post(f"{b}/risks/{rid}/excluded-cycle-decision", json={
        "author": A, "kind": "justified", "note": "Trésorerie couverte par la mission bancaire distincte (documenté)."}))
    v = ok(client.get(f"{b}/validation"))
    assert not flat(v, "risk_on_excluded_cycle") and flat(v, "risk_on_excluded_cycle_decided")[0]["severity"] == "info"
    # l'exclusion reste affichée comme telle : la justification ne réintègre rien
    assert next(c for c in ok(client.get(f"{b}/scope"))["cycles"] if c["key"] == "treasury")["status"] == "excluded"
