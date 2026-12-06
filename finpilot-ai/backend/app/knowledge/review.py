"""Etape II : tableau de bord, reserves, revue et cloture du dossier de prise de connaissance.

Indicateurs = regles explicites et comptages (jamais une assurance sur la qualite du controle interne). Cycle de revue :
brouillon -> en revue -> valide, reouverture motivee. Une modification APRES validation est detectee par empreintes
par module (tracee dans la piste existante) et impose une nouvelle revue ; l'historique des versions est conserve.
"""

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import graph as gr
from app.knowledge import service as ks
from app.persistence.knowledge_models import (
    KnActor,
    KnDossier,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnResponsibility,
    KnRiskLink,
    KnSheet,
    KnSystem,
)
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanChecklistItem, PlanRisk
from app.planning import common as cm
from app.planning import library as lib

DOSSIER_STATUSES = {"draft": "Brouillon", "in_review": "En revue", "validated": "Validé"}
NOTE = (
    "Les indicateurs reposent sur des règles explicites (comptages des éléments présents, ouverts ou incomplets). "
    "Ils décrivent l'avancement de la prise de connaissance ; ils ne mesurent ni la qualité ni l'efficacité du contrôle "
    "interne. La validation est déclarative (l'application n'authentifie pas les utilisateurs)."
)
OPEN = {"open", "in_progress"}


def _fp(rows: list[Any], extra: str = "") -> str:
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda x: x.id):
        h.update(
            f"{r.id}|{r.updated_at}|{getattr(r, 'removed_at', None)}|{getattr(r, extra, '') if extra else ''};".encode()
        )
    return h.hexdigest()[:16]


def _process_fp(rows: list[Any]) -> str:
    """Empreinte des cartographies : contenu métier, statut et version — jamais la disposition graphique (x, y)."""
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda x: x.id):
        sig = gr.business_signature(r.nodes or [], r.edges or [], r.lanes or [])
        h.update(f"{r.id}|{sig}|{r.status}|{r.version}|{r.title}|{r.removed_at};".encode())
    return h.hexdigest()[:16]


def fingerprints(session: Session, e: AuditEngagement) -> dict[str, str]:
    """Empreinte par module (tous les enregistrements, y compris retirés) : détecte toute modification."""

    def allrows(model: Any) -> list[Any]:
        return list(session.scalars(select(model).where(model.engagement_id == e.id)))

    sheet = session.get(KnSheet, e.id)
    risks = list(session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)))
    return {
        "sheet": hashlib.sha256(f"{sheet.updated_at if sheet else ''}".encode()).hexdigest()[:16],
        "actors": _fp(allrows(KnActor)),
        "evidence": _fp(allrows(KnEvidence)),
        "interviews": _fp(allrows(KnInterview)),
        "observations": _fp(allrows(KnObservation)),
        "procedures": _fp(allrows(KnProcedure)),
        "processes": _process_fp(allrows(KnProcess)),
        "systems": _fp(allrows(KnSystem)),
        "responsibilities": _fp(allrows(KnResponsibility)),
        "items": _fp(allrows(KnItem)),
        "risks": _fp(risks, "status") + _fp(allrows(KnRiskLink)),
    }


MODULE_LABELS = {
    "sheet": "Fiche de l'entité",
    "actors": "Organisation",
    "evidence": "Preuves",
    "interviews": "Entretiens",
    "observations": "Observations",
    "procedures": "Procédures",
    "processes": "Cartographies",
    "systems": "Systèmes d'information",
    "responsibilities": "Responsabilités",
    "items": "Points de suivi",
    "risks": "Risques",
}


def row(session: Session, e: AuditEngagement) -> KnDossier:
    r = session.get(KnDossier, e.id)
    if r is None:
        r = KnDossier(engagement_id=e.id)
        session.add(r)
        session.flush()
    return r


def _blocking(session: Session, e: AuditEngagement) -> list[dict[str, str]]:
    live = gr.live_refs(session, e)
    out = []
    for p in ks.live(session, KnProcess, e):
        for c in gr.process_checks(
            {"nodes": p.nodes or [], "edges": p.edges or [], "lanes": p.lanes or []}, live
        ):
            if c["severity"] == "error":
                out.append({"process": p.title, "message": c["message"]})
    return out


def reserves(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Éléments restants à examiner (règles explicites). Chaque réserve non nulle exige une décision documentée."""
    live = gr.live_refs(session, e)
    warn = 0
    unconfirmed = 0
    for p in ks.live(session, KnProcess, e):
        cs = gr.process_checks({"nodes": p.nodes or [], "edges": p.edges or [], "lanes": p.lanes or []}, live)
        warn += sum(1 for c in cs if c["severity"] == "warning")
        unconfirmed += sum(1 for c in cs if c["code"] == "unconfirmed_template")
    items = [i for i in ks.live(session, KnItem, e) if i.status in OPEN]

    def cnt(k: str) -> int:
        return sum(1 for i in items if i.kind == k)

    imp = gr.planning_impact(session, e)
    sh = ks.sheet(session, e)
    q = gr.qci_contract(session, e)
    out = {
        "structural_warnings": warn,
        "unconfirmed_template_activities": unconfirmed,
        "open_to_deepen": cnt("to_deepen"),
        "open_contradictions": cnt("contradiction"),
        "open_doc_requests": cnt("doc_request"),
        "open_todo": cnt("observation_todo") + cnt("procedure_todo"),
        "risk_signals_open": cnt("risk_signal"),
        "plan_revisions_open": cnt("plan_revision"),
        "update_requests_open": cnt("update_request"),
        "risk_proposals_to_examine": len(imp["risk_proposals_to_examine"]),
        "divergences": sum(
            1 for o in ks.live(session, KnObservation, e) if o.comparison in {"divergence", "partial"}
        ),
        "documents_not_in_checklist": len(imp["documents_requested_not_in_checklist"]),
        "sheet_fields_missing": len(sh["missing"]),
        "themes_not_filled": q["counts"].get("not_filled", 0),
    }
    return {"counts": out, "total": sum(out.values()), "blocking": _blocking(session, e)}


def state(session: Session, e: AuditEngagement) -> dict[str, Any]:
    d = row(session, e)
    cur = fingerprints(session, e)
    changed = (
        [MODULE_LABELS[k] for k, v in cur.items() if d.fingerprints.get(k) != v]
        if d.status == "validated"
        else []
    )
    return {
        "status": d.status,
        "status_label": DOSSIER_STATUSES[d.status],
        "version": d.version,
        "prepared_by": d.prepared_by,
        "reviewer": d.reviewer,
        "validated_by": d.validated_by,
        "validated_at": d.validated_at.isoformat() if d.validated_at else None,
        "decision": d.decision,
        "needs_review": bool(changed),
        "changed_modules": changed,
        "fingerprint": hashlib.sha256(repr(sorted(cur.items())).encode()).hexdigest()[:16],
        "history": d.history or [],
        "label": (
            f"DOSSIER VALIDÉ v{d.version}" + (" — MODIFIÉ DEPUIS : nouvelle revue requise" if changed else "")
            if d.status == "validated"
            else "DOSSIER EN REVUE — non validé"
            if d.status == "in_review"
            else "BROUILLON — dossier non validé"
        ),
    }


def _counts(session: Session, e: AuditEngagement) -> dict[str, int]:
    return {
        "actors": len(ks.live(session, KnActor, e)),
        "evidence": len(ks.live(session, KnEvidence, e)),
        "interviews": len(ks.live(session, KnInterview, e)),
        "observations": len(ks.live(session, KnObservation, e)),
        "procedures": len(ks.live(session, KnProcedure, e)),
        "processes": len(ks.live(session, KnProcess, e)),
        "risks": len(list(session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)))),
    }


def submit(session: Session, e: AuditEngagement, author: str) -> dict[str, Any]:
    ks.open_(e)
    d = row(session, e)
    if d.status == "in_review":
        raise ConflictError("Dossier déjà en revue.")
    blocking = _blocking(session, e)
    if blocking:
        raise ConflictError(
            "Soumission impossible : erreurs structurelles bloquantes — "
            + "; ".join(f"{b['process']} : {b['message']}" for b in blocking)
        )
    changed = state(session, e)["changed_modules"]
    d.status, d.prepared_by = "in_review", cm.clean(author, "Auteur")
    ks.log(session, e, "dossier", e.id, "submit", None, {"changed_since_validation": changed}, author)
    session.commit()
    return state(session, e)


def validate(
    session: Session, e: AuditEngagement, author: str, justification: str, decision: str | None
) -> dict[str, Any]:
    """Validation DÉCLARATIVE par l'auditeur. Les réserves restantes (éléments ouverts, divergences, limites, thèmes non
    renseignés) exigent une décision documentée ; le remplissage des champs ne suffit jamais."""
    ks.open_(e)
    d = row(session, e)
    if d.status != "in_review":
        raise ConflictError("Soumettez d'abord le dossier en revue.")
    why = cm.clean(justification, "Justification de la validation", 10)
    res = reserves(session, e)
    if res["blocking"]:
        raise ConflictError("Validation impossible : erreurs structurelles bloquantes à corriger.")
    if res["total"] and len((decision or "").strip()) < 30:
        raise ValidationFailure(
            "Des réserves, limites ou investigations non réalisées subsistent : une décision documentée de l'auditeur "
            "(30 caractères au moins) est obligatoire."
        )
    cur = fingerprints(session, e)
    d.version += 1
    d.status, d.reviewer, d.validated_by, d.validated_at = "validated", author, author, ks.now()
    d.decision = (decision or "").strip() or None
    d.fingerprints = cur
    d.history = [
        *(d.history or []),
        {
            "version": d.version,
            "event": "validated",
            "by": author,
            "at": d.validated_at.isoformat(),
            "prepared_by": d.prepared_by,
            "same_person": d.prepared_by == author,
            "justification": why,
            "decision": d.decision,
            "reserves": res["counts"],
            "counts": _counts(session, e),
            "fingerprints": cur,
        },
    ]
    ks.log(session, e, "dossier", e.id, "validate", None, {"version": d.version}, author, why)
    session.commit()
    return state(session, e)


def reopen(session: Session, e: AuditEngagement, author: str, reason: str) -> dict[str, Any]:
    ks.open_(e)
    d = row(session, e)
    if d.status == "draft":
        raise ConflictError("Le dossier est déjà en brouillon.")
    why = cm.clean(reason, "Motif de réouverture", 10)
    d.history = [
        *(d.history or []),
        {"version": d.version, "event": "reopened", "by": author, "at": ks.now().isoformat(), "reason": why},
    ]
    d.status = "draft"
    ks.log(session, e, "dossier", e.id, "reopen", {"version": d.version}, None, author, why)
    session.commit()
    return state(session, e)


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Avancement par module et par cycle, éléments à revoir : règles explicites, sans assurance sur le contrôle interne."""
    ivs = ks.live(session, KnInterview, e)
    obs = ks.live(session, KnObservation, e)
    prs = ks.live(session, KnProcedure, e)
    pcs = ks.live(session, KnProcess, e)
    its = [i for i in ks.live(session, KnItem, e) if i.status in OPEN]
    risks = list(session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)))
    cyc = ks.cycle_statuses(session, e)
    q = gr.qci_contract(session, e)
    modules = {
        "interviews": {
            "label": "Entretiens",
            "total": len(ivs),
            "done": sum(1 for i in ivs if i.status in {"held", "reviewed"}),
            "rule": "réalisés (tenus ou revus) / enregistrés",
        },
        "observations": {
            "label": "Observations",
            "total": len(obs),
            "done": sum(1 for o in obs if o.status in {"done", "reviewed"}),
            "rule": "réalisées ou revues / enregistrées",
        },
        "procedures": {
            "label": "Procédures",
            "total": len(prs),
            "done": sum(1 for p in prs if p.status != "unknown"),
            "rule": "statut connu (écrite, non écrite, partielle, obsolète, non applicable) / enregistrées",
        },
        "processes": {
            "label": "Cartographies",
            "total": len(pcs),
            "done": sum(1 for p in pcs if p.status == "validated"),
            "rule": "validées par l'auditeur / enregistrées",
        },
        "risks": {
            "label": "Risques de prise de connaissance",
            "total": sum(1 for r in risks if r.origin == "knowledge"),
            "done": sum(1 for r in risks if r.origin == "knowledge" and r.status != "proposed"),
            "rule": "examinés (retenus ou écartés) / proposés",
        },
    }
    labels = {c["key"]: c["label"] for c in lib.CYCLES}
    cycles = []
    for k, st in sorted(cyc.items()):
        pcs_k = [p for p in pcs if p.cycle_key == k]
        cycles.append(
            {
                "cycle_key": k,
                "label": labels.get(k, k),
                "plan_status": st,
                "interviews": sum(1 for i in ivs if k in (i.cycle_keys or [])),
                "observations": sum(1 for o in obs if o.cycle_key == k),
                "procedures": sum(1 for p in prs if p.cycle_key == k),
                "processes": len(pcs_k),
                "processes_validated": sum(1 for p in pcs_k if p.status == "validated"),
                "open_items": sum(1 for i in its if i.cycle_key == k),
                "themes_not_filled": sum(
                    1 for t in q["themes"] if t["cycle_key"] == k and t["answer_state"] == "not_filled"
                ),
                "themes_total": sum(1 for t in q["themes"] if t["cycle_key"] == k),
            }
        )
    res = reserves(session, e)
    live = gr.live_refs(session, e)
    incomplete = [
        {"id": p.id, "title": p.title, "status": p.status, "warnings": w}
        for p in pcs
        if (
            w := sum(
                1
                for c in gr.process_checks(
                    {"nodes": p.nodes or [], "edges": p.edges or [], "lanes": p.lanes or []}, live
                )
                if c["severity"] != "info"
            )
        )
    ]
    wanted = {d for iv in ivs for d in (iv.documents_requested or []) if d}
    have = {
        c.title.casefold()
        for c in session.scalars(select(PlanChecklistItem).where(PlanChecklistItem.engagement_id == e.id))
    }
    return {
        "modules": modules,
        "cycles": cycles,
        "to_review": {
            "open_items": len(its),
            "divergences_open": res["counts"]["divergences"],
            "risks_to_validate": sum(1 for r in risks if r.origin == "knowledge" and r.status == "proposed"),
            "incomplete_processes": incomplete,
            "missing_documents": sorted(d for d in wanted if d.casefold() not in have)
            + [i.title for i in its if i.kind == "doc_request"],
        },
        "reserves": res,
        "dossier": state(session, e),
        "note": NOTE,
    }
