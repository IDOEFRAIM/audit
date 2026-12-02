"""Matrice de couverture et de traçabilité : Cycle → Comptes → Objectif → Assertions → Risque → Travaux →
Responsable → Réviseur → Échéance. Lecture seule, déterministe, sans score : chaque ligne montre les éléments qui
justifient son état.

États d'un objectif : « covered » (au moins un travail le couvre), « shared » (couvert, et le travail en couvre
d'autres : normal, on ne crée pas un travail par objectif), « not_applicable » et « provisional » (décisions
documentées par l'auditeur), « uncovered » (aucun travail ni décision : à traiter), « no_program » (aucun programme de
travail encore généré : couverture non évaluable, jamais présentée comme couverte)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor, PlanObjective, PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import objectives as ob
from app.planning import scope as sc
from app.planning import tasks as tk


def objective_state(o: PlanObjective, tasks_of: list[PlanTask], program_exists: bool) -> str:
    if o.coverage_status in {"not_applicable", "provisional"}:
        return o.coverage_status
    if tasks_of:
        return "shared" if any(len(t.objective_ids or []) > 1 for t in tasks_of) else "covered"
    return "uncovered" if program_exists else "no_program"


def matrix(
    session: Session, e: AuditEngagement, *, cycle: str | None = None, state: str | None = None
) -> dict[str, Any]:
    cycles = [c for c in sc.cycles(session, e) if c.status == "included"]
    mapping = sc.account_mapping(session, e)
    accounts_by_cycle = {c["key"]: c["accounts"] for c in mapping.get("cycles", [])}
    objs = [o for o in ob.objectives(session, e) if o.status != "rejected"]
    risks = [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected"
    ]
    tasks = tk.tasks(session, e, False)
    aud = {a.id: a for a in session.scalars(select(PlanAuditor))}
    program = bool(tasks)
    task_of_obj: dict[str, list[PlanTask]] = {}
    for t in tasks:
        for oid in t.objective_ids or []:
            task_of_obj.setdefault(oid, []).append(t)
    labels = {c.key: c.label for c in cycles}

    def name(i: str) -> str | None:
        return aud[i].name if i in aud else None

    def tview(t: PlanTask) -> dict[str, Any]:
        return {
            "id": t.id,
            "title": t.title,
            "hours": None if t.hours is None else format(t.hours.normalize(), "f"),
            "owner": name(t.owner_id or ""),
            "reviewer": name(t.reviewer_id or ""),
            "review_required": t.review_required,
            "end_date": t.end_date.isoformat() if t.end_date else None,
            "start_date": t.start_date.isoformat() if t.start_date else None,
        }

    rows: list[dict[str, Any]] = []
    totals = {
        "covered": 0,
        "shared": 0,
        "not_applicable": 0,
        "provisional": 0,
        "uncovered": 0,
        "no_program": 0,
    }
    for c in cycles:
        if cycle and c.key != cycle:
            continue
        c_objs = []
        for o in [x for x in objs if x.cycle_key == c.key]:
            ts = task_of_obj.get(o.id, [])
            st = objective_state(o, ts, program)
            totals[st] += 1
            if state and st != state:
                continue
            c_objs.append(
                {
                    "id": o.id,
                    "title": o.title,
                    "status": o.status,
                    "assertions": o.assertions,
                    "assertion_labels": [lib.ASSERTIONS.get(a, a) for a in o.assertions],
                    "state": st,
                    "coverage_status": o.coverage_status,
                    "coverage_note": o.coverage_note,
                    "risks": [
                        {"id": r.id, "title": r.title, "inherent_level": r.inherent_level}
                        for r in risks
                        if o.id in (r.objective_ids or [])
                    ],
                    "tasks": [tview(t) for t in ts],
                }
            )
        c_risks = [r for r in risks if r.cycle_key == c.key]
        covered_risk_ids = {rid for t in tasks for rid in (t.risk_ids or [])}
        rows.append(
            {
                "cycle_key": c.key,
                "label": c.label,
                "accounts": [
                    {"account": a["account"], "label": a["label"], "closing_n": a["closing_n"]}
                    for a in accounts_by_cycle.get(c.key, [])
                ],
                "objectives": c_objs,
                "risks_count": len(c_risks),
                "risks_without_task": [r.id for r in c_risks if r.id not in covered_risk_ids],
                "tasks_count": len({t.id for t in tasks if c.key in (t.cycle_keys or [])}),
                "flags": [
                    f
                    for f, on in (
                        ("Aucun objectif", not c_objs and not state),
                        ("Aucun risque identifié (ne prouve pas son absence)", not c_risks),
                    )
                    if on
                ],
            }
        )
    t_rows = []
    for t in tasks:
        t_objs = [o for o in objs if o.id in (t.objective_ids or [])]
        t_risks = [r for r in risks if r.id in (t.risk_ids or [])]
        v = tview(t)
        t_rows.append(
            {
                **v,
                "cycles": [labels.get(k, k) for k in (t.cycle_keys or [])],
                "objectives": [{"id": o.id, "title": o.title} for o in t_objs],
                "assertions": sorted({a for o in t_objs for a in o.assertions}),
                "risks": [{"id": r.id, "title": r.title} for r in t_risks],
                "flags": [
                    f
                    for f, on in (
                        ("Sans responsable", not t.owner_id),
                        ("Revue requise sans réviseur", t.review_required and not t.reviewer_id),
                        ("Sans dates", not (t.start_date and t.end_date)),
                        (
                            "Sans objectif ni risque",
                            not t_objs and not t_risks and not (t.template_key or "").startswith("x_"),
                        ),
                    )
                    if on
                ],
            }
        )
    return {
        "program_exists": program,
        "totals": totals,
        "cycles": rows,
        "tasks": t_rows,
        "summary": {
            "objectives": sum(totals.values()),
            "tasks": len(tasks),
            "tasks_without_owner": sum(1 for t in tasks if not t.owner_id),
            "review_gaps": sum(1 for t in tasks if t.review_required and not t.reviewer_id),
            "risks_without_task": len(tk.risks_without_task(session, e)),
            "cycles_without_objective": sum(1 for r in rows if "Aucun objectif" in r["flags"]),
        },
        "states": {
            "covered": "Couvert",
            "shared": "Couvert (travail partagé)",
            "not_applicable": "Non applicable (justifié)",
            "provisional": "Provisoire (décision documentée)",
            "uncovered": "Non couvert",
            "no_program": "Programme non généré",
        },
        "note": "Un travail peut couvrir plusieurs objectifs ; un objectif peut être couvert par plusieurs travaux. "
        "Un objectif non couvert se traite par un travail, ou par une décision justifiée (non applicable / provisoire).",
    }


def set_coverage(
    session: Session, e: AuditEngagement, oid: str, status: str, note: str | None, author: str
) -> PlanObjective:
    from app.core.errors import ValidationFailure

    h = cm.ensure_editable(session, e)
    if status not in {"auto", "not_applicable", "provisional"}:
        raise ValidationFailure("Décision de couverture inconnue.")
    o: PlanObjective = cm.get_row(session, PlanObjective, oid, e, "Objectif")
    if status != "auto" and len((note or "").strip()) < 10:
        raise ValidationFailure(
            "Une décision « non applicable » ou « provisoire » exige une justification (10 caractères au moins)."
        )
    old = {"coverage_status": o.coverage_status, "coverage_note": o.coverage_note}
    o.coverage_status, o.coverage_note = status, (note or "").strip() or None
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "objective",
        oid,
        "coverage_decision",
        old,
        {"coverage_status": status, "coverage_note": o.coverage_note},
        author,
        justification=note,
    )
    session.commit()
    return o
