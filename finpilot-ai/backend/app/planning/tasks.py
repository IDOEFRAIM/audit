"""Module 4 : travaux prévisionnels et calendrier.

Les tâches générées sont des TRAVAUX PRÉVISIONNELS (rien n'est exécuté) : chacune est reliée à l'objectif ou au
risque qui la justifie ; aucune tâche générique sans raison. Les estimations d'heures de la bibliothèque sont des
HYPOTHÈSES à confirmer (aucun historique). Les contrôles de faisabilité sont délégués au moteur déterministe.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor, PlanMember, PlanObjective, PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import scheduler as sch
from app.planning import scope as sc

Q2 = Decimal("0.01")


def tasks(session: Session, e: AuditEngagement, include_cancelled: bool = True) -> list[PlanTask]:
    rows = list(
        session.scalars(
            select(PlanTask)
            .where(PlanTask.engagement_id == e.id)
            .order_by(PlanTask.start_date.is_(None), PlanTask.start_date, PlanTask.created_at, PlanTask.id)
        )
    )
    return rows if include_cancelled else [t for t in rows if t.status != "cancelled"]


def task_assertions(t: PlanTask) -> set[str] | None:
    """Assertions RÉELLEMENT traitées par le modèle d'un travail (bibliothèque). None pour un travail manuel ou
    transversal : on ne présume pas qu'il couvre une assertion donnée."""
    key = t.template_key or ""
    if key.startswith("risk:"):
        for tpl in lib.RISK_TASKS:
            if f"risk:{tpl['key']}" == key:
                return set(tpl["assertions"])
        return None
    cyc, _, tkey = key.partition(":")
    for row in lib.CYCLE_TASKS.get(cyc, []):
        if row[0] == tkey:
            return set(row[6])
    return None


def assertion_gaps(assertions: list[str], linked: list[PlanTask]) -> tuple[list[str], list[str]]:
    """(assertions non traitées par aucun travail lié, assertions non vérifiables car liées à un travail manuel)."""
    qual = [task_assertions(t) for t in linked]
    known = set().union(*[q for q in qual if q is not None]) if any(q is not None for q in qual) else set()
    manual = any(q is None for q in qual)
    missing = [a for a in assertions if a not in known]
    return ([] if manual else missing), (missing if manual else [])


def risks_without_task(session: Session, e: AuditEngagement) -> list[PlanRisk]:
    """Risques non rejetés qu'aucun travail prévisionnel n'adresse (aucune tâche active ne les cite). Les risques d'un
    cycle exclu sont traités à part (décision documentée : coverage.excluded_cycle_risks)."""
    covered = {rid for t in tasks(session, e, False) for rid in t.risk_ids}
    from app.persistence.planning_models import PlanCycle

    excluded = {
        c.key
        for c in session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id))
        if c.status in {"excluded", "not_applicable"}
    }
    return [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected" and r.id not in covered and r.cycle_key not in excluded
    ]


def out(t: PlanTask) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "step": t.step,
        "step_label": lib.STEPS.get(t.step),
        "work_type": t.work_type,
        "work_type_label": lib.WORK_TYPES.get(t.work_type),
        "cycle_keys": t.cycle_keys,
        "objective_ids": t.objective_ids,
        "risk_ids": t.risk_ids,
        "deliverable": t.deliverable,
        "start_date": t.start_date.isoformat() if t.start_date else None,
        "end_date": t.end_date.isoformat() if t.end_date else None,
        "hours": None if t.hours is None else format(t.hours.normalize(), "f"),
        "hours_basis": t.hours_basis,
        "priority": t.priority,
        "owner_id": t.owner_id,
        "contributor_ids": t.contributor_ids,
        "reviewer_id": t.reviewer_id,
        "review_required": t.review_required,
        "depends_on": t.depends_on,
        "required_skills": t.required_skills,
        "desirable_skills": t.desirable_skills,
        "min_experience": t.min_experience,
        "documents": t.documents,
        "status": t.status,
        "origin": t.origin,
        "template_key": t.template_key,
        "comment": t.comment,
    }


def _hours(v: Any) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation as exc:
        raise ValidationFailure("Budget horaire invalide.") from exc
    if d <= 0 or d > Decimal(5000):
        raise ValidationFailure("Budget horaire : valeur positive (5 000 h au plus).")
    return d.quantize(Q2)


def _validate(session: Session, e: AuditEngagement, t: PlanTask) -> None:
    if t.step not in lib.STEPS:
        raise ValidationFailure("Étape méthodologique inconnue.")
    if t.work_type not in lib.WORK_TYPES:
        raise ValidationFailure("Type de travail inconnu.")
    if t.priority not in lib.PRIORITIES:
        raise ValidationFailure("Priorité inconnue.")
    if t.start_date and t.end_date and t.end_date < t.start_date:
        raise ValidationFailure("La date de fin précède la date de début.")
    for k in t.cycle_keys:
        sc.get_cycle(session, e, k)
    t.objective_ids = cm.ids_in_mission(session, PlanObjective, list(t.objective_ids), e, "Objectif")
    t.risk_ids = cm.ids_in_mission(session, PlanRisk, list(t.risk_ids), e, "Risque")
    t.depends_on = cm.ids_in_mission(session, PlanTask, list(t.depends_on), e, "Dépendance")
    if t.id in t.depends_on:
        raise ValidationFailure("Une tâche ne peut pas dépendre d'elle-même.")


def _would_cycle(session: Session, e: AuditEngagement, t: PlanTask) -> None:
    items = [
        sch.Item(id=x.id, depends_on=list(x.depends_on)) for x in tasks(session, e, False) if x.id != t.id
    ]
    items.append(sch.Item(id=t.id, depends_on=list(t.depends_on)))
    cyc = sch.find_cycle(items)
    if cyc:
        raise ConflictError("Dépendance circulaire refusée : " + " → ".join(cyc) + ".")


def create(session: Session, e: AuditEngagement, author: str, **f: Any) -> PlanTask:
    h = cm.ensure_editable(session, e)
    t = PlanTask(
        engagement_id=e.id,
        title=cm.clean(f.get("title"), "Intitulé"),
        description=f.get("description"),
        step=f.get("step", "tests"),
        work_type=f.get("work_type", "other"),
        cycle_keys=f.get("cycle_keys", []),
        objective_ids=f.get("objective_ids", []),
        risk_ids=f.get("risk_ids", []),
        deliverable=f.get("deliverable"),
        start_date=f.get("start_date"),
        end_date=f.get("end_date"),
        hours=_hours(f.get("hours")),
        priority=f.get("priority", "medium"),
        review_required=f.get("review_required", True),
        depends_on=f.get("depends_on", []),
        required_skills=f.get("required_skills", []),
        desirable_skills=f.get("desirable_skills", []),
        min_experience=f.get("min_experience"),
        documents=f.get("documents", []),
        comment=f.get("comment"),
        origin="manual",
        created_by=cm.clean(author, "Auteur"),
        status="planned",
    )
    t.hours_basis = "confirmed" if t.hours is not None else "unset"
    session.add(t)
    session.flush()
    _validate(session, e, t)
    _would_cycle(session, e, t)
    cm.touch_status(h)
    cm.record(session, e, "task", t.id, "create", None, {"title": t.title}, author)
    session.commit()
    return t


def update(
    session: Session, e: AuditEngagement, tid: str, author: str, *, confirm_move: bool = False, **f: Any
) -> PlanTask:
    h = cm.ensure_editable(session, e)
    t: PlanTask = cm.get_row(session, PlanTask, tid, e, "Tâche")
    old = out(t)
    if t.status == "confirmed" and ("start_date" in f or "end_date" in f) and not confirm_move:
        raise ConflictError("Tâche confirmée : déplacer ses dates exige une confirmation explicite.")
    simple = (
        "title",
        "description",
        "step",
        "work_type",
        "cycle_keys",
        "objective_ids",
        "risk_ids",
        "deliverable",
        "start_date",
        "end_date",
        "priority",
        "review_required",
        "depends_on",
        "required_skills",
        "desirable_skills",
        "min_experience",
        "documents",
        "comment",
        "status",
    )
    for k in simple:
        if k in f:
            setattr(t, k, f[k])
    if "hours" in f:
        t.hours = _hours(f["hours"])
        t.hours_basis = "confirmed" if t.hours is not None else "unset"
    _validate(session, e, t)
    _would_cycle(session, e, t)
    if t.status not in {"planned", "confirmed", "cancelled"}:
        raise ValidationFailure("Statut de tâche inconnu.")
    if t.min_experience is not None and t.min_experience not in lib.EXPERIENCE_RANK:
        raise ValidationFailure("Niveau d'expérience minimal inconnu.")
    cm.touch_status(h)
    cm.record(session, e, "task", tid, "update", old, out(t), author)
    session.commit()
    return t


# ---------- génération du programme prévisionnel ----------


def generate_program(
    session: Session, e: AuditEngagement, author: str, dry_run: bool = False
) -> dict[str, Any]:
    """Propose des travaux depuis les cycles inclus, objectifs et risques non rejetés. Idempotent.
    `dry_run` : calcule l'aperçu sans rien enregistrer (utilisé par l'agent avant décision)."""
    h = cm.header(session, e) if dry_run else cm.ensure_editable(session, e)
    have = {t.template_key: t for t in tasks(session, e) if t.template_key}
    included = {c.key for c in sc.cycles(session, e) if c.status == "included"}
    objs = [
        o
        for o in session.scalars(select(PlanObjective).where(PlanObjective.engagement_id == e.id))
        if o.status != "rejected" and o.cycle_key in included
    ]
    risks = [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected" and r.cycle_key in included
    ]
    created: list[PlanTask] = []

    overrides = cm.settings(h).get("min_experience_by_template") or {}

    def min_exp(key: str, covers: int = 0) -> str | None:
        if key in overrides:
            return str(overrides[key]) or None
        if key in lib.MIN_EXPERIENCE_DEFAULTS:
            return lib.MIN_EXPERIENCE_DEFAULTS[key]
        if key.startswith("risk:"):
            return lib.MIN_EXPERIENCE_RISK_TASK
        return lib.MIN_EXPERIENCE_WIDE_COVERAGE if covers >= 4 else None

    def new(key: str, **kw: Any) -> PlanTask:
        t = PlanTask(
            engagement_id=e.id,
            origin="template",
            template_key=key,
            status="planned",
            hours_basis="hypothesis",
            created_by="bibliothèque FinPilot",
            min_experience=min_exp(key, len(kw.get("_covers", []))),
            **{k: v for k, v in kw.items() if k != "_covers"},
        )
        if not dry_run:
            session.add(t)
        created.append(t)
        have[key] = t
        return t

    for key, title, wtype, step, hrs, review, skills in lib.TRANSVERSAL_TASKS:
        if key not in have:
            new(
                key,
                title=title,
                work_type=wtype,
                step=step,
                hours=Decimal(hrs),
                review_required=review,
                required_skills=list(skills),
                cycle_keys=[],
                priority="medium",
                description="Hypothèse d'estimation à confirmer (aucun historique).",
            )
    for cyc in sorted(included):
        for key, title, wtype, step, hrs, skills, covers in lib.CYCLE_TASKS.get(cyc, []):
            tk = f"{cyc}:{key}"
            tobj = [o for o in objs if o.cycle_key == cyc and set(covers) & set(o.assertions)]
            trisk = [r for r in risks if r.cycle_key == cyc and set(covers) & set(r.assertions)]
            if not tobj and not trisk:
                continue  # pas de raison d'être : aucune tâche générique
            prio = (
                "high"
                if any(r.inherent_level == "high" or r.significant for r in trisk)
                or any(o.priority == "high" for o in tobj)
                else "medium"
            )
            if tk not in have:
                new(
                    tk,
                    title=title,
                    work_type=wtype,
                    step=step,
                    hours=Decimal(hrs),
                    review_required=True,
                    required_skills=list(skills),
                    cycle_keys=[cyc],
                    _covers=list(covers),
                    priority=prio,
                    objective_ids=[o.id for o in tobj],
                    risk_ids=[r.id for r in trisk],
                    deliverable="Feuille de travail du cycle",
                    description="Travail prévisionnel (non réalisé). Heures : hypothèse à confirmer.",
                )
            elif not dry_run:  # relie les nouveaux objectifs et risques sans toucher au reste
                t = have[tk]
                t.objective_ids = sorted(set(t.objective_ids) | {o.id for o in tobj})
                t.risk_ids = sorted(set(t.risk_ids) | {r.id for r in trisk})
    # --- travaux de réponse aux risques (modèles RISK_TASKS) : un travail peut répondre à plusieurs risques
    from app.planning import risks as rk

    answerable = [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected" and (r.cycle_key is None or r.cycle_key in included)
    ]
    for tpl in lib.RISK_TASKS:
        matched = [r for r in answerable if set(tpl["triggers"]) & rk.risk_triggers(r.cycle_key, r.evidence)]
        if not matched:
            continue
        key = f"risk:{tpl['key']}"
        rids = sorted({r.id for r in matched if r.id})
        oids = sorted({i for r in matched for i in (r.objective_ids or [])})
        if key not in have:
            high = any(r.inherent_level == "high" or r.significant for r in matched)
            new(
                key,
                title=tpl["title"],
                work_type=tpl["work_type"],
                step="tests",
                hours=Decimal(tpl["hours"]),
                review_required=bool(tpl["supervision"]),
                required_skills=list(tpl["skills"]),
                cycle_keys=sorted({r.cycle_key for r in matched if r.cycle_key}),
                priority="high" if high else "medium",
                risk_ids=rids,
                objective_ids=oids,
                documents=list(tpl["documents"]),
                deliverable=tpl["deliverable"],
                description=f"Réponse prévisionnelle à {len(matched)} risque(s) : {tpl['applies']}. "
                "Travail prévisionnel (non réalisé) ; heures = hypothèse à confirmer.",
            )
        elif not dry_run:
            t = have[key]
            t.risk_ids = sorted(set(t.risk_ids) | set(rids))
            t.objective_ids = sorted(set(t.objective_ids) | set(oids))
    if dry_run:
        return {
            "created": len(created),
            "tasks": [out(t) for t in created],
            "dry_run": True,
            "note": "Aperçu : aucun travail enregistré. Heures : hypothèses à confirmer.",
        }
    session.flush()
    kn = have.get("x_knowledge")
    syn, rep, fin, rev = (
        have.get("x_synthesis"),
        have.get("x_report"),
        have.get("x_final"),
        have.get("x_file_review"),
    )
    collect = have.get("x_documents")
    if kn and kn in created and collect:  # la collecte documentaire précède la prise de connaissance
        kn.depends_on = [collect.id]
    tests = [t for t in have.values() if t.cycle_keys and t.template_key and ":" in t.template_key]
    for t in created:
        if t.cycle_keys and kn and kn.id != t.id:
            t.depends_on = [kn.id]
    if syn and syn in created:
        syn.depends_on = [t.id for t in tests]
    if rev and rev in created:
        rev.depends_on = [t.id for t in tests]
    if rep and rep in created and syn:
        rep.depends_on = [syn.id]
    if fin and fin in created and rep:
        fin.depends_on = [rep.id]
    cm.touch_status(h)
    cm.record(session, e, "task", None, "generate", None, {"created": len(created)}, author, origin="rule")
    session.commit()
    return {
        "created": len(created),
        "tasks": [out(t) for t in created],
        "note": "Travaux prévisionnels (rien n'est réalisé). Heures : hypothèses à confirmer. "
        + lib.LIBRARY_NOTE,
    }


# ---------- calendrier ----------


def calendar(session: Session, e: AuditEngagement) -> sch.Calendar:
    s = cm.settings(cm.header(session, e))
    return sch.Calendar(
        hours_per_day=Decimal(str(s["hours_per_day"])),
        working_days=frozenset(int(d) for d in s["working_days"]),
        holidays=frozenset(date.fromisoformat(str(x)) for x in s.get("holidays", [])),
    )


def person_of(a: PlanAuditor) -> sch.Person:
    un = []
    for u in a.unavailability or []:
        try:
            un.append((date.fromisoformat(u["from"]), date.fromisoformat(u["to"])))
        except (KeyError, ValueError):
            continue
    return sch.Person(
        id=a.id,
        name=a.name,
        hours_per_day=a.hours_per_day,
        working_days=frozenset(a.weekdays) if a.weekdays is not None else None,
        unavailable=un,
    )


def team_people(session: Session, e: AuditEngagement) -> dict[str, sch.Person]:
    out_: dict[str, sch.Person] = {}
    for m in session.scalars(
        select(PlanMember).where(PlanMember.engagement_id == e.id, PlanMember.removed_at.is_(None))
    ):
        a = session.get(PlanAuditor, m.auditor_id)
        if a is not None:
            out_[a.id] = person_of(a)
    return out_


def items_of(
    rows: list[PlanTask],
    owners: dict[str, str | None] | None = None,
    reviewers: dict[str, str | None] | None = None,
) -> list[sch.Item]:
    return [
        sch.Item(
            id=t.id,
            title=t.title,
            start=t.start_date,
            end=t.end_date,
            hours=t.hours,
            owner=owners[t.id] if owners is not None and t.id in owners else t.owner_id,
            depends_on=list(t.depends_on),
            review_required=t.review_required,
            reviewer=reviewers[t.id] if reviewers is not None and t.id in reviewers else t.reviewer_id,
            contributors=list(t.contributor_ids),
            cancelled=t.status == "cancelled",
        )
        for t in rows
    ]


def check(session: Session, e: AuditEngagement) -> dict[str, Any]:
    rows = tasks(session, e)
    h = cm.header(session, e)
    res = sch.check_schedule(
        items_of(rows),
        calendar(session, e),
        team_people(session, e),
        h.deadline,
        e.date_from,
        review_ratio=review_ratio(h),
    )
    return {k: v for k, v in res.items()}


def review_ratio(h: Any) -> Decimal:
    return Decimal(str(cm.settings(h).get("review_hours_ratio", "0.15")))


def propose_schedule(
    session: Session, e: AuditEngagement, start: date | None = None, include_dated: bool = False
) -> dict[str, Any]:
    h = cm.header(session, e)
    rows = tasks(session, e, False)
    return sch.propose_dates(
        items_of(rows),
        calendar(session, e),
        team_people(session, e),
        start or e.date_to,
        h.deadline,
        include_dated=include_dated,  # par défaut les tâches déjà datées sont conservées, seules les autres sont proposées
    )


def apply_dates(
    session: Session, e: AuditEngagement, proposals: list[dict[str, str]], author: str
) -> dict[str, Any]:
    """Applique des dates proposées aux tâches NON confirmées ; les tâches confirmées ne sont jamais déplacées."""
    cm.ensure_editable(session, e)
    applied, skipped = 0, []
    for p in proposals:
        t: PlanTask = cm.get_row(session, PlanTask, p["task_id"], e, "Tâche")
        if t.status == "confirmed":
            skipped.append(t.id)
            continue
        t.start_date, t.end_date = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
        applied += 1
    cm.record(session, e, "task", None, "apply_dates", None, {"applied": applied, "skipped": skipped}, author)
    session.commit()
    return {"applied": applied, "skipped_confirmed": skipped}
