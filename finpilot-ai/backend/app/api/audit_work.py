"""API de la mission d'audit complète : planification, feuilles maîtresses, programme, échantillons audités,
anomalies relevées, points d'audit, tableau de bord, dossier de synthèse PDF."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import misstatements as mst
from app.audit import planning as pl
from app.audit import report, work
from app.audit import service as svc
from app.core.errors import ConflictError
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AuditFinding, AuditMisstatement, AuditProcedure, AuditSampleItem

router = APIRouter(tags=["audit"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}"


def _writable(db: Session, org_id: str) -> None:
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")


# ---------- planification ----------


class PlanningIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    materiality: pl.MaterialityPlan
    cycles: list[pl.Cycle] | None = Field(default=None, max_length=40)
    balance_period_n: str | None = Field(default=None, max_length=50)
    balance_period_n1: str | None = Field(default=None, max_length=50)


@router.get(f"{Base}/planning")
def get_planning(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    n, n1 = work.chosen_periods(db, org_id, e)
    return {
        "benchmarks": work.benchmarks(db, org_id, e),
        "plan": (e.planning or {}).get("materiality"),
        "cycles": [c.model_dump() for c in work.cycles(e)],
        "cycles_note": pl.CYCLES_NOTE,
        "balance_periods": work.balance_periods(db, org_id, e),
        "balance_period_n": n,
        "balance_period_n1": n1,
        "practice_note": pl.PRACTICE_NOTE,
        "assertions": pl.ASSERTIONS,
    }


@router.put(f"{Base}/planning")
def put_planning(org_id: str, aid: str, body: PlanningIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    work.set_planning(
        db, org_id, e, body.materiality, body.cycles, body.balance_period_n, body.balance_period_n1
    )
    return get_planning(org_id, aid, db)


# ---------- feuilles maîtresses ----------


class AuthorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    created_by: str = Field(min_length=1, max_length=100)


@router.get(f"{Base}/lead-schedule")
def lead(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return work.lead_schedule(db, org_id, svc.get_engagement(db, org_id, aid))


@router.get(f"{Base}/ledger")
def ledger(
    org_id: str, aid: str, db: Db, account: Annotated[str, Query(min_length=1, max_length=30)]
) -> dict[str, Any]:
    return svc.account_ledger(db, org_id, svc.get_engagement(db, org_id, aid), account.strip())


@router.post(f"{Base}/lead-schedule/freeze", status_code=201)
def freeze(org_id: str, aid: str, body: AuthorIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    w = work.freeze_lead(db, org_id, svc.get_engagement(db, org_id, aid), body.created_by.strip())
    return {"id": w.id, "title": w.title, "data_version_id": w.data_version_id}


# ---------- programme ----------


class ProcedureOut(BaseModel):
    id: str
    cycle: str
    title: str
    assertions: str
    test_code: str | None
    source: str
    status: str
    workpaper_ids: list[str]
    conclusion: str | None
    na_reason: str | None
    prepared_by: str | None
    prepared_at: datetime | None
    reviewed_by: str | None
    reviewed_at: datetime | None


class ProcedureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cycle: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=3, max_length=300)
    assertions: str = Field(default="", max_length=40)
    test_code: str | None = Field(default=None, max_length=40)


class ProcedurePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = None
    conclusion: str | None = Field(default=None, max_length=5000)
    na_reason: str | None = Field(default=None, max_length=2000)
    workpaper_ids: list[str] | None = Field(default=None, max_length=50)


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["preparer", "reviewer"]
    name: str = Field(min_length=1, max_length=100)


def _p(p: AuditProcedure) -> ProcedureOut:
    return ProcedureOut.model_validate(p, from_attributes=True)


@router.get(f"{Base}/program", response_model=list[ProcedureOut])
def program(org_id: str, aid: str, db: Db) -> list[ProcedureOut]:
    return [_p(p) for p in work.procedures(db, svc.get_engagement(db, org_id, aid))]


@router.post(f"{Base}/program/init", response_model=list[ProcedureOut])
def init_program(org_id: str, aid: str, db: Db) -> list[ProcedureOut]:
    _writable(db, org_id)
    return [_p(p) for p in work.init_program(db, svc.get_engagement(db, org_id, aid))]


@router.post(f"{Base}/program", response_model=ProcedureOut, status_code=201)
def add_procedure(org_id: str, aid: str, body: ProcedureIn, db: Db) -> ProcedureOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    return _p(
        work.add_procedure(db, e, body.cycle, body.title.strip(), body.assertions.strip(), body.test_code)
    )


@router.patch(f"{Base}/program/{{pid}}", response_model=ProcedureOut)
def patch_procedure(org_id: str, aid: str, pid: str, body: ProcedurePatch, db: Db) -> ProcedureOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    p = work.get_procedure(db, e, pid)
    return _p(work.update_procedure(db, e, p, body.model_dump(exclude_none=True)))


@router.post(f"{Base}/program/{{pid}}/run", status_code=201)
def run_procedure(org_id: str, aid: str, pid: str, body: AuthorIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    w = work.run_procedure(db, org_id, e, work.get_procedure(db, e, pid), body.created_by.strip())
    return {"workpaper_id": w.id, "title": w.title}


@router.post(f"{Base}/program/{{pid}}/signoff", response_model=ProcedureOut)
def signoff(org_id: str, aid: str, pid: str, body: SignIn, db: Db) -> ProcedureOut:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    return _p(work.sign(db, e, work.get_procedure(db, e, pid), body.role, body.name))


# ---------- échantillonnage ----------


class SizeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confidence: Decimal = Field(default=Decimal(95), ge=50, le=99)
    tolerable: Decimal | None = Field(default=None, gt=0)
    min_amount: Decimal = Field(default=Decimal(0), ge=0)


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_ref: str = Field(min_length=1, max_length=40)
    audited_value: Decimal
    note: str = Field(default="", max_length=2000)
    auditor: str = Field(min_length=1, max_length=100)


@router.post(f"{Base}/sample-size")
def sample_size(org_id: str, aid: str, body: SizeIn, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return work.mus_size(db, org_id, e, body.confidence, body.tolerable, body.min_amount)


@router.post(f"{Base}/workpapers/{{wid}}/items", status_code=201)
def record_item(org_id: str, aid: str, wid: str, body: ItemIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    it = work.record_item(
        db, e, svc.get_workpaper(db, e, wid), body.item_ref, body.audited_value, body.note, body.auditor
    )
    return {"id": it.id, "item_ref": it.item_ref, "audited_value": str(it.audited_value)}


@router.get(f"{Base}/workpapers/{{wid}}/items")
def list_items(org_id: str, aid: str, wid: str, db: Db) -> list[dict[str, Any]]:
    e = svc.get_engagement(db, org_id, aid)
    res: dict[str, AuditSampleItem] = work.sample_results(db, svc.get_workpaper(db, e, wid))
    return [
        {
            "item_ref": k,
            "audited_value": str(v.audited_value),
            "note": v.note,
            "auditor": v.auditor,
            "created_at": v.created_at.isoformat(),
        }
        for k, v in res.items()
    ]


@router.get(f"{Base}/workpapers/{{wid}}/evaluation")
def evaluation(
    org_id: str, aid: str, wid: str, db: Db, confidence: Annotated[Decimal, Query(ge=50, le=99)] = Decimal(95)
) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return work.evaluate_sample(db, e, svc.get_workpaper(db, e, wid), confidence)


# ---------- anomalies relevées ----------


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["corrected", "uncorrected", "proposed"]
    decided_by: str = Field(min_length=1, max_length=100)


def _m(m: AuditMisstatement) -> dict[str, Any]:
    return {
        "id": m.id,
        "description": m.description,
        "kind": m.kind,
        "cycle": m.cycle,
        "lines": m.lines,
        "amount": str(m.amount),
        "effect_result": str(m.effect_result),
        "effect_equity": str(m.effect_equity),
        "status": m.status,
        "workpaper_id": m.workpaper_id,
        "created_by": m.created_by,
        "decided_by": m.decided_by,
        "created_at": m.created_at.isoformat(),
    }


@router.get(f"{Base}/misstatements")
def list_misstatements(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return {"items": [_m(m) for m in work.misstatements(db, e)], "summary": work.misstatement_summary(db, e)}


@router.post(f"{Base}/misstatements", status_code=201)
def add_misstatement(org_id: str, aid: str, body: mst.MisstatementIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    return _m(work.add_misstatement(db, org_id, svc.get_engagement(db, org_id, aid), body))


@router.post(f"{Base}/misstatements/{{mid}}/decision")
def decide(org_id: str, aid: str, mid: str, body: DecisionIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    return _m(work.decide(db, svc.get_engagement(db, org_id, aid), mid, body.status, body.decided_by))


# ---------- points d'audit ----------


class FindingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=300)
    observation: str = Field(min_length=3, max_length=5000)
    risk: Literal["high", "medium", "low"]
    recommendation: str = Field(min_length=3, max_length=5000)
    procedure_id: str | None = Field(default=None, max_length=32)
    created_by: str = Field(min_length=1, max_length=100)


class FindingPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    management_response: str | None = Field(default=None, max_length=5000)
    status: Literal["open", "communicated", "closed"] | None = None
    risk: Literal["high", "medium", "low"] | None = None
    recommendation: str | None = Field(default=None, min_length=3, max_length=5000)


def _f(f: AuditFinding) -> dict[str, Any]:
    return {
        "id": f.id,
        "title": f.title,
        "observation": f.observation,
        "risk": f.risk,
        "recommendation": f.recommendation,
        "management_response": f.management_response,
        "status": f.status,
        "procedure_id": f.procedure_id,
        "created_by": f.created_by,
        "created_at": f.created_at.isoformat(),
        "updated_at": f.updated_at.isoformat(),
    }


@router.get(f"{Base}/findings")
def list_findings(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return [_f(f) for f in work.findings(db, svc.get_engagement(db, org_id, aid))]


@router.post(f"{Base}/findings", status_code=201)
def add_finding(org_id: str, aid: str, body: FindingIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    svc.ensure_open(e)
    if body.procedure_id is not None:
        work.get_procedure(db, e, body.procedure_id)
    f = AuditFinding(
        engagement_id=e.id,
        title=body.title.strip(),
        observation=body.observation.strip(),
        risk=body.risk,
        recommendation=body.recommendation.strip(),
        procedure_id=body.procedure_id,
        created_by=body.created_by.strip(),
    )
    db.add(f)
    db.commit()
    return _f(f)


@router.patch(f"{Base}/findings/{{fid}}")
def patch_finding(org_id: str, aid: str, fid: str, body: FindingPatch, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    svc.ensure_open(e)
    f = work.get_finding(db, e, fid)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(f, k, v)
    db.commit()
    return _f(f)


# ---------- synthèse ----------


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return work.dashboard(db, svc.get_engagement(db, org_id, aid))


@router.get(f"{Base}/report.pdf")
def report_pdf(org_id: str, aid: str, db: Db) -> Response:
    e = svc.get_engagement(db, org_id, aid)
    return Response(
        report.render(db, org_id, e),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="dossier_audit_{e.id}.pdf"'},
    )
