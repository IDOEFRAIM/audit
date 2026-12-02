"""Missions d'audit : lecture du journal de la version courante, exécution des tests, revues, clôture."""

import secrets
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import engine as eng
from app.core.errors import ConflictError, NotFoundError
from app.imports.service import get_org
from app.persistence.models import (
    AccountingEntry,
    AuditEngagement,
    AuditReview,
    AuditWorkpaper,
    DataVersion,
)
from app.versioning import service as versions

REVIEW_STATUSES = {
    "no_exception": "Aucune exception retenue",
    "explained": "Exceptions expliquées",
    "unresolved": "Exceptions non résolues",
    "not_concluded": "Non conclu",
}
CONCLUDING = {"no_exception", "explained", "unresolved"}


def get_engagement(session: Session, org_id: str, aid: str) -> AuditEngagement:
    get_org(session, org_id)
    e = session.get(AuditEngagement, aid)
    if e is None or e.organization_id != org_id:
        raise NotFoundError("Mission d'audit introuvable.")
    return e


def get_workpaper(session: Session, e: AuditEngagement, wid: str) -> AuditWorkpaper:
    w = session.get(AuditWorkpaper, wid)
    if w is None or w.engagement_id != e.id:
        raise NotFoundError("Feuille de travail introuvable.")
    return w


def ensure_open(e: AuditEngagement) -> None:
    if e.status != "open":
        raise ConflictError("Mission clôturée : elle n'accepte plus de modification.")


def load_lines(
    session: Session, org_id: str, e: AuditEngagement, extend_days: int = 0
) -> tuple[list[eng.AuditLine], DataVersion]:
    """Lignes du journal de la version COURANTE des données, dans la période et la devise de la mission
    (prolongée de `extend_days` jours après la clôture pour les tests qui en ont besoin)."""
    ver = versions.current_version(session, org_id)
    if ver is None:
        raise ConflictError("Aucune donnée importée.")
    ids = versions.batch_ids_for(session, org_id, ver.id)
    # Colonnes seules (pas d'entités ORM) : lecture plus rapide sur les gros journaux, même résultat.
    rows = session.execute(
        select(
            AccountingEntry.source_row,
            AccountingEntry.entry_id,
            AccountingEntry.entry_date,
            AccountingEntry.account_code,
            AccountingEntry.debit,
            AccountingEntry.credit,
            AccountingEntry.description,
            AccountingEntry.journal_code,
        )
        .where(
            AccountingEntry.organization_id == org_id,
            AccountingEntry.batch_id.in_(ids),
            AccountingEntry.entry_date >= e.date_from,
            AccountingEntry.entry_date <= e.date_to + timedelta(days=extend_days),
            AccountingEntry.currency == e.currency,
        )
        .order_by(AccountingEntry.source_row)
    )
    lines = [eng.AuditLine(*r) for r in rows]
    return lines, ver


def add_test(
    session: Session, org_id: str, e: AuditEngagement, code: str, params: eng.TestParams, author: str
) -> AuditWorkpaper:
    ensure_open(e)
    if code not in eng.META:
        raise NotFoundError(f"Test inconnu : {code}.")
    extend = params.reversal_days if code in eng.EXTENDED_WINDOW else 0
    lines, ver = load_lines(session, org_id, e, extend)
    params = params.model_copy(update={"period_end": params.period_end or e.date_to})
    supported = None
    if code == "unsupported_entries":
        from app.documents.service import linked_entry_ids

        supported = linked_entry_ids(session, org_id)
    res = eng.run_test(code, lines, working_threshold(e), params, supported)
    w = AuditWorkpaper(
        engagement_id=e.id,
        organization_id=org_id,
        data_version_id=ver.id,
        kind="test",
        code=code,
        title=res.label,
        result=res.model_dump(mode="json"),
        engine_version=versions.ENGINE_RULES_VERSION,
        created_by=author,
    )
    session.add(w)
    session.commit()
    return w


def working_threshold(e: AuditEngagement) -> Decimal:
    """Seuil de travail des tests : seuil de performance s'il est planifié, sinon seuil global."""
    return e.performance_materiality or e.materiality


def add_sample(
    session: Session, org_id: str, e: AuditEngagement, spec: eng.SampleSpec, author: str
) -> AuditWorkpaper:
    ensure_open(e)
    lines, ver = load_lines(session, org_id, e)
    seed = spec.seed if spec.seed is not None else secrets.randbelow(2**31)
    try:
        result = eng.draw_sample(lines, spec, seed)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    label = "Échantillon aléatoire" if spec.method == "random" else "Échantillon par unité monétaire"
    w = AuditWorkpaper(
        engagement_id=e.id,
        organization_id=org_id,
        data_version_id=ver.id,
        kind="sample",
        code=f"sample_{spec.method}",
        title=label,
        result=result,
        engine_version=versions.ENGINE_RULES_VERSION,
        created_by=author,
    )
    session.add(w)
    session.commit()
    return w


def add_review(
    session: Session,
    e: AuditEngagement,
    w: AuditWorkpaper,
    status: str,
    text: str,
    reviewer: str,
    item_ref: str | None,
) -> AuditReview:
    ensure_open(e)
    if status not in REVIEW_STATUSES:
        raise ConflictError("Statut de revue inconnu.")
    if not reviewer.strip() or not text.strip():
        raise ConflictError("Le relecteur et le commentaire sont obligatoires.")
    if item_ref is not None:
        refs = {str(i.get("source_row")) for i in w.result.get("items", w.result.get("exceptions", []))}
        if item_ref not in refs:
            raise ConflictError("Élément inconnu dans cette feuille de travail.")
    r = AuditReview(
        workpaper_id=w.id,
        item_ref=item_ref,
        status=status,
        text=text.strip(),
        reviewer=reviewer.strip(),
        data_version_id=w.data_version_id,
    )
    session.add(r)
    session.commit()
    return r


def reviews_of(session: Session, wid: str) -> list[AuditReview]:
    return list(
        session.scalars(
            select(AuditReview).where(AuditReview.workpaper_id == wid).order_by(AuditReview.created_at)
        )
    )


def workpaper_state(session: Session, w: AuditWorkpaper, current: DataVersion | None) -> dict[str, Any]:
    """Version des données (courante ou non) et dernière conclusion de niveau feuille."""
    revs = reviews_of(session, w.id)
    sheet = [r for r in revs if r.item_ref is None]
    last = sheet[-1] if sheet else None
    old = session.get(DataVersion, w.data_version_id)
    stale = bool(current and old and old.fingerprint != current.fingerprint)
    return {
        "stale": stale,
        "conclusion": last.status if last else None,
        "reviews": revs,
    }


def parse_period(d_from: date, d_to: date) -> None:
    if d_to < d_from:
        raise ConflictError("La date de fin précède la date de début.")


def positive(m: Decimal) -> None:
    if m <= 0:
        raise ConflictError("Le seuil de signification doit être strictement positif.")


LEDGER_MAX = 500


def account_ledger(session: Session, org_id: str, e: AuditEngagement, account: str) -> dict[str, Any]:
    """Grand livre d'un compte : écritures du journal de la version courante dans la période de la mission,
    avec solde cumulé (Decimal). Lecture seule ; sans journal importé, l'indisponibilité est explicite."""
    try:
        lines, ver = load_lines(session, org_id, e)
    except ConflictError as exc:
        return {"status": "unavailable", "reason": exc.message, "account": account, "lines": []}
    mine = sorted((x for x in lines if x.account_code == account), key=lambda x: (x.entry_date, x.source_row))
    out: list[dict[str, Any]] = []
    running = Decimal(0)
    total_d = total_c = Decimal(0)
    for x in mine:
        running += x.debit - x.credit
        total_d += x.debit
        total_c += x.credit
        if len(out) < LEDGER_MAX:
            out.append(
                {
                    "source_row": x.source_row,
                    "entry_id": x.entry_id,
                    "entry_date": x.entry_date.isoformat(),
                    "journal_code": x.journal_code,
                    "description": x.description,
                    "debit": str(x.debit),
                    "credit": str(x.credit),
                    "balance": str(running),
                }
            )
    return {
        "status": "completed",
        "account": account,
        "data_version_id": ver.id,
        "period": {"from": e.date_from.isoformat(), "to": e.date_to.isoformat()},
        "count": len(mine),
        "truncated": len(mine) > LEDGER_MAX,
        "total_debit": str(total_d),
        "total_credit": str(total_c),
        "balance": str(total_d - total_c),
        "lines": out,
        "limits": (
            "Mouvements du journal dans la période de la mission, hors solde d'ouverture : "
            "ce n'est pas le solde de la balance."
        ),
    }

