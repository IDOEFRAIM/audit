"""Modeles de l'etape III, LOT G : versions de preuves (empreintes), validation par cycle, appreciation globale, instantanes de cloture
(migration 0026, ADDITIVE). Aucun second systeme documentaire ni registre : `kn_evidence` / `document` restent les sources ; l'instantane
de cloture est IMMUABLE (empreinte) et n'est pas une copie modifiable des donnees metier."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base


class IcEvidenceVersion(_Row, Base):
    """Journal des versions d'une preuve : empreinte du contenu METIER, empreinte du document, empreinte administrative (liens, collecteur...).
    Une modification purement administrative n'est pas une modification du contenu probant."""

    __tablename__ = "ic_evidence_version"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(String(32), index=True)
    seq: Mapped[int] = mapped_column(default=1)
    business_fp: Mapped[str] = mapped_column(String(40))
    admin_fp: Mapped[str] = mapped_column(String(40))
    doc_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[str] = mapped_column(String(14))  # initial|content|document|metadata|removed|inaccessible|restored
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class IcCycleValidation(_Row, Base):
    """Dossier de validation d'UN cycle (la validation signifie « revu dans son etat documente », jamais « controles efficaces »)."""

    __tablename__ = "ic_cycle_validation"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle_key: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(10), default="draft")  # draft|in_review|to_fix|validated|reopened
    version: Mapped[int] = mapped_column(default=1)
    prepared_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reserves: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # travaux ouverts conserves explicitement
    validated_fp: Mapped[str | None] = mapped_column(String(40), nullable=True)
    validated_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcGlobalAppraisal(_Row, Base):
    """Appreciation globale documentee par l'auditeur (aucune opinion d'audit, aucune generation automatique)."""

    __tablename__ = "ic_global_appraisal"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(default=1)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcClosure(_Row, Base):
    """Evenement de cloture ou de reouverture de l'etape III avec INSTANTANE immuable (empreinte)."""

    __tablename__ = "ic_closure"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    seq: Mapped[int] = mapped_column(default=1)
    kind: Mapped[str] = mapped_column(String(10))  # closed | reopened
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    snapshot_hash: Mapped[str | None] = mapped_column(String(40), nullable=True)
    cycles: Mapped[list[str]] = mapped_column(JSON, default=list)  # cycles concernes (reouverture ciblee)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str] = mapped_column(String(100), default="")
