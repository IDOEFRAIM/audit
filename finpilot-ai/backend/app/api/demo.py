"""Chargement explicite de donnees FICTIVES de demonstration (jamais implicite)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.imports import service
from app.persistence.db import get_session
from app.persistence.models import Organization
from app.schemas.imports import ImportOptions, OrganizationOut

router = APIRouter(tags=["demo"])
DEMO_NAME = "[DÉMO] Données fictives"
DEMO_FILES = (("journal", "journal_demo.csv"), ("trial_balance", "balance_demo.csv"))


@router.post("/demo", response_model=OrganizationOut)
def load_demo(
    db: Annotated[Session, Depends(get_session)], cfg: Annotated[Settings, Depends(get_settings)]
) -> Organization:
    existing = db.scalar(select(Organization).where(Organization.name == DEMO_NAME))
    if existing is not None:
        return existing
    for _, fname in DEMO_FILES:
        if not (cfg.fixtures_dir / fname).is_file():
            raise NotFoundError(f"Fixture de démonstration introuvable : {fname}")
    org = Organization(name=DEMO_NAME, chart_of_accounts="SYSCOHADA", default_currency="XOF")
    db.add(org)
    db.commit()
    for kind, fname in DEMO_FILES:
        staged = service.stage_import(db, cfg, org.id, kind, fname,  # type: ignore[arg-type]
                                      (cfg.fixtures_dir / fname).read_bytes())
        service.commit_import(db, cfg, org.id, staged.batch_id,
                              ImportOptions(mapping=staged.suggested_mapping))
    return org
