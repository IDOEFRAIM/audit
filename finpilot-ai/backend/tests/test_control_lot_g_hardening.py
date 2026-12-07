"""Etape III, LOT G (derniers correctifs) : versions de preuves FIXEES par les travaux, reexamen explicite (une sauvegarde n'acquitte jamais),
empreintes SHA-256 avec verification des anciennes empreintes SHA-1, adoption du registre consolide (AuditControl bloque), conditions de
cloture renforcees (matrice et rapport revus et a jour)."""

from typing import Any

import pytest

from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_control_lot_b import y  # noqa: F401  (fixture QCI)
from tests.test_control_lot_c import W, pat, pst
from tests.test_control_lot_f import R, confirm_and_review, evidence, pf, ready
from tests.test_control_lot_g import (  # noqa: F401
    V,
    g,
    include_cycle,
    lg,
    pg,
    review_deliverables,
    validated_cycle,
)
from tests.test_planning import A, base

LONG = "Réexamen motivé de la preuve modifiée : différences lues, travaux concernés identifiés."
IMPACT = "Impact apprécié sur la conclusion du travail : à confirmer."


@pytest.fixture
def w(x: Ctx) -> W:  # noqa: F811
    return W(x)


def alerts(t: Ctx) -> list[dict[str, Any]]:
    return g(t, "evidence-alerts")["problems"]  # type: ignore[no-any-return]


def edit_ev(t: Ctx, ev: str, **f: Any) -> None:
    ok(t.c.patch(f"{t.k}/evidence/{ev}", json={"author": A, **f}))


def reexam(t: Ctx, holder_kind: str, holder_id: str, ev: str, decision: str, code: int = 201, **b: Any) -> Any:
    r = t.c.post(f"{lg(t)}/evidence-reexamine", json={"author": A, "holder_kind": holder_kind, "holder_id": holder_id, "evidence_id": ev, "decision": decision, "justification": LONG, "impact": IMPACT, "needs_review": False, **b})
    assert r.status_code == code, r.text
    return r.json()


def reviewed_assessment(w: W) -> tuple[dict[str, Any], dict[str, Any]]:
    """Appréciation de mise en œuvre approuvée, fondée sur une preuve."""
    t = w.t
    ev = evidence(t, "Facture observée (fictive)")
    i = pst(t, "assessments", kind="implementation", control_id=w.control["id"])
    pat(t, f"assessments/{i['id']}", methods=["interview", "observation"], operations=["Facture F-2024-0912"], evidence_ids=[ev["id"]], verified_on="2024-11-15", observed="Le comptable déclare rapprocher les factures.", conclusion="Mise en œuvre constatée par observation.", result="established")
    pst(t, f"assessments/{i['id']}/review", 200, state="reviewed", note="Revu.", author=R)
    return i, ev


def assessment(t: Ctx, aid: str) -> dict[str, Any]:
    from tests.test_control_lot_c import get

    return next(a for a in get(t, "assessments") if a["id"] == aid)  # type: ignore[no-any-return]


# ----------------------------------------------------------------------------------------------------------------- 1 à 5 : alertes
def test_evidence_modified_after_approval_flags_the_work_without_touching_the_conclusion(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    assert not alerts(t) and assessment(t, i["id"])["effective_review_state"] == "reviewed"
    edit_ev(t, ev["id"], description="Contenu probant remplacé après l'approbation de l'appréciation.")
    a = assessment(t, i["id"])
    assert a["result"] == "established" and a["conclusion"].startswith("Mise en œuvre")  # conclusion historique inchangée
    assert a["effective_review_state"] == "to_review" and any(p["holder_kind"] == "assessment" and p["state"] == "modified" for p in alerts(t))


def test_ordinary_save_spelling_fix_and_reading_never_acknowledge_an_alert(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    edit_ev(t, ev["id"], description="Contenu probant modifié : la facture est désormais celle du 12/09.")
    assert len(alerts(t)) == 1
    # 2 sauvegarde ordinaire (même contenu) et 3 correction orthographique du travail : aucune acquittement
    pat(t, f"assessments/{i['id']}", conclusion="Mise en œuvre constatée par observation.")
    pat(t, f"assessments/{i['id']}", conclusion="Mise en oeuvre constatée par observation (orthographe corrigée).")
    pat(t, f"assessments/{i['id']}", evidence_ids=[ev["id"]])  # ré-enregistrer la liste de preuves ne fixe pas la nouvelle version
    assert len(alerts(t)) == 1 and assessment(t, i["id"])["stale"]["stale"]
    # 4 consultations répétées (alertes, historique, tableau de bord, différences) : aucune fixation
    for path in ("evidence-alerts", "evidence-history", "dashboard", "closure"):
        g(t, path)
    assert len(alerts(t)) == 1


def test_explicit_reexamination_records_versions_differences_impact_and_decision(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    edit_ev(t, ev["id"], description="Nouvelle description de la pièce après extraction complémentaire.")
    pre = g(t, "evidence-differences", holder_kind="assessment", holder_id=i["id"], evidence_id=ev["id"])
    assert pre["alert"] and any(d["field"] == "description" and d["before"] is None and d["after"].startswith("Nouvelle") for d in pre["differences"])
    assert t.c.post(f"{lg(t)}/evidence-reexamine", json={"author": A, "holder_kind": "assessment", "holder_id": i["id"], "evidence_id": ev["id"], "decision": "maintained", "justification": "court", "impact": IMPACT}).status_code == 422  # justification trop courte
    rv = reexam(t, "assessment", i["id"], ev["id"], "maintained", needs_review=True)
    assert rv["decision"] == "maintained" and rv["state_at_review"] == "modified" and rv["author"] == A and rv["needs_review"] and rv["differences"] and rv["impacted"]["assessments"]
    assert rv["from_version"]["fp"] != rv["to_version"]["fp"] and rv["from_version"]["algo"] == rv["to_version"]["algo"] == "sha256"
    assert not alerts(t)  # l'alerte n'est levée QUE par le réexamen explicite
    a = assessment(t, i["id"])
    assert a["result"] == "established" and a["effective_review_state"] == "to_review"  # nouvelle revue exigée ; conclusion historique inchangée
    assert len(g(t, "evidence-reviews", evidence_id=ev["id"])) == 1


def test_other_decisions_keep_the_alert_open_with_the_last_decision_visible(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    edit_ev(t, ev["id"], limits="Limites ajoutées : la pièce ne couvre pas décembre.")
    for dec in ("more_work", "to_modify", "unusable", "postponed"):
        reexam(t, "assessment", i["id"], ev["id"], dec)
        p = alerts(t)[0]
        assert p["state"] == "modified" and p["last_review"]["decision"] == dec
    pg(t, "closure/close", 409, author=V, note="Clôture tentée avec une alerte de preuve seulement reportée.")
    reexam(t, "assessment", "inconnu", ev["id"], "maintained", 404)
    reexam(t, "assessment", i["id"], ev["id"], "inconnue", 422)


def test_a_work_without_alert_cannot_be_reexamined(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    reexam(t, "assessment", i["id"], ev["id"], "maintained", 409)


# ----------------------------------------------------------------------------------------------------------------- 6 à 8 : suppression, inaccessibilité, administratif
def test_deleted_evidence_cannot_be_reconfirmed_as_available(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    assert t.c.delete(f"{t.k}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    assert alerts(t)[0]["state"] == "removed"
    reexam(t, "assessment", i["id"], ev["id"], "maintained", 409)
    reexam(t, "assessment", i["id"], ev["id"], "more_work")
    a = assessment(t, i["id"])
    assert a["evidence_ids"] == [ev["id"]] and a["result"] == "established" and alerts(t)[0]["state"] == "removed"  # référence et conclusion historiques conservées


def test_inaccessible_document_is_signalled_not_reconfirmed_and_clears_when_restored(w: W) -> None:
    from app.persistence.db import get_session
    from app.persistence.models import Document

    t = w.t
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    d = Document(organization_id=t.o, original_name="fiche.pdf", stored_path="/fictif/fiche.pdf", sha256="c" * 64, size_bytes=10, mime="application/pdf", uploaded_by="test")
    db.add(d)
    db.commit()
    ev = post(t.c, f"{t.k}/evidence", source_type="operational_document", title="Fiche archivable (fictive)", document_id=d.id)
    f = pf(t, "findings", title="Constat appuyé sur un document", categories=["functioning"], cycle_keys=["purchases"], evidence_ids=[ev["id"]])
    assert not alerts(t)
    d.status = "archived"
    db.commit()
    p = alerts(t)[0]
    assert p["state"] == "inaccessible" and p["holder_kind"] == "finding"
    reexam(t, "finding", f["id"], ev["id"], "maintained", 409)
    d.status = "active"
    db.commit()
    assert not alerts(t)  # retour à la version utilisée : aucune alerte résiduelle


def test_administrative_change_has_no_probative_effect_and_does_not_invalidate_a_validated_cycle(w: W) -> None:
    t = w.t
    f = ready(w)
    out = validated_cycle(w)
    assert out["state"] == "validated"
    edit_ev(t, f["evidence_ids"][0], collector="Autre collecteur administratif (fictif)")
    assert not alerts(t) and g(t, "cycles/purchases")["validation"]["state"] == "validated"


# ----------------------------------------------------------------------------------------------------------------- 9 à 11 : partage, ciblage, historique
def test_shared_evidence_flags_every_cycle_that_cites_it_and_only_those(w: W) -> None:
    t = w.t
    shared = evidence(t, "Pièce partagée entre achats et ventes (fictive)")
    own = evidence(t, "Pièce propre à la trésorerie (fictive)")
    for cyc, ev in (("purchases", shared), ("sales", shared), ("treasury", own)):
        pf(t, "findings", title=f"Constat {cyc}", categories=["functioning"], cycle_keys=[cyc], evidence_ids=[ev["id"]])
    before = {c: g(t, f"cycles/{c}")["dossier"]["fingerprint"] for c in ("purchases", "sales", "treasury")}
    edit_ev(t, shared["id"], description="Contenu de la pièce partagée modifié après revue des cycles.")
    after = {c: g(t, f"cycles/{c}")["dossier"]["fingerprint"] for c in ("purchases", "sales", "treasury")}
    assert after["purchases"] != before["purchases"] and after["sales"] != before["sales"] and after["treasury"] == before["treasury"]
    assert {p["holder_kind"] for p in alerts(t)} == {"finding"} and len(alerts(t)) == 2


def test_versions_and_reviews_are_kept_historically(w: W) -> None:
    t = w.t
    i, ev = reviewed_assessment(w)
    for n in range(3):
        edit_ev(t, ev["id"], description=f"Version {n + 2} du contenu probant.")
    h = g(t, "evidence-history")
    mine = next(x for x in h if x["evidence_id"] == ev["id"])["versions"]
    assert [v["kind"] for v in mine] == ["initial", "content", "content", "content"] and all(v["fields_kept"] for v in mine[1:])
    reexam(t, "assessment", i["id"], ev["id"], "maintained")
    edit_ev(t, ev["id"], description="Quatrième modification après le réexamen.")
    assert alerts(t) and len(g(t, "evidence-reviews")) == 1  # l'ancien réexamen est conservé ; la nouvelle modification rouvre une alerte
    assert len(next(x for x in g(t, "evidence-history") if x["evidence_id"] == ev["id"])["versions"]) == 5


def test_versions_are_pinned_per_work_at_citation_for_each_kind_of_holder(w: W) -> None:
    from app.persistence.db import get_session
    from app.persistence.lotg_models import IcEvidencePin

    t = w.t
    w.complete()  # résultats (et exceptions) citant une preuve
    f = ready(w)
    i, _ev = reviewed_assessment(w)
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    kinds = {p.holder_kind for p in db.query(IcEvidencePin).all()}
    assert {"ic_result", "ic_finding", "ic_assessment"} <= kinds
    pin = db.query(IcEvidencePin).filter_by(holder_id=f["id"]).first()
    assert pin is not None and pin.basis == "cited" and len(pin.fp) == 64 and pin.fields["title"]


# ----------------------------------------------------------------------------------------------------------------- 12 et 13 : rapport et clôture
def test_report_becomes_obsolete_after_a_significant_change_and_blocks_the_closure(w: W) -> None:
    t = w.t
    f = confirm_and_review(w)
    rep = pf(t, "reports", level="management", finding_ids=[f["id"]], cycle_keys=["purchases"])
    assert g(t, "deliverables")["report"]["state"] == "not_reviewed"
    pf(t, f"reports/{rep['id']}/transition", 200, action="submit")
    pf(t, f"reports/{rep['id']}/transition", 200, action="approve", author=V)
    assert g(t, "deliverables")["report"]["ok"] is True
    ok(t.c.patch(f"{t.b}/lotf/findings/{f['id']}", json={"author": A, "reason": "Limites complétées après la revue du rapport.", "limits": "Limites complétées : la pièce ne couvre pas décembre."}))
    r = g(t, "deliverables")["report"]
    assert r["state"] == "stale" and f["ref"] in str(r["diff"]["modified_findings"]) and not r["ok"]


def test_closure_is_refused_with_an_unreviewed_report_or_matrix_even_when_cycles_are_validated(w: W) -> None:
    t = w.t
    validated_cycle(w)
    t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Appréciation limitée : population non vérifiée."})
    pf(t, "reports", level="internal", finding_ids=[], cycle_keys=["purchases"])  # généré mais non revu
    rd = g(t, "closure")["readiness"]
    bad = {c["key"] for c in rd["conditions"] if not c["ok"]}
    assert {"report", "matrix"} <= bad and not rd["ready"]
    pg(t, "closure/close", 409, author=V, note="Clôture tentée avec un rapport non revu et une matrice non revue.")
    pg(t, "matrix/review", 201, author=V, note="Matrice revue dans son état courant, sans présumer de l'efficacité.")
    ed = g(t, "deliverables")
    assert ed["matrix"]["state"] == "current"
    t.c.put(f"{t.b}/lotf/cycle-conclusions/purchases", json={"author": A, "result": "limited", "text": "Appréciation limitée révisée : travaux complémentaires attendus sur la population.", "open_points": "Compléter."})
    assert g(t, "deliverables")["matrix"]["state"] == "to_review"  # modification significative après revue : détectée


def test_integrity_blocker_introduced_after_validation_cannot_be_bypassed_by_a_reserve(w: W) -> None:
    from app.persistence.db import get_session
    from app.persistence.lotf_models import IcFinding

    t = w.t
    f = ready(w)
    validated_cycle(w)
    t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Appréciation limitée : population non vérifiée."})
    review_deliverables(t)
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    row = db.get(IcFinding, f["id"])
    row.risk_ids = [*row.risk_ids, "00000000-fantome"]
    db.commit()
    rd = g(t, "closure")["readiness"]
    assert next(c for c in rd["conditions"] if c["key"] == "integrity")["ok"] is False
    pg(t, "closure/close", 409, author=V, note="Clôture tentée malgré un blocage d'intégrité, avec réserve administrative.")


# ----------------------------------------------------------------------------------------------------------------- 14 et 15 : AuditControl
def test_adopted_mission_refuses_auditcontrol_writes_but_stays_readable_and_keeps_history(x: Ctx) -> None:
    t = x
    lb = f"/api/organizations/{t.o}/audits/{t.aid}/controls"
    c1 = ok(t.c.post(lb, json={"cycle": "purchases", "risk": "Paiement sans réception", "risk_level": "high", "control": "Triple rapprochement (ancienne saisie)", "design": "not_assessed", "operating": "not_tested", "created_by": A}), 201)
    t.sync()  # l'ancienne saisie devient un candidat
    pg(t, "legacy/adopt", 409, reason="Adoption demandée avant le traitement des anciennes saisies.")  # candidat non traité
    legacy = [c for c in t.cands() if c.get("kind") == "legacy_control"]
    assert len(legacy) >= 2  # l'ancienne saisie ajoutée ici et celle du jeu de départ
    for cand in legacy:
        ok(t.c.post(f"{t.b}/candidates/{cand['id']}/reject", json={"author": A, "note": "Doublon du contrôle du registre consolidé."}))
    pg(t, "legacy/adopt", 422, reason="court")
    st = pg(t, "legacy/adopt", 201, reason="Le registre consolidé devient la référence de cette mission.")
    assert st["mode"] == "adopted" and st["legacy_writes_blocked"] and st["adoption"]["legacy_hash_ok"] and any(x["control"].startswith("Triple") for x in st["adoption"]["legacy_snapshot"])
    pg(t, "legacy/adopt", 409, reason="Seconde adoption de la même mission, refusée.")
    assert t.c.post(lb, json={"cycle": "purchases", "risk": "x" * 5, "risk_level": "low", "control": "Nouvelle saisie concurrente", "design": "not_assessed", "operating": "not_tested", "created_by": A}).status_code == 409
    assert t.c.patch(f"{lb}/{c1['id']}", json={"comment": "Modification concurrente"}).status_code == 409
    got = ok(t.c.get(lb))
    mine = next(c for c in got["controls"] if c["id"] == c1["id"])
    assert mine["comment"] in (None, "") and len(got["controls"]) == len(st["adoption"]["legacy_snapshot"])  # consultation intacte, aucune modification passée


def test_historical_mission_keeps_its_auditcontrol_behaviour(x: Ctx) -> None:
    t = x
    lb = f"/api/organizations/{t.o}/audits/{t.aid}/controls"
    c1 = ok(t.c.post(lb, json={"cycle": "purchases", "risk": "Risque historique", "risk_level": "medium", "control": "Contrôle ancien", "design": "not_assessed", "operating": "not_tested", "created_by": A}), 201)
    assert t.c.patch(f"{lb}/{c1['id']}", json={"comment": "Commentaire mis à jour"}).status_code == 200
    st = g(t, "legacy-status")
    assert st["mode"] in {"legacy", "transition"} and st["legacy_writes_blocked"] is False and st["adoption"] is None


# ----------------------------------------------------------------------------------------------------------------- 16 et 17 : empreintes
def test_new_fingerprints_are_sha256_and_deterministic() -> None:
    from app.control import hashing

    a, b = {"z": 1, "a": [1, 2, {"k": "é"}]}, {"a": [1, 2, {"k": "é"}], "z": 1}
    assert hashing.sha256(a) == hashing.sha256(b) and len(hashing.sha256(a)) == 64 and hashing.canonical(a) == '{"a":[1,2,{"k":"é"}],"z":1}'
    assert hashing.algo_of(hashing.sha256(a)) == "sha256" and hashing.algo_of(hashing.sha1_legacy(a)) == "sha1" and hashing.matches(hashing.sha256(a), b)


def test_old_sha1_fingerprints_stay_verifiable_and_never_become_false_changes(w: W) -> None:
    from app.control import evid, hashing
    from app.persistence.db import get_session
    from app.persistence.knowledge_models import KnEvidence
    from app.persistence.lotg_models import IcClosure, IcEvidenceVersion

    t = w.t
    f = ready(w)
    ev_id = f["evidence_ids"][0]
    assert g(t, "evidence-history")  # journal créé (SHA-256)
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    ev = db.get(KnEvidence, ev_id)
    # 16a : une ancienne ligne de journal (SHA-1 40 caractères) est comparée avec l'algorithme d'origine : aucune fausse modification
    v = db.query(IcEvidenceVersion).filter_by(evidence_id=ev_id).first()
    v.business_fp, v.admin_fp = hashing.sha1_legacy(evid._legacy_business(ev)), hashing.sha1_legacy([ev.collector, ev.links, ev.theme_keys])  # noqa: SLF001
    db.commit()
    assert [x["kind"] for x in next(h for h in g(t, "evidence-history") if h["evidence_id"] == ev_id)["versions"]] == ["initial"]
    assert next(h for h in g(t, "evidence-history") if h["evidence_id"] == ev_id)["versions"][0]["algo"] == "sha1"
    edit_ev(t, ev_id, description="Contenu modifié après une ancienne empreinte SHA-1.")
    assert [x["kind"] for x in next(h for h in g(t, "evidence-history") if h["evidence_id"] == ev_id)["versions"]] == ["initial", "content"]
    # 16b : un ancien instantané de clôture SHA-1 est vérifié tel quel et jamais réécrit ; une altération est détectée
    snap = {"scope": {"included": ["purchases"]}, "controls": [{"id": "c1", "version": 2}]}
    row = IcClosure(engagement_id=t.aid, seq=1, kind="closed", snapshot=snap, snapshot_hash=hashing.sha1_legacy(snap), reason="Ancienne clôture (SHA-1)", author="test", created_by="test")
    db.add(row)
    db.commit()
    h0 = g(t, "closure")["history"][0]
    assert h0["hash_algo"] == "sha1" and h0["immutable_check"] == "ok" and h0["snapshot_hash"] == hashing.sha1_legacy(snap)
    row.snapshot = {**snap, "controls": []}
    db.commit()
    assert g(t, "closure")["history"][0]["immutable_check"] == "ALTÉRÉ"


def test_old_validated_cycle_fingerprint_sha1_is_still_recognised(w: W) -> None:
    from app.control import hashing
    from app.persistence.db import get_session
    from app.persistence.lotg_models import IcCycleValidation

    t = w.t
    ready(w)
    out = validated_cycle(w)
    assert out["state"] == "validated"
    payload = g(t, "cycles/purchases")["dossier"]["fingerprint_inputs"]
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    row = db.query(IcCycleValidation).first()
    row.validated_fp = hashing.sha1_legacy(payload)
    db.commit()
    assert g(t, "cycles/purchases")["validation"]["state"] == "validated"


# ----------------------------------------------------------------------------------------------------------------- 18 : programme de travail
def test_closing_step_three_does_not_lift_the_work_programme_blockers(w: W) -> None:
    t = w.t
    pb = base(t.o, t.aid)
    validated_cycle(w)
    t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Appréciation limitée : population non vérifiée."})
    review_deliverables(t)
    before = ok(t.c.get(f"{pb}/validation"))["issues"]
    pg(t, "closure/close", 201, author=V, note="Clôture technique de l'étape III sans effet sur le programme de travail.")
    after = ok(t.c.get(f"{pb}/validation"))["issues"]
    assert [(i["code"], i["severity"]) for i in before] == [(i["code"], i["severity"]) for i in after]
    eng = ok(t.c.get(f"/api/organizations/{t.o}/audits/{t.aid}"))
    assert eng.get("status") != "closed"  # la mission n'est pas fermée par la clôture technique
    assert "≠ clôture définitive de la mission" in g(t, "closure")["readiness"]["note"]


def test_qci_answer_pins_the_evidence_version_and_is_alerted_on_change(y: Ctx) -> None:
    from app.persistence.db import get_session
    from app.persistence.lotg_models import IcEvidencePin
    from tests.test_control_lot_b import answer

    t = y
    ev = post(t.c, f"{t.k}/evidence", source_type="operational_document", title="État de rapprochement de juin", theme_keys=["B7"])
    answer(t, "B7", value="yes", basis="documented", evidence_ids=[ev["id"]])
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    assert db.query(IcEvidencePin).filter_by(holder_kind="ic_qci_answer", evidence_id=ev["id"]).count() == 1
    assert not alerts(t)
    edit_ev(t, ev["id"], description="Contenu de l'état de rapprochement modifié après la réponse au questionnaire.")
    p = alerts(t)
    assert len(p) == 1 and p[0]["holder_kind"] == "qci_answer"


def test_frozen_documents_keep_the_evidence_version_they_rested_on(w: W) -> None:
    t = w.t
    f = confirm_and_review(w)
    ev = f["evidence_ids"][0]
    rep = pf(t, "reports", level="management", finding_ids=[f["id"]], cycle_keys=["purchases"])
    weak = pf_get(t, f"reports/{rep['id']}")["content"]["weaknesses"][0]
    assert weak["evidence_refs"][0]["id"] == ev and len(weak["evidence_refs"][0]["fp"]) == 64
    comm = pf(t, f"findings/{f['id']}/communications", 201)
    snap = comm["snapshot"]
    assert snap["evidence_refs"][0]["id"] == ev and snap["evidence_refs"][0]["fp"] == weak["evidence_refs"][0]["fp"]
    edit_ev(t, ev, description="Modification de la pièce après le rapport et l'instantané de communication.")
    assert pf_get(t, f"reports/{rep['id']}")["content"]["weaknesses"][0]["evidence_refs"][0]["fp"] == weak["evidence_refs"][0]["fp"]  # contenu figé jamais réécrit
    assert pf_get(t, f"reports/{rep['id']}/diff")["evidence_changed"] == [f["ref"]]


def pf_get(t: Ctx, path: str) -> Any:
    r = t.c.get(f"{t.b}/lotf/{path}")
    assert r.status_code == 200, r.text
    return r.json()


def test_migration_0027_is_additive_and_reversible_on_a_real_database(tmp_path: Any) -> None:
    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    url = f"sqlite:///{tmp_path / 'lotg2.db'}"
    _migrate(url, "0026")
    eng = create_engine(url)
    assert "ic_evidence_pin" not in inspect(eng).get_table_names() and "ic_closure" in inspect(eng).get_table_names()
    assert "fields" not in {c["name"] for c in inspect(eng).get_columns("ic_evidence_version")}
    _migrate(url, "head")
    names = set(inspect(eng).get_table_names())
    assert {"ic_evidence_pin", "ic_evidence_review", "ic_matrix_review", "ic_registry_adoption"} <= names
    assert "fields" in {c["name"] for c in inspect(eng).get_columns("ic_evidence_version")}
    _migrate(url, "0026", down=True)
    after = set(inspect(eng).get_table_names())
    assert "ic_evidence_pin" not in after and {"ic_closure", "ic_evidence_version", "ic_finding"} <= after
    assert "fields" not in {c["name"] for c in inspect(eng).get_columns("ic_evidence_version")}
    _migrate(url, "head")
    eng.dispose()
