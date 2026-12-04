"""Validation globale de la planification : contrôles DÉTERMINISTES classés en erreur bloquante, avertissement,
information. Une planification peut légitimement contenir des évaluations préliminaires et des travaux destinés à
lever des incertitudes : les informations manquantes ne sont pas toutes bloquantes."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.models import AuditEngagement
from app.persistence.planning_models import (
    PlanMember,
    PlanObjective,
    PlanProposal,
    PlanRisk,
    PlanTask,
)
from app.planning import common as cm
from app.planning import library as lib
from app.planning import objectives as ob
from app.planning import risks as rk
from app.planning import scope as sc
from app.planning import tasks as tk

# Constats répétitifs (un par tâche, objectif, risque…) regroupés par code : un seul constat avec son décompte et la
# liste des éléments (`items`), pour qu'un chef de mission lise 10 lignes et non 130.
_AGGREGATE = {
    "no_owner": "tâche(s) sans responsable",
    "after_deadline": "tâche(s) se terminant après l'échéance de la mission",
    "owner_unavailable": "tâche(s) dont le responsable est indisponible",
    "no_dates": "tâche(s) sans dates",
    "no_hours": "tâche(s) sans budget horaire",
    "review_missing": "tâche(s) à revue requise sans réviseur",
    "important_task_no_owner": "travail(aux) important(s) sans responsable",
    "objective_without_task": "objectif(s) sans travail prévisionnel",
    "objective_assertion_uncovered": "objectif(s) dont une assertion n'est traitée par aucun travail lié",
    "risk_without_task": "risque(s) sans aucun travail prévisionnel",
    "risk_no_objective": "risque(s) de cycle non relié(s) à un objectif",
    "risks_open_proposals": "proposition(s) de risque restant à examiner (évaluer, rejeter avec motif ou évaluer provisoirement)",
    "risk_without_objective": "risque(s) sans objectif correspondant",
    "control_not_assessed": "risque(s) dont le contrôle interne n'est pas évalué (évaluation provisoire)",
    "risk_assessment_unvalidated": "évaluation(s) de risque non validée(s)",
    "risk_stale": "risque(s) établi(s) sur une version antérieure des données",
    "document_obsolete": "document(s) source obsolète(s)",
    "proposal_obsolete": "proposition(s) obsolète(s)",
    "objective_on_excluded_cycle": "objectif(s) sur un cycle exclu ou non applicable",
    "task_on_excluded_cycle": "tâche(s) rattachée(s) à un cycle exclu ou non applicable",
    "risk_on_excluded_cycle": "risque(s) rattaché(s) à un cycle exclu ou non applicable",
    "assertion_unusual": "objectif(s) avec une assertion rarement retenue pour le cycle",
}


_RANK = {"error": 0, "warning": 1, "info": 2}


def _aggregate(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    out: list[dict[str, Any]] = []
    for i in issues:
        if i["code"] in _AGGREGATE:
            groups.setdefault(i["code"], []).append(i)
        else:
            out.append(i)
    for code, items in groups.items():
        out.append(
            {
                "code": code,
                "severity": min((x["severity"] for x in items), key=lambda v: _RANK[v]),  # la plus grave
                "count": len(items),
                "message": f"{len(items)} {_AGGREGATE[code]}.",
                "entity": items[0]["entity"],
                "entity_id": items[0]["entity_id"],
                "items": [{"entity_id": x["entity_id"], "message": x["message"]} for x in items],
            }
        )
    rank = {"error": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda x: rank[x["severity"]])


def validate_planning(session: Session, e: AuditEngagement) -> dict[str, Any]:
    h = cm.header(session, e)
    issues: list[dict[str, Any]] = []

    def add(code: str, sev: str, msg: str, entity: str | None = None, eid: str | None = None) -> None:
        issues.append({"code": code, "severity": sev, "message": msg, "entity": entity, "entity_id": eid})

    cycles = sc.cycles(session, e)
    included = [c for c in cycles if c.status == "included"]
    cur = cm.current_version_id(session, e)
    if not included:
        add("no_scope", "error", "Mission sans périmètre défini : aucun cycle inclus.", "scope")
    ent = sc.entity_status(h)
    if ent["missing_required"]:
        add(
            "entity_incomplete",
            "warning",
            "Informations d'entité obligatoires manquantes : " + ", ".join(ent["missing_required"]) + ".",
            "scope",
        )
    if h.engagement_type not in {k for k, v in lib.ENGAGEMENT_TYPES.items() if v[1]}:
        add(
            "methodology_unsupported",
            "warning",
            "La nature de mission choisie n'est pas pleinement prise en charge par la méthodologie de FinPilot.",
            "scope",
        )
    fx = sc.foreign_currency(session, e)
    if fx["excluded"]:
        amt = "; ".join(f"{cur} : {vals}" for cur, vals in sorted(fx["amounts"].items()))
        if fx["decision"] is None:
            add(
                "foreign_currency_undecided",
                "error",
                f"Données dans une autre devise que {e.currency} exclues de l'analyse (écritures : {fx['entries'] or 0}, soldes : "
                f"{fx['balances'] or 0} ; montants {amt}). L'analyse ne couvre pas ces données : une décision documentée est requise "
                "(Périmètre › Devises).",
                "scope",
            )
        else:
            add(
                "foreign_currency_excluded",
                "info",
                f"Données en devise étrangère exclues, décision documentée par {fx['decision']['by']} (montants {amt}).",
                "scope",
            )
    mapping = sc.account_mapping(session, e)
    threshold = Decimal(mapping["threshold"]) if mapping["status"] == "completed" else None
    for c in cycles:
        if c.status in {"excluded", "not_applicable"} and len((c.justification or "").strip()) < 10:
            add(
                "exclusion_unjustified",
                "error",
                f"Cycle {lib.CYCLE_STATUSES[c.status].lower()} sans justification : {c.label}.",
                "cycle",
                c.key,
            )
    if mapping["status"] == "completed":
        by = {c["key"]: c for c in mapping["cycles"]}
        for c in cycles:
            row = by.get(c.key)
            if (
                c.status in {"excluded", "not_applicable"}
                and row
                and row["significant_accounts"]
                and not c.exclusion_validated_by
            ):
                add(
                    "exclusion_unvalidated",
                    "error",
                    f"Exclusion significative non validée : {c.label} ({len(row['significant_accounts'])} compte(s) "
                    "≥ seuil de travail).",
                    "cycle",
                    c.key,
                )
        for tc in mapping.get("to_confirm", []):
            add("mapping_to_confirm", "warning", f"Rattachement du compte {tc['account']} à confirmer.", "account", tc["account"])
        for u in mapping["unmapped"]:
            if threshold is not None and abs(Decimal(u["closing_n"])) >= threshold:
                add(
                    "significant_unmapped",
                    "error",
                    f"Compte significatif non rattaché à un cycle : {u['account']}.",
                    "account",
                    u["account"],
                )
    for iss in ob.coverage(session, e)["issues"]:
        add(iss["code"], iss["severity"], iss["message"], iss["entity"], iss["entity_id"])
    # matérialité
    excluded = {c.key for c in cycles if c.status in {"excluded", "not_applicable"}}
    if excluded:  # éléments encore rattachés à un cycle retiré du périmètre : signalés, jamais supprimés
        for t in tk.tasks(session, e, False):
            if set(t.cycle_keys) & excluded:
                add(
                    "task_on_excluded_cycle",
                    "warning",
                    f"Tâche rattachée à un cycle exclu ou non applicable : {t.title}.",
                    "task",
                    t.id,
                )
        from app.planning import coverage as cv

        for x in cv.excluded_cycle_risks(session, e):
            if x["decision"] is not None:
                add(
                    "risk_on_excluded_cycle_decided",
                    "info",
                    f"Risque d'un cycle exclu traité ({cv.EXCLUDED_DECISIONS[x['decision']['kind']].lower()}) : {x['title']}.",
                    "risk",
                    x["id"],
                )
            else:
                add(
                    "risk_on_excluded_cycle",
                    "error" if x["important"] else "warning",
                    f"Risque {'important ' if x['important'] else ''}rattaché au cycle exclu « {x['cycle_label']} » : "
                    f"{x['title']}. Réintégrer le cycle, documenter une réponse transversale ou justifier.",
                    "risk",
                    x["id"],
                )
    mat = (e.planning or {}).get("materiality")
    if not mat:
        add(
            "materiality_missing",
            "error",
            "Seuil de signification non documenté (base, pourcentage, justification, auteur).",
            "materiality",
        )
    elif not mat.get("justification") or not mat.get("decided_by"):
        add(
            "materiality_incomplete",
            "error",
            "Seuil de signification sans justification ou sans auteur.",
            "materiality",
        )
    if mat and rk.materiality_view(session, e)["base_changed"]:
        add(
            "materiality_base_changed",
            "warning",
            "Le repère du seuil de signification a changé depuis la décision (nouvelles données) : confirmer ou ajuster.",
            "materiality",
        )
    # risques
    objs = {
        o.id
        for o in session.scalars(select(PlanObjective).where(PlanObjective.engagement_id == e.id))
        if o.status != "rejected"
    }
    for r in rk.risks(session, e):
        if r.status == "rejected":
            continue
        if r.status == "proposed":
            add(
                "risks_open_proposals",
                "error",
                f"Proposition de risque non examinée : {r.title}.",
                "risk",
                r.id,
            )
        if r.cycle_key is not None and not [i for i in r.objective_ids if i in objs]:
            add("risk_no_objective", "warning", f"Risque non relié à un objectif : {r.title}.", "risk", r.id)
        if r.significant and not (r.response or "").strip():
            add(
                "significant_risk_no_response",
                "error",
                f"Risque significatif sans réponse envisagée : {r.title}.",
                "risk",
                r.id,
            )
        if r.inherent_level != "not_assessed" and r.status != "validated":
            add(
                "risk_assessment_unvalidated",
                "warning",
                f"Évaluation de risque non validée (présentée comme provisoire) : {r.title}.",
                "risk",
                r.id,
            )
        if r.status == "validated" and (
            r.inherent_level == "not_assessed" or not (r.rationale or "").strip()
        ):
            add(
                "risk_validated_unjustified",
                "error",
                f"Risque validé sans évaluation justifiée : {r.title}.",
                "risk",
                r.id,
            )
        if r.control_level == "not_assessed":
            add(
                "control_not_assessed",
                "info",
                f"Risque lié au contrôle non évalué (provisoire) : {r.title}.",
                "risk",
                r.id,
            )
        if r.data_version_id and cur and r.data_version_id != cur:
            add(
                "risk_stale",
                "warning",
                f"Risque établi sur une version antérieure des données : {r.title}.",
                "risk",
                r.id,
            )
    stored = rk.stored_preliminary(session, e)
    if stored is None:
        add("no_analysis", "info", "Analyse financière préliminaire non réalisée.", "analysis")
    elif stored["stale"]:
        add(
            "analysis_stale",
            "warning",
            "Analyse préliminaire calculée sur une version antérieure des données.",
            "analysis",
        )
    # tâches et calendrier
    tasks = tk.tasks(session, e, False)
    if tasks:  # un risque que ni objectif ni tâche n'adresse n'a pas de réponse planifiée
        for r in tk.risks_without_task(session, e):
            add(
                "risk_without_task",
                "warning",
                f"Risque sans travail prévisionnel{' (significatif)' if r.significant else ''} : {r.title}.",
                "risk",
                r.id,
            )
    sched = tk.check(session, e)
    for t in tasks:
        if t.priority == "high" and not t.owner_id:
            add(
                "important_task_no_owner",
                "error",
                f"Travail important sans responsable : {t.title}.",
                "task",
                t.id,
            )
        if t.review_required and not t.reviewer_id:
            add("review_missing", "warning", f"Revue requise mais aucun réviseur : {t.title}.", "task", t.id)
    for i in sched["issues"]:
        sev = i["severity"]
        code = i["code"]
        if code == "no_owner":
            sev = "warning"
        add(
            code,
            "error" if sev == "error" else ("warning" if sev == "warning" else "info"),
            i["message"],
            "task",
            i["ref"],
        )
    if tasks and not [
        m
        for m in session.scalars(select(PlanMember).where(PlanMember.engagement_id == e.id))
        if m.removed_at is None
    ]:
        add(
            "no_team",
            "warning",
            "Des travaux sont planifiés mais aucun intervenant n'est affecté à la mission.",
            "team",
        )
    # intégrité inter-missions (défensif : les services l'interdisent déjà)
    for model, field in (
        (PlanRisk, "objective_ids"),
        (PlanTask, "objective_ids"),
        (PlanTask, "depends_on"),
        (PlanTask, "risk_ids"),
    ):
        rows: list[Any] = list(session.scalars(select(model).where(model.engagement_id == e.id)))
        for row in rows:
            for ref in getattr(row, field) or []:
                tgt_model: Any = (
                    PlanObjective
                    if field == "objective_ids"
                    else (PlanTask if field == "depends_on" else PlanRisk)
                )
                tgt = session.get(tgt_model, ref)
                if tgt is None or tgt.engagement_id != e.id:
                    add(
                        "foreign_reference",
                        "error",
                        "Lien vers des données d'une autre mission détecté.",
                        model.__tablename__,
                        row.id,
                    )
    # documents, propositions, décisions en attente
    for d in sc.documents(session, e):
        if d["obsolete"]:
            add(
                "document_obsolete",
                "warning",
                f"Document source devenu obsolète : {d['name']} ({d['processing_status']}).",
                "document",
                d["id"],
            )
    pend = list(
        session.scalars(
            select(PlanProposal).where(
                PlanProposal.engagement_id == e.id,
                PlanProposal.status.in_(["pending", "obsolete", "needs_justification"]),
            )
        )
    )
    for p in pend:
        if p.status == "obsolete" or (cur and p.data_version_id != cur):
            add(
                "proposal_obsolete",
                "warning",
                f"Proposition obsolète à traiter : {p.title}.",
                "proposal",
                p.id,
            )
    pending_items: list[dict[str, Any]] = []
    for c in cycles:
        if c.status == "to_review":
            pending_items.append({"entity_id": c.key, "message": f"Cycle à examiner : {c.label}."})
    for o in session.scalars(select(PlanObjective).where(PlanObjective.engagement_id == e.id)):
        if o.status == "proposed":
            pending_items.append(
                {"entity_id": o.id, "message": f"Objectif à valider ou rejeter : {o.title}."}
            )
    for r in rk.risks(session, e):
        if r.status == "proposed":
            pending_items.append(
                {"entity_id": r.id, "message": f"Risque à évaluer et valider ou rejeter : {r.title}."}
            )
    for p in pend:
        pending_items.append(
            {"entity_id": p.id, "message": f"Proposition de l'assistant à traiter : {p.title}."}
        )
    waiting = len(pending_items)
    if waiting:
        issues.append(
            {
                "code": "decisions_pending",
                "severity": "warning",
                "count": waiting,
                "message": f"{waiting} décision(s) professionnelle(s) en attente.",
                "entity": "plan",
                "entity_id": None,
                "items": pending_items,
            }
        )
    issues = _aggregate(issues)
    counts = {s: sum(1 for i in issues if i["severity"] == s) for s in ("error", "warning", "info")}
    return {
        "issues": issues,
        "counts": counts,
        "can_validate": counts["error"] == 0,
        "preliminary_possible": counts["error"] > 0
        and all(i["code"] in OPEN_ITEM_CODES for i in issues if i["severity"] == "error"),
        "pending_decisions": waiting,
        "note": "Les erreurs bloquent la validation globale ; les avertissements exigent une prise de connaissance, "
        "une justification ou une décision ; les informations sont indicatives. " + cm.DECLARATIVE_NOTE,
    }


# Éléments ouverts qui n'empêchent pas une validation PRÉLIMINAIRE documentée (jamais les autres erreurs bloquantes)
OPEN_ITEM_CODES = {"risks_open_proposals"}
