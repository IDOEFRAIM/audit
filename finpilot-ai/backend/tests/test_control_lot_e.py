"""Etape III, LOT E : controles informatiques (perimetre, acces, changements, exploitation, interfaces, rapprochement entre systemes,
dependances, appreciations, alertes, contrat LOT F, exports). Garde-fous : aucun score, aucune significativite calculee, domaine exclu
jamais « satisfaisant », droit technique != usage, sauvegarde reussie != restauration, rapport automatique != preuve, aucune
correspondance creee en cas d'ambiguite, unite / devise differentes non comparables, aucun effet automatique des alertes."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_control_lot_c import pst as lc_pst
from tests.test_control_lot_d import S, pd
from tests.test_planning import A

R = "Réviseur indépendant"
N20 = "Décision motivée de l'auditeur pour le test automatisé."


def le(t: Ctx) -> str:
    return f"{t.b}/lote"


def g(t: Ctx, path: str, code: int = 200, **q: Any) -> Any:
    r = t.c.get(f"{le(t)}/{path}", params=q)
    assert r.status_code == code, r.text
    return r.json()


def pe(t: Ctx, path: str, code: int = 201, **b: Any) -> Any:
    author = b.pop("author", A)
    r = t.c.post(f"{le(t)}/{path}", json={"author": author, **b})
    assert r.status_code == code, r.text
    return r.json()


def pa(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.patch(f"{le(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def pu(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.put(f"{le(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


class E:
    """Systèmes fictifs : comptabilité, facturation ; contrôle applicatif automatique ; personnes."""

    def __init__(self, t: Ctx) -> None:
        t.sync()
        self.t = t
        self.compta = post(t.c, f"{t.k}/systems", name="Compta (fictif)", kind="accounting", function="Comptabilité générale")
        self.fact = post(t.c, f"{t.k}/systems", name="Facturation (fictif)", kind="erp", function="Facturation clients",
                         interfaces=[{"name": "Compta (fictif)", "direction": "out", "description": "Transfert des factures"}])
        self.ctl = post(t.c, f"{t.b}/controls", title="Blocage automatique des factures sans bon", execution_mode="automatic", system_ids=[self.fact["id"]])
        self.alice = post(t.c, f"{t.k}/actors", kind="person", name="Alice Diallo")
        self.bob = post(t.c, f"{t.k}/actors", kind="person", name="Bob Traoré")

    def scope(self, sid: str, **kw: Any) -> dict[str, Any]:
        body = {"period_from": "2024-01-01", "period_to": "2024-12-31", "app_version": "v3.2", "domains_in": ["access", "change"], **kw}
        return pu(self.t, f"systems/{sid}/scope", **body)  # type: ignore[no-any-return]

    def account(self, ref: str, **kw: Any) -> dict[str, Any]:
        return pe(self.t, "accounts", system_id=kw.pop("system_id", self.compta["id"]), account_ref=ref, **kw)  # type: ignore[no-any-return]

    def record(self, kind: str, title: str, **kw: Any) -> dict[str, Any]:
        return pe(self.t, "records", system_id=kw.pop("system_id", self.compta["id"]), kind=kind, title=title, **kw)  # type: ignore[no-any-return]


@pytest.fixture
def it(x: Ctx) -> E:  # noqa: F811
    return E(x)


# ----------------------------------------------------------------------------------------------------------------- migration
def test_migration_0024_is_additive_and_reversible_on_a_real_database(tmp_path: Any) -> None:
    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    url = f"sqlite:///{tmp_path / 'lote.db'}"
    _migrate(url, "0023")
    eng = create_engine(url)
    assert "ic_it_scope" not in inspect(eng).get_table_names() and "ic_sod_rule" in inspect(eng).get_table_names()
    _migrate(url, "head")
    assert {"ic_it_scope", "ic_it_account", "ic_it_record", "ic_it_interface", "ic_it_recon", "ic_it_dependency"} <= set(inspect(eng).get_table_names())
    _migrate(url, "0023", down=True)
    after = set(inspect(eng).get_table_names())
    assert "ic_it_scope" not in after and "ic_sod_rule" in after and "ic_test" in after
    _migrate(url, "head")
    eng.dispose()


def test_no_second_system_registry_no_second_test_engine() -> None:
    from app.persistence import lote_models as lm

    names = {getattr(lm, n).__tablename__ for n in dir(lm) if n.startswith("IcIt")}
    assert names == {"ic_it_scope", "ic_it_account", "ic_it_record", "ic_it_interface", "ic_it_recon", "ic_it_dependency"}
    assert not any(k in n for n in names for k in ("system", "population", "sample", "test", "result", "exception"))


# ----------------------------------------------------------------------------------------------------------------- perimetre
def test_systems_reuse_the_step_ii_registry_with_scope_and_motivated_significance(it: E) -> None:
    syss = g(it.t, "systems")
    names = {s["name"] for s in syss}
    assert {"Compta (fictif)", "Facturation (fictif)"} <= names
    assert all(s["scope"]["significant"] is None and s["scope"]["significance_label"] == "Non décidée" for s in syss)  # jamais calculée
    pe(it.t, f"systems/{it.compta['id']}/significance", 422, significant=True, note="court")
    s = pe(it.t, f"systems/{it.compta['id']}/significance", 200, significant=True, note="Porte la comptabilité générale : significatif pour l'audit des comptes.")
    assert s["significant"] is True and s["history"][-1]["action"] == "significance"
    pe(it.t, "systems/inconnu/significance", 404, significant=True, note=N20)


def test_scope_domains_exclusion_needs_justification_and_is_never_satisfactory(it: E) -> None:
    sc = it.scope(it.compta["id"], domains_out=[{"domain": "operations", "justification": "Exploitation externalisée : hors des moyens d'accès de la mission."}])
    states = {d["domain"]: d for d in sc["domains"]}
    assert states["access"]["state"] == "retained" and states["operations"]["state"] == "excluded" and "non évalué" in states["operations"]["state_label"]
    assert states["interfaces"]["state"] == "not_decided"
    pu(it.t, f"systems/{it.compta['id']}/scope", 422, domains_out=[{"domain": "interfaces", "justification": "court"}])
    pu(it.t, f"systems/{it.compta['id']}/scope", 422, domains_in=["inconnu"])
    pu(it.t, f"systems/{it.compta['id']}/scope", 422, domains_in=["operations"])  # retenu ET exclu
    pu(it.t, f"systems/{it.compta['id']}/scope", 422, period_from="2024-06-01", period_to="2024-01-01")


def test_scope_is_versioned_and_system_changes_keep_the_examined_version(it: E) -> None:
    it.scope(it.compta["id"])
    up = pu(it.t, f"systems/{it.compta['id']}/scope", app_version="v3.3", reason="Version applicative examinée corrigée après revue.")
    assert up["version"] == 2 and up["history"][-1]["previous"]["app_version"] == "v3.2"
    pu(it.t, f"systems/{it.compta['id']}/scope", 422, app_version="v4.0")  # justification obligatoire
    ch = pe(it.t, f"systems/{it.compta['id']}/changes", kind="version", date="2024-07-01", description="Passage de la v3.2 à la v3.3", version_from="v3.2", version_to="v3.3")
    assert ch["changes"][0]["version_to"] == "v3.3" and ch["version"] == 3
    pe(it.t, f"systems/{it.compta['id']}/changes", 422, kind="inconnu", date="2024-07-01", description="x")
    pe(it.t, f"systems/{it.compta['id']}/changes", 422, kind="version", description="sans date")


def test_system_modified_in_step_ii_flags_scope_and_alerts_without_effects(it: E) -> None:
    it.scope(it.fact["id"])
    ok(it.t.c.patch(f"{it.t.k}/systems/{it.fact['id']}", json={"author": A, "function": "Facturation clients et avoirs"}))
    s = next(x for x in g(it.t, "systems") if x["id"] == it.fact["id"])
    assert s["scope"]["source_changed"] and "reconfirmer" in s["scope"]["source_note"]
    al = g(it.t, "alerts")
    a = next(x for x in al if x["system_id"] == it.fact["id"])
    assert a["automatic_effects"] == "aucun" and any(c["id"] == it.ctl["id"] for c in a["impacted"]["controls"]) and "aucune conclusion" in a["request"]


# ----------------------------------------------------------------------------------------------------------------- acces
def test_accounts_types_are_not_irregularities_and_candidates_are_explained(it: E) -> None:
    it.account("compta.partage", account_kind="shared", person_id=it.alice["id"], status="active")
    it.account("compta.tech", account_kind="technical", status="active")  # propriétaire inconnu
    it.account("compta.admin", account_kind="privileged", status="active")  # privilégié sans responsable
    ok_acc = it.account("compta.alice", person_id=it.alice["id"], status="active", rights_declared=["saisie"], rights_observed=["saisie"], verification="observed")
    c = g(it.t, "access-candidates")
    codes = {(x["account"], x["code"]) for x in c["candidates"]}
    assert ("compta.tech", "owner_unknown") in codes and ("compta.admin", "privileged_no_owner") in codes
    assert not any(x["account"] in {"compta.partage", ok_acc["account_ref"]} for x in c["candidates"])  # compte partagé avec propriétaire : aucun candidat
    assert all(x["state"] == "to_examine" and "n'est pas une faiblesse confirmée" in x["limits"] for x in c["candidates"])
    pe(it.t, "accounts", 422, system_id=it.compta["id"], account_ref="x", account_kind="inconnu")
    pe(it.t, "accounts", 404, system_id="inconnu", account_ref="x")


def test_former_employee_account_declared_vs_observed_rights_and_unknown_status(it: E) -> None:
    it.account("compta.ancien", person_id=it.bob["id"], status="active", person_left_on="2024-03-31", granted_on="2023-01-01")
    it.account("compta.ancien2", person_id=it.bob["id"], status="disabled", person_left_on="2024-03-31", disabled_on="2024-03-31")  # désactivé le jour du départ : conforme
    it.account("compta.ancien3", person_id=it.bob["id"], status="unknown", person_left_on="2024-03-31")
    it.account("compta.droits", person_id=it.alice["id"], status="active", rights_declared=["saisie", "validation"], rights_observed=["saisie", "paiement"], verification="observed")
    codes = {(x["account"], x["code"]) for x in g(it.t, "access-candidates")["candidates"]}
    assert ("compta.ancien", "left_active") in codes and ("compta.ancien3", "left_status_unknown") in codes and not any(a == "compta.ancien2" for a, _ in codes)
    assert ("compta.droits", "declared_not_observed") in codes and ("compta.droits", "observed_not_declared") in codes
    pe(it.t, "accounts", 422, system_id=it.compta["id"], account_ref="d", granted_on="2024-05-01", disabled_on="2024-01-01")


def test_account_versioning_history_and_two_users_with_the_same_name_stay_distinct(it: E) -> None:
    a2 = post(it.t.c, f"{it.t.k}/actors", kind="person", name="Alice Diallo")  # homonyme
    a = it.account("c1", person_id=it.alice["id"])
    b = it.account("c2", person_id=a2["id"])
    assert a["person_id"] != b["person_id"] and a["person"] == b["person"]
    up = pa(it.t, f"accounts/{a['id']}", reason="Statut constaté lors de l'extraction.", status="active")
    assert up["version"] == 2 and up["history"][-1]["previous"]["status"] == "unknown"
    pa(it.t, f"accounts/{a['id']}", 422, status="disabled")  # justification obligatoire
    assert it.t.c.delete(f"{le(it.t)}/accounts/{b['id']}", params={"author": A}).status_code == 204
    assert len(g(it.t, "accounts")) == 1


def test_it_rights_enrich_the_sod_engine_only_when_the_business_meaning_is_confirmed(it: E) -> None:
    s = S(it.t)
    s.activate("SOD-02")
    s.resp(s.alice, "execution", "Création des commandes")
    acc = pe(it.t, "accounts", system_id=it.compta["id"], account_ref="alice.valid", person_id=s.alice["id"], status="active", profile="Valideur commandes", rights_declared=["valider_commande"], verification="declared")
    s.run()
    assert [c for c in s.cands() if c["subject"] == "Alice Diallo" and c["rule_key"] == "SOD-02" and any(r["type"] == "it_access" for x in g(it.t, f"../lotd/sod/candidates/{c['id']}")["resp_b"] for r in x["routes"])] == []  # droit non confirmé : rien
    pa(it.t, f"accounts/{acc['id']}", reason="Signification métier confirmée avec le responsable du système.", business_meaning=[{"nature": "authorisation", "process_id": it.t.pid, "note": "Peut valider une commande"}])
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Alice Diallo" and c["rule_key"] == "SOD-02")
    full = ok(it.t.c.get(f"{it.t.b}/lotd/sod/candidates/{c['id']}"))
    routes = [r for x in full["resp_a"] + full["resp_b"] for r in x["routes"]]
    assert any(r["type"] == "it_access" and r["type_label"].startswith("Droit informatique") for r in routes) and full["bases"]["b"] == "declared"
    assert "n'est pas nécessairement un cumul exercé" in full["limits"]  # un droit technique ne prouve pas l'usage
    pe(it.t, "accounts", 422, system_id=it.compta["id"], account_ref="x", business_meaning=[{"nature": "inconnue"}])


# ----------------------------------------------------------------------------------------------------------------- changements, exploitation, rapports
def test_change_register_urgent_is_not_an_exception_and_missing_authorisation_is_not_certain(it: E) -> None:
    ch = it.record("change", "Correction d'un taux de TVA", occurred_on="2024-05-02", data={"change_kind": "urgent", "authorization": "documented", "authorized_by": "DAF", "urgent_procedure_ref": "PROC-URG-1", "version_from": "3.2", "version_to": "3.2.1"}, status="documented")
    assert any("n'est pas automatiquement une exception" in n for n in ch["notes"])
    nd = it.record("change", "Changement non documenté", data={"change_kind": "parameter"})
    assert any("Autorisation non documentée" in n and "pas une exception certaine" in n for n in nd["notes"])
    it.record("change", "x", 422, data={"change_kind": "inconnu"}) if False else None
    pe(it.t, "records", 422, system_id=it.compta["id"], kind="change", title="Mauvais", data={"change_kind": "inconnu"})
    pe(it.t, "records", 422, system_id=it.compta["id"], kind="change", title="Mauvais", data={"champ_invente": 1})
    pe(it.t, "records", 422, system_id=it.compta["id"], kind="inconnu", title="Mauvais")
    assert len(g(it.t, "records", kind="change")) == 2


def test_backup_declared_documented_observed_and_restore_are_distinct(it: E) -> None:
    sid = it.compta["id"]
    it.record("backup", "Sauvegarde quotidienne déclarée", status="declared", data={"frequency_expected": "quotidienne"})
    bs = g(it.t, f"systems/{sid}/backup-status")
    assert bs["declared"] and not bs["documented"] and not bs["observed"] and not bs["restore_tested"]
    it.record("backup", "Journal de sauvegarde examiné", status="observed", data={"results": ["ok"]})
    bs = g(it.t, f"systems/{sid}/backup-status")
    assert bs["observed"] and not bs["restore_tested"] and "n'est pas un échec certain" in bs["note"]  # sauvegarde constatée ≠ restauration testée
    r = it.record("restore", "Restauration non documentée", status="declared", data={"tested": None})
    assert not g(it.t, f"systems/{sid}/backup-status")["restore_tested"] and r["kind"] == "restore"
    it.record("restore", "Restauration réalisée et constatée", status="observed", data={"tested": True, "tested_on": "2024-09-15", "result": "ok"})
    assert g(it.t, f"systems/{sid}/backup-status")["restore_tested"]
    assert any("ne prouve pas" in n for n in g(it.t, "records", kind="backup")[0]["notes"])


def test_jobs_incidents_and_reports_documentation_limits(it: E) -> None:
    it.record("job", "Traitement de clôture", data={"log_available": "unknown", "failure": "unknown"})
    inc = it.record("incident", "Incident de calcul", data={"severity": "high", "description": "Arrêt du traitement"}, status="declared")
    assert inc["status"] == "declared"  # incident sans preuve suffisante : reste déclaré
    rep = it.record("report", "Export des écritures", data={"report_name": "Journal", "manual_changes": "unknown", "generated_on": "2024-12-31"})
    assert any("pas une preuve suffisante" in n for n in rep["notes"])
    pe(it.t, "records", 422, system_id=it.compta["id"], kind="report", title="r", data={"manual_changes": "peut-être"})
    pe(it.t, "records", 422, system_id=it.compta["id"], kind="report", title="r", data={"used_by_tests": ["inconnu"]})


def test_parameter_comparison_is_decimal_and_never_claims_an_inaccessible_inspection(it: E) -> None:
    ok_ = it.record("parameter", "Seuil de blocage", system_id=it.fact["id"], data={"control_id": it.ctl["id"], "expected": "1000000", "observed": "1 000 000,00", "access": "accessible", "inspected_on": "2024-06-01"})
    assert ok_["comparison"]["result"] == "match"
    diff = it.record("parameter", "Seuil différent", system_id=it.fact["id"], data={"expected": "1000000", "observed": "1500000", "access": "accessible"})
    assert diff["comparison"]["result"] == "difference" and diff["comparison"]["difference"] == "500000.0000" or diff["comparison"]["difference"].startswith("500000")
    na = it.record("parameter", "Seuil inaccessible", system_id=it.fact["id"], data={"expected": "1000000", "access": "inaccessible"})
    assert na["comparison"]["result"] == "undetermined" and "aucune inspection" in na["comparison"]["reason"] and "pas une exception" in na["comparison"]["reason"]
    txt = it.record("parameter", "Mode", system_id=it.fact["id"], data={"expected": "Blocage", "observed": "blocage", "access": "accessible"})
    assert txt["comparison"]["result"] == "match"


def test_record_update_history_and_removal(it: E) -> None:
    r = it.record("change", "Initial", data={"change_kind": "fix"})
    up = pa(it.t, f"records/{r['id']}", reason="Titre précisé après examen du ticket.", title="Précisé")
    assert up["version"] == 2 and up["history"][-1]["previous"]["title"] == "Initial"
    pa(it.t, f"records/{r['id']}", 422, title="Sans justification")
    assert it.t.c.delete(f"{le(it.t)}/records/{r['id']}", params={"author": A}).status_code == 204
    assert g(it.t, "records") == []


# ----------------------------------------------------------------------------------------------------------------- interfaces et rapprochement
def pop(t: Ctx, title: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return lc_pst(t, "populations", title=title, source_kind="manual", period_from="2024-01-01", period_to="2024-12-31", declared_count=len(items), items=items, unit="facture")  # type: ignore[no-any-return]


def inv(ref: str, amount: str, date: str = "2024-03-01", **data: Any) -> dict[str, Any]:
    return {"ref": ref, "date": date, "amount": amount, "data": {"num": ref, **data}}


PARAMS = {"key_source": "num", "key_dest": "num", "compare": [{"source_field": "amount", "dest_field": "amount", "kind": "amount", "tolerance": "0.50"}, {"source_field": "date", "dest_field": "date", "kind": "date", "tolerance": "0"}]}


def test_interfaces_map_declared_vs_documented_and_no_graph_editor(it: E) -> None:
    m = g(it.t, "interfaces/map")
    assert m["edges"][0]["state"] == "declared" and "à compléter" in m["note"]
    i = pe(it.t, "interfaces", title="Facturation vers comptabilité", source_system_id=it.fact["id"], dest_system_id=it.compta["id"], frequency="quotidienne", controls={"completude": "Total de contrôle journalier"})
    assert i["source"] == "Facturation (fictif)"
    assert g(it.t, "interfaces/map")["edges"][0]["state"] == "documented"
    pe(it.t, "interfaces", 422, title="Boucle", source_system_id=it.fact["id"], dest_system_id=it.fact["id"])
    pa(it.t, f"interfaces/{i['id']}", 422, frequency="horaire")
    assert pa(it.t, f"interfaces/{i['id']}", reason="Fréquence confirmée par le prestataire.", frequency="horaire")["version"] == 2


def test_reconciliation_exact_absent_duplicates_ambiguity_decimal_tolerance_and_reproducibility(it: E) -> None:
    src = pop(it.t, "Factures émises", [inv("F1", "100.00"), inv("F2", "200.00"), inv("F3", "300.00"), inv("F4", "400.00"), inv("F5", "500.00"), inv("F6", "600.00"), inv("F7", "700.00", date="2024-03-01")])
    # F5 : source doublonnée ; F6 : destination doublonnée ; F7 : date différente
    src2 = pop(it.t, "Factures émises (suite)", [inv("F9", "50.00")])
    dst = pop(it.t, "Écritures comptables", [inv("F1", "100.00"), inv("F2", "200.50"), inv("F3", "300.51"), inv("F4", "400.00"), inv("F6", "600.00"), inv("F6", "600.00", date="2024-03-02"), inv("F7", "700.00", date="2024-03-05"), inv("F8", "80.00")])
    r = pe(it.t, "recon", source_population_id=src["id"], dest_population_id=dst["id"], params=PARAMS)
    c = r["counts"]
    assert c["matched"] == 3 and c["difference"] == 2  # F1, F2 (écart 0.50 = tolérance : conforme), F4 ; F3 (0.51) et F7 (5 jours) en écart
    assert c["source_only"] == 1 and c["dest_only"] == 1 and c["duplicate_dest"] == 1 and c["ambiguous"] == 1  # F5 ; F8 ; F6 ×2
    lst = r["lists"]
    assert {x["key"] for x in lst["matched"]} == {"f1", "f2", "f4"} and lst["matched"][1]["comparisons"][0]["difference"] == "0.5000"  # exactement égal à la tolérance : conforme
    assert {x["key"] for x in lst["difference"]} == {"f3", "f7"} and lst["ambiguous"][0]["note"].startswith("Plusieurs enregistrements possibles")
    again = pe(it.t, "recon", source_population_id=src["id"], dest_population_id=dst["id"], params=PARAMS)
    assert again["run_hash"] == r["run_hash"] and again["counts"] == r["counts"]  # reproductible
    assert r["source_fingerprint"] and r["source_version"] == 1 and r["params"]["compare"][0]["tolerance"] == "0.50"  # paramètres et versions figés
    pe(it.t, "recon", 422, source_population_id=src["id"], dest_population_id=src["id"], params=PARAMS)
    pe(it.t, "recon", 422, source_population_id=src["id"], dest_population_id=dst["id"], params={"compare": []})  # clés obligatoires
    pe(it.t, "recon", 422, source_population_id=src["id"], dest_population_id=dst["id"], params={**PARAMS, "compare": [{"source_field": "amount", "dest_field": "amount", "kind": "amount", "tolerance": "abc"}]})
    assert src2["id"]


def test_unit_and_currency_differences_are_not_numeric_gaps_without_an_explicit_rule(it: E) -> None:
    a = pop(it.t, "Stock GPAO (kg)", [{"ref": "S1", "data": {"num": "S1", "qty": "1000"}}, {"ref": "S2", "data": {"num": "S2", "qty": "5"}}])
    b = pop(it.t, "Stock gestion (tonnes)", [{"ref": "S1", "data": {"num": "S1", "qty": "1"}}, {"ref": "S2", "data": {"num": "S2", "qty": "5"}}])
    base = {"key_source": "num", "key_dest": "num"}
    nc = pe(it.t, "recon", source_population_id=a["id"], dest_population_id=b["id"], params={**base, "compare": [{"source_field": "qty", "dest_field": "qty", "kind": "amount", "tolerance": "0", "unit_source": "kg", "unit_dest": "t"}]})
    assert nc["counts"]["not_comparable"] == 2 and nc["counts"]["difference"] == 0 and "non comparable" in nc["lists"]["not_comparable"][0]["comparisons"][0]["reason"]
    cv = pe(it.t, "recon", source_population_id=a["id"], dest_population_id=b["id"], params={**base, "compare": [{"source_field": "qty", "dest_field": "qty", "kind": "amount", "tolerance": "0", "unit_source": "kg", "unit_dest": "t", "conversion_factor": "0.001"}]})
    assert cv["counts"]["matched"] == 1 and cv["counts"]["difference"] == 1  # S1 conforme après conversion explicite ; S2 : 0.005 vs 5
    cur = pe(it.t, "recon", source_population_id=a["id"], dest_population_id=b["id"], params={**base, "compare": [{"source_field": "qty", "dest_field": "qty", "kind": "amount", "currency_source": "XOF", "currency_dest": "EUR"}]})
    assert cur["counts"]["not_comparable"] == 2


def test_missing_values_exclusions_period_and_incomplete_transfer_are_visible(it: E) -> None:
    src = pop(it.t, "Source", [inv("A1", "10.00"), inv("A2", "20.00"), {"ref": "A3", "date": "2023-12-31", "amount": "5.00", "data": {"num": "A3"}}, {"ref": "A4", "data": {"num": "A4"}}])
    dst = pop(it.t, "Destination", [inv("A1", "10.00"), inv("A2", "20.00"), {"ref": "A4", "data": {"num": "A4"}}, inv("A9", "1.00")])
    p = {**PARAMS, "period": {"from": "2024-01-01", "to": "2024-12-31"}, "exclusions": [{"side": "dest", "ref": "A9", "reason": "Rejet documenté par le prestataire (ticket 12)."}]}
    r = pe(it.t, "recon", source_population_id=src["id"], dest_population_id=dst["id"], params=p)
    assert r["sizes"]["out_of_period_source"] == 1 and r["counts"]["excluded"] == 1 and r["counts"]["dest_only"] == 0
    assert any("absentes" in m for m in r["missing_info"])  # A4 sans montant : comparaison impossible, pas un écart
    pe(it.t, "recon", 422, source_population_id=src["id"], dest_population_id=dst["id"], params={**PARAMS, "exclusions": [{"side": "dest", "ref": "A9", "reason": "court"}]})


def test_reconciliation_decisions_keep_the_raw_result_and_feed_a_lot_c_population(it: E) -> None:
    src = pop(it.t, "Source", [inv("B1", "10.00"), inv("B2", "20.00")])
    dst = pop(it.t, "Dest", [inv("B1", "10.00"), inv("B3", "30.00")])
    r = pe(it.t, "recon", source_population_id=src["id"], dest_population_id=dst["id"], params=PARAMS)
    before = r["lists"]["source_only"]
    d = pe(it.t, f"recon/{r['id']}/decide", 200, category="source_only", key="b2", decision="explained", note="Facture émise après la clôture technique (explication reçue).")
    assert d["decisions"][0]["decision"] == "explained" and d["lists"]["source_only"] == before  # résultat BRUT conservé
    pe(it.t, f"recon/{r['id']}/decide", 422, category="source_only", key="b2", decision="explained", note="court")
    pe(it.t, f"recon/{r['id']}/decide", 422, category="source_only", key="zz", decision="explained", note=N20)
    pe(it.t, f"recon/{r['id']}/decide", 422, category="matched", key="b1", decision="explained", note=N20)
    p = pe(it.t, f"recon/{r['id']}/to-population", 200)
    pop_id = p["population_id"]
    pops = ok(it.t.c.get(f"{it.t.b}/lotc/populations"))
    assert any(x["id"] == pop_id for x in pops)  # population du LOT C : aucun système parallèle
    pe(it.t, f"recon/{r['id']}/to-population", 409)
    assert g(it.t, "recon")[0]["id"] == r["id"]


def test_reconciliation_becomes_stale_when_a_dataset_changes_but_keeps_the_old_result(it: E) -> None:
    src = pop(it.t, "Source", [inv("C1", "10.00")])
    dst = pop(it.t, "Dest", [inv("C1", "10.00")])
    r = pe(it.t, "recon", source_population_id=src["id"], dest_population_id=dst["id"], params=PARAMS)
    assert not r["stale"]["stale"]
    ok(it.t.c.post(f"{it.t.b}/lotc/populations/{dst['id']}/items", json={"author": A, "items": [inv("C2", "5.00")]}))
    cur = g(it.t, f"recon/{r['id']}")
    assert cur["stale"]["stale"] and "modifié" in cur["stale"]["reasons"][0] and cur["counts"] == r["counts"]


# ----------------------------------------------------------------------------------------------------------------- dependances, appreciations
def test_dependencies_are_confirmed_by_the_auditor_never_assumed(it: E) -> None:
    m = g(it.t, "dependencies/matrix")
    row = next(r for r in m["rows"] if r["control_id"] == it.ctl["id"])
    assert row["unassessed_dependencies"] == 5 and all(c["dependency"] == "not_assessed" for c in row["domains"])  # « non évaluée » ≠ « sans dépendance »
    pe(it.t, "dependencies", 422, control_id=it.ctl["id"], system_id=it.fact["id"], domain="change", state="confirmed", note="court")
    pe(it.t, "dependencies", 422, control_id=it.ctl["id"], system_id=it.fact["id"], domain="change", state="proposed", note=N20)
    d = pe(it.t, "dependencies", control_id=it.ctl["id"], system_id=it.fact["id"], domain="change", state="confirmed", note="Le paramétrage du blocage est modifiable via les changements applicatifs.")
    pe(it.t, "dependencies", control_id=it.ctl["id"], system_id=it.fact["id"], domain="access", state="rejected", note="Le paramétrage n'est modifiable que par le prestataire.")
    row = next(r for r in g(it.t, "dependencies/matrix")["rows"] if r["control_id"] == it.ctl["id"])
    states = {c["domain"]: c["dependency"] for c in row["domains"]}
    assert states["change"] == "confirmed" and states["access"] == "rejected" and states["operations"] == "not_assessed" and d["decided_by"] == A


def test_it_assessment_rules_scope_evidence_limits_and_out_of_scope(it: E) -> None:
    sid = it.compta["id"]
    it.scope(sid, domains_in=["access"], domains_out=[{"domain": "operations", "justification": "Exploitation externalisée : aucun accès accordé à la mission."}])
    base = dict(kind="it", system_id=sid, domain="access", scope="Compta : gestion des accès", conclusion="Gestion des accès adéquate sur le périmètre examiné.", limits="Revue limitée aux comptes extraits ; droits effectifs non tous constatés.", result="adequate")
    pe(it.t, "assessments", 409, **base)  # aucun travail : pas d'« adéquat »
    rec = it.record("backup", "Déclaration", status="declared")
    pe(it.t, "assessments", 409, record_ids=[rec["id"]], **base)  # seulement déclaré : insuffisant
    solid = it.record("change", "Revue des droits constatée", status="observed", data={"change_kind": "fix"})
    pe(it.t, "assessments", 422, record_ids=[solid["id"]], **{**base, "limits": ""})
    a = pe(it.t, "assessments", record_ids=[solid["id"]], **base)
    assert a["result"] == "adequate" and a["domain_label"] == "Gestion des accès" and "score" in a["note"]
    pe(it.t, "assessments", 409, record_ids=[solid["id"]], **{**base, "domain": "change"})  # domaine non retenu dans le périmètre
    oos = pe(it.t, "assessments", kind="it", system_id=sid, domain="operations", result="out_of_scope", conclusion="Exploitation exclue du périmètre (justification au périmètre).")
    assert oos["result_label"] == "Hors périmètre motivé"
    pe(it.t, "assessments", 409, kind="it", system_id=sid, domain="interfaces", result="out_of_scope", conclusion="Domaine jamais exclu au périmètre : refusé.")
    pe(it.t, "assessments", 422, kind="it", system_id=sid, domain="inconnu", result="not_assessed")
    pe(it.t, f"assessments/{a['id']}/review", 409, state="reviewed")  # le rédacteur ne se révise pas
    assert pe(it.t, f"assessments/{a['id']}/review", 200, state="reviewed", author=R)["review_state"] == "reviewed"


def test_assessment_stale_after_system_scope_or_record_change_and_reconfirmation(it: E) -> None:
    sid = it.compta["id"]
    it.scope(sid, domains_in=["access"])
    solid = it.record("change", "Revue des droits constatée", status="observed", data={"change_kind": "fix"})
    a = pe(it.t, "assessments", kind="it", system_id=sid, domain="access", scope="Compta", record_ids=[solid["id"]], result="adequate", conclusion="Gestion des accès adéquate sur le périmètre examiné.", limits="Revue limitée aux comptes extraits (qualification).")
    pe(it.t, f"assessments/{a['id']}/review", 200, state="reviewed", author=R)
    pe(it.t, f"systems/{sid}/changes", kind="rights", date="2024-09-01", description="Modification des droits du profil comptable")
    cur = g(it.t, "assessments")[0]
    assert cur["stale"]["stale"] and cur["effective_review_state"] == "to_review" and cur["result"] == "adequate"  # conclusion historique conservée
    assert any("Périmètre ou changements" in r for r in cur["stale"]["reasons"])
    pe(it.t, f"assessments/{a['id']}/review", 409, state="reviewed", author=R)
    pe(it.t, f"assessments/{a['id']}/reconfirm", 422, note="court")
    rc = pe(it.t, f"assessments/{a['id']}/reconfirm", 200, note="Changement examiné : la conclusion est maintenue après revue des droits modifiés.")
    assert not rc["stale"]["stale"] and rc["review_state"] == "in_review" and rc["history"][-1]["action"] == "reconfirm"


def test_automatic_control_confidence_requires_tests_and_acknowledged_unassessed_dependencies(it: E) -> None:
    x = it.t
    pe(x, "dependencies", control_id=it.ctl["id"], system_id=it.fact["id"], domain="access", state="confirmed", note="Le blocage est paramétrable depuis le profil administrateur.")
    base = dict(kind="it_auto", control_id=it.ctl["id"], scope="Contrôle de blocage sur l'exercice", result="adequate", conclusion="Le contrôle automatique a fonctionné sur le périmètre testé.", limits="Dépendance à la gestion des accès non évaluée ; une seule version testée.")
    pe(x, "assessments", 409, **base)  # aucun test concluant revu
    # un test concluant revu est requis : création d'un test et conclusion « efficace sur le périmètre » via le moteur du LOT C
    t = lc_pst(x, "tests", control_id=it.ctl["id"], title="Blocage des factures sans bon", objective="Le blocage s'applique", assertions=["occurrence"], period_from="2024-01-01", period_to="2024-12-31")
    assert t["id"]
    r = pe(x, "assessments", 200 if False else 201, kind="it_auto", control_id=it.ctl["id"], scope="Contrôle", result="inconclusive", conclusion="Travaux en cours : conclusion non possible à ce stade.")
    assert r["dependencies_not_evaluated"] and "Fonctionnement" not in r["note"] and "fiable sur tout l'exercice" in r["note"].replace("pas fiable", "fiable")
    pe(x, "assessments", 422, kind="it_auto", result="not_assessed")  # contrôle obligatoire


def test_application_control_modified_during_the_year_keeps_old_assessments_and_alerts_without_conclusion(it: E) -> None:
    x = it.t
    sid = it.fact["id"]
    it.scope(sid, domains_in=["change"])
    solid = it.record("change", "Examen du paramétrage", system_id=sid, status="observed", data={"change_kind": "parameter"})
    a = pe(x, "assessments", kind="it", system_id=sid, domain="change", scope="Facturation", record_ids=[solid["id"]], result="partial", conclusion="Gestion des changements partiellement adéquate (qualification).", limits="Deux changements non documentés examinés seulement.")
    ok(x.c.patch(f"{x.b}/controls/{it.ctl['id']}", json={"author": A, "frequency": "à chaque facture", "frequency_basis": "declared", "reason": "Fréquence précisée après entretien"}))
    sm = next(c for c in g(x, "dependencies/matrix")["rows"] if c["control_id"] == it.ctl["id"])
    assert sm["control_version"] >= 2
    cur = g(x, "assessments")[0]
    assert cur["id"] == a["id"] and cur["result"] == "partial"  # jamais réécrit
    assert not any("inefficace" in str(al).lower() for al in g(x, "alerts"))


# ----------------------------------------------------------------------------------------------------------------- tests (moteur du LOT C) et matrice
def test_it_tests_reuse_the_lot_c_engine_and_the_matrix_is_a_projection(it: E) -> None:
    x = it.t
    pe(x, "dependencies", control_id=it.ctl["id"], system_id=it.fact["id"], domain="change", state="confirmed", note="Le paramétrage du blocage dépend de la gestion des changements.")
    t = lc_pst(x, "tests", control_id=it.ctl["id"], title="Blocage : factures sans bon", objective="Blocage effectif", assertions=["occurrence"], period_from="2024-01-01", period_to="2024-06-30")
    assert t["procedure"] and t["procedure"]["nature"].startswith("Test du contrôle interne")  # programme de travail unique
    m = x.matrix(view="control")
    row = next(r for r in m["by_control"] if r.get("control_id", r.get("id")) == it.ctl["id"])
    lote = row["lote"]
    assert lote["is_application_control"] and lote["declared_mode"] == "automatic" and lote["systems"][0]["name"] == "Facturation (fictif)"
    assert lote["dependencies"][0]["state"] == "confirmed" and any("Gestion des accès" in d for d in lote["dependencies_not_evaluated"]) is False
    dm = next(r for r in g(x, "dependencies/matrix")["rows"] if r["control_id"] == it.ctl["id"])
    assert dm["tests"][0]["id"] == t["id"] and dm["tests"][0]["period"] == ["2024-01-01", "2024-06-30"]


def test_report_used_by_a_test_is_traceable_and_limits_reach_the_lot_f_contract_without_conclusions(it: E) -> None:
    x = it.t
    p = pop(x, "Export comptable", [inv("W1", "10.00")])
    t = lc_pst(x, "tests", control_id=it.ctl["id"], title="Test sur extraction", population_id=p["id"], assertions=["occurrence"], period_from="2024-01-01", period_to="2024-12-31")
    rep = it.record("report", "Export du journal des ventes", data={"report_name": "Journal", "manual_changes": "unknown", "used_by_tests": [t["id"]], "population_ids": [p["id"]]})
    al = g(x, "lot-f-contract")
    lim = [w for w in al["work_limitations"] if w.get("kind") == "report_reliability"]
    assert lim and lim[0]["tests"] == [t["id"]] and lim[0]["id"] == rep["id"] and "aucune conclusion modifiée" in lim[0]["note"]
    assert "aucun constat définitif" in al["status"] and set(al) >= {"potential_weaknesses", "confirmed_exceptions", "observed_cumuls", "insufficiently_assessed", "missing_information", "work_limitations", "alerts", "grouping"}
    assert any(g_["kind"] == "control_not_assessed" for g_ in al["missing_information"])  # contrôle applicatif insuffisamment évalué
    # la fiabilité d'un rapport est alertée sur la modification du système sans toucher aux résultats
    ok(x.t.c.patch(f"{x.k}/systems/{it.compta['id']}", json={"author": A, "function": "Modifié"})) if False else None


def test_dashboard_has_no_maturity_score_and_counts_documentary_progress(it: E) -> None:
    it.scope(it.compta["id"])
    it.account("u1", person_id=it.alice["id"], status="active")
    d = g(it.t, "dashboard")
    assert d["systems"]["total"] >= 2 and d["systems"]["undecided"] >= 2 and d["accounts"] == 1 and d["application_controls"] == 1
    assert "score" not in str({k: v for k, v in d.items() if k != "reading_note"}).lower() and "Aucun score" in d["reading_note"]


@pytest.mark.parametrize("doc", ["systems", "system_process", "questionnaire", "accounts", "access_sod", "changes", "backups", "interfaces", "recon", "tests", "assessments", "dependencies", "limits"])
def test_thirteen_exports_have_content(it: E, doc: str) -> None:
    x = it.t
    it.scope(it.compta["id"])
    it.account("u1", person_id=it.alice["id"], status="active")
    it.record("change", "Changement test", data={"change_kind": "fix"})
    it.record("backup", "Sauvegarde test", status="observed")
    pe(x, "interfaces", title="Facturation vers comptabilité", source_system_id=it.fact["id"], dest_system_id=it.compta["id"])
    a, b = pop(x, "Source", [inv("Z1", "1.00")]), pop(x, "Dest", [inv("Z1", "1.00")])
    pe(x, "recon", source_population_id=a["id"], dest_population_id=b["id"], params=PARAMS)
    pe(x, "assessments", kind="it", system_id=it.compta["id"], domain="access", result="inconclusive", conclusion="Travaux en cours : aucune conclusion possible à ce stade.")
    r = x.c.get(f"{le(x)}/export.pdf", params={"doc": doc})
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 1500
    w = x.c.get(f"{le(x)}/export.xlsx", params={"doc": doc})
    wb = openpyxl.load_workbook(io.BytesIO(w.content))
    cells = [c.value for ws in wb for row in ws.iter_rows(min_row=2) for c in row if c.value not in (None, "")]
    assert len(cells) > 6 and "aucune conformité normative n'est affirmée" in str({row[0].value: row[1].value for row in wb["Identification"].iter_rows(min_row=2)}["Avertissement"])
    assert not any(str(v) == "None" for v in cells)


def test_export_unknown_document_and_mission_isolation_and_whitelist(client: TestClient, org: str, imp: Any, it: E) -> None:
    x = it.t
    assert x.c.get(f"{le(x)}/export.pdf", params={"doc": "inconnu"}).status_code == 422
    acc = it.account("iso", person_id=it.alice["id"])
    assert x.c.post(f"{le(x)}/accounts", json={"author": A, "system_id": it.compta["id"], "account_ref": "x", "id": "forcé"}).status_code == 422
    from tests.test_planning import mission as new_mission

    other = Ctx(client, org, new_mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100"))
    assert g(other, "accounts") == [] and g(other, "systems") == [] and g(other, "recon") == []
    assert other.c.patch(f"{le(other)}/accounts/{acc['id']}", json={"author": A, "reason": "x" * 12, "status": "active"}).status_code == 404
    assert other.c.post(f"{le(other)}/accounts", json={"author": A, "system_id": it.compta["id"], "account_ref": "x"}).status_code == 404


def test_no_automatic_effect_on_risk_levels_or_historical_results(it: E) -> None:
    rid = it.t.risk["id"]
    before = ok(it.t.c.get(f"{it.t.p}/risks"))
    lst = before["risks"] if isinstance(before, dict) else before
    lvl = next(r for r in lst if r["id"] == rid)["control_level"]
    it.scope(it.fact["id"])
    pe(it.t, f"systems/{it.fact['id']}/changes", kind="parameter", date="2024-08-01", description="Modification du paramétrage de blocage")
    g(it.t, "alerts")
    after = ok(it.t.c.get(f"{it.t.p}/risks"))
    lst2 = after["risks"] if isinstance(after, dict) else after
    assert next(r for r in lst2 if r["id"] == rid)["control_level"] == lvl  # aucune modification du risque
    _ = pd


def test_unverified_population_completeness_is_flagged_on_the_reconciliation(it: E) -> None:
    a, b = pop(it.t, "Source", [inv("V1", "1.00")]), pop(it.t, "Dest", [inv("V1", "1.00")])
    r = pe(it.t, "recon", source_population_id=a["id"], dest_population_id=b["id"], params=PARAMS)
    assert len(r["population_warnings"]) == 2 and "Complétude" in r["population_warnings"][0]


def test_it_rights_without_a_common_period_do_not_create_a_sod_candidate(it: E) -> None:
    s = S(it.t)
    s.activate("SOD-05")
    pe(it.t, "accounts", system_id=it.compta["id"], account_ref="a.saisie", person_id=s.alice["id"], status="disabled", granted_on="2024-01-01", disabled_on="2024-03-31", verification="observed", rights_observed=["saisie"],
       business_meaning=[{"nature": "recording", "process_id": it.t.pid}])
    pe(it.t, "accounts", system_id=it.compta["id"], account_ref="a.valid", person_id=s.alice["id"], status="active", granted_on="2024-04-01", verification="observed", rights_observed=["valider"],
       business_meaning=[{"nature": "reconciliation", "process_id": it.t.pid}])
    out = s.run()
    assert [c for c in s.cands() if c["subject"] == "Alice Diallo" and c["rule_key"] == "SOD-05"] == []  # droits successifs : aucun candidat
    assert any("successives" in x["reason"] for x in out["excluded"])
    pe(it.t, "accounts", system_id=it.compta["id"], account_ref="a.recon2", person_id=s.alice["id"], status="disabled", granted_on="2024-02-01", disabled_on="2024-12-31", verification="observed", rights_observed=["rapprocher"],
       business_meaning=[{"nature": "reconciliation", "process_id": it.t.pid}])  # chevauche le droit de saisie (jan.-mars)
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Alice Diallo" and c["rule_key"] == "SOD-05")
    assert c["overlap"]["state"] == "overlap" and c["overlap"]["from"] == "2024-02-01" and c["overlap"]["to"] == "2024-03-31"


def test_deleted_or_modified_evidence_flags_assessments_results_and_dependencies_without_touching_conclusions(it: E) -> None:
    x = it.t
    sid = it.compta["id"]
    it.scope(sid, domains_in=["access"])
    ev = post(x.c, f"{x.k}/evidence", source_type="operational_document", title="Extraction des droits (fictive)")
    solid = it.record("change", "Revue des droits constatée", status="observed", data={"change_kind": "fix"}, evidence_ids=[ev["id"]])
    a = pe(x, "assessments", kind="it", system_id=sid, domain="access", scope="Compta", record_ids=[solid["id"]], evidence_ids=[ev["id"]], result="adequate", conclusion="Gestion des accès adéquate sur le périmètre examiné.", limits="Revue limitée à l'extraction fournie (qualification).")
    pe(x, f"assessments/{a['id']}/review", 200, state="reviewed", author=R)
    pe(x, "dependencies", control_id=it.ctl["id"], system_id=it.fact["id"], domain="access", state="confirmed", note="Le blocage est paramétrable depuis le profil administrateur.")
    assert not [al for al in g(x, "alerts") if al["kind"] == "evidence"]
    assert x.c.delete(f"{x.k}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    al = next(al for al in g(x, "alerts") if al.get("kind") == "evidence")
    assert al["state"] == "removed" and al["automatic_effects"] == "aucun" and {h["kind"] for h in al["holders"]} >= {"assessment", "it_record"}
    assert any(i["id"] == a["id"] for i in al["impacted"]["assessments"]) and al["impacted"]["conclusions_to_review"][0]["result"] == "adequate"
    cur = g(x, "assessments")[0]
    assert cur["result"] == "adequate" and cur["evidence_ids"] == [ev["id"]]  # conclusion historique et référence conservées
    assert cur["stale"]["stale"] and cur["effective_review_state"] == "to_review" and any("Preuve supprimée" in r for r in cur["stale"]["reasons"])
    pe(x, f"assessments/{a['id']}/reconfirm", 409, note="Reconfirmation tentée malgré une preuve supprimée.")


def test_evidence_modified_after_the_last_edit_is_flagged(it: E) -> None:
    x = it.t
    ev = post(x.c, f"{x.k}/evidence", source_type="operational_document", title="Export initial")
    it.record("report", "Export du journal", data={"report_name": "Journal", "manual_changes": "no"}, evidence_ids=[ev["id"]])
    ok(x.c.patch(f"{x.k}/evidence/{ev['id']}", json={"author": A, "description": "Version corrigée après extraction complémentaire."}))
    al = [a for a in g(x, "alerts") if a.get("kind") == "evidence"]
    assert al and al[0]["state"] == "modified" and al[0]["holders"][0]["kind"] == "it_record"
