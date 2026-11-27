"""Memoire de conversation MINIMALE et structuree (pas l'historique complet envoye au modele).

Elle conserve le dossier, les periodes, le sujet, les comptes, les filtres, la derniere enquete, les
sources des faits utilises et les questions ouvertes. Elle est liee a une empreinte des donnees
importees : si les fichiers sources changent, l'etat est invalide (jamais reutilise).
"""

import hashlib
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.models import ImportBatch, SourceFile


class LastInvestigation(BaseModel):
    aggregate: str
    period_a: str
    period_b: str
    status: str
    total_change: str | None = None
    top_accounts: list[str] = Field(default_factory=list)


class ConversationState(BaseModel):
    fingerprint: str
    topic: str | None = None
    aggregate: str | None = None
    period_a: str | None = None
    period_b: str | None = None
    currency: str | None = None
    source: str | None = None
    accounts: list[str] = Field(default_factory=list)
    last_investigation: LastInvestigation | None = None
    fact_sources: list[str] = Field(default_factory=list)  # origines des faits (stables d'un tour a l'autre)
    open_questions: list[str] = Field(default_factory=list)


def data_fingerprint(session: Session, org_id: str) -> str:
    """Empreinte des fichiers importes (lots valides + SHA-256) : change si un import est ajoute,
    remplace ou modifie."""
    rows = session.execute(
        select(ImportBatch.id, SourceFile.sha256).join(SourceFile, SourceFile.batch_id == ImportBatch.id)
        .where(ImportBatch.organization_id == org_id, ImportBatch.status == "committed")
        .order_by(ImportBatch.id)).all()
    raw = "|".join(f"{b}:{h}" for b, h in rows)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def load_state(raw: dict[str, Any] | None, fingerprint: str) -> tuple[ConversationState | None, bool]:
    """(etat valide ou None, True si un etat existait mais a ete invalide par un changement de donnees)."""
    if not raw:
        return None, False
    try:
        st = ConversationState.model_validate(raw)
    except ValueError:
        return None, False
    if st.fingerprint != fingerprint:
        return None, True
    return st, False
