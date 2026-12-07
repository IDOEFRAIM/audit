"""Etape III, LOT F : consolidation, constats, recommandations, reponses, revue, communication (AuditFinding, D11), matrice, rapports.
Garde-fous : aucune creation / fusion / qualification / severite / communication automatique, categories non interchangeables, cause
inconnue conservee, impact non quantifie jamais zero, aucun montant somme, instantane communique jamais reecrit, rapport fige."""

import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_control_lot_c import W
from tests.test_planning import A

R = "Réviseur indépendant"
N = "Justification professionnelle de l'auditeur pour le test automatisé."
CONFIRM = "Exceptions établies et reliées à des preuves ; critère issu de la procédure d'achat."


def lf(t: Ctx) -> str:
    return f"{t.b}/lotf"


def g(t: Ctx, path: str, code: int = 200, **q: Any) -> Any:
    r = t.c.get(f"{lf(t)}/{path}", params=q)
    assert r.status_code == code, r.text
    return r.json()


def pf(t: Ctx, path: str, code: int = 201, **b: Any) -> Any:
    author = b.pop("author", A)
    r = t.c.post(f"{lf(t)}/{path}", json={"author": author, **b})
    assert r.status_code == code, r.text
    return r.json()


def pt(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    r = t.c.patch(f"{lf(t)}/{path}", json={"author": A, **b})
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture
def w(x: Ctx) -> W:  # noqa: F811
    return W(x)


def exceptions(w: W) -> list[dict[str, Any]]:
    return ok(w.t.c.get(f"{w.t.b}/lotc/exceptions", params={"test_id": w.tid}))  # type: ignore[no-any-return]


def evidence(t: Ctx, title: str = "Pièce probante (fictive)") -> dict[str, Any]:
    return post(t.c, f"{t.k}/evidence", source_type="operational_document", title=title)  # type: ignore[no-any-return]


def ready(w: W) -> dict[str, Any]:
    """Constat potentiel complet (critère, condition, périmètre, période, limites, sévérité, résultat source associé, preuve)."""
    t = w.t
    w.complete()
    ex = exceptions(w)[0]
    ev = evidence(t)
    f = pf(t, "findings", title="Paiement sans bon de réception", categories=["functioning"], cycle_keys=["purchases"], risk_ids=[t.risk["id"]], control_ids=[w.control["id"]], evidence_ids=[ev["id"]],
           criterion={"text": "La procédure exige un rapprochement facture / bon de commande / bon de réception.", "source": "Procédure d'achat v2"}, condition={"text": "Certaines factures examinées ne comportent pas le bon de réception.", "tested": 12, "count": 3},
           scope_text="Factures fournisseurs de l'exercice", period_from="2024-01-01", period_to="2024-12-31", limits="Échantillon exhaustif de 12 factures ; pièces non toutes retrouvées.")
    pf(t, f"findings/{f['id']}/links", source_kind="exception", source_id=ex["id"], reason="Exception établie sur l'attribut bon de réception.")
    pf(t, f"findings/{f['id']}/severity", 200, level="moderate", justification="Risque de paiement de marchandises non réceptionnées sur une partie des factures.")
    return f  # type: ignore[no-any-return]


def confirm_and_review(w: W) -> dict[str, Any]:
    t = w.t
    f = ready(w)
    pf(t, f"findings/{f['id']}/recommendations", text="Formaliser la preuve du rapprochement avant paiement.", priority="high")
    pf(t, f"findings/{f['id']}/qualify", 200, qualification="confirmed", note=CONFIRM)
    pf(t, f"findings/{f['id']}/review", 200, action="submit")
    pf(t, f"findings/{f['id']}/review", 200, action="approve", author=R)
    return f


# ----------------------------------------------------------------------------------------------------------------- migration
def test_migration_0025_is_additive_and_reversible_on_a_real_database(tmp_path: Any) -> None:
    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    url = f"sqlite:///{tmp_path / 'lotf.db'}"
    _migrate(url, "0024")
    eng = create_engine(url)
    assert "ic_finding" not in inspect(eng).get_table_names() and "ic_it_scope" in inspect(eng).get_table_names()
    _migrate(url, "head")
    assert {"ic_finding", "ic_finding_link", "ic_consol_decision", "ic_recommendation", "ic_communication", "ic_report", "ic_cycle_conclusion"} <= set(inspect(eng).get_table_names())
    _migrate(url, "0024", down=True)
    after = set(inspect(eng).get_table_names())
    assert "ic_finding" not in after and "ic_it_scope" in after and "ic_test" in after
    _migrate(url, "head")
    eng.dispose()


def test_no_second_registry_tables() -> None:
    from app.persistence import lotf_models as lm

    names = {getattr(lm, n).__tablename__ for n in dir(lm) if n.startswith("Ic")}
    assert not any(k in n for n in names for k in ("risk", "control", "evidence", "procedure", "followup", "population", "sample"))


# ----------------------------------------------------------------------------------------------------------------- consolidation
def test_consolidation_center_shows_real_categories_and_creates_nothing_automatically(w: W) -> None:
    t = w.t
    w.complete()
    items = g(t, "consolidation/items")
    cats = {i["category"] for i in items}
    assert "exception" in cats and "gap" in cats and "limitation" in cats  # exceptions, test non conclu, population non vérifiée
    ex = [i for i in items if i["category"] == "exception"]
    assert all(i["category_label"] == "Exception" for i in ex)
    assert not any(i["category"] == "potential" and i["source_kind"] == "exception" for i in items)  # une exception n'est pas une faiblesse
    assert any(i["category"] == "gap" and "non conclu" in i["label"].lower() for i in items)  # un contrôle non testé n'est pas inefficace
    assert g(t, "findings") == []  # aucun constat créé automatiquement
    d = g(t, "dashboard")
    assert d["findings"]["total"] == 0 and "Aucun score global" in d["reading_note"]
    assert g(t, "consolidation/items", category="exception") == ex


def test_consolidation_is_idempotent_proposals_are_deterministic_and_never_merge(w: W) -> None:
    t = w.t
    w.complete()
    assert g(t, "consolidation/items") == g(t, "consolidation/items")
    p1, p2 = g(t, "consolidation/proposals"), g(t, "consolidation/proposals")
    assert p1 == p2 and p1 and all(p["state"] == "proposition" and "aucune fusion" in p["note"] for p in p1)
    assert any(any(bs["basis"] == "contrôle" for bs in p["basis"]) for p in p1)
    assert g(t, "findings") == []


def test_consolidation_decisions_keep_the_source_and_are_recorded_with_fingerprint(w: W) -> None:
    t = w.t
    w.complete()
    it = next(i for i in g(t, "consolidation/items") if i["category"] == "limitation")
    pf(t, "consolidation/decide", 422, source_kind=it["source_kind"], source_id=it["source_id"], decision="dismissed", note="court")
    pf(t, "consolidation/decide", 422, source_kind=it["source_kind"], source_id=it["source_id"], decision="inconnue", note=N)
    d = pf(t, "consolidation/decide", source_kind=it["source_kind"], source_id=it["source_id"], decision="postponed", note="Décision reportée après obtention de la population complète.")
    assert d["label"] == "Décision reportée"
    again = next(i for i in g(t, "consolidation/items") if i["source_id"] == it["source_id"] and i["category"] == "limitation")
    assert again["state"] == "decided" and again["decision"]["decision"] == "postponed"
    pf(t, "consolidation/decide", 409, source_kind="exception", source_id="inconnu", decision="dismissed", note=N)


# ----------------------------------------------------------------------------------------------------------------- constats
def test_create_potential_finding_needs_no_unknown_information_and_keeps_unknown_cause(w: W) -> None:
    t = w.t
    f = pf(t, "findings", title="Rapprochement non systématique")
    assert f["ref"] == "F-001" and f["qualification"] == "potential" and f["cause"] == {"state": "unknown", "text": None} and f["cause_label"] == "Cause inconnue"
    assert f["severity_label"] == "Non appréciée" and f["effect"] == {} and f["freshness"]["state"] == "ok" and f["communication_label"] == "Non communiqué"
    assert pf(t, "findings", title="Second constat")["ref"] == "F-002"
    pf(t, "findings", 422, title="x")
    pf(t, "findings", 422, title="Catégorie inconnue", categories=["inconnue"])
    pf(t, "findings", 422, title="Cause d'état inconnu", cause={"state": "inventee"})
    pf(t, "findings", 422, title="Période incohérente", period_from="2024-06-01", period_to="2024-01-01")
    assert len(g(t, "findings")) == 2


def test_confirmation_requires_criterion_condition_evidence_scope_period_limits_link_and_severity(w: W) -> None:
    t = w.t
    f = pf(t, "findings", title="Constat à confirmer")
    r = t.c.post(f"{lf(t)}/findings/{f['id']}/qualify", json={"author": A, "qualification": "confirmed", "note": N})
    assert r.status_code == 409
    for part in ("critère", "condition constatée", "éléments probants", "périmètre", "période", "limites", "résultat source"):
        assert part in r.text
    assert "justification administrative ne remplace pas une preuve" in r.text
    pf(t, f"findings/{f['id']}/qualify", 422, qualification="confirmed", note="court")
    pf(t, f"findings/{f['id']}/qualify", 422, qualification="inconnue", note=N)


def test_severity_is_required_to_confirm(w: W) -> None:
    t = w.t
    f = ready(w)
    from app.persistence.lotf_models import IcFinding  # noqa: F401

    pt(t, f"findings/{f['id']}", reason="Retrait de la sévérité impossible : on teste sans.", limits="Limites précisées pour le test de sévérité.")
    nf = pf(t, "findings", title="Sans sévérité", criterion={"text": "Critère", "source": "Procédure"}, condition={"text": "Condition constatée"}, evidence_ids=[f["evidence_ids"][0]], scope_text="Périmètre", period_from="2024-01-01", period_to="2024-12-31", limits="Limites suffisantes pour le test.")
    pf(t, f"findings/{nf['id']}/links", source_kind="exception", source_id=g(t, f"findings/{f['id']}")["links"][0]["source_id"], reason="Même exception, constat distinct de test.")
    r = t.c.post(f"{lf(t)}/findings/{nf['id']}/qualify", json={"author": A, "qualification": "confirmed", "note": N})
    assert r.status_code == 409 and "sévérité" in r.text


def test_full_confirmation_path_cause_unknown_and_effect_unquantified_stay_as_such(w: W) -> None:
    t = w.t
    f = ready(w)
    c = pf(t, f"findings/{f['id']}/qualify", 200, qualification="confirmed", note=CONFIRM)
    assert c["qualification"] == "confirmed" and c["cause"]["state"] == "unknown" and c["effect"] == {}
    assert len(c["links"]) == 1 and c["links"][0]["freshness"] == "ok" and c["review_state"] == "draft"  # la qualification est indépendante de la revue
    assert all(x["decision"] == "open" for x in exceptions(w))  # l'exception source n'est pas modifiée


def test_dismissal_limitation_and_gap_need_a_note_and_stay_distinct_categories(w: W) -> None:
    t = w.t
    for q, label in (("dismissed", "Écarté"), ("limitation", "Requalifié en limitation des travaux"), ("gap", "Requalifié en lacune documentaire")):
        f = pf(t, "findings", title=f"Constat {q}")
        pf(t, f"findings/{f['id']}/qualify", 422, qualification=q, note="court")
        assert pf(t, f"findings/{f['id']}/qualify", 200, qualification=q, note="Motif documenté de la requalification (15 caractères).")["qualification_label"] == label
    assert {x["qualification"] for x in g(t, "findings")} == {"dismissed", "limitation", "gap"}
    assert g(t, "findings", qualification="limitation")[0]["title"] == "Constat limitation"


def test_amounts_are_decimal_with_currency_source_nature_and_never_summed(w: W) -> None:
    t = w.t
    f = pf(t, "findings", title="Impact financier")
    eff = {"kinds": ["financial", "potential"], "text": "Paiements concernés", "amounts": [
        {"amount": "1 500 000,50", "currency": "xof", "nature": "observed", "source": "Journal des paiements"},
        {"amount": "2000", "currency": "EUR", "nature": "estimate", "source": "Contrat fournisseur", "method": "Quantité commandée × prix unitaire contractuel"}]}
    u = pt(t, f"findings/{f['id']}", reason="Impacts documentés avec leur source.", effect=eff)
    amts = u["effect"]["amounts"]
    assert amts[0]["amount"] == "1500000.50" and amts[0]["currency"] == "XOF" and amts[1]["currency"] == "EUR" and "total" not in str(u["effect"]).lower()
    cases = [
        ({"amount": 10.5, "currency": "XOF", "nature": "observed", "source": "s"}, "flottant"), ({"amount": "10", "nature": "observed", "source": "s"}, "Devise"),
        ({"amount": "10", "currency": "XOF", "nature": "estimate", "source": "s"}, "méthode"), ({"amount": "10", "currency": "XOF", "nature": "exposed", "source": "s"}, "Nature du montant"),
        ({"amount": "10", "currency": "XOF", "nature": "observed"}, "Source"), ({"amount": "-1", "currency": "XOF", "nature": "observed", "source": "s"}, "positif"),
    ]
    for bad, why in cases:
        r = t.c.patch(f"{lf(t)}/findings/{f['id']}", json={"author": A, "reason": "Montant invalide à refuser.", "effect": {"amounts": [bad]}})
        assert r.status_code == 422 and why in r.text, (bad, r.text)
    g2 = pf(t, "findings", title="Sans montant", effect={"kinds": ["unknown"], "text": "Impact inconnu"})
    assert g2["effect"]["amounts"] == [] and g2["effect"]["kinds"] == ["unknown"]  # impact non quantifié : jamais zéro


def test_severity_is_appreciated_motivated_and_never_computed(w: W) -> None:
    t = w.t
    f = pf(t, "findings", title="Sévérité")
    pf(t, f"findings/{f['id']}/severity", 422, level="critical", justification=N)
    pf(t, f"findings/{f['id']}/severity", 422, level="high", justification="court")
    s = pf(t, f"findings/{f['id']}/severity", 200, level="high", justification="Montants et fréquence documentés par l'auditeur sur l'exercice.")
    assert s["severity"]["level"] == "high" and s["severity"]["significant"] is None and s["severity_label"] == "Élevée"
    pf(t, f"findings/{f['id']}/severity", 422, level="high", justification=N, significant=True, significant_note="court")
    s2 = pf(t, f"findings/{f['id']}/severity", 200, level="high", justification=N, significant=True, significant_note="Qualifiée significative : exposition récurrente sur l'ensemble de la période examinée.")
    assert s2["severity"]["significant"] is True
    assert any(h["action"] == "severity" for h in g(t, f"findings/{f['id']}")["history"])


# ----------------------------------------------------------------------------------------------------------------- associations
def test_links_keep_type_version_fingerprint_reason_and_dissociation_never_deletes_the_source(w: W) -> None:
    t = w.t
    f = ready(w)
    lk = g(t, f"findings/{f['id']}")["links"][0]
    assert lk["source_kind"] == "exception" and lk["fingerprint"] and lk["consulted_at"] and "établie" in lk["reason"] and lk["created_by"] == A
    n_exc = len(exceptions(w))
    pf(t, f"findings/{f['id']}/links", 409, source_kind="exception", source_id=lk["source_id"], reason="Doublon d'association à refuser.")
    pf(t, f"findings/{f['id']}/links", 422, source_kind="inconnu", source_id=lk["source_id"], reason=N)
    pf(t, f"findings/{f['id']}/links", 422, source_kind="exception", source_id=lk["source_id"], reason="court")
    pf(t, f"links/{lk['id']}/dissociate", 200, note="Association erronée : exception relative à un autre contrôle.")
    assert g(t, f"findings/{f['id']}")["links"] == [] and len(exceptions(w)) == n_exc  # résultat source intact
    f2 = pf(t, "findings", title="Autre constat sur la même exception")
    pf(t, f"findings/{f2['id']}/links", source_kind="exception", source_id=lk["source_id"], reason="Même exception, autre problématique distincte.")
    pf(t, f"findings/{f['id']}/links", source_kind="exception", source_id=lk["source_id"], reason="Réassociation après examen complémentaire.")
    items = [i for i in g(t, "consolidation/items") if i["source_id"] == lk["source_id"]]
    assert items and {x["ref"] for x in items[0]["findings"]} == {"F-001", "F-002"}


def test_creating_a_finding_from_results_requires_motivated_links(w: W) -> None:
    t = w.t
    w.complete()
    ex = exceptions(w)
    f = pf(t, "findings", title="Créé depuis des résultats", from_sources=[{"source_kind": "exception", "source_id": ex[0]["id"], "reason": "Exception retenue comme point de départ du constat."}])
    assert len(f["links"]) == 1
    r = t.c.post(f"{lf(t)}/findings", json={"author": A, "title": "Sans motif", "from_sources": [{"source_kind": "exception", "source_id": ex[0]["id"]}]})
    assert r.status_code == 422


def test_manual_grouping_and_ungrouping_never_merge_findings(w: W) -> None:
    t = w.t
    a, b = pf(t, "findings", title="Constat A"), pf(t, "findings", title="Constat B")
    out = pf(t, "findings/group", 200, finding_ids=[a["id"], b["id"]], issue_key="ACHATS-RAPPROCHEMENT", note="Même problématique de rapprochement avant paiement.")
    assert {x["issue_key"] for x in out} == {"ACHATS-RAPPROCHEMENT"} and len(g(t, "findings")) == 2
    pf(t, "findings/group", 422, finding_ids=[a["id"]], issue_key="K", note="court")
    u = pf(t, f"findings/{b['id']}/ungroup", 200, note="Regroupement erroné : problématiques différentes.")
    assert u["issue_key"] is None and g(t, f"findings/{b['id']}")["history"][-1]["action"] == "ungroup"


# ----------------------------------------------------------------------------------------------------------------- recommandations et reponses
def test_recommendations_proposed_by_auditor_and_management_response_never_presumed(w: W) -> None:
    t = w.t
    f = ready(w)
    r1 = pf(t, f"findings/{f['id']}/recommendations", text="Formaliser la preuve du rapprochement avant paiement.", service="Comptabilité fournisseurs", priority="high", due_proposed="2025-03-31")
    r2 = pf(t, f"findings/{f['id']}/recommendations", text="Traiter les exceptions avant tout paiement.", priority="moderate")
    assert r1["ref"] == f"{f['ref']}-R1" and r2["ref"].endswith("-R2") and r1["response"]["state"] == "none" and r1["accepted_by_management"] is False
    pf(t, f"findings/{f['id']}/recommendations", 422, text="court")
    pf(t, f"findings/{f['id']}/recommendations", 422, text="Recommandation valide mais priorité inconnue", priority="critique")
    pf(t, f"recommendations/{r1['id']}/response", 422, state="agree", date="2025-01-10")
    pf(t, f"recommendations/{r1['id']}/response", 422, state="inconnu", by="DAF")
    before = g(t, f"findings/{f['id']}")
    a = pf(t, f"recommendations/{r1['id']}/response", 200, state="agree", by="DAF (fictif)", owner="Responsable comptable", due="2025-04-30", comments="Procédure à mettre à jour.", date="2025-01-10")
    assert a["accepted_by_management"] is True and a["response"]["state_label"] == "Accord" and a["response"]["action_verified"] is False
    d = pf(t, f"recommendations/{r2['id']}/response", 200, state="disagree", by="DG (fictif)", comments="Désaccord sur le périmètre.", date="2025-01-11")
    assert d["accepted_by_management"] is False
    after = g(t, f"findings/{f['id']}")
    assert after["qualification"] == before["qualification"] and after["severity"] == before["severity"]  # la réponse ne modifie jamais l'appréciation
    assert after["recommendations"][1]["response"]["state"] == "disagree"


# ----------------------------------------------------------------------------------------------------------------- revue
def test_review_cycle_submit_comment_fix_approve_reopen_with_independent_states(w: W) -> None:
    t = w.t
    f = ready(w)
    pf(t, f"findings/{f['id']}/review", 409, action="approve")
    assert pf(t, f"findings/{f['id']}/review", 200, action="submit")["review_state"] == "in_review"
    pf(t, f"findings/{f['id']}/review", 409, action="approve")
    pf(t, f"findings/{f['id']}/review", 422, action="to_fix", note="court", author=R)
    assert pf(t, f"findings/{f['id']}/review", 200, action="to_fix", note="Critère à préciser avec la référence de la procédure.", author=R)["review_state"] == "to_fix"
    pf(t, f"findings/{f['id']}/review", 200, action="comment", note="Commentaire du réviseur.", author=R)
    pt(t, f"findings/{f['id']}", reason="Critère précisé après remarque.", criterion={"text": "Rapprochement exigé (procédure d'achat §4.2).", "source": "Procédure d'achat v2 §4.2"})
    pf(t, f"findings/{f['id']}/review", 200, action="submit")
    ap = pf(t, f"findings/{f['id']}/review", 200, action="approve", author=R)
    assert ap["review_state"] == "reviewed" and ap["qualification"] == "potential"  # revu n'est pas confirmé
    pf(t, f"findings/{f['id']}/review", 422, action="reopen", note="court", author=R)
    ro = pf(t, f"findings/{f['id']}/review", 200, action="reopen", note="Nouvelle information sur la population examinée.", author=R)
    assert ro["review_state"] == "to_review" and any(h["action"] == "approve" and h.get("version_reviewed") for h in ro["history"])


# ----------------------------------------------------------------------------------------------------------------- communication et AuditFinding (D11)
def test_communication_needs_confirmed_and_reviewed_and_is_an_explicit_act(w: W) -> None:
    t = w.t
    f = ready(w)
    pf(t, f"findings/{f['id']}/communications", 409)
    pf(t, f"findings/{f['id']}/qualify", 200, qualification="confirmed", note=CONFIRM)
    pf(t, f"findings/{f['id']}/communications", 409)
    pf(t, f"findings/{f['id']}/review", 200, action="submit")
    pf(t, f"findings/{f['id']}/review", 200, action="approve", author=R)
    c = pf(t, f"findings/{f['id']}/communications")
    assert c["state"] == "prepared" and c["audit_finding_id"] is None and c["snapshot"]["ref"] == f["ref"]
    assert g(t, f"findings/{f['id']}")["communication_label"] == "Préparé pour communication"
    pf(t, f"communications/{c['id']}/communicate", 422, note="court")
    done = pf(t, f"communications/{c['id']}/communicate", 200, note="Remis à la direction financière le 2025-01-15 en réunion.")
    assert done["state"] == "communicated" and done["audit_finding_id"] and done["communicated_by"] == A
    pf(t, f"communications/{c['id']}/communicate", 409, note="Deuxième communication de la même version.")


def test_communicated_snapshot_is_frozen_and_later_changes_only_flag_the_finding(w: W) -> None:
    t = w.t
    f = confirm_and_review(w)
    c = pf(t, f"findings/{f['id']}/communications")
    done = pf(t, f"communications/{c['id']}/communicate", 200, note="Remis à la direction financière le 2025-01-15 en réunion.")
    first = done["snapshot"]
    d = g(t, f"findings/{f['id']}")
    assert d["communication_state"] == "communicated" and d["audit_finding_id"] == done["audit_finding_id"] and d["communicated_version"] == c["finding_version"] and not d["modified_after_communication"]
    pt(t, f"findings/{f['id']}", reason="Condition précisée après la communication.", condition={"text": "Condition mise à jour après communication.", "tested": 12, "count": 4})
    after = g(t, f"findings/{f['id']}")
    assert after["modified_after_communication"] and after["effective_review_state"] == "to_review"
    assert after["communications"][0]["snapshot"] == first and first["condition"]["text"] != "Condition mise à jour après communication."  # jamais réécrit
    pf(t, f"findings/{f['id']}/communications", 409)


def test_supposed_cause_never_appears_as_established_in_the_communicated_snapshot(w: W) -> None:
    t = w.t
    f = ready(w)
    pt(t, f"findings/{f['id']}", reason="Hypothèse de cause à approfondir.", cause={"state": "supposed", "text": "Manque de ressources (hypothèse)"})
    pf(t, f"findings/{f['id']}/qualify", 200, qualification="confirmed", note=CONFIRM)
    pf(t, f"findings/{f['id']}/review", 200, action="submit")
    pf(t, f"findings/{f['id']}/review", 200, action="approve", author=R)
    c = pf(t, f"findings/{f['id']}/communications")
    assert c["snapshot"]["cause"] == {"state": "supposed", "text": None} and "hypothèse" in c["snapshot"]["cause_label"].lower()


# ----------------------------------------------------------------------------------------------------------------- actualite
def test_source_modified_or_evidence_deleted_flags_the_finding_and_blocks_confirmation_and_approval(w: W) -> None:
    t = w.t
    f = ready(w)
    assert g(t, f"findings/{f['id']}")["freshness"]["state"] == "ok"
    ex = exceptions(w)[0]
    ok(t.c.patch(f"{t.b}/lotc/exceptions/{ex['id']}", json={"author": A, "decision": "confirmed", "decision_note": "Exception confirmée par l'auditeur après examen."}))
    d = g(t, f"findings/{f['id']}")
    assert d["freshness"]["state"] == "source_modified" and any("Source modifiée" in r for r in d["freshness"]["reasons"]) and d["links"][0]["freshness"] == "modified"
    pf(t, f"findings/{f['id']}/qualify", 409, qualification="confirmed", note="Tentative de confirmation malgré une source modifiée.")
    ev = d["evidence_ids"][0]
    assert t.c.delete(f"{t.k}/evidence/{ev}", params={"author": A}).status_code == 204
    d2 = g(t, f"findings/{f['id']}")
    assert d2["freshness"]["state"] == "evidence_lost" and d2["evidence_ids"] == [ev]  # référence historique conservée
    pf(t, f"findings/{f['id']}/review", 200, action="submit")
    pf(t, f"findings/{f['id']}/review", 409, action="approve", author=R)


# ----------------------------------------------------------------------------------------------------------------- matrice, cycles
def test_full_matrix_is_a_projection_with_findings_and_a_shared_control_is_counted_once(w: W) -> None:
    t = w.t
    f = ready(w)
    ok(t.c.patch(f"{t.b}/controls/{w.control['id']}", json={"author": A, "cycle_keys": ["purchases", "treasury"], "reason": "Contrôle partagé entre achats et trésorerie."}))
    m = g(t, "matrix", view="control")
    row = next(r for r in m["by_control"] if (r.get("control_id") or r.get("id")) == w.control["id"])
    assert row["findings"][0]["ref"] == f["ref"] and m["findings_total"] == 1
    syn = {s["cycle_key"]: s for s in g(t, "cycles")}
    assert syn["purchases"]["shared_controls"] and syn["treasury"]["shared_controls"] and "ne démontre pas" in syn["purchases"]["reading_note"]
    assert syn["purchases"]["tests"] == 1 and syn["purchases"]["confirmed_weaknesses"] == 0 and syn["purchases"]["potential_findings"] == 1
    assert not any("score" in k for k in syn["purchases"])  # aucun score automatique


def test_cycle_conclusion_is_a_motivated_appraisal_with_limited_and_impossible_allowed(w: W) -> None:
    t = w.t
    w.complete()
    assert t.c.put(f"{lf(t)}/cycle-conclusions/purchases", json={"author": A, "result": "concluded", "text": "court"}).status_code == 422
    lim = t.c.put(f"{lf(t)}/cycle-conclusions/purchases", json={"author": A, "result": "limited", "text": "Appréciation limitée : population non vérifiée et tests non conclus.", "open_points": "Compléter la population."})
    assert lim.status_code == 200 and lim.json()["label"] == "Appréciation limitée"
    assert t.c.put(f"{lf(t)}/cycle-conclusions/inconnu", json={"author": A, "result": "impossible", "text": "x" * 40}).status_code == 422
    s = next(x for x in g(t, "cycles") if x["cycle_key"] == "purchases")
    assert s["conclusion"]["result"] == "limited" and s["gaps"] + s["limitations"] >= 1 and s["confirmed_weaknesses"] == 0 and len(g(t, "cycle-conclusions")) == 1


# ----------------------------------------------------------------------------------------------------------------- rapports
def test_report_preview_writes_nothing_and_management_report_contains_only_confirmed_weaknesses(w: W) -> None:
    t = w.t
    f = confirm_and_review(w)
    pot = pf(t, "findings", title="Hypothèse non confirmée", cause={"state": "supposed", "text": "Ressources insuffisantes (hypothèse)"}, contradictions="Contradiction interne du QCI")
    n = len(g(t, "reports"))
    pv = pf(t, "reports/preview", 200, level="management", finding_ids=[f["id"], pot["id"]])
    assert pv["preview"] is True and "non enregistrée" in pv["state_label"] and len(g(t, "reports")) == n
    rep = pf(t, "reports", level="management", finding_ids=[f["id"], pot["id"]], cycle_keys=["purchases"])
    c = rep["content"]
    assert rep["state"] == "draft" and "NON REVU" in rep["mention"] and len(c["weaknesses"]) == 1 and c["potential_findings"] == [] and "Ressources insuffisantes" not in str(c)
    w0 = c["weaknesses"][0]
    assert w0["cause"] == "Cause inconnue à ce stade" and w0["amounts"] == ["Impact financier non quantifié"] and w0["review"] == "Revu"
    assert "certification professionnelle" in c["disclaimer"] and "ne démontre pas" in c["summary"]["note"]
    internal = pf(t, "reports", level="internal", finding_ids=[f["id"], pot["id"]])
    assert internal["content"]["potential_findings"][0]["ref"] == pot["ref"] and "Contradiction interne" in str(internal["content"])
    pf(t, "reports", 422, level="inconnu")
    pf(t, "reports", 422, level="management", sections=["inconnue"])


def test_report_states_are_real_versions_are_kept_and_frozen_content_is_never_rewritten(w: W) -> None:
    t = w.t
    f = confirm_and_review(w)
    rid = pf(t, "reports", level="management", finding_ids=[f["id"]], title="Rapport des faiblesses — qualification")["id"]
    pf(t, f"reports/{rid}/transition", 409, action="approve")
    pf(t, f"reports/{rid}/transition", 200, action="submit")
    pf(t, f"reports/{rid}/transition", 409, action="approve")
    ap = pf(t, f"reports/{rid}/transition", 200, action="approve", author=R)
    assert ap["state"] == "reviewed" and ap["mention"] == "" and ap["reviewed"] is True
    pf(t, f"reports/{rid}/transition", 409, action="communicate", note="Remis en réunion le 2025-01-20 (qualification).")
    pf(t, f"reports/{rid}/transition", 200, action="prepare")
    pf(t, f"reports/{rid}/transition", 422, action="communicate", note="court")
    assert pf(t, f"reports/{rid}/transition", 200, action="communicate", note="Remis en réunion le 2025-01-20 (qualification).")["state_label"] == "Version communiquée"
    frozen = g(t, f"reports/{rid}")["content"]
    pt(t, f"findings/{f['id']}", reason="Modification de la condition après le rapport.", condition={"text": "Condition modifiée après génération du rapport.", "tested": 12, "count": 5})
    assert g(t, f"reports/{rid}")["content"] == frozen  # jamais réécrit
    diff = g(t, f"reports/{rid}/diff")
    assert f["ref"] in diff["modified_findings"] and "Le rapport figé n'est jamais réécrit" in diff["note"]
    v2 = pf(t, f"reports/{rid}/revise", note="Nouvelle version après modification du constat.")
    assert v2["version"] == 2 and v2["state"] == "revised" and v2["content"]["weaknesses"][0]["condition"].startswith("Condition modifiée") and len(g(t, "reports")) == 2
    assert g(t, f"reports/{rid}")["state"] == "communicated"


def test_report_without_confirmed_weakness_says_nothing_about_effectiveness(w: W) -> None:
    t = w.t
    rep = pf(t, "reports", level="management")
    assert rep["content"]["weaknesses"] == [] and rep["content"]["summary"]["confirmed_weaknesses"] == 0
    assert t.c.get(f"{lf(t)}/export.pdf", params={"doc": "report", "ref_id": rep["id"]}).status_code == 200


def test_step4_contract_is_read_only_and_does_not_touch_risk_levels(w: W) -> None:
    t = w.t
    ready(w)
    before = ok(t.c.get(f"{t.p}/risks"))
    lst = before["risks"] if isinstance(before, dict) else before
    lvl = next(r for r in lst if r["id"] == t.risk["id"])["control_level"]
    c = g(t, "step4-contract")
    assert "aucun test substantif" in c["status"] and any(r["risk_id"] == t.risk["id"] and r["potential_findings"] for r in c["risks"])
    after = ok(t.c.get(f"{t.p}/risks"))
    lst2 = after["risks"] if isinstance(after, dict) else after
    assert next(r for r in lst2 if r["id"] == t.risk["id"])["control_level"] == lvl


@pytest.mark.parametrize("doc", ["matrix", "matrix_cycle", "findings", "finding_sheets", "limitations", "exceptions", "recommendations", "responses", "cycles", "global", "report", "internal"])
def test_twelve_exports_have_content_and_proper_mentions(w: W, doc: str) -> None:
    t = w.t
    f = confirm_and_review(w)
    rec = pf(t, f"findings/{f['id']}/recommendations", text="Formaliser la preuve du rapprochement.")
    pf(t, f"recommendations/{rec['id']}/response", 200, state="agree", by="DAF (fictif)", comments="Accord de principe.", date="2025-01-10")
    pf(t, "reports", level="management", finding_ids=[f["id"]])
    kw = {"doc": doc, **({"ref_id": "purchases"} if doc == "matrix_cycle" else {})}
    r = t.c.get(f"{lf(t)}/export.pdf", params=kw)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 1500, r.text[:200]
    import pypdf

    text = " ".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(r.content)).pages)
    assert "None" not in text and " ? " not in text and "≠" not in text and "≤" not in text  # pas les défauts de rendu des exports précédents
    if doc == "report":
        assert "certification professionnelle" in text
    wb = openpyxl.load_workbook(io.BytesIO(t.c.get(f"{lf(t)}/export.xlsx", params=kw).content))
    cells = [c.value for ws in wb for row in ws.iter_rows(min_row=2) for c in row if c.value not in (None, "")]
    assert len(cells) > 6 and not any(str(v) == "None" for v in cells)


def test_exports_reject_unknown_document_and_mission_isolation_whitelist(client: TestClient, org: str, imp: Any, w: W) -> None:
    t = w.t
    assert t.c.get(f"{lf(t)}/export.pdf", params={"doc": "inconnu"}).status_code == 422
    f = pf(t, "findings", title="Constat isolé")
    assert t.c.post(f"{lf(t)}/findings", json={"author": A, "title": "Titre valide", "ref": "F-999"}).status_code == 422  # liste blanche
    from tests.test_planning import mission as new_mission

    other = Ctx(client, org, new_mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100"))
    assert g(other, "findings") == [] and g(other, "reports") == [] and g(other, "consolidation/items") == []
    assert other.c.get(f"{lf(other)}/findings/{f['id']}").status_code == 404
    assert other.c.post(f"{lf(other)}/findings/{f['id']}/qualify", json={"author": A, "qualification": "dismissed", "note": N}).status_code == 404
    ev = evidence(t)
    assert other.c.post(f"{lf(other)}/findings", json={"author": A, "title": "Lien inter-missions", "evidence_ids": [ev["id"]]}).status_code == 422
