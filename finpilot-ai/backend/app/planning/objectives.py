"""Module 2 : objectifs d'audit (généraux et par cycle), assertions, contrôle de couverture déterministe.

Les objectifs de la bibliothèque sont des PROPOSITIONS (statut « proposé ») générées pour les seuls cycles inclus ;
la génération est idempotente et n'écrase ni ne recrée jamais un objectif modifié, validé ou rejeté.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanObjective, PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import scope as sc
from app.planning import tasks as tk


def objectives(session: Session, e: AuditEngagement) -> list[PlanObjective]:
    return list(
        session.scalars(
            select(PlanObjective)
            .where(PlanObjective.engagement_id == e.id)
            .order_by(PlanObjective.created_at, PlanObjective.id)
        )
    )


def out(o: PlanObjective) -> dict[str, Any]:
    return {
        "id": o.id,
        "cycle_key": o.cycle_key,
        "title": o.title,
        "description": o.description,
        "coverage_status": o.coverage_status,
        "coverage_note": o.coverage_note,
        "assertions": o.assertions,
        "assertion_labels": [lib.ASSERTIONS.get(a, a) for a in o.assertions],
        "justification": o.justification,
        "priority": o.priority,
        "origin": o.origin,
        "template_key": o.template_key,
        "status": o.status,
        "status_label": lib.OBJ_STATUS.get(o.status),
        "comment": o.comment,
        "decided_by": o.decided_by,
    }


def _check_assertions(assertions: list[str]) -> list[str]:
    bad = [a for a in assertions if a not in lib.ASSERTIONS]
    if bad:
        raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    return list(dict.fromkeys(assertions))


def _check_cycle(session: Session, e: AuditEngagement, key: str | None) -> None:
    if key is not None:
        sc.get_cycle(session, e, key)  # 404 si le cycle n'appartient pas a la mission


def candidates(
    session: Session, e: AuditEngagement, scope: str = "adaptive"
) -> tuple[list[dict[str, Any]], int]:
    """Objectifs de la bibliothèque à proposer (sans rien écrire) : (liste, nombre d'objectifs différés).

    « adaptive » : tous les objectifs des cycles financièrement importants ; pour les autres, seulement ceux de
    priorité maximale du cycle (au moins un). « all » : tous."""
    have = {(o.cycle_key, o.template_key) for o in objectives(session, e) if o.template_key}
    mapping: dict[str, Any] = sc.account_mapping(session, e) if scope == "adaptive" else {"status": "off"}
    important = (
        {c["key"] for c in mapping["cycles"] if c["financially_important"]}
        if mapping.get("status") == "completed"
        else None
    )
    rank = {"high": 0, "medium": 1, "low": 2}
    out_: list[dict[str, Any]] = []
    deferred = 0
    for c in sc.cycles(session, e):
        if c.status != "included":
            continue
        templates = lib.OBJECTIVE_TEMPLATES.get(c.key, [])
        top = min((rank[t[3]] for t in templates), default=0)
        for key, title, assertions, prio, why in templates:
            if (c.key, key) in have:
                continue
            if important is not None and c.key not in important and rank[prio] != top:
                deferred += 1
                continue
            out_.append(
                {
                    "cycle_key": c.key,
                    "template_key": key,
                    "title": title,
                    "assertions": list(assertions),
                    "priority": prio,
                    "justification": why,
                }
            )
    return out_, deferred


def generate(session: Session, e: AuditEngagement, author: str, scope: str = "adaptive") -> dict[str, Any]:
    """Propose les objectifs de la bibliothèque pour les cycles INCLUS. Idempotent. Voir `candidates` pour la règle
    « adaptive » ; les objectifs différés ne sont pas perdus (relancer avec « all »)."""
    h = cm.ensure_editable(session, e)
    items, deferred = candidates(session, e, scope)
    for it in items:
        session.add(
            PlanObjective(
                engagement_id=e.id,
                cycle_key=it["cycle_key"],
                title=it["title"],
                assertions=it["assertions"],
                priority=it["priority"],
                justification=it["justification"],
                origin="library",
                template_key=it["template_key"],
                status="proposed",
                created_by="bibliothèque FinPilot",
            )
        )
    created = len(items)
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "objective",
        None,
        "generate",
        None,
        {"created": created, "deferred": deferred},
        author,
        origin="rule",
    )
    session.commit()
    return {
        "created": created,
        "deferred": deferred,
        "note": lib.LIBRARY_NOTE
        + (
            f" {deferred} objectif(s) de priorité non haute des cycles peu importants n'ont pas été proposés "
            "(relancer avec le périmètre « all » pour les ajouter)."
            if deferred
            else ""
        ),
    }


def decide_many(
    session: Session, e: AuditEngagement, ids: list[str], status: str, author: str, comment: str | None = None
) -> dict[str, Any]:
    """Décision groupée (valider ou rejeter plusieurs objectifs d'un coup) : mêmes règles que `decide`, par objectif ;
    les objectifs refusés (ex. sans assertion) sont listés avec le motif, les autres sont traités."""
    done: list[str] = []
    refused: list[dict[str, str]] = []
    for oid in ids:
        try:
            decide(session, e, oid, status, author, comment)
            done.append(oid)
        except (ConflictError, ValidationFailure) as exc:
            session.rollback()
            refused.append({"id": oid, "reason": exc.message})
    return {"done": done, "refused": refused}


def create(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    cycle_key: str | None,
    assertions: list[str],
    justification: str | None = None,
    priority: str = "medium",
    description: str | None = None,
) -> PlanObjective:
    h = cm.ensure_editable(session, e)
    _check_cycle(session, e, cycle_key)
    if priority not in lib.PRIORITIES:
        raise ValidationFailure("Priorité inconnue.")
    o = PlanObjective(
        engagement_id=e.id,
        cycle_key=cycle_key,
        title=cm.clean(title, "Intitulé"),
        assertions=_check_assertions(assertions),
        justification=justification,
        priority=priority,
        description=description,
        origin="manual",
        status="proposed",
        created_by=cm.clean(author, "Auteur"),
    )
    session.add(o)
    session.flush()
    cm.touch_status(h)
    cm.record(session, e, "objective", o.id, "create", None, out(o), author)
    session.commit()
    return o


def update(session: Session, e: AuditEngagement, oid: str, author: str, **fields: Any) -> PlanObjective:
    h = cm.ensure_editable(session, e)
    o: PlanObjective = cm.get_row(session, PlanObjective, oid, e, "Objectif")
    old = out(o)
    for k in ("title", "description", "justification", "comment", "priority"):
        if fields.get(k) is not None:
            if k == "priority" and fields[k] not in lib.PRIORITIES:
                raise ValidationFailure("Priorité inconnue.")
            setattr(o, k, fields[k].strip() if isinstance(fields[k], str) else fields[k])
    if fields.get("assertions") is not None:
        o.assertions = _check_assertions(fields["assertions"])
    if "cycle_key" in fields and fields["cycle_key"] is not None:
        _check_cycle(session, e, fields["cycle_key"])
        o.cycle_key = fields["cycle_key"]
    if o.status == "validated":  # une modification annule la validation : pas de validation implicite
        o.status, o.decided_by, o.decided_at = "proposed", None, None
    cm.touch_status(h)
    cm.record(session, e, "objective", oid, "update", old, out(o), author)
    session.commit()
    return o


def decide(
    session: Session, e: AuditEngagement, oid: str, status: str, author: str, comment: str | None = None
) -> PlanObjective:
    h = cm.ensure_editable(session, e)
    if status not in {"validated", "rejected", "proposed"}:
        raise ValidationFailure("Décision inconnue.")
    o: PlanObjective = cm.get_row(session, PlanObjective, oid, e, "Objectif")
    if status == "validated" and not o.assertions and not _no_assertion_needed(o):
        raise ConflictError("Un objectif sans assertion ne peut pas être validé : précisez les assertions.")
    if status == "rejected" and len((comment or "").strip()) < 5:
        raise ValidationFailure("Un rejet doit être motivé.")
    old = out(o)
    o.status = status
    o.decided_by = cm.clean(author, "Auteur") if status != "proposed" else None
    o.decided_at = cm.now() if status != "proposed" else None
    if comment:
        o.comment = comment.strip()
    cm.touch_status(h)
    cm.record(session, e, "objective", oid, f"decide_{status}", old, out(o), author, justification=comment)
    session.commit()
    return o


def _no_assertion_needed(o: PlanObjective) -> bool:
    return o.cycle_key is None  # objectif général : pas d'assertion par construction


def delete(session: Session, e: AuditEngagement, oid: str, author: str) -> None:
    h = cm.ensure_editable(session, e)
    o: PlanObjective = cm.get_row(session, PlanObjective, oid, e, "Objectif")
    if o.origin == "library":
        raise ConflictError("Un objectif de la bibliothèque se rejette (avec motif), il ne se supprime pas.")
    used = [
        r.id
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if oid in (r.objective_ids or [])
    ]
    if used:
        raise ConflictError("Objectif relié à un risque : détachez-le d'abord.")
    session.delete(o)
    cm.touch_status(h)
    cm.record(session, e, "objective", oid, "delete", out(o), None, author)
    session.commit()


def coverage(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Contrôles de couverture DÉTERMINISTES (aucun LLM)."""
    cyc = {c.key: c for c in sc.cycles(session, e)}
    objs = [o for o in objectives(session, e) if o.status != "rejected"]
    risks = [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected"
    ]
    tasks = [
        t
        for t in session.scalars(select(PlanTask).where(PlanTask.engagement_id == e.id))
        if t.status != "cancelled"
    ]
    issues: list[dict[str, Any]] = []

    def add(code: str, severity: str, msg: str, entity: str | None = None, eid: str | None = None) -> None:
        issues.append(
            {"code": code, "severity": severity, "message": msg, "entity": entity, "entity_id": eid}
        )

    by_cycle: dict[str, list[PlanObjective]] = {}
    for o in objs:
        if o.cycle_key:
            by_cycle.setdefault(o.cycle_key, []).append(o)
    for k, c in cyc.items():
        if c.status == "included" and not by_cycle.get(k):
            add("cycle_without_objective", "error", f"Cycle inclus sans objectif : {c.label}.", "cycle", k)
    for o in objs:
        if o.cycle_key and not o.assertions:
            add(
                "objective_without_assertion",
                "warning",
                f"Objectif sans assertion : {o.title}.",
                "objective",
                o.id,
            )
        if o.cycle_key and o.cycle_key in cyc and cyc[o.cycle_key].status in {"excluded", "not_applicable"}:
            add(
                "objective_on_excluded_cycle",
                "warning",
                f"Objectif rattaché à un cycle exclu ou non applicable : {o.title}.",
                "objective",
                o.id,
            )
        if o.cycle_key and o.cycle_key in cyc:
            usual = set(lib.CYCLE_BY_KEY.get(o.cycle_key, {}).get("assertions", []))
            odd = [a for a in o.assertions if usual and a not in usual]
            if odd:
                add(
                    "assertion_unusual",
                    "info",
                    f"Assertion rarement retenue pour ce cycle ({', '.join(lib.ASSERTIONS[a] for a in odd)}) : "
                    f"{o.title}. À confirmer par l'auditeur.",
                    "objective",
                    o.id,
                )
        linked = [t for t in tasks if o.id in (t.objective_ids or [])]
        if linked and o.coverage_status == "auto":
            gaps, unverifiable = tk.assertion_gaps(list(o.assertions or []), linked)
            if gaps:
                add(
                    "objective_assertion_uncovered",
                    "warning",
                    f"Assertion(s) non traitée(s) par les travaux liés ({', '.join(lib.ASSERTIONS[a] for a in gaps)}) : "
                    f"{o.title}. Ajoutez un travail ou documentez une décision de couverture.",
                    "objective",
                    o.id,
                )
        if tasks and not linked:
            if o.coverage_status in {"not_applicable", "provisional"}:
                add(
                    "objective_coverage_documented",
                    "info",
                    f"Couverture par décision documentée ({o.coverage_status}) : {o.title}.",
                    "objective",
                    o.id,
                )
            else:  # un objectif VALIDÉ sans couverture ni décision est une incohérence bloquante
                add(
                    "objective_without_task",
                    "error" if o.status == "validated" else "warning",
                    f"Objectif sans travail prévisionnel ni décision de couverture : {o.title}.",
                    "objective",
                    o.id,
                )
    obj_ids = {o.id for o in objs}
    for r in risks:
        if r.cycle_key is not None and not [i for i in (r.objective_ids or []) if i in obj_ids]:
            add(
                "risk_without_objective",
                "warning",
                f"Risque sans objectif correspondant : {r.title}.",
                "risk",
                r.id,
            )
    return {
        "issues": issues,
        "counts": {s: sum(1 for i in issues if i["severity"] == s) for s in ("error", "warning", "info")},
        "matrix": matrix(session, e, objs),
    }


def matrix(session: Session, e: AuditEngagement, objs: list[PlanObjective] | None = None) -> dict[str, Any]:
    objs = objs if objs is not None else [o for o in objectives(session, e) if o.status != "rejected"]
    cols = list(lib.ASSERTIONS)
    rows = []
    for c in sc.cycles(session, e):
        if c.status != "included":
            continue
        cells = {a: [o.id for o in objs if o.cycle_key == c.key and a in o.assertions] for a in cols}
        rows.append({"cycle_key": c.key, "label": c.label, "cells": cells})
    return {"assertions": [{"key": k, "label": v} for k, v in lib.ASSERTIONS.items()], "rows": rows}
