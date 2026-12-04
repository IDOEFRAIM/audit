"""Modeles de la planification de mission (migration 0014).

Toutes les tables portent engagement_id : une planification appartient a UNE mission (isolation verifiee par les
services, qui refusent tout lien vers une ligne d'une autre mission). Suppression logique ou par statut ; les
decisions et modifications sont journalisees dans PlanEvent (ajout seul).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models import Base, _now, _uuid
from app.persistence.types import MoneyType


class PlanHeader(Base):
    """Dossier de planification : profil de l'entite, parametres du calendrier, statut metier, version."""

    __tablename__ = "plan_header"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    engagement_type: Mapped[str] = mapped_column(String(20), default="financial_audit")
    responsible: Mapped[str | None] = mapped_column(String(100), nullable=True)
    general_objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    entity: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    version_number: Mapped[int] = mapped_column(Integer, default=0)
    analysis_data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanCycle(Base):
    __tablename__ = "plan_cycle"
    __table_args__ = (Index("uq_plan_cycle_key", "engagement_id", "key", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    key: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    prefixes: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(15), default="to_review")
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    entities: Mapped[list[str]] = mapped_column(JSON, default=list)
    particularities: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin: Mapped[str] = mapped_column(String(10), default="library")
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    exclusion_validated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    exclusion_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanDocument(Base):
    """Document de reference : lettre de mission, balance, journal, etats financiers, rapport precedent..."""

    __tablename__ = "plan_document"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(255))
    doc_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    fiscal_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    batch_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlanObjective(Base):
    __tablename__ = "plan_objective"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    assertions: Mapped[list[str]] = mapped_column(JSON, default=list)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    origin: Mapped[str] = mapped_column(String(10), default="manual")
    template_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="proposed")
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    # Couverture : « auto » (couvert par les travaux liés), « not_applicable » ou « provisional », ces deux
    # décisions exigeant une justification (coverage_note) : aucun objectif retenu n'est laissé sans couverture.
    coverage_status: Mapped[str] = mapped_column(String(15), default="auto")
    coverage_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PlanRisk(Base):
    __tablename__ = "plan_risk"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(30), default="other")
    accounts: Mapped[list[str]] = mapped_column(JSON, default=list)
    assertions: Mapped[list[str]] = mapped_column(JSON, default=list)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    factors: Mapped[list[str]] = mapped_column(JSON, default=list)
    origin: Mapped[str] = mapped_column(String(20), default="manual")
    signal_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    fact: Mapped[str | None] = mapped_column(Text, nullable=True)
    hypothesis: Mapped[str | None] = mapped_column(Text, nullable=True)
    inherent_level: Mapped[str] = mapped_column(String(15), default="not_assessed")
    control_level: Mapped[str] = mapped_column(String(15), default="not_assessed")
    detection_level: Mapped[str] = mapped_column(String(15), default="not_assessed")
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_info: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="proposed")
    significant: Mapped[bool] = mapped_column(default=False)
    significant_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    response: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    grid_version: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )  # grille RND appliquée à la validation
    lineage: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict
    )  # merged_from / merged_into / split_from / split_into
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanAuditor(Base):
    """Profil professionnel reutilisable d'une mission a l'autre. Ce n'est PAS un compte d'acces."""

    __tablename__ = "plan_auditor"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(150))
    function: Mapped[str | None] = mapped_column(String(100), nullable=True)
    experience: Mapped[str] = mapped_column(String(15), default="unknown")
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)  # compétences DÉCLARÉES
    verified_skills: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # compétences VÉRIFIÉES (sous-ensemble confirmé)
    specialisations: Mapped[list[str]] = mapped_column(JSON, default=list)
    hours_per_day: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    weekdays: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    unavailability: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    conflicts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlanMember(Base):
    __tablename__ = "plan_member"
    __table_args__ = (Index("uq_plan_member", "engagement_id", "auditor_id", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    auditor_id: Mapped[str] = mapped_column(ForeignKey("plan_auditor.id"))
    role: Mapped[str] = mapped_column(String(30))
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    independence_declared_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    independence_declared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    independence_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlanTask(Base):
    __tablename__ = "plan_task"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    step: Mapped[str] = mapped_column(String(20), default="planning")
    work_type: Mapped[str] = mapped_column(String(30), default="other")
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    deliverable: Mapped[str | None] = mapped_column(String(300), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    hours: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    hours_basis: Mapped[str] = mapped_column(String(15), default="unset")
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    owner_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contributor_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    reviewer_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_required: Mapped[bool] = mapped_column(default=True)
    depends_on: Mapped[list[str]] = mapped_column(JSON, default=list)
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list)  # compétences OBLIGATOIRES
    desirable_skills: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # compétences souhaitables (préférence)
    min_experience: Mapped[str | None] = mapped_column(
        String(15), nullable=True
    )  # niveau minimal (hypothèse configurable)
    documents: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(15), default="planned")
    origin: Mapped[str] = mapped_column(String(10), default="manual")
    template_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanProposal(Base):
    """Proposition du moteur ou de l'agent : jamais appliquee sans decision nominative. Rattachee a la version
    des donnees et a la version de planification utilisees pour la produire."""

    __tablename__ = "plan_proposal"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    origin: Mapped[str] = mapped_column(String(20), default="deterministic")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    plan_version: Mapped[int] = mapped_column(Integer, default=0)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlanVersion(Base):
    """Instantane fige d'une planification validee. Ajout seul."""

    __tablename__ = "plan_version"
    __table_args__ = (Index("uq_plan_version", "engagement_id", "number", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validated_by: Mapped[str] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlanEvent(Base):
    """Piste de modification : entite, ancienne et nouvelle valeur, origine, auteur DECLARE (pas d'authentification
    applicative), justification, version. Ajout seul."""

    __tablename__ = "plan_event"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action: Mapped[str] = mapped_column(String(30))
    old: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    new: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    origin: Mapped[str] = mapped_column(String(20), default="user")
    author: Mapped[str] = mapped_column(String(100), default="")
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_version: Mapped[int] = mapped_column(Integer, default=0)
    impacted: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class PlanAccountOverride(Base):
    """Correction manuelle du rattachement d'un compte à un cycle (migration 0016). Clé = numéro de compte : la
    correction survit à une réimportation. Elle prime sur la règle automatique tant que le cycle existe."""

    __tablename__ = "plan_account_override"
    __table_args__ = (Index("uq_plan_override_account", "engagement_id", "account", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    account: Mapped[str] = mapped_column(String(40))
    cycle_key: Mapped[str] = mapped_column(String(40))
    justification: Mapped[str] = mapped_column(Text)
    provisional: Mapped[bool] = mapped_column(
        default=False
    )  # choix provisoire : le compte reste « à confirmer »
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanChecklistItem(Base):
    """Document attendu de la checklist documentaire de la mission (migration 0016)."""

    __tablename__ = "plan_checklist_item"
    __table_args__ = (Index("ix_plan_checklist_eng_key", "engagement_id", "key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    key: Mapped[str | None] = mapped_column(
        String(60), nullable=True
    )  # modèle de la bibliothèque (None = ajout manuel)
    title: Mapped[str] = mapped_column(String(200))
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(15), default="expected")
    requested_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    origin: Mapped[str] = mapped_column(String(10), default="library")
    created_by: Mapped[str] = mapped_column(String(100), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlanRiskGrid(Base):
    """Grille qualitative RI/RC → RND, versionnée (globale). Une nouvelle version n'altère jamais les évaluations déjà
    validées : chaque risque validé mémorise la version appliquée (migration 0016)."""

    __tablename__ = "plan_risk_grid"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    mapping: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    rationale: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
