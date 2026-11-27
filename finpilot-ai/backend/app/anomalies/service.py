from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.anomalies.rules import AnomalyConfig, EntryLine, detect_statistical
from app.core.errors import NotFoundError
from app.imports.service import get_org
from app.persistence.models import AccountingAnomaly, AccountingEntry, ImportBatch, TrialBalance


class DetectionSummary(BaseModel):
    batches_analyzed: int
    new_anomalies: int
    total_detected: int
    config: AnomalyConfig


def run_detection(
    session: Session, org_id: str, cfg: AnomalyConfig | None = None, today: date | None = None
) -> DetectionSummary:
    """Lance les regles statistiques sur chaque lot de journal valide. Idempotent : un identifiant
    deja connu conserve son statut de traitement."""
    get_org(session, org_id)
    cfg = cfg or AnomalyConfig()
    today = today or date.today()  # noqa: DTZ011
    batches = list(session.scalars(select(ImportBatch).where(
        ImportBatch.organization_id == org_id, ImportBatch.kind == "journal",
        ImportBatch.status == "committed")))
    known = set(session.scalars(select(AccountingAnomaly.id).where(
        AccountingAnomaly.organization_id == org_id)))
    new = total = 0
    for batch in batches:
        lines = [
            EntryLine(r.source_row, r.entry_id, r.entry_date, r.account_code, r.debit, r.credit)
            for r in session.scalars(select(AccountingEntry).where(AccountingEntry.batch_id == batch.id))
        ]
        for a in detect_statistical(lines, cfg, batch.id, today):
            total += 1
            if a.id in known:
                continue
            known.add(a.id)
            new += 1
            session.add(AccountingAnomaly(
                id=a.id, organization_id=org_id, batch_id=batch.id, kind=a.kind, severity=a.severity,
                description=a.description, rule=a.rule, observed=a.observed,
                source_rows=a.source_rows, status="open"))
    session.commit()
    return DetectionSummary(batches_analyzed=len(batches), new_anomalies=new, total_detected=total,
                            config=cfg)


def get_anomaly(session: Session, org_id: str, anomaly_id: str) -> AccountingAnomaly:
    a = session.get(AccountingAnomaly, anomaly_id)
    if a is None or a.organization_id != org_id:
        raise NotFoundError("Anomalie introuvable.")
    return a


def source_lines(session: Session, org_id: str, anomaly_id: str) -> list[dict[str, Any]]:
    """Lignes sources (ecritures ou lignes de balance) referencees par une anomalie."""
    a = get_anomaly(session, org_id, anomaly_id)
    batch = session.get(ImportBatch, a.batch_id)
    if batch is None or not a.source_rows:
        return []
    rows = a.source_rows[:200]
    if batch.kind == "journal":
        return [
            {"source_row": e.source_row, "entry_id": e.entry_id, "entry_date": e.entry_date.isoformat(),
             "account_code": e.account_code, "account_label": e.account_label,
             "description": e.description, "debit": str(e.debit), "credit": str(e.credit),
             "currency": e.currency, "journal_code": e.journal_code}
            for e in session.scalars(select(AccountingEntry).where(
                AccountingEntry.batch_id == batch.id, AccountingEntry.source_row.in_(rows))
                .order_by(AccountingEntry.source_row))
        ]
    return [
        {"source_row": t.source_row, "account_code": t.account_code, "account_label": t.account_label,
         "period": t.period, "currency": t.currency,
         "closing_debit": None if t.closing_debit is None else str(t.closing_debit),
         "closing_credit": None if t.closing_credit is None else str(t.closing_credit)}
        for t in session.scalars(select(TrialBalance).where(
            TrialBalance.batch_id == batch.id, TrialBalance.source_row.in_(rows))
            .order_by(TrialBalance.source_row))
    ]
