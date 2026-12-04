"""Cycle de vie de la planification : revue, validation avec instantané versionné, révision documentée, synthèse.

La validation est une DÉCISION PROFESSIONNELLE nominative (déclarative en mode local). Elle fige un instantané ;
toute modification ultérieure exige l'ouverture d'une révision justifiée. Rien n'est jamais supprimé.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanVersion
from app.planning import checklist as cl
from app.planning import common as cm
from app.planning import library as lib
from app.planning import mapping as mp
from app.planning import objectives as ob
from app.planning import risks as rk
from app.planning import scope as sc
from app.planning import tasks as tk
from app.planning import team as tm
from app.planning import validation as val


def snapshot(session: Session, e: AuditEngagement) -> dict[str, Any]:
    h = cm.header(session, e)
    cur = cm.current_version_id(session, e)
    return {
        "mission": {
            "id": e.id,
            "title": e.title,
            "period": [e.date_from.isoformat(), e.date_to.isoformat()],
            "currency": e.currency,
        },
        "header": {
            "reference": h.reference,
            "engagement_type": h.engagement_type,
            "responsible": h.responsible,
            "deadline": h.deadline.isoformat() if h.deadline else None,
            "general_objective": h.general_objective,
            "entity": h.entity,
            "settings": cm.settings(h),
        },
        "cycles": [sc.cycle_out(c) for c in sc.cycles(session, e)],
        "documents": sc.documents(session, e),
        "checklist": cl.listing(session, e)["items"],
        "mapping_overrides": [
            {"account": a, "cycle_key": o.cycle_key, "justification": o.justification, "by": o.created_by}
            for a, o in sorted(mp.overrides(session, e).items())
        ],
        "objectives": [ob.out(o) for o in ob.objectives(session, e)],
        "risks": [rk.out(session, r, cur) for r in rk.risks(session, e)],
        "materiality": (e.planning or {}).get("materiality"),
        "tasks": [tk.out(t) for t in tk.tasks(session, e)],
        "team": [tm.member_out(session, m, e) for m in tm.members(session, e)],
        "validation": val.validate_planning(session, e),
        "data_version_id": cur,
    }


def submit_review(session: Session, e: AuditEngagement, author: str) -> dict[str, Any]:
    h = cm.ensure_editable(session, e)
    h.status = "in_review"
    res = val.validate_planning(session, e)
    cm.record(session, e, "plan", e.id, "submit_review", None, {"errors": res["counts"]["error"]}, author)
    session.commit()
    return res


def request_corrections(session: Session, e: AuditEngagement, author: str, note: str) -> None:
    h = cm.ensure_editable(session, e)
    if h.status != "in_review":
        raise ConflictError("La planification n'est pas en revue.")
    h.status = "to_correct"
    cm.record(
        session,
        e,
        "plan",
        e.id,
        "request_corrections",
        None,
        None,
        author,
        justification=cm.clean(note, "Motif", 5),
    )
    session.commit()


def validate(
    session: Session,
    e: AuditEngagement,
    author: str,
    note: str | None = None,
    accept_open: bool = False,
    open_justification: str | None = None,
) -> PlanVersion:
    cm.clean(author, "Validateur")
    from app.audit import service as svc

    svc.ensure_open(e)
    h = cm.header(session, e)
    if h.status == "validated":
        raise ConflictError("Planification déjà validée.")
    if h.status != "in_review":
        raise ConflictError("Soumettez d'abord la planification en revue avant de la valider.")
    res = val.validate_planning(session, e)
    open_items: list[dict[str, Any]] = []
    if not res["can_validate"]:
        # Validation PRÉLIMINAIRE : seulement si les seules erreurs sont des propositions de risque non examinées ET si le
        # validateur l'accepte explicitement avec une justification ; les éléments ouverts sont consignés dans la version.
        if not (res["preliminary_possible"] and accept_open):
            raise ConflictError(
                f"Validation impossible : {res['counts']['error']} erreur(s) bloquante(s).", details=res
            )
        cm.clean(open_justification, "Justification de la validation préliminaire", 30)
        open_items = [
            {"kind": "risk", "id": r.id, "title": r.title}
            for r in rk.risks(session, e)
            if r.status == "proposed"
        ]
    revision = (h.settings or {}).get("revision_note")
    if h.version_number > 0 and not (note or revision):
        raise ValidationFailure("Une révision doit être documentée (justification).")
    h.version_number += 1
    snap = snapshot(session, e)
    snap["preliminary"] = (
        {"open_items": open_items, "justification": (open_justification or "").strip(), "by": author.strip()}
        if open_items
        else None
    )
    ver = PlanVersion(
        engagement_id=e.id,
        number=h.version_number,
        snapshot=snap,
        data_version_id=snap["data_version_id"],
        validated_by=author.strip(),
        note=note or revision,
    )
    session.add(ver)
    h.status = "validated"
    st = dict(h.settings or {})
    st.pop("revision_note", None)
    h.settings = st
    cm.record(
        session,
        e,
        "plan",
        e.id,
        "validate",
        None,
        {"version": h.version_number},
        author,
        justification=note or revision,
    )
    session.commit()
    return ver


def revise(session: Session, e: AuditEngagement, author: str, justification: str) -> None:
    from app.audit import service as svc

    svc.ensure_open(e)
    h = cm.header(session, e)
    if h.status != "validated":
        raise ConflictError("Seule une planification validée s'ouvre en révision.")
    just = cm.clean(justification, "Justification de la révision", 10)
    h.status = "to_revise"
    st = dict(h.settings or {})
    st["revision_note"] = just
    h.settings = st
    cm.record(
        session,
        e,
        "plan",
        e.id,
        "open_revision",
        {"version": h.version_number},
        None,
        author,
        justification=just,
    )
    session.commit()


def versions(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(PlanVersion).where(PlanVersion.engagement_id == e.id).order_by(PlanVersion.number)
    )
    return [
        {
            "id": v.id,
            "number": v.number,
            "validated_by": v.validated_by,
            "note": v.note,
            "data_version_id": v.data_version_id,
            "created_at": v.created_at.isoformat(),
            "tasks": len(v.snapshot.get("tasks", [])),
            "risks": len(v.snapshot.get("risks", [])),
            "preliminary": bool(v.snapshot.get("preliminary")),
            "open_items": len((v.snapshot.get("preliminary") or {}).get("open_items", [])),
        }
        for v in rows
    ]


def get_version(session: Session, e: AuditEngagement, number: int) -> dict[str, Any]:
    v = session.scalars(
        select(PlanVersion).where(PlanVersion.engagement_id == e.id, PlanVersion.number == number)
    ).first()
    if v is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("Version de planification introuvable.")
    return {
        "number": v.number,
        "validated_by": v.validated_by,
        "note": v.note,
        "snapshot": v.snapshot,
        "created_at": v.created_at.isoformat(),
    }


# ---------- synthèse (pas une sixième sous-étape) ----------


def summary(session: Session, e: AuditEngagement) -> dict[str, Any]:
    h = cm.header(session, e)
    cycles = sc.cycles(session, e)
    objs = ob.objectives(session, e)
    rks = [r for r in rk.risks(session, e) if r.status != "rejected"]
    tasks = tk.tasks(session, e, False)
    sched = tk.check(session, e)
    mem = tm.members(session, e)
    res = val.validate_planning(session, e)
    scope_ov = sc.scope_overview(session, e)
    mat = (e.planning or {}).get("materiality")
    modules = {
        "scope": _module(
            [
                ("entité renseignée (champs obligatoires)", not scope_ov["entity"]["missing_required"]),
                ("cycles définis", bool(cycles)),
                ("aucun cycle à examiner", bool(cycles) and not any(c.status == "to_review" for c in cycles)),
                ("au moins un cycle inclus", any(c.status == "included" for c in cycles)),
            ]
        ),
        "objectives": _module(
            [
                ("au moins un objectif", bool(objs)),
                (
                    "aucun cycle inclus sans objectif",
                    not any(
                        i["code"] == "cycle_without_objective" for i in ob.coverage(session, e)["issues"]
                    ),
                ),
                (
                    "aucun objectif en attente de décision",
                    bool(objs) and not any(o.status == "proposed" for o in objs),
                ),
            ]
        ),
        "risks": _module(
            [
                ("seuil de signification documenté", bool(mat)),
                ("analyse préliminaire réalisée", rk.stored_preliminary(session, e) is not None),
                ("au moins un risque", bool(rks)),
                (
                    "aucun risque en attente de décision",
                    bool(rks) and not any(r.status == "proposed" for r in rks),
                ),
            ]
        ),
        "schedule": _module(
            [
                ("au moins une tâche", bool(tasks)),
                ("toutes les tâches datées", bool(tasks) and all(t.start_date and t.end_date for t in tasks)),
                ("calendrier faisable", bool(sched["feasible"])),
            ]
        ),
        "team": _module(
            [
                ("au moins un intervenant", bool(mem)),
                ("toutes les tâches attribuées", bool(tasks) and all(t.owner_id for t in tasks)),
                ("aucune surcharge", not any(i["code"] == "overload" for i in sched["issues"])),
            ]
        ),
    }
    hours = sched["budget_hours"]
    return {
        "mission": {
            "id": e.id,
            "title": e.title,
            "reference": h.reference,
            "period": [e.date_from.isoformat(), e.date_to.isoformat()],
            "currency": e.currency,
            "responsible": h.responsible,
            "deadline": h.deadline.isoformat() if h.deadline else None,
            "settings": cm.settings(h),
            "status": h.status,
            "status_label": lib.MISSION_STATUSES.get(h.status),
            "version": h.version_number,
            "updated_at": h.updated_at.isoformat(),
            "engagement_status": e.status,
        },
        "modules": modules,
        "figures": {
            "cycles_included": sum(1 for c in cycles if c.status == "included"),
            "objectives_defined": len([o for o in objs if o.status != "rejected"]),
            "objectives_validated": sum(1 for o in objs if o.status == "validated"),
            "risks_to_examine": sum(1 for r in rks if r.status == "proposed"),
            "significant_risks_validated": sum(1 for r in rks if r.significant and r.status == "validated"),
            "tasks_planned": len(tasks),
            "tasks_unassigned": len([t for t in tasks if not t.owner_id]),
            "budget_hours": hours,
            "calendar_conflicts": sum(1 for i in sched["issues"] if i["severity"] == "error"),
            "missing_information": len(scope_ov["missing"]),
            "pending_decisions": res["pending_decisions"],
        },
        "validation": res,
        "missing": scope_ov["missing"],
        "limits": scope_ov["limits"],
        "completeness_note": "Pourcentage = critères satisfaits / critères du module (liste ci-contre). C'est un "
        "indicateur de renseignement, jamais une garantie de qualité ou de conformité.",
        "declarative_note": cm.DECLARATIVE_NOTE,
    }


def _module(criteria: list[tuple[str, bool]]) -> dict[str, Any]:
    done = sum(1 for _, ok in criteria if ok)
    return {
        "percent": int(done * 100 / len(criteria)) if criteria else 0,
        "criteria": [{"label": label, "ok": ok} for label, ok in criteria],
    }
