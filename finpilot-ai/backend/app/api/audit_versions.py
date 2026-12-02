"""API de comparaison des versions de données d'une mission (lecture seule)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.audit import versions_diff as vd
from app.persistence.db import get_session
from app.persistence.models import DataVersion
from app.versioning import service as versions

router = APIRouter(tags=["audit-versions"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/versions"


@router.get(Base)
def list_versions(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    svc.get_engagement(db, org_id, aid)
    cur = versions.current_version(db, org_id)
    rows = db.scalars(
        select(DataVersion).where(DataVersion.organization_id == org_id).order_by(DataVersion.number)
    )
    return {
        "current_id": cur.id if cur else None,
        "versions": [
            {
                **versions.version_ref(v),
                "action": v.action,
                "imports": [
                    {"name": s["original_name"], "kind": s["kind"], "mode": s.get("mode", "add")}
                    for s in v.batches
                ],
            }
            for v in rows
        ],
    }


@router.get(f"{Base}/compare")
def compare(
    org_id: str,
    aid: str,
    db: Db,
    from_id: Annotated[str | None, Query(max_length=32)] = None,
    to_id: Annotated[str | None, Query(max_length=32)] = None,
    period: Annotated[str | None, Query(max_length=50)] = None,
) -> dict[str, Any]:
    e = svc.get_engagement(db, org_id, aid)
    return vd.balance_diff(db, org_id, e, from_id, to_id, period)
