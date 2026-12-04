"""Replanification locale après l'indisponibilité d'un intervenant : solutions de réaffectation et de décalage,
conflits irrésolubles. LECTURE SEULE : rien n'est modifié ; les travaux confirmés sont préservés (aucune proposition
ne les déplace) sauf autorisation explicite (`allow_confirmed`). Chaque proposition est vérifiée avec les mêmes
contrôles que le calendrier (dépendances, charge, échéance, compétences déclarées)."""

from datetime import date, timedelta
from math import ceil
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor
from app.planning import common as cm
from app.planning import scheduler as sch
from app.planning import tasks as tk
from app.planning import team as tm


def _errors(res: dict[str, Any]) -> set[tuple[str, str | None]]:
    return {(i["code"], i.get("ref")) for i in res["issues"] if i["severity"] == "error"}


def replan_unavailability(
    session: Session, e: AuditEngagement, auditor_id: str, start: date, end: date, allow_confirmed: bool = False
) -> dict[str, Any]:
    a = session.get(PlanAuditor, auditor_id)
    if a is None:
        raise NotFoundError("Intervenant introuvable.")
    cal = tk.calendar(session, e)
    h = cm.header(session, e)
    rows = tk.tasks(session, e, False)
    by_id = {t.id: t for t in rows}
    people = tk.team_people(session, e)
    # l'indisponibilité simulée s'ajoute à celles déjà déclarées
    sim_people = dict(people)
    if auditor_id in sim_people:
        p = sim_people[auditor_id]
        sim_people[auditor_id] = sch.Person(p.id, p.name, p.hours_per_day, p.working_days, [*p.unavailable, (start, end)])
    base_errors = _errors(sch.check_schedule(tk.items_of(rows), cal, sim_people, h.deadline, e.date_from, tk.review_ratio(h)))
    hit = [
        t
        for t in rows
        if auditor_id in ({t.owner_id} | set(t.contributor_ids or []))
        and t.start_date
        and t.end_date
        and t.start_date <= end
        and t.end_date >= start
        and sch.working_days(max(t.start_date, start), min(t.end_date, end), cal)
    ]
    out: list[dict[str, Any]] = []
    moved_all: dict[str, tuple[date, date]] = {}  # décalages déjà proposés : cumulatifs (jamais deux tâches au même créneau)
    for t in hit:
        entry: dict[str, Any] = {
            "id": t.id,
            "title": t.title,
            "start": t.start_date.isoformat() if t.start_date else None,
            "end": t.end_date.isoformat() if t.end_date else None,
            "confirmed": t.status == "confirmed",
            "role": "owner" if t.owner_id == auditor_id else "contributor",
            "reassignments": [],
            "shift": None,
            "reasons": [],
        }
        if t.status == "confirmed" and not allow_confirmed:
            entry.update(action="needs_authorization", reasons=["Travail confirmé : préservé tant que son déplacement n'est pas autorisé explicitement."])
            out.append(entry)
            continue
        # 1) réaffectation (propriétaire uniquement) : contrôles d'affectation + absence de nouveaux conflits
        if t.owner_id == auditor_id:
            for m in tm.members(session, e):
                if m.auditor_id == auditor_id:
                    continue
                issues = tm.check_assignment(session, e, t, m.auditor_id, "owner")
                if any(i["severity"] == "blocking" for i in issues):
                    continue
                cand = session.get(PlanAuditor, m.auditor_id)
                if cand is not None:
                    ok_auto, supervised, why_not = tm.eligibility(cand, t, cm.settings(h).get("assignment_rules", {}))
                    if not ok_auto:  # jamais proposé : compétence obligatoire inconnue ou expérience insuffisante
                        entry.setdefault("excluded", []).extend(why_not)
                        continue
                owners = {x.id: (m.auditor_id if x.id == t.id else x.owner_id) for x in rows}
                res = sch.check_schedule(tk.items_of(rows, owners), cal, sim_people, h.deadline, e.date_from, tk.review_ratio(h))
                if _errors(res) - base_errors:
                    continue
                other = session.get(PlanAuditor, m.auditor_id)
                entry["reassignments"].append(
                    {
                        "auditor_id": m.auditor_id,
                        "name": other.name if other else m.auditor_id,
                        "warnings": [i["message"] for i in issues],
                        "skills_verified": cand is not None
                        and all(tm.skill_state(cand, sk) == "verified" for sk in t.required_skills),
                        "supervised": cand is not None
                        and tm.eligibility(cand, t, cm.settings(h).get("assignment_rules", {}))[1],
                    }
                )
            entry["reassignments"].sort(key=lambda r: (len(r["warnings"]), r["name"]))
        # 2) décalage : après l'indisponibilité, dépendances respectées, mêmes contrôles
        per = sim_people.get(auditor_id)
        cap = sch.daily_capacity(cal, per)
        t_start, t_end = t.start_date, t.end_date
        assert t_start is not None and t_end is not None  # `hit` ne contient que des tâches datées
        need = (
            max(1, ceil(t.hours / cap)) if t.hours else max(1, len(sch.working_days(t_start, t_end, cal, per)))
        )
        begin = max(t_start, end + timedelta(days=1))
        for d in t.depends_on:
            dep = by_id.get(d)
            dep_end = moved_all[d][1] if d in moved_all else (dep.end_date if dep else None)
            if dep_end:
                begin = max(begin, dep_end + timedelta(days=1))

        def window_from(b0: date, per: sch.Person | None = per, need: int = need) -> tuple[date, date]:
            d0, n, last = b0, 0, b0
            for _ in range(800):
                if sch.is_working(d0, cal, per):
                    n += 1
                    last = d0
                    if n == need:
                        break
                d0 += timedelta(days=1)
            first = next((x for x in sch.span_days(b0, last) if sch.is_working(x, cal, per)), b0)
            return first, last

        # recherche du premier créneau SANS nouveau conflit, en tenant compte des décalages déjà proposés (cumulatif)
        first, last = window_from(begin)
        new_errors: list[str] = []
        for _try in range(60):
            first, last = window_from(begin)
            trial = {**moved_all, t.id: (first, last)}
            items = tk.items_of(rows)
            for it in items:
                if it.id in trial:
                    it.start, it.end = trial[it.id]
            res = sch.check_schedule(items, cal, sim_people, h.deadline, e.date_from, tk.review_ratio(h))
            new_errors = sorted(f"{c}:{r}" for c, r in (_errors(res) - base_errors))
            if not new_errors:
                break
            begin = first + timedelta(days=1)
        succ = [x for x in rows if t.id in x.depends_on and x.start_date and x.start_date <= last]
        if not new_errors:
            moved_all[t.id] = (first, last)
        entry["shift"] = {
            "start": first.isoformat(),
            "end": last.isoformat(),
            "successors_to_shift": [{"id": x.id, "title": x.title} for x in succ],
            "new_conflicts": new_errors,
            "feasible": not new_errors,
        }
        if new_errors:
            entry["reasons"].append("Le décalage créerait : " + ", ".join(new_errors) + ".")
        if succ:
            entry["reasons"].append(f"{len(succ)} tâche(s) successeur(s) à décaler à leur tour.")
        if entry["reassignments"]:
            entry["action"] = "reassign"
        elif entry["shift"]["feasible"]:
            entry["action"] = "shift"
        else:
            entry["action"] = "impossible"
            entry["reasons"].append("Aucune réaffectation faisable et décalage incompatible avec l'échéance ou la charge.")
        out.append(entry)
    summary = {k: sum(1 for x in out if x["action"] == k) for k in ("reassign", "shift", "impossible", "needs_authorization")}
    return {
        "auditor": a.name,
        "period": [start.isoformat(), end.isoformat()],
        "tasks": out,
        "summary": summary,
        "feasible": summary["impossible"] == 0,
        "deadline": h.deadline.isoformat() if h.deadline else None,
        "note": "Proposition en lecture seule : rien n'est modifié. Les travaux confirmés sont préservés ; les "
        "compétences non renseignées ne sont jamais présumées acquises (signalées).",
    }
