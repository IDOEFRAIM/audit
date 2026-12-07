"""Modeles de donnees.

Chaque ressource metier est rattachee a une Organization (isolation logique ;
voir docs/security.md pour les limites du mode mono-utilisateur).
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.persistence.types import MoneyType


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organization"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    # Referentiel explicitement choisi par l'utilisateur (jamais deduit du pays).
    chart_of_accounts: Mapped[str | None] = mapped_column(String(50), nullable=True)
    default_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Dossier d'analyse = Organization enrichie (pas de doublon) : nom du dossier (name), entreprise,
    # statut actif/archive (un dossier archive garde toutes ses donnees mais n'accepte plus d'import).
    company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='active', server_default='active')
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=_now,
                                                        onupdate=_now)
    # Classification EXPLICITE du bilan (declaree par l'utilisateur, jamais inferee) : voir
    # app/accounting/classification.py. Fait partie des regles de la version des donnees.
    balance_classification: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    classification_declared_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)


class FiscalPeriod(Base):
    __tablename__ = "fiscal_period"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    label: Mapped[str] = mapped_column(String(50))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class ImportBatch(Base):
    __tablename__ = "import_batch"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # journal | trial_balance
    status: Mapped[str] = mapped_column(String(20), default="staged")  # staged|committed|rejected
    column_mapping: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    validation_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Semantique de versionnement : add | complete | replace | correct. 'replace'/'correct' designent
    # le lot remplace (status -> superseded). Suppression logique : status 'deleted'. Les lignes ne sont
    # jamais effacees : les versions historiques restent reproductibles.
    mode: Mapped[str] = mapped_column(String(20), default='add', server_default='add')
    replaces_batch_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    superseded_by_batch_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    periods: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    import_options: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_file: Mapped["SourceFile"] = relationship(back_populates="batch", uselist=False)


class SourceFile(Base):
    """Fichier original conserve tel quel (tracabilite)."""

    __tablename__ = "source_file"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batch.id"), unique=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))  # genere par l'app, jamais fourni
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    batch: Mapped[ImportBatch] = relationship(back_populates="source_file")


class Account(Base):
    __tablename__ = "account"
    __table_args__ = (Index("uq_account_org_code", "organization_id", "code", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"))
    code: Mapped[str] = mapped_column(String(20))
    label: Mapped[str | None] = mapped_column(String(300), nullable=True)


class AccountingEntry(Base):
    __tablename__ = "accounting_entry"
    __table_args__ = (Index("ix_entry_org_date", "organization_id", "entry_date"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"))
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batch.id"), index=True)
    entry_id: Mapped[str] = mapped_column(String(100))  # numero de piece source
    entry_date: Mapped[date] = mapped_column(Date)
    account_code: Mapped[str] = mapped_column(String(20))
    account_label: Mapped[str | None] = mapped_column(String(300), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # donnee NON FIABLE
    debit: Mapped[Decimal] = mapped_column(MoneyType)
    credit: Mapped[Decimal] = mapped_column(MoneyType)
    currency: Mapped[str] = mapped_column(String(3))
    journal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    source_row: Mapped[int] = mapped_column(Integer)


class TrialBalance(Base):
    __tablename__ = "trial_balance"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batch.id"), index=True)
    account_code: Mapped[str] = mapped_column(String(20))
    account_label: Mapped[str | None] = mapped_column(String(300), nullable=True)
    period: Mapped[str] = mapped_column(String(50))
    currency: Mapped[str] = mapped_column(String(3))
    opening_debit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    opening_credit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    movement_debit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    movement_credit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    closing_debit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    closing_credit: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    source_row: Mapped[int] = mapped_column(Integer)


class FinancialMetric(Base):
    __tablename__ = "financial_metric"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    period: Mapped[str] = mapped_column(String(50))
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    value: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)  # None = non calculable
    status: Mapped[str] = mapped_column(String(20))  # computed | insufficient_data
    formula: Mapped[str] = mapped_column(Text)
    source_accounts: Mapped[list[str]] = mapped_column(JSON, default=list)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)


class AccountingAnomaly(Base):
    __tablename__ = "accounting_anomaly"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # identifiant stable (hash)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batch.id"), index=True)
    kind: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(Text)
    rule: Mapped[str] = mapped_column(String(100))
    observed: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_rows: Mapped[list[int]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|reviewed|dismissed


class AnalysisReport(Base):
    __tablename__ = "analysis_report"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    period: Mapped[str] = mapped_column(String(50))
    pdf_path: Mapped[str] = mapped_column(String(500))
    ai_summary_included: Mapped[bool] = mapped_column(default=False)
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AnalysisNote(Base):
    """Observation / conclusion de l'utilisateur sur une analyse enregistree. Ajout seul : l'analyse
    (resultat fige) n'est jamais modifiee ; la note garde la version de donnees de l'analyse."""

    __tablename__ = "analysis_note"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("analysis_run.id"), index=True)
    data_version_id: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ReportDraft(Base):
    """Rapport editable. Les sections issues du moteur (`blocks`) sont figees a la creation et ne sont
    pas modifiables ; seuls le commentaire de l'utilisateur, l'inclusion d'une section et les sections
    libres le sont. Une fois finalise, le brouillon est immuable (revision = nouveau brouillon)."""

    __tablename__ = "report_draft"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    data_version_id: Mapped[str] = mapped_column(ForeignKey("data_version.id"))
    title: Mapped[str] = mapped_column(String(200))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # source, devise, analyses incluses
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(Integer, default=1)  # concurrence optimiste
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | finalized
    previous_draft_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    report_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # PDF final (AnalysisReport)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stale_at_finalization: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class AIConversation(Base):
    __tablename__ = "ai_conversation"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # Memoire structuree minimale (voir app/ai/state.py) ; invalidee si les donnees sources changent.
    state: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DataVersion(Base):
    """Version des donnees d'un dossier : photographie de l'ensemble des imports actifs et des regles.

    L'identite (fingerprint) depend des CONTENUS (SHA-256 des fichiers + options de normalisation) et
    des regles (referentiel, mapping, version du moteur), jamais d'un horodatage. Deux etats identiques
    donnent la meme empreinte donc aucune nouvelle version.
    """

    __tablename__ = 'data_version'
    __table_args__ = (Index('uq_version_org_number', 'organization_id', 'number', unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey('organization.id'), index=True)
    number: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    rules_version: Mapped[str] = mapped_column(String(40))
    chart_of_accounts: Mapped[str | None] = mapped_column(String(50), nullable=True)
    parent_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(40))  # initial | import | replace | correct | delete | rules
    change: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    batches: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # instantane des imports actifs
    periods: Mapped[list[str]] = mapped_column(JSON, default=list)
    currencies: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AnalysisRun(Base):
    """Analyse enregistree avec sa provenance : version des donnees, parametres, resultat deterministe.
    Le resultat stocke n'est JAMAIS modifie : une nouvelle analyse = un nouvel enregistrement."""

    __tablename__ = 'analysis_run'
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey('organization.id'), index=True)
    data_version_id: Mapped[str] = mapped_column(ForeignKey('data_version.id'), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # investigation | ai_answer
    title: Mapped[str] = mapped_column(String(300))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    engine_version: Mapped[str] = mapped_column(String(40))
    previous_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class AuditEngagement(Base):
    """Mission d'audit : perimetre (periode, devise), seuil de signification SAISI par l'auditeur
    (jamais calcule ni suggere), statut. Une mission cloturee est immuable."""

    __tablename__ = "audit_engagement"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    materiality: Mapped[Decimal] = mapped_column(MoneyType)
    materiality_basis: Mapped[str] = mapped_column(Text)  # justification saisie par l'auditeur
    created_by: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | closed
    closed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Planification (0008) : plan de signification, repere chiffre et provenance, cycles, periodes de balance.
    planning: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    performance_materiality: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    trivial_threshold: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)  # saisie par l'auditeur a la cloture
    # Prise de connaissance (0010) : sections redigees par l'auditeur {cle: {text, by, at}}.
    knowledge: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class AuditWorkpaper(Base):
    """Feuille de travail : resultat fige d'un test ou d'un echantillon, avec sa version de donnees.
    Jamais modifiee ; les conclusions sont des AuditReview ajoutees."""

    __tablename__ = "audit_workpaper"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    data_version_id: Mapped[str] = mapped_column(ForeignKey("data_version.id"))
    kind: Mapped[str] = mapped_column(String(20))  # test | sample
    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    engine_version: Mapped[str] = mapped_column(String(40))
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditReview(Base):
    """Conclusion humaine nominative sur une feuille de travail ou l'un de ses elements. Ajout seul."""

    __tablename__ = "audit_review"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workpaper_id: Mapped[str] = mapped_column(ForeignKey("audit_workpaper.id"), index=True)
    item_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)  # ligne source examinee
    status: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    reviewer: Mapped[str] = mapped_column(String(100))
    data_version_id: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditProcedure(Base):
    """Procedure du programme de travail : cycle, assertions, statut, visas preparateur / reviseur."""

    __tablename__ = "audit_procedure"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    assertions: Mapped[str] = mapped_column(String(40), default="")
    test_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="custom")  # library | custom
    status: Mapped[str] = mapped_column(String(20), default="not_started")
    workpaper_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    na_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    prepared_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prepared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditSampleItem(Base):
    """Valeur auditee d'un element d'echantillon (ajout seul ; la derniere saisie fait foi)."""

    __tablename__ = "audit_sample_item"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    workpaper_id: Mapped[str] = mapped_column(ForeignKey("audit_workpaper.id"), index=True)
    item_ref: Mapped[str] = mapped_column(String(40))
    audited_value: Mapped[Decimal] = mapped_column(MoneyType)
    note: Mapped[str] = mapped_column(Text, default="")
    auditor: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditMisstatement(Base):
    """Anomalie relevee : ecriture de correction proposee, effets calcules, decision de l'entite."""

    __tablename__ = "audit_misstatement"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    description: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20))
    cycle: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    amount: Mapped[Decimal] = mapped_column(MoneyType)
    effect_result: Mapped[Decimal] = mapped_column(MoneyType)
    effect_equity: Mapped[Decimal] = mapped_column(MoneyType)
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    workpaper_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditFinding(Base):
    """Point d'audit (lettre de recommandations) : constat, risque, recommandation, reponse direction."""

    __tablename__ = "audit_finding"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    observation: Mapped[str] = mapped_column(Text)
    risk: Mapped[str] = mapped_column(String(10))  # high | medium | low
    recommendation: Mapped[str] = mapped_column(Text)
    management_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | communicated | closed
    procedure_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class Document(Base):
    """Piece justificative conservee telle quelle (empreinte SHA-256), jamais supprimee physiquement
    (archivage logique). Les metadonnees ne font foi qu'une fois confirmees (extraction = propositions)."""

    __tablename__ = "document"
    __table_args__ = (Index("ix_document_org_sha", "organization_id", "sha256"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))  # genere par l'application
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    mime: Mapped[str] = mapped_column(String(60))
    doc_type: Mapped[str] = mapped_column(String(30), default="other")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | archived
    uploaded_by: Mapped[str] = mapped_column(String(100))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    extraction: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)  # texte extrait (recherche)
    doc_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount_ttc: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    amount_ht: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    amount_vat: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    third_party: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DocumentLink(Base):
    """Rattachement d'une piece a une ecriture (numero de piece) ou a un objet d'audit. Le detachement est
    logique (removed_*) : l'historique des rattachements est conserve."""

    __tablename__ = "document_link"
    __table_args__ = (Index("ix_document_link_target", "organization_id", "target_kind", "target_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organization.id"))
    document_id: Mapped[str] = mapped_column(ForeignKey("document.id"), index=True)
    target_kind: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[str] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    removed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditControl(Base):
    """Evaluation du controle interne : un risque, le controle qui y repond, l'appreciation de sa
    conception et de son fonctionnement. Tout est saisi par l'auditeur ; l'outil ne conclut pas."""

    __tablename__ = "audit_control"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    cycle: Mapped[str] = mapped_column(String(40))
    risk: Mapped[str] = mapped_column(Text)
    # high | medium | low | not_assessed
    risk_level: Mapped[str] = mapped_column(String(15), default="not_assessed")
    control: Mapped[str] = mapped_column(Text)
    # effective | deficient | not_assessed
    design: Mapped[str] = mapped_column(String(15), default="not_assessed")
    operating: Mapped[str] = mapped_column(String(15), default="not_tested")  # effective|deficient|not_tested
    procedure_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class AuditFollowup(Base):
    """Suivi d'une recommandation : journal en ajout seul (jamais modifie), autorise apres la cloture
    de la mission puisque le suivi a lieu apres le rapport."""

    __tablename__ = "audit_followup"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("audit_finding.id"), index=True)
    # planned | in_progress | implemented | partly | not_implemented | abandoned
    status: Mapped[str] = mapped_column(String(20))
    owner: Mapped[str | None] = mapped_column(String(100), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditBankStatement(Base):
    """Releve bancaire importe pour le rapprochement d'un compte de banque. Immuable une fois importe ;
    les soldes d'ouverture et de cloture sont SAISIS d'apres le releve (jamais deduits)."""

    __tablename__ = "audit_bank_statement"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    account: Mapped[str] = mapped_column(String(20))  # compte de banque du journal (ex. 521000)
    bank_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    period_from: Mapped[date] = mapped_column(Date)
    period_to: Mapped[date] = mapped_column(Date)
    opening_balance: Mapped[Decimal] = mapped_column(MoneyType)
    closing_balance: Mapped[Decimal] = mapped_column(MoneyType)
    source_name: Mapped[str] = mapped_column(String(300))
    source_sha256: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditBankLine(Base):
    """Ligne du releve : montant signe, point de vue banque (+ = encaissement = debit du compte 52x)."""

    __tablename__ = "audit_bank_line"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    statement_id: Mapped[str] = mapped_column(ForeignKey("audit_bank_statement.id"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    op_date: Mapped[date] = mapped_column(Date)
    label: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[Decimal] = mapped_column(MoneyType)


class AuditBankMatch(Base):
    """Decision de l'auditeur : pointage releve <-> ecriture (kind=match) ou explication d'un element isole
    (kind=explain, d'un cote ou de l'autre). Ajout seul : une decision est revoquee, jamais effacee."""

    __tablename__ = "audit_bank_match"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    statement_id: Mapped[str] = mapped_column(ForeignKey("audit_bank_statement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # match | explain
    bank_line_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entry_source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str | None] = mapped_column(String(30), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoked_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditBankGroupItem(Base):
    """Element d'un pointage en lot (kind=group de AuditBankMatch) : une ligne de releve OU une ecriture.
    Un lot relie 1 ligne de releve a n ecritures, ou n lignes a 1 ecriture, de sommes exactement egales."""

    __tablename__ = "audit_bank_group_item"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    match_id: Mapped[str] = mapped_column(ForeignKey("audit_bank_match.id"), index=True)
    bank_line_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entry_source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AuditRequest(Base):
    """Demande de l'auditeur : piece au client (PBC) ou confirmation directe d'un tiers (circularisation).
    Definition immuable ; l'avancement est un journal d'evenements en ajout seul (AuditRequestEvent)."""

    __tablename__ = "audit_request"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # pbc | confirmation
    cycle: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    counterparty: Mapped[str | None] = mapped_column(String(200), nullable=True)
    account: Mapped[str | None] = mapped_column(String(20), nullable=True)
    book_balance: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)  # solde comptable SAISI
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditRequestEvent(Base):
    __tablename__ = "audit_request_event"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(ForeignKey("audit_request.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    declared_balance: Mapped[Decimal | None] = mapped_column(MoneyType, nullable=True)  # par le tiers
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


from app.persistence import control_models as _control_models  # noqa: E402,F401  (etape III, LOT A)
from app.persistence import knowledge_models as _knowledge_models  # noqa: E402,F401  (etape II)
from app.persistence import lotc_models as _lotc_models  # noqa: E402,F401  (etape III, LOT C)
from app.persistence import lotd_models as _lotd_models  # noqa: E402,F401  (etape III, LOT D)
from app.persistence import lote_models as _lote_models  # noqa: E402,F401  (etape III, LOT E)
from app.persistence import lotf_models as _lotf_models  # noqa: E402,F401  (etape III, LOT F)
from app.persistence import lotg_models as _lotg_models  # noqa: E402,F401  (etape III, LOT G)
from app.persistence import planning_models as _planning_models  # noqa: E402,F401  (enregistre les tables)
