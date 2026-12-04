"""Moteur de calendrier DÉTERMINISTE : jours travaillés, charge, dépendances, conflits, faisabilité.

Fonctions pures (aucune base de données, aucun LLM). Les heures sont des Decimal ; la journée de travail est un
paramètre (pas de 8 h présumées) ; la durée calendaire n'est pas la charge de travail. Une charge planifiée est
répartie à parts égales sur les jours travaillés et disponibles de la tâche.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import ceil

ZERO = Decimal(0)
Q2 = Decimal("0.01")


@dataclass
class Calendar:
    hours_per_day: Decimal = Decimal(8)
    working_days: frozenset[int] = frozenset({0, 1, 2, 3, 4})
    holidays: frozenset[date] = frozenset()


@dataclass
class Person:
    id: str
    name: str = ""
    hours_per_day: Decimal | None = None
    working_days: frozenset[int] | None = None
    unavailable: list[tuple[date, date]] = field(default_factory=list)


@dataclass
class Item:
    id: str
    title: str = ""
    start: date | None = None
    end: date | None = None
    hours: Decimal | None = None
    owner: str | None = None
    depends_on: list[str] = field(default_factory=list)
    review_required: bool = False
    reviewer: str | None = None
    contributors: list[str] = field(default_factory=list)
    cancelled: bool = False


def is_working(d: date, cal: Calendar, person: Person | None = None) -> bool:
    days = person.working_days if person and person.working_days is not None else cal.working_days
    if d.weekday() not in days or d in cal.holidays:
        return False
    return not (person and any(a <= d <= b for a, b in person.unavailable))


def span_days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)] if end >= start else []


def working_days(start: date, end: date, cal: Calendar, person: Person | None = None) -> list[date]:
    return [d for d in span_days(start, end) if is_working(d, cal, person)]


def daily_capacity(cal: Calendar, person: Person | None) -> Decimal:
    return person.hours_per_day if person and person.hours_per_day is not None else cal.hours_per_day


def capacity(start: date, end: date, cal: Calendar, person: Person) -> Decimal:
    return daily_capacity(cal, person) * len(working_days(start, end, cal, person))


def find_cycle(items: list[Item]) -> list[str] | None:
    """Retourne un cycle de dépendances (liste d'identifiants) ou None. DFS itératif, sans récursion profonde."""
    graph = {i.id: [d for d in i.depends_on if d != i.id] for i in items}
    for i in items:
        if i.id in i.depends_on:
            return [i.id, i.id]
    state: dict[str, int] = {}
    for root in graph:
        if state.get(root):
            continue
        stack: list[tuple[str, int]] = [(root, 0)]
        path: list[str] = []
        while stack:
            node, idx = stack.pop()
            if idx == 0:
                if state.get(node) == 2:
                    continue
                state[node] = 1
                path.append(node)
            deps = graph.get(node, [])
            if idx < len(deps):
                stack.append((node, idx + 1))
                nxt = deps[idx]
                if nxt not in graph:
                    continue
                if state.get(nxt) == 1:
                    return path[path.index(nxt) :] + [nxt]
                if state.get(nxt) != 2:
                    stack.append((nxt, 0))
            else:
                state[node] = 2
                path.pop()
    return None


def _issue(code: str, severity: str, msg: str, ref: str | None = None) -> dict[str, str | None]:
    return {"code": code, "severity": severity, "message": msg, "ref": ref}


def check_schedule(
    items: list[Item],
    cal: Calendar,
    people: dict[str, Person],
    deadline: date | None,
    mission_start: date | None = None,
    review_ratio: Decimal = ZERO,
) -> dict[str, object]:
    """Contrôles de faisabilité et charge par personne. `review_ratio` : part des heures d'une tâche à revoir,
    imputée au RÉVISEUR sur les derniers jours travaillés de la tâche (hypothèse de travail, configurable). N'applique aucune correction : retourne des constats."""
    live = [i for i in items if not i.cancelled]
    ids = {i.id for i in live}
    issues: list[dict[str, str | None]] = []
    cyc = find_cycle(live)
    if cyc:
        issues.append(
            _issue("circular_dependency", "error", "Dépendance circulaire : " + " → ".join(cyc) + ".", cyc[0])
        )
    by_id = {i.id: i for i in live}
    load: dict[str, dict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    planned_hours: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for i in live:
        for dep in i.depends_on:
            if dep not in ids:
                issues.append(
                    _issue(
                        "dependency_missing", "error", f"« {i.title} » dépend d'une tâche inexistante.", i.id
                    )
                )
                continue
            p = by_id[dep]
            if p.end and i.start and i.start <= p.end:
                issues.append(
                    _issue(
                        "dependency_order",
                        "warning",
                        f"« {i.title} » commence avant la fin de « {p.title} » dont elle dépend.",
                        i.id,
                    )
                )
        if i.owner is None:
            issues.append(_issue("no_owner", "warning", f"Tâche sans responsable : {i.title}.", i.id))
        if i.start is None or i.end is None:
            issues.append(_issue("no_dates", "warning", f"Tâche sans dates : {i.title}.", i.id))
            continue
        if i.end < i.start:
            issues.append(
                _issue(
                    "dates_inconsistent", "error", f"Dates incohérentes (fin avant début) : {i.title}.", i.id
                )
            )
            continue
        if deadline and i.end > deadline:
            issues.append(
                _issue(
                    "after_deadline",
                    "error",
                    f"« {i.title} » se termine après l'échéance de la mission ({deadline}).",
                    i.id,
                )
            )
        if mission_start and i.start < mission_start:
            issues.append(
                _issue(
                    "before_start", "warning", f"« {i.title} » commence avant le début de la mission.", i.id
                )
            )
        if i.hours is None:
            issues.append(_issue("no_hours", "info", f"Budget horaire non renseigné : {i.title}.", i.id))
            continue
        person = people.get(i.owner) if i.owner else None
        days = working_days(i.start, i.end, cal, person) if person else working_days(i.start, i.end, cal)
        blocked = (
            [
                d
                for d in span_days(i.start, i.end)
                if any(a <= d <= b for a, b in person.unavailable)
                and d.weekday() in (person.working_days or cal.working_days)
                and d not in cal.holidays
            ]
            if person
            else []
        )
        if person and blocked:
            issues.append(
                _issue(
                    "owner_unavailable",
                    "error",
                    f"{person.name or person.id} est indisponible du {blocked[0]} au {blocked[-1]} "
                    f"(tâche « {i.title} »).",
                    i.id,
                )
            )
        if not days:
            if blocked:
                continue  # déjà signalé : le responsable est indisponible sur toute la période
            issues.append(
                _issue(
                    "no_working_day",
                    "error",
                    f"Aucun jour travaillé disponible pour « {i.title} » sur la période indiquée.",
                    i.id,
                )
            )
            continue
        if i.owner and person is None:
            issues.append(
                _issue("unknown_owner", "error", f"Responsable inconnu de l'équipe : {i.title}.", i.id)
            )
            continue
        share = i.hours / len(days)
        if i.owner:
            planned_hours[i.owner] += i.hours
            for d in days:
                load[i.owner][d] += share
    exec_hours = dict(planned_hours)
    review_hours: dict[str, Decimal] = defaultdict(lambda: ZERO)
    if review_ratio > 0:
        # La revue suit la fin de la tâche : elle occupe, jour travaillé après jour travaillé, la capacité LIBRE du
        # réviseur (premier créneau disponible). Si l'échéance (ou 60 jours) ne suffit pas, le reste est imputé au
        # dernier jour et la surcharge qui en résulte est signalée : on ne masque jamais un manque de capacité.
        for i in sorted(
            (x for x in live if x.review_required and x.reviewer in people),
            key=lambda x: (x.end or date.max, x.id),
        ):
            if not (i.hours and i.start and i.end and i.end >= i.start):
                continue
            rid = i.reviewer
            assert rid is not None
            rev = people[rid]
            cap = daily_capacity(cal, rev)
            remaining = i.hours * review_ratio
            horizon = max(deadline, i.end) if deadline else i.end + timedelta(days=60)
            d, last = i.end + timedelta(days=1), i.end
            while remaining > 0 and d <= horizon:
                if is_working(d, cal, rev):
                    last = d
                    free = cap - load[rid][d]
                    if free > 0:
                        put = min(remaining, free)
                        load[rid][d] += put
                        remaining -= put
                d += timedelta(days=1)
            if remaining > 0:
                load[rid][last] += remaining
            review_hours[rid] += i.hours * review_ratio
            planned_hours[rid] += i.hours * review_ratio
    person_rows = []
    for pid, per in people.items():
        days_load = load.get(pid, {})
        cap_day = daily_capacity(cal, per)
        over = {d: h for d, h in days_load.items() if h > cap_day}
        if over:
            worst = max(over, key=lambda d: over[d])
            issues.append(
                _issue(
                    "overload",
                    "error",
                    f"Surcharge de {per.name or pid} : {over[worst].quantize(Q2, ROUND_HALF_UP)} h le "
                    f"{worst} pour {cap_day} h disponibles ({len(over)} jour(s) concerné(s)).",
                    pid,
                )
                | {"from": min(over).isoformat(), "to": max(over).isoformat()}
            )
        total = planned_hours.get(pid, ZERO)
        avail = None
        if live:
            dates = [d for i in live for d in (i.start, i.end) if d]
            if dates:
                avail = capacity(min(dates), max(dates), cal, per)
        person_rows.append(
            {
                "person_id": pid,
                "name": per.name,
                "planned_hours": str(total.quantize(Q2, ROUND_HALF_UP)),
                "exec_hours": str(exec_hours.get(pid, ZERO).quantize(Q2, ROUND_HALF_UP)),
                "review_hours": str(review_hours.get(pid, ZERO).quantize(Q2, ROUND_HALF_UP)),
                "available_hours": None if avail is None else str(avail.quantize(Q2, ROUND_HALF_UP)),
                "remaining_hours": None
                if avail is None
                else str((avail - total).quantize(Q2, ROUND_HALF_UP)),
                "overloaded_days": len(over),
                "overloaded": bool(over),
                "tasks": [i.id for i in live if i.owner == pid],
            }
        )
    budget = sum((i.hours for i in live if i.hours is not None), ZERO)
    return {
        "issues": issues,
        "persons": person_rows,
        "budget_hours": str(budget.quantize(Q2, ROUND_HALF_UP)),
        "tasks_without_hours": [i.id for i in live if i.hours is None],
        "tasks_without_owner": [i.id for i in live if i.owner is None],
        "feasible": not any(x["severity"] == "error" for x in issues),
        "note": "Charge répartie à parts égales sur les jours travaillés de chaque tâche ; "
        "durée calendaire et charge de travail sont distinguées.",
    }


def propose_dates(
    items: list[Item],
    cal: Calendar,
    people: dict[str, Person],
    start: date,
    deadline: date | None,
    include_dated: bool = True,
) -> dict[str, object]:
    """Propose des dates (jamais appliquées d'office) : ordre topologique, un responsable ne travaille que sur une
    tâche à la fois, durée = ⌈heures / capacité journalière⌉ jours travaillés. Retourne une explication si le
    calendrier est impossible plutôt qu'un planning irréalisable."""
    live = [i for i in items if not i.cancelled]
    cyc = find_cycle(live)
    if cyc:
        return {"feasible": False, "proposals": [], "reasons": ["Dépendance circulaire : " + " → ".join(cyc)]}
    missing = [i.title for i in live if i.hours is None]
    if missing:
        return {
            "feasible": False,
            "proposals": [],
            "reasons": [f"Budget horaire manquant pour {len(missing)} tâche(s) : calendrier non proposé."],
        }
    order: list[Item] = []
    placed: set[str] = set()
    pending = list(live)
    # priorité : tâches au démarrage le plus tardif possible (chemin critique) en premier ; à égalité, dates puis titre.
    # Règle classique d'ordonnancement sous contrainte de ressources, déterministe.
    cp = critical_path(live, cal, people)
    latest = {r["id"]: r["latest_start"] for r in cp["tasks"]} if cp.get("feasible") else {}  # type: ignore[attr-defined]
    while pending:
        ready = [
            i for i in pending if all(d in placed or d not in {x.id for x in live} for d in i.depends_on)
        ]
        if not ready:
            return {"feasible": False, "proposals": [], "reasons": ["Dépendances non résolubles."]}
        ready.sort(key=lambda i: (latest.get(i.id, 0), i.start or date.max, i.title, i.id))
        nxt = ready[0]
        order.append(nxt)
        placed.add(nxt.id)
        pending.remove(nxt)
    free_from: dict[str, date] = {}
    end_of: dict[str, date] = {}
    out: list[dict[str, str]] = []
    reasons: list[str] = []

    def next_work(d: date, per: Person | None) -> date | None:
        for _ in range(800):
            if is_working(d, cal, per):
                return d
            d += timedelta(days=1)
        return None

    for it in order:
        if (
            not include_dated and it.start and it.end
        ):  # tâche déjà datée : conservée (ancrage), jamais déplacée
            end_of[it.id] = it.end
            if it.owner:
                free_from[it.owner] = max(free_from.get(it.owner, it.end), it.end + timedelta(days=1))
            continue
        per = people.get(it.owner) if it.owner else None
        cap = daily_capacity(cal, per)
        begin = start
        for dep in it.depends_on:
            if dep in end_of:
                begin = max(begin, end_of[dep] + timedelta(days=1))
        if it.owner and it.owner in free_from:
            begin = max(begin, free_from[it.owner])
        need = max(1, ceil((it.hours or ZERO) / cap))
        first: date | None = None
        last = begin
        for _attempt in range(200):
            # la tâche occupe une fenêtre CONTIGUË : si une absence du responsable tombe dans la fenêtre, on repart
            # après l'absence (cohérent avec le contrôle `owner_unavailable` du calendrier)
            first = next_work(begin, per)
            if first is None:
                break
            d, count, last, restart = first, 0, first, None
            while count < need and (d - first).days <= 800:
                if is_working(d, cal, per):
                    count += 1
                    last = d
                elif per and any(x <= d <= y for x, y in per.unavailable) and d.weekday() in (
                    per.working_days if per.working_days is not None else cal.working_days
                ) and d not in cal.holidays:
                    restart = d + timedelta(days=1)
                    break
                d += timedelta(days=1)
            if restart is None:
                break
            begin = restart
        else:
            first = None
        if first is None:
            reasons.append(f"Aucun jour disponible pour « {it.title} ».")
            continue
        end_of[it.id] = last
        if it.owner:
            free_from[it.owner] = last + timedelta(days=1)
        if deadline and last > deadline:
            reasons.append(f"« {it.title} » se terminerait le {last}, après l'échéance du {deadline}.")
        out.append(
            {
                "task_id": it.id,
                "title": it.title,
                "start": first.isoformat(),
                "end": last.isoformat(),
                "working_days": str(need),
            }
        )
    return {
        "feasible": not reasons,
        "proposals": out,
        "reasons": reasons,
        "note": "Dates proposées à titre indicatif ; les tâches validées ne sont jamais déplacées d'office.",
    }


def _duration(i: Item, cal: Calendar, people: dict[str, Person]) -> int:
    per = people.get(i.owner) if i.owner else None
    if i.hours is not None and i.hours > 0:
        return max(1, ceil(i.hours / daily_capacity(cal, per)))
    if i.start and i.end:
        return max(1, len(working_days(i.start, i.end, cal, per)))
    return 1


def critical_path(items: list[Item], cal: Calendar, people: dict[str, Person]) -> dict[str, object]:
    """Chemin critique fondé UNIQUEMENT sur les dépendances et les durées (jours travaillés), sans contrainte de
    ressource ni date fixe. Marge totale = latest start − earliest start. Les écarts entre ce calendrier idéal et les
    dates réelles (ressources, dates fixées) sont exposés séparément (`delay_days`). Retourne une explication, jamais un
    résultat approximatif, si les données ne permettent pas le calcul (dépendance circulaire)."""
    live = [i for i in items if not i.cancelled]
    cyc = find_cycle(live)
    if cyc:
        return {"feasible": False, "reason": "Dépendance circulaire : " + " → ".join(cyc), "tasks": []}
    if not live:
        return {"feasible": True, "tasks": [], "critical": [], "project_working_days": 0}
    ids = {i.id for i in live}
    dur = {i.id: _duration(i, cal, people) for i in live}
    preds = {i.id: [d for d in i.depends_on if d in ids] for i in live}
    succs: dict[str, list[str]] = defaultdict(list)
    for i in live:
        for d in preds[i.id]:
            succs[d].append(i.id)
    order: list[str] = []
    done: set[str] = set()
    pending = sorted(ids)
    while pending:
        ready = [p for p in pending if all(d in done for d in preds[p])]
        order.append(ready[0])
        done.add(ready[0])
        pending.remove(ready[0])
    es: dict[str, int] = {}
    for t in order:
        es[t] = max((es[d] + dur[d] for d in preds[t]), default=0)
    total = max(es[t] + dur[t] for t in order)
    lf: dict[str, int] = {}
    for t in reversed(order):
        lf[t] = min((lf[s] - dur[s] for s in succs[t]), default=total)
    dated = [i.start for i in live if i.start]
    origin = min(dated) if dated else None
    rows = []
    by_id = {i.id: i for i in live}
    for t in order:
        ls = lf[t] - dur[t]
        row: dict[str, object] = {
            "id": t,
            "title": by_id[t].title,
            "duration_days": dur[t],
            "earliest_start": es[t],
            "latest_start": ls,
            "float_days": ls - es[t],
            "critical": ls == es[t],
            "predecessors": preds[t],
        }
        s = by_id[t].start
        if origin and s:
            sched = len(working_days(origin, s - timedelta(days=1), cal)) if s > origin else 0
            row["scheduled_offset"] = sched
            row["delay_days"] = max(0, sched - es[t])  # retard par rapport au calendrier idéal : ressources / dates fixes
        rows.append(row)
    crit = [r["id"] for r in rows if r["critical"]]
    return {
        "feasible": True,
        "project_working_days": total,
        "tasks": rows,
        "critical": crit,
        "note": "Chemin critique fondé sur les dépendances et les durées seules. `delay_days` mesure le décalage des dates "
        "réelles par rapport à ce calendrier idéal (contraintes de ressources, dates fixées) : ce n'est pas un chemin "
        "critique au sens des ressources.",
    }
