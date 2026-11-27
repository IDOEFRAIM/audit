from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.ai import Llm
from app.core.config import Settings, get_settings
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AnalysisReport, DataVersion, ReportDraft
from app.reports import draft as drafts
from app.reports import service
from app.versioning import service as versions

router = APIRouter(tags=["reports"])
Db = Annotated[Session, Depends(get_session)]
Cfg = Annotated[Settings, Depends(get_settings)]


class ReportRequest(BaseModel):
    source: Literal["journal", "trial_balance"] | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    include_ai_summary: bool = False


class ReportOut(BaseModel):
    id: str
    period: str
    ai_summary_included: bool
    created_at: datetime
    ai_summary_note: str | None = None
    data_version_number: int | None = None  # version des donnees du rapport
    stale: bool = False  # les donnees du dossier ont change depuis ce rapport


def _out(r: AnalysisReport, note: str | None = None, db: Session | None = None) -> ReportOut:
    num, stale = None, False
    if db is not None and r.data_version_id:
        v = db.get(DataVersion, r.data_version_id)
        cur = versions.latest_version(db, r.organization_id)
        if v is not None:
            num = v.number
            stale = cur is not None and cur.fingerprint != v.fingerprint
    return ReportOut(id=r.id, period=r.period, ai_summary_included=r.ai_summary_included,
                     created_at=r.created_at, ai_summary_note=note, data_version_number=num, stale=stale)


@router.post("/organizations/{org_id}/reports", response_model=ReportOut)
def create_report(org_id: str, body: ReportRequest, db: Db, settings: Cfg, llm: Llm) -> ReportOut:
    rep, note = service.generate(db, settings, llm, org_id, source=body.source,
                                 currency=body.currency.upper() if body.currency else None,
                                 include_ai_summary=body.include_ai_summary)
    return _out(rep, note)


@router.get("/organizations/{org_id}/reports", response_model=list[ReportOut])
def list_reports(org_id: str, db: Db) -> list[ReportOut]:
    get_org(db, org_id)
    rows = db.scalars(select(AnalysisReport).where(AnalysisReport.organization_id == org_id)
                      .order_by(AnalysisReport.created_at.desc()))
    return [_out(r, db=db) for r in rows]


@router.get("/organizations/{org_id}/reports/{report_id}/pdf")
def download_report(org_id: str, report_id: str, db: Db, settings: Cfg) -> FileResponse:
    path = service.pdf_file(db, settings, org_id, report_id)
    return FileResponse(path, media_type="application/pdf", filename=f"rapport-finpilot-{report_id[:8]}.pdf")


# ---------------------------------------------------------------- rapports editables (Lot 5)

class DraftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=drafts.MAX_TITLE)
    source: Literal["journal", "trial_balance"] | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    investigation_run_ids: list[str] = Field(default_factory=list, max_length=10)
    diagnostic_run_ids: list[str] = Field(default_factory=list, max_length=5)


class SectionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commentary: str | None = Field(default=None, max_length=drafts.MAX_COMMENT)
    included: bool | None = None
    title: str | None = Field(default=None, max_length=drafts.MAX_TITLE)


class FreeSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=drafts.MAX_TITLE)
    text: str = Field(default="", max_length=drafts.MAX_COMMENT)


class DraftUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int
    title: str | None = Field(default=None, max_length=drafts.MAX_TITLE)
    edits: dict[str, SectionEdit] = Field(default_factory=dict)
    add_free_sections: list[FreeSection] = Field(default_factory=list, max_length=5)
    remove_sections: list[str] = Field(default_factory=list, max_length=20)


class FinalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int
    accept_stale: bool = False


class DraftOut(BaseModel):
    id: str
    title: str
    status: str
    revision: int
    data_version: dict[str, Any]
    current_version: dict[str, Any] | None
    stale: bool
    sections: list[dict[str, Any]]
    params: dict[str, Any]
    previous_draft_id: str | None
    report_id: str | None
    finalized_at: datetime | None
    stale_at_finalization: bool
    created_at: datetime
    updated_at: datetime


def _draft_out(db: Session, d: ReportDraft) -> DraftOut:
    stale, cur = drafts.is_stale(db, d)
    v = db.get(DataVersion, d.data_version_id)
    assert v is not None
    return DraftOut(
        id=d.id, title=d.title, status=d.status, revision=d.revision, data_version=versions.version_ref(v),
        current_version=versions.version_ref(cur) if cur else None, stale=stale,
        sections=d.sections, params=d.params,
        previous_draft_id=d.previous_draft_id, report_id=d.report_id, finalized_at=d.finalized_at,
        stale_at_finalization=d.stale_at_finalization, created_at=d.created_at, updated_at=d.updated_at)


@router.post("/organizations/{org_id}/report-drafts", response_model=DraftOut)
def create_draft(org_id: str, body: DraftCreate, db: Db) -> DraftOut:
    d = drafts.create_draft(db, org_id, title=body.title, source=body.source,
                            currency=body.currency.upper() if body.currency else None,
                            run_ids=body.diagnostic_run_ids + body.investigation_run_ids)
    return _draft_out(db, d)


@router.get("/organizations/{org_id}/report-drafts", response_model=list[DraftOut])
def list_drafts(org_id: str, db: Db) -> list[DraftOut]:
    get_org(db, org_id)
    rows = db.scalars(select(ReportDraft).where(ReportDraft.organization_id == org_id)
                      .order_by(ReportDraft.updated_at.desc()).limit(50))
    out = [_draft_out(db, d) for d in rows]
    db.commit()
    return out


@router.get("/organizations/{org_id}/report-drafts/{draft_id}", response_model=DraftOut)
def get_draft(org_id: str, draft_id: str, db: Db) -> DraftOut:
    out = _draft_out(db, drafts.get_draft(db, org_id, draft_id))
    db.commit()
    return out


@router.patch("/organizations/{org_id}/report-drafts/{draft_id}", response_model=DraftOut)
def update_draft(org_id: str, draft_id: str, body: DraftUpdate, db: Db) -> DraftOut:
    d = drafts.update_draft(
        db, org_id, draft_id, expected_revision=body.expected_revision, title=body.title,
        edits={k: v.model_dump(exclude_unset=True) for k, v in body.edits.items()},
        add_free=[f.model_dump() for f in body.add_free_sections], remove=body.remove_sections)
    return _draft_out(db, d)


@router.get("/organizations/{org_id}/report-drafts/{draft_id}/preview.pdf")
def preview_draft(org_id: str, draft_id: str, db: Db) -> Response:
    return Response(drafts.preview_pdf(db, org_id, draft_id), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="apercu-{draft_id[:8]}.pdf"'})


@router.post("/organizations/{org_id}/report-drafts/{draft_id}/finalize", response_model=DraftOut)
def finalize_draft(org_id: str, draft_id: str, body: FinalizeRequest, db: Db, settings: Cfg) -> DraftOut:
    d = drafts.finalize(db, settings, org_id, draft_id, expected_revision=body.expected_revision,
                        accept_stale=body.accept_stale)
    return _draft_out(db, d)


@router.post("/organizations/{org_id}/report-drafts/{draft_id}/revise", response_model=DraftOut)
def revise_draft(org_id: str, draft_id: str, db: Db) -> DraftOut:
    return _draft_out(db, drafts.revise(db, org_id, draft_id))
