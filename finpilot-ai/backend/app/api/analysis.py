from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.chart import MAPPINGS, AccountMapping
from app.analytics import service as analytics
from app.analytics.models import AnalysisResult, Comparison
from app.anomalies import service as anomalies
from app.anomalies.rules import AnomalyConfig
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AccountingAnomaly, Organization
from app.schemas.imports import OrganizationOut
from app.versioning import service as versions

router = APIRouter(tags=["analysis"])
Db = Annotated[Session, Depends(get_session)]
Source = Literal["journal", "trial_balance"]


class OrganizationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    company_name: str | None = Field(default=None, max_length=200)
    status: Literal["active", "archived"] | None = None
    chart_of_accounts: str | None = Field(default=None, max_length=50)
    default_currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class AnomalyOut(BaseModel):
    id: str
    batch_id: str
    kind: str
    severity: str
    description: str
    rule: str
    observed: dict[str, object]
    source_rows: list[int]
    status: str


class AnomalyStatusPatch(BaseModel):
    status: Literal["open", "reviewed", "dismissed"]


@router.patch("/organizations/{org_id}", response_model=OrganizationOut)
def patch_organization(org_id: str, body: OrganizationPatch, db: Db) -> Organization:
    org = get_org(db, org_id)
    if body.name is not None:
        org.name = body.name.strip()
    if "company_name" in body.model_fields_set:
        org.company_name = (body.company_name or "").strip() or None
    if body.status is not None:
        org.status = body.status  # archiver ne supprime rien : les donnees et l'historique sont conserves
    rules_changed = False
    if "chart_of_accounts" in body.model_fields_set:
        coa = body.chart_of_accounts
        if coa is not None and coa.strip().upper() not in MAPPINGS:
            from app.core.errors import ValidationFailure
            raise ValidationFailure(f"Référentiel non pris en charge : {coa!r}. "
                                    f"Disponibles : {sorted(MAPPINGS)}.")
        new_coa = coa.strip().upper() if coa else None
        rules_changed = new_coa != org.chart_of_accounts
        org.chart_of_accounts = new_coa
    if "default_currency" in body.model_fields_set:
        org.default_currency = body.default_currency.upper() if body.default_currency else None
    db.flush()
    if rules_changed:  # le referentiel fait partie des regles : nouvelle version si des donnees existent
        versions.ensure_version(db, org_id, "rules", {"chart_of_accounts": org.chart_of_accounts})
    db.commit()
    return org


@router.get("/organizations/{org_id}/analysis", response_model=AnalysisResult)
def get_analysis(
    org_id: str, db: Db, source: Source | None = None, currency: str | None = None,
    year: int | None = Query(default=None, ge=1900, le=2200),
    period_from: str | None = Query(default=None, pattern=r"^\d{4}(-\d{2})?$"),
    period_to: str | None = Query(default=None, pattern=r"^\d{4}(-\d{2})?$"),
) -> AnalysisResult:
    return analytics.analyze_org(db, org_id, source=source, currency=currency, year=year,
                                 period_from=period_from, period_to=period_to)


@router.post("/organizations/{org_id}/analysis", response_model=AnalysisResult)
def post_analysis(
    org_id: str, db: Db, mapping: Annotated[AccountMapping, Body(embed=True)],
    source: Source | None = None, currency: str | None = None,
) -> AnalysisResult:
    """Variante avec mapping comptable surcharge (stateless)."""
    return analytics.analyze_org(db, org_id, source=source, currency=currency,
                                 mapping_override=mapping)


@router.get("/organizations/{org_id}/analysis/compare", response_model=Comparison)
def compare(
    org_id: str, db: Db, period_a: str, period_b: str, source: Source | None = None,
    currency: str | None = None,
) -> Comparison:
    return analytics.compare_periods(db, org_id, period_a, period_b, source=source,
                                     currency=currency)


@router.post("/organizations/{org_id}/anomalies/detect", response_model=anomalies.DetectionSummary)
def detect(
    org_id: str, db: Db, config: Annotated[AnomalyConfig | None, Body()] = None
) -> anomalies.DetectionSummary:
    return anomalies.run_detection(db, org_id, config)


@router.get("/organizations/{org_id}/anomalies", response_model=list[AnomalyOut])
def list_anomalies(
    org_id: str, db: Db, status: str | None = None, severity: str | None = None,
    kind: str | None = None,
) -> list[AccountingAnomaly]:
    get_org(db, org_id)
    q = select(AccountingAnomaly).where(
        AccountingAnomaly.organization_id == org_id,
        AccountingAnomaly.batch_id.in_(versions.active_batch_ids(db, org_id)))  # imports actifs seulement
    if status:
        q = q.where(AccountingAnomaly.status == status)
    if severity:
        q = q.where(AccountingAnomaly.severity == severity)
    if kind:
        q = q.where(AccountingAnomaly.kind == kind)
    return list(db.scalars(q.order_by(AccountingAnomaly.severity, AccountingAnomaly.id)))


@router.patch("/organizations/{org_id}/anomalies/{anomaly_id}", response_model=AnomalyOut)
def set_anomaly_status(org_id: str, anomaly_id: str, body: AnomalyStatusPatch, db: Db
                       ) -> AccountingAnomaly:
    a = anomalies.get_anomaly(db, org_id, anomaly_id)
    a.status = body.status
    db.commit()
    return a


@router.get("/organizations/{org_id}/anomalies/{anomaly_id}/lines")
def anomaly_lines(org_id: str, anomaly_id: str, db: Db) -> list[dict[str, object]]:
    return anomalies.source_lines(db, org_id, anomaly_id)
