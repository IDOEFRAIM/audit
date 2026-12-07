"""Modeles de l'etape III, LOT G : versions de preuves (empreintes), validation par cycle, appreciation globale, instantanes de cloture
(migration 0026, ADDITIVE). Aucun second systeme documentaire ni registre : `kn_evidence` / `document` restent les sources ; l'instantane
de cloture est IMMUABLE (empreinte) et n'est pas une copie modifiable des donnees metier."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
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
    business_fp: Mapped[str] = mapped_column(String(64))  # SHA-256 (nouvelles lignes) ou SHA-1 historique (40 car.)
    admin_fp: Mapped[str] = mapped_column(String(64))
    doc_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[str] = mapped_column(String(14))  # initial|content|document|metadata|removed|inaccessible|restored
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    fields: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)  # champs metier conserves (migration 0027) : permet de lister les differences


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
    validated_fp: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)  # SHA-256 (64) ; SHA-1 historique (40) verifie tel quel
    cycles: Mapped[list[str]] = mapped_column(JSON, default=list)  # cycles concernes (reouverture ciblee)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str] = mapped_column(String(100), default="")


class IcEvidencePin(_Row, Base):
    """Version de preuve EFFECTIVEMENT utilisee par un travail (migration 0027) : identifiant de preuve + empreinte metier + SHA du document
    + champs metier conserves. Fixee a la citation ; une sauvegarde ordinaire du travail ne la change JAMAIS ; seul un reexamen explicite
    « conclusion maintenue » la met a jour. `basis` : cited (fixee a la citation) | inferred (reference anterieure au LOT G, version la plus
    proche connue : limite documentee) | reexamined. Le contenu binaire d'un ancien document n'est pas conserve (seul son SHA l'est)."""

    __tablename__ = "ic_evidence_pin"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    holder_kind: Mapped[str] = mapped_column(String(40))
    holder_id: Mapped[str] = mapped_column(String(32), index=True)
    evidence_id: Mapped[str] = mapped_column(String(32), index=True)
    fp: Mapped[str] = mapped_column(String(64))
    doc_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seq: Mapped[int | None] = mapped_column(nullable=True)
    fields: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    basis: Mapped[str] = mapped_column(String(12), default="cited")
    pinned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IcEvidenceReview(_Row, Base):
    """Reexamen EXPLICITE d'une modification de preuve par un travail (jamais une simple sauvegarde) : anciennes / nouvelles versions,
    differences, travaux concernes, impact apprecie, decision, justification, auteur declaratif, necessite d'une nouvelle revue."""

    __tablename__ = "ic_evidence_review"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    holder_kind: Mapped[str] = mapped_column(String(40))
    holder_id: Mapped[str] = mapped_column(String(32), index=True)
    evidence_id: Mapped[str] = mapped_column(String(32), index=True)
    from_fp: Mapped[str] = mapped_column(String(64))
    to_fp: Mapped[str] = mapped_column(String(64))
    from_seq: Mapped[int | None] = mapped_column(nullable=True)
    to_seq: Mapped[int | None] = mapped_column(nullable=True)
    state_at_review: Mapped[str] = mapped_column(String(14), default="modified")  # modified | removed | inaccessible
    differences: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    impacted: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    impact_text: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(String(20))  # maintained|to_modify|more_work|unusable|postponed
    justification: Mapped[str] = mapped_column(Text, default="")
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    author: Mapped[str] = mapped_column(String(100), default="")


class IcMatrixReview(_Row, Base):
    """Revue documentee de la matrice des risques et controles (projection) : empreinte de la matrice au moment de la revue ; toute
    modification ulterieure du dossier la rend « a revoir »."""

    __tablename__ = "ic_matrix_review"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    fp: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text, default="")
    reviewer: Mapped[str] = mapped_column(String(100), default="")


class IcRegistryAdoption(_Row, Base):
    """Adoption EXPLICITE du registre consolide par la mission (decision D2) : `AuditControl` reste consultable mais n'est plus modifiable ;
    les decisions historiques sont conservees dans `legacy_snapshot`. Decision non revocable au LOT G."""

    __tablename__ = "ic_registry_adoption"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    adopted_by: Mapped[str] = mapped_column(String(100), default="")
    legacy_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    legacy_hash: Mapped[str] = mapped_column(String(64), default="")
