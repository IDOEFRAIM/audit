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
        gaps, _ = tk.assertion_gaps(list(o.assertions or []), tasks_of)
        if gaps:  # un lien technique ne prouve pas la couverture : une assertion reste sans travail
            return "partial"
        return "shared" if any(len(t.objective_ids or []) > 1 for t in tasks_of) else "covered"
    return "uncovered" if program_exists else "no_program"


def link_qualification(o: PlanObjective, t: PlanTask) -> dict[str, Any]:
    """Pourquoi (et jusqu'où) ce travail répond à cet objectif : assertions réellement traitées par le modèle du
    travail, documents nécessaires et limites. Déterministe, fondé sur la bibliothèque ; pas un jugement d'efficacité."""
    covered = tk.task_assertions(t)
    mine = set(o.assertions or [])
    if covered is None:
        just = "Travail saisi manuellement : le rattachement est celui du professionnel, non vérifié par le logiciel."
        hit: list[str] = []
    else:
        hit = sorted(mine & covered)
        just = (
            "Le modèle de travail traite : " + ", ".join(lib.ASSERTIONS[a] for a in sorted(covered)) + ". "
            "Assertions de l'objectif réellement traitées : "
            + (", ".join(lib.ASSERTIONS[a] for a in hit) if hit else "aucune")
            + "."
        )
    limits: list[str] = []
    if covered is not None and len(covered) >= 4:
        limits.append(
            f"Couverture large : un seul travail pour {len(covered)} assertions ; détailler les tests (étendue, "
            "échantillon) avant de s'y fier."
        )
    if covered is not None and mine - covered:
        limits.append(
            "Assertions de l'objectif non traitées par ce travail : "
            + ", ".join(lib.ASSERTIONS[a] for a in sorted(mine - covered))
            + "."
        )
    if t.hours_basis == "hypothesis":
        limits.append("Heures = hypothèse non confirmée ; l'étendue des tests n'est pas définie.")
    docs = list(t.documents or []) or [
        title for _k, title, cyc, _r in lib.DOC_CHECKLIST if cyc is not None and cyc in (t.cycle_keys or [])
    ]
    if not docs:
        limits.append("Aucun document nécessaire identifié pour ce travail (voir la checklist documentaire).")
    return {"justification": just, "assertions_covered": hit, "documents": docs, "limits": limits}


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
        "partial": 0,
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
            gaps, unverifiable = tk.assertion_gaps(list(o.assertions or []), ts) if ts else ([], [])
            c_objs.append(
                {
                    "assertion_gaps": gaps,
                    "assertions_unverifiable": unverifiable,
                    "links": [{"task_id": t.id, "task": t.title, **link_qualification(o, t)} for t in ts],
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
            "excluded_cycle_risks": len(excluded_cycle_risks(session, e)),
            "excluded_cycle_risks_to_decide": sum(
                1 for x in excluded_cycle_risks(session, e) if x["needs_decision"]
            ),
        },
        "excluded_cycle_risks": excluded_cycle_risks(session, e),
        "states": {
            "covered": "Couvert",
            "shared": "Couvert (travail partagé)",
            "partial": "Partiellement couvert (assertion sans travail)",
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


# ---------- risques rattachés à un cycle exclu ----------

EXCLUDED_DECISIONS = {
    "reintegrate": "Réintégrer le cycle au périmètre",
    "transversal": "Répondre par un travail transversal",
    "justified": "Maintenir l'exclusion, avec justification",
}


def _excluded_keys(session: Session, e: AuditEngagement) -> set[str]:
    return {c.key for c in sc.cycles(session, e) if c.status in {"excluded", "not_applicable"}}


def excluded_cycle_risks(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Risques non rejetés rattachés à un cycle exclu ou non applicable, avec la décision documentée éventuelle.
    Un risque IMPORTANT (significatif ou inhérent élevé) sans décision bloque la validation ; jamais supprimé."""
    ex = _excluded_keys(session, e)
    decisions: dict[str, Any] = cm.settings(cm.header(session, e)).get("excluded_risk_decisions") or {}
    labels = {c.key: c.label for c in sc.cycles(session, e)}
    out = []
    for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)):
        if r.status == "rejected" or r.cycle_key not in ex:
            continue
        important = bool(r.significant or r.inherent_level == "high")
        d = decisions.get(r.id)
        out.append(
            {
                "id": r.id,
                "title": r.title,
                "cycle_key": r.cycle_key,
                "cycle_label": labels.get(r.cycle_key or "", r.cycle_key),
                "important": important,
                "inherent_level": r.inherent_level,
                "significant": r.significant,
                "decision": d,
                "needs_decision": important and d is None,
            }
        )
    return out


def decide_excluded_risk(
    session: Session,
    e: AuditEngagement,
    rid: str,
    kind: str,
    note: str,
    author: str,
    task_id: str | None = None,
) -> dict[str, Any]:
    """Décision du professionnel sur un risque d'un cycle exclu : réintégrer, répondre par un travail transversal ou
    maintenir l'exclusion avec justification. Rien n'est supprimé ; chaque décision est tracée."""
    from app.core.errors import ValidationFailure

    h = cm.ensure_editable(session, e)
    if kind not in EXCLUDED_DECISIONS:
        raise ValidationFailure("Décision inconnue (réintégrer, travail transversal ou justification).")
    r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
    if r.cycle_key not in _excluded_keys(session, e):
        raise ValidationFailure("Ce risque n'appartient pas à un cycle exclu.")
    why = cm.clean(note, "Justification", 10)
    cm.clean(author, "Auteur")
    if kind == "reintegrate":
        cyc = sc.get_cycle(session, e, r.cycle_key or "")
        sc.set_cycle(session, e, cyc.key, author, status="included", justification=why)
    elif kind == "transversal":
        if not task_id:
            raise ValidationFailure(
                "Indiquez le travail transversal (tâche sans cycle) qui répond à ce risque."
            )
        t: PlanTask = cm.get_row(session, PlanTask, task_id, e, "Travail")
        if t.cycle_keys:
            raise ValidationFailure("Le travail doit être transversal (aucun cycle rattaché).")
        t.risk_ids = sorted(set(t.risk_ids or []) | {r.id})
    h = cm.header(session, e)
    st = dict(h.settings or {})
    dec = dict(st.get("excluded_risk_decisions") or {})
    dec[r.id] = {"kind": kind, "note": why, "by": author, "at": cm.now().isoformat(), "task_id": task_id}
    st["excluded_risk_decisions"] = dec
    h.settings = st
    cm.touch_status(h)
    cm.record(session, e, "risk", r.id, "excluded_cycle_decision", None, dec[r.id], author, justification=why)
    session.commit()
    result: dict[str, Any] = dec[r.id]
    return result
