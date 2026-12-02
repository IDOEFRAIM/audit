"""API du rapprochement bancaire : import du relevé, état du rapprochement, pointages et explications."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import bank
from app.audit import service as svc
from app.core.config import Settings, get_settings
from app.core.errors import ConflictError, PayloadTooLarge
from app.imports.service import get_org
from app.persistence.db import get_session

router = APIRouter(tags=["audit-bank"])
Db = Annotated[Session, Depends(get_session)]
Cfg = Annotated[Settings, Depends(get_settings)]
Base = "/organizations/{org_id}/audits/{aid}/bank-statements"


def _writable(db: Session, org_id: str) -> None:
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")


@router.get(Base)
def list_statements(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return {
        "statements": bank.list_statements(db, e),
        "categories": bank._categories(),
        "limits": bank.LIMITS,
    }


@router.post(Base, status_code=201)
async def import_statement(
    org_id: str,
    aid: str,
    db: Db,
    cfg: Cfg,
    file: Annotated[UploadFile, File()],
    account: Annotated[str, Form(max_length=20)],
    period_from: Annotated[date, Form()],
    period_to: Annotated[date, Form()],
    opening_balance: Annotated[Decimal, Form()],
    closing_balance: Annotated[Decimal, Form()],
    created_by: Annotated[str, Form(max_length=100)],
    bank_label: Annotated[str, Form(max_length=200)] = "",
    credit_is_inflow: Annotated[bool, Form()] = True,
) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    limit = cfg.max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise PayloadTooLarge(f"Fichier trop volumineux (maximum {cfg.max_upload_mb} Mo).")
    st = bank.import_statement(
        db,
        e,
        content=content,
        filename=file.filename or "releve.csv",
        account=account,
        bank_label=bank_label,
        period_from=period_from,
        period_to=period_to,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        credit_is_inflow=credit_is_inflow,
        author=created_by,
    )
    return bank.reconciliation(db, org_id, e, st)


@router.get(f"{Base}/{{sid}}")
def get_reconciliation(
    org_id: str,
    aid: str,
    sid: str,
    db: Db,
    tolerance_days: Annotated[int, Query(ge=0, le=60)] = bank.DEFAULT_TOLERANCE_DAYS,
) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return bank.reconciliation(db, org_id, e, bank.get_statement(db, e, sid), tolerance_days)


class MatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_line_id: str = Field(min_length=1, max_length=32)
    source_row: int
    created_by: str = Field(min_length=1, max_length=100)


class GroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_line_ids: list[str] = Field(min_length=1, max_length=200)
    source_rows: list[int] = Field(min_length=1, max_length=200)
    created_by: str = Field(min_length=1, max_length=100)


class ExplainIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_line_id: str | None = Field(default=None, max_length=32)
    source_row: int | None = None
    category: str = Field(max_length=30)
    note: str | None = Field(default=None, max_length=2000)
    created_by: str = Field(min_length=1, max_length=100)


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revoked_by: str = Field(min_length=1, max_length=100)


@router.post(f"{Base}/{{sid}}/matches", status_code=201)
def add_match(org_id: str, aid: str, sid: str, body: MatchIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    st = bank.get_statement(db, e, sid)
    bank.add_match(db, org_id, e, st, body.bank_line_id, body.source_row, body.created_by)
    return bank.reconciliation(db, org_id, e, st)


@router.post(f"{Base}/{{sid}}/groups", status_code=201)
def add_group(org_id: str, aid: str, sid: str, body: GroupIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    st = bank.get_statement(db, e, sid)
    bank.add_group(db, org_id, e, st, body.bank_line_ids, body.source_rows, body.created_by)
    return bank.reconciliation(db, org_id, e, st)


@router.post(f"{Base}/{{sid}}/explanations", status_code=201)
def add_explanation(org_id: str, aid: str, sid: str, body: ExplainIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    st = bank.get_statement(db, e, sid)
    bank.add_explanation(
        db,
        org_id,
        e,
        st,
        bank_line_id=body.bank_line_id,
        source_row=body.source_row,
        category=body.category,
        note=body.note,
        author=body.created_by,
    )
    return bank.reconciliation(db, org_id, e, st)


@router.post(f"{Base}/{{sid}}/decisions/{{mid}}/revoke")
def revoke(org_id: str, aid: str, sid: str, mid: str, body: RevokeIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    st = bank.get_statement(db, e, sid)
    bank.revoke(db, e, st, mid, body.revoked_by)
    return bank.reconciliation(db, org_id, e, st)
