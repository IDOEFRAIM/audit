"""Etat des PREUVES (`kn_evidence`, `document`) et identification des travaux qui s'y appuient (LOT E, correctif ; reutilise par le LOT F).

Une preuve supprimee, devenue inaccessible (document archive ou introuvable) ou modifiee APRES la derniere edition de l'objet qui la
reference est signalee ; le logiciel identifie les appreciations, resultats de tests, exceptions, regles, delegations, comptes,
enregistrements, interfaces et dependances concernes. Il ne modifie JAMAIS une conclusion, ne supprime aucune reference historique
et ne produit aucun effet automatique. La detection de modification est deterministe : date de modification de la preuve posterieure a
la derniere edition de l'objet qui la cite (limite documentee)."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnEvidence
from app.persistence.lotc_models import IcAssessment, IcException, IcResult, IcTest
from app.persistence.lotd_models import IcAuthDelegation, IcAuthRule
from app.persistence.lote_models import IcItAccount, IcItDependency, IcItInterface, IcItRecord
from app.persistence.lotf_models import IcFinding
from app.persistence.lotg_models import IcEvidenceVersion
from app.persistence.models import AuditEngagement, Document

STATE_LABELS = {"ok": "Disponible", "removed": "Preuve supprimée", "inaccessible": "Preuve devenue inaccessible (document archivé ou introuvable)", "modified": "Preuve modifiée depuis la dernière édition de l'objet qui la cite"}
HOLDERS: list[tuple[str, Any, str]] = [
    ("assessment", IcAssessment, "Appréciation"), ("result", IcResult, "Résultat de test"), ("exception", IcException, "Exception"), ("auth_rule", IcAuthRule, "Règle d'autorisation"),
    ("auth_delegation", IcAuthDelegation, "Délégation"), ("it_account", IcItAccount, "Compte informatique"), ("it_record", IcItRecord, "Enregistrement informatique"), ("it_interface", IcItInterface, "Interface"), ("finding", IcFinding, "Constat"),
]  # fmt: skip


def _aw(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


VERSION_KINDS = {"initial": "Version initiale", "content": "Contenu modifié", "document": "Document remplacé", "metadata": "Métadonnées seules", "removed": "Suppression logique", "inaccessible": "Inaccessible", "restored": "Rétablie"}


def _h(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def business_fp(ev: KnEvidence) -> str:
    """Empreinte du contenu METIER d'une preuve (une modification administrative n'en change pas le contenu probant)."""
    return _h([ev.title, ev.description, ev.evidence_date, ev.source_person, ev.document_id, ev.document_version, ev.page_ref, ev.limits, ev.status, ev.source_type])


def admin_fp(ev: KnEvidence) -> str:
    return _h([ev.collector, ev.links, ev.theme_keys])


def _last_versions(session: Session, e: AuditEngagement) -> dict[str, IcEvidenceVersion]:
    last: dict[str, IcEvidenceVersion] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq)):
        last[v.evidence_id] = v
    return last


def sync(session: Session, e: AuditEngagement, author: str = "système") -> int:
    """Enregistre les versions de preuves (journal) : initiale, contenu, document remplace, metadonnees seules, suppression, inaccessibilite,
    restauration. Idempotent ; ne modifie aucune preuve ni aucun travail. Requetes groupees (volume)."""
    n = 0
    lasts = _last_versions(session, e)
    docs = {d.id: d for d in session.scalars(select(Document).where(Document.id.in_({x.document_id for x in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id)) if x.document_id})))}
    for ev in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id)):
        last = lasts.get(ev.id)
        st = "removed" if ev.removed_at is not None else ("inaccessible" if ev.document_id and (docs.get(ev.document_id) is None or docs[ev.document_id].status != "active") else "ok")
        doc = docs.get(ev.document_id) if ev.document_id else None
        sha = doc.sha256 if doc is not None else None
        bf, af = business_fp(ev), admin_fp(ev)
        kind: str | None = None
        if last is None:
            kind = "initial" if st == "ok" else st
        elif st in {"removed", "inaccessible"}:
            kind = st if last.kind != st else None
        elif last.kind in {"removed", "inaccessible"}:
            kind = "restored"
        elif sha != last.doc_sha:
            kind = "document"
        elif bf != last.business_fp:
            kind = "content"
        elif af != last.admin_fp:
            kind = "metadata"
        if kind:
            session.add(IcEvidenceVersion(engagement_id=e.id, evidence_id=ev.id, seq=(last.seq + 1) if last else 1, business_fp=bf, admin_fp=af, doc_sha=sha, kind=kind, detected_at=datetime.now(UTC), created_by=author))
            n += 1
    if n:
        session.commit()
    return n


def _version_out(v: IcEvidenceVersion) -> dict[str, Any]:
    return {"seq": v.seq, "kind": v.kind, "label": VERSION_KINDS[v.kind], "detected_at": v.detected_at.isoformat(), "business_fp": v.business_fp, "doc_sha": v.doc_sha}


def histories(session: Session, e: AuditEngagement) -> dict[str, list[dict[str, Any]]]:
    """Historique des versions de TOUTES les preuves de la mission (une synchronisation, une requete)."""
    sync(session, e)
    out: dict[str, list[dict[str, Any]]] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq)):
        out.setdefault(v.evidence_id, []).append(_version_out(v))
    return out


def history(session: Session, e: AuditEngagement, evidence_id: str) -> list[dict[str, Any]]:
    return histories(session, e).get(evidence_id, [])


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
    sync(session, e)
    evs = {x.id: x for x in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id))}
    changed: dict[str, datetime] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id, IcEvidenceVersion.kind.in_(["content", "document"])).order_by(IcEvidenceVersion.seq)):
        det = _aw(v.detected_at)
        if det is not None:
            changed[v.evidence_id] = det
    problems: list[dict[str, Any]] = []
    for h in holders_of(session, e):
        row = h["row"]
        for eid in h["evidence_ids"]:
            ev = evs.get(eid)
            st = evidence_state(session, ev)
            row_u = _aw(row.updated_at)
            if st == "ok" and eid in changed and row_u is not None and changed[eid] > row_u:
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
