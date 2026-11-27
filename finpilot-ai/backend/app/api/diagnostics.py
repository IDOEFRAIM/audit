"""Diagnostic financier (tranche performance) et notes de l'utilisateur sur les analyses enregistrées."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.diagnostic.models import DiagnosticResult, DiagnosticScope
from app.diagnostic.service import diagnose_recorded
from app.imports.service import get_org
from app.persistence.db import get_session
from app.persistence.models import AnalysisNote, AnalysisRun

router = APIRouter(tags=["diagnostics"])
Db = Annotated[Session, Depends(get_session)]
MAX_NOTE = 5000


@router.post("/organizations/{org_id}/diagnostics", response_model=DiagnosticResult)
def create_diagnostic(org_id: str, scope: DiagnosticScope, db: Db) -> DiagnosticResult:
    """Diagnostic de performance déterministe (aucun LLM), enregistré avec sa version de données."""
    if get_org(db, org_id).status == "archived":
        raise ConflictError("Dossier archivé : nouvelle analyse refusée.")
    return diagnose_recorded(db, org_id, scope)


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=MAX_NOTE)


class NoteOut(BaseModel):
    id: str
    run_id: str
    data_version_id: str
    text: str
    created_at: datetime


def _run(db: Session, org_id: str, run_id: str) -> AnalysisRun:
    get_org(db, org_id)
    run = db.get(AnalysisRun, run_id)
    if run is None or run.organization_id != org_id:
        raise NotFoundError("Analyse introuvable.")
    return run


@router.post("/organizations/{org_id}/runs/{run_id}/notes", response_model=NoteOut, status_code=201)
def add_note(org_id: str, run_id: str, body: NoteIn, db: Db) -> NoteOut:
    """Ajoute une observation de l'utilisateur ; le résultat figé de l'analyse n'est pas modifié."""
    run = _run(db, org_id, run_id)
    text = body.text.strip()
    if not text:
        raise ConflictError("Note vide.")
    n = AnalysisNote(organization_id=org_id, run_id=run.id, data_version_id=run.data_version_id, text=text)
    db.add(n)
    db.commit()
    return NoteOut.model_validate(n, from_attributes=True)


@router.get("/organizations/{org_id}/runs/{run_id}/notes", response_model=list[NoteOut])
def list_notes(org_id: str, run_id: str, db: Db) -> list[NoteOut]:
    run = _run(db, org_id, run_id)
    rows = db.scalars(
        select(AnalysisNote).where(AnalysisNote.run_id == run.id).order_by(AnalysisNote.created_at)
    )
    return [NoteOut.model_validate(n, from_attributes=True) for n in rows]
