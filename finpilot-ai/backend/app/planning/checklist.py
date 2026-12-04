"""Checklist documentaire de la mission : documents attendus, statuts, dates, vue des documents manquants.

Déterministe et configurable : la bibliothèque (`library.DOC_CHECKLIST`) propose, le professionnel adapte (ajout,
non applicable justifié, échéances). Aucun contenu de document n'est lu ni interprété ici (pas de LLM) : seul le
suivi de la demande et de la réception est géré. Une pièce « reçue » n'est pas une pièce « validée ».
"""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanChecklistItem, PlanCycle, PlanDocument
from app.planning import common as cm
from app.planning import library as lib

DATE_FIELDS = ("requested_on", "received_on", "due_date")


def items(session: Session, e: AuditEngagement) -> list[PlanChecklistItem]:
    return list(
        session.scalars(
            select(PlanChecklistItem)
            .where(PlanChecklistItem.engagement_id == e.id)
            .order_by(
                PlanChecklistItem.cycle_key.is_(None).desc(),
                PlanChecklistItem.cycle_key,
                PlanChecklistItem.title,
                PlanChecklistItem.id,
            )
        )
    )


def out(i: PlanChecklistItem, labels: dict[str, str], today: date) -> dict[str, Any]:
    missing = i.status in lib.CHECKLIST_MISSING
    return {
        "id": i.id,
        "key": i.key,
        "title": i.title,
        "cycle_key": i.cycle_key,
        "cycle_label": labels.get(i.cycle_key or "", "Général" if not i.cycle_key else i.cycle_key),
        "reason": i.reason,
        "status": i.status,
        "status_label": lib.CHECKLIST_STATUSES.get(i.status, i.status),
        "requested_on": i.requested_on.isoformat() if i.requested_on else None,
        "received_on": i.received_on.isoformat() if i.received_on else None,
        "due_date": i.due_date.isoformat() if i.due_date else None,
        "comment": i.comment,
        "plan_document_id": i.plan_document_id,
        "origin": i.origin,
        "missing": missing,
        "overdue": bool(missing and i.due_date and i.due_date < today),
    }


def listing(
    session: Session, e: AuditEngagement, *, only_missing: bool = False, cycle: str | None = None
) -> dict[str, Any]:
    labels = {
        c.key: c.label for c in session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id))
    }
    today = cm.now().date()
    rows = [out(i, labels, today) for i in items(session, e)]
    counts = {k: 0 for k in lib.CHECKLIST_STATUSES}
    for r in rows:
        counts[r["status"]] += 1
    sel = [
        r
        for r in rows
        if (not only_missing or r["missing"]) and (not cycle or (r["cycle_key"] or "general") == cycle)
    ]
    return {
        "items": sel,
        "counts": counts,
        "total": len(rows),
        "missing": sum(1 for r in rows if r["missing"]),
        "overdue": sum(1 for r in rows if r["overdue"]),
        "statuses": lib.CHECKLIST_STATUSES,
        "note": "Liste de travail proposée par FinPilot, à adapter ; « reçu » ne vaut pas « validé » et aucun contenu n'est analysé.",
    }


def generate(session: Session, e: AuditEngagement, author: str) -> int:
    """Crée les documents attendus des cycles INCLUS (et généraux), sans doublon ; ne touche pas aux lignes existantes."""
    cm.ensure_editable(session, e)
    cm.clean(author, "Auteur")
    included = {
        c.key
        for c in session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id))
        if c.status == "included"
    }
    have = {i.key for i in items(session, e) if i.key}
    added = 0
    for key, title, cycle, reason in lib.DOC_CHECKLIST:
        if key in have or (cycle is not None and cycle not in included):
            continue
        session.add(
            PlanChecklistItem(
                engagement_id=e.id, key=key, title=title, cycle_key=cycle, reason=reason, created_by=author
            )
        )
        added += 1
    if added:
        cm.record(session, e, "checklist", None, "generate", None, {"added": added}, author, origin="rule")
        cm.touch_status(cm.header(session, e))
    session.commit()
    return added


def add(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    cycle_key: str | None,
    reason: str,
    due_date: date | None = None,
) -> PlanChecklistItem:
    cm.ensure_editable(session, e)
    if cycle_key and cycle_key not in {
        c.key for c in session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id))
    }:
        raise ValidationFailure("Cycle inconnu dans cette mission.")
    i = PlanChecklistItem(
        engagement_id=e.id,
        title=cm.clean(title, "Intitulé", 3),
        cycle_key=cycle_key or None,
        reason=cm.clean(reason, "Motif de la demande", 5),
        due_date=due_date,
        origin="custom",
        created_by=cm.clean(author, "Auteur"),
    )
    session.add(i)
    session.flush()
    cm.record(session, e, "checklist", i.id, "create", None, {"title": i.title, "cycle": i.cycle_key}, author)
    session.commit()
    return i


def update(
    session: Session, e: AuditEngagement, iid: str, author: str, changes: dict[str, Any]
) -> PlanChecklistItem:
    """Change statut, dates, commentaire, échéance ou document lié. Règles :
    - « demandé » : date de demande (aujourd'hui par défaut) ; « reçu / validé » : date de réception (aujourd'hui par défaut) ;
    - « non applicable » : commentaire justificatif obligatoire ; la date de réception ne peut précéder la demande."""
    cm.ensure_editable(session, e)
    i: PlanChecklistItem = cm.get_row(session, PlanChecklistItem, iid, e, "Document attendu")
    old = {
        "status": i.status,
        "requested_on": str(i.requested_on),
        "received_on": str(i.received_on),
        "due_date": str(i.due_date),
    }
    today = cm.now().date()
    st = changes.get("status")
    if st is not None:
        if st not in lib.CHECKLIST_STATUSES:
            raise ValidationFailure("Statut inconnu.")
        i.status = st
    for f in DATE_FIELDS:
        if f in changes:
            setattr(i, f, changes[f])
    if "comment" in changes:
        i.comment = (changes["comment"] or "").strip() or None
    if "title" in changes and i.origin == "custom":
        i.title = cm.clean(changes["title"], "Intitulé", 3)
    if "plan_document_id" in changes:
        pid = changes["plan_document_id"]
        if pid:
            d = session.get(PlanDocument, pid)
            if d is None or d.engagement_id != e.id or d.removed_at is not None:
                raise ValidationFailure("Document de la mission introuvable.")
        i.plan_document_id = pid or None
    if i.status == "requested" and i.requested_on is None:
        i.requested_on = today
    if i.status in {"received", "validated", "incomplete"} and i.received_on is None:
        i.received_on = today
        if i.requested_on is None:
            i.requested_on = today
    if i.status == "not_applicable" and len((i.comment or "").strip()) < 10:
        raise ValidationFailure(
            "« Non applicable » exige un commentaire justificatif (10 caractères au moins)."
        )
    if i.requested_on and i.received_on and i.received_on < i.requested_on:
        raise ValidationFailure("La date de réception ne peut précéder la date de demande.")
    cm.record(
        session,
        e,
        "checklist",
        i.id,
        "update",
        old,
        {
            "status": i.status,
            "requested_on": str(i.requested_on),
            "received_on": str(i.received_on),
            "due_date": str(i.due_date),
        },
        author,
        justification=i.comment if i.status == "not_applicable" else None,
    )
    cm.touch_status(cm.header(session, e))
    session.commit()
    return i


def remove(session: Session, e: AuditEngagement, iid: str, author: str) -> None:
    cm.ensure_editable(session, e)
    i: PlanChecklistItem = cm.get_row(session, PlanChecklistItem, iid, e, "Document attendu")
    if i.origin == "library":
        raise ValidationFailure(
            "Un document de la bibliothèque ne se supprime pas : marquez-le « non applicable » avec un motif."
        )
    cm.record(session, e, "checklist", iid, "delete", {"title": i.title}, None, author)
    session.delete(i)
    session.commit()
