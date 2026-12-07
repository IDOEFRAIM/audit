"""Etat des PREUVES (`kn_evidence`, `document`) et identification des travaux qui s'y appuient (LOT E, correctif ; reutilise par le LOT F).

Une preuve supprimee, devenue inaccessible (document archive ou introuvable) ou modifiee APRES la derniere edition de l'objet qui la
reference est signalee ; le logiciel identifie les appreciations, resultats de tests, exceptions, regles, delegations, comptes,
enregistrements, interfaces et dependances concernes. Il ne modifie JAMAIS une conclusion, ne supprime aucune reference historique
et ne produit aucun effet automatique. La detection de modification est deterministe : date de modification de la preuve posterieure a
la derniere edition de l'objet qui la cite (limite documentee)."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnEvidence
from app.persistence.lotc_models import IcAssessment, IcException, IcResult, IcTest
from app.persistence.lotd_models import IcAuthDelegation, IcAuthRule
from app.persistence.lote_models import IcItAccount, IcItDependency, IcItInterface, IcItRecord
from app.persistence.models import AuditEngagement, Document

STATE_LABELS = {"ok": "Disponible", "removed": "Preuve supprimée", "inaccessible": "Preuve devenue inaccessible (document archivé ou introuvable)", "modified": "Preuve modifiée depuis la dernière édition de l'objet qui la cite"}
HOLDERS: list[tuple[str, Any, str]] = [
    ("assessment", IcAssessment, "Appréciation"), ("result", IcResult, "Résultat de test"), ("exception", IcException, "Exception"), ("auth_rule", IcAuthRule, "Règle d'autorisation"),
    ("auth_delegation", IcAuthDelegation, "Délégation"), ("it_account", IcItAccount, "Compte informatique"), ("it_record", IcItRecord, "Enregistrement informatique"), ("it_interface", IcItInterface, "Interface"),
]  # fmt: skip


def _aw(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def evidence_state(session: Session, ev: KnEvidence | None) -> str:
    if ev is None or ev.removed_at is not None:
        return "removed"
    if ev.document_id:
        d = session.get(Document, ev.document_id)
        if d is None or d.status != "active":
            return "inaccessible"
    return "ok"


def holders_of(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for kind, model, label in HOLDERS:
        for row in session.scalars(select(model).where(model.engagement_id == e.id)):
            ids = list(getattr(row, "evidence_ids", None) or [])
            if ids and getattr(row, "removed_at", None) is None:
                out.append({"kind": kind, "label": label, "row": row, "evidence_ids": ids})
    return out


def evidence_problems(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Un element par couple (objet, preuve) dont la preuve n'est plus disponible ou a ete modifiee."""
    evs = {x.id: x for x in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id))}
    problems: list[dict[str, Any]] = []
    for h in holders_of(session, e):
        row = h["row"]
        for eid in h["evidence_ids"]:
            ev = evs.get(eid)
            st = evidence_state(session, ev)
            ev_u, row_u = _aw(ev.updated_at) if ev else None, _aw(row.updated_at)
            if st == "ok" and ev_u is not None and row_u is not None and ev_u > row_u:
                st = "modified"
            if st != "ok":
                problems.append({"evidence_id": eid, "evidence": ev.title if ev else "(preuve supprimée)", "state": st, "state_label": STATE_LABELS[st], "holder_kind": h["kind"], "holder_label": h["label"], "holder_id": row.id})
    return problems


def impacts(session: Session, e: AuditEngagement, problems: list[dict[str, Any]]) -> dict[str, Any]:
    """Travaux concernes : appreciations, tests, resultats, exceptions, dependances, conclusions potentiellement a revoir."""
    by = {k: sorted({p["holder_id"] for p in problems if p["holder_kind"] == k}) for k in ("assessment", "result", "exception", "auth_rule", "auth_delegation", "it_account", "it_record", "it_interface")}
    results = [session.get(IcResult, i) for i in by["result"]]
    test_ids = sorted({r.test_id for r in results if r is not None} | {x.test_id for x in (session.get(IcException, i) for i in by["exception"]) if x is not None})
    tests = [session.get(IcTest, t) for t in test_ids]
    assessments = [session.get(IcAssessment, i) for i in by["assessment"]]
    recs = [session.get(IcItRecord, i) for i in by["it_record"]]
    control_ids = {t.control_id for t in tests if t is not None} | {a.control_id for a in assessments if a is not None and a.control_id} | {c for r in recs if r is not None for c in r.control_ids or []}
    deps = [d for d in session.scalars(select(IcItDependency).where(IcItDependency.engagement_id == e.id, IcItDependency.removed_at.is_(None))) if d.control_id in control_ids]
    conclusions = [{"test_id": t.id, "test": t.title, "conclusion": t.conclusion} for t in tests if t is not None and t.conclusion != "not_concluded"] + [
        {"assessment_id": a.id, "kind": a.kind, "result": a.result} for a in assessments if a is not None and a.result not in {"not_assessed", "not_verified"}
    ]
    ctl = {c.id: c.title for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id))}
    return {
        "assessments": [{"id": a.id, "kind": a.kind, "title": a.title, "result": a.result} for a in assessments if a is not None], "tests": [{"id": t.id, "title": t.title} for t in tests if t is not None], "results": by["result"], "exceptions": by["exception"],
        "dependencies": [{"id": d.id, "control": ctl.get(d.control_id), "domain": d.domain, "state": d.state} for d in deps], "controls": [{"id": c, "title": ctl.get(c)} for c in sorted(control_ids)], "other": {k: by[k] for k in ("auth_rule", "auth_delegation", "it_account", "it_record", "it_interface") if by[k]},
        "conclusions_to_review": conclusions,
    }  # fmt: skip


def alerts(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Alertes de preuves : lecture seule ; aucune conclusion n'est modifiee ni supprimee, aucune reference historique n'est effacee."""
    probs = evidence_problems(session, e)
    out = []
    for eid in sorted({p["evidence_id"] for p in probs}):
        mine = [p for p in probs if p["evidence_id"] == eid]
        out.append({"kind": "evidence", "evidence_id": eid, "evidence": mine[0]["evidence"], "state": mine[0]["state"], "state_label": mine[0]["state_label"], "holders": [{"kind": p["holder_kind"], "label": p["holder_label"], "id": p["holder_id"]} for p in mine],
                    "impacted": impacts(session, e, mine), "request": "Demande de réexamen : aucune conclusion historique n'est supprimée ni modifiée, aucun niveau de risque n'est changé.", "automatic_effects": "aucun"})  # fmt: skip
    return out


def stale_reasons_for(session: Session, e: AuditEngagement, kind: str, row_id: str) -> list[str]:
    return [f"{p['state_label']} : « {p['evidence']} »" for p in evidence_problems(session, e) if p["holder_kind"] == kind and p["holder_id"] == row_id]
