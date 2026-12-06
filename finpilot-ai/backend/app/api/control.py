"""API de l'etape III, LOT A : evaluation du controle interne (`/organizations/{org}/audits/{aid}/control/...`).

Auteurs declaratifs (application locale sans authentification). Corps valides par liste blanche (champ inconnu : 422).
Aucune efficacite n'est calculee ; aucune conclusion n'est produite (LOT A : identification, registre, matrice documentaire).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import matrix as mx
from app.control import reference as rf
from app.control import registry as rg
from app.control import sources as src
from app.persistence.db import get_session

router = APIRouter(tags=["control"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control"
Author = Annotated[str, Query(min_length=1)]


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    note: str | None = None


class MergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    into_id: str
    reason: str | None = None


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    control_id: str


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    state: str
    note: str | None = None


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    status: str
    note: str | None = None


@router.get("/control/reference")
def reference() -> dict[str, Any]:
    return rf.meta()


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return mx.dashboard(db, _mission(db, org_id, aid))


# ---------- candidats et synchronisation ----------
@router.post(f"{Base}/sync")
def sync(org_id: str, aid: str, body: Note, db: Db) -> dict[str, Any]:
    return src.sync(db, _mission(db, org_id, aid, True), body.author)


@router.get(f"{Base}/candidates")
def candidates(
    org_id: str, aid: str, db: Db, state: str | None = None, kind: str | None = None, cycle: str | None = None,
    basis: str | None = None, source_state: str | None = None, q: str | None = None,
) -> list[dict[str, Any]]:  # fmt: skip
    return rg.candidates(
        db,
        _mission(db, org_id, aid),
        state=state,
        kind=kind,
        cycle=cycle,
        basis=basis,
        source_state=source_state,
        q=q,
    )


@router.post(f"{Base}/candidates/{{cid}}/confirm", status_code=201)
def confirm(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    c = rg.confirm_candidate(db, e, cid, body.author, **body.fields([*rf.CONTROL_FIELDS, "declare_unknown"]))
    return rg.control_out(db, e, c)


@router.post(f"{Base}/candidates/{{cid}}/link")
def link(org_id: str, aid: str, cid: str, body: LinkIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.link_candidate(db, e, cid, body.control_id, body.author))


@router.post(f"{Base}/candidates/{{cid}}/dissociate")
def dissociate(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    return rg.candidate_out(rg.dissociate(db, _mission(db, org_id, aid, True), cid, body.author, body.note))


@router.post(f"{Base}/candidates/{{cid}}/reject")
def reject(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    return rg.candidate_out(
        rg.reject_candidate(db, _mission(db, org_id, aid, True), cid, body.author, body.note)
    )


@router.post(f"{Base}/candidates/{{cid}}/restore")
def restore_candidate(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    return rg.candidate_out(
        rg.reject_candidate(db, _mission(db, org_id, aid, True), cid, body.author, body.note, restore=True)
    )


@router.post(f"{Base}/candidates/{{cid}}/acknowledge")
def acknowledge(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    return rg.candidate_out(rg.acknowledge(db, _mission(db, org_id, aid, True), cid, body.author, body.note))


# ---------- objectifs de controle ----------
@router.get(f"{Base}/objectives")
def objectives(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return rg.objectives(db, _mission(db, org_id, aid))


@router.post(f"{Base}/objectives/propose")
def propose_objectives(org_id: str, aid: str, body: Note, db: Db) -> dict[str, Any]:
    return rg.propose_objectives(db, _mission(db, org_id, aid, True), body.author)


@router.post(f"{Base}/objectives", status_code=201)
def create_objective(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.objective_out(rg.create_objective(db, e, body.author, **body.fields(rf.OBJECTIVE_FIELDS)))


@router.patch(f"{Base}/objectives/{{oid}}")
def update_objective(org_id: str, aid: str, oid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.objective_out(rg.update_objective(db, e, oid, body.author, **body.fields(rf.OBJECTIVE_FIELDS)))


@router.post(f"{Base}/objectives/{{oid}}/decide")
def decide_objective(org_id: str, aid: str, oid: str, body: DecideIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.objective_out(rg.decide_objective(db, e, oid, body.author, body.status, body.note))


@router.delete(f"{Base}/objectives/{{oid}}", status_code=204)
def remove_objective(org_id: str, aid: str, oid: str, author: Author, db: Db) -> None:
    rg.remove_objective(db, _mission(db, org_id, aid, True), oid, author)


# ---------- registre des controles ----------
@router.get(f"{Base}/controls")
def controls(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return rg.controls(db, _mission(db, org_id, aid))


@router.get(f"{Base}/controls/{{cid}}")
def get_control(org_id: str, aid: str, cid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return rg.control_out(db, e, rg.get_control(db, e, cid))


@router.post(f"{Base}/controls", status_code=201)
def create_control(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.create_control(db, e, body.author, **body.fields(rf.CONTROL_FIELDS)))


@router.patch(f"{Base}/controls/{{cid}}")
def update_control(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields([*rf.CONTROL_FIELDS, "reason"])
    reason = f.pop("reason", None)
    return rg.control_out(db, e, rg.update_control(db, e, cid, body.author, reason, **f))


@router.post(f"{Base}/controls/{{cid}}/drop")
def drop_control(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.drop_control(db, e, cid, body.author, body.note))


@router.post(f"{Base}/controls/{{cid}}/restore")
def restore_control(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.drop_control(db, e, cid, body.author, body.note, restore=True))


@router.post(f"{Base}/controls/{{cid}}/review")
def review(org_id: str, aid: str, cid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.review(db, e, cid, body.author, body.state, body.note))


@router.post(f"{Base}/controls/{{cid}}/merge")
def merge(org_id: str, aid: str, cid: str, body: MergeIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return rg.control_out(db, e, rg.merge_controls(db, e, cid, body.into_id, body.author, body.reason))


@router.delete(f"{Base}/controls/{{cid}}", status_code=204)
def remove_control(org_id: str, aid: str, cid: str, author: Author, db: Db) -> None:
    rg.remove_control(db, _mission(db, org_id, aid, True), cid, author)


# ---------- matrice, reprise ----------
@router.get(f"{Base}/matrix")
def matrix(
    org_id: str, aid: str, db: Db, view: str = "risk", cycle: str | None = None, process_id: str | None = None,
    risk_id: str | None = None, objective_id: str | None = None, status: str | None = None, gap: str | None = None,
    control_type: str | None = None, execution_mode: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    return mx.matrix(
        db, _mission(db, org_id, aid), view if view in mx.VIEWS else "risk", cycle=cycle, process_id=process_id,
        risk_id=risk_id, objective_id=objective_id, status=status, gap=gap, control_type=control_type, execution_mode=execution_mode,
    )  # fmt: skip


@router.get(f"{Base}/legacy")
def legacy(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return mx.legacy_view(db, _mission(db, org_id, aid))
