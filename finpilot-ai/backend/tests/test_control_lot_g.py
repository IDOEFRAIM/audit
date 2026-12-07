"""Etape III, LOT G : detection fiable des changements de preuves, validation par cycle, indicateurs descriptifs, reserves, appreciation globale,
cloture technique immuable, reouverture ciblee, contrat final vers l'etape IV, reprise historique.
Garde-fous : validation != efficacite, aucune validation / cloture automatique, blocages d'integrite non contournables, aucun score."""

from typing import Any

import pytest

from tests.test_control_lot_a import Ctx, cb, kb, ok, org, post, x  # noqa: F401  (fixtures importees)
from tests.test_control_lot_c import W
from tests.test_control_lot_f import evidence, pf, ready
from tests.test_planning import A, base

V = "Validateur indépendant"
NOTE = "Dossier revu dans son état documenté, sans présumer de l'efficacité des contrôles."
CONC = "Appréciation limitée : population non vérifiée et tests partiellement conclus sur la période."


def lg(t: Ctx) -> str:
    return f"{t.b}/lotg"


def g(t: Ctx, path: str, code: int = 200, **q: Any) -> Any:
    r = t.c.get(f"{lg(t)}/{path}", params=q)
    assert r.status_code == code, r.text
    return r.json()


def pg(t: Ctx, path: str, code: int = 200, **b: Any) -> Any:
    author = b.pop("author", A)
    r = t.c.post(f"{lg(t)}/{path}", json={"author": author, **b})
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture
def w(x: Ctx) -> W:  # noqa: F811
    return W(x)


def include_cycle(t: Ctx, key: str = "purchases", status: str = "included") -> None:
    pb = base(t.o, t.aid)
    t.c.post(f"{pb}/cycles/seed", json={"author": A})
    body: dict[str, Any] = {"author": A, "status": status}
    if status != "included":
        body["justification"] = "Cycle hors périmètre de la mission, justification documentée par l'auditeur."
    r = t.c.patch(f"{pb}/cycles/{key}", json=body)
    assert r.status_code == 200, r.text
    for other in g(t, "scope"):  # périmètre cohérent : aucun autre cycle laissé « à revoir »
        if other["cycle_key"] != key and other["plan_status"] == "to_review":
            t.c.patch(f"{pb}/cycles/{other['cycle_key']}", json={"author": A, "status": "not_applicable", "justification": "Cycle sans objet pour cette mission de démonstration (test)."})


def conclude(t: Ctx, result: str = "limited") -> None:
    r = t.c.put(f"{t.b}/lotf/cycle-conclusions/purchases", json={"author": A, "result": result, "text": CONC, "open_points": "Compléter la population."})
    assert r.status_code == 200, r.text


def validated_cycle(w: W) -> dict[str, Any]:
    t = w.t
    ready(w)
    include_cycle(t)
    conclude(t)
    pg(t, "cycles/purchases/submit")
    d = g(t, "cycles/purchases")
    keep = [{"label": p["label"], "note": "Travail conservé comme réserve : sera repris lors de l'étape IV."} for p in d["reserves"]["pending_work"]]
    keep += [{"label": s, "note": "Source modifiée connue, conservée comme réserve du cycle."} for s in d["reserves"]["pending_stale_sources"]]
    return pg(t, "cycles/purchases/validate", author=V, note=NOTE, reserves=keep)  # type: ignore[no-any-return]


def review_deliverables(t: Ctx) -> None:
    """Matrice revue (documentée) et rapport généré puis revu par une autre personne : conditions de clôture."""
    pg(t, "matrix/review", 201, author=V, note="Matrice revue dans son état courant, sans présumer de l'efficacité.")
    rep = pf(t, "reports", level="internal", finding_ids=[], cycle_keys=["purchases"])
    pf(t, f"reports/{rep['id']}/transition", 200, action="submit")
    pf(t, f"reports/{rep['id']}/transition", 200, action="approve", author=V)


# ----------------------------------------------------------------------------------------------------------------- migration
def test_migration_0026_is_additive_and_reversible_on_a_real_database(tmp_path: Any) -> None:
    from sqlalchemy import create_engine, inspect

    from tests.test_planning_migration import _migrate

    url = f"sqlite:///{tmp_path / 'lotg.db'}"
    _migrate(url, "0025")
    eng = create_engine(url)
    assert "ic_closure" not in inspect(eng).get_table_names() and "ic_finding" in inspect(eng).get_table_names()
    _migrate(url, "head")
    assert {"ic_evidence_version", "ic_cycle_validation", "ic_global_appraisal", "ic_closure"} <= set(inspect(eng).get_table_names())
    _migrate(url, "0025", down=True)
    after = set(inspect(eng).get_table_names())
    assert "ic_closure" not in after and "ic_finding" in after and "ic_report" in after
    _migrate(url, "head")
    eng.dispose()


def test_no_second_registry_in_lot_g_tables() -> None:
    from app.persistence import lotg_models as lm

    names = {getattr(lm, n).__tablename__ for n in dir(lm) if n.startswith("Ic")}
    assert not any(k in n for n in names for k in ("risk", "control", "procedure", "followup", "population", "sample", "finding", "document"))


# ----------------------------------------------------------------------------------------------------------------- preuves : versions
def test_evidence_version_kinds_distinguish_content_metadata_document_and_removal(x: Ctx) -> None:
    t = x
    ev = evidence(t, "Fiche de rapprochement")
    h0 = g(t, "evidence-history")
    assert h0[0]["versions"][0]["kind"] == "initial"
    ok(t.c.patch(f"{t.k}/evidence/{ev['id']}", json={"author": A, "collector": "Autre collecteur (fictif)"}))
    assert g(t, "evidence-history")[0]["versions"][-1]["kind"] == "metadata"
    ok(t.c.patch(f"{t.k}/evidence/{ev['id']}", json={"author": A, "description": "Contenu métier corrigé après extraction."}))
    assert g(t, "evidence-history")[0]["versions"][-1]["kind"] == "content"
    n = len(g(t, "evidence-history")[0]["versions"])
    assert len(g(t, "evidence-history")[0]["versions"]) == n  # idempotent : aucune version fantôme
    assert t.c.delete(f"{t.k}/evidence/{ev['id']}", params={"author": A}).status_code == 204
    assert [v["kind"] for v in g(t, "evidence-history")[0]["versions"]] == ["initial", "metadata", "content", "removed"]


def test_metadata_only_change_does_not_alert_but_content_change_does(w: W) -> None:
    t = w.t
    f = ready(w)
    ev = f["evidence_ids"][0]
    from app.control import evid  # noqa: F401

    assert g(t, "dashboard")["unfinished_work"]["stale_sources"] == 0
    ok(t.c.patch(f"{t.k}/evidence/{ev}", json={"author": A, "collector": "Collecteur différent"}))
    assert g(t, "dashboard")["unfinished_work"]["stale_sources"] == 0
    ok(t.c.patch(f"{t.k}/evidence/{ev}", json={"author": A, "description": "Contenu probant modifié après la revue."}))
    assert g(t, "dashboard")["unfinished_work"]["stale_sources"] >= 1


# ----------------------------------------------------------------------------------------------------------------- validation de cycle
def test_validation_requires_a_conclusion_a_second_person_and_a_motivated_note(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t)
    pg(t, "cycles/purchases/submit", 409)  # aucune appréciation motivée : dossier non terminé
    conclude(t)
    pg(t, "cycles/purchases/validate", 409, author=V, note=NOTE)  # pas encore soumis
    pg(t, "cycles/purchases/submit")
    pg(t, "cycles/purchases/validate", 409, note=NOTE)  # auto-validation (préparateur = validateur)
    pg(t, "cycles/purchases/validate", 422, author=V, note="court")
    pg(t, "cycles/purchases/to-fix", 200, author=V, note="Compléter les limites de la population.")
    assert g(t, "cycles/purchases")["validation"]["state"] == "to_fix"


def test_pending_work_must_be_treated_or_kept_as_an_explicit_reserve(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t)
    conclude(t)
    pg(t, "cycles/purchases/submit")
    d = g(t, "cycles/purchases")
    assert d["reserves"]["pending_work"] or d["reserves"]["pending_stale_sources"]
    pg(t, "cycles/purchases/validate", 409, author=V, note=NOTE)
    keep = [{"label": p["label"], "note": "Travail conservé comme réserve : sera repris lors de l'étape IV."} for p in d["reserves"]["pending_work"]]
    keep += [{"label": s, "note": "Source modifiée connue, conservée comme réserve du cycle."} for s in d["reserves"]["pending_stale_sources"]]
    out = pg(t, "cycles/purchases/validate", author=V, note=NOTE, reserves=keep)
    assert out["state"] == "validated" and "efficac" in out["note"]
    assert all(len(r["note"]) >= 15 for r in out["reserves"])


def test_validated_cycle_is_flagged_when_a_source_changes_and_can_be_reopened(w: W) -> None:
    t = w.t
    f = ready(w)
    out = validated_cycle(w)
    assert out["state"] == "validated" and out["modified_since_validation"] is False
    ev = f["evidence_ids"][0]
    ok(t.c.patch(f"{t.k}/evidence/{ev}", json={"author": A, "description": "Contenu probant remplacé après validation du cycle."}))
    again = g(t, "cycles/purchases")["validation"]
    assert again["state"] == "to_review" and again["modified_since_validation"] is True
    assert g(t, "cycles/purchases")["validation"]["history"][-1]["action"] == "validate"  # historique non réécrit
    re = pg(t, "cycles/purchases/reopen", reason="Preuve modifiée après validation : revue à reprendre.")
    assert re["state"] in {"reopened", "to_review"}


def test_excluded_or_unknown_cycle_cannot_be_validated_and_stays_identified(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t, "purchases", "excluded")
    sc = g(t, "scope")
    p = next(c for c in sc if c["cycle_key"] == "purchases")
    assert p["excluded"] and p["justification"] and "jamais compté" in p["note"]
    pg(t, "cycles/purchases/submit", 409)
    pg(t, "cycles/inconnu/submit", 422)
    d = g(t, "dashboard")
    assert any(c["cycle_key"] == "purchases" for c in d["cycles"]["excluded"]) and "purchases" not in d["cycles"]["included"]


def test_indicators_are_descriptive_distinct_and_never_a_score(w: W) -> None:
    t = w.t
    ready(w)
    i = g(t, "indicators")
    assert {"documentary_completeness", "work_progress", "review_state"} <= set(i)
    assert "score" not in str(i).lower().replace("aucun score", "")
    assert i["work_progress"]["confirmed_weaknesses"] == 0 and "efficacit" in i["note"]
    d = g(t, "dashboard")
    assert "score" not in str(list(d)).lower() and "aucun score global" in d["reading_note"]


def test_integrity_blockers_are_not_bypassable_by_a_justification(w: W) -> None:
    t = w.t
    f = ready(w)
    include_cycle(t)
    conclude(t)
    pg(t, "cycles/purchases/submit")
    from app.persistence.db import get_session
    from app.persistence.lotf_models import IcFinding

    gen = t.c.app.dependency_overrides[get_session]()  # type: ignore[attr-defined]
    db = next(gen)
    row = db.get(IcFinding, f["id"])
    row.risk_ids = [*row.risk_ids, "00000000-fantome"]
    db.commit()
    res = g(t, "reserves")
    assert any(b["code"] == "invalid_reference" for b in res["integrity_blockers"])
    pg(t, "cycles/purchases/validate", 409, author=V, note=NOTE, reserves=[{"label": "x", "note": "Justification présentée pour contourner le blocage."}])
    assert pg(t, "cycles/purchases/validate", 409, author=V, note=NOTE) is not None


# ----------------------------------------------------------------------------------------------------------------- appréciation globale et clôture
def test_global_appraisal_is_documented_by_the_auditor_with_a_whitelist(w: W) -> None:
    t = w.t
    assert t.c.put(f"{lg(t)}/appraisal", json={"author": A, "opinion": "x"}).status_code == 422
    r = t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Population non vérifiée sur les achats."})
    assert r.status_code == 200 and r.json()["version"] == 1 and "aucune opinion" in r.json()["note"].lower()
    r2 = t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Population non vérifiée sur les achats ; périmètre IT limité."})
    assert r2.json()["version"] == 2 and r2.json()["history"][-1]["previous"]["limitations"].startswith("Population")


def test_closure_is_refused_until_every_condition_holds_and_never_automatic(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t)
    st = g(t, "closure")
    assert st["readiness"]["ready"] is False and g(t, "closure")["history"] == []
    pg(t, "closure/close", 409, author=V, note="Tentative de clôture prématurée du dossier.")


def test_closure_snapshot_is_immutable_hashed_and_reopening_is_targeted(w: W) -> None:
    t = w.t
    validated_cycle(w)
    t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Appréciation limitée : population non vérifiée.", "scope_of_work": "Cycle achats."})
    review_deliverables(t)
    rd = g(t, "closure")["readiness"]
    failed = [c["label"] for c in rd["conditions"] if not c["ok"]]
    assert rd["ready"], failed
    c1 = pg(t, "closure/close", 201, author=V, note="Clôture technique de l'étape III après revue des cycles inclus.")
    assert c1["kind"] == "closed" and len(c1["snapshot_hash"]) == 64 and c1["hash_algo"] == "sha256" and c1["immutable_check"] == "ok"
    assert c1["snapshot"]["evidence_refs"] and all(len(r["fp"]) == 64 for r in c1["snapshot"]["evidence_refs"]) and "matrix_fp" in c1["snapshot"] and c1["snapshot"]["limitations"] is not None  # versions de preuves, matrice et limitations figées
    pg(t, "closure/close", 409, author=V, note="Seconde clôture sans réouverture, doit être refusée.")
    pg(t, "closure/reopen", 422, reason="Preuve complémentaire reçue, cycle à rouvrir.", cycles=[])
    pg(t, "closure/reopen", 422, reason="Preuve complémentaire reçue, cycle à rouvrir.", cycles=["inconnu"])
    c2 = pg(t, "closure/reopen", 201, reason="Preuve complémentaire reçue, cycle des achats à rouvrir.", cycles=["purchases"])
    hist = g(t, "closure")["history"]
    assert c2["kind"] == "reopened" and [h["kind"] for h in hist] == ["closed", "reopened"] and hist[0]["snapshot_hash"] == c1["snapshot_hash"] and hist[0]["immutable_check"] == "ok"
    assert g(t, "cycles/purchases")["validation"]["state"] == "reopened"
    assert g(t, "dashboard")["step3"]["state"] == "reopened"
    # nouvelle clôture après réouverture : nouvel instantané, ancien conservé
    pg(t, "cycles/purchases/submit")
    d = g(t, "cycles/purchases")
    keep = [{"label": p["label"], "note": "Travail conservé comme réserve : sera repris lors de l'étape IV."} for p in d["reserves"]["pending_work"]]
    keep += [{"label": x, "note": "Source modifiée connue, conservée comme réserve du cycle."} for x in d["reserves"]["pending_stale_sources"]]
    pg(t, "cycles/purchases/validate", author=V, note="Dossier revu à nouveau après la réouverture ciblée.", reserves=keep)
    c3 = pg(t, "closure/close", 201, author=V, note="Seconde clôture technique après la réouverture ciblée.")
    assert c3["seq"] == 3 and c3["snapshot_hash"] != c1["snapshot_hash"] and g(t, "closure")["history"][0]["snapshot_hash"] == c1["snapshot_hash"]


# ----------------------------------------------------------------------------------------------------------------- contrat et reprise historique
def test_step4_contract_is_read_only_marks_obsolete_and_changes_no_risk(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t)
    before = ok(t.c.get(f"{base(t.o, t.aid)}/risks"))
    c = g(t, "step4-contract")
    assert c["identification"]["mission_id"] == t.aid and len(c["fingerprint"]) == 64 and c["fingerprint_algo"] == "sha256" and "current_vs_historical" in c["semantics"]
    assert "inherent_level" in c["risks"][0] and "risk_id" in c["risks"][0]
    assert ok(t.c.get(f"{base(t.o, t.aid)}/risks")) == before
    assert "aucun test substantif" in " ".join(c["limits"]).lower()


def test_legacy_status_reports_without_converting_or_deleting_anything(x: Ctx) -> None:
    s = g(x, "legacy-status")
    assert s["mode"] in {"none", "legacy", "new", "transition"} and "aucune table historique n'est supprimée" in s["note"]


def test_reference_lists_states_and_kinds(client: Any) -> None:
    r = client.get("/api/control/lotg/reference").json()
    assert "validated" in r["validation_states"] and "metadata" in r["evidence_kinds"] and "efficaces" in r["note"]


def test_mission_isolation_on_lot_g_endpoints(x: Ctx) -> None:
    other = x.c.get(f"/api/organizations/{x.o}/audits/inexistante/control/lotg/dashboard")
    assert other.status_code in {404, 422}


def test_change_of_an_unrelated_evidence_does_not_invalidate_a_validated_cycle(w: W) -> None:
    t = w.t
    ready(w)
    other = evidence(t, "Pièce sans lien avec le cycle (fictive)")
    out = validated_cycle(w)
    assert out["state"] == "validated"
    ok(t.c.patch(f"{t.k}/evidence/{other['id']}", json={"author": A, "description": "Contenu d'une pièce non citée par le cycle, modifié après validation."}))
    assert g(t, "cycles/purchases")["validation"]["state"] == "validated"  # propagation ciblée : seules les preuves du cycle comptent


def test_tampered_closure_snapshot_is_detected_by_the_hash(w: W) -> None:
    t = w.t
    validated_cycle(w)
    t.c.put(f"{lg(t)}/appraisal", json={"author": A, "limitations": "Appréciation limitée : population non vérifiée."})
    review_deliverables(t)
    pg(t, "closure/close", 201, author=V, note="Clôture technique de l'étape III après revue des cycles inclus.")
    from app.persistence.db import get_session
    from app.persistence.lotg_models import IcClosure

    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    row = db.query(IcClosure).first()
    row.snapshot = {**row.snapshot, "scope": {"included": ["purchases", "sales"], "excluded": []}}  # altération hors processus métier
    db.commit()
    assert g(t, "closure")["history"][0]["immutable_check"] == "ALTÉRÉ"


def test_cross_mission_reference_is_an_integrity_blocker(w: W) -> None:
    t = w.t
    f = ready(w)
    from app.persistence.db import get_session
    from app.persistence.knowledge_models import KnEvidence
    from app.persistence.lotf_models import IcFinding

    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    from app.persistence.models import AuditEngagement

    mine = db.get(AuditEngagement, t.aid)
    other = AuditEngagement(organization_id=mine.organization_id, title="Autre mission (test)", date_from=mine.date_from, date_to=mine.date_to, currency=mine.currency, materiality=mine.materiality, materiality_basis=mine.materiality_basis, created_by="test")
    db.add(other)
    db.flush()
    foreign = KnEvidence(engagement_id=other.id, source_type="operational_document", title="Pièce d'une autre mission", created_by="x")
    db.add(foreign)
    db.flush()
    row = db.get(IcFinding, f["id"])
    row.evidence_ids = [*row.evidence_ids, foreign.id]
    db.commit()
    assert any(b["code"] == "cross_mission" for b in g(t, "reserves")["integrity_blockers"])


def test_closed_mission_refuses_every_lot_g_write(w: W) -> None:
    t = w.t
    ready(w)
    include_cycle(t)
    conclude(t)
    from app.persistence.db import get_session
    from app.persistence.models import AuditEngagement

    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    e = db.get(AuditEngagement, t.aid)
    e.status = "closed"
    db.commit()
    r = t.c.post(f"{lg(t)}/cycles/purchases/submit", json={"author": A})
    assert r.status_code in {409, 423}, r.text


def test_volume_300_evidence_items_keep_lot_g_reads_within_a_reasonable_time(w: W) -> None:
    """Mesure de volume (borne large, non un benchmark) : 300 preuves suivies, relectures idempotentes sans version fantôme."""
    import time

    t = w.t
    ready(w)
    for i in range(300):
        post(t.c, f"{t.k}/evidence", source_type="operational_document", title=f"Pièce fictive {i:03d}")
    s0 = time.perf_counter()
    h = g(t, "evidence-history")
    first = time.perf_counter() - s0
    s1 = time.perf_counter()
    h2 = g(t, "evidence-history")
    again = time.perf_counter() - s1
    assert len(h) >= 300 and [len(x["versions"]) for x in h] == [len(x["versions"]) for x in h2]
    s2 = time.perf_counter()
    g(t, "dashboard")
    dash = time.perf_counter() - s2
    print(f"VOLUME 300 preuves : première synchronisation {first:.2f}s, relecture {again:.2f}s, tableau de bord {dash:.2f}s")
    assert first < 30 and again < 10 and dash < 15


def test_document_replacement_and_archiving_are_distinct_from_content_edits(x: Ctx) -> None:
    from app.persistence.db import get_session
    from app.persistence.models import Document

    t = x
    db = next(t.c.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]

    def doc(name: str, sha: str) -> Document:
        d = Document(organization_id=t.o, original_name=name, stored_path=f"/fictif/{name}", sha256=sha, size_bytes=10, mime="application/pdf", uploaded_by="test")
        db.add(d)
        db.commit()
        return d

    d1, d2 = doc("fiche_v1.pdf", "a" * 64), doc("fiche_v2.pdf", "b" * 64)
    ev = post(t.c, f"{t.k}/evidence", source_type="operational_document", title="Fiche (fictive)", document_id=d1.id)
    assert g(t, "evidence-history")[0]["versions"][-1]["kind"] == "initial"
    ok(t.c.patch(f"{t.k}/evidence/{ev['id']}", json={"author": A, "document_id": d2.id}))
    assert g(t, "evidence-history")[0]["versions"][-1]["kind"] == "document"
    d2.status = "archived"
    db.commit()
    assert g(t, "evidence-history")[0]["versions"][-1]["kind"] == "inaccessible"
    d2.status = "active"
    db.commit()
    assert [v["kind"] for v in g(t, "evidence-history")[0]["versions"]] == ["initial", "document", "inaccessible", "restored"]
