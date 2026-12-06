"""Modeles de l'etape II : prise de connaissance de l'entite (migration 0017).

Schema ADDITIF : aucune table ni colonne de la planification n'est modifiee. Toutes les tables portent
engagement_id (isolation par mission). Suppression logique (removed_at) ; modifications journalisees dans
plan_event (entite "kn_*"). Auteurs declaratifs.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.models import Base, _now, _uuid


class _Row:
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    created_by: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnSheet(Base):
    """Fiche de connaissance de l'entite (complete le profil de plan_header.entity) + marques de themes."""

    __tablename__ = "kn_sheet"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), primary_key=True)
    # {cle: {"value": str|None, "status": "filled|unknown|not_applicable", "source": str|None, "evidence_ids": []}}
    fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # {theme_key: {"state": "not_applicable", "justification": str, "by": str}}
    theme_marks: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class KnActor(_Row, Base):
    """Acteur de l'ENTITE AUDITEE (jamais un auditeur : ceux-ci restent dans plan_auditor)."""

    __tablename__ = "kn_actor"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # direction|department|service|function|person
    name: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    holder_ids: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # fonction -> personnes (partage possible)
    function_ids: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # personne -> fonctions (cumul possible)
    role: Mapped[str] = mapped_column(String(15), default="unknown")  # manager|executor|both|unknown
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    delegations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # declarees, sans controle
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {source, evidence_ids, status}
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class KnEvidence(_Row, Base):
    """Preuve : un enregistrement, plusieurs liens (aucune duplication du fichier : Document par document_id)."""

    __tablename__ = "kn_evidence"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(25))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_person: Mapped[str | None] = mapped_column(String(200), nullable=True)
    collector: Mapped[str | None] = mapped_column(String(100), nullable=True)
    document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    document_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    page_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="unverified")
    links: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)  # [{kind, id}]
    theme_keys: Mapped[list[str]] = mapped_column(JSON, default=list)


class KnInterview(_Row, Base):
    __tablename__ = "kn_interview"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    guide_key: Mapped[str | None] = mapped_column(String(20), nullable=True)
    interviewee_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # kn_actor
    function: Mapped[str | None] = mapped_column(String(200), nullable=True)
    service: Mapped[str | None] = mapped_column(String(200), nullable=True)
    participants: Mapped[list[str]] = mapped_column(JSON, default=list)
    lead_auditor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # plan_auditor
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    duration_min: Mapped[int | None] = mapped_column(nullable=True)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    documents_requested: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="planned")  # planned|held|reviewed|cancelled
    # [{id, text, theme_keys, answer, answered_by, structured{documents,actors,activities,authorisations,
    #   controls_declared,systems,exceptions,missing}, evidence_ids, comment, status(declared|...)}]
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class KnObservation(_Row, Base):
    __tablename__ = "kn_observation"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    template_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    place: Mapped[str | None] = mapped_column(String(200), nullable=True)
    service: Mapped[str | None] = mapped_column(String(200), nullable=True)
    observed_actor_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    auditor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    process_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    activity: Mapped[str | None] = mapped_column(String(300), nullable=True)
    expected_practice: Mapped[str | None] = mapped_column(Text, nullable=True)
    declared_practice: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_practice: Mapped[str | None] = mapped_column(Text, nullable=True)
    documents_seen: Mapped[list[str]] = mapped_column(JSON, default=list)
    system_used: Mapped[str | None] = mapped_column(String(200), nullable=True)
    controls_observed: Mapped[list[str]] = mapped_column(JSON, default=list)
    exceptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    # {trigger, inputs, actor, action, document_produced, recipient, system, validation, control, exception, output}
    structured: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    comparison: Mapped[str] = mapped_column(
        String(15), default="insufficient"
    )  # match|partial|divergence|insufficient|na
    comparison_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    interview_question_ref: Mapped[dict[str, str] | None] = mapped_column(
        JSON, nullable=True
    )  # {interview_id, question_id}
    theme_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="planned")  # planned|done|reviewed


class KnProcedure(_Row, Base):
    __tablename__ = "kn_procedure"
    __table_args__ = (Index("ix_kn_proc_cycle", "engagement_id", "cycle_key"),)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    process_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    service: Mapped[str | None] = mapped_column(String(200), nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    established_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    manual_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    actor_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        String(12), default="unknown"
    )  # written|unwritten|partial|unknown|obsolete|na
    # [{order, activity, actor_id, action, input_doc, output_doc, system, approver, control, allowed_exception, manual_ref, theme_keys}]
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # [{kind(delegation|ceiling|numbering|retention|control|frequency|reconciliation|validation|responsibility|exception), text, value|None, source}]
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # [{step_order, criterion, declared, observed, source, evidence_ids, outcome(match|gap|unknown), explanation, consequence, risk_ref, future_check}]
    matrix: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # versions anterieures de la procedure
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    theme_keys: Mapped[list[str]] = mapped_column(JSON, default=list)


class KnProcess(_Row, Base):
    """Carte de processus : UN modele (noeuds + liens) partage par la vue graphique et la vue tabulaire."""

    __tablename__ = "kn_process"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft|to_review|validated
    template_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lanes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{id, label, actor_id}]
    # [{id, label, lane_id, actor_id, category, kind(activity|decision|start|end), systems, documents_in, documents_out,
    #   controls, status(planned|declared|observed|validated), theme_keys, evidence_ids, procedure_ids, x, y}]
    nodes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    edges: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{id, source, target, label}]
    validated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class KnItem(_Row, Base):
    """Elements de suivi issus de la prise de connaissance : point a approfondir, demande documentaire,
    contradiction, observation a realiser, procedure a documenter, proposition de risque (reference)."""

    __tablename__ = "kn_item"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open|in_progress|resolved|dropped
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    theme_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # [{kind, id, ref?, statement?}]
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    for_step3: Mapped[bool] = mapped_column(default=False)
    risk_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class KnRiskLink(_Row, Base):
    """Complement de prise de connaissance d'un risque du REGISTRE UNIQUE (plan_risk) : aucun registre parallele.
    Relie le risque aux processus, activites, sources, controles identifies et conserve l'historique des rapprochements."""

    __tablename__ = "kn_risk_link"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    risk_id: Mapped[str] = mapped_column(String(32), index=True)  # plan_risk
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    node_refs: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)  # [{process_id, node_id}]
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{kind, id, ref?}]
    theme_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    # controles IDENTIFIES (jamais evalues) : [{origin(planned|declared|observed), text, ref}]
    controls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    causes: Mapped[str | None] = mapped_column(Text, nullable=True)
    consequences: Mapped[str | None] = mapped_column(Text, nullable=True)
    likelihood_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    impact_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # investigations / points pour l'etape III
    # [{other_risk_id, decision(same|related|distinct), by, at, justification}] : jamais de fusion automatique
    reconciliations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class KnDossier(Base):
    """Etat de revue du dossier de prise de connaissance (un par mission) : brouillon / en revue / valide."""

    __tablename__ = "kn_dossier"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft|in_review|validated
    version: Mapped[int] = mapped_column(default=0)  # numero de la derniere validation
    prepared_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(100), nullable=True)
    validated_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # reserves / limites : decision de l'auditeur
    fingerprints: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict
    )  # empreinte par module a la validation
    # [{version, validated_by, validated_at, decision, fingerprints, counts, reopened_by?, reopen_reason?}]
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class KnSystem(_Row, Base):
    """Systeme d'information de l'ENTITE (referentiel minimal) : prepare l'appreciation des controles informatiques (etape III)
    sans la realiser. Une information non documentee reste « manquante » ; « inconnue » est une declaration explicite."""

    __tablename__ = "kn_system"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(
        String(20), default="other"
    )  # accounting|erp|stock|production|payroll|banking|other
    function: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_owner_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # kn_actor
    technical_owner: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    user_profiles: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # [{profile, description, users}]
    access_management: Mapped[str | None] = mapped_column(Text, nullable=True)
    interfaces: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # [{system_id|name, direction, description}]
    financial_data: Mapped[list[str]] = mapped_column(JSON, default=list)
    backups: Mapped[str | None] = mapped_column(Text, nullable=True)
    logging: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_procedure: Mapped[str | None] = mapped_column(Text, nullable=True)
    incidents: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # [{date, description, source}]
    # controles IDENTIFIES (jamais evalues) : [{text, nature(automatic|manual|unknown), origin(planned|declared|observed), source}]
    controls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{kind, id}]
    field_status: Mapped[dict[str, str]] = mapped_column(
        JSON, default=dict
    )  # champ -> declared|observed|documented|unverified
    declared_unknown: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # champs declares inconnus par l'entite/l'auditeur


class KnResponsibility(_Row, Base):
    """Responsabilite STRUCTUREE (independante du diagramme) : qui (fonction ou personne) fait quoi, avec quelle nature, sur
    quelle base (prevue / declaree / observee), eventuellement partagee ou temporaire (delegation)."""

    __tablename__ = "kn_responsibility"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    actor_id: Mapped[str] = mapped_column(String(32), index=True)  # kn_actor (fonction ou personne)
    activity: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(20))
    basis: Mapped[str] = mapped_column(String(10), default="declared")  # planned|declared|observed
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    process_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    node_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    shared_with: Mapped[list[str]] = mapped_column(
        JSON, default=list
    )  # autres acteurs partageant la responsabilite
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)  # affectation temporaire
    delegated_from_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
