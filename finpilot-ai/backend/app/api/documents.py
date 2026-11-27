"""API de la gestion documentaire : pièces justificatives, extraction, rattachements, justification."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import PayloadTooLarge
from app.documents import extract as ex
from app.documents import service as svc
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import Document, DocumentLink

router = APIRouter(tags=["documents"])
Db = Annotated[Session, Depends(get_session)]
Cfg = Annotated[Settings, Depends(get_settings)]
Org = "/organizations/{org_id}"
TargetKind = Literal[
    "journal_entry", "audit_workpaper", "audit_procedure", "audit_misstatement", "audit_finding"
]


class LinkOut(BaseModel):
    id: str
    target_kind: str
    target_id: str
    note: str | None
    created_by: str
    created_at: datetime
    removed_by: str | None
    removed_at: datetime | None


class DocOut(BaseModel):
    id: str
    original_name: str
    sha256: str
    size_bytes: int
    mime: str
    doc_type: str
    status: str
    uploaded_by: str
    uploaded_at: datetime
    extraction: dict[str, Any] | None
    doc_date: date | None
    amount_ttc: str | None
    amount_ht: str | None
    amount_vat: str | None
    currency: str | None
    third_party: str | None
    reference: str | None
    notes: str | None
    confirmed_by: str | None
    confirmed_at: datetime | None
    archived_by: str | None
    archived_at: datetime | None
    links: list[LinkOut] = []
    duplicate: bool = False


def _money(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


def _out(db: Session, d: Document, *, history: bool = False, duplicate: bool = False) -> DocOut:
    links = svc.all_links(db, d) if history else svc.active_links(db, d)
    return DocOut(
        id=d.id,
        original_name=d.original_name,
        sha256=d.sha256,
        size_bytes=d.size_bytes,
        mime=d.mime,
        doc_type=d.doc_type,
        status=d.status,
        uploaded_by=d.uploaded_by,
        uploaded_at=d.uploaded_at,
        extraction=d.extraction,
        doc_date=d.doc_date,
        amount_ttc=_money(d.amount_ttc),
        amount_ht=_money(d.amount_ht),
        amount_vat=_money(d.amount_vat),
        currency=d.currency,
        third_party=d.third_party,
        reference=d.reference,
        notes=d.notes,
        confirmed_by=d.confirmed_by,
        confirmed_at=d.confirmed_at,
        archived_by=d.archived_by,
        archived_at=d.archived_at,
        links=[LinkOut.model_validate(lk, from_attributes=True) for lk in links],
        duplicate=duplicate,
    )


@router.get("/documents/meta")
def meta() -> dict[str, Any]:
    return {
        "doc_types": svc.DOC_TYPES,
        "targets": svc.TARGETS,
        "ocr_available": ex.ocr_available(),
        "accepted": ["PDF", "PNG", "JPEG", "TIFF"],
    }


@router.post(f"{Org}/documents", response_model=DocOut, status_code=201)
async def upload(
    org_id: str,
    db: Db,
    cfg: Cfg,
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[str, Form()] = "other",
    uploaded_by: Annotated[str, Form()] = "",
) -> DocOut:
    limit = cfg.max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)  # lecture bornée
    if len(content) > limit:
        raise PayloadTooLarge(f"Fichier trop volumineux (maximum {cfg.max_upload_mb} Mo).")
    d, dup = svc.upload(db, cfg, org_id, file.filename or "", content, doc_type, uploaded_by)
    return _out(db, d, duplicate=dup)


@router.get(f"{Org}/documents", response_model=list[DocOut])
def list_documents(
    org_id: str,
    db: Db,
    q: str | None = None,
    doc_type: str | None = None,
    linked: bool | None = None,
    include_archived: bool = False,
) -> list[DocOut]:
    return [_out(db, d) for d in svc.list_docs(db, org_id, q, doc_type, linked, include_archived)]


@router.get(f"{Org}/documents/{{did}}", response_model=DocOut)
def get_document(org_id: str, did: str, db: Db) -> DocOut:
    return _out(db, svc.get_doc(db, org_id, did), history=True)


@router.get(f"{Org}/documents/{{did}}/file")
def get_file(org_id: str, did: str, db: Db, cfg: Cfg) -> FileResponse:
    d = svc.get_doc(db, org_id, did)
    return FileResponse(
        svc.file_path(cfg, d),
        media_type=d.mime,
        filename=d.original_name,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"},
    )


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed_by: str = Field(min_length=1, max_length=100)
    doc_type: str | None = None
    doc_date: date | None = None
    amount_ttc: Decimal | None = Field(default=None, ge=0)
    amount_ht: Decimal | None = Field(default=None, ge=0)
    amount_vat: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    third_party: str | None = Field(default=None, max_length=200)
    reference: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=5000)


@router.patch(f"{Org}/documents/{{did}}", response_model=DocOut)
def confirm(org_id: str, did: str, body: ConfirmIn, db: Db) -> DocOut:
    d = svc.get_doc(db, org_id, did)
    fields = body.model_dump(exclude_unset=True, exclude={"confirmed_by"})
    if fields.get("currency"):
        fields["currency"] = fields["currency"].upper()
    return _out(db, svc.confirm(db, d, fields, body.confirmed_by), history=True)


@router.post(f"{Org}/documents/{{did}}/extract", response_model=DocOut)
def re_extract(org_id: str, did: str, db: Db, cfg: Cfg) -> DocOut:
    d = svc.get_doc(db, org_id, did)
    svc.run_extraction(cfg, d)
    db.commit()
    return _out(db, d, history=True)


class ByIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    by: str = Field(min_length=1, max_length=100)


@router.post(f"{Org}/documents/{{did}}/archive", response_model=DocOut)
def archive(org_id: str, did: str, body: ByIn, db: Db) -> DocOut:
    return _out(db, svc.archive(db, svc.get_doc(db, org_id, did), body.by), history=True)


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_kind: TargetKind
    target_id: str = Field(min_length=1, max_length=100)
    created_by: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=2000)


@router.post(f"{Org}/documents/{{did}}/links", response_model=LinkOut, status_code=201)
def add_link(org_id: str, did: str, body: LinkIn, db: Db) -> LinkOut:
    d = svc.get_doc(db, org_id, did)
    lk = svc.link(db, d, body.target_kind, body.target_id, body.created_by, body.note)
    return LinkOut.model_validate(lk, from_attributes=True)


@router.post(f"{Org}/documents/{{did}}/links/{{lid}}/remove", response_model=LinkOut)
def remove_link(org_id: str, did: str, lid: str, body: ByIn, db: Db) -> LinkOut:
    lk: DocumentLink = svc.unlink(db, svc.get_doc(db, org_id, did), lid, body.by)
    return LinkOut.model_validate(lk, from_attributes=True)


@router.get(f"{Org}/documents/{{did}}/suggestions")
def suggestions(
    org_id: str, did: str, db: Db, window_days: Annotated[int, Query(ge=0, le=366)] = 31
) -> dict[str, Any]:
    return svc.suggestions(db, svc.get_doc(db, org_id, did), window_days)


@router.get(f"{Org}/linked-documents")
def linked_documents(org_id: str, target_kind: TargetKind, target_id: str, db: Db) -> list[dict[str, Any]]:
    return [
        {
            "link_id": lk.id,
            "document_id": d.id,
            "original_name": d.original_name,
            "doc_type": d.doc_type,
            "amount_ttc": _money(d.amount_ttc),
            "doc_date": None if d.doc_date is None else d.doc_date.isoformat(),
            "confirmed": d.confirmed_by is not None,
            "linked_by": lk.created_by,
        }
        for lk, d in svc.docs_for(db, org_id, target_kind, target_id)
    ]


@router.get(f"{Org}/pieces")
def list_pieces(
    org_id: str,
    db: Db,
    q: str | None = None,
    unlinked: bool = False,
    min_amount: Annotated[Decimal, Query(ge=0)] = Decimal(0),
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict[str, Any]:
    get_org(db, org_id)
    pieces = svc.pieces(db, org_id)
    linked = svc.linked_entry_ids(db, org_id)
    rows = []
    for p in sorted(pieces.values(), key=lambda x: (x.first_date, x.entry_id)):
        if unlinked and p.entry_id in linked:
            continue
        if p.amount < min_amount:
            continue
        desc = sorted(p.descriptions)[0] if p.descriptions else ""
        if q and q.lower() not in f"{p.entry_id} {desc} {' '.join(p.accounts)}".lower():
            continue
        rows.append(
            {
                "entry_id": p.entry_id,
                "date": p.first_date.isoformat(),
                "amount": str(p.amount),
                "accounts": sorted(p.accounts),
                "description": desc,
                "journal_code": p.journal_code,
                "justified": p.entry_id in linked,
            }
        )
    return {"total": len(rows), "items": rows[:limit]}


@router.get(f"{Org}/justification")
def justification(
    org_id: str,
    db: Db,
    threshold: Annotated[Decimal, Query(ge=0)] = Decimal(0),
    date_from: date | None = None,
    date_to: date | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    return svc.justification(
        db, org_id, threshold, date_from, date_to, currency.upper() if currency else None
    )
