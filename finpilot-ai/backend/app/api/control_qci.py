"""API du LOT B : questionnaire de controle interne (`/organizations/{org}/audits/{aid}/control/qci/...`).

Auteurs declaratifs. Corps valides par liste blanche (champ inconnu : 422). Aucune reponse n'est deduite, aucune efficacite
n'est calculee, aucune faiblesse n'est creee ; les demandes complementaires sont des enregistrements de preparation."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import qci
from app.control import qci_exports as qx
from app.control import qci_reference as qr
from app.control import qci_sources as qs
from app.persistence.db import get_session

router = APIRouter(tags=["control-qci"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/qci"


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    note: str | None = None


class ScopeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    state: str
    justification: str | None = None


class ReconfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    justification: str


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    state: str
    note: str | None = None
    reserves: list[str] = []


class FollowupPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    status: str
    resolution: str | None = None


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    decision: str
    note: str | None = None


ANSWER_IN = [*qci.ANSWER_FIELDS, "sources", "contradictions"]
FOLLOWUP_IN = ["item_id", "kind", "title", "detail", "control_id", "sources"]


@router.get("/control/qci/library")
def library() -> dict[str, Any]:
    return {**qr.meta(), "questions": qr.library()}


@router.post(f"{Base}/instantiate", status_code=201)
def instantiate(org_id: str, aid: str, body: Note, db: Db) -> dict[str, Any]:
    return qci.instantiate(db, _mission(db, org_id, aid, True), body.author)


@router.get(f"{Base}/dashboard")
def dashboard(
    org_id: str, aid: str, db: Db, cycle: str | None = None, domain: str | None = None
) -> dict[str, Any]:
    return qci.dashboard(db, _mission(db, org_id, aid), cycle, domain)


@router.get(f"{Base}/items")
def items(
    org_id: str, aid: str, db: Db, domain: str | None = None, cycle: str | None = None, process_id: str | None = None, scope: str | None = None,
    value: str | None = None, basis: str | None = None, review: str | None = None, flag: str | None = None, q: str | None = None,
) -> list[dict[str, Any]]:  # fmt: skip
    return qci.items(
        db,
        _mission(db, org_id, aid),
        domain=domain,
        cycle=cycle,
        process_id=process_id,
        scope=scope,
        value=value,
        basis=basis,
        review=review,
        flag=flag,
        q=q,
    )


@router.post(f"{Base}/items", status_code=201)
def create_item(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    it = qci.create_item(
        db,
        e,
        body.author,
        **body.fields(
            [
                "question",
                "description",
                "instructions",
                "typical_evidence",
                "objective_hint",
                "assertions",
                "cycle_keys",
                "process_ids",
                "parent_id",
                "theme_key",
            ]
        ),
    )
    return qci.item_detail(db, e, it.id)


@router.get(f"{Base}/items/{{iid}}")
def item(org_id: str, aid: str, iid: str, db: Db) -> dict[str, Any]:
    return qci.item_detail(db, _mission(db, org_id, aid), iid)


@router.patch(f"{Base}/items/{{iid}}")
def update_item(org_id: str, aid: str, iid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields([*qci.ITEM_EDITABLE, "reason"])
    reason = f.pop("reason", None)
    qci.update_item(db, e, iid, body.author, reason, **f)
    return qci.item_detail(db, e, iid)


@router.get(f"{Base}/items/{{iid}}/untagged")
def untagged(org_id: str, aid: str, iid: str, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    return qs.untagged(db, e, qci._item(db, e, iid))  # noqa: SLF001


@router.post(f"{Base}/items/{{iid}}/theme-links", status_code=201)
def link_theme(org_id: str, aid: str, iid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["kind", "id", "ref", "note"])
    row = qci.link_theme(
        db, e, iid, body.author, str(f.get("kind")), str(f.get("id")), str(f.get("ref") or ""), f.get("note")
    )
    return {
        "id": row.id,
        "theme_key": row.theme_key,
        "kind": row.kind,
        "source_id": row.source_id,
        "ref": row.ref,
    }


@router.delete(f"{Base}/theme-links/{{lid}}", status_code=204)
def unlink_theme(org_id: str, aid: str, lid: str, author: str, db: Db) -> None:
    qci.unlink_theme(db, _mission(db, org_id, aid, True), lid, author)


@router.post(f"{Base}/items/{{iid}}/scope")
def scope(org_id: str, aid: str, iid: str, body: ScopeIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    qci.set_scope(db, e, iid, body.author, body.state, body.justification)
    return qci.item_detail(db, e, iid)


@router.post(f"{Base}/items/{{iid}}/adopt-version")
def adopt(org_id: str, aid: str, iid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    qci.adopt_library_version(db, e, iid, body.author)
    return qci.item_detail(db, e, iid)


@router.put(f"{Base}/items/{{iid}}/answer")
def answer(org_id: str, aid: str, iid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    qci.set_answer(db, e, iid, body.author, **body.fields(ANSWER_IN))
    return qci.item_detail(db, e, iid)


@router.post(f"{Base}/items/{{iid}}/reconfirm")
def reconfirm(org_id: str, aid: str, iid: str, body: ReconfirmIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    qci.reconfirm(db, e, iid, body.author, body.justification)
    return qci.item_detail(db, e, iid)


@router.post(f"{Base}/items/{{iid}}/review")
def review_answer(org_id: str, aid: str, iid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    qci.review_answer(db, e, iid, body.author, body.state, body.note)
    return qci.item_detail(db, e, iid)


@router.get(f"{Base}/followups")
def followups(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return qci.followups(db, _mission(db, org_id, aid))


@router.post(f"{Base}/followups", status_code=201)
def create_followup(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return qci.followup_out(qci.create_followup(db, e, body.author, **body.fields(FOLLOWUP_IN)))


@router.patch(f"{Base}/followups/{{fid}}")
def update_followup(org_id: str, aid: str, fid: str, body: FollowupPatch, db: Db) -> dict[str, Any]:
    return qci.followup_out(
        qci.update_followup(
            db, _mission(db, org_id, aid, True), fid, body.author, body.status, body.resolution
        )
    )


@router.get(f"{Base}/review")
def review_state(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return qci.dossier_state(db, _mission(db, org_id, aid))


@router.post(f"{Base}/review")
def review_dossier(org_id: str, aid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    return qci.review_dossier(
        db, _mission(db, org_id, aid, True), body.author, body.state, body.note, body.reserves
    )


@router.get(f"{Base}/lot-c-readiness")
def lot_c(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return qci.lot_c_readiness(db, _mission(db, org_id, aid))


@router.post(f"{Base}/lot-c-readiness/{{control_id}}/decide")
def lot_c_decide(org_id: str, aid: str, control_id: str, body: DecideIn, db: Db) -> dict[str, Any]:
    return qci.followup_out(
        qci.decide_test_need(
            db, _mission(db, org_id, aid, True), control_id, body.author, body.decision, body.note
        )
    )


@router.get(f"{Base}/export.pdf")
def export_pdf(
    org_id: str,
    aid: str,
    db: Db,
    cycle: str | None = None,
    domain: str | None = None,
    process_id: str | None = None,
) -> Response:
    e = _mission(db, org_id, aid)
    data = qx.render_pdf(db, org_id, e, cycle, domain, process_id)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="questionnaire-controle-interne.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(f"{Base}/export.xlsx")
def export_xlsx(
    org_id: str,
    aid: str,
    db: Db,
    cycle: str | None = None,
    domain: str | None = None,
    process_id: str | None = None,
) -> Response:
    e = _mission(db, org_id, aid)
    data = qx.build_xlsx(db, e, cycle, domain, process_id)
    return Response(
        content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="questionnaire-controle-interne.xlsx"', "X-Content-Type-Options": "nosniff"},
    )  # fmt: skip
