"""Module d'audit : missions, tests, échantillons, feuilles de travail, revues humaines, clôture, export."""

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import engine as eng
from app.audit import service as svc
from app.audit import versions_diff as vd
from app.audit import work
from app.core.errors import ConflictError
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AuditEngagement, AuditWorkpaper
from app.versioning import service as versions

router = APIRouter(tags=["audit"])
Db = Annotated[Session, Depends(get_session)]
DISCLAIMER = (
    "Outil d'aide à l'audit : les tests dépistent des points à examiner ; seules les conclusions saisies "
    "par l'auditeur engagent la mission. Aucune assurance, certification ou conformité réglementaire "
    "n'est affirmée ; seuils de travail non normatifs."
)


class EngagementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    date_from: date
    date_to: date
    currency: str = Field(min_length=3, max_length=3)
    materiality: Decimal = Field(gt=0)
    materiality_basis: str = Field(min_length=3, max_length=2000)
    created_by: str = Field(min_length=1, max_length=100)


class EngagementOut(BaseModel):
    id: str
    title: str
    date_from: date
    date_to: date
    currency: str
    materiality: str
    materiality_basis: str
    created_by: str
    status: str
    closed_by: str | None
    closed_at: datetime | None
    created_at: datetime
    performance_materiality: str | None = None
    trivial_threshold: str | None = None
    conclusion: str | None = None
    planned: bool = False
    disclaimer: str = DISCLAIMER


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    text: str = Field(min_length=1, max_length=5000)
    reviewer: str = Field(min_length=1, max_length=100)
    item_ref: str | None = Field(default=None, max_length=40)


class ReviewOut(BaseModel):
    id: str
    item_ref: str | None
    status: str
    text: str
    reviewer: str
    data_version_id: str
    created_at: datetime


class TestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    created_by: str = Field(min_length=1, max_length=100)
    params: eng.TestParams = Field(default_factory=eng.TestParams)


class SampleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    created_by: str = Field(min_length=1, max_length=100)
    spec: eng.SampleSpec


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    closed_by: str = Field(min_length=1, max_length=100)
    conclusion: str = Field(min_length=10, max_length=10000)  # conclusion de l'auditeur, jamais générée


class WorkpaperOut(BaseModel):
    id: str
    kind: str
    code: str
    title: str
    created_by: str
    created_at: datetime
    data_version_id: str
    stale: bool
    conclusion: str | None
    result: dict[str, Any]
    reviews: list[ReviewOut]
    # état face à la version courante des données (liste des feuilles seulement) :
    # {state: current|superseded|impacted|unaffected, reasons: [...], superseded_by: id|None}
    impact: dict[str, Any] | None = None


def _eng_out(e: AuditEngagement) -> EngagementOut:
    return EngagementOut(
        id=e.id,
        title=e.title,
        date_from=e.date_from,
        date_to=e.date_to,
        currency=e.currency,
        materiality=str(e.materiality),
        materiality_basis=e.materiality_basis,
        created_by=e.created_by,
        status=e.status,
        closed_by=e.closed_by,
        closed_at=e.closed_at,
        created_at=e.created_at,
        performance_materiality=None if e.performance_materiality is None else str(e.performance_materiality),
        trivial_threshold=None if e.trivial_threshold is None else str(e.trivial_threshold),
        conclusion=e.conclusion,
        planned=bool((e.planning or {}).get("materiality")),
    )


def _wp_out(db: Session, w: AuditWorkpaper, current: Any) -> WorkpaperOut:
    st = svc.workpaper_state(db, w, current)
    return WorkpaperOut(
        id=w.id,
        kind=w.kind,
        code=w.code,
        title=w.title,
        created_by=w.created_by,
        created_at=w.created_at,
        data_version_id=w.data_version_id,
        stale=st["stale"],
        conclusion=st["conclusion"],
        result=w.result,
        reviews=[ReviewOut.model_validate(r, from_attributes=True) for r in st["reviews"]],
    )


def _writable(db: Session, org_id: str) -> None:
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")


@router.get("/audit/tests")
def catalog() -> list[dict[str, str]]:
    return [{"code": c, "label": m[0], "objective": m[1], "formula": m[2]} for c, m in eng.META.items()]


@router.post("/organizations/{org_id}/audits", response_model=EngagementOut, status_code=201)
def create_engagement(org_id: str, body: EngagementIn, db: Db) -> EngagementOut:
    _writable(db, org_id)
    svc.parse_period(body.date_from, body.date_to)
    e = AuditEngagement(
        organization_id=org_id,
        title=body.title.strip(),
        date_from=body.date_from,
        date_to=body.date_to,
        currency=body.currency.upper(),
        materiality=body.materiality,
        materiality_basis=body.materiality_basis.strip(),
        created_by=body.created_by.strip(),
    )
    db.add(e)
    db.commit()
    return _eng_out(e)


@router.get("/organizations/{org_id}/audits", response_model=list[EngagementOut])
def list_engagements(org_id: str, db: Db) -> list[EngagementOut]:
    get_org(db, org_id)
    rows = db.scalars(
        select(AuditEngagement)
        .where(AuditEngagement.organization_id == org_id)
        .order_by(AuditEngagement.created_at.desc())
    )
    return [_eng_out(e) for e in rows]


@router.get("/organizations/{org_id}/audits/{aid}", response_model=EngagementOut)
def get_engagement(org_id: str, aid: str, db: Db) -> EngagementOut:
    return _eng_out(svc.get_engagement(db, org_id, aid))


@router.post("/organizations/{org_id}/audits/{aid}/tests", response_model=WorkpaperOut, status_code=201)
def run_test(org_id: str, aid: str, body: TestIn, db: Db) -> WorkpaperOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    w = svc.add_test(db, org_id, e, body.code, body.params, body.created_by.strip())
    return _wp_out(db, w, versions.current_version(db, org_id))


@router.post("/organizations/{org_id}/audits/{aid}/samples", response_model=WorkpaperOut, status_code=201)
def draw_sample(org_id: str, aid: str, body: SampleIn, db: Db) -> WorkpaperOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    w = svc.add_sample(db, org_id, e, body.spec, body.created_by.strip())
    return _wp_out(db, w, versions.current_version(db, org_id))


@router.get("/organizations/{org_id}/audits/{aid}/workpapers", response_model=list[WorkpaperOut])
def list_workpapers(org_id: str, aid: str, db: Db) -> list[WorkpaperOut]:
    e = svc.get_engagement(db, org_id, aid)
    cur = versions.current_version(db, org_id)
    rows = db.scalars(
        select(AuditWorkpaper).where(AuditWorkpaper.engagement_id == e.id).order_by(AuditWorkpaper.created_at)
    )
    sheets = list(rows)
    assessed = vd.assess_workpapers(db, org_id, e)
    out = [_wp_out(db, w, cur) for w in sheets]
    for o in out:
        o.impact = assessed.get(o.id)
    return out


@router.post(
    "/organizations/{org_id}/audits/{aid}/workpapers/{wid}/reviews", response_model=ReviewOut, status_code=201
)
def add_review(org_id: str, aid: str, wid: str, body: ReviewIn, db: Db) -> ReviewOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    w = svc.get_workpaper(db, e, wid)
    r = svc.add_review(db, e, w, body.status, body.text, body.reviewer, body.item_ref)
    return ReviewOut.model_validate(r, from_attributes=True)


@router.post("/organizations/{org_id}/audits/{aid}/close", response_model=EngagementOut)
def close(org_id: str, aid: str, body: CloseIn, db: Db) -> EngagementOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    return _eng_out(work.close(db, e, body.closed_by, body.conclusion))


@router.get("/organizations/{org_id}/audits/{aid}/export.csv")
def export_csv(org_id: str, aid: str, db: Db) -> Response:
    """Synthèse des feuilles de travail et des revues (dossier de travail), avec versions de données."""
    e = svc.get_engagement(db, org_id, aid)
    cur = versions.current_version(db, org_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "Mission",
            e.title,
            f"{e.date_from} → {e.date_to}",
            e.currency,
            f"Seuil : {e.materiality}",
            e.materiality_basis,
            e.status,
        ]
    )
    w.writerow(
        [
            "Feuille",
            "Type",
            "Exceptions/éléments",
            "Obsolète",
            "Conclusion",
            "Relecteur",
            "Commentaire",
            "Élément",
            "Date",
        ]
    )
    for wp in db.scalars(
        select(AuditWorkpaper).where(AuditWorkpaper.engagement_id == e.id).order_by(AuditWorkpaper.created_at)
    ):
        out = _wp_out(db, wp, cur)
        n = out.result.get("exceptions_count", out.result.get("selected", ""))
        if not out.reviews:
            w.writerow([out.title, out.code, n, "oui" if out.stale else "non", "", "", "", "", ""])
        for r in out.reviews:
            w.writerow(
                [
                    out.title,
                    out.code,
                    n,
                    "oui" if out.stale else "non",
                    svc.REVIEW_STATUSES.get(r.status, r.status),
                    r.reviewer,
                    r.text,
                    r.item_ref or "",
                    r.created_at.isoformat(),
                ]
            )
    w.writerow([])
    w.writerow([DISCLAIMER])
    return Response(
        buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="audit_{e.id}.csv"'},
    )
