"""LOT C — vues transversales : selection des controles a tester, tableau de bord, resume par controle (matrice), propositions
d'actualisation du risque, contrats de preparation des lots D et E.

Aucune modification de `plan_risk`, aucun calcul de risque residuel, aucun score : les propositions sont des enregistrements que
l'auditeur applique (ou non) par les mecanismes existants de decision et de revision de la planification."""

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import assess, ctest, qci
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnSystem
from app.persistence.lotc_models import IcAssessment, IcPopulation, IcRiskProposal, IcTest
from app.persistence.models import AuditControl, AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm

LEVELS = {"low", "moderate", "high"}
IT_NOTE = "Une dépendance informatique non évaluée est visible ; elle ne constitue pas automatiquement une déficience (appréciation informatique : lot E)."


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def latest(session: Session, e: AuditEngagement, control_id: str, kind: str) -> dict[str, Any] | None:
    rows = assess.listing(session, e, control_id, kind)
    return rows[-1] if rows else None


def control_summary(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    """Resume pour la matrice : aucun calcul, aucune agregation d'efficacite (dernieres appreciations + tests, avec leur actualite)."""
    out: dict[str, Any] = {}
    for k, init in (
        ("design", "not_assessed"),
        ("implementation", "not_verified"),
        ("functioning", "not_assessed"),
    ):
        a = latest(session, e, control_id, k)
        out[k] = {"result": a["result"] if a else init, "label": a["result_label"] if a else assess.RESULTS[k][init], "id": a["id"] if a else None, "review": a["effective_review_label"] if a else None,
                  "stale": bool(a and a["stale"]["stale"]), "period": [a["period_from"], a["period_to"]] if a else None, "count": len(assess.listing(session, e, control_id, k))}  # fmt: skip
    tests = ctest.listing(session, e, control_id)
    out["tests"] = [{"id": t["id"], "title": t["title"], "conclusion": t["conclusion"], "conclusion_label": t["conclusion_label"], "work_state": t["work_state_label"], "period": [t["period_from"], t["period_to"]], "scope": t["scope"],
                     "control_version": t["control_version"], "exceptions": t["stats"]["exception_results"], "selected": t["stats"]["selected"], "stale": t["stale"]["stale"], "incomplete": t["incomplete"]} for t in tests]  # fmt: skip
    out["stale_any"] = any(t["stale"] for t in out["tests"]) or any(
        out[k]["stale"] for k in ("design", "implementation", "functioning")
    )
    out["note"] = (
        "Résumé d'information : aucune appréciation globale n'est déduite des tests ni des appréciations."
    )
    return out


def selection(session: Session, e: AuditEngagement, include_all: bool = False) -> dict[str, Any]:
    ready = {p["control_id"]: p for p in qci.lot_c_readiness(session, e)["proposals"]}
    names = {s.id: s.name for s in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))}
    out = []
    for c in session.scalars(
        select(IcControl)
        .where(
            IcControl.engagement_id == e.id,
            IcControl.removed_at.is_(None),
            IcControl.identification_status == "identified",
        )
        .order_by(IcControl.created_at)
    ):
        p = ready.get(c.id)
        if not p and not include_all:
            continue
        tests = ctest.listing(session, e, c.id)
        it = bool(c.system_ids) or c.execution_mode in {"automatic", "system_dependent"}
        summ = control_summary(session, e, c.id)
        out.append({
            "control_id": c.id, "title": c.title, "version": c.version, "risks": p["risks"] if p else [], "objectives": p["objectives"] if p else [], "qci": p["questions"] if p else [], "contradictions": p["contradictions"] if p else [],
            "frequency": c.frequency or "Inconnue", "owner_known": bool(c.actor_ids), "expected_documents": c.expected_documents, "missing": p["missing"] if p else [], "qci_justification": p["justification"] if p else None,
            "design": summ["design"], "implementation": summ["implementation"], "tests": [{"id": t["id"], "title": t["title"], "state": t["work_state_label"], "decision": t["decision_label"], "conclusion": t["conclusion_label"]} for t in tests],
            "it_dependency": {"present": it, "systems": [names.get(s, s) for s in c.system_ids], "mode": c.execution_mode, "evaluated": False, "note": IT_NOTE} if it else None,
            "decision": p["decision"] if p else None, "stale": summ["stale_any"],
        })  # fmt: skip
    return {
        "controls": out,
        "count": len(out),
        "decisions": ctest.DECISIONS,
        "note": "Aucun contrôle n'est sélectionné automatiquement et aucun degré de confiance n'est déterminé : l'auditeur retient, reporte, écarte, demande des informations ou choisit une autre démarche.",
    }


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    tests = ctest.listing(session, e)
    ass = assess.listing(session, e)
    exc = ctest.exceptions_of(session, e)
    pops = session.scalars(
        select(IcPopulation).where(IcPopulation.engagement_id == e.id, IcPopulation.removed_at.is_(None))
    ).all()
    return {
        "tests": {"total": len(tests), "by_state": dict(Counter(t["work_state"] for t in tests)), "by_conclusion": dict(Counter(t["conclusion"] for t in tests)), "to_review": sum(1 for t in tests if t["work_state"] == "submitted"),
                  "to_fix": sum(1 for t in tests if t["work_state"] == "to_fix"), "incomplete": sum(1 for t in tests if t["incomplete"] or (t["stats"]["selected"] and t["stats"]["unconcluded_results"])), "stale": sum(1 for t in tests if t["stale"]["stale"])},
        "assessments": {k: dict(Counter(a["result"] for a in ass if a["kind"] == k)) for k in assess.RESULTS}, "assessments_stale": sum(1 for a in ass if a["stale"]["stale"]),
        "exceptions": {"total": len(exc), "by_decision": dict(Counter(x.decision for x in exc))},
        "populations": {"total": len(pops), "unverified": sum(1 for p in pops if p.verification_state == "unverified"), "verified": sum(1 for p in pops if p.verification_state == "verified")},
        "risk_proposals": len(list_proposals(session, e)),
        "reading_note": "Ces compteurs décrivent l'avancement des travaux ; aucun score d'efficacité du contrôle interne n'est calculé.",
    }  # fmt: skip


# ------------------------------------------------------------------ propositions d'actualisation du risque (D10)
def proposal_out(session: Session, p: IcRiskProposal) -> dict[str, Any]:
    r = session.get(PlanRisk, p.risk_id)
    return {"id": p.id, "risk_id": p.risk_id, "risk_title": r.title if r else None, "prior_level": p.prior_level, "current_level": r.control_level if r else None, "proposed_level": p.proposed_level, "justification": p.justification,
            "control_ids": p.control_ids, "test_ids": p.test_ids, "assessment_ids": p.assessment_ids, "evidence_ids": p.evidence_ids, "limits": p.limits, "planning_impact": p.planning_impact, "status": p.status,
            "applied_in_planning": bool(r and r.control_level == (p.retained_level or p.proposed_level)), "retained_level": p.retained_level, "decision_note": p.decision_note, "decided_by": p.decided_by, "decided_at": _iso(p.decided_at),
            "history": p.history, "created_by": p.created_by,
            "note": "Proposition : aucune modification automatique de plan_risk.control_level, aucun calcul de risque résiduel ni de risque de non-détection. La mise à jour passe par les mécanismes de décision et de révision de la planification."}  # fmt: skip


def list_proposals(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [
        proposal_out(session, p)
        for p in session.scalars(
            select(IcRiskProposal)
            .where(IcRiskProposal.engagement_id == e.id, IcRiskProposal.removed_at.is_(None))
            .order_by(IcRiskProposal.created_at)
        )
    ]


def propose_risk(
    session: Session,
    e: AuditEngagement,
    author: str,
    risk_id: str,
    proposed_level: str,
    justification: str | None,
    **f: Any,
) -> IcRiskProposal:
    svc.ensure_open(e)
    r = session.get(PlanRisk, risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    if proposed_level not in LEVELS:
        raise ValidationFailure(
            "Niveau proposé inconnu (low, moderate, high : échelle du registre de risques)."
        )
    why = cm.clean(justification, "Justification de la proposition", 20)
    ids: dict[str, list[str]] = {}
    models: list[tuple[str, Any]] = [
        ("control_ids", IcControl),
        ("test_ids", IcTest),
        ("assessment_ids", IcAssessment),
    ]
    for k, model in models:
        v = f.get(k) or []
        for i in v:
            row = session.get(model, i)
            if row is None or row.engagement_id != e.id:
                raise ValidationFailure(f"{k} : élément introuvable dans cette mission.")
        ids[k] = list(dict.fromkeys(v))
    if not (ids["control_ids"] or ids["test_ids"] or ids["assessment_ids"]):
        raise ValidationFailure(
            "Une proposition s'appuie sur au moins un contrôle, un test ou une appréciation."
        )
    p = IcRiskProposal(
        engagement_id=e.id, risk_id=risk_id, prior_level=r.control_level, proposed_level=proposed_level, justification=why, evidence_ids=list(f.get("evidence_ids") or []), limits=f.get("limits"),
        planning_impact=f.get("planning_impact"), created_by=author, history=[], **ids,
    )  # fmt: skip
    session.add(p)
    session.flush()
    cm.record(
        session,
        e,
        "ic_risk_proposal",
        p.id,
        "create",
        None,
        {"risk": r.title, "prior": r.control_level, "proposed": proposed_level},
        author,
        justification=why,
    )
    session.commit()
    return p


def withdraw_proposal(
    session: Session, e: AuditEngagement, pid: str, author: str, note: str | None
) -> IcRiskProposal:
    svc.ensure_open(e)
    p: IcRiskProposal = cm.get_row(session, IcRiskProposal, pid, e, "Proposition")
    if p.status in {"withdrawn", "applied"}:
        raise ConflictError("Proposition déjà retirée ou appliquée à la planification.")
    p.status = "withdrawn"
    p.history = [*p.history, {"at": cm.now().isoformat(), "by": author, "action": "withdraw", "note": note}]
    cm.record(session, e, "ic_risk_proposal", p.id, "withdraw", None, None, author, justification=note)
    session.commit()
    return p


def risk_basis(session: Session, e: AuditEngagement, risk_id: str) -> dict[str, Any]:
    """Vue d'INFORMATION (transition de `control_provisional`) : etat historique et appreciations du nouveau registre cote a cote.
    Le calcul historique n'est pas modifie : une appreciation de conception ne leve pas le caractere provisoire."""
    r = session.get(PlanRisk, risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    from app.planning import risks as pr

    legacy = (
        session.scalars(
            select(AuditControl).where(
                AuditControl.engagement_id == e.id, AuditControl.design != "not_assessed"
            )
        ).first()
        is not None
    )
    ctrls = [
        c
        for c in session.scalars(
            select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))
        )
        if risk_id in (c.risk_ids or [])
    ]
    return {
        "risk_id": risk_id, "control_level": r.control_level, "control_provisional": pr.out(session, r, None)["control_provisional"],
        "legacy": {"has_design_assessment": legacy, "semantics": "control_provisional est vrai si le niveau de contrôle n'est pas apprécié ou si aucune ancienne évaluation de conception n'existe."},
        "new_registry": [{"control_id": c.id, "title": c.title, "summary": control_summary(session, e, c.id)} for c in ctrls], "proposals": [proposal_out(session, p) for p in session.scalars(select(IcRiskProposal).where(IcRiskProposal.risk_id == risk_id, IcRiskProposal.removed_at.is_(None)))],
        "transition_note": "Le calcul historique de control_provisional est inchangé tant que la mission n'a pas adopté, pour ce risque, une décision explicite et revue (LOT D) : l'existence d'un contrôle consolidé, une réponse au QCI, une appréciation de conception, un test isolé, l'absence de candidat de cumul ou d'exception d'autorisation ne rendent jamais le niveau « non provisoire ».",
        "effective": effective_basis(session, r, e),
    }  # fmt: skip


def effective_basis(session: Session, r: PlanRisk, e: AuditEngagement) -> dict[str, Any]:
    """Mode courant (historique, transition, nouveau mecanisme) et decisions du LOT D : information, aucun calcul d'efficacite."""
    from app.control import lotd
    from app.planning import risks as pr

    legacy = r.control_level == "not_assessed" or not session.scalars(select(AuditControl).where(AuditControl.engagement_id == e.id, AuditControl.design != "not_assessed")).first()
    eff = lotd.effective_provisional(session, r, bool(legacy))
    return {**eff, "legacy_provisional": bool(legacy), "displayed_provisional": pr.out(session, r, None)["control_provisional"], "decisions": [lotd.basis_out(b) for b in lotd.basis_of(session, e, r.id)]}


# ------------------------------------------------------------------ contrats de preparation des lots D et E
def lot_d_contract(session: Session, e: AuditEngagement, test_id: str) -> dict[str, Any]:
    """Donnees que le futur moteur D (separation des taches, autorisations) pourra lire ET alimenter par des resultats d'attributs
    du meme test, sans recreer un second systeme de tests. Aucune detection n'est faite ici."""
    t = ctest._t(session, e, test_id)  # noqa: SLF001
    g = ctest.grid(session, e, test_id)
    items = []
    for row in g["rows"]:
        items.append(
            {
                "item": row["ref"],
                "date": row["date"],
                "amount": row["amount"],
                "currency": e.currency,
                "data": row["data"],
                "results": {a["key"]: row["cells"][a["id"]]["value"] for a in g["attributes"]},
            }
        )
    return {
        "test_id": t.id, "tested_items": items, "observed_actors_source": "à renseigner par attribut (acteur constaté)", "currency": e.currency, "attribute_target": "ic_result (même table : aucun second système)",
        "exceptions": [ctest.exception_out(session, x) for x in ctest.exceptions_of(session, e, test_id)], "rules_source": "kn_procedure.rules (étape II)", "delegations_source": "kn_actor.delegations (étape II)",
        "status": "contrat de données (aucun moteur dans ce contrat) ; les moteurs du lot D (séparation des tâches, autorisations) alimentent ce même test par des attributs d'autorisation (`auth_*`) et ses résultats ic_result / ic_exception",
    }  # fmt: skip


def lot_e_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    names = {s.id: s.name for s in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))}
    out = []
    for c in session.scalars(
        select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))
    ):
        if c.system_ids or c.execution_mode in {"automatic", "system_dependent"}:
            tests = ctest.listing(session, e, c.id)
            out.append({"control_id": c.id, "title": c.title, "version": c.version, "execution_mode": c.execution_mode, "systems": [{"id": s, "name": names.get(s, s)} for s in c.system_ids], "tests": [t["id"] for t in tests],
                        "evidence_ids": c.evidence_ids, "it_appraisal": "non évaluée", "note": IT_NOTE})  # fmt: skip
    return {
        "controls": out,
        "status": "contrat de données : aucun moteur d'appréciation des contrôles généraux informatiques n'est implémenté (lot E)",
    }
