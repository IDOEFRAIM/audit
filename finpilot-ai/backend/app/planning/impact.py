"""Analyses d'impact des changements (lecture seule) : rien n'est supprimé, aucune décision ancienne n'est écrasée,
aucune modification manuelle n'est perdue. Les ajustements sont soumis à validation de l'auditeur."""

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor, PlanObjective, PlanProposal, PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import risks as rk
from app.planning import scheduler as sch
from app.planning import tasks as tk

ZERO = Decimal(0)


def cycle_inclusion_impact(session: Session, e: AuditEngagement, key: str) -> dict[str, Any]:
    """Ce que l'inclusion d'un cycle implique : objectifs, assertions, risques, travaux, compétences, charge."""
    have = {
        o.template_key
        for o in session.scalars(select(PlanObjective).where(PlanObjective.engagement_id == e.id))
        if o.cycle_key == key and o.template_key
    }
    missing_obj = [t for t in lib.OBJECTIVE_TEMPLATES.get(key, []) if t[0] not in have]
    assertions = sorted({a for t in missing_obj for a in t[2]})
    stored = rk.stored_preliminary(session, e)
    signals = [s for s in (stored["signals"] if stored else []) if s["cycle_key"] == key]
    task_tpl = [t for t in lib.CYCLE_TASKS.get(key, []) if set(t[6]) & set(assertions) or not missing_obj]
    hours = sum((Decimal(t[4]) for t in task_tpl), ZERO)
    skills = sorted({s for t in task_tpl for s in t[5]})
    free: str | None = None
    if hours and tk.team_people(session, e):
        rem = [p for p in tk.check(session, e)["persons"] if p["remaining_hours"] is not None]
        free = str(sum((Decimal(p["remaining_hours"]) for p in rem), ZERO)) if rem else None
    return {
        "cycle_key": key,
        "objectives_to_define": [{"template_key": t[0], "title": t[1]} for t in missing_obj],
        "assertions": [lib.ASSERTIONS[a] for a in assertions],
        "risks_to_examine": [{"signal_id": s["id"], "title": s["title"]} for s in signals],
        "risks_unknown": stored is None,
        "tasks_to_plan": [
            {"template_key": f"{key}:{t[0]}", "title": t[1], "hours_hypothesis": t[4]} for t in task_tpl
        ],
        "additional_hours_hypothesis": str(hours),
        "skills_needed": skills,
        "team_remaining_hours": free,
        "calendar_impact": (
            "Charge supplémentaire (hypothèse) de "
            + str(hours)
            + " h à replanifier"
            + (f" ; capacité restante de l'équipe : {free} h." if free is not None else ".")
            if hours
            else "Aucune charge supplémentaire estimée."
        ),
        "note": "Analyse d'impact indicative : rien n'est créé ni modifié sans décision de l'auditeur.",
    }


def risk_change_impact(session: Session, e: AuditEngagement, rid: str) -> dict[str, Any]:
    r: PlanRisk | None = session.get(PlanRisk, rid)
    if r is None or r.engagement_id != e.id:
        raise NotFoundError("Risque introuvable dans cette mission.")
    linked = [t for t in tk.tasks(session, e, False) if rid in (t.risk_ids or [])]
    return {
        "risk_id": rid,
        "level": r.inherent_level,
        "response_to_review": r.response,
        "tasks_to_review": [
            {"id": t.id, "title": t.title, "hours": None if t.hours is None else str(t.hours)} for t in linked
        ],
        "hours_concerned": str(sum((t.hours or ZERO for t in linked), ZERO)),
        "supervision_gaps": [t.id for t in linked if t.review_required and not t.reviewer_id],
        "note": "Une hausse de niveau peut exiger des travaux plus étendus : à décider par l'auditeur.",
    }


def unavailability_impact(
    session: Session, e: AuditEngagement, auditor_id: str, start: date, end: date
) -> dict[str, Any]:
    """Tâches touchées par une indisponibilité et réaffectations possibles (sans rien modifier)."""
    from app.planning import team as tm

    a = session.get(PlanAuditor, auditor_id)
    if a is None:
        raise NotFoundError("Intervenant introuvable.")
    cal = tk.calendar(session, e)
    h = cm.header(session, e)
    rows = tk.tasks(session, e, False)
    hit = [
        t
        for t in rows
        if t.owner_id == auditor_id
        and t.start_date
        and t.end_date
        and t.start_date <= end
        and t.end_date >= start
        and sch.working_days(max(t.start_date, start), min(t.end_date, end), cal)
    ]
    people = tk.team_people(session, e)
    options: dict[str, list[str]] = {}
    for t in hit:
        alts = []
        for m in tm.members(session, e):
            if m.auditor_id == auditor_id:
                continue
            if not [
                i
                for i in tm.check_assignment(session, e, t, m.auditor_id, "owner")
                if i["severity"] == "blocking"
            ]:
                sim = {x.id: (m.auditor_id if x.id == t.id else x.owner_id) for x in rows}
                res = sch.check_schedule(tk.items_of(rows, sim), cal, people, h.deadline, e.date_from)
                if not any(i["code"] == "overload" and i["ref"] == m.auditor_id for i in res["issues"]):  # type: ignore[attr-defined]
                    other = session.get(PlanAuditor, m.auditor_id)
                    alts.append(other.name if other else m.auditor_id)
        options[t.id] = alts
    return {
        "auditor": a.name,
        "period": [start.isoformat(), end.isoformat()],
        "tasks_impacted": [
            {
                "id": t.id,
                "title": t.title,
                "start": t.start_date.isoformat() if t.start_date else None,
                "end": t.end_date.isoformat() if t.end_date else None,
                "reassignment_options": options.get(t.id, []),
            }
            for t in hit
        ],
        "no_solution": [t.id for t in hit if not options.get(t.id)],
        "deadline_note": (
            f"Échéance de la mission inchangée : {h.deadline}."
            if h.deadline
            else "Aucune échéance de mission définie."
        ),
        "note": "Aucune tâche validée n'est modifiée : les réaffectations sont des options à décider.",
    }


def data_change_impact(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Effet d'une nouvelle version des données comptables sur la planification (sans rien invalider d'office)."""
    cur = cm.current_version_id(session, e)
    h = cm.header(session, e)
    stored = rk.stored_preliminary(session, e)
    stale_risks = [
        r.id for r in rk.risks(session, e) if r.data_version_id and cur and r.data_version_id != cur
    ]
    pend = [
        p
        for p in session.scalars(
            select(PlanProposal).where(PlanProposal.engagement_id == e.id, PlanProposal.status == "pending")
        )
        if p.data_version_id != cur
    ]
    from app.planning import scope as sc

    obsolete_docs = [d["id"] for d in sc.documents(session, e) if d["obsolete"]]
    changed = bool(h.analysis_data_version_id and cur and h.analysis_data_version_id != cur)
    return {
        "data_version_id": cur,
        "analysis_version_id": h.analysis_data_version_id,
        "changed": changed,
        "analysis_stale": bool(stored and stored["stale"]),
        "risks_to_reassess": stale_risks,
        "thresholds_to_review": bool((e.planning or {}).get("materiality")) and changed,
        "proposals_obsolete": [p.id for p in pend],
        "documents_obsolete": obsolete_docs,
        "note": "Rien n'est supprimé ni écrasé : relancez l'analyse, réévaluez les seuils et les risques concernés, "
        "puis revalidez la planification si nécessaire.",
    }


def mark_obsolete_proposals(session: Session, e: AuditEngagement) -> int:
    cur = cm.current_version_id(session, e)
    n = 0
    for p in session.scalars(
        select(PlanProposal).where(PlanProposal.engagement_id == e.id, PlanProposal.status == "pending")
    ):
        if p.data_version_id != cur:
            p.status = "obsolete"
            n += 1
    if n:
        session.commit()
    return n


_ = PlanTask  # noqa: F841
