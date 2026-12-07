"""Modeles de l'etape III, LOT E : appreciation des controles informatiques (migration 0024, ADDITIVE).

Aucun second referentiel des systemes : `kn_system` (etape II) reste la source ; ce module ne porte que le PERIMETRE d'audit decide
par l'auditeur, les comptes et droits examines, les enregistrements d'examen (changements, sauvegardes, exploitation, rapports),
la configuration des interfaces / rapprochements et les dependances confirmees. Les tests, resultats, exceptions, populations,
echantillons et feuilles de travail restent ceux du LOT C ; les appreciations reutilisent `ic_assessment` (kind « it »)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.knowledge_models import _Row
from app.persistence.models import Base


class IcItScope(_Row, Base):
    """Perimetre d'audit informatique d'UN systeme (`kn_system`) : decision motivee de l'auditeur, jamais calculee."""

    __tablename__ = "ic_it_scope"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    system_id: Mapped[str] = mapped_column(String(32), index=True)
    significant: Mapped[bool | None] = mapped_column(nullable=True)  # None = non decide
    significance_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    modules: Mapped[list[str]] = mapped_column(JSON, default=list)
    environment: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sites: Mapped[list[str]] = mapped_column(JSON, default=list)
    process_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    data_examined: Mapped[list[str]] = mapped_column(JSON, default=list)
    domains_in: Mapped[list[str]] = mapped_column(JSON, default=list)
    domains_out: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # [{domain, justification}]
    access_limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # changements pendant l'exercice
    source_fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)  # etat de kn_system lors de la decision
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcItAccount(_Row, Base):
    """Compte utilisateur examine (referentiel des acces). Le type d'un compte n'en fait jamais, a lui seul, une irregularite."""

    __tablename__ = "ic_it_account"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    system_id: Mapped[str] = mapped_column(String(32), index=True)
    account_ref: Mapped[str] = mapped_column(String(120))
    person_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # kn_actor (personne)
    function_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    profile: Mapped[str | None] = mapped_column(String(200), nullable=True)
    rights_declared: Mapped[list[str]] = mapped_column(JSON, default=list)
    rights_observed: Mapped[list[str]] = mapped_column(JSON, default=list)
    account_kind: Mapped[str] = mapped_column(String(12), default="individual")  # individual|shared|technical|privileged
    status: Mapped[str] = mapped_column(String(10), default="unknown")  # active|disabled|unknown
    granted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    modified_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    disabled_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    granted_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_activity: Mapped[date | None] = mapped_column(Date, nullable=True)
    person_left_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # depart declare de la personne associee
    verification: Mapped[str] = mapped_column(String(10), default="declared")  # declared|documented|observed|verified
    # signification metier CONFIRMEE des droits : [{nature, process_id, note}] ; seule cette confirmation alimente le moteur LOT D
    business_meaning: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcItRecord(_Row, Base):
    """Enregistrement d'examen informatique (changement, sauvegarde, restauration, traitement, incident, rapport informatique, parametrage
    de controle applicatif). Pas de logiciel de tickets : simple registre d'elements EXAMINES, rattache a un systeme."""

    __tablename__ = "ic_it_record"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    system_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(14), index=True)  # change|backup|restore|job|incident|report|parameter
    ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    occurred_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="declared")  # declared|documented|observed|verified
    control_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # controles (ic_control) concernes
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # champs propres au type (valides par le service)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_fingerprint: Mapped[str | None] = mapped_column(String(40), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcItInterface(_Row, Base):
    """Interface entre deux systemes documentee + configuration de rapprochement (cles, champs, tolerances, exclusions)."""

    __tablename__ = "ic_it_interface"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    source_system_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dest_system_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    data_nature: Mapped[str | None] = mapped_column(String(300), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mode: Mapped[str | None] = mapped_column(String(80), nullable=True)
    trigger: Mapped[str | None] = mapped_column(String(200), nullable=True)
    owner: Mapped[str | None] = mapped_column(String(200), nullable=True)
    controls: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # completude, exactitude, doublons, rejets, erreurs, journalisation
    recon_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(default=1)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcItRecon(_Row, Base):
    """Execution d'un rapprochement entre deux jeux de donnees (populations du LOT C, versionnees). Parametres, versions et resultats
    BRUTS sont figes ; les decisions de l'auditeur sont ajoutees sans effacer le resultat brut."""

    __tablename__ = "ic_it_recon"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    interface_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_population_id: Mapped[str] = mapped_column(String(32))
    dest_population_id: Mapped[str] = mapped_column(String(32))
    source_fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dest_fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_version: Mapped[int] = mapped_column(default=1)
    dest_version: Mapped[int] = mapped_column(default=1)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # resultat BRUT
    decisions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    population_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # population d'ecarts alimentant le LOT C
    run_hash: Mapped[str | None] = mapped_column(String(40), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class IcItDependency(_Row, Base):
    """Dependance CONFIRMEE par l'auditeur : un controle (applicatif / manuel dependant d'un systeme) depend d'un domaine ITGC d'un
    systeme. Jamais supposee : « tous les controles ne dependent pas de tous les domaines »."""

    __tablename__ = "ic_it_dependency"
    engagement_id: Mapped[str] = mapped_column(ForeignKey("audit_engagement.id"), index=True)
    control_id: Mapped[str] = mapped_column(String(32), index=True)
    system_id: Mapped[str] = mapped_column(String(32), index=True)
    domain: Mapped[str] = mapped_column(String(14))  # access|change|operations|interfaces|data_reliability
    note: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(10), default="proposed")  # proposed|confirmed|rejected
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
