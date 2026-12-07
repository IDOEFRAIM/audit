"""Modeles de l'etape III, LOT D : separation des taches et autorisations / validations (migration 0023, ADDITIVE).

Aucun referentiel organisationnel, aucun registre de risques ou de controles, aucun second moteur de tests, aucune population ni
echantillon : les acteurs, responsabilites, activites, regles et delegations restent ceux de l'etape II (`kn_*`), les tests, resultats et
exceptions ceux du LOT C (`ic_test`, `ic_result`, `ic_exception`). Ce module ne porte que la STRUCTURATION deterministe necessaire
(regles d'incompatibilite adoptees par l'auditeur, candidats de cumul, regles d'autorisation et delegations structurees, decisions
sur le caractere provisoire du risque lie au controle), toujours avec reference a la source et version."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base
from app.persistence.types import MoneyType


class IcSodRule(_Row, Base):
    """Regle d'incompatibilite ADOPTEE (ou ajoutee) par l'auditeur pour la mission. Les propositions de FinPilot vivent dans la
    bibliotheque de reference (code) ; elles ne s'appliquent qu'apres decision de l'auditeur."""

    __tablename__ = "ic_sod_rule"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    key: Mapped[str] = mapped_column(String(40))  # identifiant stable (SOD-xx / CUS-xx)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    nature_a: Mapped[str] = mapped_column(String(20))
    nature_b: Mapped[str] = mapped_column(String(20))
    domain: Mapped[str | None] = mapped_column(String(80), nullable=True)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    scope_mode: Mapped[str] = mapped_column(String(14), default="process")  # process | cycle | cross_process
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    exceptions: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    objective_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    compensating_hints: Mapped[list[str]] = mapped_column(JSON, default=list)
    origin: Mapped[str] = mapped_column(String(12), default="proposed")  # proposed | custom
    library_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    # proposed (adoptee non decidee) | active | inactive | excluded (justifie)
    state: Mapped[str] = mapped_column(String(10), default="inactive")
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcSodCandidate(_Row, Base):
    """Candidat de cumul : resultat d'une DETECTION deterministe a examiner (jamais une conclusion). L'empreinte (`fingerprint`)
    identifie la situation (regle, sujet, perimetre) : une nouvelle execution ne cree pas de doublon. `input_hash` detecte le
    changement des donnees sources. La decision de l'auditeur est conservee meme si le candidat devient obsolete."""

    __tablename__ = "ic_sod_candidate"
    __table_args__ = (Index("ix_ic_sod_cand_fp", "engagement_id", "fingerprint"),)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(40))
    input_hash: Mapped[str] = mapped_column(String(40))
    rule_id: Mapped[str] = mapped_column(String(32), index=True)
    rule_key: Mapped[str] = mapped_column(String(40))
    rule_version: Mapped[int] = mapped_column(default=1)
    subject_id: Mapped[str] = mapped_column(String(32))
    subject_kind: Mapped[str] = mapped_column(String(10), default="person")  # person | function
    process_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cycle_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    scope_kind: Mapped[str] = mapped_column(String(14), default="process")  # process|cycle|cross_process|chain|activity
    scope_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    resp_a: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # responsabilites (toutes les voies)
    resp_b: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    activities: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    overlap: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {state, from, to, explanation}
    bases: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {a: planned|declared|observed, b: ...}
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    risk_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    # etat : to_examine | insufficient | potential | observed | dismissed | comp_identified | comp_to_verify | obsolete
    state: Mapped[str] = mapped_column(String(16), default="to_examine")
    # fiche d'analyse (saisie de l'auditeur)
    expected_situation: Mapped[str | None] = mapped_column(Text, nullable=True)
    identified_situation: Mapped[str | None] = mapped_column(Text, nullable=True)
    corroboration: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanations: Mapped[str | None] = mapped_column(Text, nullable=True)
    contradictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    it_rights: Mapped[str | None] = mapped_column(Text, nullable=True)
    info_needed: Mapped[str | None] = mapped_column(Text, nullable=True)
    compensating: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    test_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_on_hash: Mapped[str | None] = mapped_column(String(40), nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")  # draft|in_review|reviewed|to_review
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    stale: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {state: changed|source_removed|..., diff}
    lot_f_flag: Mapped[bool] = mapped_column(default=False)
    lot_f_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    issue_key: Mapped[str | None] = mapped_column(String(60), nullable=True)  # meme problematique de controle (lot F)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcAuthRule(_Row, Base):
    """Regle d'autorisation STRUCTUREE a partir d'une regle de l'etape II (`kn_procedure.rules`) ou saisie directement. Conserve la
    source (procedure, indice, version, empreinte) et le texte original. Aucun seuil, devise ni borne n'est invente."""

    __tablename__ = "ic_auth_rule"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    operation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    process_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cycle_keys: Mapped[list[str]] = mapped_column(JSON, default=list)
    org_scope: Mapped[str | None] = mapped_column(String(200), nullable=True)  # perimetre geographique / organisationnel
    # autorites : [{actor_id, role(any|required), order}] ; mode : simple|alternative|joint|successive
    authorities: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    validation_mode: Mapped[str] = mapped_column(String(12), default="simple")
    prior_required: Mapped[bool] = mapped_column(default=False)
    min_amount: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    max_amount: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    min_inclusive: Mapped[bool] = mapped_column(default=True)
    max_inclusive: Mapped[bool] = mapped_column(default=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{field, op, value}] executables
    unresolved_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)  # texte non executable (rend la regle ambigue)
    exceptions: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_documents: Mapped[list[str]] = mapped_column(JSON, default=list)
    validation_means: Mapped[str | None] = mapped_column(String(200), nullable=True)
    basis: Mapped[str] = mapped_column(String(10), default="formal")  # formal | declared | observed
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    # source etape II
    procedure_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rule_index: Mapped[int | None] = mapped_column(nullable=True)
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    procedure_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # draft | structured | retired ; ambiguity/obsolescence sont CALCULEES (live), jamais stockees comme conclusion
    state: Mapped[str] = mapped_column(String(10), default="draft")
    # decisions motivees sur contradictions : [{other_rule_id, decision(prevails|yields), note, by, at}]
    conflicts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    structured_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    structured_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcAuthDelegation(_Row, Base):
    """Delegation STRUCTUREE (completee par l'auditeur) a partir d'une delegation declaree de l'etape II (`kn_actor.delegations`)."""

    __tablename__ = "ic_auth_delegation"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    from_actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    power: Mapped[str | None] = mapped_column(String(300), nullable=True)  # nature de pouvoir delegue (texte)
    nature: Mapped[str | None] = mapped_column(String(20), nullable=True)  # categorie de responsabilite (si precisee)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    operations: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    max_amount: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    subdelegation: Mapped[str] = mapped_column(String(8), default="unknown")  # allowed | forbidden | unknown
    replaces_holder: Mapped[str] = mapped_column(String(8), default="unknown")  # yes | no | unknown
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    basis: Mapped[str] = mapped_column(String(10), default="declared")
    source_actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_index: Mapped[int | None] = mapped_column(nullable=True)
    source_fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="draft")  # draft | structured | retired
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcRiskBasis(_Row, Base):
    """Decision professionnelle EXPLICITE sur le caractere provisoire ou non de l'appreciation du risque lie au controle (backlog
    transition de `control_provisional`). Aucune deduction automatique : jamais a partir de l'existence d'un controle, d'une reponse
    QCI, d'une conception, d'un test isole, de l'absence de candidat ou d'exception."""

    __tablename__ = "ic_risk_basis"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    risk_id: Mapped[str] = mapped_column(String(32), index=True)
    decision: Mapped[str] = mapped_column(String(14))  # provisional | non_provisional
    justification: Mapped[str] = mapped_column(Text)
    assessment_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    test_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    proposal_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_state: Mapped[str] = mapped_column(String(10), default="draft")  # draft | reviewed
    review_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="current")  # current | superseded
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
