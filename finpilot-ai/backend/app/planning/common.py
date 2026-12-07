"""Socle commun de la planification : dossier de planification, piste de modification, regles d'edition.

Auteurs : declaratifs (FinPilot est local et mono-utilisateur, sans authentification applicative) : les
validations enregistrees ne constituent PAS une signature authentifiee.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanEvent, PlanHeader
from app.planning import library as lib
from app.versioning import service as versions

DECLARATIVE_NOTE = (
    "Auteurs et validations déclaratifs : l'application locale n'authentifie pas les utilisateurs ; "
    "une validation enregistrée n'est pas une signature authentifiée."
)
DEFAULT_SETTINGS: dict[str, Any] = {
    "hours_per_day": "8",
    "working_days": [0, 1, 2, 3, 4],
    "holidays": [],
    "variation_threshold_pct": "20",  # réglage de travail, non normatif : à contextualiser (voir par cycle)
    "variation_threshold_by_cycle": {},
    "importance_weight_pct": "5",
    "review_hours_ratio": "0.15",
    # Règles d'affectation CONFIGURABLES (hypothèses de travail, soumises à validation professionnelle) :
    # « forbid » : jamais en dessous du niveau minimal ; « with_supervision » : autorisé si le travail est supervisé.
    "assignment_rules": {"below_min_experience": "forbid"},
    "min_experience_by_template": {},  # surcharge {clé de modèle: niveau}  # hypothèse de travail : part des heures d'une tâche consacrée à sa revue
}


def fmt_amount(v: Decimal | str | int) -> str:
    """Montant lisible (espaces, sans décimales) : 18900000.0000 → « 18 900 000 »."""
    return f"{Decimal(str(v)):,.0f}".replace(",", " ")


def fmt_pct(v: Decimal | str) -> str:
    return f"{Decimal(str(v)):.2f}".replace(".", ",")


def now() -> datetime:
    return datetime.now(UTC)


def fold(text: str | None) -> str:
    """Texte comparable : sans accent, sans casse, espaces normalisés (recherche par numéro ou libellé)."""
    import unicodedata

    t = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(ch for ch in t if not unicodedata.combining(ch)).casefold().split())


def clean(value: str | None, field: str = "Champ", min_len: int = 1) -> str:
    v = (value or "").strip()
    if len(v) < min_len:
        raise ValidationFailure(f"{field} obligatoire ({min_len} caractère(s) au moins).")
    return v


def jsonable(row: Any, fields: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for f in fields:
        v = getattr(row, f)
        out[f] = (
            v.isoformat() if isinstance(v, date | datetime) else (str(v) if isinstance(v, Decimal) else v)
        )
    return out


def header(session: Session, e: AuditEngagement) -> PlanHeader:
    """Dossier de planification de la mission ; cree a la premiere lecture (un seul par mission)."""
    h = session.get(PlanHeader, e.id)
    if h is None:
        h = PlanHeader(
            engagement_id=e.id,
            organization_id=e.organization_id,
            engagement_type="financial_audit",
            responsible=e.created_by,
            status="draft",
            entity={},
            settings=dict(DEFAULT_SETTINGS),
            general_objective=GENERAL_OBJECTIVE,
        )
        session.add(h)
        session.flush()
    return h


GENERAL_OBJECTIVE = (
    "Obtenir une assurance raisonnable que les états financiers, pris dans leur ensemble, ne comportent pas "
    "d'anomalies significatives, qu'elles résultent de fraudes ou d'erreurs (formulation de travail de "
    "FinPilot, à valider par le responsable de mission)."
)


def settings(h: PlanHeader) -> dict[str, Any]:
    return {**DEFAULT_SETTINGS, **(h.settings or {})}


def current_version_id(session: Session, e: AuditEngagement) -> str | None:
    ver = versions.current_version(session, e.organization_id)
    return ver.id if ver else None


def record(
    session: Session,
    e: AuditEngagement,
    entity: str,
    entity_id: str | None,
    action: str,
    old: dict[str, Any] | None,
    new: dict[str, Any] | None,
    author: str,
    *,
    origin: str = "user",
    justification: str | None = None,
    impacted: list[str] | None = None,
) -> PlanEvent:
    h = header(session, e)
    ev = PlanEvent(
        engagement_id=e.id,
        entity=entity,
        entity_id=entity_id,
        action=action,
        old=old,
        new=new,
        origin=origin,
        author=(author or "").strip() or "inconnu",
        justification=justification,
        plan_version=h.version_number,
        impacted=impacted or [],
    )
    session.add(ev)
    return ev


def ensure_editable(session: Session, e: AuditEngagement) -> PlanHeader:
    """Refuse toute modification d'une mission clôturée ou d'une planification validée (ouvrir une révision)."""
    svc.ensure_open(e)
    h = header(session, e)
    if h.status == "validated":
        raise ConflictError(
            "Planification validée : ouvrez une révision (avec justification) avant toute modification."
        )
    return h


def touch_status(h: PlanHeader) -> None:
    """Une modification apres 'En revue' ou 'A corriger' repasse en preparation ; jamais de validation implicite."""
    if h.status in {"draft", "to_complete"}:
        h.status = "in_preparation"


def own(rows: list[Any], e: AuditEngagement, what: str) -> list[Any]:
    """Garantit que toutes les lignes appartiennent a la mission (aucun lien inter-missions)."""
    for r in rows:
        if r.engagement_id != e.id:
            raise ValidationFailure(f"{what} : lien vers une autre mission refusé.")
    return rows


def get_row(session: Session, model: Any, rid: str, e: AuditEngagement, what: str) -> Any:
    row = session.get(model, rid)
    if row is None or row.engagement_id != e.id:
        raise NotFoundError(f"{what} introuvable dans cette mission.")
    return row


def ids_in_mission(session: Session, model: Any, ids: list[str], e: AuditEngagement, what: str) -> list[str]:
    """Verifie que chaque identifiant designe une ligne de LA mission ; retourne la liste dedoublonnee."""
    out: list[str] = []
    for i in ids:
        if i in out:
            continue
        r = session.get(model, i)
        if r is None or r.engagement_id != e.id:
            raise ValidationFailure(f"{what} : « {i} » n'appartient pas à cette mission.")
        out.append(i)
    if out and getattr(model, "__tablename__", "") == "kn_evidence":
        from app.control import (
            evid,  # import local : fixe la version de preuve citee au moment de la citation (LOT G)
        )

        evid.sync(session, e)
    return out


def events(session: Session, e: AuditEngagement, limit: int = 200) -> list[PlanEvent]:
    return list(
        session.scalars(
            select(PlanEvent)
            .where(PlanEvent.engagement_id == e.id)
            .order_by(PlanEvent.created_at.desc(), PlanEvent.id)
            .limit(limit)
        )
    )


def level_ok(level: str) -> str:
    if level not in lib.LEVELS:
        raise ValidationFailure(f"Niveau inconnu : {level}.")
    return level
