"""Chargement des donnees importees (committed uniquement) et orchestration du moteur."""

from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.chart import AccountMapping, get_mapping, matches
from app.analytics.engine import Dataset, compute
from app.analytics.models import (
    AccountImpact,
    AnalysisResult,
    BatchRef,
    Comparison,
    DataQuality,
    DeltaValue,
)
from app.core.errors import NotFoundError, ValidationFailure
from app.core.money import ZERO, to_money
from app.imports.service import get_org
from app.persistence.models import (
    AccountingAnomaly,
    AccountingEntry,
    ImportBatch,
    Organization,
    SourceFile,
    TrialBalance,
)
from app.versioning import service as versions

Source = Literal["journal", "trial_balance"]


def resolve_mapping(org: Organization, override: AccountMapping | None) -> AccountMapping:
    mapping = override or get_mapping(org.chart_of_accounts)
    if mapping is None:
        raise ValidationFailure(
            "Référentiel comptable non configuré pour cette organisation : choisissez-le "
            "explicitement (ex. SYSCOHADA) ; il n'est jamais déduit du pays.")
    return mapping


def _in_range(p: str, year: int | None, lo: str | None, hi: str | None) -> bool:
    return (year is None or p.startswith(f"{year}")) and (lo is None or p >= lo) and (hi is None or p <= hi)


def _currencies(session: Session, org_id: str, ids: set[str]) -> list[str]:
    a = set(session.scalars(select(AccountingEntry.currency).where(
        AccountingEntry.organization_id == org_id, AccountingEntry.batch_id.in_(ids)).distinct()))
    b = set(session.scalars(select(TrialBalance.currency).where(
        TrialBalance.organization_id == org_id, TrialBalance.batch_id.in_(ids)).distinct()))
    return sorted(a | b)


def build_dataset(
    session: Session, org_id: str, source: Source | None, currency: str | None,
    year: int | None, period_from: str | None, period_to: str | None,
    batch_ids: set[str] | None = None,
) -> tuple[Dataset | None, list[str], str | None]:
    """Retourne (dataset, sources disponibles, devise retenue). Ne melange jamais les devises.
    Seuls les imports de `batch_ids` (par defaut : les imports ACTIFS) sont utilises : un import remplace
    ou supprime logiquement n'entre jamais dans le calcul courant."""
    ids = batch_ids if batch_ids is not None else versions.active_batch_ids(session, org_id)
    currencies = _currencies(session, org_id, ids)
    if currency:
        currency = currency.upper()
        if currency not in currencies:
            raise NotFoundError(f"Aucune donnée dans la devise {currency}.")
    elif len(currencies) > 1:
        raise ValidationFailure(
            "Plusieurs devises présentes : précisez le paramètre 'currency' (aucune conversion "
            "automatique).", details={"currencies": currencies})
    elif currencies:
        currency = currencies[0]
    has_j = session.scalar(select(func.count()).select_from(AccountingEntry).where(
        AccountingEntry.organization_id == org_id, AccountingEntry.batch_id.in_(ids))) or 0
    has_b = session.scalar(select(func.count()).select_from(TrialBalance).where(
        TrialBalance.organization_id == org_id, TrialBalance.batch_id.in_(ids))) or 0
    available = [k for k, n in (("journal", has_j), ("trial_balance", has_b)) if n]
    if not available or currency is None:
        return None, available, currency
    chosen: str = source or available[0]
    if chosen not in available:
        raise NotFoundError(f"Aucune donnée de type {chosen}.")

    if chosen == "journal":
        flows: dict[str, dict[str, Decimal]] = {}
        labels: dict[str, str | None] = {}
        counts: dict[str, int] = {}
        batches: set[str] = set()
        q = select(AccountingEntry.batch_id, AccountingEntry.entry_date, AccountingEntry.account_code,
                   AccountingEntry.account_label, AccountingEntry.debit, AccountingEntry.credit
                   ).where(AccountingEntry.organization_id == org_id, AccountingEntry.currency == currency,
                           AccountingEntry.batch_id.in_(ids))
        for batch_id, d, code, label, deb, cre in session.execute(q):
            p = f"{d:%Y-%m}"
            if not _in_range(p, year, period_from, period_to):
                continue
            acc = flows.setdefault(p, {})
            acc[code] = acc.get(code, ZERO) + deb - cre
            labels.setdefault(code, label)
            counts[p] = counts.get(p, 0) + 1
            batches.add(batch_id)
        ds = Dataset("journal", currency, flows, labels, batches, counts)
        return (ds if flows else None), available, currency

    flows = {}
    labels = {}
    counts = {}
    batches = set()
    closing: dict[str, dict[str, Decimal]] = {}
    complete: dict[str, bool] = {}
    assumptions: list[str] = []
    used_closing_as_flow = False
    tq = select(TrialBalance).where(TrialBalance.organization_id == org_id,
                                    TrialBalance.currency == currency, TrialBalance.batch_id.in_(ids))
    for r in session.scalars(tq):
        if not _in_range(r.period, year, period_from, period_to):
            continue
        p = r.period
        flows.setdefault(p, {})
        closing.setdefault(p, {})
        complete.setdefault(p, True)
        labels.setdefault(r.account_code, r.account_label)
        counts[p] = counts.get(p, 0) + 1
        batches.add(r.batch_id)
        if r.movement_debit is not None and r.movement_credit is not None:
            flow: Decimal | None = r.movement_debit - r.movement_credit
        elif r.closing_debit is not None and r.closing_credit is not None:
            flow, used_closing_as_flow = r.closing_debit - r.closing_credit, True
        else:
            flow = None
        if flow is not None:
            flows[p][r.account_code] = flows[p].get(r.account_code, ZERO) + flow
        if r.closing_debit is not None and r.closing_credit is not None:
            closing[p][r.account_code] = (closing[p].get(r.account_code, ZERO)
                                          + r.closing_debit - r.closing_credit)
        else:
            complete[p] = False
    if used_closing_as_flow:
        assumptions.append("Flux de période : mouvements si fournis, sinon soldes de clôture "
                           "(valable si les soldes d'ouverture des comptes 6/7 sont nuls).")
    ds = Dataset("trial_balance", currency, flows, labels, batches, counts, assumptions,
                 closing, complete)
    return (ds if flows else None), available, currency


def _quality(session: Session, org_id: str, ds: Dataset | None,
             batch_ids: set[str] | None = None) -> DataQuality:
    refs: list[BatchRef] = []
    if ds is not None:
        for b, name in session.execute(
            select(ImportBatch, SourceFile.original_name).join(
                SourceFile, SourceFile.batch_id == ImportBatch.id
            ).where(ImportBatch.id.in_(ds.batches))
        ):
            model = AccountingEntry if b.kind == "journal" else TrialBalance
            n = session.scalar(select(func.count()).select_from(model).where(
                model.batch_id == b.id)) or 0
            refs.append(BatchRef(batch_id=b.id, original_name=name, kind=b.kind, row_count=n))
    sev = {s: n for s, n in session.execute(
        select(AccountingAnomaly.severity, func.count()).where(
            AccountingAnomaly.organization_id == org_id, AccountingAnomaly.status == "open",
            AccountingAnomaly.batch_id.in_(
                batch_ids if batch_ids is not None else versions.active_batch_ids(session, org_id))
        ).group_by(AccountingAnomaly.severity))}
    notes = ["Contrôle des comptes inconnus du référentiel non effectué (aucun plan de comptes chargé)."]
    return DataQuality(batches=refs, open_anomalies=sev, notes=notes)


def analyze_org(
    session: Session, org_id: str, *, source: Source | None = None, currency: str | None = None,
    year: int | None = None, period_from: str | None = None, period_to: str | None = None,
    mapping_override: AccountMapping | None = None, batch_ids: set[str] | None = None,
) -> AnalysisResult:
    org = get_org(session, org_id)
    mapping = resolve_mapping(org, mapping_override)
    ds, available, ccy = build_dataset(session, org_id, source, currency, year, period_from, period_to,
                                       batch_ids)
    if ds is None:
        return AnalysisResult(
            organization_id=org_id, source=None, available_sources=available, currency=ccy,
            mapping_name=mapping.name, mapping_disclaimer=mapping.disclaimer, periods=[], metrics=[],
            series=[], expense_breakdown=[],
            top_accounts=[], data_quality=_quality(session, org_id, None, batch_ids), no_data=True,
            message="Aucune donnée importée pour ces filtres.")
    out = compute(ds, mapping)
    return AnalysisResult(
        organization_id=org_id, source=ds.source, available_sources=available, currency=ds.currency,
        mapping_name=mapping.name, mapping_disclaimer=mapping.disclaimer, periods=out.periods,
        metrics=out.metrics, series=out.series,
        expense_breakdown=out.expense_breakdown, top_accounts=out.top_accounts,
        data_quality=_quality(session, org_id, ds, batch_ids))


def compare_periods(
    session: Session, org_id: str, period_a: str, period_b: str, *, source: Source | None = None,
    currency: str | None = None, mapping_override: AccountMapping | None = None,
    batch_ids: set[str] | None = None,
) -> Comparison:
    org = get_org(session, org_id)
    mapping = resolve_mapping(org, mapping_override)
    ds, _, ccy = build_dataset(session, org_id, source, currency, None, None, None, batch_ids)
    if ds is None or period_a not in ds.flows or period_b not in ds.flows:
        raise NotFoundError("Période(s) absente(s) des données importées.")
    out = compute(ds, mapping)
    pts = {p.period: p for p in out.series}

    def moved(period: str, prefixes: list[str]) -> bool:
        return any(matches(c, prefixes) for c in ds.flows[period])

    deltas: list[DeltaValue] = []
    for name in ("revenue", "expenses", "result"):
        a, b = getattr(pts[period_a], name), getattr(pts[period_b], name)
        if a is None or b is None:
            deltas.append(DeltaValue(name=name, value_a=a, value_b=b, delta=None, delta_pct=None,
                                     reason="Données insuffisantes", status="insufficient_data"))
            continue
        prefixes = (mapping.revenue_prefixes if name == "revenue" else
                    mapping.expense_prefixes if name == "expenses" else
                    mapping.revenue_prefixes + mapping.expense_prefixes)
        empty = [p for p in (period_a, period_b) if not moved(p, prefixes)]
        d = b - a
        if empty:
            deltas.append(DeltaValue(
                name=name, value_a=a, value_b=b, delta=d, delta_pct=None, status="period_without_movement",
                reason=f"Période {' et '.join(empty)} sans mouvement sur ces comptes (≠ zéro confirmé) : "
                       "écart non interprétable comme une variation réelle"))
        elif a == 0:
            deltas.append(DeltaValue(name=name, value_a=a, value_b=b, delta=d, delta_pct=None,
                                     status="reference_zero",
                                     reason="Valeur de référence nulle : variation relative non définie"))
        else:
            deltas.append(DeltaValue(name=name, value_a=a, value_b=b, delta=d,
                                     delta_pct=to_money(d / abs(a) * 100)))

    pl = mapping.revenue_prefixes + mapping.expense_prefixes
    fa, fb = ds.flows[period_a], ds.flows[period_b]
    impacts: list[AccountImpact] = []
    for code in sorted({c for c in (*fa, *fb) if matches(c, pl)}):
        a_amt, b_amt = -fa.get(code, ZERO), -fb.get(code, ZERO)  # contribution au resultat
        if a_amt != b_amt:
            impacts.append(AccountImpact(account_code=code, account_label=ds.labels.get(code),
                                         amount_a=a_amt, amount_b=b_amt, impact_on_result=b_amt - a_amt))
    impacts.sort(key=lambda i: abs(i.impact_on_result), reverse=True)
    return Comparison(
        period_a=period_a, period_b=period_b, currency=ccy, deltas=deltas, account_impacts=impacts[:15],
        formula="delta = valeur(B) − valeur(A) ; delta_pct = delta / |valeur(A)| × 100 ; "
                "impact d'un compte sur le résultat = contribution(B) − contribution(A)")
