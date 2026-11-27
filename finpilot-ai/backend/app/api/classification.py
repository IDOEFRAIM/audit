"""Classification explicite du bilan d'un dossier (déclarée par l'utilisateur, versionnée avec les règles)."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.accounting.classification import CATEGORIES, BalanceClassification, suggestion
from app.core.errors import ConflictError, ValidationFailure
from app.imports.service import get_org
from app.persistence.db import get_session
from app.versioning import service as versions

router = APIRouter(tags=["classification"])
Db = Annotated[Session, Depends(get_session)]


class ClassificationOut(BaseModel):
    classification: BalanceClassification | None
    declared_at: datetime | None
    missing: list[str]
    categories: dict[str, dict[str, str]]
    fingerprint: str | None
    disclaimer: str = (
        "Classification déclarée par l'utilisateur : le moteur la contrôle (chevauchements, "
        "soldes, rapprochement FRNG − BFR = trésorerie) mais ne la valide pas."
    )


def _out(org_class: dict[str, Any] | None, at: datetime | None) -> ClassificationOut:
    c = BalanceClassification.model_validate(org_class) if org_class else None
    return ClassificationOut(
        classification=c,
        declared_at=at,
        missing=c.missing() if c else list(CATEGORIES),
        categories={k: {"label": v[0], "side": v[1], "help": v[2]} for k, v in CATEGORIES.items()},
        fingerprint=c.fingerprint() if c else None,
    )


@router.get("/organizations/{org_id}/classification", response_model=ClassificationOut)
def get_classification(org_id: str, db: Db) -> ClassificationOut:
    org = get_org(db, org_id)
    return _out(org.balance_classification, org.classification_declared_at)


@router.get("/organizations/{org_id}/classification/suggestion")
def get_suggestion(org_id: str, db: Db) -> dict[str, Any]:
    get_org(db, org_id)
    return suggestion()


@router.put("/organizations/{org_id}/classification", response_model=ClassificationOut)
def put_classification(org_id: str, body: BalanceClassification, db: Db) -> ClassificationOut:
    """Déclare la classification. Refusée si un préfixe est classé dans deux catégories. Un changement
    crée une nouvelle version des données (les règles changent) : les analyses antérieures deviennent
    obsolètes."""
    org = get_org(db, org_id)
    if org.status == "archived":
        raise ConflictError("Dossier archivé : modification refusée.")
    overlaps = body.overlaps()
    if overlaps:
        raise ValidationFailure(
            "Un compte ne peut appartenir qu'à une catégorie : " + " ; ".join(overlaps),
            details={"overlaps": overlaps},
        )
    if not body.confirmed_by.strip():
        raise ValidationFailure(
            "Indiquez qui déclare cette classification (champ confirmed_by) : elle "
            "engage l'utilisateur, le moteur ne la valide pas."
        )
    new = body.model_dump(mode="json")
    if org.balance_classification != new:
        org.balance_classification = new
        org.classification_declared_at = datetime.now(UTC)
        db.flush()
        versions.ensure_version(db, org_id, "rules", {"classification": body.fingerprint()})
    db.commit()
    return _out(org.balance_classification, org.classification_declared_at)


@router.delete("/organizations/{org_id}/classification", response_model=ClassificationOut)
def delete_classification(org_id: str, db: Db) -> ClassificationOut:
    """Retire la classification (dimensions de bilan « Non évalué »). Les versions et analyses
    historiques sont conservées."""
    org = get_org(db, org_id)
    if org.balance_classification is not None:
        org.balance_classification = None
        org.classification_declared_at = None
        db.flush()
        versions.ensure_version(db, org_id, "rules", {"classification": None})
    db.commit()
    return _out(None, None)
