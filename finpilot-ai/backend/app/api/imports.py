from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import PayloadTooLarge
from app.imports import service
from app.persistence.db import get_session
from app.persistence.models import ImportBatch, Organization, SourceFile
from app.schemas.imports import (
    BatchSummary,
    CommitResult,
    ImportOptions,
    ImportReport,
    OrganizationCreate,
    OrganizationOut,
    StagedImport,
)
from app.versioning import service as versions

router = APIRouter(tags=["imports"])
Db = Annotated[Session, Depends(get_session)]
Cfg = Annotated[Settings, Depends(get_settings)]


@router.post("/organizations", response_model=OrganizationOut, status_code=201)
def create_organization(body: OrganizationCreate, db: Db) -> Organization:
    org = Organization(
        name=body.name.strip(), company_name=(body.company_name or "").strip() or None,
        chart_of_accounts=body.chart_of_accounts,
        default_currency=body.default_currency.upper() if body.default_currency else None,
    )
    db.add(org)
    db.commit()
    return org


@router.get("/organizations", response_model=list[OrganizationOut])
def list_organizations(db: Db, include_archived: bool = False) -> list[Organization]:
    q = select(Organization).order_by(Organization.created_at)
    if not include_archived:
        q = q.where(Organization.status != "archived")
    return list(db.scalars(q))


@router.get("/organizations/{org_id}", response_model=OrganizationOut)
def get_organization(org_id: str, db: Db) -> Organization:
    return service.get_org(db, org_id)


@router.post("/organizations/{org_id}/imports", response_model=StagedImport, status_code=201)
async def upload_import(
    org_id: str, db: Db, cfg: Cfg,
    kind: Annotated[Literal["journal", "trial_balance"], Form()],
    file: Annotated[UploadFile, File()],
) -> StagedImport:
    limit = cfg.max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)  # lecture bornee
    if len(content) > limit:
        raise PayloadTooLarge(f"Fichier trop volumineux (maximum {cfg.max_upload_mb} Mo).")
    return service.stage_import(db, cfg, org_id, kind, file.filename or "", content)


@router.get("/organizations/{org_id}/imports", response_model=list[BatchSummary])
def list_imports(org_id: str, db: Db) -> list[BatchSummary]:
    service.get_org(db, org_id)
    rows = db.execute(
        select(ImportBatch, SourceFile.original_name)
        .join(SourceFile, SourceFile.batch_id == ImportBatch.id)
        .where(ImportBatch.organization_id == org_id)
        .order_by(ImportBatch.created_at.desc())
    )
    out = []
    for b, n in rows:
        if b.status == "committed":
            versions.ensure_batch_meta(db, b)
        sha = db.scalar(select(SourceFile.sha256).where(SourceFile.batch_id == b.id))
        out.append(BatchSummary(
            id=b.id, kind=b.kind, status=b.status, original_name=n, created_at=b.created_at,
            committed_at=b.committed_at, mode=b.mode or "add", periods=list(b.periods or []),
            row_count=b.row_count, replaces_batch_id=b.replaces_batch_id,
            superseded_by_batch_id=b.superseded_by_batch_id, change_note=b.change_note, sha256=sha))
    db.commit()
    return out


@router.post("/organizations/{org_id}/imports/{batch_id}/validate", response_model=ImportReport)
def validate(org_id: str, batch_id: str, body: ImportOptions, db: Db, cfg: Cfg) -> ImportReport:
    service.get_org(db, org_id)
    return service.validate_import(db, cfg, org_id, batch_id, body)


@router.post("/organizations/{org_id}/imports/{batch_id}/commit", response_model=CommitResult)
def commit(org_id: str, batch_id: str, body: ImportOptions, db: Db, cfg: Cfg) -> CommitResult:
    service.get_org(db, org_id)
    return service.commit_import(db, cfg, org_id, batch_id, body)


@router.delete("/organizations/{org_id}/imports/{batch_id}")
def delete_import(org_id: str, batch_id: str, db: Db) -> dict[str, object]:
    """Suppression logique d'un import actif (les lignes sont conservees)."""
    service.get_org(db, org_id)
    return service.delete_import(db, org_id, batch_id)
