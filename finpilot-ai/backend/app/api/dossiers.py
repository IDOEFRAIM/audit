"""Dossier d'analyse : synthese, versions de donnees, historique et fraicheur des analyses."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.ai.client import LLMStatus
from app.ai.schemas import AskRequest
from app.core.errors import NotFoundError, ValidationFailure
from app.diagnostic.models import DiagnosticScope
from app.diagnostic.service import diagnose_recorded
from app.imports.service import get_org
from app.investigation.models import InvestigationScope
from app.investigation.service import investigate_recorded
from app.persistence.db import get_session
from app.persistence.models import AnalysisRun, DataVersion, ImportBatch, SourceFile
from app.schemas.imports import BatchSummary, OrganizationOut
from app.versioning import service as versions

router = APIRouter(tags=["dossiers"])
Db = Annotated[Session, Depends(get_session)]
RECENT_RUNS = 30


class VersionOut(BaseModel):
    id: str
    number: int
    fingerprint: str
    rules_version: str
    chart_of_accounts: str | None
    parent_version_id: str | None
    action: str
    change: dict[str, Any]
    batches: list[dict[str, Any]]
    periods: list[str]
    currencies: list[str]
    created_at: datetime
    is_current: bool = False
    reproducible: bool = True
    missing_data: list[str] = []


class RunOut(BaseModel):
    id: str
    kind: str
    title: str
    params: dict[str, Any]
    created_at: datetime
    engine_version: str
    previous_run_id: str | None
    conversation_id: str | None
    data_version: dict[str, Any]
    status: str  # current | partially_impacted | obsolete | non_reproducible
    reason: str
    current_version: dict[str, Any]
    changed_imports: list[dict[str, Any]]


class RunDetail(RunOut):
    result: dict[str, Any]  # resultat deterministe tel qu'il a ete produit (jamais modifie)


class DossierSummary(BaseModel):
    organization: OrganizationOut
    current_version: VersionOut | None
    periods: list[str]
    currencies: list[str]
    imports: list[BatchSummary]
    versions: list[VersionOut]
    runs: list[RunOut]
    status_counts: dict[str, int]
    needs_refresh: bool


class _NoLLM:
    """Client factice : un recalcul depuis le dossier est toujours deterministe (aucun appel LLM)."""

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - jamais appele
        raise AssertionError("LLM non sollicite")

    def status(self) -> LLMStatus:  # pragma: no cover
        return LLMStatus("", "", False, "")


def _version_out(session: Session, v: DataVersion, current: DataVersion | None,
                 check_repro: bool = True) -> VersionOut:
    ok, missing = versions.reproducibility(session, v) if check_repro else (True, [])
    return VersionOut(
        id=v.id, number=v.number, fingerprint=v.fingerprint, rules_version=v.rules_version,
        chart_of_accounts=v.chart_of_accounts, parent_version_id=v.parent_version_id, action=v.action,
        change=v.change, batches=v.batches, periods=v.periods, currencies=v.currencies,
        created_at=v.created_at, is_current=current is not None and v.id == current.id,
        reproducible=ok, missing_data=missing)


def _run_out(session: Session, run: AnalysisRun, current: DataVersion, detail: bool = False
             ) -> RunOut | RunDetail:
    st = versions.run_status(session, run, current)
    old = session.get(DataVersion, run.data_version_id)
    base: dict[str, Any] = dict(
        id=run.id, kind=run.kind, title=run.title, params=run.params, created_at=run.created_at,
        engine_version=run.engine_version, previous_run_id=run.previous_run_id,
        conversation_id=run.conversation_id, data_version=versions.version_ref(old) if old else {},
        status=st.status, reason=st.reason, current_version=st.current_version,
        changed_imports=st.changed_imports)
    return RunDetail(**base, result=run.result) if detail else RunOut(**base)


@router.get("/organizations/{org_id}/dossier", response_model=DossierSummary)
def dossier(org_id: str, db: Db) -> DossierSummary:
    org = get_org(db, org_id)
    current = versions.current_version(db, org_id)
    batches = []
    rows = db.execute(select(ImportBatch, SourceFile.original_name, SourceFile.sha256).join(
        SourceFile, SourceFile.batch_id == ImportBatch.id).where(
        ImportBatch.organization_id == org_id, ImportBatch.status != "staged").order_by(
        ImportBatch.created_at.desc()))
    for b, name, sha in rows:
        if b.status == "committed":
            versions.ensure_batch_meta(db, b)
        batches.append(BatchSummary(
            id=b.id, kind=b.kind, status=b.status, original_name=name, created_at=b.created_at,
            committed_at=b.committed_at, mode=b.mode or "add", periods=list(b.periods or []),
            row_count=b.row_count, replaces_batch_id=b.replaces_batch_id,
            superseded_by_batch_id=b.superseded_by_batch_id, change_note=b.change_note, sha256=sha))
    db.commit()
    all_versions = list(db.scalars(select(DataVersion).where(DataVersion.organization_id == org_id)
                                   .order_by(DataVersion.number.desc())))
    runs: list[RunOut] = []
    counts: dict[str, int] = {}
    if current is not None:
        for r in db.scalars(select(AnalysisRun).where(AnalysisRun.organization_id == org_id)
                            .order_by(AnalysisRun.created_at.desc()).limit(RECENT_RUNS)):
            out = _run_out(db, r, current)
            assert isinstance(out, RunOut)
            runs.append(out)
            counts[out.status] = counts.get(out.status, 0) + 1
    return DossierSummary(
        organization=OrganizationOut.model_validate(org, from_attributes=True),
        current_version=_version_out(db, current, current) if current else None,
        periods=list(current.periods) if current else [],
        currencies=list(current.currencies) if current else [],
        imports=batches,
        versions=[_version_out(db, v, current, check_repro=False) for v in all_versions],
        runs=runs, status_counts=counts,
        needs_refresh=any(k in counts for k in ("obsolete", "partially_impacted", "non_reproducible")))


@router.get("/organizations/{org_id}/versions", response_model=list[VersionOut])
def list_versions(org_id: str, db: Db) -> list[VersionOut]:
    get_org(db, org_id)
    current = versions.current_version(db, org_id)
    db.commit()
    rows = db.scalars(select(DataVersion).where(DataVersion.organization_id == org_id)
                      .order_by(DataVersion.number.desc()))
    return [_version_out(db, v, current) for v in rows]


@router.get("/organizations/{org_id}/versions/{version_id}", response_model=VersionOut)
def get_version(org_id: str, version_id: str, db: Db) -> VersionOut:
    get_org(db, org_id)
    current = versions.current_version(db, org_id)
    return _version_out(db, versions.get_version(db, org_id, version_id), current)


@router.get("/organizations/{org_id}/versions/{version_id}/diff")
def version_diff(org_id: str, version_id: str, db: Db,
                 against: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None) -> dict[str, Any]:
    """Changements pertinents entre une version et une autre (par defaut : la version courante)."""
    get_org(db, org_id)
    old = versions.get_version(db, org_id, version_id)
    new = versions.get_version(db, org_id, against) if against else versions.current_version(db, org_id)
    if new is None:
        raise NotFoundError("Aucune version courante.")
    return versions.diff_versions(old, new)


@router.get("/organizations/{org_id}/runs", response_model=list[RunOut])
def list_runs(org_id: str, db: Db, kind: str | None = None) -> list[RunOut]:
    get_org(db, org_id)
    current = versions.current_version(db, org_id)
    if current is None:
        return []
    q = select(AnalysisRun).where(AnalysisRun.organization_id == org_id)
    if kind:
        q = q.where(AnalysisRun.kind == kind)
    out = [_run_out(db, r, current) for r in db.scalars(q.order_by(AnalysisRun.created_at.desc()).limit(100))]
    return [o for o in out if isinstance(o, RunOut)]


def _get_run(db: Session, org_id: str, run_id: str) -> AnalysisRun:
    run = db.get(AnalysisRun, run_id)
    if run is None or run.organization_id != org_id:
        raise NotFoundError("Analyse introuvable.")
    return run


@router.get("/organizations/{org_id}/runs/{run_id}", response_model=RunDetail)
def get_run(org_id: str, run_id: str, db: Db) -> RunDetail:
    get_org(db, org_id)
    run = _get_run(db, org_id, run_id)
    current = versions.current_version(db, org_id)
    assert current is not None
    out = _run_out(db, run, current, detail=True)
    assert isinstance(out, RunDetail)
    return out


@router.post("/organizations/{org_id}/runs/{run_id}/recompute", response_model=RunDetail)
def recompute(org_id: str, run_id: str, db: Db) -> RunDetail:
    """Relance l'analyse sur la version COURANTE des donnees. L'ancienne analyse est conservee
    telle quelle ; la nouvelle la reference (previous_run_id)."""
    get_org(db, org_id)
    run = _get_run(db, org_id, run_id)
    if versions.current_version(db, org_id) is None:
        raise ValidationFailure("Aucune donnée dans ce dossier : recalcul impossible.")
    new_id: str | None
    if run.kind == "investigation":
        scope = InvestigationScope.model_validate({**run.params, "version_id": None})
        new_id = investigate_recorded(db, org_id, scope, previous_run_id=run.id).run_id
    elif run.kind == "diagnostic":
        dscope = DiagnosticScope.model_validate({**run.params, "version_id": None})
        new_id = diagnose_recorded(db, org_id, dscope, previous_run_id=run.id).run_id
    elif run.kind == "ai_answer":
        p = run.params
        resp = ai_service.ask(db, _NoLLM(), org_id, AskRequest(
            question=str(p["question"]), use_llm=False, source=p.get("source"), currency=p.get("currency")))
        new_id = resp.run_id
        fresh = db.get(AnalysisRun, new_id) if new_id else None
        if fresh is not None:
            fresh.previous_run_id = run.id
            db.commit()
    else:
        raise ValidationFailure("Type d'analyse non recalculable.")
    if new_id is None:
        raise ValidationFailure("Le recalcul n'a produit aucun résultat enregistrable "
                                "(ex. enquête impossible sur les données actuelles).")
    return get_run(org_id, new_id, db)
