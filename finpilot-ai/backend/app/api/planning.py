"""API de la planification de mission : périmètre, objectifs, risques, calendrier, équipe, agent, validation, PDF.

Toutes les routes sont rattachées à UNE mission (`/organizations/{org}/audits/{aid}/planning/...`). Les auteurs sont
déclaratifs (application locale sans authentification). Les modifications sont refusées sur un dossier client archivé.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.ai.client import LLMClient
from app.api.ai import get_llm_client
from app.audit import planning as audit_pl
from app.audit import service as svc
from app.core.errors import AppError, ConflictError
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AuditEngagement
from app.planning import agent as ag
from app.planning import checklist as cl
from app.planning import common as cm
from app.planning import coverage as cv
from app.planning import impact as imp
from app.planning import library as lib
from app.planning import lifecycle as lc
from app.planning import mapping as mp
from app.planning import objectives as ob
from app.planning import pdf as ppdf
from app.planning import replan as rpl
from app.planning import risk_ops as rops
from app.planning import risks as rk
from app.planning import scheduler as sch_
from app.planning import scope as sc
from app.planning import tasks as tk
from app.planning import team as tm
from app.planning import validation as val
from app.planning import xlsx_export as xl

router = APIRouter(tags=["planning"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/plan"  # « /planning » existe déjà (seuils de signification)
Author = Annotated[str, Field(min_length=1, max_length=100)]


def _mission(db: Session, org_id: str, aid: str, write: bool = False) -> AuditEngagement:
    if write and get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")
    return svc.get_engagement(db, org_id, aid)


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- bibliothèques et synthèse ----------


@router.get("/planning/library")
def library() -> dict[str, Any]:
    return {
        "note": lib.LIBRARY_NOTE,
        "mission_statuses": lib.MISSION_STATUSES,
        "engagement_types": {k: {"label": v[0], "supported": v[1]} for k, v in lib.ENGAGEMENT_TYPES.items()},
        "cycle_statuses": lib.CYCLE_STATUSES,
        "levels": lib.LEVELS,
        "priorities": lib.PRIORITIES,
        "assertions": lib.ASSERTIONS,
        "cycles": [{"key": c["key"], "label": c["label"], "prefixes": c["prefixes"]} for c in lib.CYCLES],
        "roles": lib.ROLES,
        "experience": list(lib.EXPERIENCE_RANK),
        "work_types": lib.WORK_TYPES,
        "steps": lib.STEPS,
        "risk_categories": lib.RISK_CATEGORIES,
        "risk_factors": lib.RISK_FACTORS,
        "doc_kinds": lib.DOC_KINDS,
        "entity_fields": {k: {"label": v[0], "level": v[1]} for k, v in lib.ENTITY_FIELDS.items()},
        "benchmarks": {k: v[0] for k, v in audit_pl.BENCHMARKS.items()},
        "agent_tools": sorted(ag.REGISTRY),
    }


@router.get(Base)
def summary(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    out = lc.summary(db, e)
    db.commit()  # le dossier de planification est créé à la première lecture
    return out


@router.get(f"{Base}/events")
def events(org_id: str, aid: str, db: Db, limit: Annotated[int, Query(ge=1, le=500)] = 100) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {
        "events": [
            {
                "id": x.id,
                "entity": x.entity,
                "entity_id": x.entity_id,
                "action": x.action,
                "old": x.old,
                "new": x.new,
                "origin": x.origin,
                "author": x.author,
                "justification": x.justification,
                "plan_version": x.plan_version,
                "impacted": x.impacted,
                "created_at": x.created_at.isoformat(),
            }
            for x in cm.events(db, e, limit)
        ],
        "note": cm.DECLARATIVE_NOTE,
    }


# ---------- module 1 : périmètre ----------


class HeaderIn(_B):
    author: Author
    reference: str | None = Field(default=None, max_length=60)
    engagement_type: str | None = None
    responsible: str | None = Field(default=None, max_length=100)
    deadline: date | None = None
    general_objective: str | None = Field(default=None, max_length=2000)
    settings: dict[str, Any] | None = None


class EntityIn(_B):
    author: Author
    profile: dict[str, str | None]


class CycleIn(_B):
    author: Author
    status: str | None = None
    justification: str | None = Field(default=None, max_length=2000)
    comment: str | None = Field(default=None, max_length=2000)
    prefixes: list[str] | None = Field(default=None, max_length=60)
    entities: list[str] | None = Field(default=None, max_length=40)
    particularities: str | None = Field(default=None, max_length=2000)
    description: str | None = Field(default=None, max_length=2000)


class CustomCycleIn(_B):
    author: Author
    key: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=120)
    prefixes: list[str] = Field(default_factory=list, max_length=60)
    description: str | None = None


class DocIn(_B):
    author: Author
    kind: str
    name: str = Field(min_length=1, max_length=255)
    doc_date: date | None = None
    fiscal_year: str | None = Field(default=None, max_length=20)
    source: str | None = Field(default=None, max_length=200)
    version: str | None = Field(default=None, max_length=40)
    reference: str | None = Field(default=None, max_length=100)
    batch_id: str | None = None
    document_id: str | None = None


class AuthorOnly(_B):
    author: Author
    note: str | None = Field(default=None, max_length=2000)


@router.get(f"{Base}/scope")
def scope_view(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    out = sc.scope_overview(db, e)
    db.commit()
    return out


@router.put(f"{Base}/header")
def put_header(org_id: str, aid: str, body: HeaderIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    sc.set_header(
        db,
        e,
        body.author,
        reference=body.reference,
        engagement_type=body.engagement_type,
        responsible=body.responsible,
        deadline=body.deadline,
        general_objective=body.general_objective,
        settings=body.settings,
    )
    return sc.scope_overview(db, e)


@router.put(f"{Base}/entity")
def put_entity(org_id: str, aid: str, body: EntityIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    sc.set_entity(db, e, body.profile, body.author)
    return sc.scope_overview(db, e)


@router.post(f"{Base}/cycles/seed", status_code=201)
def seed_cycles(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return {"added": sc.seed_cycles(db, e, body.author), "note": lib.LIBRARY_NOTE}


@router.post(f"{Base}/cycles", status_code=201)
def add_cycle(org_id: str, aid: str, body: CustomCycleIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sc.cycle_out(
        sc.add_custom_cycle(db, e, body.key, body.label, body.prefixes, body.author, body.description)
    )


@router.patch(f"{Base}/cycles/{{key}}")
def patch_cycle(org_id: str, aid: str, key: str, body: CycleIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sc.set_cycle(
        db,
        e,
        key,
        body.author,
        status=body.status,
        justification=body.justification,
        comment=body.comment,
        prefixes=body.prefixes,
        entities=body.entities,
        particularities=body.particularities,
        description=body.description,
    )


@router.post(f"{Base}/cycles/{{key}}/validate-exclusion")
def validate_exclusion(org_id: str, aid: str, key: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sc.cycle_out(sc.validate_exclusion(db, e, key, body.author))


@router.get(f"{Base}/cycles/{{key}}/impact")
def cycle_impact(org_id: str, aid: str, key: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    sc.get_cycle(db, e, key)
    return imp.cycle_inclusion_impact(db, e, key)


class CurrencyDecisionIn(_B):
    author: Author
    note: str = Field(min_length=20, max_length=2000)


@router.get(f"{Base}/currency")
def currency_exclusions(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    """Données en devise étrangère exclues : montants par devise, analyses affectées, décision documentée."""
    return sc.foreign_currency(db, _mission(db, org_id, aid))


@router.post(f"{Base}/currency-decision")
def currency_decision(org_id: str, aid: str, body: CurrencyDecisionIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sc.decide_currency(db, e, body.note, body.author)


@router.get(f"{Base}/mapping")
def mapping(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return sc.account_mapping(db, _mission(db, org_id, aid))


class MappingOverrideIn(_B):
    author: Author
    accounts: list[str] = Field(min_length=1, max_length=2000)
    cycle_key: str = Field(min_length=1, max_length=40)
    justification: str = Field(min_length=10, max_length=2000)
    provisional: bool = False


class MappingClearIn(_B):
    author: Author
    accounts: list[str] = Field(min_length=1, max_length=2000)
    justification: str | None = Field(default=None, max_length=2000)


@router.get(f"{Base}/mapping/accounts")
def mapping_accounts(
    org_id: str,
    aid: str,
    db: Db,
    q: str | None = Query(default=None, max_length=100),
    cycle: str | None = None,
    status: Literal["auto", "custom", "to_confirm", "unrecognised"] | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Comptes avec leur rattachement (recherche par numéro ou libellé, filtres cycle / état, pagination)."""
    return mp.list_accounts(
        db, _mission(db, org_id, aid), q=q, cycle=cycle, status=status, limit=limit, offset=offset
    )


@router.put(f"{Base}/mapping/overrides")
def mapping_override(org_id: str, aid: str, body: MappingOverrideIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return mp.set_overrides(
        db, e, body.accounts, body.cycle_key, body.justification, body.author, body.provisional
    )


@router.post(f"{Base}/mapping/overrides/clear")
def mapping_override_clear(org_id: str, aid: str, body: MappingClearIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return mp.clear_overrides(db, e, body.accounts, body.author, body.justification)


@router.get(f"{Base}/mapping/history")
def mapping_history(org_id: str, aid: str, db: Db, account: str | None = None) -> dict[str, Any]:
    return {"events": mp.history(db, _mission(db, org_id, aid), account)}


# ---------- checklist documentaire ----------


class ChecklistIn(_B):
    author: Author
    title: str = Field(min_length=3, max_length=200)
    cycle_key: str | None = None
    reason: str = Field(min_length=5, max_length=1000)
    due_date: date | None = None


class ChecklistPatch(_B):
    author: Author
    status: (
        Literal["expected", "requested", "received", "incomplete", "validated", "not_applicable"] | None
    ) = None
    requested_on: date | None = None
    received_on: date | None = None
    due_date: date | None = None
    comment: str | None = Field(default=None, max_length=2000)
    title: str | None = Field(default=None, max_length=200)
    plan_document_id: str | None = None


@router.get(f"{Base}/checklist")
def checklist(
    org_id: str, aid: str, db: Db, missing: bool = False, cycle: str | None = None
) -> dict[str, Any]:
    return cl.listing(db, _mission(db, org_id, aid), only_missing=missing, cycle=cycle)


@router.post(f"{Base}/checklist/generate", status_code=201)
def checklist_generate(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return {"added": cl.generate(db, e, body.author)}


@router.post(f"{Base}/checklist", status_code=201)
def checklist_add(org_id: str, aid: str, body: ChecklistIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    i = cl.add(
        db,
        e,
        body.author,
        title=body.title,
        cycle_key=body.cycle_key,
        reason=body.reason,
        due_date=body.due_date,
    )
    return {"id": i.id}


@router.patch(f"{Base}/checklist/{{iid}}")
def checklist_update(org_id: str, aid: str, iid: str, body: ChecklistPatch, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    ch = body.model_dump(exclude_unset=True, exclude={"author"})
    i = cl.update(db, e, iid, body.author, ch)
    return {"id": i.id, "status": i.status}


@router.delete(f"{Base}/checklist/{{iid}}")
def checklist_remove(org_id: str, aid: str, iid: str, author: Author, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    cl.remove(db, e, iid, author)
    return {"removed": iid}


@router.get(f"{Base}/documents")
def list_docs(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return {"documents": sc.documents(db, _mission(db, org_id, aid)), "kinds": lib.DOC_KINDS}


@router.post(f"{Base}/documents", status_code=201)
def add_doc(org_id: str, aid: str, body: DocIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    d = sc.add_document(
        db,
        e,
        body.author,
        kind=body.kind,
        name=body.name,
        doc_date=body.doc_date,
        fiscal_year=body.fiscal_year,
        source=body.source,
        version=body.version,
        reference=body.reference,
        batch_id=body.batch_id,
        document_id=body.document_id,
    )
    return next(x for x in sc.documents(db, e) if x["id"] == d.id)


@router.post(f"{Base}/documents/auto", status_code=201)
def auto_docs(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return {"added": sc.auto_documents(db, e, body.author)}


@router.post(f"{Base}/documents/{{did}}/remove")
def remove_doc(org_id: str, aid: str, did: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    sc.remove_document(db, e, did, body.author)
    return {"removed": did}


# ---------- module 2 : objectifs ----------


class ObjectiveIn(_B):
    author: Author
    title: str = Field(min_length=1, max_length=300)
    cycle_key: str | None = None
    assertions: list[str] = Field(default_factory=list, max_length=9)
    justification: str | None = Field(default=None, max_length=2000)
    priority: str = "medium"
    description: str | None = Field(default=None, max_length=2000)


class ObjectivePatch(_B):
    author: Author
    title: str | None = Field(default=None, max_length=300)
    cycle_key: str | None = None
    assertions: list[str] | None = Field(default=None, max_length=9)
    justification: str | None = Field(default=None, max_length=2000)
    priority: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    comment: str | None = Field(default=None, max_length=2000)


class DecisionIn(_B):
    author: Author
    status: str
    comment: str | None = Field(default=None, max_length=2000)


class BulkRiskDecisionIn(_B):
    author: Author
    ids: list[str] = Field(min_length=1, max_length=200)
    status: Literal["rejected", "provisional"]
    comment: str = Field(min_length=10, max_length=2000)
    inherent_level: str | None = None


class CoverageIn(_B):
    author: Author
    status: Literal["auto", "not_applicable", "provisional"]
    note: str | None = Field(default=None, max_length=2000)


class ExcludedRiskIn(_B):
    author: Author
    kind: Literal["reintegrate", "transversal", "justified"]
    note: str = Field(min_length=10, max_length=2000)
    task_id: str | None = None


@router.post(f"{Base}/risks/{{rid}}/excluded-cycle-decision")
def excluded_risk_decision(org_id: str, aid: str, rid: str, body: ExcludedRiskIn, db: Db) -> dict[str, Any]:
    """Risque d'un cycle exclu : réintégrer le cycle, répondre par un travail transversal ou justifier le maintien."""
    e = _mission(db, org_id, aid, True)
    return cv.decide_excluded_risk(db, e, rid, body.kind, body.note, body.author, body.task_id)


class RiskMergeIn(_B):
    author: Author
    ids: list[str] = Field(min_length=2, max_length=20)
    title: str = Field(min_length=3, max_length=300)
    justification: str = Field(min_length=10, max_length=2000)


class RiskPart(_B):
    title: str = Field(min_length=3, max_length=300)
    assertions: list[str] = Field(default_factory=list, max_length=9)
    accounts: list[str] | None = None
    evidence_indexes: list[int] = Field(default_factory=list)
    task_ids: list[str] = Field(default_factory=list)


class RiskSplitIn(_B):
    author: Author
    parts: list[RiskPart] = Field(min_length=2, max_length=10)
    justification: str = Field(min_length=10, max_length=2000)


@router.post(f"{Base}/risks/merge", status_code=201)
def risks_merge(org_id: str, aid: str, body: RiskMergeIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    m = rops.merge(db, e, body.ids, body.title, body.justification, body.author)
    return rk.out(db, m, cm.current_version_id(db, e))


@router.post(f"{Base}/risks/{{rid}}/split", status_code=201)
def risk_split(org_id: str, aid: str, rid: str, body: RiskSplitIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    parts = [p.model_dump(exclude_none=True) for p in body.parts]
    made = rops.split(db, e, rid, parts, body.justification, body.author)
    return {"risks": [rk.out(db, r, cm.current_version_id(db, e)) for r in made]}


@router.get(f"{Base}/analysis/comparison")
def analysis_comparison(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    """Nouvelle analyse comparée à la précédente : signaux nouveaux / disparus / modifiés, risques et travaux à réexaminer."""
    return rops.compare(db, _mission(db, org_id, aid))


class RiskGridIn(_B):
    author: Author
    mapping: dict[str, str]
    rationale: str = Field(min_length=10, max_length=2000)


@router.get("/planning/risk-grid")
def risk_grid(db: Db) -> dict[str, Any]:
    """Grille qualitative RI/RC → RND : version en vigueur, historique et missions concernées."""
    return rk.grid_history(db)


@router.put("/planning/risk-grid")
def risk_grid_set(body: RiskGridIn, db: Db) -> dict[str, Any]:
    """Nouvelle version de la grille (justifiée, auteur déclaré). N'altère jamais les évaluations déjà validées."""
    return rk.set_grid(db, body.mapping, body.rationale, body.author)


@router.get(f"{Base}/coverage")
def coverage_matrix(
    org_id: str, aid: str, db: Db, cycle: str | None = None, state: str | None = None
) -> dict[str, Any]:
    """Matrice cycle → objectif → assertion → risque → travaux → responsable / réviseur / échéance."""
    return cv.matrix(db, _mission(db, org_id, aid), cycle=cycle, state=state)


@router.post(f"{Base}/objectives/{{oid}}/coverage")
def objective_coverage(org_id: str, aid: str, oid: str, body: CoverageIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ob.out(cv.set_coverage(db, e, oid, body.status, body.note, body.author))


@router.get(f"{Base}/objectives")
def list_objectives(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    cov = ob.coverage(db, e)
    return {
        "cycle_labels": {c.key: c.label for c in sc.cycles(db, e)},
        "objectives": [ob.out(o) for o in ob.objectives(db, e)],
        "coverage": cov,
        "general_objective": cm.header(db, e).general_objective,
        "note": lib.LIBRARY_NOTE,
    }


class GenerateIn(_B):
    author: Author
    scope: Literal["adaptive", "all"] = "adaptive"


class BulkDecisionIn(_B):
    author: Author
    ids: list[str] = Field(min_length=1, max_length=200)
    status: Literal["validated", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


@router.post(f"{Base}/objectives/generate", status_code=201)
def generate_objectives(org_id: str, aid: str, body: GenerateIn, db: Db) -> dict[str, Any]:
    return ob.generate(db, _mission(db, org_id, aid, True), body.author, body.scope)


@router.post(f"{Base}/objectives/bulk-decision")
def bulk_decide_objectives(org_id: str, aid: str, body: BulkDecisionIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ob.decide_many(db, e, body.ids, body.status, body.author, body.comment)


@router.post(f"{Base}/objectives", status_code=201)
def add_objective(org_id: str, aid: str, body: ObjectiveIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ob.out(
        ob.create(
            db,
            e,
            body.author,
            title=body.title,
            cycle_key=body.cycle_key,
            assertions=body.assertions,
            justification=body.justification,
            priority=body.priority,
            description=body.description,
        )
    )


@router.patch(f"{Base}/objectives/{{oid}}")
def patch_objective(org_id: str, aid: str, oid: str, body: ObjectivePatch, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.model_dump(exclude={"author"}, exclude_unset=True)
    return ob.out(ob.update(db, e, oid, body.author, **f))


@router.post(f"{Base}/objectives/{{oid}}/decision")
def decide_objective(org_id: str, aid: str, oid: str, body: DecisionIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ob.out(ob.decide(db, e, oid, body.status, body.author, body.comment))


@router.post(f"{Base}/objectives/{{oid}}/delete")
def delete_objective(org_id: str, aid: str, oid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    ob.delete(db, _mission(db, org_id, aid, True), oid, body.author)
    return {"deleted": oid}


# ---------- module 3 : risques ----------


class AnalysisIn(_B):
    author: Author
    variation_pct: Decimal | None = Field(default=None, gt=0, le=1000)


class MaterialityIn(_B):
    author: Author
    plan: audit_pl.MaterialityPlan


class SpecificIn(_B):
    author: Author
    label: str = Field(min_length=1, max_length=120)
    prefixes: list[str] = Field(default_factory=list, max_length=30)
    amount: Decimal = Field(gt=0)
    justification: str = Field(min_length=10, max_length=2000)


class RiskIn(_B):
    author: Author
    title: str = Field(min_length=1, max_length=300)
    cycle_key: str | None = None
    description: str | None = Field(default=None, max_length=3000)
    category: str = "other"
    accounts: list[str] = Field(default_factory=list, max_length=50)
    assertions: list[str] = Field(default_factory=list, max_length=9)
    objective_ids: list[str] = Field(default_factory=list, max_length=50)
    factors: list[str] = Field(default_factory=list, max_length=20)
    inherent_level: str = "not_assessed"
    rationale: str | None = Field(default=None, max_length=3000)
    fact: str | None = Field(default=None, max_length=3000)
    hypothesis: str | None = Field(default=None, max_length=3000)
    response: str | None = Field(default=None, max_length=3000)
    missing_info: list[str] = Field(default_factory=list, max_length=30)


class RiskPatch(_B):
    author: Author
    title: str | None = Field(default=None, max_length=300)
    cycle_key: str | None = None
    description: str | None = Field(default=None, max_length=3000)
    category: str | None = None
    accounts: list[str] | None = None
    assertions: list[str] | None = None
    objective_ids: list[str] | None = None
    factors: list[str] | None = None
    inherent_level: str | None = None
    control_level: str | None = None
    detection_level: str | None = None
    rationale: str | None = Field(default=None, max_length=3000)
    hypothesis: str | None = Field(default=None, max_length=3000)
    response: str | None = Field(default=None, max_length=3000)
    missing_info: list[str] | None = None


class SignificantIn(_B):
    author: Author
    significant: bool
    justification: str = Field(default="", max_length=3000)


@router.get(f"{Base}/analysis")
def get_analysis(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"analysis": rk.stored_preliminary(db, e)}


@router.post(f"{Base}/analysis/run")
def run_analysis(org_id: str, aid: str, body: AnalysisIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    rk.run_preliminary(db, e, body.author, body.variation_pct)
    return {"analysis": rk.stored_preliminary(db, e)}


@router.get(f"{Base}/materiality")
def get_materiality(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return rk.materiality_view(db, _mission(db, org_id, aid))


@router.put(f"{Base}/materiality")
def put_materiality(org_id: str, aid: str, body: MaterialityIn, db: Db) -> dict[str, Any]:
    return rk.set_materiality(db, _mission(db, org_id, aid, True), body.plan, body.author)


@router.post(f"{Base}/materiality/specific", status_code=201)
def add_specific(org_id: str, aid: str, body: SpecificIn, db: Db) -> dict[str, Any]:
    return rk.add_specific_threshold(
        db,
        _mission(db, org_id, aid, True),
        body.label,
        body.prefixes,
        body.amount,
        body.justification,
        body.author,
    )


@router.get(f"{Base}/risks")
def list_risks(
    org_id: str,
    aid: str,
    db: Db,
    cycle: str | None = None,
    category: str | None = None,
    level: str | None = None,
    status: str | None = None,
    assertion: str | None = None,
) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return rk.matrix(
        db,
        e,
        {"cycle": cycle, "category": category, "level": level, "status": status, "assertion": assertion},
    )


@router.post(f"{Base}/risks", status_code=201)
def add_risk(org_id: str, aid: str, body: RiskIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.model_dump(exclude={"author"})
    return rk.out(db, rk.create(db, e, body.author, origin="manual", **f), cm.current_version_id(db, e))


@router.patch(f"{Base}/risks/{{rid}}")
def patch_risk(org_id: str, aid: str, rid: str, body: RiskPatch, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.model_dump(exclude={"author"}, exclude_unset=True)
    return rk.out(db, rk.update(db, e, rid, body.author, **f), cm.current_version_id(db, e))


@router.post(f"{Base}/risks/bulk-decision")
def bulk_decide_risks(org_id: str, aid: str, body: BulkRiskDecisionIn, db: Db) -> dict[str, Any]:
    """Rejet motivé ou évaluation provisoire documentée, appliqués explicitement à une sélection de propositions."""
    e = _mission(db, org_id, aid, True)
    return rk.bulk_decide(db, e, body.ids, body.status, body.author, body.comment, body.inherent_level)


@router.post(f"{Base}/risks/{{rid}}/decision")
def decide_risk(org_id: str, aid: str, rid: str, body: DecisionIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rk.out(
        db, rk.decide(db, e, rid, body.status, body.author, body.comment), cm.current_version_id(db, e)
    )


@router.post(f"{Base}/risks/{{rid}}/significant")
def significant_risk(org_id: str, aid: str, rid: str, body: SignificantIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rk.out(
        db,
        rk.set_significant(db, e, rid, body.significant, body.justification, body.author),
        cm.current_version_id(db, e),
    )


@router.get(f"{Base}/risks/{{rid}}/impact")
def risk_impact(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return imp.risk_change_impact(db, _mission(db, org_id, aid), rid)


# ---------- module 4 : calendrier ----------


class TaskIn(_B):
    author: Author
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=3000)
    step: str = "tests"
    work_type: str = "other"
    cycle_keys: list[str] = Field(default_factory=list, max_length=20)
    objective_ids: list[str] = Field(default_factory=list, max_length=50)
    risk_ids: list[str] = Field(default_factory=list, max_length=50)
    deliverable: str | None = Field(default=None, max_length=300)
    start_date: date | None = None
    end_date: date | None = None
    hours: Decimal | None = Field(default=None, gt=0)
    priority: str = "medium"
    review_required: bool = True
    depends_on: list[str] = Field(default_factory=list, max_length=50)
    required_skills: list[str] = Field(default_factory=list, max_length=20)
    desirable_skills: list[str] = Field(default_factory=list, max_length=20)
    min_experience: str | None = None
    comment: str | None = Field(default=None, max_length=2000)


class TaskPatch(_B):
    author: Author
    title: str | None = Field(default=None, max_length=300)
    description: str | None = None
    step: str | None = None
    work_type: str | None = None
    cycle_keys: list[str] | None = None
    objective_ids: list[str] | None = None
    risk_ids: list[str] | None = None
    deliverable: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    hours: Decimal | None = None
    priority: str | None = None
    review_required: bool | None = None
    depends_on: list[str] | None = None
    required_skills: list[str] | None = None
    desirable_skills: list[str] | None = None
    min_experience: str | None = None
    comment: str | None = None
    status: str | None = None
    confirm_move: bool = False


class DatesIn(_B):
    author: Author
    proposals: list[dict[str, str]]


@router.get(f"{Base}/tasks")
def list_tasks(
    org_id: str, aid: str, db: Db, cycle: str | None = None, owner: str | None = None
) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    rows = [tk.out(t) for t in tk.tasks(db, e)]
    if cycle:
        rows = [t for t in rows if cycle in t["cycle_keys"]]
    if owner:
        rows = [t for t in rows if t["owner_id"] == owner]
    return {
        "tasks": rows,
        "check": tk.check(db, e),
        "settings": cm.settings(cm.header(db, e)),
        "cycle_labels": {c.key: c.label for c in sc.cycles(db, e)},
    }


@router.post(f"{Base}/tasks/generate", status_code=201)
def generate_tasks(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    return tk.generate_program(db, _mission(db, org_id, aid, True), body.author)


@router.post(f"{Base}/tasks", status_code=201)
def add_task(org_id: str, aid: str, body: TaskIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return tk.out(tk.create(db, e, body.author, **body.model_dump(exclude={"author"})))


@router.patch(f"{Base}/tasks/{{tid}}")
def patch_task(org_id: str, aid: str, tid: str, body: TaskPatch, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.model_dump(exclude={"author", "confirm_move"}, exclude_unset=True)
    return tk.out(tk.update(db, e, tid, body.author, confirm_move=body.confirm_move, **f))


@router.get(f"{Base}/schedule/check")
def schedule_check(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return tk.check(db, _mission(db, org_id, aid))


@router.post(f"{Base}/schedule/propose")
def schedule_propose(
    org_id: str, aid: str, db: Db, start: date | None = None, include_dated: bool = False
) -> dict[str, Any]:
    return tk.propose_schedule(db, _mission(db, org_id, aid), start, include_dated)


@router.post(f"{Base}/schedule/apply")
def schedule_apply(org_id: str, aid: str, body: DatesIn, db: Db) -> dict[str, Any]:
    return tk.apply_dates(db, _mission(db, org_id, aid, True), body.proposals, body.author)


# ---------- module 5 : équipe ----------


class AuditorIn(_B):
    name: str = Field(min_length=1, max_length=150)
    function: str | None = Field(default=None, max_length=100)
    experience: str = "unknown"
    skills: list[str] = Field(default_factory=list, max_length=40)
    verified_skills: list[str] = Field(default_factory=list, max_length=40)
    specialisations: list[str] = Field(default_factory=list, max_length=20)
    hours_per_day: Decimal | None = Field(default=None, ge=1, le=16)
    weekdays: list[int] | None = None
    comment: str | None = Field(default=None, max_length=1000)


class AuditorPatch(_B):
    name: str | None = Field(default=None, max_length=150)
    function: str | None = None
    experience: str | None = None
    skills: list[str] | None = None
    verified_skills: list[str] | None = None
    specialisations: list[str] | None = None
    hours_per_day: Decimal | None = Field(default=None, ge=1, le=16)
    weekdays: list[int] | None = None
    unavailability: list[dict[str, str]] | None = None
    conflicts: list[dict[str, Any]] | None = None
    comment: str | None = None
    active: bool | None = None


class MemberIn(_B):
    author: Author
    auditor_id: str
    role: str
    cycle_keys: list[str] = Field(default_factory=list, max_length=20)


class MemberPatch(_B):
    author: Author
    role: str | None = None
    cycle_keys: list[str] | None = None


class IndepIn(_B):
    by: Author
    note: str | None = Field(default=None, max_length=2000)


class AssignIn(_B):
    author: Author
    owner_id: str | None = None
    contributor_ids: list[str] | None = None
    reviewer_id: str | None = None
    clear_owner: bool = False
    clear_reviewer: bool = False


@router.get("/planning/auditors")
def list_auditors(db: Db) -> dict[str, Any]:
    return {
        "auditors": [tm.auditor_out(a) for a in tm.auditors(db)],
        "note": "Profil professionnel réutilisable ; ce n'est pas un compte d'accès.",
    }


@router.post("/planning/auditors", status_code=201)
def create_auditor(body: AuditorIn, db: Db) -> dict[str, Any]:
    return tm.auditor_out(tm.create_auditor(db, **body.model_dump()))


@router.patch("/planning/auditors/{auditor_id}")
def patch_auditor(auditor_id: str, body: AuditorPatch, db: Db) -> dict[str, Any]:
    return tm.auditor_out(tm.update_auditor(db, auditor_id, **body.model_dump(exclude_unset=True)))


@router.get(f"{Base}/team")
def get_team(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {
        "cycle_labels": {c.key: c.label for c in sc.cycles(db, e)},
        "members": [tm.member_out(db, m, e) for m in tm.members(db, e)],
        "roles": lib.ROLES,
        "note": tm.INDEPENDENCE_NOTE,
    }


@router.post(f"{Base}/team", status_code=201)
def add_member(org_id: str, aid: str, body: MemberIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return tm.member_out(
        db, tm.add_member(db, e, body.auditor_id, body.role, body.author, body.cycle_keys), e
    )


@router.patch(f"{Base}/team/{{mid}}")
def patch_member(org_id: str, aid: str, mid: str, body: MemberPatch, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return tm.member_out(
        db, tm.set_member(db, e, mid, body.author, role=body.role, cycle_keys=body.cycle_keys), e
    )


@router.post(f"{Base}/team/{{mid}}/independence")
def independence(org_id: str, aid: str, mid: str, body: IndepIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return tm.member_out(db, tm.declare_independence(db, e, mid, body.by, body.note), e)


@router.post(f"{Base}/team/{{mid}}/remove")
def remove_member(org_id: str, aid: str, mid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    tm.remove_member(db, _mission(db, org_id, aid, True), mid, body.author)
    return {"removed": mid}


@router.post(f"{Base}/tasks/{{tid}}/assign")
def assign_task(org_id: str, aid: str, tid: str, body: AssignIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return tm.assign(
        db,
        e,
        tid,
        body.author,
        owner_id=body.owner_id,
        contributor_ids=body.contributor_ids,
        reviewer_id=body.reviewer_id,
        clear_owner=body.clear_owner,
        clear_reviewer=body.clear_reviewer,
    )


@router.get(f"{Base}/workload")
def workload(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return tm.workload(db, _mission(db, org_id, aid))


class AllocApplyIn(_B):
    author: Author
    items: list[dict[str, str]] = Field(min_length=1, max_length=300)  # {task_id, owner_id}


@router.post(f"{Base}/allocation/apply")
def apply_allocation(org_id: str, aid: str, body: AllocApplyIn, db: Db) -> dict[str, Any]:
    """Applique les affectations proposées, une par une, avec les contrôles unitaires (indisponibilité, conflit...) ;
    celles qui sont refusées sont listées avec leur motif, les autres sont appliquées."""
    e = _mission(db, org_id, aid, True)
    done: list[str] = []
    refused: list[dict[str, str]] = []
    for it in body.items:
        try:
            tm.assign(db, e, it["task_id"], body.author, owner_id=it["owner_id"])
            done.append(it["task_id"])
        except AppError as exc:
            db.rollback()
            refused.append({"task_id": it["task_id"], "reason": exc.message})
    return {"done": done, "refused": refused}


class ReviewersApplyIn(_B):
    author: Author
    items: list[dict[str, str]] = Field(min_length=1, max_length=300)  # {task_id, reviewer_id}


@router.get(f"{Base}/reviewers")
def reviewers_proposal(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return tm.propose_reviewers(db, _mission(db, org_id, aid))


@router.post(f"{Base}/reviewers/apply")
def apply_reviewers(org_id: str, aid: str, body: ReviewersApplyIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    done: list[str] = []
    refused: list[dict[str, str]] = []
    for it in body.items:
        try:
            tm.assign(db, e, it["task_id"], body.author, reviewer_id=it["reviewer_id"])
            done.append(it["task_id"])
        except AppError as exc:
            db.rollback()
            refused.append({"task_id": it["task_id"], "reason": exc.message})
    return {"done": done, "refused": refused}


@router.get(f"{Base}/allocation")
def allocation(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return tm.propose_allocation(db, _mission(db, org_id, aid))


@router.get(f"{Base}/schedule/critical-path")
def schedule_critical_path(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    """Chemin critique (dépendances et durées) et marges ; l'écart avec les dates réelles est exposé à part."""
    e = _mission(db, org_id, aid)
    return sch_.critical_path(tk.items_of(tk.tasks(db, e)), tk.calendar(db, e), tk.team_people(db, e))


@router.get(f"{Base}/impact/unavailability/replan")
def replan_unavailability(
    org_id: str, aid: str, auditor_id: str, start: date, end: date, db: Db, allow_confirmed: bool = False
) -> dict[str, Any]:
    """Replanification locale (lecture seule) : réaffecter, décaler ou signaler un conflit irrésoluble."""
    return rpl.replan_unavailability(db, _mission(db, org_id, aid), auditor_id, start, end, allow_confirmed)


@router.get(f"{Base}/impact/unavailability")
def impact_unavailability(
    org_id: str, aid: str, db: Db, auditor_id: str, start: date, end: date
) -> dict[str, Any]:
    return imp.unavailability_impact(db, _mission(db, org_id, aid), auditor_id, start, end)


@router.get(f"{Base}/impact/data")
def impact_data(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    out = imp.data_change_impact(db, e)
    return out


# ---------- agent et propositions ----------


class AgentIn(_B):
    author: Author
    use_llm: bool = False
    max_steps: int = Field(default=ag.MAX_STEPS, ge=1, le=40)
    timeout_s: float = Field(default=ag.DEFAULT_TIMEOUT_S, gt=0, le=300)


class ProposalDecisionIn(_B):
    author: Author
    action: str
    note: str | None = Field(default=None, max_length=2000)
    edits: dict[str, Any] | None = None
    acknowledge_obsolete: bool = False


def _maybe_llm(use: bool, llm: LLMClient) -> LLMClient | None:
    return llm if use else None


@router.post(f"{Base}/agent/run")
def agent_run(
    org_id: str, aid: str, body: AgentIn, db: Db, llm: Annotated[LLMClient, Depends(get_llm_client)]
) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    imp.mark_obsolete_proposals(db, e)
    return ag.run(
        db,
        e,
        body.author,
        llm=_maybe_llm(body.use_llm, llm),
        max_steps=body.max_steps,
        timeout_s=body.timeout_s,
    )


@router.get(f"{Base}/proposals")
def list_proposals(org_id: str, aid: str, db: Db, status: str | None = None) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    if get_org(db, org_id).status != "archived" and e.status == "open":
        ag.expire_redundant(db, e)  # entretien : propositions dont l'effet est déjà obtenu
    cur = cm.current_version_id(db, e)
    return {"proposals": [ag.proposal_out(p, cur) for p in ag.proposals(db, e, status)]}


@router.post(f"{Base}/proposals/{{pid}}/decision")
def decide_proposal(org_id: str, aid: str, pid: str, body: ProposalDecisionIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ag.decide(
        db,
        e,
        pid,
        body.action,
        body.author,
        note=body.note,
        edits=body.edits,
        acknowledge_obsolete=body.acknowledge_obsolete,
    )


@router.post(f"{Base}/agent/tools/{{name}}")
def agent_tool(
    org_id: str, aid: str, name: str, db: Db, args: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Appel direct d'un outil du registre fermé (lecture seule)."""
    return ag.call(db, _mission(db, org_id, aid), name, args or {}).model_dump(mode="json")


# ---------- validation, versions, PDF ----------


class ValidateIn(_B):
    author: Author
    note: str | None = Field(default=None, max_length=3000)
    accept_open: bool = False  # validation préliminaire malgré des propositions de risque non examinées
    open_justification: str | None = Field(default=None, max_length=3000)


@router.get(f"{Base}/validation")
def get_validation(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = val.validate_planning(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.post(f"{Base}/submit-review")
def submit_review(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    return lc.submit_review(db, _mission(db, org_id, aid, True), body.author)


@router.post(f"{Base}/request-corrections")
def request_corrections(org_id: str, aid: str, body: AuthorOnly, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    lc.request_corrections(db, e, body.author, body.note or "")
    return dict(lc.summary(db, e)["mission"])


@router.post(f"{Base}/validate", status_code=201)
def validate_plan(org_id: str, aid: str, body: ValidateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    v = lc.validate(db, e, body.author, body.note, body.accept_open, body.open_justification)
    return {"version": v.number, "validated_by": v.validated_by}


@router.post(f"{Base}/revise")
def revise_plan(org_id: str, aid: str, body: ValidateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    lc.revise(db, e, body.author, body.note or "")
    return dict(lc.summary(db, e)["mission"])


@router.get(f"{Base}/versions")
def plan_versions(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return {"versions": lc.versions(db, _mission(db, org_id, aid))}


@router.get(f"{Base}/versions/{{number}}")
def plan_version(org_id: str, aid: str, number: int, db: Db) -> dict[str, Any]:
    return lc.get_version(db, _mission(db, org_id, aid), number)


@router.get(f"{Base}/report.pdf")
def planning_pdf(org_id: str, aid: str, db: Db) -> Response:
    e = _mission(db, org_id, aid)
    data = ppdf.render(db, org_id, e)
    db.commit()
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="planification.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(f"{Base}/export.xlsx")
def planning_xlsx(org_id: str, aid: str, db: Db) -> Response:
    """Export Excel : nombres numériques, textes neutralisés contre l'injection de formules, versions identifiées."""
    e = _mission(db, org_id, aid)
    data = xl.build(db, org_id, e)
    db.commit()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="planification.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )
