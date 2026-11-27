from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.investigation import service
from app.investigation.models import InvestigationResult, InvestigationScope
from app.persistence.db import get_session

router = APIRouter(tags=["investigations"])
Db = Annotated[Session, Depends(get_session)]


@router.post("/organizations/{org_id}/investigations", response_model=InvestigationResult)
def investigate(org_id: str, scope: InvestigationScope, db: Db) -> InvestigationResult:
    """Enquete deterministe sur la variation d'un agregat entre deux periodes (aucun LLM)."""
    return service.investigate_recorded(db, org_id, scope)
