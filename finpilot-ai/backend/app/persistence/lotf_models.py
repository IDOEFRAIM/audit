"""Modeles de l'etape III, LOT F : constats, associations de consolidation, recommandations, communications, rapports, conclusions par
cycle (migration 0025, ADDITIVE).

Aucun second registre de risques, de controles, de preuves, de programme de travail ni de suivi : les objets des LOT A a E, `kn_evidence`,
`AuditProcedure` et `AuditFinding` / `AuditFollowup` restent les references. D11 : `ic_finding` est la SOURCE DE VERITE de la
formulation d'un constat structure ; `AuditFinding` ne porte que la communication (champs derives au moment de la communication,
instantane fige dans `ic_communication`), jamais une seconde formulation concurrente."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base


class IcFinding(_Row, Base):
    __tablename__ = "ic_finding"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    ref: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    qualification: Mapped[str] = mapped_column(String(14), default="potential")  # potential|confirmed|dismissed|limitation|gap
    origin: Mapped[str | None] = mapped_column(String(60), nullable=True)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    system_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    control_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    criterion: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {text, source, version, scope, period_from, period_to}
    condition: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {text, tested, count, population, sample, dates, limits}
    cause: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {state: confirmed|declared|supposed|to_deepen|unknown, text}
    effect: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {kinds, text, amounts:[{amount, currency, source, method, nature, limits}]}
    contradictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    compensating: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{control_id, note}]
    scope_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {level, justification, significant, significant_note}
    qualification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")  # draft|in_review|to_fix|reviewed|to_review
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    communication_state: Mapped[str] = mapped_column(String(12), default="none")  # none|prepared|communicated|response
    issue_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    audit_finding_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcFindingLink(_Row, Base):
    """Association constat ↔ resultat source (conserve type, identifiant, version, empreinte, motif, auteur). La suppression d'une
    association (logique) ne supprime jamais le resultat source."""

    __tablename__ = "ic_finding_link"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    finding_id: Mapped[str] = mapped_column(String(32), index=True)
    source_kind: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str] = mapped_column(String(32))
    source_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    label: Mapped[str | None] = mapped_column(String(300), nullable=True)
    consulted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="active")  # active | dissociated
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcConsolDecision(_Row, Base):
    """Decision de l'auditeur sur un element du centre de consolidation (ecarte, reporte, limitation, lacune, investigation)."""

    __tablename__ = "ic_consol_decision"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    source_kind: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str] = mapped_column(String(32))
    fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decision: Mapped[str] = mapped_column(String(14))  # dismissed|postponed|limitation|gap|investigation
    note: Mapped[str] = mapped_column(Text)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcRecommendation(_Row, Base):
    __tablename__ = "ic_recommendation"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    finding_id: Mapped[str] = mapped_column(String(32), index=True)
    ref: Mapped[str] = mapped_column(String(24))
    text: Mapped[str] = mapped_column(Text)
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    concerns: Mapped[str | None] = mapped_column(Text, nullable=True)  # cause ou risque concerne
    action: Mapped[str | None] = mapped_column(Text, nullable=True)
    service: Mapped[str | None] = mapped_column(String(200), nullable=True)
    priority: Mapped[str | None] = mapped_column(String(10), nullable=True)  # low|moderate|high (convention interne)
    owner_proposed: Mapped[str | None] = mapped_column(String(200), nullable=True)
    due_proposed: Mapped[date | None] = mapped_column(Date, nullable=True)
    indicator: Mapped[str | None] = mapped_column(Text, nullable=True)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    response: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {state, action_proposed, already_engaged, owner, due, comments, document_id, date, by}
    followup_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # AuditFollowup (suivi existant)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcCommunication(_Row, Base):
    """INSTANTANE FIGE de la version effectivement communiquee d'un constat (jamais reecrit)."""

    __tablename__ = "ic_communication"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    finding_id: Mapped[str] = mapped_column(String(32), index=True)
    finding_version: Mapped[int] = mapped_column(default=1)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    audit_finding_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="prepared")  # prepared | communicated
    prepared_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    communicated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    communicated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcReport(_Row, Base):
    """Version d'un rapport des faiblesses (dossier interne ou rapport destine a la direction), avec contenu fige."""

    __tablename__ = "ic_report"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    level: Mapped[str] = mapped_column(String(10), default="management")  # internal | management
    title: Mapped[str] = mapped_column(String(300))
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {cycle_keys, finding_ids, sections}
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # contenu FIGE a la generation
    state: Mapped[str] = mapped_column(String(12), default="draft")  # draft|in_review|reviewed|prepared|communicated|revised
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcCycleConclusion(_Row, Base):
    """Synthese motivee par cycle (appreciation de l'auditeur ; jamais deduite). Prepare la validation du LOT G sans la realiser."""

    __tablename__ = "ic_cycle_conclusion"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle_key: Mapped[str] = mapped_column(String(40))
    result: Mapped[str] = mapped_column(String(14), default="not_concluded")  # not_concluded|concluded|limited|impossible
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    open_points: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
