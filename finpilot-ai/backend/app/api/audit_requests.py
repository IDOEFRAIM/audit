"""API des demandes de pièces (PBC) et de la circularisation : suivi, couverture, exports Word et Excel."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import request_exports as rx
from app.audit import requests as rq
from app.audit import service as svc
from app.audit.docx_min import DOCX_MIME
from app.core.errors import ConflictError
from app.imports.service import get_org
from app.persistence.db import get_session

router = APIRouter(tags=["audit-requests"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/requests"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _writable(db: Session, org_id: str) -> None:
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")


def _file(data: bytes, mime: str, name: str) -> Response:
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class RequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(max_length=15)
    title: str = Field(min_length=1, max_length=300)
    cycle: str | None = Field(default=None, max_length=40)
    counterparty: str | None = Field(default=None, max_length=200)
    account: str | None = Field(default=None, max_length=20)
    book_balance: Decimal | None = None
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=2000)
    created_by: str = Field(min_length=1, max_length=100)


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(max_length=20)
    note: str | None = Field(default=None, max_length=2000)
    declared_balance: Decimal | None = None
    created_by: str = Field(min_length=1, max_length=100)


class AuthorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    created_by: str = Field(min_length=1, max_length=100)


@router.get(Base)
def list_requests(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return rq.listing(db, org_id, e)


@router.post(Base, status_code=201)
def create_request(org_id: str, aid: str, body: RequestIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    rq.create_request(
        db,
        e,
        kind=body.kind,
        title=body.title,
        cycle=body.cycle,
        counterparty=body.counterparty,
        account=body.account,
        book_balance=body.book_balance,
        due_date=body.due_date,
        note=body.note,
        author=body.created_by,
    )
    return rq.listing(db, org_id, e)


@router.post(f"{Base}/pbc-template", status_code=201)
def seed_template(org_id: str, aid: str, body: AuthorIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    added = rq.seed_pbc(db, e, body.created_by)
    return {**rq.listing(db, org_id, e), "added": added}


@router.get(f"{Base}/letters.docx")
def letters(org_id: str, aid: str, db: Db, ids: Annotated[list[str] | None, Query()] = None) -> Response:
    e = svc.get_engagement(db, org_id, aid)
    data, _ = rx.letters_docx(db, org_id, e, ids)
    return _file(data, DOCX_MIME, "lettres-circularisation.docx")


@router.get(f"{Base}/pbc.docx")
def pbc_word(org_id: str, aid: str, db: Db) -> Response:
    e = svc.get_engagement(db, org_id, aid)
    return _file(rx.pbc_docx(db, org_id, e), DOCX_MIME, "liste-pbc.docx")


@router.get(f"{Base}/pbc.xlsx")
def pbc_excel(org_id: str, aid: str, db: Db) -> Response:
    e = svc.get_engagement(db, org_id, aid)
    return _file(rx.pbc_xlsx(db, org_id, e), XLSX_MIME, "liste-pbc.xlsx")


@router.post(f"{Base}/{{rid}}/status", status_code=201)
def set_status(org_id: str, aid: str, rid: str, body: StatusIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    r = rq.get_request(db, e, rid)
    rq.set_status(
        db,
        e,
        r,
        status=body.status,
        note=body.note,
        declared_balance=body.declared_balance,
        author=body.created_by,
    )
    return rq.listing(db, org_id, e)
