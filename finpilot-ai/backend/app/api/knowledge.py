"""API de l'etape II : prise de connaissance de l'entite (`/organizations/{org}/audits/{aid}/knowledge/...`).

Auteurs declaratifs (application locale sans authentification). Les corps de requete sont valides champ par champ :
un champ inconnu est refuse (422). Aucun formulaire ni moteur QCI (etape III).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.core.errors import ConflictError, ValidationFailure
from app.imports.service import get_org
from app.knowledge import contract as ct
from app.knowledge import exports as kx
from app.knowledge import graph as gr
from app.knowledge import reference as ref
from app.knowledge import review as rv
from app.knowledge import risks as kr
from app.knowledge import service as ks
from app.knowledge import structure as st3
from app.persistence.db import get_session
from app.persistence.models import AuditEngagement

router = APIRouter(tags=["knowledge"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/knowledge"


def _mission(db: Session, org_id: str, aid: str, write: bool = False) -> AuditEngagement:
    if write and get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")
    return svc.get_engagement(db, org_id, aid)


class Body(BaseModel):
    """Corps générique : `author` obligatoire ; autres champs filtrés par liste blanche."""

    model_config = ConfigDict(extra="allow")
    author: str = Field(min_length=1, max_length=100)

    def fields(self, allowed: list[str]) -> dict[str, Any]:
        extra = dict(self.model_extra or {})
        bad = set(extra) - set(allowed)
        if bad:
            raise ValidationFailure("Champ(s) non admis : " + ", ".join(sorted(bad)) + ".")
        return extra


class SheetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    value: str | None = None
    status: str | None = None
    source: str | None = Field(default=None, max_length=300)
    evidence_ids: list[str] = []


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    kind: str
    target_id: str


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    answer: str | None = None
    answered_by: str | None = None
    structured: dict[str, Any] | None = None
    comment: str | None = None
    evidence_ids: list[str] | None = None


class ConvertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    source: dict[str, str]
    target: str
    title: str = Field(min_length=1, max_length=300)
    detail: str | None = None
    cycle_key: str | None = None


class ProcessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    cycle_key: str | None = None
    template_key: str | None = None
    objective: str | None = None
    owner_id: str | None = None
    scope: str | None = None


class GraphIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    lanes: list[dict[str, Any]] | None = None
    nodes: list[dict[str, Any]] | None = None
    edges: list[dict[str, Any]] | None = None
    title: str | None = None
    objective: str | None = None
    scope: str | None = None
    owner_id: str | None = None
    cycle_key: str | None = None


class ValidateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    justification: str = Field(min_length=1)


class ThemeMarkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    applicable: bool
    justification: str | None = None


class RiskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    cycle_key: str | None = None
    sources: list[dict[str, Any]] = Field(min_length=1)
    theme_keys: list[str] = []
    process_id: str | None = None
    node_ids: list[str] = []
    causes: str | None = None
    consequences: str | None = None
    assertions: list[str] = []
    objective_ids: list[str] = []
    follow_up: list[str] = []


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    justification: str | None = None
    decision: str | None = None
    reason: str | None = None


class ReconcileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    other_risk_id: str
    decision: str
    justification: str


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    status: str
    comment: str | None = None


class RevisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    reason: str
    impacts: list[str]
    risk_ids: list[str] = []
    sources: list[dict[str, Any]] = []


class RevisionDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    accept: bool
    justification: str


class UpdateRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    detail: str | None = None
    sources: list[dict[str, Any]] = []
    cycle_key: str | None = None


def _row(r: Any, fields: list[str]) -> dict[str, Any]:
    return {"id": r.id, **ks.snap(r, fields)}


# ---------- référentiel et synthèse ----------


@router.get("/knowledge/reference")
def reference() -> dict[str, Any]:
    return {
        "source": ref.SOURCE, "note": ref.NOTE, "illustrative": ref.ILLUSTRATIVE_NOTE, "columns": ref.QCI_COLUMNS,
        "answer_states": ref.ANSWER_STATES, "evidence_statuses": ref.EVIDENCE_STATUSES, "source_types": ref.SOURCE_TYPES,
        "groups": {k: v[0] for k, v in ref.GROUPS.items()}, "themes": ref.THEMES,
        "responsibility_categories": ref.RESPONSIBILITY_CATEGORIES, "procedure_statuses": ks.PROC_STATUSES,
        "item_kinds": ks.ITEM_KINDS, "actor_kinds": sorted(ks.ACTOR_KINDS), "sheet_fields": ks.SHEET_FIELDS,
    }  # fmt: skip


@router.get(f"{Base}/dossier")  # « /knowledge » seul appartient aux 7 sections libres existantes
def dossier(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    out = gr.dossier(db, e)
    out["review"] = rv.state(db, e)
    out["reserves"] = rv.reserves(db, e)
    out["risks"] = kr.register(db, e, knowledge_only=True)
    db.commit()
    return out


@router.get(f"{Base}/qci-contract")
def qci_contract(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = gr.qci_contract(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.put(f"{Base}/themes/{{key}}")
def mark_theme(org_id: str, aid: str, key: str, body: ThemeMarkIn, db: Db) -> dict[str, Any]:
    return gr.mark_theme(
        db, _mission(db, org_id, aid, True), key, body.applicable, body.justification, body.author
    )


@router.get(f"{Base}/planning-impact")
def planning_impact(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return gr.planning_impact(db, _mission(db, org_id, aid))


# ---------- fiche ----------


@router.get(f"{Base}/sheet")
def sheet(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = ks.sheet(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.put(f"{Base}/sheet/{{key}}")
def set_sheet(org_id: str, aid: str, key: str, body: SheetIn, db: Db) -> dict[str, Any]:
    return ks.set_sheet_field(
        db,
        _mission(db, org_id, aid, True),
        key,
        body.value,
        body.status,
        body.source,
        body.evidence_ids,
        body.author,
    )


# ---------- acteurs ----------


@router.get(f"{Base}/actors")
def actors(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return ks.actors(db, _mission(db, org_id, aid))


@router.post(f"{Base}/actors", status_code=201)
def create_actor(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_actor(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.ACTOR_F)),
        ks.ACTOR_F,
    )


@router.patch(f"{Base}/actors/{{rid}}")
def update_actor(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.update_actor(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(ks.ACTOR_F)),
        ks.ACTOR_F,
    )


@router.delete(f"{Base}/actors/{{rid}}", status_code=204)
def remove_actor(
    org_id: str, aid: str, rid: str, author: Annotated[str, Query(min_length=1)], db: Db
) -> None:
    ks.remove_actor(db, _mission(db, org_id, aid, True), rid, author)


# ---------- preuves ----------


@router.get(f"{Base}/evidence")
def evidence(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return ks.evidences(db, _mission(db, org_id, aid))


@router.post(f"{Base}/evidence", status_code=201)
def create_evidence(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_evidence(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.EV_F)), ks.EV_F
    )


@router.patch(f"{Base}/evidence/{{rid}}")
def update_evidence(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.update_evidence(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(ks.EV_F)),
        ks.EV_F,
    )


@router.post(f"{Base}/evidence/{{rid}}/links")
def link_evidence(org_id: str, aid: str, rid: str, body: LinkIn, db: Db) -> dict[str, Any]:
    return _row(
        ks.link_evidence(db, _mission(db, org_id, aid, True), rid, body.kind, body.target_id, body.author),
        ks.EV_F,
    )


@router.delete(f"{Base}/evidence/{{rid}}", status_code=204)
def remove_evidence(
    org_id: str, aid: str, rid: str, author: Annotated[str, Query(min_length=1)], db: Db
) -> None:
    ks.remove_evidence(db, _mission(db, org_id, aid, True), rid, author)


# ---------- suivi ----------


@router.get(f"{Base}/items")
def items(org_id: str, aid: str, db: Db, kind: str | None = None) -> list[dict[str, Any]]:
    return ks.items(db, _mission(db, org_id, aid), kind)


@router.post(f"{Base}/items", status_code=201)
def create_item(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_item(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.ITEM_F)), ks.ITEM_F
    )


@router.patch(f"{Base}/items/{{rid}}")
def update_item(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.update_item(
            db,
            _mission(db, org_id, aid, True),
            rid,
            body.author,
            **body.fields(["status", "resolution", "detail", "for_step3"]),
        ),
        ks.ITEM_F,
    )


@router.post(f"{Base}/convert", status_code=201)
def convert(org_id: str, aid: str, body: ConvertIn, db: Db) -> dict[str, Any]:
    return gr.convert_info(
        db,
        _mission(db, org_id, aid, True),
        body.source,
        body.target,
        body.title,
        body.author,
        body.detail,
        body.cycle_key,
    )


@router.post(f"{Base}/risk-proposals", status_code=201)
def risk_proposal(org_id: str, aid: str, body: RiskIn, db: Db) -> dict[str, Any]:
    return gr.propose_risk(
        db,
        _mission(db, org_id, aid, True),
        body.author,
        title=body.title,
        description=body.description,
        cycle_key=body.cycle_key,
        sources=body.sources,
        theme_keys=body.theme_keys,
        process_id=body.process_id,
        node_ids=body.node_ids,
        causes=body.causes,
        consequences=body.consequences,
        assertions=body.assertions,
        objective_ids=body.objective_ids,
        follow_up=body.follow_up,
    )


# ---------- entretiens ----------


@router.get(f"{Base}/guides")
def guides(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return ks.guides(db, _mission(db, org_id, aid))


@router.get(f"{Base}/interviews")
def interviews(
    org_id: str, aid: str, db: Db, status: str | None = None, cycle_key: str | None = None
) -> list[dict[str, Any]]:
    return ks.interviews(db, _mission(db, org_id, aid), status, cycle_key)


@router.get(f"{Base}/interviews/conflicts")
def interview_conflicts(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return ks.interview_conflicts(db, _mission(db, org_id, aid))


@router.post(f"{Base}/interviews", status_code=201)
def create_interview(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_interview(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.IV_F)), ks.IV_F
    )


@router.get(f"{Base}/interviews/{{rid}}")
def get_interview(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return ks.get_interview(db, _mission(db, org_id, aid), rid)


@router.patch(f"{Base}/interviews/{{rid}}")
def update_interview(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.update_interview(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(ks.IV_F)),
        ks.IV_F,
    )


@router.put(f"{Base}/interviews/{{rid}}/questions/{{qid}}")
def answer(org_id: str, aid: str, rid: str, qid: str, body: AnswerIn, db: Db) -> dict[str, Any]:
    return ks.answer_question(
        db,
        _mission(db, org_id, aid, True),
        rid,
        qid,
        body.author,
        **body.model_dump(exclude={"author"}, exclude_none=True),
    )


# ---------- observations ----------


@router.get(f"{Base}/observation-templates")
def observation_templates() -> dict[str, Any]:
    return ks.observation_templates()


@router.get(f"{Base}/observations")
def observations(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return ks.observations(db, _mission(db, org_id, aid))


@router.get(f"{Base}/observations/divergences")
def divergences(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return ks.divergence_register(db, _mission(db, org_id, aid))


@router.post(f"{Base}/observations", status_code=201)
def create_observation(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_observation(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.OB_F)),
        ks.OB_F,
    )


@router.patch(f"{Base}/observations/{{rid}}")
def update_observation(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.update_observation(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(ks.OB_F)),
        ks.OB_F,
    )


# ---------- procédures ----------


@router.get(f"{Base}/procedures")
def procedures(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"procedures": ks.procedures(db, e), "gaps": ks.matrix_gaps(db, e), "note": ks.PR_NOTE}


@router.post(f"{Base}/procedures", status_code=201)
def create_procedure(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return _row(
        ks.create_procedure(db, _mission(db, org_id, aid, True), body.author, **body.fields(ks.PR_F)), ks.PR_F
    )


@router.patch(f"{Base}/procedures/{{rid}}")
def update_procedure(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    allowed = [f for f in ks.PR_F if f != "history"]
    return _row(
        ks.update_procedure(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(allowed)),
        ks.PR_F,
    )


@router.get(f"{Base}/procedures/{{rid}}/impact")
def procedure_impact(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return gr.procedure_impact(db, _mission(db, org_id, aid), rid)


# ---------- cartographie ----------


@router.get(f"{Base}/process-templates")
def process_templates() -> dict[str, Any]:
    return gr.process_templates()


@router.get(f"{Base}/processes")
def processes(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return gr.processes(db, _mission(db, org_id, aid))


@router.post(f"{Base}/processes", status_code=201)
def create_process(org_id: str, aid: str, body: ProcessIn, db: Db) -> dict[str, Any]:
    return gr.create_process(
        db,
        _mission(db, org_id, aid, True),
        body.author,
        title=body.title,
        cycle_key=body.cycle_key,
        template_key=body.template_key,
        objective=body.objective,
        owner_id=body.owner_id,
        scope=body.scope,
    )


@router.get(f"{Base}/processes/{{rid}}")
def get_process(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return gr.get_process(db, _mission(db, org_id, aid), rid)


@router.put(f"{Base}/processes/{{rid}}")
def save_process(org_id: str, aid: str, rid: str, body: GraphIn, db: Db) -> dict[str, Any]:
    d = body.model_dump(exclude={"author", "lanes", "nodes", "edges"}, exclude_unset=True)
    return gr.save_process(
        db,
        _mission(db, org_id, aid, True),
        rid,
        body.author,
        lanes=body.lanes,
        nodes=body.nodes,
        edges=body.edges,
        **d,
    )


@router.post(f"{Base}/processes/{{rid}}/validate")
def validate_process(org_id: str, aid: str, rid: str, body: ValidateIn, db: Db) -> dict[str, Any]:
    return gr.validate_process(db, _mission(db, org_id, aid, True), rid, body.author, body.justification)


@router.get(f"{Base}/processes/{{rid}}/comparison")
def process_comparison(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return gr.process_comparison(db, _mission(db, org_id, aid), rid)


# ---------- risques (registre unique) ----------


@router.get(f"{Base}/risks/register")
def risk_register(org_id: str, aid: str, db: Db, knowledge_only: bool = False) -> dict[str, Any]:
    return kr.register(db, _mission(db, org_id, aid), knowledge_only)


@router.get(f"{Base}/risks/similar")
def risk_similar(
    org_id: str,
    aid: str,
    db: Db,
    title: Annotated[str, Query(min_length=1)],
    cycle_key: str | None = None,
    process_id: str | None = None,
) -> list[dict[str, Any]]:
    return kr.similar(db, _mission(db, org_id, aid), title=title, cycle_key=cycle_key, process_id=process_id)


@router.put(f"{Base}/risks/{{rid}}/link")
def risk_link(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any] | None:
    return kr.update_link(
        db,
        _mission(db, org_id, aid, True),
        rid,
        body.author,
        **body.fields([f for f in kr.LINK_F if f != "reconciliations"]),
    )


@router.post(f"{Base}/risks/{{rid}}/reconcile")
def risk_reconcile(org_id: str, aid: str, rid: str, body: ReconcileIn, db: Db) -> dict[str, Any]:
    return kr.reconcile(
        db,
        _mission(db, org_id, aid, True),
        rid,
        body.other_risk_id,
        body.decision,
        body.justification,
        body.author,
    )


@router.patch(f"{Base}/risks/{{rid}}/assessment")
def risk_assess(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    return kr.assess(db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(kr.ASSESS_F))


@router.post(f"{Base}/risks/{{rid}}/decision")
def risk_decide(org_id: str, aid: str, rid: str, body: DecisionIn, db: Db) -> dict[str, Any]:
    return kr.decide(db, _mission(db, org_id, aid, True), rid, body.status, body.author, body.comment)


@router.get(f"{Base}/risks/{{rid}}/history")
def risk_history(org_id: str, aid: str, rid: str, db: Db) -> list[dict[str, Any]]:
    return kr.history(db, _mission(db, org_id, aid), rid)


@router.post(f"{Base}/plan-revisions", status_code=201)
def plan_revision(org_id: str, aid: str, body: RevisionIn, db: Db) -> dict[str, Any]:
    return kr.propose_plan_revision(
        db,
        _mission(db, org_id, aid, True),
        body.author,
        title=body.title,
        reason=body.reason,
        impacts=body.impacts,
        risk_ids=body.risk_ids,
        sources=body.sources,
    )


@router.post(f"{Base}/plan-revisions/{{rid}}/decision")
def plan_revision_decision(
    org_id: str, aid: str, rid: str, body: RevisionDecisionIn, db: Db
) -> dict[str, Any]:
    return kr.decide_plan_revision(
        db, _mission(db, org_id, aid, True), rid, body.accept, body.justification, body.author
    )


# ---------- tableau de bord, revue, contrat étape III, exports ----------


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = rv.dashboard(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.get(f"{Base}/review")
def review_state(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = rv.state(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.post(f"{Base}/review/submit")
def review_submit(org_id: str, aid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    return rv.submit(db, _mission(db, org_id, aid, True), body.author)


@router.post(f"{Base}/review/validate")
def review_validate(org_id: str, aid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    return rv.validate(
        db, _mission(db, org_id, aid, True), body.author, body.justification or "", body.decision
    )


@router.post(f"{Base}/review/reopen")
def review_reopen(org_id: str, aid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    return rv.reopen(db, _mission(db, org_id, aid, True), body.author, body.reason or "")


@router.get(f"{Base}/step3/contract")
def step3_contract(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = ct.step3_contract(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.get(f"{Base}/step3/reference-check")
def step3_reference_check(
    org_id: str, aid: str, db: Db, version: int, fingerprint: Annotated[str, Query(min_length=1)]
) -> dict[str, Any]:
    out = ct.reference_check(db, _mission(db, org_id, aid), version, fingerprint)
    db.commit()
    return out


@router.post(f"{Base}/step3/update-requests", status_code=201)
def step3_update_request(org_id: str, aid: str, body: UpdateRequestIn, db: Db) -> dict[str, Any]:
    return ct.request_update(
        db,
        _mission(db, org_id, aid, True),
        body.author,
        title=body.title,
        detail=body.detail,
        sources=body.sources,
        cycle_key=body.cycle_key,
    )


@router.get(f"{Base}/export.pdf")
def export_pdf(org_id: str, aid: str, db: Db, cycle_key: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = kx.render_pdf(db, org_id, e, ks.cycle(cycle_key))
    db.commit()
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="prise-de-connaissance.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(f"{Base}/export.xlsx")
def export_xlsx(org_id: str, aid: str, db: Db, cycle_key: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = kx.build_xlsx(db, e, ks.cycle(cycle_key))
    db.commit()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="prise-de-connaissance.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------- systèmes d'information, responsabilités, délégations, règles (préparation de l'étape III) ----------


@router.get(f"{Base}/systems")
def systems(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return {
        "systems": st3.systems(db, _mission(db, org_id, aid)),
        "kinds": st3.SYSTEM_KINDS,
        "fields": st3.DOC_FIELDS,
        "field_statuses": st3.FIELD_STATUSES,
        "control_natures": st3.CONTROL_NATURES,
        "note": st3.SYS_NOTE,
    }


@router.post(f"{Base}/systems", status_code=201)
def create_system(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return st3.system_view(db, e, st3.create_system(db, e, body.author, **body.fields(st3.SYS_F)))


@router.patch(f"{Base}/systems/{{rid}}")
def update_system(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return st3.system_view(db, e, st3.update_system(db, e, rid, body.author, **body.fields(st3.SYS_F)))


@router.delete(f"{Base}/systems/{{rid}}", status_code=204)
def remove_system(
    org_id: str, aid: str, rid: str, author: Annotated[str, Query(min_length=1)], db: Db
) -> None:
    st3.remove_system(db, _mission(db, org_id, aid, True), rid, author)


@router.get(f"{Base}/responsibilities")
def responsibilities(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return st3.responsibilities(db, _mission(db, org_id, aid))


@router.get(f"{Base}/responsibilities/matrix")
def responsibility_matrix(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return st3.responsibility_matrix(db, _mission(db, org_id, aid))


@router.post(f"{Base}/responsibilities", status_code=201)
def create_responsibility(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    r = st3.create_responsibility(db, _mission(db, org_id, aid, True), body.author, **body.fields(st3.RESP_F))
    return st3.resp_out(r)


@router.patch(f"{Base}/responsibilities/{{rid}}")
def update_responsibility(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    r = st3.update_responsibility(
        db, _mission(db, org_id, aid, True), rid, body.author, **body.fields(st3.RESP_F)
    )
    return st3.resp_out(r)


@router.delete(f"{Base}/responsibilities/{{rid}}", status_code=204)
def remove_responsibility(
    org_id: str, aid: str, rid: str, author: Annotated[str, Query(min_length=1)], db: Db
) -> None:
    st3.remove_responsibility(db, _mission(db, org_id, aid, True), rid, author)


@router.get(f"{Base}/delegations")
def delegations(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return st3.delegations(db, _mission(db, org_id, aid))


@router.get(f"{Base}/rules")
def rules(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return {
        "rules": st3.authorisation_rules(db, _mission(db, org_id, aid)),
        "bases": st3.RULE_BASES,
        "note": "Règles de l'entité : formalisée / pratique déclarée / pratique observée. Aucun seuil ni autorisation n'est supposé.",
    }


@router.get(f"{Base}/step3/coverage")
def step3_coverage(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    out = ct.step3_coverage(db, _mission(db, org_id, aid))
    db.commit()
    return out


@router.get(f"{Base}/calendar")
def calendar(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    """Calendrier de la mission (travaux planifiés de l'étape I) : réutilisé pour dater les entretiens et observations."""
    from sqlalchemy import select

    from app.persistence.planning_models import PlanAuditor, PlanTask

    e = _mission(db, org_id, aid)
    aud = {a.id: a.name for a in db.scalars(select(PlanAuditor))}
    return [
        {
            "id": t.id,
            "title": t.title,
            "start_date": t.start_date.isoformat() if t.start_date else None,
            "end_date": t.end_date.isoformat() if t.end_date else None,
            "owner_id": t.owner_id,
            "owner": aud.get(t.owner_id or ""),
            "cycle_keys": t.cycle_keys,
            "step": t.step,
        }
        for t in db.scalars(
            select(PlanTask).where(PlanTask.engagement_id == e.id).order_by(PlanTask.start_date)
        )
    ]


@router.get(f"{Base}/interviews/{{rid}}/minutes.pdf")
def interview_minutes(org_id: str, aid: str, rid: str, db: Db) -> Response:
    e = _mission(db, org_id, aid)
    data = kx.render_interview_minutes(db, org_id, e, rid)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="compte-rendu-entretien.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )
