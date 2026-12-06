"""Modeles de l'etape III, LOT A : objectifs de controle, registre des controles consolides, candidats issus de l'etape II
(migration 0020, schema ADDITIF). Les risques restent `plan_risk`, les preuves `kn_evidence`, les acteurs `kn_actor` : seules
des REFERENCES sont stockees. Suppression logique (removed_at) ; versions historiques en JSON (`history`) ; statuts independants.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base


class IcObjective(_Row, Base):
    """OBJECTIF DE CONTROLE (ce qui doit etre vrai pour couvrir un risque) : distinct de l'objectif d'AUDIT de la planification
    (`plan_objective`, simplement reference par `plan_objective_ids`)."""

    __tablename__ = "ic_objective"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # plan_risk
    assertions: Mapped[list[str]] = mapped_column(JSON, default=list)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    plan_objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # objectifs d'audit (etape I)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # kn_process
    origin: Mapped[str] = mapped_column(String(20), default="auditor")  # auditor | library_proposal
    library_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    library_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="candidate")  # candidate | retained | rejected
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcControl(_Row, Base):
    """CONTROLE consolide, a identite stable. Plusieurs risques, objectifs, cycles, processus, activites, systemes, acteurs. Les
    statuts sont INDEPENDANTS (identification, conception, mise en oeuvre, fonctionnement, revue) ; en LOT A conception, mise en
    oeuvre et fonctionnement restent « non evalue / non verifie / non teste » : aucune efficacite n'est deduite."""

    __tablename__ = "ic_control"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    activity_refs: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)  # [{process_id, node_id}]
    actor_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # responsables (kn_actor)
    system_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # kn_system
    control_type: Mapped[str] = mapped_column(
        String(12), default="unknown"
    )  # preventive | detective | unknown
    execution_mode: Mapped[str] = mapped_column(
        String(18), default="unknown"
    )  # manual|automatic|system_dependent|unknown
    frequency: Mapped[str | None] = mapped_column(String(200), nullable=True)
    frequency_basis: Mapped[str | None] = mapped_column(String(12), nullable=True)
    trigger: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_documents: Mapped[list[str]] = mapped_column(JSON, default=list)
    planned_exceptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    unknown_fields: Mapped[list[str]] = mapped_column(JSON, default=list)  # informations declarees inconnues
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    identification_status: Mapped[str] = mapped_column(
        String(12), default="identified"
    )  # identified | dropped
    drop_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    design_status: Mapped[str] = mapped_column(String(20), default="not_assessed")
    implementation_status: Mapped[str] = mapped_column(String(20), default="not_verified")
    operating_status: Mapped[str] = mapped_column(String(20), default="not_tested")
    review_state: Mapped[str] = mapped_column(
        String(12), default="draft"
    )  # draft|in_review|validated|reopened
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcCandidate(_Row, Base):
    """ORIGINE / CANDIDAT : une formulation de controle issue de l'etape II (procedure, cartographie, entretien, observation,
    systeme) ou historique (AuditControl), avec son contexte, sa version et son empreinte. Importation idempotente
    (`source_key` unique par mission). Une similitude textuelle ne prouve pas l'identite : l'auditeur rapproche."""

    __tablename__ = "ic_candidate"
    __table_args__ = (Index("uq_ic_candidate_source", "engagement_id", "source_key", unique=True),)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    source_key: Mapped[str] = mapped_column(String(220))
    kind: Mapped[str] = mapped_column(String(30))
    basis: Mapped[str] = mapped_column(String(12))  # planned|declared|observed|documented|historical
    text: Mapped[str] = mapped_column(Text)  # formulation d'origine (jamais ecrasee ; voir text_history)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_ref: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    state: Mapped[str] = mapped_column(String(12), default="candidate")  # candidate | linked | rejected
    control_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    link_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    text_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # suivi de la source : up_to_date | modified | deleted | inaccessible | replaced (jamais de modification silencieuse)
    source_state: Mapped[str] = mapped_column(String(12), default="up_to_date")
    replaced_by_key: Mapped[str | None] = mapped_column(String(220), nullable=True)
    source_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
