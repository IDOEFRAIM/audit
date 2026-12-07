"""API de la démarche d'audit en 7 étapes : connaissance, contrôle interne, suivi des recommandations."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import method as mt
from app.audit import service as svc
from app.audit import work
from app.core.errors import ConflictError
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AuditControl

router = APIRouter(tags=["audit"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}"
Level = Literal["high", "medium", "low", "not_assessed"]
Design = Literal["effective", "deficient", "not_assessed"]
Operating = Literal["effective", "deficient", "not_tested"]


def _writable(db: Session, org_id: str) -> None:
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")


@router.get(f"{Base}/phases")
def phases(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return mt.phases(db, svc.get_engagement(db, org_id, aid))


# ---------- prise de connaissance ----------


class KnowledgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=8000)
    by: str = Field(min_length=1, max_length=100)


@router.get(f"{Base}/knowledge")
def get_knowledge(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return {"sections": mt.knowledge(svc.get_engagement(db, org_id, aid)), "note": mt.NOTE}


@router.put(f"{Base}/knowledge/{{key}}")
def put_knowledge(org_id: str, aid: str, key: str, body: KnowledgeIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    mt.set_knowledge(e, key, body.text, body.by)
    db.commit()
    return {"sections": mt.knowledge(e), "note": mt.NOTE}


# ---------- contrôle interne ----------


class ControlIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cycle: str = Field(min_length=1, max_length=40)
    risk: str = Field(min_length=3, max_length=3000)
    risk_level: Level = "not_assessed"
    control: str = Field(min_length=3, max_length=3000)
    design: Design = "not_assessed"
    operating: Operating = "not_tested"
    procedure_id: str | None = Field(default=None, max_length=32)
    comment: str | None = Field(default=None, max_length=3000)
    created_by: str = Field(min_length=1, max_length=100)


class ControlPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_level: Level | None = None
    design: Design | None = None
    operating: Operating | None = None
    procedure_id: str | None = Field(default=None, max_length=32)
    comment: str | None = Field(default=None, max_length=3000)


def _c(c: AuditControl) -> dict[str, Any]:
    return {
        "id": c.id, "cycle": c.cycle, "risk": c.risk, "risk_level": c.risk_level, "control": c.control,
        "design": c.design, "operating": c.operating, "procedure_id": c.procedure_id, "comment": c.comment,
        "created_by": c.created_by, "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }


@router.get(f"{Base}/controls")
def list_controls(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    rows = mt.controls(db, e)
    return {
        "controls": [_c(c) for c in rows],
        "summary": mt.controls_summary(rows),
        "labels": {"risk": mt.RISK_LEVELS, "design": mt.DESIGN, "operating": mt.OPERATING},
        "note": mt.NOTE,
    }


@router.post(f"{Base}/controls", status_code=201)
def add_control(org_id: str, aid: str, body: ControlIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    svc.ensure_open(e)
    from app.control import closure

    closure.ensure_legacy_writable(db, e)  # registre consolide adopte : ecritures AuditControl bloquees
    if body.cycle not in {c.key for c in work.cycles(e)}:
        raise ConflictError("Cycle inconnu pour cette mission.")
    if body.procedure_id is not None:
        work.get_procedure(db, e, body.procedure_id)
    data = body.model_dump()
    for k in ("risk", "control", "created_by"):
        data[k] = data[k].strip()
    c = AuditControl(engagement_id=e.id, **data)
    db.add(c)
    db.commit()
    return _c(c)


@router.patch(f"{Base}/controls/{{cid}}")
def patch_control(org_id: str, aid: str, cid: str, body: ControlPatch, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)
    svc.ensure_open(e)
    from app.control import closure

    closure.ensure_legacy_writable(db, e)  # registre consolide adopte : ecritures AuditControl bloquees
    c = mt.get_control(db, e, cid)
    data = body.model_dump(exclude_unset=True)
    if data.get("procedure_id"):
        work.get_procedure(db, e, data["procedure_id"])
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    return _c(c)


# ---------- suivi des recommandations ----------


class FollowupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["planned", "in_progress", "implemented", "partly", "not_implemented", "abandoned"]
    owner: str | None = Field(default=None, max_length=100)
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=3000)
    by: str = Field(min_length=1, max_length=100)


@router.get(f"{Base}/followup")
def get_followup(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    rows = mt.tracking(db, e)
    return {
        "items": rows,
        "labels": mt.FOLLOWUP_STATUS,
        "summary": {
            "findings": len(rows),
            "followed": sum(1 for r in rows if r["status"] is not None),
            "implemented": sum(1 for r in rows if r["status"] == "implemented"),
            "overdue": sum(1 for r in rows if r["overdue"]),
        },
        "note": "Le suivi est un journal en ajout seul, possible après la clôture. La date d'échéance et "
        "l'état sont saisis ; « en retard » signifie seulement échéance dépassée, sans mise en œuvre "
        "ni abandon.",
    }


@router.post(f"{Base}/findings/{{fid}}/followup", status_code=201)
def add_followup(org_id: str, aid: str, fid: str, body: FollowupIn, db: Db) -> dict[str, Any]:
    _writable(db, org_id)
    e = svc.get_engagement(db, org_id, aid)  # pas de ensure_open : le suivi suit le rapport
    mt.add_followup(db, e, fid, body.status, body.owner, body.due_date, body.note, body.by)
    db.commit()
    return {"items": mt.tracking(db, e)}
