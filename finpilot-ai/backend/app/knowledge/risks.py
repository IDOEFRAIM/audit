"""Etape II, module 5 : identification des risques a partir de la connaissance acquise.

REGISTRE UNIQUE : les risques restent des `plan_risk` (etape I). `kn_risk_link` ne porte que le complement de prise de
connaissance (processus, activites, sources, controles identifies, rapprochements). Trois niveaux distincts :
signal (kn_item « risk_signal ») -> proposition (plan_risk « proposed ») -> risque retenu par l'auditeur (decision
existante : validated / provisional). Aucun niveau n'est pose, aucun risque residuel n'est calcule, aucune fusion
automatique. Un controle identifie n'est jamais un controle evalue.
"""

import re
import unicodedata
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import service as ks
from app.persistence.knowledge_models import (
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnRiskLink,
)
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanEvent, PlanRisk
from app.planning import common as cm
from app.planning import lifecycle as lc
from app.planning import risks as rk

NOTE = (
    "Un signal n'est pas un risque ; une proposition n'est pas un risque retenu. Une information manquante n'est pas un "
    "risque confirmé. Les contrôles listés sont identifiés (prévus, déclarés ou observés), jamais évalués ; aucun risque "
    "résiduel n'est calculé tant que les contrôles ne sont pas évalués (étape III)."
)
STAGES = {
    "signal": "Signal",
    "proposal": "Proposition",
    "retained": "Retenu par l'auditeur",
    "rejected": "Écarté",
}
SOURCE_MODELS: dict[str, Any] = {
    "interview": KnInterview,
    "observation": KnObservation,
    "procedure": KnProcedure,
    "evidence": KnEvidence,
    "process": KnProcess,
    "item": KnItem,
}
LINK_F = [
    "process_ids",
    "node_refs",
    "sources",
    "theme_keys",
    "controls",
    "causes",
    "consequences",
    "likelihood_note",
    "impact_note",
    "follow_up",
    "reconciliations",
]
CONTROL_ORIGINS = {"planned": "Prévu", "declared": "Déclaré", "observed": "Observé"}
ASSESS_F = [
    "title",
    "description",
    "category",
    "assertions",
    "objective_ids",
    "inherent_level",
    "rationale",
    "missing_info",
    "hypothesis",
    "factors",
]
IMPACTS = {"scope": "Périmètre", "objectives": "Objectifs", "cycles": "Cycles", "calendar": "Calendrier"}


def stage_of(r: PlanRisk) -> str:
    return {"proposed": "proposal", "rejected": "rejected"}.get(r.status, "retained")


def _plan_validated(session: Session, e: AuditEngagement) -> bool:
    return cm.header(session, e).status == "validated"


def _check_sources(session: Session, e: AuditEngagement, sources: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in sources:
        kind = str(s.get("kind", ""))
        model = SOURCE_MODELS.get(kind)
        if model is None:
            raise ValidationFailure("Type de source inconnu pour un risque : " + (kind or "—") + ".")
        ks.get(session, model, str(s.get("id")), e, "Source du risque")
        out.append({k: s[k] for k in ("kind", "id", "ref") if s.get(k) is not None})
    return out


def _controls(
    session: Session, e: AuditEngagement, process_id: str | None, node_ids: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Contrôles identifiés des activités citées (origine = statut de l'activité) : jamais évalués."""
    if not process_id:
        return [], []
    p = ks.get(session, KnProcess, process_id, e, "Processus")
    by = {n["id"]: n for n in p.nodes or []}
    ctrl: list[dict[str, Any]] = []
    refs: list[dict[str, str]] = []
    for nid in node_ids:
        n = by.get(nid)
        if n is None:
            raise ValidationFailure("Activité inconnue dans ce processus.")
        refs.append({"process_id": process_id, "node_id": nid})
        origin = {"observed": "observed", "planned": "planned"}.get(n.get("status", ""), "declared")
        for c in n.get("controls") or []:
            ctrl.append({"origin": origin, "text": c, "ref": {"process_id": process_id, "node_id": nid}})
    return ctrl, refs


def link_for(session: Session, e: AuditEngagement, risk_id: str, author: str) -> KnRiskLink:
    """Complément de connaissance d'un risque du registre (créé à la demande, y compris pour un risque de l'étape I)."""
    r = session.get(PlanRisk, risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    ln = session.scalars(
        select(KnRiskLink).where(KnRiskLink.engagement_id == e.id, KnRiskLink.risk_id == risk_id)
    ).first()
    if ln is None:
        ln = KnRiskLink(engagement_id=e.id, risk_id=risk_id, created_by=cm.clean(author, "Auteur"))
        session.add(ln)
        session.flush()
    return ln


def _words(text: str) -> set[str]:
    t = unicodedata.normalize("NFD", text.casefold())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 3}


def similar(
    session: Session,
    e: AuditEngagement,
    *,
    title: str,
    cycle_key: str | None = None,
    assertions: list[str] | None = None,
    theme_keys: list[str] | None = None,
    process_id: str | None = None,
    exclude_id: str | None = None,
    sources: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Risques POTENTIELLEMENT similaires (champs structurés + mots du titre). Aucune décision : l'auditeur rapproche ou non."""
    links = {
        ln.risk_id: ln for ln in session.scalars(select(KnRiskLink).where(KnRiskLink.engagement_id == e.id))
    }
    tw = _words(title)
    out: list[dict[str, Any]] = []
    for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)):
        if r.id == exclude_id:
            continue
        why: list[str] = []
        if cycle_key and r.cycle_key == cycle_key:
            why.append("même cycle")
        if set(assertions or []) & set(r.assertions or []):
            why.append("assertion commune")
        ln = links.get(r.id)
        if process_id and ln and process_id in (ln.process_ids or []):
            why.append("même processus")
        if set(theme_keys or []) & set((ln.theme_keys if ln else []) or []):
            why.append("thème commun")
        if ln and {(x.get("kind"), x.get("id")) for x in sources or []} & {
            (x.get("kind"), x.get("id")) for x in ln.sources or []
        }:
            why.append("source commune")
        rw = _words(r.title)
        sim = len(tw & rw) / len(tw | rw) if tw | rw else 0.0
        if sim >= 0.25:
            why.append(f"intitulé proche ({round(sim * 100)} %)")
        if len(why) >= 2 or sim >= 0.5:
            out.append(
                {"risk_id": r.id, "title": r.title, "status": r.status, "stage": stage_of(r), "reasons": why}
            )
    return sorted(out, key=lambda x: -len(x["reasons"]))


def propose(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    description: str | None,
    cycle_key: str | None,
    sources: list[dict[str, Any]],
    theme_keys: list[str],
    process_id: str | None = None,
    node_ids: list[str] | None = None,
    causes: str | None = None,
    consequences: str | None = None,
    assertions: list[str] | None = None,
    objective_ids: list[str] | None = None,
    follow_up: list[str] | None = None,
) -> dict[str, Any]:
    """Proposition de risque dans le registre unique, avec références préremplies et risques similaires signalés.
    Planification validée : la proposition est conservée comme SIGNAL (rien n'est modifié silencieusement) ; une proposition
    de révision de la planification peut alors être créée."""
    ks.open_(e)
    if not sources:
        raise ValidationFailure("Une proposition de risque cite sa source de prise de connaissance.")
    src = _check_sources(session, e, sources)
    th = ks.themes(theme_keys)
    ctrl, refs = _controls(session, e, process_id, ks.clist(node_ids))
    sim = similar(
        session,
        e,
        title=title,
        cycle_key=cycle_key,
        assertions=assertions,
        theme_keys=th,
        process_id=process_id,
        sources=src,
    )
    if _plan_validated(session, e):
        it = ks.create_item(
            session,
            e,
            author,
            kind="risk_signal",
            title=title,
            detail=description,
            sources=src,
            theme_keys=th,
            cycle_key=cycle_key,
        )
        return {
            "target": "signal",
            "deferred": True,
            "item_id": it.id,
            "similar": sim,
            "message": "Planification validée : la proposition est conservée comme signal. Créez une proposition de révision "
            "de la planification pour l'intégrer au registre des risques.",
        }
    r = rk.create(
        session,
        e,
        author,
        origin="knowledge",
        title=title,
        description=description,
        cycle_key=ks.cycle(cycle_key),
        assertions=assertions or [],
        objective_ids=objective_ids or [],
        fact="; ".join(f"{s.get('kind')}:{s.get('id')}" for s in src),
        hypothesis="Proposition issue de la prise de connaissance : à examiner, non évaluée.",
        missing_info=["Évaluation du risque inhérent par l'auditeur"],
    )
    ln = link_for(session, e, r.id, author)
    ln.process_ids = [process_id] if process_id else []
    ln.node_refs, ln.controls, ln.sources, ln.theme_keys = refs, ctrl, src, th
    ln.causes, ln.consequences, ln.follow_up = causes, consequences, ks.clist(follow_up)
    it = ks.create_item(
        session,
        e,
        author,
        kind="risk_proposal",
        title=title,
        detail=description,
        sources=src,
        theme_keys=th,
        cycle_key=cycle_key,
    )
    it.risk_id = r.id
    ks.log(session, e, "risk_link", ln.id, "create", None, {"risk_id": r.id, "sources": src}, author)
    session.commit()
    return {
        "target": "risk",
        "id": r.id,
        "item_id": it.id,
        "link_id": ln.id,
        "status": r.status,
        "similar": sim,
    }


def update_link(
    session: Session, e: AuditEngagement, risk_id: str, author: str, **f: Any
) -> dict[str, Any] | None:
    ks.open_(e)
    bad = set(f) - set(LINK_F) | ({"reconciliations"} & set(f))
    if bad:
        raise ValidationFailure("Champ(s) non admis : " + ", ".join(sorted(bad)) + ".")
    ln = link_for(session, e, risk_id, author)
    old = {k: getattr(ln, k) for k in f}
    if "process_ids" in f:
        ks.ids_ok(session, KnProcess, ks.clist(f["process_ids"]), e, "Processus")
    if "sources" in f:
        f["sources"] = _check_sources(session, e, ks.clist(f["sources"]))
    if "theme_keys" in f:
        f["theme_keys"] = ks.themes(f["theme_keys"])
    if "controls" in f:
        for c in ks.clist(f["controls"]):
            if c.get("origin") not in CONTROL_ORIGINS or not str(c.get("text", "")).strip():
                raise ValidationFailure(
                    "Contrôle identifié : origine (prévu, déclaré, observé) et texte obligatoires."
                )
    if "node_refs" in f:
        by = {p.id: p for p in ks.live(session, KnProcess, e)}
        for n in ks.clist(f["node_refs"]):
            p = by.get(str(n.get("process_id")))
            if p is None or n.get("node_id") not in {x["id"] for x in p.nodes or []}:
                raise ValidationFailure("Activité inconnue pour ce risque.")
    for k, v in f.items():
        setattr(ln, k, v)
    ks.log(session, e, "risk_link", ln.id, "update", old, f, author)
    session.commit()
    return link_out(ln)


def link_out(ln: KnRiskLink | None) -> dict[str, Any] | None:
    return None if ln is None else {"id": ln.id, **ks.snap(ln, ["risk_id", *LINK_F])}


def reconcile(
    session: Session,
    e: AuditEngagement,
    risk_id: str,
    other_id: str,
    decision: str,
    justification: str,
    author: str,
) -> dict[str, Any]:
    """Rapprochement DOCUMENTÉ de deux risques (même / lié / distinct) : jamais de fusion automatique."""
    ks.open_(e)
    if decision not in {"same", "related", "distinct"}:
        raise ValidationFailure("Décision de rapprochement inconnue (même, lié, distinct).")
    if risk_id == other_id:
        raise ValidationFailure("Un risque ne se rapproche pas de lui-même.")
    why = cm.clean(justification, "Justification du rapprochement", 10)
    a = link_for(session, e, risk_id, author)
    b = link_for(session, e, other_id, author)
    at = ks.now().isoformat()
    for ln, other in ((a, other_id), (b, risk_id)):
        ln.reconciliations = [
            *(ln.reconciliations or []),
            {"other_risk_id": other, "decision": decision, "by": author, "at": at, "justification": why},
        ]
    ks.log(session, e, "risk_link", a.id, f"reconcile_{decision}", None, {"other": other_id}, author, why)
    session.commit()
    return {
        "risk_id": risk_id,
        "other_risk_id": other_id,
        "decision": decision,
        "note": "Aucune fusion effectuée : utilisez la fonction de fusion du registre des risques si l'auditeur la juge nécessaire.",
    }


def assess(session: Session, e: AuditEngagement, risk_id: str, author: str, **f: Any) -> dict[str, Any]:
    """Appréciation motivée par l'auditeur (niveau inhérent + justification) via le registre existant : aucune valeur
    arbitraire, aucun risque résiduel."""
    bad = set(f) - set(ASSESS_F)
    if bad:
        raise ValidationFailure("Champ(s) non admis : " + ", ".join(sorted(bad)) + ".")
    r = rk.update(session, e, risk_id, author, **f)
    return risk_out(session, e, r)


def decide(
    session: Session, e: AuditEngagement, risk_id: str, status: str, author: str, comment: str | None
) -> dict[str, Any]:
    r = rk.decide(session, e, risk_id, status, author, comment)
    return risk_out(session, e, r)


def history(session: Session, e: AuditEngagement, risk_id: str) -> list[dict[str, Any]]:
    """Modifications, rapprochements et décisions d'un risque (piste d'audit existante)."""
    ln = session.scalars(
        select(KnRiskLink).where(KnRiskLink.engagement_id == e.id, KnRiskLink.risk_id == risk_id)
    ).first()
    ids = [risk_id] + ([ln.id] if ln else [])
    rows = session.scalars(
        select(PlanEvent)
        .where(PlanEvent.engagement_id == e.id, PlanEvent.entity_id.in_(ids))
        .order_by(PlanEvent.created_at)
    )
    return [
        {
            "at": ev.created_at.isoformat(),
            "entity": ev.entity,
            "action": ev.action,
            "author": ev.author,
            "justification": ev.justification,
            "old": ev.old,
            "new": ev.new,
        }
        for ev in rows
    ]


def risk_out(session: Session, e: AuditEngagement, r: PlanRisk) -> dict[str, Any]:
    ln = session.scalars(
        select(KnRiskLink).where(KnRiskLink.engagement_id == e.id, KnRiskLink.risk_id == r.id)
    ).first()
    return {
        "id": r.id,
        "title": r.title,
        "description": r.description,
        "cycle_key": r.cycle_key,
        "origin": r.origin,
        "status": r.status,
        "stage": stage_of(r),
        "stage_label": STAGES[stage_of(r)],
        "assertions": r.assertions,
        "objective_ids": r.objective_ids,
        "inherent_level": r.inherent_level,
        "rationale": r.rationale,
        "missing_info": r.missing_info,
        "decided_by": r.decided_by,
        "link": link_out(ln),
        "residual_risk": None,
    }


def register(session: Session, e: AuditEngagement, knowledge_only: bool = False) -> dict[str, Any]:
    """Registre UNIQUE actualisé (risques de l'étape I et de l'étape II), avec signaux et propositions de révision."""
    rows = [
        risk_out(session, e, r)
        for r in session.scalars(
            select(PlanRisk).where(PlanRisk.engagement_id == e.id).order_by(PlanRisk.created_at)
        )
    ]
    if knowledge_only:
        rows = [x for x in rows if x["origin"] == "knowledge" or x["link"]]
    for x in rows:
        if x["stage"] == "proposal":  # aide au rapprochement : signalement seulement, jamais de fusion
            x["similar"] = similar(
                session,
                e,
                title=x["title"],
                cycle_key=x["cycle_key"],
                assertions=x["assertions"],
                theme_keys=(x["link"] or {}).get("theme_keys"),
                exclude_id=x["id"],
                sources=(x["link"] or {}).get("sources"),
            )
    return {
        "risks": rows,
        "counts": {s: sum(1 for x in rows if x["stage"] == s) for s in STAGES if s != "signal"},
        "signals": [x for x in ks.items(session, e, "risk_signal") if x["status"] in {"open", "in_progress"}],
        "plan_revisions": ks.items(session, e, "plan_revision"),
        "stages": STAGES,
        "note": NOTE,
    }


def propose_plan_revision(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    reason: str,
    impacts: list[str],
    risk_ids: list[str],
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Proposition de révision de la planification (périmètre, objectifs, cycles, calendrier) : n'est JAMAIS appliquée
    silencieusement ; l'acceptation ouvre une révision avec justification, la validation reste explicite."""
    ks.open_(e)
    bad = [i for i in impacts if i not in IMPACTS]
    if bad or not impacts:
        raise ValidationFailure("Indiquez au moins un impact : périmètre, objectifs, cycles ou calendrier.")
    why = cm.clean(reason, "Motif de la révision", 10)
    src: list[dict[str, Any]] = [{"kind": "impact", "id": i} for i in impacts]
    for rid in risk_ids:
        cm.get_row(session, PlanRisk, rid, e, "Risque")
        src.append({"kind": "risk", "id": rid})
    src += _check_sources(session, e, ks.clist(sources))
    it = ks.create_item(session, e, author, kind="plan_revision", title=title, detail=why, sources=src)
    return {"id": it.id, "status": it.status, "impacts": [IMPACTS[i] for i in impacts]}


def decide_plan_revision(
    session: Session, e: AuditEngagement, item_id: str, accept: bool, justification: str, author: str
) -> dict[str, Any]:
    """Décision EXPLICITE de l'auditeur : accepter ouvre une révision de la planification validée (justifiée) ;
    refuser clôt la proposition avec motif. Dans les deux cas, la décision est tracée."""
    ks.open_(e)
    it = ks.get(session, KnItem, item_id, e, "Proposition de révision")
    if it.kind != "plan_revision":
        raise ValidationFailure("Cet élément n'est pas une proposition de révision.")
    if it.status in {"resolved", "dropped"}:
        raise ConflictError("Proposition déjà traitée.")
    why = cm.clean(justification, "Justification", 10)
    opened = False
    if accept and _plan_validated(session, e):
        lc.revise(session, e, author, f"{it.title} — {why}")
        opened = True
    ks.update_item(session, e, item_id, author, status="resolved" if accept else "dropped", resolution=why)
    return {
        "id": item_id,
        "decision": "accepted" if accept else "rejected",
        "revision_opened": opened,
        "note": "La planification n'est modifiée que par l'auditeur ; la révision doit ensuite être validée normalement.",
    }
