"""Modeles de l'etape III, LOT C : appreciations (conception, mise en oeuvre, fonctionnement), cheminements, populations,
echantillons, tests d'attributs, resultats, exceptions, propositions d'actualisation du risque (migration 0022, ADDITIVE).

Source de verite des travaux : `ic_result` et `ic_exception` (modifiables tant que le test n'est pas conclu). `AuditWorkpaper` ne
sert qu'a figer un instantane date. Aucun registre de risques, de controles, de preuves ni de programme de travail n'est cree :
references (`plan_risk`, `ic_control`, `kn_evidence`, `audit_procedure`, `plan_task`) uniquement."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base
from app.persistence.types import MoneyType


class IcAssessment(_Row, Base):
    """Appreciation PROFESSIONNELLE (jamais un score) : conception, mise en oeuvre ou fonctionnement d'un controle, pour un
    perimetre et une periode. Trois dimensions INDEPENDANTES : aucun champ ne se deduit d'un autre."""

    __tablename__ = "ic_assessment"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # design | implementation | functioning
    control_id: Mapped[str] = mapped_column(String(32), index=True)
    control_version: Mapped[int] = mapped_column(default=1)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    assertions: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    expected: Mapped[str | None] = mapped_column(Text, nullable=True)  # fonctionnement / controle attendu
    observed: Mapped[str | None] = mapped_column(Text, nullable=True)  # mise en oeuvre : controle constate
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # conception
    methods: Mapped[list[str]] = mapped_column(JSON, default=list)  # mise en oeuvre
    verified_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    people: Mapped[list[str]] = mapped_column(JSON, default=list)
    operations: Mapped[list[str]] = mapped_column(JSON, default=list)
    documents: Mapped[list[str]] = mapped_column(JSON, default=list)
    systems: Mapped[list[str]] = mapped_column(JSON, default=list)
    deviations: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    info_examined: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    contradiction_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    test_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # fonctionnement : tests consolides
    walkthrough_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    result: Mapped[str] = mapped_column(String(20), default="not_assessed")
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_state: Mapped[str] = mapped_column(
        String(10), default="draft"
    )  # draft | in_review | reviewed | to_review
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # LOT D (migration 0023) : appreciations de la separation des taches / des autorisations (kind sod | authorization, control_id vide)
    ext: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class IcWalkthrough(_Row, Base):
    """Cheminement d'UNE transaction a travers les activites d'une cartographie de l'etape II (lue, jamais modifiee) : travail
    d'audit date, associe a la version de la cartographie."""

    __tablename__ = "ic_walkthrough"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    process_id: Mapped[str] = mapped_column(String(32), index=True)
    process_version: Mapped[int] = mapped_column(default=1)
    process_fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    control_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    transaction_ref: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | done
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcPopulation(_Row, Base):
    __tablename__ = "ic_population"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_kind: Mapped[str] = mapped_column(
        String(20), default="manual"
    )  # journal|csv|manual|system_extract|other
    source_label: Mapped[str | None] = mapped_column(String(300), nullable=True)
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    inclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    exclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(80), default="élément")
    declared_count: Mapped[int | None] = mapped_column(nullable=True)
    required_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    fields: Mapped[list[str]] = mapped_column(JSON, default=list)  # champs disponibles pour les verifications
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    excluded_rows: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # lignes ecartees a l'import (visibles)
    quality: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    verification_state: Mapped[str] = mapped_column(
        String(14), default="unverified"
    )  # unverified | verified | rejected
    verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcPopItem(_Row, Base):
    __tablename__ = "ic_pop_item"
    __table_args__ = (Index("uq_ic_pop_item_ref", "population_id", "ref", "seq", unique=True),)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    population_id: Mapped[str] = mapped_column(String(32), index=True)
    seq: Mapped[int] = mapped_column(
        default=0
    )  # rang d'import (ordre deterministe) ; permet de conserver un doublon visible
    ref: Mapped[str] = mapped_column(String(120))
    item_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class IcTest(_Row, Base):
    """Plan de test de conformite (versionne). Rattache a une `AuditProcedure` (programme de travail unique)."""

    __tablename__ = "ic_test"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    control_id: Mapped[str] = mapped_column(String(32), index=True)
    control_version: Mapped[int] = mapped_column(default=1)
    title: Mapped[str] = mapped_column(String(300))
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    assertions: Mapped[list[str]] = mapped_column(JSON, default=list)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(100), nullable=True)
    population_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sampling_unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    method: Mapped[str | None] = mapped_column(String(14), nullable=True)
    sample_size: Mapped[int | None] = mapped_column(nullable=True)
    method_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_params: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict
    )  # parametres choisis (jamais inventes)
    exception_criteria: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_evidence: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    plan_task_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    procedure_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reuse_of: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # reutilisation explicite et justifiee
    work_state: Mapped[str] = mapped_column(String(12), default="planned")
    decision: Mapped[str] = mapped_column(
        String(10), default="retained"
    )  # retained | postponed | dropped | info_needed
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    coverage: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # intervalles couverts (D8)
    intermediate_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    followup_work: Mapped[str | None] = mapped_column(Text, nullable=True)
    conclusion: Mapped[str] = mapped_column(String(14), default="not_concluded")
    conclusion_text: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    conclusion_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    conclusion_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    workpaper_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    review: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcTestAttribute(_Row, Base):
    __tablename__ = "ic_test_attribute"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    test_id: Mapped[str] = mapped_column(String(32), index=True)
    key: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criterion: Mapped[str | None] = mapped_column(Text, nullable=True)
    check_type: Mapped[str] = mapped_column(String(20), default="manual")
    rule: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # regle deterministe optionnelle
    criterion_source: Mapped[str | None] = mapped_column(String(300), nullable=True)
    expected_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicability: Mapped[str | None] = mapped_column(Text, nullable=True)
    mandatory: Mapped[bool] = mapped_column(default=True)
    position: Mapped[int] = mapped_column(default=0)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcSample(_Row, Base):
    """Echantillon arrete : population, version, methode, parametres, graine, elements (ordre), exclusions. Historise."""

    __tablename__ = "ic_sample"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    test_id: Mapped[str] = mapped_column(String(32), index=True)
    population_id: Mapped[str] = mapped_column(String(32))
    population_fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    population_version: Mapped[int] = mapped_column(default=1)
    method: Mapped[str] = mapped_column(String(14))
    kind: Mapped[str] = mapped_column(
        String(14), default="probabilistic"
    )  # probabilistic | judgmental | exhaustive
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    seed: Mapped[str | None] = mapped_column(String(80), nullable=True)
    population_count: Mapped[int] = mapped_column(default=0)
    items: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )  # [{ref, seq, order, status, reason}]
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="active")  # active | superseded
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcResult(_Row, Base):
    """Resultat d'UN attribut pour UN element de l'echantillon. Les resultats automatiques gardent regle, donnees et provenance."""

    __tablename__ = "ic_result"
    __table_args__ = (
        Index("uq_ic_result_cell", "test_id", "item_ref", "item_seq", "attribute_id", unique=True),
    )
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    test_id: Mapped[str] = mapped_column(String(32), index=True)
    sample_id: Mapped[str] = mapped_column(String(32))
    item_ref: Mapped[str] = mapped_column(String(120))
    item_seq: Mapped[int] = mapped_column(default=0)
    attribute_id: Mapped[str] = mapped_column(String(32))
    attribute_version: Mapped[int] = mapped_column(default=1)
    value: Mapped[str] = mapped_column(
        String(14), default="not_tested"
    )  # not_tested|conforms|exception|na|cannot_test
    absence_kind: Mapped[str | None] = mapped_column(
        String(14), nullable=True
    )  # absent|not_provided|inaccessible|not_examined
    expected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    document_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    document_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict
    )  # regle, donnees, provenance, version, resultat, limites
    auto_state: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )  # computed | confirmed | contested
    auto_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    tested_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcException(_Row, Base):
    """Exception documentee individuellement. Le resultat BRUT est conserve meme si l'exception est expliquee ou compensee."""

    __tablename__ = "ic_exception"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    test_id: Mapped[str] = mapped_column(String(32), index=True)
    result_id: Mapped[str] = mapped_column(String(32), index=True)
    item_ref: Mapped[str] = mapped_column(String(120))
    attribute_id: Mapped[str] = mapped_column(String(32))
    expected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    cause_known: Mapped[bool | None] = mapped_column(nullable=True)
    cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    effect: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    info_needed: Mapped[str | None] = mapped_column(Text, nullable=True)
    compensating_control_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decision: Mapped[str] = mapped_column(
        String(10), default="open"
    )  # open|confirmed|explained|dismissed|deepen
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")
    raw: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict
    )  # resultat brut fige a la creation (jamais efface)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcRiskProposal(_Row, Base):
    """PROPOSITION d'actualisation du niveau de risque lie au controle. Aucun effet automatique sur `plan_risk` : la mise a jour
    passe par les mecanismes de decision et de revision de la planification."""

    __tablename__ = "ic_risk_proposal"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    risk_id: Mapped[str] = mapped_column(String(32), index=True)
    prior_level: Mapped[str] = mapped_column(String(15))  # niveau enregistre au moment de la proposition
    proposed_level: Mapped[str] = mapped_column(String(15))
    justification: Mapped[str] = mapped_column(Text)
    control_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    test_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    assessment_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    planning_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    # proposed | examining | accepted | refused | more_info | withdrawn | applied
    status: Mapped[str] = mapped_column(String(10), default="proposed")
    # LOT D (migration 0023) : decision motivee, niveau finalement retenu
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    retained_level: Mapped[str | None] = mapped_column(String(15), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
