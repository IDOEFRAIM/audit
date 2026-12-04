"""Module 5 : équipe intervenante, affectations, tableau de charge, proposition d'allocation.

Un profil d'intervenant (PlanAuditor) est professionnel et réutilisable d'une mission à l'autre ; ce n'est PAS un
compte d'accès. Les déclarations d'indépendance sont DÉCLARATIVES : un formulaire renseigné n'est pas une garantie
d'indépendance réelle. Les contraintes obligatoires (indisponibilité, conflit d'intérêts bloquant, capacité) sont
distinguées des préférences (compétences, expérience, charge). Le moteur n'invente aucune compétence : un profil
non renseigné est signalé. Le chef de mission décide.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor, PlanMember, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import scheduler as sch
from app.planning import tasks as tk

INDEPENDENCE_NOTE = (
    "Déclaration d'indépendance saisie dans l'outil : déclarative, elle ne constitue ni une garantie "
    "d'indépendance ni une signature authentifiée. L'appréciation reste une décision professionnelle."
)


# ---------- profils ----------


def auditors(session: Session, active_only: bool = False) -> list[PlanAuditor]:
    q = select(PlanAuditor).order_by(PlanAuditor.name)
    rows = list(session.scalars(q))
    return [a for a in rows if a.active] if active_only else rows


def auditor_out(a: PlanAuditor) -> dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "function": a.function,
        "experience": a.experience,
        "skills": a.skills,
        "verified_skills": a.verified_skills,
        "specialisations": a.specialisations,
        "hours_per_day": None if a.hours_per_day is None else str(a.hours_per_day),
        "weekdays": a.weekdays,
        "unavailability": a.unavailability,
        "conflicts": a.conflicts,
        "comment": a.comment,
        "active": a.active,
        "profile_incomplete": not a.skills or a.experience == "unknown",
    }


def _verified(skills: list[str], verified: list[str]) -> list[str]:
    """Une compétence vérifiée est forcément déclarée (sous-ensemble)."""
    have = {s.strip().lower() for s in skills if s.strip()}
    out = [s.strip().lower() for s in verified if s.strip()]
    bad = [s for s in out if s not in have]
    if bad:
        raise ValidationFailure("Compétence vérifiée non déclarée : " + ", ".join(bad) + ".")
    return out


def create_auditor(session: Session, **f: Any) -> PlanAuditor:
    exp = f.get("experience", "unknown")
    if exp not in lib.EXPERIENCE_RANK:
        raise ValidationFailure("Niveau d'expérience inconnu.")
    hpd = f.get("hours_per_day")
    a = PlanAuditor(
        name=cm.clean(f.get("name"), "Nom"),
        function=f.get("function"),
        experience=exp,
        skills=[s.strip().lower() for s in f.get("skills", []) if s.strip()],
        verified_skills=_verified(f.get("skills", []), f.get("verified_skills", [])),
        specialisations=f.get("specialisations", []),
        hours_per_day=Decimal(str(hpd)) if hpd is not None else None,
        weekdays=f.get("weekdays"),
        comment=f.get("comment"),
    )
    session.add(a)
    session.commit()
    return a


def update_auditor(session: Session, aid: str, **f: Any) -> PlanAuditor:
    a = session.get(PlanAuditor, aid)
    if a is None:
        raise NotFoundError("Intervenant introuvable.")
    for k in (
        "name",
        "function",
        "specialisations",
        "weekdays",
        "comment",
        "active",
        "unavailability",
        "conflicts",
    ):
        if f.get(k) is not None:
            setattr(a, k, f[k])
    if f.get("experience") is not None:
        if f["experience"] not in lib.EXPERIENCE_RANK:
            raise ValidationFailure("Niveau d'expérience inconnu.")
        a.experience = f["experience"]
    if f.get("skills") is not None:
        a.skills = [s.strip().lower() for s in f["skills"] if s.strip()]
        a.verified_skills = [s for s in (a.verified_skills or []) if s in a.skills]
    if f.get("verified_skills") is not None:
        a.verified_skills = _verified(a.skills, f["verified_skills"])
    if "hours_per_day" in f:
        a.hours_per_day = None if f["hours_per_day"] is None else Decimal(str(f["hours_per_day"]))
    for u in a.unavailability or []:
        date.fromisoformat(u["from"])
        date.fromisoformat(u["to"])
    session.commit()
    return a


# ---------- membres de la mission ----------


def members(session: Session, e: AuditEngagement, include_removed: bool = False) -> list[PlanMember]:
    rows = list(
        session.scalars(
            select(PlanMember).where(PlanMember.engagement_id == e.id).order_by(PlanMember.created_at)
        )
    )
    return rows if include_removed else [m for m in rows if m.removed_at is None]


def _blocking_conflict(a: PlanAuditor, e: AuditEngagement) -> dict[str, Any] | None:
    for c in a.conflicts or []:
        if c.get("organization_id") == e.organization_id and c.get("blocking"):
            return c
    return None


def member_out(session: Session, m: PlanMember, e: AuditEngagement) -> dict[str, Any]:
    a = session.get(PlanAuditor, m.auditor_id)
    assert a is not None
    soft = [
        c
        for c in a.conflicts or []
        if c.get("organization_id") == e.organization_id and not c.get("blocking")
    ]
    return {
        "id": m.id,
        "auditor_id": m.auditor_id,
        "name": a.name,
        "role": m.role,
        "role_label": lib.ROLES.get(m.role, m.role),
        "experience": a.experience,
        "skills": a.skills,
        "verified_skills": a.verified_skills,
        "cycle_keys": m.cycle_keys,
        "independence_declared": m.independence_declared_by is not None,
        "independence_declared_by": m.independence_declared_by,
        "independence_note": m.independence_note,
        "conflict_blocking": _blocking_conflict(a, e) is not None,
        "conflicts_non_blocking": soft,
        "profile_incomplete": not a.skills or a.experience == "unknown",
    }


def add_member(
    session: Session,
    e: AuditEngagement,
    auditor_id: str,
    role: str,
    author: str,
    cycle_keys: list[str] | None = None,
) -> PlanMember:
    h = cm.ensure_editable(session, e)
    if role not in lib.ROLES:
        raise ValidationFailure("Rôle inconnu.")
    a = session.get(PlanAuditor, auditor_id)
    if a is None or not a.active:
        raise NotFoundError("Intervenant introuvable ou inactif.")
    bc = _blocking_conflict(a, e)
    if bc:
        raise ConflictError(
            f"Conflit d'intérêts bloquant déclaré pour {a.name} sur ce client : "
            f"{bc.get('note') or 'sans précision'}. Affectation refusée."
        )
    for k in cycle_keys or []:
        from app.planning import scope as sc

        sc.get_cycle(session, e, k)
    existing = session.scalars(
        select(PlanMember).where(PlanMember.engagement_id == e.id, PlanMember.auditor_id == auditor_id)
    ).first()
    if existing is not None:
        if existing.removed_at is None:
            raise ConflictError("Cet intervenant fait déjà partie de la mission.")
        existing.removed_at, existing.role, existing.cycle_keys = None, role, cycle_keys or []
        m = existing
    else:
        m = PlanMember(engagement_id=e.id, auditor_id=auditor_id, role=role, cycle_keys=cycle_keys or [])
        session.add(m)
    cm.touch_status(h)
    cm.record(session, e, "member", auditor_id, "add", None, {"name": a.name, "role": role}, author)
    session.commit()
    return m


def declare_independence(
    session: Session, e: AuditEngagement, member_id: str, by: str, note: str | None
) -> PlanMember:
    cm.ensure_editable(session, e)
    m: PlanMember = cm.get_row(session, PlanMember, member_id, e, "Membre")
    m.independence_declared_by = cm.clean(by, "Déclarant")
    m.independence_declared_at = cm.now()
    m.independence_note = note
    cm.record(session, e, "member", m.auditor_id, "declare_independence", None, {"by": by}, by)
    session.commit()
    return m


def set_member(
    session: Session,
    e: AuditEngagement,
    member_id: str,
    author: str,
    *,
    role: str | None = None,
    cycle_keys: list[str] | None = None,
) -> PlanMember:
    cm.ensure_editable(session, e)
    m: PlanMember = cm.get_row(session, PlanMember, member_id, e, "Membre")
    if role is not None:
        if role not in lib.ROLES:
            raise ValidationFailure("Rôle inconnu.")
        m.role = role
    if cycle_keys is not None:
        from app.planning import scope as sc

        for k in cycle_keys:
            sc.get_cycle(session, e, k)
        m.cycle_keys = cycle_keys
    cm.record(
        session, e, "member", m.auditor_id, "update", None, {"role": m.role, "cycles": m.cycle_keys}, author
    )
    session.commit()
    return m


def remove_member(session: Session, e: AuditEngagement, member_id: str, author: str) -> None:
    cm.ensure_editable(session, e)
    m: PlanMember = cm.get_row(session, PlanMember, member_id, e, "Membre")
    used = [
        t.id
        for t in tk.tasks(session, e, False)
        if m.auditor_id in {t.owner_id, t.reviewer_id} or m.auditor_id in (t.contributor_ids or [])
    ]
    if used:
        raise ConflictError(
            f"{len(used)} tâche(s) sont attribuées à cette personne : réaffectez-les d'abord."
        )
    m.removed_at = cm.now()
    cm.record(session, e, "member", m.auditor_id, "remove", None, None, author)
    session.commit()


# ---------- contrôle d'une affectation ----------


def _task_window(t: PlanTask) -> tuple[date, date] | None:
    return (t.start_date, t.end_date) if t.start_date and t.end_date else None


def skill_state(a: PlanAuditor, skill: str) -> str:
    """verified (vérifiée) > declared (déclarée) > unknown (inconnue : jamais présumée acquise)."""
    s = skill.strip().lower()
    if s in (a.verified_skills or []):
        return "verified"
    return "declared" if s in (a.skills or []) else "unknown"


def eligibility(
    a: PlanAuditor, t: PlanTask, rules: dict[str, Any]
) -> tuple[bool, bool, list[str]]:
    """Éligibilité AUTOMATIQUE (propositions) d'une personne pour un travail : (éligible, sous supervision, motifs).
    - compétence OBLIGATOIRE inconnue = jamais satisfaite (la compétence souhaitable n'est qu'une préférence) ;
    - niveau d'expérience minimal : « forbid » exclut ; « with_supervision » autorise si le travail est supervisé
      (revue requise). Une expérience inconnue n'est jamais présumée suffisante. Règles configurables (dossier)."""
    why: list[str] = []
    unmet = [s for s in (t.required_skills or []) if skill_state(a, s) == "unknown"]
    if unmet:
        why.append(f"{a.name} : compétence obligatoire non établie ({', '.join(unmet)}) ; une compétence inconnue n'est jamais présumée.")
    supervised = False
    if t.min_experience and lib.EXPERIENCE_RANK.get(a.experience, 0) < lib.EXPERIENCE_RANK.get(t.min_experience, 0):
        mode = (rules or {}).get("below_min_experience", "forbid")
        if mode == "with_supervision" and t.review_required:
            supervised = True
        else:
            why.append(
                f"{a.name} : expérience « {a.experience} » inférieure au niveau minimal « {t.min_experience} » du travail"
                + (" (supervision exigée par la règle, revue non requise sur ce travail)." if mode == "with_supervision" else " (règle : interdit).")
            )
    return (not why), supervised, why


def plan_window(rows: list[PlanTask], e: AuditEngagement, deadline: date | None) -> tuple[date, date] | None:
    """Période de référence de la capacité prévisionnelle : du début des travaux (ou de la clôture) à l'échéance de la
    mission. None si aucune échéance : la capacité n'est alors pas évaluable (dit, jamais présumée)."""
    if deadline is None:
        return None
    starts = [t.start_date for t in rows if t.start_date]
    start = min([e.date_to, *starts]) if starts else e.date_to
    return (start, deadline) if deadline >= start else None


def capacity_view(session: Session, e: AuditEngagement, owners: dict[str, str | None] | None = None) -> dict[str, Any]:
    """Charge totale estimée (réalisation + revue) comparée à la capacité disponible sur la période, par personne, même
    sans calendrier détaillé. Autres missions non connues : seules les indisponibilités déclarées réduisent la capacité."""
    rows = tk.tasks(session, e, False)
    h = cm.header(session, e)
    cal = tk.calendar(session, e)
    ratio = tk.review_ratio(h)
    win = plan_window(rows, e, h.deadline)
    out: list[dict[str, Any]] = []
    for m in members(session, e):
        a = session.get(PlanAuditor, m.auditor_id)
        if a is None:
            continue
        own = {t.id: (owners[t.id] if owners and t.id in owners else t.owner_id) for t in rows}
        exec_h = sum((t.hours or Decimal(0) for t in rows if own.get(t.id) == a.id), Decimal(0))
        rev_h = sum((((t.hours or Decimal(0)) * ratio) for t in rows if t.reviewer_id == a.id and t.review_required), Decimal(0))
        cap = sch.capacity(win[0], win[1], cal, tk.person_of(a)) if win else None
        out.append(
            {
                "auditor_id": a.id,
                "name": a.name,
                "exec_hours": str(exec_h),
                "review_hours": str(rev_h.quantize(Decimal("0.01"))),
                "total_hours": str((exec_h + rev_h).quantize(Decimal("0.01"))),
                "capacity_hours": None if cap is None else str(cap),
                "margin_hours": None if cap is None else str((cap - exec_h - rev_h).quantize(Decimal("0.01"))),
                "over_capacity": cap is not None and exec_h + rev_h > cap,
            }
        )
    return {
        "window": None if win is None else [win[0].isoformat(), win[1].isoformat()],
        "people": out,
        "note": "Capacité prévisionnelle : jours travaillés de la période moins les indisponibilités déclarées ; les autres "
        "missions ne sont pas connues. Une allocation prévisionnelle n'est pas une faisabilité calendaire confirmée."
        if win
        else "Aucune échéance de mission : capacité non évaluable (non présumée).",
    }


def check_assignment(
    session: Session, e: AuditEngagement, t: PlanTask, auditor_id: str, role: str = "owner"
) -> list[dict[str, str]]:
    """Contrôles d'une personne pour une tâche : 'blocking' (refus) ou 'warning'."""
    out_: list[dict[str, str]] = []
    mem = session.scalars(
        select(PlanMember).where(
            PlanMember.engagement_id == e.id,
            PlanMember.auditor_id == auditor_id,
            PlanMember.removed_at.is_(None),
        )
    ).first()
    a = session.get(PlanAuditor, auditor_id)
    if mem is None or a is None:
        return [
            {
                "severity": "blocking",
                "code": "not_member",
                "message": "Cette personne ne fait pas partie de la mission.",
            }
        ]
    if _blocking_conflict(a, e):
        out_.append(
            {
                "severity": "blocking",
                "code": "conflict_of_interest",
                "message": f"{a.name} : conflit d'intérêts bloquant déclaré sur ce client.",
            }
        )
    win = _task_window(t)
    cal = tk.calendar(session, e)
    person = tk.person_of(a)
    if role == "reviewer" and t.end_date:
        # la revue a lieu APRÈS la tâche : le réviseur doit être disponible au moins un jour travaillé dans les
        # trois jours qui suivent la fin (et non pendant l'exécution)
        if not sch.working_days(t.end_date, t.end_date + timedelta(days=3), cal, person):
            out_.append(
                {
                    "severity": "blocking",
                    "code": "unavailable",
                    "message": f"{a.name} est indisponible à la fin de la tâche (revue).",
                }
            )
        win = None
    if win:
        blocked = [
            d
            for d in sch.span_days(*win)
            if any(x <= d <= y for x, y in person.unavailable) and d.weekday() in cal.working_days
        ]
        if blocked:
            out_.append(
                {
                    "severity": "blocking",
                    "code": "unavailable",
                    "message": f"{a.name} est indisponible du {blocked[0]} au {blocked[-1]}.",
                }
            )
    if role == "owner" and t.required_skills:
        if not a.skills:
            out_.append(
                {
                    "severity": "warning",
                    "code": "skills_unknown",
                    "message": f"Compétences de {a.name} non renseignées : adéquation non vérifiable.",
                }
            )
        else:
            missing = [s for s in t.required_skills if s.lower() not in a.skills]
            if missing:
                out_.append(
                    {
                        "severity": "warning",
                        "code": "skills_missing",
                        "message": f"{a.name} : compétence(s) non déclarée(s) : {', '.join(missing)}.",
                    }
                )
    if role == "owner":
        rules = cm.settings(cm.header(session, e)).get("assignment_rules", {})
        _ok, _sup, why = eligibility(a, t, rules)
        for w in why:
            if "expérience" in w:
                out_.append({"severity": "warning", "code": "experience_below_min", "message": w})
        miss_d = [s for s in (t.desirable_skills or []) if skill_state(a, s) == "unknown"]
        if miss_d:
            out_.append({"severity": "warning", "code": "desirable_missing",
                         "message": f"{a.name} : compétence(s) souhaitable(s) non établie(s) : {', '.join(miss_d)}."})
    if mem.independence_declared_by is None:
        out_.append(
            {
                "severity": "warning",
                "code": "independence_not_declared",
                "message": f"Aucune déclaration d'indépendance enregistrée pour {a.name} (déclarative).",
            }
        )
    if role == "reviewer" and mem.role not in lib.SUPERVISORY_ROLES:
        out_.append(
            {
                "severity": "warning",
                "code": "reviewer_rank",
                "message": f"{a.name} n'a pas un rôle de supervision ({lib.ROLES.get(mem.role)}).",
            }
        )
    return out_


def assign(
    session: Session,
    e: AuditEngagement,
    tid: str,
    author: str,
    *,
    owner_id: str | None = None,
    contributor_ids: list[str] | None = None,
    reviewer_id: str | None = None,
    clear_owner: bool = False,
    clear_reviewer: bool = False,
) -> dict[str, Any]:
    h = cm.ensure_editable(session, e)
    t: PlanTask = cm.get_row(session, PlanTask, tid, e, "Tâche")
    new_owner = None if clear_owner else (owner_id if owner_id is not None else t.owner_id)
    new_rev = None if clear_reviewer else (reviewer_id if reviewer_id is not None else t.reviewer_id)
    new_contrib = contributor_ids if contributor_ids is not None else list(t.contributor_ids)
    if new_owner and new_owner == new_rev:
        raise ConflictError("Le réviseur ne peut pas être le responsable de la tâche.")
    if new_owner and new_owner in new_contrib:
        raise ConflictError(
            "Le responsable principal ne peut pas être aussi contributeur (responsabilité ambiguë)."
        )
    warnings: list[dict[str, str]] = []
    checks = [(new_owner, "owner")] + [(c, "contributor") for c in new_contrib] + [(new_rev, "reviewer")]
    for pid, role in checks:
        if not pid:
            continue
        for iss in check_assignment(session, e, t, pid, role):
            if iss["severity"] == "blocking":
                raise ConflictError(iss["message"], details=iss)
            warnings.append(iss)
    old = {"owner": t.owner_id, "reviewer": t.reviewer_id, "contributors": t.contributor_ids}
    t.owner_id, t.reviewer_id, t.contributor_ids = new_owner, new_rev, new_contrib
    cm.touch_status(h)
    cm.record(
        session,
        e,
        "assignment",
        tid,
        "assign",
        old,
        {"owner": new_owner, "reviewer": new_rev, "contributors": new_contrib},
        author,
    )
    session.commit()
    return {"task": tk.out(t), "warnings": warnings}


# ---------- tableau de charge ----------


def workload(session: Session, e: AuditEngagement) -> dict[str, Any]:
    rows = tk.tasks(session, e, False)
    h = cm.header(session, e)
    sched = tk.check(session, e)
    per = {p["person_id"]: p for p in sched["persons"]}
    people = []
    for m in members(session, e):
        a = session.get(PlanAuditor, m.auditor_id)
        assert a is not None
        mine = [t for t in rows if t.owner_id == a.id]
        row = per.get(
            a.id,
            {
                "planned_hours": "0.00",
                "available_hours": None,
                "remaining_hours": None,
                "overloaded": False,
                "overloaded_days": 0,
            },
        )
        people.append(
            {
                "auditor_id": a.id,
                "name": a.name,
                "role": m.role,
                "role_label": lib.ROLES.get(m.role),
                "cycles": m.cycle_keys,
                "tasks": [t.id for t in mine],
                "tasks_count": len(mine),
                "review_tasks": [t.id for t in rows if t.reviewer_id == a.id],
                "supervision_needed": [t.id for t in mine if t.review_required and not t.reviewer_id],
                "planned_hours": row["planned_hours"],
                "exec_hours": row.get("exec_hours", row["planned_hours"]),
                "review_hours": row.get("review_hours", "0.00"),
                "available_hours": row["available_hours"],
                "remaining_hours": row["remaining_hours"],
                "overloaded": row["overloaded"],
                "overloaded_days": row["overloaded_days"],
                "conflicts": [
                    i
                    for i in sched["issues"]
                    if i["ref"] in {a.id, *[t.id for t in mine]}
                    and i["code"] in {"overload", "owner_unavailable"}
                ],
            }
        )
    return {
        "people": people,
        "unassigned": [t.id for t in rows if not t.owner_id],
        "budget_hours": sched["budget_hours"],
        "deadline": h.deadline.isoformat() if h.deadline else None,
        "note": "Autres missions des intervenants non prises en compte (non disponibles dans FinPilot).",
    }


# ---------- proposition d'allocation ----------


def propose_allocation(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Affectations PROPOSÉES pour les tâches sans responsable. Contraintes obligatoires d'abord, préférences
    ensuite ; une simulation vérifie qu'aucune surcharge n'est créée. Explique l'impossibilité plutôt que d'imposer."""
    rows = tk.tasks(session, e, False)
    cal = tk.calendar(session, e)
    people = tk.team_people(session, e)
    h = cm.header(session, e)
    mems = {m.auditor_id: m for m in members(session, e)}
    auds = {i: session.get(PlanAuditor, i) for i in mems}
    owners: dict[str, str | None] = {t.id: t.owner_id for t in rows}
    rules = cm.settings(h).get("assignment_rules", {})
    ratio = tk.review_ratio(h)
    win = plan_window(rows, e, h.deadline)
    prio = {"high": 0, "medium": 1, "low": 2}
    todo = sorted([t for t in rows if not t.owner_id], key=lambda t: (prio.get(t.priority, 1), t.title))
    proposals: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for t in todo:
        cands: list[tuple[tuple[int, int, int, int, Decimal], str, list[str], bool]] = []
        reasons_rejected: list[str] = []
        for aid, a in auds.items():
            if a is None:
                continue
            issues = check_assignment(session, e, t, aid, "owner")
            blocking = [i for i in issues if i["severity"] == "blocking"]
            if blocking:
                reasons_rejected.append(blocking[0]["message"])
                continue
            ok_auto, supervised, why_not = eligibility(a, t, rules)
            if not ok_auto:
                reasons_rejected.extend(why_not)
                continue
            if win is not None:  # capacité prévisionnelle (tâches éventuellement non datées)
                cap = sch.capacity(win[0], win[1], cal, tk.person_of(a))
                mine = sum((x.hours or Decimal(0) for x in rows if owners.get(x.id) == aid), Decimal(0))
                rev = sum((((x.hours or Decimal(0)) * ratio) for x in rows if x.reviewer_id == aid and x.review_required), Decimal(0))
                if mine + rev + (t.hours or Decimal(0)) > cap:
                    reasons_rejected.append(
                        f"{a.name} : capacité prévisionnelle insuffisante ({mine + rev + (t.hours or Decimal(0))} h demandées, "
                        f"{cap} h disponibles du {win[0]} au {win[1]})."
                    )
                    continue
            sim = dict(owners)
            sim[t.id] = aid
            res = sch.check_schedule(tk.items_of(rows, sim), cal, people, h.deadline, e.date_from)
            if any(x["code"] == "overload" and x["ref"] == aid for x in res["issues"]):  # type: ignore[attr-defined]
                reasons_rejected.append(f"{a.name} serait en surcharge.")
                continue
            skill_hits = len([s for s in t.required_skills if s.lower() in a.skills])
            exp = lib.EXPERIENCE_RANK.get(a.experience, 0)
            load = sum((x.hours or Decimal(0) for x in rows if owners.get(x.id) == aid), Decimal(0))
            # préférences : plus de compétences, plus d'expérience (tâches prioritaires), moins de charge
            desirable = len([s for s in (t.desirable_skills or []) if skill_state(a, s) != "unknown"])
            verified = len([s for s in t.required_skills if skill_state(a, s) == "verified"])
            pref = (skill_hits, verified, desirable, exp if t.priority == "high" else 0, -load)
            why = []
            if t.required_skills:
                why.append(
                    f"{skill_hits}/{len(t.required_skills)} compétence(s) déclarée(s)"
                    if a.skills
                    else "compétences non renseignées (non vérifiable)"
                )
            why.append(f"expérience : {a.experience}")
            why.append(f"charge actuelle : {load} h")
            if any(i["severity"] == "warning" for i in issues):
                why.append(
                    "avertissements : "
                    + "; ".join(i["message"] for i in issues if i["severity"] == "warning")
                )
            if supervised:
                why.append("sous supervision (règle configurée : expérience inférieure au minimum du travail)")
            cands.append((pref, aid, why, supervised))
        if not cands:
            unresolved.append(
                {
                    "task_id": t.id,
                    "title": t.title,
                    "reasons": reasons_rejected or ["Aucun membre dans l'équipe."],
                }
            )
            continue
        names = {i: a.name for i, a in auds.items() if a is not None}
        cands.sort(key=lambda c: c[0], reverse=True)
        best = cands[0]
        owners[t.id] = best[1]
        proposals.append(
            {
                "task_id": t.id,
                "title": t.title,
                "owner_id": best[1],
                "owner_name": names.get(best[1], ""),
                "why": best[2],
                "supervised": best[3],
                "min_experience": t.min_experience,
                "feasibility": "calendar_confirmed" if (t.start_date and t.end_date) else "forecast",
                "alternatives": [names[c[1]] for c in cands[1:3] if c[1] in names],
            }
        )
    return {
        "proposals": proposals,
        "unresolved": unresolved,
        "capacity": capacity_view(session, e, owners),
        "rules": rules,
        "note": "Proposition à valider par le chef de mission. Allocation PRÉVISIONNELLE (capacité de la période) tant "
        "que les travaux ne sont pas datés ; la faisabilité calendaire n'est confirmée qu'après le calendrier. "
        "Compétences obligatoires inconnues : jamais présumées. " + INDEPENDENCE_NOTE,
    }


# ---------- affectation groupée des réviseurs ----------


def _role_rank(role: str) -> int:
    return lib.ROLE_RANK.get(role, 0)


def propose_reviewers(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Réviseurs PROPOSÉS pour les tâches à revue requise sans réviseur. Règles : (obligatoires) membre de la mission,
    rôle de supervision, différent du responsable et des contributeurs, sans conflit d'intérêts bloquant, disponible à la
    fin de la tâche, sans créer de surcharge (heures de revue incluses) ; (préférences) rôle de rang au moins égal à
    celui du responsable, puis le moins chargé, puis le rang le plus bas suffisant (on ménage l'associé)."""
    rows = tk.tasks(session, e, False)
    h = cm.header(session, e)
    cal = tk.calendar(session, e)
    people = tk.team_people(session, e)
    ratio = tk.review_ratio(h)
    mems = {m.auditor_id: m for m in members(session, e)}
    auds = {i: session.get(PlanAuditor, i) for i in mems}
    owners: dict[str, str | None] = {t.id: t.owner_id for t in rows}
    revs: dict[str, str | None] = {t.id: t.reviewer_id for t in rows}
    todo = [t for t in rows if t.review_required and not t.reviewer_id]
    todo.sort(
        key=lambda t: ({"high": 0, "medium": 1, "low": 2}.get(t.priority, 1), t.end_date or date.max, t.title)
    )
    base = sch.check_schedule(
        tk.items_of(rows, owners, revs), cal, people, h.deadline, e.date_from, review_ratio=ratio
    )
    load = {p["person_id"]: Decimal(p["review_hours"]) for p in base["persons"]}  # type: ignore[attr-defined]
    proposals: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for t in todo:
        owner_role = mems[t.owner_id].role if t.owner_id in mems else None
        need = _role_rank(owner_role) if owner_role else 0
        cands: list[tuple[tuple[int, Decimal, int], str, list[str]]] = []
        why_not: list[str] = []
        for aid, a in auds.items():
            if a is None:
                continue
            m = mems[aid]
            if aid == t.owner_id or aid in (t.contributor_ids or []):
                continue
            if m.role not in lib.SUPERVISORY_ROLES:
                why_not.append(f"{a.name} : rôle sans supervision ({lib.ROLES.get(m.role)}).")
                continue
            if _blocking_conflict(a, e):
                why_not.append(f"{a.name} : conflit d'intérêts bloquant.")
                continue
            if t.end_date:
                person = people[aid]
                window = sch.working_days(t.end_date, t.end_date + timedelta(days=3), cal, person)
                if not window:
                    why_not.append(f"{a.name} : indisponible à la fin de la tâche.")
                    continue
            sim = dict(revs)
            sim[t.id] = aid
            res = sch.check_schedule(
                tk.items_of(rows, owners, sim), cal, people, h.deadline, e.date_from, review_ratio=ratio
            )
            if any(x["code"] == "overload" and x["ref"] == aid for x in res["issues"]):  # type: ignore[attr-defined]
                why_not.append(f"{a.name} : serait en surcharge.")
                continue
            lower = _role_rank(m.role) < need
            cands.append(
                (
                    (int(lower), load.get(aid, Decimal(0)), _role_rank(m.role)),
                    aid,
                    [
                        f"rôle : {lib.ROLES.get(m.role)}",
                        *(
                            ["rang inférieur au responsable : à confirmer (aucun rang supérieur disponible)"]
                            if lower
                            else []
                        ),
                        f"heures de revue déjà prévues : {load.get(aid, Decimal(0)).quantize(Decimal('0.01'))} h",
                    ],
                )
            )
        if not cands:
            unresolved.append(
                {"task_id": t.id, "title": t.title, "reasons": why_not or ["Aucun membre dans l'équipe."]}
            )
            continue
        names = {i: a.name for i, a in auds.items() if a is not None}
        cands.sort(key=lambda c: c[0])
        best = cands[0]
        revs[t.id] = best[1]
        load[best[1]] = load.get(best[1], Decimal(0)) + (t.hours or Decimal(0)) * ratio
        proposals.append(
            {
                "task_id": t.id,
                "title": t.title,
                "reviewer_id": best[1],
                "reviewer_name": names.get(best[1], ""),
                "why": best[2],
                "review_hours": str(((t.hours or Decimal(0)) * ratio).quantize(Decimal("0.01"))),
            }
        )
    return {
        "proposals": proposals,
        "unresolved": unresolved,
        "review_ratio": str(ratio),
        "note": "Revue indépendante : le réviseur n'est ni le responsable ni un contributeur ; heures de revue = "
        f"{ratio * 100:.0f} % des heures de la tâche (hypothèse réglable). Proposition à valider.",
    }
