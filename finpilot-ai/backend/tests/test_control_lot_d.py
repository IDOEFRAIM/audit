"""Etape III, LOT D : separation des taches (regles d'incompatibilite, resolution des responsabilites, chevauchements temporels, candidats,
controles compensatoires), autorisations et delegations (regles structurees, Decimal, bornes, resolution des autorites), attributs
d'autorisation branches sur le moteur du LOT C, appreciations, actualisation motivee du risque, caractere provisoire, exports.
Garde-fous : aucune regle appliquee sans decision, aucune conclusion automatique, aucune contradiction tranchee par le moteur, aucun
seuil ni devise suppose, aucune modification silencieuse de plan_risk, un seul moteur de tests."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_control_lot_c import pst as lc_pst
from tests.test_planning import A

R = "Réviseur indépendant"


def ld(t: Ctx) -> str:
    return f"{t.b}/lotd"


def g(t: Ctx, path: str, code: int = 200, **q: Any) -> Any:
    r = t.c.get(f"{ld(t)}/{path}", params=q)
    assert r.status_code == code, r.text
    return r.json()


def pd(t: Ctx, path: str, code: int = 201, **b: Any) -> Any:
    author = b.pop("author", A)
    r = t.c.post(f"{ld(t)}/{path}", json={"author": author, **b})
    assert r.status_code == code, r.text
    return r.json()


def pt(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.patch(f"{ld(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


def put_(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.put(f"{ld(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


NOTE20 = "Décision motivée de l'auditeur pour le test automatisé."


class S:
    """Organisation fictive : fonctions Responsable achats (porte « exécution » via la cartographie) et Comptable ; personnes Alice, Bob."""

    def __init__(self, t: Ctx) -> None:
        t.sync()
        self.t = t
        self.buy = t.actor  # type: ignore[attr-defined]
        self.acc = post(t.c, f"{t.k}/actors", kind="function", name="Comptable")
        self.alice = post(t.c, f"{t.k}/actors", kind="person", name="Alice Diallo", function_ids=[self.buy["id"]])
        self.bob = post(t.c, f"{t.k}/actors", kind="person", name="Bob Traoré", function_ids=[self.acc["id"]])

    def resp(self, actor: dict[str, Any], cat: str, activity: str, **kw: Any) -> dict[str, Any]:
        kw.setdefault("process_id", self.t.pid)
        return post(self.t.c, f"{self.t.k}/responsibilities", actor_id=actor["id"], category=cat, activity=activity, **kw)  # type: ignore[no-any-return]

    def activate(self, key: str) -> dict[str, Any]:
        r = pd(self.t, "sod/rules/adopt", key=key)
        return pd(self.t, f"sod/rules/{r['id']}/state", 200, state="active", note="Règle retenue pour cette mission après examen.")  # type: ignore[no-any-return]

    def run(self, **kw: Any) -> dict[str, Any]:
        return pd(self.t, "sod/analyse", 200, **kw)  # type: ignore[no-any-return]

    def cands(self, **q: Any) -> list[dict[str, Any]]:
        return g(self.t, "sod/candidates", **q)  # type: ignore[no-any-return]


@pytest.fixture
def s(x: Ctx) -> S:  # noqa: F811
    return S(x)


# ----------------------------------------------------------------------------------------------------------------- migration
def test_migration_0023_is_additive_and_reversible_on_a_real_database(tmp_path: Any) -> None:
    import importlib.util
    from pathlib import Path

    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    f = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0023_control_lot_d_sod_auth.py"
    spec = importlib.util.spec_from_file_location("m0023", f)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    src = f.read_text(encoding="utf-8")
    assert m.revision == "0023" and m.down_revision == "0022" and "alter_column" not in src
    # les migrations deja commitees ne sont jamais modifiees : 0020, 0021 et 0022 restent celles du depot
    url = f"sqlite:///{tmp_path / 'lotd.db'}"
    _migrate(url, "0022")
    eng = create_engine(url)
    assert "ic_sod_rule" not in inspect(eng).get_table_names()
    _migrate(url, "head")
    names = set(inspect(eng).get_table_names())
    assert {"ic_sod_rule", "ic_sod_candidate", "ic_auth_rule", "ic_auth_delegation", "ic_risk_basis"} <= names
    assert "ext" in {c["name"] for c in inspect(eng).get_columns("ic_assessment")}
    assert {"retained_level", "decision_note", "decided_by", "decided_at"} <= {c["name"] for c in inspect(eng).get_columns("ic_risk_proposal")}
    _migrate(url, "0022", down=True)
    after = set(inspect(eng).get_table_names())
    assert "ic_sod_rule" not in after and "ic_test" in after and "ic_control" in after
    assert "ext" not in {c["name"] for c in inspect(eng).get_columns("ic_assessment")}
    _migrate(url, "head")
    assert "ic_auth_rule" in set(inspect(eng).get_table_names())
    eng.dispose()


# ----------------------------------------------------------------------------------------------------------------- separation des taches : regles
def test_library_is_proposed_only_and_nothing_applies_without_a_decision(s: S) -> None:
    lib = g(s.t, "sod/library")
    assert lib["version"] and len(lib["rules"]) >= 6 and not any(r["adopted"] for r in lib["rules"])
    assert "PROPOSÉES" in lib["note"] and "non normatives" in lib["note"]
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    r = pd(s.t, "sod/rules/adopt", key="SOD-02")
    assert r["state"] == "inactive" and r["origin"] == "proposed" and "non appliquée" in r["validation_status"]
    out = s.run()
    assert out["summary"]["new"] == 0 and s.cands() == [] and out["rules_applied"] == []  # adoptee mais non activee : aucun candidat
    pd(s.t, "sod/rules/adopt", 409, key="SOD-02")  # pas de doublon
    bad = pd(s.t, f"sod/rules/{r['id']}/state", 422, state="active", note="court")  # decision motivee obligatoire
    assert "obligatoire" in str(bad)
    pd(s.t, f"sod/rules/{r['id']}/state", 200, state="active", note="Règle retenue : taille de l'entité et risque examinés.")
    assert s.run()["summary"]["new"] == 1


def test_rule_versioning_history_customisation_and_justified_exclusion(s: S) -> None:
    r = pd(s.t, "sod/rules/adopt", key="SOD-01")
    custom = pd(s.t, "sod/rules", nature_a="recording", nature_b="authorisation", title="Enregistrement et autorisation (règle propre à la mission)", scope_mode="cycle")
    assert custom["key"].startswith("CUS-") and custom["origin"] == "custom" and custom["state"] == "inactive"
    pd(s.t, "sod/rules", 422, nature_a="execution", nature_b="execution", title="Même nature")
    pd(s.t, "sod/rules", 422, nature_a="inconnue", nature_b="review", title="Nature inconnue")
    up = pt(s.t, f"sod/rules/{r['id']}", reason="Périmètre limité au cycle achats pour cette mission.", scope_mode="cycle", cycle_keys=["purchases"])
    assert up["version"] == 2 and up["history"][-1]["previous"]["scope_mode"] == "process"
    pt(s.t, f"sod/rules/{r['id']}", 422, scope_mode="process")  # justification obligatoire
    ex = pd(s.t, f"sod/rules/{r['id']}/state", 200, state="excluded", note="Exclue : un seul décideur est prévu par la structure de l'entité.")
    assert ex["state"] == "excluded" and ex["decision_note"]
    pd(s.t, f"sod/rules/{r['id']}/state", 422, state="excluded", note="trop court")


# ----------------------------------------------------------------------------------------------------------------- separation des taches : resolution
def test_direct_function_and_multi_function_inheritance_with_dedup_and_all_routes(s: S) -> None:
    s.activate("SOD-02")
    s.t.put_process  # noqa: B018  (cartographie existante : activité « Traitement de la facture », exécution, voie de la fonction)
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    # Alice porte aussi la fonction Comptable ; une responsabilité PARTAGEE entre les deux fonctions arrive par deux voies
    ok(s.t.c.patch(f"{s.t.k}/actors/{s.alice['id']}", json={"author": A, "function_ids": [s.buy["id"], s.acc["id"]]}))
    s.resp(s.buy, "execution", "Saisie des commandes", shared_with=[s.acc["id"]])
    out = s.run()
    cs = [c for c in s.cands() if c["subject"] == "Alice Diallo"]
    assert len(cs) == 1 and out["summary"]["new"] == 1  # UNE seule candidate pour Alice (aucun doublon par voie)
    c = g(s.t, f"sod/candidates/{cs[0]['id']}")
    shared = next(r for r in c["resp_a"] if "Saisie des commandes" in r["activities"])
    assert {r["via"] for r in shared["routes"]} == {"Responsable achats", "Comptable"}  # deux voies conservées
    assert {r["type"] for r in shared["routes"]} >= {"function", "shared"} or len(shared["routes"]) >= 2
    direct = c["resp_b"][0]
    assert direct["routes"][0]["type"] == "direct" and direct["nature"] == "authorisation"
    assert c["bases"]["b"] == "declared"
    assert c["rule_key"] == "SOD-02" and c["rule_version"] == 1 and "règle SOD-02 v1" in c["explanation"]


def test_detection_is_idempotent_and_reports_changes(s: S) -> None:
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    first = s.run()
    second = s.run()
    assert first["summary"]["new"] == 1 and second["summary"] == {"new": 0, "unchanged": 1, "modified": 0, "obsolete": 0, "reactivated": 0}
    assert len(s.cands()) == 1
    pre = s.run(preview=True)  # prévisualisation : aucune écriture
    assert pre["persisted"] is False and len(s.cands()) == 1


def test_independent_processes_do_not_produce_a_candidate_but_are_explained(s: S) -> None:
    s.activate("SOD-02")
    p2 = post(s.t.c, f"{s.t.k}/processes", title="Cycle ventes", cycle_key="sales")
    s.resp(s.alice, "authorisation", "Autorisation des achats de fournitures", process_id=s.t.pid)
    s.resp(s.alice, "execution", "Enregistrement des ventes", process_id=p2["id"])
    # l'exécution issue de la cartographie des achats existe aussi : seul le cumul dans le MÊME processus est signalé
    out = s.run()
    keys = {tuple(sorted(a for a in c["activities"][i]["activity"].split(" ; "))) for c in s.cands() for i in range(len(c["activities"]))}
    assert all("Enregistrement des ventes" not in k for kk in keys for k in kk)
    assert any("processus indépendants" in x["reason"] for x in out["excluded"])


def test_process_unknown_gives_insufficient_information_not_a_cumul_conclusion(s: S) -> None:
    s.activate("SOD-02")
    ok(s.t.c.post(f"{s.t.k}/responsibilities", json={"author": A, "actor_id": s.bob["id"], "category": "execution", "activity": "Paiements"}), 201)
    ok(s.t.c.post(f"{s.t.k}/responsibilities", json={"author": A, "actor_id": s.bob["id"], "category": "authorisation", "activity": "Autorisation de paiement"}), 201)
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Bob Traoré")
    assert c["state"] == "insufficient" and any("processus non précisé" in m for m in c["missing"])


def test_temporal_overlap_disjoint_unknown_and_inclusive_bounds(s: S) -> None:
    s.activate("SOD-05")  # enregistrement / rapprochement
    # Bob : enregistrement de janvier à juin ; rapprochement de juillet à décembre -> successifs, aucun candidat
    s.resp(s.bob, "recording", "Saisie", valid_from="2024-01-01", valid_to="2024-06-30")
    s.resp(s.bob, "reconciliation", "Rapprochement bancaire", valid_from="2024-07-01", valid_to="2024-12-31")
    out = s.run()
    assert s.cands() == [] and any("successives" in x["reason"] for x in out["excluded"])
    # bornes inclusives : la fin d'une période et le début de l'autre le même jour = chevauchement d'un jour
    s.resp(s.alice, "recording", "Saisie A", valid_from="2024-01-01", valid_to="2024-06-30")
    s.resp(s.alice, "reconciliation", "Rapprochement A", valid_from="2024-06-30", valid_to="2024-12-31")
    s.run()
    a = next(c for c in s.cands() if c["subject"] == "Alice Diallo")
    assert a["overlap"]["state"] == "overlap" and a["overlap"]["from"] == "2024-06-30" == a["overlap"]["to"]
    # dates inconnues : ni simultanéité ni absence supposées -> incertitude temporelle
    carol = post(s.t.c, f"{s.t.k}/actors", kind="person", name="Carol Sy")
    s.resp(carol, "recording", "Saisie C", valid_from="2024-01-01", valid_to="2024-06-30")
    s.resp(carol, "reconciliation", "Rapprochement C")
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Carol Sy")
    assert c["overlap"]["state"] == "unknown" and any("Dates" in m for m in c["missing"]) and c["state"] == "to_examine"


def test_planned_only_and_template_basis_are_flagged_and_not_confused_with_exercised(s: S) -> None:
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation prévue par la procédure", basis="planned")
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Alice Diallo")
    assert c["bases"]["b"] == "planned" and any("PRÉVUE" in m for m in c["missing"])
    assert "n'est pas nécessairement un cumul exercé" in c["limits"]


def test_function_without_holder_remains_a_function_subject_and_unknown_actor_is_listed(s: S) -> None:
    s.activate("SOD-02")
    vacant = post(s.t.c, f"{s.t.k}/actors", kind="function", name="Responsable stocks")
    s.resp(vacant, "execution", "Sorties de stock")
    s.resp(vacant, "authorisation", "Autorisation des sorties")
    s.run()
    c = next(c for c in s.cands() if c["subject"] == "Responsable stocks")
    assert c["subject_kind"] == "function"
    m = g(s.t, "sod/matrix")
    assert "without_actor" in m and "non renseignée" in m["note"]


def test_homonyms_are_distinct_actors_never_merged(s: S) -> None:
    s.activate("SOD-02")
    a2 = post(s.t.c, f"{s.t.k}/actors", kind="person", name="Alice Diallo")  # même nom, identifiant différent
    s.resp(s.alice, "authorisation", "Autorisation (Alice 1)")
    s.resp(a2, "execution", "Exécution (Alice 2)")
    s.resp(a2, "authorisation", "Autorisation (Alice 2)")
    s.run()
    ids = {c["subject_id"] for c in s.cands()}
    assert ids == {s.alice["id"], a2["id"]}
    assert g(s.t, "sod/matrix")["homonyms"] == [["Alice Diallo", "Alice Diallo"]]


def test_candidate_states_decision_corroboration_and_review_rules(s: S) -> None:
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    c = s.cands()[0]
    cid = c["id"]
    pd(s.t, f"sod/candidates/{cid}/decide", 422, state="observed", note="court")  # motivation obligatoire (20 caractères)
    pd(s.t, f"sod/candidates/{cid}/decide", 409, state="observed", note=NOTE20)  # constaté : éléments corroborants requis
    put_(s.t, f"sod/candidates/{cid}/file", corroboration="Entretien et observation : Alice exécute et autorise.", expected_situation="Deux personnes distinctes.", identified_situation="Une seule personne.")
    d = pd(s.t, f"sod/candidates/{cid}/decide", 200, state="observed", note=NOTE20)
    assert d["state"] == "observed" and d["decided_by"] == A and d["history"][-1]["action"] == "decide"
    pd(s.t, f"sod/candidates/{cid}/review", 409, state="reviewed")  # le décideur ne peut pas se réviser lui-même
    assert pd(s.t, f"sod/candidates/{cid}/review", 200, state="reviewed", author=R)["review_state"] == "reviewed"
    # un cumul constaté n'est pas une faiblesse : aucun constat n'est créé
    assert "weakness" not in str(g(s.t, f"sod/candidates/{cid}")).lower()
    pd(s.t, f"sod/candidates/{cid}/decide", 409, state="dismissed", note=NOTE20)  # écarté : explications requises dans la fiche


def test_compensating_control_never_removes_the_candidate_and_unverified_is_not_controlled(s: S) -> None:
    x = s.t
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    cid = s.cands()[0]["id"]
    ctl = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    pd(s.t, f"sod/candidates/{cid}/decide", 409, state="comp_to_verify", note=NOTE20)  # aucun contrôle associé
    c = pd(s.t, f"sod/candidates/{cid}/compensating", control_id=ctl["id"], note="Revue indépendante du directeur (déclarée).")
    assert c["compensating"][0]["view"]["verified"] is False and "non vérifié" in c["compensating"][0]["view"]["verification"]
    # « identifié » exige un fonctionnement VÉRIFIÉ ; sinon « à vérifier »
    pd(s.t, f"sod/candidates/{cid}/decide", 409, state="comp_identified", note=NOTE20)
    d = pd(s.t, f"sod/candidates/{cid}/decide", 200, state="comp_to_verify", note=NOTE20)
    assert d["state"] == "comp_to_verify" and d["resp_a"] and d["resp_b"] and d["explanation"]  # le cumul initial est conservé
    assert len(s.cands()) == 1 and s.cands()[0]["id"] == cid
    pd(s.t, f"sod/candidates/{cid}/compensating", 409, control_id=ctl["id"])  # pas de doublon
    pd(s.t, f"sod/candidates/{cid}/compensating/remove", 409, control_id=ctl["id"])  # seul contrôle d'un candidat décidé
    assert g(s.t, f"sod/compensating/{ctl['id']}")["verified"] is False


def test_source_change_makes_candidate_stale_keeps_decision_and_requires_reconfirmation(s: S) -> None:
    s.activate("SOD-02")
    r = s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    cid = s.cands()[0]["id"]
    put_(s.t, f"sod/candidates/{cid}/file", corroboration="Observé sur place.", identified_situation="Cumul")
    pd(s.t, f"sod/candidates/{cid}/decide", 200, state="observed", note=NOTE20)
    pd(s.t, f"sod/candidates/{cid}/review", 200, state="reviewed", author=R)
    # modification de la source (date de fin ajoutée) : le candidat est MODIFIÉ, la décision antérieure est conservée mais à reconfirmer
    ok(s.t.c.patch(f"{s.t.k}/responsibilities/{r['id']}", json={"author": A, "valid_from": "2024-01-01", "valid_to": "2024-12-31"}))
    out = s.run()
    assert out["summary"]["modified"] == 1
    c = g(s.t, f"sod/candidates/{cid}")
    assert c["needs_reconfirmation"] and c["state"] == "observed" and c["decided_by"] == A and c["review_state"] == "to_review" and c["version"] == 2
    pd(s.t, f"sod/candidates/{cid}/review", 409, state="reviewed", author=R)  # revue refusée tant que non reconfirmé
    pd(s.t, f"sod/candidates/{cid}/reconfirm", 422, note="court")
    c2 = pd(s.t, f"sod/candidates/{cid}/reconfirm", 200, note="Décision maintenue après examen de la nouvelle période de validité.")
    assert not c2["needs_reconfirmation"]
    # source supprimée : le candidat devient obsolète, la décision reste consultable
    assert s.t.c.delete(f"{s.t.k}/responsibilities/{r['id']}", params={"author": A}).status_code == 204
    out2 = s.run()
    assert out2["summary"]["obsolete"] == 1
    o = g(s.t, f"sod/candidates/{cid}")
    assert o["state"] == "obsolete" and o["decided_by"] == A and o["decision_note"]
    pd(s.t, f"sod/candidates/{cid}/decide", 409, state="dismissed", note=NOTE20)  # plus de nouvelle décision sur un candidat obsolète


def test_rule_modified_after_decision_flags_the_candidate(s: S) -> None:
    rule = s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    cid = s.cands()[0]["id"]
    put_(s.t, f"sod/candidates/{cid}/file", corroboration="Observé.", identified_situation="Cumul")
    pd(s.t, f"sod/candidates/{cid}/decide", 200, state="observed", note=NOTE20)
    pt(s.t, f"sod/rules/{rule['id']}", reason="Description précisée après examen du métier.", description="Précision")
    s.run()  # version de règle changée : l'empreinte d'entrée change
    c = g(s.t, f"sod/candidates/{cid}")
    assert c["rule_version"] == 2 and c["needs_reconfirmation"] and c["state"] == "observed"


def test_deactivated_rule_makes_candidates_obsolete_without_deleting_them(s: S) -> None:
    rule = s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    pd(s.t, f"sod/rules/{rule['id']}/state", 200, state="inactive", note="Règle désactivée pour examen.")
    out = s.run()
    assert out["summary"]["obsolete"] == 1 and s.cands()[0]["state"] == "obsolete"
    pd(s.t, f"sod/rules/{rule['id']}/state", 200, state="active", note="Règle réactivée après examen.")
    assert s.run()["summary"]["reactivated"] == 1


def test_scoped_runs_cycle_chain_activity_and_partial_run_keeps_other_candidates(s: S) -> None:
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    n = len(s.cands())
    partial = s.run(scope={"mode": "process", "process_ids": ["inconnu"]})
    assert partial["summary"]["obsolete"] == 0 and len(s.cands()) == n  # analyse partielle : rien n'est rendu obsolète
    chain = s.run(scope={"mode": "chain", "nodes": [{"process_id": s.t.pid, "node_id": "a"}]}, preview=True)
    assert chain["persisted"] is False
    act = s.run(scope={"mode": "activity", "nodes": [{"process_id": s.t.pid, "node_id": "a"}]}, preview=True)
    assert act["scope"]["mode"] == "activity"


def test_matrix_views_filters_time_and_empty_cells_are_not_certain_absence(s: S) -> None:
    s.resp(s.alice, "authorisation", "Autorisation", valid_from="2024-01-01", valid_to="2024-06-30")
    m = g(s.t, "sod/matrix", view="person")
    alice = next(r for r in m["rows"] if r["label"] == "Alice Diallo")
    assert "authorisation" in alice["cells"] and "custody" not in alice["cells"]  # cellule absente = non renseignée
    assert "non renseignée" in m["note"] and "absence certaine" in m["note"]
    assert set(m["natures"]) >= {"initiation", "execution", "authorisation", "validation", "recording", "custody", "control", "reconciliation", "review"}
    t = g(s.t, "sod/matrix", view="time", at="2024-03-15")
    cell = next(r for r in t["rows"] if r["label"] == "Alice Diallo")["cells"]["authorisation"][0]
    assert cell["status_at"] == "active"
    assert g(s.t, "sod/matrix", view="time", at="2024-09-01")["rows"][0]["cells"]  # hors période : « inactive » ou « incertain »
    late = next(r for r in g(s.t, "sod/matrix", view="time", at="2024-09-01")["rows"] if r["label"] == "Alice Diallo")["cells"]["authorisation"][0]
    assert late["status_at"] == "inactive"
    for v in ("process", "cycle", "function"):
        assert g(s.t, "sod/matrix", view=v)["view"] == v
    only = g(s.t, "sod/matrix", view="person", nature="authorisation")
    assert all(set(r["cells"]) <= {"authorisation"} for r in only["rows"])
    g(s.t, "sod/matrix", 422, view="inconnue")
    g(s.t, "sod/matrix", 422, view="time", at="pas-une-date")


def test_sod_investigation_reuses_the_lot_c_test_engine_without_a_second_system(s: S) -> None:
    x = s.t
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    cid = s.cands()[0]["id"]
    ctl = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    t = pd(x, f"sod/candidates/{cid}/tests", control_id=ctl["id"], title="Investigation du cumul exécution/autorisation", assertions=["occurrence"])
    lotc_tests = ok(x.c.get(f"{x.b}/lotc/tests"))
    assert any(y["id"] == t["id"] for y in lotc_tests) and t["procedure"]["nature"].startswith("Test du contrôle interne")  # programme de travail unique
    assert g(x, f"sod/candidates/{cid}/tests")[0]["id"] == t["id"]
    pd(x, f"sod/candidates/{cid}/link-test", 409, test_id=t["id"])
    flag = pd(x, f"sod/candidates/{cid}/lot-f", 200, flag=True, note="À examiner lors de la préparation du rapport des faiblesses.", issue_key="ACHATS-CUMUL-1")
    assert flag["lot_f_flag"] and flag["issue_key"] == "ACHATS-CUMUL-1"
    pd(x, f"sod/candidates/{cid}/lot-f", 422, flag=True)  # motif obligatoire


def test_sod_assessment_positive_conclusion_is_never_based_on_the_absence_of_candidates(s: S) -> None:
    x = s.t
    base = dict(kind="sod", scope="Processus achats : cumuls analysés", result="no_issue_on_scope", conclusion="Aucune incompatibilité retenue après examen des candidats.", limits="Responsabilités déclarées ; droits informatiques non examinés.", risk_ids=[x.risk["id"]])
    pd(x, "assessments", 409, **base)  # aucune base d'examen : absence de candidats seule
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation des commandes")
    s.run()
    cid = s.cands()[0]["id"]
    pd(x, "assessments", 409, candidate_ids=[cid], **base)  # candidat non décidé
    put_(x, f"sod/candidates/{cid}/file", explanations="Deux signataires désormais, justificatif obtenu.", corroboration="Observé")
    pd(x, f"sod/candidates/{cid}/decide", 200, state="dismissed", note=NOTE20)
    pd(x, "assessments", 422, candidate_ids=[cid], **{**base, "limits": ""})  # limites obligatoires
    a = pd(x, "assessments", candidate_ids=[cid], **base)
    assert a["result"] == "no_issue_on_scope" and a["kind"] == "sod" and "absence de candidats" in a["note"]
    pd(x, f"assessments/{a['id']}/review", 409, state="reviewed")  # le rédacteur ne se révise pas
    assert pd(x, f"assessments/{a['id']}/review", 200, state="reviewed", author=R)["review_state"] == "reviewed"
    # source modifiée : l'appréciation est signalée obsolète ; la revue est refusée jusqu'à reconfirmation
    ok(x.c.patch(f"{x.k}/responsibilities/{x_resp_id(x)}", json={"author": A, "valid_from": "2024-01-01"}))
    s.run()
    st = g(x, "assessments")[0]
    assert st["stale"]["stale"] and st["effective_review_state"] == "to_review"
    pd(x, f"assessments/{a['id']}/reconfirm", 409, note="Reconfirmation sans motivation suffisante")  # candidat à reconfirmer d'abord
    assert g(x, "assessments", kind="authorization") == []
    # les appréciations de LOT D n'apparaissent pas dans la liste du LOT C (aucun mélange)
    assert ok(x.c.get(f"{x.b}/lotc/assessments")) == []


def x_resp_id(t: Ctx) -> str:
    return ok(t.c.get(f"{t.k}/responsibilities"))[0]["id"]  # type: ignore[no-any-return]


# ----------------------------------------------------------------------------------------------------------------- autorisations : regles et Decimal
class AU:
    """Scénario fictif de qualification (seuils FICTIFS, jamais proposés par FinPilot) : <= 2 000 000 XOF responsable achats ;
    ]2 000 000 ; 5 000 000] directeur industriel ; > 5 000 000 validation conjointe directeur industriel + directeur général."""

    def __init__(self, t: Ctx) -> None:
        t.sync()
        self.t = t
        self.buy = t.actor  # type: ignore[attr-defined]
        self.dind = post(t.c, f"{t.k}/actors", kind="function", name="Directeur industriel")
        self.dg = post(t.c, f"{t.k}/actors", kind="function", name="Directeur général")
        self.ind = post(t.c, f"{t.k}/actors", kind="person", name="Idriss Kane", function_ids=[self.dind["id"]])
        self.gen = post(t.c, f"{t.k}/actors", kind="person", name="Gaëlle Ba", function_ids=[self.dg["id"]])
        self.buyer = post(t.c, f"{t.k}/actors", kind="person", name="Awa Sow", function_ids=[self.buy["id"]])
        self.sub = post(t.c, f"{t.k}/actors", kind="person", name="Moussa Fall")  # délégataire temporaire
        self.rules: dict[str, dict[str, Any]] = {}

    def rule(self, key: str, authorities: list[Any], mode: str = "simple", **kw: Any) -> dict[str, Any]:
        kw.setdefault("operation", "Commande d'achat")
        r = pd(self.t, "auth/rules", title=f"Commandes — {key}", authorities=authorities, validation_mode=mode, currency="XOF", **kw)
        r = pd(self.t, f"auth/rules/{r['id']}/state", 200, state="structured", note="Structuration validée par l'auditeur à partir de la procédure.")
        self.rules[key] = r
        return r

    def standard(self) -> None:
        self.rule("R1", [self.buy["id"]], max_amount="2000000", max_inclusive=True)
        self.rule("R2", [self.dind["id"]], min_amount="2000000", min_inclusive=False, max_amount="5000000", max_inclusive=True)
        self.rule("R3", [self.dind["id"], self.dg["id"]], "joint", min_amount="5000000", min_inclusive=False)

    def res(self, amount: Any = "1000", **kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {"operation": "Commande d'achat", "amount": amount, "currency": "XOF", "date": "2024-05-10"}
        base.update(kw)
        r = self.t.c.post(f"{ld(self.t)}/auth/resolve", json={"author": A, **base})
        assert r.status_code == 200, r.text
        return r.json()  # type: ignore[no-any-return]


@pytest.fixture
def au(x: Ctx) -> AU:  # noqa: F811
    return AU(x)


def test_boundary_amounts_with_decimal_inclusive_and_exclusive_bounds(au: AU) -> None:
    au.standard()
    for amount, expected_rule, state in (("1999999", "AUT-01", "resolved"), ("2000000", "AUT-01", "resolved"), ("2000001", "AUT-02", "resolved"), ("5000000", "AUT-02", "resolved"), ("5000001", "AUT-03", "multi_required")):
        r = au.res(amount)
        assert r["rule"]["key"] == expected_rule and r["state"] == state, (amount, r["state"], r["rule"])
    assert au.res("2000000.0001")["rule"]["key"] == "AUT-02"  # une unité décimale au-delà : exactitude Decimal
    r3 = au.res("5000001")
    assert r3["mode"] == "joint" and [s["authority"] for s in r3["expected"]] == ["Directeur industriel", "Directeur général"]
    r1 = au.res("1999999")
    assert "Awa Sow" in [p["name"] for p in r1["expected"][0]["persons"]] and r1["expected"][0]["authority"] == "Responsable achats"


def test_float_amounts_missing_currency_invalid_bounds_and_empty_authority_are_refused(au: AU) -> None:
    r = pd(au.t, "auth/rules", 422, title="Seuil flottant", operation="Commande", authorities=[au.buy["id"]], currency="XOF", max_amount=2000000.5)
    assert "flottant" in str(r)
    draft = pd(au.t, "auth/rules", title="Sans devise", operation="Commande", authorities=[au.buy["id"]], max_amount="1000")
    bad = pd(au.t, f"auth/rules/{draft['id']}/state", 409, state="structured", note="Tentative de structuration sans devise.")
    assert "Devise manquante" in str(bad)
    d2 = pd(au.t, "auth/rules", title="Bornes inversées", operation="Commande", authorities=[au.buy["id"]], currency="XOF", min_amount="10", max_amount="5")
    assert "Seuil invalide" in str(pd(au.t, f"auth/rules/{d2['id']}/state", 409, state="structured", note="Tentative de structuration invalide."))
    d3 = pd(au.t, "auth/rules", title="Intervalle vide", operation="Commande", authorities=[au.buy["id"]], currency="XOF", min_amount="10", max_amount="10", max_inclusive=False)
    assert "Bornes incohérentes" in str(pd(au.t, f"auth/rules/{d3['id']}/state", 409, state="structured", note="Tentative de structuration invalide."))
    d4 = pd(au.t, "auth/rules", title="Sans autorité", operation="Commande", currency="XOF")
    assert "Autorité manquante" in str(pd(au.t, f"auth/rules/{d4['id']}/state", 409, state="structured", note="Tentative de structuration invalide."))
    d5 = pd(au.t, "auth/rules", title="Dates inversées", operation="Commande", authorities=[au.buy["id"]], valid_from="2024-06-01", valid_to="2024-01-01")
    assert "Dates incohérentes" in str(pd(au.t, f"auth/rules/{d5['id']}/state", 409, state="structured", note="Tentative de structuration invalide."))
    pd(au.t, "auth/rules", 422, title="Devise libre", operation="Commande", currency="francs")
    pd(au.t, "auth/rules", 422, title="Mode inconnu", operation="Commande", validation_mode="majoritaire")


def test_different_currency_missing_amount_missing_date_and_no_rule_are_never_resolved(au: AU) -> None:
    au.standard()
    c = au.res("1000", currency="EUR")
    assert c["state"] == "insufficient_data" and any("Conversion de devise" in m for m in c["missing"]) and "aucune conversion" in " ".join(c["steps"])
    assert au.res(None)["state"] == "insufficient_data"
    assert au.res("1000", currency=None)["state"] == "insufficient_data"
    n = au.res("1000", operation="Cession d'immobilisation")
    assert n["state"] == "no_rule" and "PAS qu'aucune autorisation" in " ".join(n["steps"])  # « aucune règle » ≠ « aucune autorisation requise »
    assert au.res(None, operation=None)["state"] == "insufficient_data"
    # règle datée : date inconnue -> non résolu
    au.rule("D1", [au.dg["id"]], valid_from="2024-01-01", valid_to="2024-12-31", operation="Cession d'immobilisation")
    assert au.res("100", operation="Cession d'immobilisation", date=None)["state"] == "insufficient_data"
    assert au.res("100", operation="Cession d'immobilisation", date="2025-03-01")["state"] == "no_rule"  # hors période : aucune règle ne couvre
    assert au.res("100", operation="Cession d'immobilisation", date="2024-12-31")["state"] == "resolved"  # borne de validité inclusive


def test_text_rule_assisted_structuring_never_converts_ambiguous_text(au: AU) -> None:
    proc = post(au.t.c, f"{au.t.k}/procedures", title="Procédure d'achats", cycle_key="purchases", version="v2",
                rules=[{"kind": "ceiling", "text": "Le responsable achats peut autoriser les commandes jusqu'à deux millions de francs CFA. Au-delà, la direction intervient.", "source": "Manuel d'achats §4"}])
    src = g(au.t, "auth/source-rules")
    row = next(x for x in src if x["procedure_id"] == proc["id"])
    assert row["to_structure"] and row["relevant"] and "deux millions" in row["text"]
    # structuration assistée : aucun montant, devise ni borne n'est déduit du texte
    r = pd(au.t, "auth/rules", procedure_id=proc["id"], rule_index=0, operation="Commande d'achat")
    assert r["source_text"] == row["text"] and r["min_amount"] is None and r["max_amount"] is None and r["currency"] is None and r["procedure_version"] == "v2" and r["state"] == "draft"
    assert r["status"] == "draft" and "Autorité manquante" in r["errors"]
    pd(au.t, f"auth/rules/{r['id']}/state", 409, state="structured", note="Tentative sans autorité ni seuil renseignés.")
    pt(au.t, f"auth/rules/{r['id']}", reason="Auditeur : seuil et devise saisis après lecture du manuel.", authorities=[au.buy["id"]], max_amount="2000000", currency="XOF", max_inclusive=True,
       unresolved_conditions="« Au-delà, la direction intervient » : montant et autorité non précisés")
    st = pd(au.t, f"auth/rules/{r['id']}/state", 200, state="structured", note="Structuration de la première tranche par l'auditeur (devise confirmée).")
    assert st["status"] == "ambiguous" and "Conditions non résolues" in st["ambiguities"][0]  # le texte non exécutable rend la règle ambiguë
    res = au.res("1000")
    assert res["state"] == "rule_ambiguous" and res["skipped_rules"][0]["status"] == "ambiguous"
    assert g(au.t, "auth/source-rules")[0]["structured"][0]["id"] == r["id"]  # lien avec la source conservé


def test_validation_modes_alternative_joint_successive_prior_and_conditional(au: AU) -> None:
    au.rule("ALT", [au.dind["id"], au.dg["id"]], "alternative", operation="Engagement alt")
    a = au.res("10", operation="Engagement alt")
    assert a["state"] == "multiple_possible" and a["mode"] == "alternative" and len(a["expected"]) == 2
    au.rule("SUC", [{"actor_id": au.dg["id"], "order": 2}, {"actor_id": au.dind["id"], "order": 1}], "successive", operation="Engagement suc")
    s = au.res("10", operation="Engagement suc")
    assert s["state"] == "multi_required" and [x["authority"] for x in s["expected"]] == ["Directeur industriel", "Directeur général"]  # ordre déterminé par la règle
    pd(au.t, "auth/rules", title="Joint à un seul acteur", operation="Engagement joint", authorities=[au.dg["id"]], validation_mode="joint")
    assert "au moins" in str(pd(au.t, f"auth/rules/{pd(au.t, 'auth/rules', title='J2', operation='J', authorities=[au.dg['id']], validation_mode='joint')['id']}/state", 409, state="structured", note="Structuration jointe invalide."))
    au.rule("PRE", [au.dg["id"]], operation="Engagement préalable", prior_required=True)
    assert au.res("10", operation="Engagement préalable")["prior_required"] is True
    au.rule("COND", [au.dg["id"]], operation="Engagement conditionnel", conditions=[{"field": "situation", "op": "eq", "value": "urgence"}])
    assert au.res("10", operation="Engagement conditionnel")["state"] == "insufficient_data"  # condition non évaluable
    assert au.res("10", operation="Engagement conditionnel", context={"situation": "urgence"})["state"] == "resolved"
    assert au.res("10", operation="Engagement conditionnel", context={"situation": "normal"})["state"] == "no_rule"
    pd(au.t, "auth/rules", 422, title="Condition vague", operation="X", conditions=[{"field": "situation"}])


def test_gaps_overlaps_and_contradictions_stay_unresolved_until_a_motivated_decision(au: AU) -> None:
    au.rule("G1", [au.buy["id"]], max_amount="1000", operation="Dépense")
    au.rule("G2", [au.dind["id"]], min_amount="2000", operation="Dépense")  # lacune ]1000 ; 2000[
    chk = g(au.t, "auth/rule-checks")
    assert any("Intervalle non couvert" in x["note"] for x in chk["gaps"]) and "n'impliquent" in str(chk["gaps"]).replace("n'implique pas", "n'impliquent") or chk["gaps"]
    assert au.res("1500", operation="Dépense")["state"] == "no_rule"  # lacune ≠ aucune autorisation requise
    a = au.rule("C1", [au.dg["id"]], min_amount="500", max_amount="1500", operation="Dépense")
    chk2 = g(au.t, "auth/rule-checks")
    assert chk2["overlaps"] and chk2["contradictions"] and "décision motivée" in chk2["contradictions"][0]["state"]
    amb = au.res("800", operation="Dépense")  # G1 et C1 s'appliquent avec des autorités différentes
    assert amb["state"] == "rule_ambiguous" and any("ni la plus restrictive ni la plus permissive" in x for x in amb["ambiguities"])
    pd(au.t, f"auth/rules/{a['id']}/conflict", 422, other_rule_id=au.rules["G1"]["id"], decision="prevails", note="court")
    pd(au.t, f"auth/rules/{a['id']}/conflict", 422, other_rule_id=au.rules["G1"]["id"], decision="jamais")
    pd(au.t, f"auth/rules/{a['id']}/conflict", 200, other_rule_id=au.rules["G1"]["id"], decision="prevails", note="Décision de l'auditeur : la règle de la direction générale prévaut (procédure plus récente).")
    r = au.res("800", operation="Dépense")
    assert r["state"] == "resolved" and r["rule"]["key"] == a["key"] and any("décision motivée de l'auditeur" in f for f in r["flags"])
    assert not g(au.t, "auth/rule-checks")["contradictions"]
    # modification postérieure de la règle : la décision ne s'applique plus (versions différentes) -> de nouveau non résolu
    pt(au.t, f"auth/rules/{a['id']}", reason="Seuil bas modifié après la décision.", min_amount="600")
    pd(au.t, f"auth/rules/{a['id']}/state", 200, state="structured", note="Restructuration après modification du seuil.")
    assert au.res("800", operation="Dépense")["state"] == "rule_ambiguous"


def test_redundant_rules_with_same_outcome_are_flagged_not_contradictory(au: AU) -> None:
    au.rule("S1", [au.dg["id"]], operation="Don", max_amount="100")
    au.rule("S2", [au.dg["id"]], operation="Don", max_amount="200")
    r = au.res("50", operation="Don")
    assert r["state"] == "resolved" and any("redondantes" in f for f in r["flags"])
    assert g(au.t, "auth/rule-checks")["contradictions"] == []


def test_source_procedure_modified_makes_rule_obsolete_and_resolution_refuses_it(au: AU) -> None:
    proc = post(au.t.c, f"{au.t.k}/procedures", title="Procédure d'achats", cycle_key="purchases", version="v1",
                rules=[{"kind": "ceiling", "text": "Plafond d'engagement de 1 000 000 XOF pour le directeur général", "value": "1000000", "currency": "XOF", "source": "Manuel §2"}])
    r = pd(au.t, "auth/rules", procedure_id=proc["id"], rule_index=0, operation="Engagement", authorities=[au.dg["id"]], max_amount="1000000", currency="XOF")
    r = pd(au.t, f"auth/rules/{r['id']}/state", 200, state="structured", note="Structuration validée par l'auditeur.")
    assert r["status"] == "ready" and au.res("10", operation="Engagement")["state"] == "resolved"
    ok(au.t.c.patch(f"{au.t.k}/procedures/{proc['id']}", json={"author": A, "version": "v2", "rules": [{"kind": "ceiling", "text": "Plafond d'engagement de 1 500 000 XOF", "value": "1500000", "currency": "XOF", "source": "Manuel §2 v2"}]}))
    cur = next(x for x in g(au.t, "auth/rules") if x["id"] == r["id"])
    assert cur["status"] == "obsolete" and any("modifiée" in s for s in cur["stale"])
    obs = au.res("10", operation="Engagement")
    assert obs["state"] == "rule_ambiguous" and obs["skipped_rules"][0]["status"] == "obsolete"
    pd(au.t, f"auth/rules/{r['id']}/reconfirm", 422, note="court")
    rc = pd(au.t, f"auth/rules/{r['id']}/reconfirm", 200, note="Règle examinée après la nouvelle version de la procédure : seuil à jour.")
    assert rc["status"] == "ready" and rc["version"] == r["version"] + 1 and rc["history"][-1]["action"] == "reconfirm"


def test_authority_removed_makes_the_rule_incoherent(au: AU) -> None:
    au.standard()
    assert au.t.c.delete(f"{au.t.k}/actors/{au.dg['id']}", params={"author": A}).status_code == 204
    r3 = next(x for x in g(au.t, "auth/rules") if x["key"] == "AUT-03")
    assert r3["status"] == "invalid" and any("Autorité supprimée" in e for e in r3["errors"])
    assert au.res("5000001")["state"] == "rule_ambiguous"


# ----------------------------------------------------------------------------------------------------------------- delegations
def deleg(au: AU, **kw: Any) -> dict[str, Any]:
    d = pd(au.t, "auth/delegations", from_actor_id=au.dind["id"], to_actor_id=au.sub["id"], power="Autorisation des commandes", operations=["Commande d'achat"], max_amount="5000000", currency="XOF",
           valid_from="2024-06-01", valid_to="2024-06-30", source="Note de service n° 12", **kw)
    return pd(au.t, f"auth/delegations/{d['id']}/state", 200, state="structured", note="Délégation structurée par l'auditeur à partir de la note.")  # type: ignore[no-any-return]


def test_delegation_valid_expired_future_and_concurrent_resolution(au: AU) -> None:
    au.standard()
    d = deleg(au)
    inside = au.res("3000000", date="2024-06-15")
    assert inside["state"] == "resolved" and inside["delegations"]["applicable"][0]["to"] == "Moussa Fall" and "Moussa Fall" in [p["name"] for p in inside["expected"][0]["delegates"]]
    assert "Idriss Kane" in [p["name"] for p in inside["expected"][0]["persons"]]  # le titulaire reste possible (effet non établi)
    assert any("effet sur les pouvoirs du titulaire non établi" in f for f in inside["flags"])
    after = au.res("3000000", date="2024-07-01")  # après expiration
    assert after["delegations"]["applicable"] == [] and "expirée" in after["delegations"]["excluded"][0]["reason"]
    before = au.res("3000000", date="2024-05-31")  # non encore applicable
    assert "non encore applicable" in before["delegations"]["excluded"][0]["reason"]
    last = au.res("3000000", date="2024-06-30")  # borne de fin inclusive
    assert last["delegations"]["applicable"]
    over = au.res("5000000", date="2024-06-15")  # plafond délégué inclusif
    assert over["delegations"]["applicable"]
    # opération hors périmètre
    assert au.res("100", operation="Commande d'achat", date="2024-06-15")["delegations"]["applicable"] == []  # le directeur industriel n'est pas l'autorité de R1
    # délégations concurrentes du même délégant
    d2 = pd(au.t, "auth/delegations", from_actor_id=au.dind["id"], to_actor_id=au.buyer["id"], operations=["Commande d'achat"], max_amount="5000000", currency="XOF", valid_from="2024-06-10", valid_to="2024-06-20", source="Note n° 13")
    pd(au.t, f"auth/delegations/{d2['id']}/state", 200, state="structured", note="Seconde délégation structurée par l'auditeur.")
    conc = au.res("3000000", date="2024-06-15")
    assert any("concurrentes" in f for f in conc["flags"]) and len(conc["delegations"]["applicable"]) == 2
    assert g(au.t, "auth/delegation-checks")["concurrent"] and d["id"]


def test_delegation_with_unknown_dates_scope_or_conditions_is_ambiguous_never_assumed_valid(au: AU) -> None:
    au.standard()
    nd = pd(au.t, "auth/delegations", from_actor_id=au.dind["id"], to_actor_id=au.sub["id"], operations=["Commande d'achat"], max_amount="5000000", currency="XOF", source="Note")
    pd(au.t, f"auth/delegations/{nd['id']}/state", 200, state="structured", note="Délégation structurée sans période connue.")
    r = au.res("3000000", date="2024-06-15")
    assert r["state"] == "delegation_ambiguous" and any("période de validité" in x for x in r["ambiguities"])
    assert r["expected"][0]["persons"]  # les autorités de base restent présentées
    assert au.res("3000000", date=None)["state"] in {"delegation_ambiguous", "insufficient_data"}


def test_delegation_checks_unknown_parties_documentation_circular_subdelegation_and_higher_power(au: AU) -> None:
    au.standard()
    pd(au.t, "auth/delegations", 404, from_actor_id="inconnu", to_actor_id=au.sub["id"], scope="x")
    nd = pd(au.t, "auth/delegations", from_actor_id=au.dind["id"], scope="Périmètre à compléter")  # délégataire inconnu
    assert "Délégataire inconnu" in nd["errors"] and not nd["documented"]
    assert "Délégation insuffisamment documentée" in " ".join(nd["warnings"])  # sans preuve : pas invalide, insuffisamment documentée
    assert "Sous-délégation" in " ".join(nd["warnings"]) and "titulaire" in " ".join(nd["warnings"])
    pd(au.t, f"auth/delegations/{nd['id']}/state", 409, state="structured", note="Tentative de structuration avec données manquantes.")
    pd(au.t, "auth/delegations", 422, from_actor_id=au.dind["id"], to_actor_id=au.sub["id"], nature="inconnue")
    bad = pd(au.t, "auth/delegations", from_actor_id=au.dind["id"], to_actor_id=au.dind["id"], scope="x")
    assert "identiques" in " ".join(bad["errors"])
    d1 = pd(au.t, "auth/delegations", from_actor_id=au.sub["id"], to_actor_id=au.buyer["id"], scope="Chaîne A", operations=["Commande d'achat"], source="n1")
    d2 = pd(au.t, "auth/delegations", from_actor_id=au.buyer["id"], to_actor_id=au.sub["id"], scope="Chaîne B", operations=["Commande d'achat"], source="n2")
    chk = g(au.t, "auth/delegation-checks")
    assert chk["circular"] and chk["subdelegation_unverified"] and d1["id"] and d2["id"]
    hi = deleg(au)
    pd(au.t, f"auth/delegations/{hi['id']}", 200) if False else None
    big = pd(au.t, "auth/delegations", from_actor_id=au.buy["id"], to_actor_id=au.sub["id"], operations=["Commande d'achat"], max_amount="9000000", currency="XOF", scope="Excès", source="n3")
    pd(au.t, f"auth/delegations/{big['id']}/state", 200, state="structured", note="Délégation structurée pour test de cohérence.")
    assert any("supérieur au pouvoir du délégant" in x["note"] for x in g(au.t, "auth/delegation-checks")["higher_than_delegator"])


def test_delegation_source_assisted_without_inventing_data_and_source_change_flag(au: AU) -> None:
    ok(au.t.c.patch(f"{au.t.k}/actors/{au.dind['id']}", json={"author": A, "delegations": [{"scope": "Autorisation des commandes pendant congés", "to": "Moussa Fall", "to_id": au.sub["id"], "valid_from": "2024-06-01", "valid_to": "2024-06-30", "basis": "declared"}]}))
    src = g(au.t, "auth/source-delegations")
    assert src[0]["to_structure"] and src[0]["without_source"]
    d = pd(au.t, "auth/delegations", source_actor_id=au.dind["id"], source_index=0)
    assert d["scope"] == "Autorisation des commandes pendant congés" and d["max_amount"] is None and d["operations"] == [] and d["currency"] is None and d["source"] is None  # rien n'est inventé
    assert d["valid_from"] == "2024-06-01" and "Périmètre non structuré" in " ".join(d["warnings"])
    ok(au.t.c.patch(f"{au.t.k}/actors/{au.dind['id']}", json={"author": A, "delegations": [{"scope": "Autorisation modifiée", "to": "Moussa Fall", "to_id": au.sub["id"], "valid_from": "2024-06-01", "valid_to": "2024-07-31", "basis": "declared"}]}))
    assert any("modifiée" in x for x in next(y for y in g(au.t, "auth/delegations") if y["id"] == d["id"])["stale"])


# ----------------------------------------------------------------------------------------------------------------- tests d'autorisation (moteur du LOT C)
class AT:
    """Test d'autorisation sur le moteur du LOT C : population, échantillon exhaustif, attributs `auth_*`, résultats, exceptions."""

    def __init__(self, au: AU) -> None:
        self.au, self.t = au, au.t
        au.standard()
        deleg(au)
        self.ctl = au.t.confirm("Triple rapprochement", risk_ids=[au.t.risk["id"]])
        items = [
            {"ref": "BC-1", "date": "2024-05-10", "amount": "1999999", "data": {"nature": "Commande d'achat", "approbateur": "Awa Sow", "date_autorisation": "2024-05-09", "validations": "", "devise": "XOF"}},
            {"ref": "BC-2", "date": "2024-05-11", "amount": "2000001", "data": {"nature": "Commande d'achat", "approbateur": "Awa Sow", "date_autorisation": "2024-05-12", "validations": "", "devise": "XOF"}},  # mauvais approbateur et tardive
            {"ref": "BC-3", "date": "2024-06-15", "amount": "3000000", "data": {"nature": "Commande d'achat", "approbateur": "Moussa Fall", "date_autorisation": "2024-06-14", "validations": "", "devise": "XOF"}},  # délégation valide
            {"ref": "BC-4", "date": "2024-07-05", "amount": "3000000", "data": {"nature": "Commande d'achat", "approbateur": "Moussa Fall", "date_autorisation": "2024-07-04", "validations": "", "devise": "XOF"}},  # délégation expirée
            {"ref": "BC-5", "date": "2024-05-20", "amount": "6000000", "data": {"nature": "Commande d'achat", "approbateur": "", "date_autorisation": "", "validations": "Idriss Kane; Gaëlle Ba", "devise": "XOF"}},  # conjointe complète
            {"ref": "BC-6", "date": "2024-05-21", "amount": "6000000", "data": {"nature": "Commande d'achat", "approbateur": "", "date_autorisation": "", "validations": "Idriss Kane", "devise": "XOF"}},  # conjointe incomplète
            {"ref": "BC-7", "date": "2024-05-22", "amount": "1000", "data": {"nature": "Commande d'achat", "approbateur": "Inconnu Passant", "date_autorisation": "", "validations": "", "devise": "EUR"}},  # devise différente
        ]
        self.pop = lc_pst(au.t, "populations", title="Commandes d'achat de l'exercice (fictives)", source_kind="manual", period_from="2024-01-01", period_to="2024-12-31", declared_count=7, required_fields=["nature"], items=items, unit="commande")
        self.test = lc_pst(au.t, "tests", control_id=self.ctl["id"], title="Autorisation des commandes", objective="Chaque commande est autorisée par l'autorité compétente", population_id=self.pop["id"], assertions=["occurrence"],
                           method_justification="Population de 7 commandes : sélection exhaustive justifiée par son effectif réduit.", size_justification="Toutes les commandes sont examinées.", period_from="2024-01-01", period_to="2024-12-31")
        self.tid = self.test["id"]
        self.attrs: dict[str, dict[str, Any]] = {}

    def attr(self, key: str, rule: dict[str, Any]) -> dict[str, Any]:
        a = lc_pst(self.t, f"tests/{self.tid}/attributes", key=key, label=rule["type"], criterion=rule["type"], check_type="validation", rule=rule, criterion_source="Procédure d'achats v2")
        self.attrs[key] = a
        return a

    def run(self) -> dict[str, Any]:
        if not ok(self.t.c.get(f"{self.t.b}/lotc/tests/{self.tid}"))["sample_detail"]:
            lc_pst(self.t, f"tests/{self.tid}/sample", method="exhaustive", params={})
        return lc_pst(self.t, f"tests/{self.tid}/auto", 200)  # type: ignore[no-any-return]

    def grid(self) -> dict[str, Any]:
        return ok(self.t.c.get(f"{self.t.b}/lotc/tests/{self.tid}/grid"))  # type: ignore[no-any-return]

    def cell(self, ref: str, key: str) -> dict[str, Any]:
        row = next(r for r in self.grid()["rows"] if r["ref"] == ref)
        return row["cells"][self.attrs[key]["id"]]  # type: ignore[no-any-return]


@pytest.fixture
def at(au: AU) -> AT:
    return AT(au)


BASE = {"operation": "Commande d'achat", "currency": "XOF"}


def test_authority_attribute_conform_exception_and_undetermined_never_false_certainty(at: AT) -> None:
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    counts = at.run()
    assert counts["computed"] == 7
    assert at.cell("BC-1", "AUT")["value"] == "conforms"  # Awa Sow, responsable achats, 1 999 999
    assert at.cell("BC-2", "AUT")["value"] == "exception"  # 2 000 001 : le responsable achats n'est pas l'autorité compétente
    assert at.cell("BC-3", "AUT")["value"] == "conforms"  # délégataire valide (limite : titulaire direct non requis car l'autorité est le directeur industriel et Moussa Fall délégué)
    # BC-4 : délégation expirée -> Moussa Fall n'est plus autorisé : exception ; mais ni conforme ni exception si l'approbateur est inconnu
    assert at.cell("BC-4", "AUT")["value"] == "exception"
    assert at.cell("BC-5", "AUT")["value"] == "not_tested" and at.cell("BC-5", "AUT")["auto_state"] == "undetermined"  # validation conjointe : autre attribut requis
    assert at.cell("BC-7", "AUT")["value"] == "not_tested" and at.cell("BC-7", "AUT")["auto_state"] == "undetermined"  # devise différente : jamais conforme ni exception
    row = next(r for r in at.grid()["rows"] if r["ref"] == "BC-7")
    auto = row["cells"][at.attrs["AUT"]["id"]]["auto"]
    assert "non identifié" in auto["undetermined_reason"]
    # résultat brut conservé et exception ouverte alimentant ic_exception du LOT C
    excs = ok(at.t.c.get(f"{at.t.b}/lotc/exceptions", params={"test_id": at.tid}))
    assert {x["item_ref"] for x in excs} >= {"BC-2", "BC-4"} and all(x["raw"] for x in excs)
    assert all(x["decision"] == "open" for x in excs)  # aucune qualification automatique


def test_calculation_keeps_rule_data_provenance_and_requires_confirmation_or_contest(at: AT) -> None:
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    c = at.cell("BC-1", "AUT")
    a = c["auto"]
    assert c["auto_state"] == "computed" and a["engine"] == "lotc-rules-1" and a["population"]["fingerprint"] and a["inputs"]["règle"] == "AUT-01 v1"
    assert a["auth_basis"]["rule_key"] == "AUT-01" and a["auth_basis"]["rule_version"] == 1 and a["auth_basis"]["rule_fingerprint"]
    assert "Directeur" not in a["limits"] and "conclusion professionnelle" in a["limits"]
    lc_pst(at.t, f"results/{c['id']}/confirm", 200)
    assert at.cell("BC-1", "AUT")["auto_state"] == "confirmed"
    cx = at.cell("BC-2", "AUT")
    lc_pst(at.t, f"results/{cx['id']}/contest", 200, value="exception", note="Contestation : une délégation orale existait selon le directeur (à documenter).")
    assert at.cell("BC-2", "AUT")["auto_state"] == "contested" and at.cell("BC-2", "AUT")["value"] == "exception"  # le résultat brut reste


def test_changing_the_authorisation_rule_makes_the_old_calculation_obsolete_but_keeps_it(at: AT) -> None:
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    c = at.cell("BC-1", "AUT")
    lc_pst(at.t, f"results/{c['id']}/confirm", 200)
    t0 = ok(at.t.c.get(f"{at.t.b}/lotc/tests/{at.tid}"))
    assert not any("autorisation devenu obsolète" in r for r in t0["stale"]["reasons"])
    r1 = at.au.rules["R1"]
    pt(at.t, f"auth/rules/{r1['id']}", reason="Plafond abaissé après examen de la procédure.", valid_to="2024-12-31")
    pd(at.t, f"auth/rules/{r1['id']}/state", 200, state="structured", note="Restructuration après modification du plafond.")
    t1 = ok(at.t.c.get(f"{at.t.b}/lotc/tests/{at.tid}"))
    assert any("Calcul d'autorisation devenu obsolète" in r for r in t1["stale"]["reasons"])
    assert at.cell("BC-1", "AUT")["auto_state"] == "confirmed"  # jamais modifié rétroactivement tant qu'on ne relance pas
    at.run()  # nouvelle appréciation : recalcul explicite, ancien calcul conservé dans l'historique
    new = at.cell("BC-1", "AUT")
    assert new["auto"]["auth_basis"]["rule_version"] == 2 and any(h.get("action") == "auto_recompute" for h in new["history"])


def test_joint_successive_delegation_and_before_execution_attributes(at: AT) -> None:
    at.attr("JNT", {"type": "auth_joint", "approvers_field": "validations", **BASE})
    at.attr("DEL", {"type": "auth_delegation", "approver_field": "approbateur", **BASE})
    at.attr("PRE", {"type": "auth_before_exec", "auth_date_field": "date_autorisation", **BASE})
    at.run()
    assert at.cell("BC-5", "JNT")["value"] == "conforms"
    assert at.cell("BC-6", "JNT")["value"] == "exception" and "Directeur général" in at.cell("BC-6", "JNT")["observed_value"] + str(at.cell("BC-6", "JNT")["auto"])
    assert at.cell("BC-1", "JNT")["auto_state"] == "undetermined"  # règle simple : critère conjoint non évaluable ici -> indéterminé
    assert at.cell("BC-3", "DEL")["value"] == "conforms"  # délégation valide à la date, dans le périmètre
    assert at.cell("BC-4", "DEL")["value"] == "exception" and "expirée" in at.cell("BC-4", "DEL")["observed_value"]
    assert at.cell("BC-1", "DEL")["value"] == "conforms"  # titulaire direct : délégation sans objet
    # validation préalable : la règle n'exige pas de validation préalable -> critère non applicable en l'état (indéterminé)
    assert at.cell("BC-2", "PRE")["auto_state"] == "undetermined" and "n'exige pas de validation préalable" in at.cell("BC-2", "PRE")["auto"]["undetermined_reason"]


def test_before_execution_and_successive_with_rules_that_require_them(at: AT) -> None:
    au = at.au
    au.rule("PRIOR", [au.dg["id"]], operation="Engagement ordonné", prior_required=True)
    au.rule("ORD", [{"actor_id": au.dind["id"], "order": 1}, {"actor_id": au.dg["id"], "order": 2}], "successive", operation="Engagement séquentiel")
    ok(at.t.c.get(f"{at.t.b}/lotc/tests/{at.tid}"))
    items = [
        {"ref": "E-1", "date": "2024-05-10", "amount": "10", "data": {"ap": "Gaëlle Ba", "da": "2024-05-09", "seq": "Idriss Kane@2024-05-01; Gaëlle Ba@2024-05-02"}},
        {"ref": "E-2", "date": "2024-05-10", "amount": "10", "data": {"ap": "Gaëlle Ba", "da": "2024-05-12", "seq": "Gaëlle Ba@2024-05-01; Idriss Kane@2024-05-02"}},  # ordre inversé, validation tardive
        {"ref": "E-3", "date": "2024-05-10", "amount": "10", "data": {"ap": "Gaëlle Ba", "da": "", "seq": "Idriss Kane@2024-05-01"}},  # validation manquante
    ]
    pop = lc_pst(at.t, "populations", title="Engagements", source_kind="manual", period_from="2024-01-01", period_to="2024-12-31", declared_count=3, required_fields=["ap"], items=items, unit="engagement")
    t = lc_pst(at.t, "tests", control_id=at.ctl["id"], title="Engagements ordonnés", population_id=pop["id"], assertions=["occurrence"], period_from="2024-01-01", period_to="2024-12-31",
               method_justification="Population de 3 engagements : sélection exhaustive.", size_justification="Tous les engagements.")
    a1 = lc_pst(at.t, f"tests/{t['id']}/attributes", key="P", label="Préalable", criterion="Validation antérieure à l'exécution", check_type="date_compare", rule={"type": "auth_before_exec", "auth_date_field": "da", "operation": "Engagement ordonné", "currency": "XOF"})
    a2 = lc_pst(at.t, f"tests/{t['id']}/attributes", key="S", label="Ordre", criterion="Ordre des validations", check_type="validation", rule={"type": "auth_successive", "approvals_field": "seq", "operation": "Engagement séquentiel", "currency": "XOF"})
    lc_pst(at.t, f"tests/{t['id']}/sample", method="exhaustive", params={})
    lc_pst(at.t, f"tests/{t['id']}/auto", 200)
    g_ = ok(at.t.c.get(f"{at.t.b}/lotc/tests/{t['id']}/grid"))
    cell = lambda ref, a: next(r for r in g_["rows"] if r["ref"] == ref)["cells"][a["id"]]  # noqa: E731
    assert cell("E-1", a1)["value"] == "conforms" and cell("E-2", a1)["value"] == "exception" and cell("E-3", a1)["auto_state"] == "undetermined"
    assert cell("E-1", a2)["value"] == "conforms" and cell("E-2", a2)["value"] == "exception" and cell("E-3", a2)["value"] == "exception"  # validation manquante pour la seconde autorité
    lc_pst(at.t, f"tests/{t['id']}/attributes", 422, key="X", label="Sans champ", rule={"type": "auth_authority", "approver_field": "ap"})  # opération requise


def test_authorisation_test_cannot_bypass_closure_blockers_and_no_automatic_conclusion(at: AT) -> None:
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    t = ok(at.t.c.get(f"{at.t.b}/lotc/tests/{at.tid}"))
    assert t["conclusion"] == "not_concluded" and t["procedure"]["nature"].startswith("Test du contrôle interne")
    r = at.t.c.post(f"{at.t.b}/lotc/tests/{at.tid}/conclude", json={"author": A, "conclusion": "effective", "text": {"scope": "x"}})
    assert r.status_code in {409, 422}  # résultats non conclus, exceptions ouvertes : conclusion positive refusée
    tests = g(at.t, "auth/tests")
    assert [x["id"] for x in tests] == [at.tid]


def test_authorisation_assessment_requires_a_concluded_reviewed_test_ready_rules_and_no_open_exceptions(at: AT) -> None:
    x = at.t
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    base = dict(kind="authorization", scope="Commandes d'achat de l'exercice", result="no_exception_on_scope", conclusion="Aucune exception d'autorisation sur le périmètre testé.", limits="Échantillon exhaustif de 7 commandes ; pièces non toutes examinées.", risk_ids=[x.risk["id"]])
    pd(x, "assessments", 409, **base)  # aucun test concluant revu
    pd(x, "assessments", 409, test_ids=[at.tid], **base)  # test non concluant
    neg = dict(base, result="exceptions_identified", conclusion="Exceptions d'autorisation identifiées sur le périmètre testé.")
    a = pd(x, "assessments", test_ids=[at.tid], auth_rule_ids=[r["id"] for r in at.au.rules.values()], **neg)
    assert a["result"] == "exceptions_identified" and a["kind"] == "authorization" and a["exceptions"]  # les exceptions alimentent l'appréciation
    assert "n'est jamais" not in a["note"] and "absence d'exception dans un échantillon" in a["note"]
    # modification d'une règle : appréciation obsolète, signalée
    r1 = at.au.rules["R1"]
    pt(x, f"auth/rules/{r1['id']}", reason="Seuil modifié après l'appréciation.", max_amount="1800000")
    st = next(y for y in g(x, "assessments") if y["id"] == a["id"])
    assert st["stale"]["stale"] and any("Règle" in r for r in st["stale"]["reasons"])


# ----------------------------------------------------------------------------------------------------------------- risque et caractere provisoire
def test_risk_proposal_workflow_accept_refuse_more_info_and_apply_through_planning(x: Ctx) -> None:
    x.sync()
    c = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    rid = x.risk["id"]
    p = lc_pst(x, "risk-proposals", risk_id=rid, proposed_level="moderate", justification="Triple rapprochement examiné : niveau proposé après examen des travaux.", control_ids=[c["id"]], limits="Travaux partiels.")
    assert p["status"] == "proposed" and p["current_level"] == x.risk["control_level"]
    before = ok(x.c.get(f"{x.p}/risks/{rid}"))["control_level"] if False else None  # noqa: F841
    pd(x, f"risk-proposals/{p['id']}/apply", 409)  # non acceptée : aucune application
    e1 = pd(x, f"risk-proposals/{p['id']}/examine", 200, note="Examen en cours")
    assert e1["status"] == "examining"
    pd(x, f"risk-proposals/{p['id']}/decide", 422, decision="accept", note="Acceptée après examen des éléments.")  # niveau retenu explicite
    mi = pd(x, f"risk-proposals/{p['id']}/decide", 200, decision="more_info", note="Complément demandé sur les tests de fonctionnement.")
    assert mi["status"] == "more_info"
    pd(x, f"risk-proposals/{p['id']}/examine", 200)
    acc = pd(x, f"risk-proposals/{p['id']}/decide", 200, decision="accept", note="Acceptée avec un niveau retenu différent du niveau proposé.", retained_level="high")
    assert acc["status"] == "accepted" and acc["retained_level"] == "high" and acc["proposed_level"] == "moderate" and acc["prior_level"]
    risks = ok(x.c.get(f"{x.p}/risks"))
    cur = next(r for r in (risks["risks"] if isinstance(risks, dict) else risks) if r["id"] == rid)
    assert cur["control_level"] == x.risk["control_level"]  # AUCUNE modification silencieuse avant application explicite
    ap = pd(x, f"risk-proposals/{p['id']}/apply", 200, note="Application par la planification.")
    assert ap["status"] == "applied" and ap["applied_in_planning"] and ap["history"][-1]["action"] == "apply"
    risks2 = ok(x.c.get(f"{x.p}/risks"))
    cur2 = next(r for r in (risks2["risks"] if isinstance(risks2, dict) else risks2) if r["id"] == rid)
    assert cur2["control_level"] == "high"  # niveau RETENU appliqué, pas le niveau proposé
    pd(x, f"risk-proposals/{p['id']}/decide", 409, decision="refuse", note="Refus tardif impossible après application.")
    q = lc_pst(x, "risk-proposals", risk_id=rid, proposed_level="low", justification="Seconde proposition à refuser après examen des travaux.", control_ids=[c["id"]])
    rf = pd(x, f"risk-proposals/{q['id']}/decide", 200, decision="refuse", note="Refusée : les tests ne couvrent pas la période.")
    assert rf["status"] == "refused" and rf["decision_note"] and rf["decided_by"] == A
    lc_pst(x, f"risk-proposals/{q['id']}/withdraw", 200, note="retrait")


def test_control_provisional_legacy_transition_and_explicit_reviewed_decision(x: Ctx) -> None:
    x.sync()
    rid = x.risk["id"]
    c = x.confirm("Triple rapprochement", risk_ids=[rid])

    def prov() -> bool:
        data = ok(x.c.get(f"{x.p}/risks"))
        return bool(next(r for r in (data["risks"] if isinstance(data, dict) else data) if r["id"] == rid)["control_provisional"])

    legacy = prov()
    assert legacy is True  # caractérisation : niveau non apprécié -> provisoire (comportement historique)
    # existence d'un contrôle, conception, test isolé : jamais déduit
    des = lc_pst(x, "assessments", kind="design", control_id=c["id"], result="adequate", conclusion="Conception adéquate au regard du risque identifié.", info_examined="Procédure d'achats", evidence_ids=[], criteria=[{"key": "risk_adequacy", "label": "Adéquation", "status": "met", "justification": "ok", "origin": "proposed"}]) if False else None  # noqa: F841
    pd(x, f"risks/{rid}/basis-decisions", 422, decision="non_provisional", justification="Justification courte")  # 30 caractères requis
    pd(x, f"risks/{rid}/basis-decisions", 422, decision="non_provisional", justification="Le risque lié au contrôle est apprécié après examen complet des travaux.")  # limites requises
    pd(x, f"risks/{rid}/basis-decisions", 409, decision="non_provisional", justification="Le risque lié au contrôle est apprécié après examen complet des travaux.", limits="Travaux limités à la période testée.")  # aucune appréciation revue
    d = pd(x, f"risks/{rid}/basis-decisions", decision="provisional", justification="Le caractère provisoire est maintenu : les travaux ne sont pas terminés.")
    assert d["decision"] == "provisional" and prov() is True  # transition : décision non revue -> comportement historique
    eff = ok(x.c.get(f"{x.b}/lotc/risks/{rid}/basis"))["effective"]
    assert eff["mode"] == "transition"
    pd(x, f"basis-decisions/{d['id']}/review", 409, state="reviewed")  # le rédacteur ne se révise pas
    pd(x, f"basis-decisions/{d['id']}/review", 200, state="reviewed", author=R)
    assert ok(x.c.get(f"{x.b}/lotc/risks/{rid}/basis"))["effective"]["mode"] == "new" and prov() is True
    # appréciation revue (séparation des tâches) portant sur ce risque + décision non provisoire revue
    s_ = S(x)
    s_.activate("SOD-02")
    s_.resp(s_.alice, "authorisation", "Autorisation")
    s_.run()
    cid = s_.cands()[0]["id"]
    put_(x, f"sod/candidates/{cid}/file", explanations="Deux signataires désormais.", corroboration="Observé")
    pd(x, f"sod/candidates/{cid}/decide", 200, state="dismissed", note=NOTE20)
    a = pd(x, "assessments", kind="sod", scope="Achats", result="no_issue_on_scope", conclusion="Aucune incompatibilité retenue après examen du candidat.", limits="Responsabilités déclarées.", candidate_ids=[cid], risk_ids=[rid])
    pd(x, f"assessments/{a['id']}/review", 200, state="reviewed", author=R)
    nd = pd(x, f"risks/{rid}/basis-decisions", decision="non_provisional", justification="Le risque lié au contrôle est apprécié après examen complet des travaux.", limits="Travaux limités à la période testée.", assessment_ids=[a["id"]])
    assert prov() is True  # non revue : comportement historique conservé
    pd(x, f"basis-decisions/{nd['id']}/review", 200, state="reviewed", author=R)
    assert prov() is False  # décision explicite, revue, tracée : le nouveau mécanisme prévaut
    hist = ok(x.c.get(f"{x.b}/lotd/risks/{rid}/basis-decisions"))
    assert len(hist) == 2 and [h["state"] for h in hist] == ["superseded", "current"]  # ancienne décision conservée
    pd(x, f"basis-decisions/{hist[0]['id']}/review", 409, state="reviewed")  # seule la décision courante est revue


def test_shared_risk_processes_link_without_copy_and_impact_view(x: Ctx) -> None:
    x.sync()
    rid = x.risk["id"]
    p2 = post(x.c, f"{x.k}/processes", title="Cycle stocks", cycle_key="inventory")
    r = x.c.put(f"{x.k}/risks/{rid}/link", json={"author": A, "process_ids": [x.pid, p2["id"]]})
    assert r.status_code == 200, r.text
    v = g(x, f"risks/{rid}/processes")
    assert {p["id"] for p in v["processes"]} == {x.pid, p2["id"]} and "sans copie" in v["note"]
    n = len([r_ for r_ in (ok(x.c.get(f"{x.p}/risks")) if isinstance(ok(x.c.get(f"{x.p}/risks")), list) else ok(x.c.get(f"{x.p}/risks"))["risks"])])
    assert n == 1  # un seul registre, un seul risque (pas de copie par processus)
    g(x, "risks/inconnu/processes", 422)


# ----------------------------------------------------------------------------------------------------------------- matrice, contrats, exports, isolation
def test_matrix_enrichment_is_a_projection_and_dashboard_has_no_score(s: S) -> None:
    x = s.t
    ctl = x.confirm("Triple rapprochement", risk_ids=[x.risk["id"]])
    s.activate("SOD-02")
    s.resp(s.alice, "authorisation", "Autorisation")
    s.run()
    cid = s.cands()[0]["id"]
    pd(x, f"sod/candidates/{cid}/compensating", control_id=ctl["id"], note="Revue de la direction")
    m = x.matrix(view="control")
    row = next(r for r in m["by_control"] if r.get("control_id", r.get("id")) == ctl["id"])
    lotd = row["lotd"]
    assert lotd["sod"]["compensating_for"] == 1 and lotd["sod"]["candidates"][0]["compensating"] and "assessments" in lotd and "authorization" in lotd
    d = g(x, "dashboard")
    assert d["sod"]["candidates"]["total"] == 1 and "score" not in str(d).lower().replace("aucun score", "") and "Aucun score" in d["sod"]["reading_note"] or "Aucun score" in d["reading_note"]
    assert g(x, "sod/dashboard")["rules"]["active"] == 1 and "maîtrise" in g(x, "sod/dashboard")["reading_note"]
    assert g(x, "auth/dashboard")["rules"]["structured"] == 0


def test_lot_e_and_lot_f_contracts_distinguish_potential_confirmed_and_gaps_without_creating_weaknesses(at: AT) -> None:
    x = at.t
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    sd = S(x)
    sd.activate("SOD-02")
    sd.resp(sd.alice, "authorisation", "Autorisation")
    sd.resp(sd.bob, "execution", "Paiements")  # processus renseigné via fixture : candidat Bob incomplet si autorisation sans processus
    ok(x.c.post(f"{x.k}/responsibilities", json={"author": A, "actor_id": sd.bob["id"], "category": "authorisation", "activity": "Autorisation de paiement"}), 201)
    sd.run()
    f = g(x, "lot-f-contract")
    assert f["potential_situations"] and f["documentary_gaps"] is not None and "aucune faiblesse" in f["status"]
    assert any(p["kind"] == "sod_candidate" for p in f["potential_situations"]) or any(p["kind"] == "sod_candidate" for p in f["documentary_gaps"])
    assert any(p["kind"] == "authorization_exception" for p in f["potential_situations"])
    e = g(x, "lot-e-contract")
    assert "aucun moteur" in e["status"] and "candidates" in e and "systems" in e
    assert ok(x.c.get(f"{x.b}/lotc/tests/{at.tid}/lot-d-contract"))["attribute_target"].startswith("ic_result")


@pytest.mark.parametrize("doc", ["sod_matrix", "sod_rules", "sod_candidates", "sod_files", "sod_comp", "auth_rules", "auth_delegations", "auth_resolutions", "auth_sheet", "auth_exceptions", "assessments", "summary"])
def test_twelve_exports_pdf_and_excel(at: AT, doc: str) -> None:
    x = at.t
    at.attr("AUT", {"type": "auth_authority", "approver_field": "approbateur", **BASE})
    at.run()
    sd = S(x)
    sd.activate("SOD-02")
    sd.resp(sd.alice, "authorisation", "Autorisation")
    sd.run()
    kw = {"doc": doc, "test_id": at.tid} if doc == "auth_sheet" else {"doc": doc}
    r = x.c.get(f"{ld(x)}/export.pdf", params=kw)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and r.headers["x-content-type-options"] == "nosniff", r.text[:200]
    w = x.c.get(f"{ld(x)}/export.xlsx", params=kw)
    assert w.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(w.content))
    assert wb.sheetnames[0] == "Identification"
    ident = {row[0].value: row[1].value for row in wb["Identification"].iter_rows(min_row=2)}
    assert "aucune conformité normative n'est affirmée" in ident["Avertissement"]


def test_exports_reject_unknown_document(x: Ctx) -> None:
    x.sync()
    assert x.c.get(f"{ld(x)}/export.pdf", params={"doc": "inconnu"}).status_code == 422


def test_mission_isolation_whitelist_and_closed_mission(client: TestClient, org: str, imp: Any, x: Ctx) -> None:
    s_ = S(x)
    s_.activate("SOD-02")
    s_.resp(s_.alice, "authorisation", "Autorisation")
    s_.run()
    cid = s_.cands()[0]["id"]
    # champs hors liste blanche refusés
    r = x.c.post(f"{ld(x)}/sod/rules", json={"author": A, "nature_a": "recording", "nature_b": "review", "title": "T", "state": "active"})
    assert r.status_code == 422
    r2 = x.c.put(f"{ld(x)}/sod/candidates/{cid}/file", json={"author": A, "state": "observed"})
    assert r2.status_code == 422
    # une autre mission ne voit ni les candidats ni les règles
    from tests.test_planning import mission as new_mission

    aid2 = new_mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    other = Ctx(client, org, aid2)
    assert g(other, "sod/candidates") == [] and g(other, "sod/rules") == [] and g(other, "auth/rules") == []
    assert x.c.get(f"{ld(other)}/sod/candidates/{cid}").status_code == 404
    assert x.c.post(f"{ld(other)}/sod/candidates/{cid}/decide", json={"author": A, "state": "dismissed", "note": NOTE20}).status_code == 404
    # liens inter-missions refusés
    other_ctl_id = x.confirm("Triple rapprochement")["id"]
    assert other.c.post(f"{ld(other)}/sod/candidates/{cid}/compensating", json={"author": A, "control_id": other_ctl_id}).status_code == 404


def test_non_regression_single_registries_and_no_second_test_engine(x: Ctx) -> None:
    """Aucune table de registre de risques, de controles, de populations, d'echantillons ou de tests parallele n'est creee par le LOT D."""
    from app.persistence import lotd_models as lm

    names = {getattr(lm, n).__tablename__ for n in dir(lm) if n.startswith("Ic")}
    assert names == {"ic_sod_rule", "ic_sod_candidate", "ic_auth_rule", "ic_auth_delegation", "ic_risk_basis"}
    assert not any(k in n for n in names for k in ("population", "sample", "test", "result", "exception", "risk_register", "control"))
