"""Enquete financiere : verifie les donnees, decompose la variation, retrouve les ecritures sources.

100 % deterministe. Une enquete impossible est un resultat explicite (statut `impossible` + motif),
jamais une valeur inventee ou un zero.
"""

import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.chart import matches
from app.analytics.engine import Dataset
from app.analytics.service import build_dataset, resolve_mapping
from app.core.money import ZERO
from app.imports.service import get_org
from app.investigation import engine
from app.investigation.models import (
    SIGN_CONVENTION,
    DataBasis,
    Evidence,
    EvidenceLine,
    Finding,
    InvestigationResult,
    InvestigationScope,
    PeriodDiagnostic,
    PeriodState,
    RelatedAnomaly,
    ResultComponent,
)
from app.persistence.models import (
    AccountingAnomaly,
    AccountingEntry,
    AnalysisRun,
    SourceFile,
    TrialBalance,
)
from app.versioning import service as versions

MAX_CONTRIBUTIONS = 20
MAX_EVIDENCE_LINES = 10
EVIDENCE_ACCOUNTS = 3
_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


def _impossible(scope: InvestigationScope, reason: str, *, currency: str | None = None,
                name: str | None = None, disclaimer: str | None = None) -> InvestigationResult:
    return InvestigationResult(
        scope=scope, status="impossible", impossible_reason=reason, currency=currency, mapping_name=name,
        mapping_disclaimer=disclaimer, sign_convention=SIGN_CONVENTION[scope.aggregate],
        generated_at=datetime.now(UTC))


def _month_range(period: str) -> tuple[date, date] | None:
    m = _MONTH.match(period)
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    return date(y, mo, 1), (date(y + 1, 1, 1) if mo == 12 else date(y, mo + 1, 1))


class _Lines:
    """Lignes sources d'un compte pour une periode, dans la convention de signe de l'agregat."""

    def __init__(self, session: Session, org_id: str, currency: str, source: str, sign: int,
                 ids: set[str]) -> None:
        self.s, self.org, self.ccy, self.source, self.sign = session, org_id, currency, source, sign
        self.ids = ids  # imports de la version analysee (jamais un import remplace ou supprime)

    def fetch(self, code: str, period: str) -> list[EvidenceLine]:
        out: list[EvidenceLine] = []
        if self.source == "journal":
            rng = _month_range(period)
            if rng is None:
                return out
            q = select(AccountingEntry).where(
                AccountingEntry.organization_id == self.org, AccountingEntry.currency == self.ccy,
                AccountingEntry.batch_id.in_(self.ids), AccountingEntry.account_code == code,
                AccountingEntry.entry_date >= rng[0],
                AccountingEntry.entry_date < rng[1]).order_by(AccountingEntry.source_row)
            for e in self.s.scalars(q):
                out.append(EvidenceLine(
                    batch_id=e.batch_id, source_row=e.source_row, entry_id=e.entry_id,
                    entry_date=e.entry_date.isoformat(), account_code=e.account_code,
                    account_label=e.account_label, description=e.description, debit=e.debit, credit=e.credit,
                    effect=self.sign * (e.debit - e.credit)))
            return out
        tq = select(TrialBalance).where(
            TrialBalance.organization_id == self.org, TrialBalance.currency == self.ccy,
            TrialBalance.batch_id.in_(self.ids), TrialBalance.account_code == code,
            TrialBalance.period == period
        ).order_by(TrialBalance.source_row)
        for t in self.s.scalars(tq):
            if t.movement_debit is not None and t.movement_credit is not None:
                d, c = t.movement_debit, t.movement_credit
            elif t.closing_debit is not None and t.closing_credit is not None:
                d, c = t.closing_debit, t.closing_credit
            else:
                continue
            out.append(EvidenceLine(
                batch_id=t.batch_id, source_row=t.source_row, entry_id=None, entry_date=None,
                account_code=t.account_code, account_label=t.account_label, description=None,
                debit=d, credit=c, effect=self.sign * (d - c)))
        return out


def _incomplete_notes(session: Session, org_id: str, ds: Dataset, period: str) -> list[str]:
    notes: list[str] = []
    if ds.source == "journal":
        rng = _month_range(period)
        if rng is None:
            return notes
        bal: dict[tuple[str, str], Decimal] = {}
        q = select(AccountingEntry.batch_id, AccountingEntry.entry_id, AccountingEntry.debit,
                   AccountingEntry.credit).where(
            AccountingEntry.organization_id == org_id, AccountingEntry.currency == ds.currency,
            AccountingEntry.batch_id.in_(ds.batches),
            AccountingEntry.entry_date >= rng[0], AccountingEntry.entry_date < rng[1])
        for batch, eid, d, c in session.execute(q):
            bal[(batch, eid)] = bal.get((batch, eid), ZERO) + d - c
        bad = sum(1 for v in bal.values() if v != 0)
        if bad:
            notes.append(f"{bad} écriture(s) déséquilibrée(s) dans la période "
                         "(pièces possiblement partielles)")
        return notes
    rows = session.scalars(select(TrialBalance).where(
        TrialBalance.organization_id == org_id, TrialBalance.currency == ds.currency,
        TrialBalance.batch_id.in_(ds.batches), TrialBalance.period == period))
    missing = sum(1 for t in rows if not (
        (t.movement_debit is not None and t.movement_credit is not None)
        or (t.closing_debit is not None and t.closing_credit is not None)))
    if missing:
        notes.append(f"{missing} ligne(s) de balance sans mouvement ni solde exploitable")
    return notes


def investigate(session: Session, org_id: str, scope: InvestigationScope) -> InvestigationResult:
    """Enquete + provenance (version des donnees, version des regles). Ne persiste rien."""
    r = _investigate_core(session, org_id, scope)
    ver = (versions.get_version(session, org_id, scope.version_id) if scope.version_id
           else versions.current_version(session, org_id))
    r.data_version = versions.version_ref(ver) if ver else None
    r.rules_version = versions.ENGINE_RULES_VERSION
    return r


AGG_TITLE = {"expenses": "Charges", "revenue": "Produits", "result": "Résultat"}


def investigate_recorded(session: Session, org_id: str, scope: InvestigationScope,
                         previous_run_id: str | None = None) -> InvestigationResult:
    """Enquete enregistree comme analyse (AnalysisRun) rattachee a SA version de donnees. Le resultat
    stocke n'est jamais modifie ; seules les enquetes abouties sont enregistrees."""
    r = investigate(session, org_id, scope)
    if r.status == "completed" and r.data_version is not None:
        run_id = uuid.uuid4().hex
        r.run_id = run_id
        session.add(AnalysisRun(
            id=run_id, organization_id=org_id, data_version_id=str(r.data_version["id"]),
            kind="investigation", title=f"{AGG_TITLE[scope.aggregate]} {scope.period_a} → {scope.period_b}",
            params=scope.model_dump(mode="json"), result=r.model_dump(mode="json"),
            engine_version=versions.ENGINE_RULES_VERSION, previous_run_id=previous_run_id))
    session.commit()
    return r


def _investigate_core(session: Session, org_id: str, scope: InvestigationScope) -> InvestigationResult:
    org = get_org(session, org_id)
    mapping = resolve_mapping(org, None)
    ccy_arg = scope.currency.upper() if scope.currency else None
    ids = versions.batch_ids_for(session, org_id, scope.version_id)
    ds, _, currency = build_dataset(session, org_id, scope.source, ccy_arg, None, None, None, ids)
    base = {"currency": currency, "name": mapping.name, "disclaimer": mapping.disclaimer}
    if ds is None:
        return _impossible(scope, "Aucune donnée importée : enquête impossible.", **base)
    if scope.period_a == scope.period_b:
        return _impossible(scope, "Les deux périodes sont identiques : aucune variation à analyser.", **base)
    if len(scope.period_a) != len(scope.period_b):
        return _impossible(
            scope, "Périodes de granularité différente (ex. année et mois) : comparaison non fiable.", **base)
    absent = [p for p in (scope.period_a, scope.period_b) if p not in ds.flows]
    if absent:
        return _impossible(
            scope, f"Période(s) absente(s) des données importées : {', '.join(absent)}. "
                   "Une période absente n'est pas une période à zéro.", **base)

    prefixes, sign = engine.aggregate_spec(scope.aggregate, mapping)
    all_codes = {c for f in ds.flows.values() for c in f}
    if not any(matches(c, prefixes) for c in all_codes):
        return _impossible(scope, "Aucun compte correspondant à cet agrégat dans les données importées.",
                           **base)

    amounts = {p: engine.account_amounts(ds.flows[p], prefixes, sign)
               for p in (scope.period_a, scope.period_b)}
    diag: list[PeriodDiagnostic] = []
    for p in (scope.period_a, scope.period_b):
        notes = _incomplete_notes(session, org_id, ds, p)
        total = sum(amounts[p].values(), ZERO)
        state: PeriodState = ("no_movement" if not amounts[p] else "incomplete" if notes
                              else "confirmed_zero" if total == 0 else "ok")
        diag.append(PeriodDiagnostic(period=p, state=state, total=total if amounts[p] else None,
                                     line_count=ds.row_counts.get(p, 0), notes=notes))
    if all(d.state == "no_movement" for d in diag):
        return _impossible(scope, "Aucun mouvement sur ces comptes pour les deux périodes : "
                                  "comparaison impossible.", **base)

    total_a, total_b, contribs, rec = engine.decompose(
        amounts[scope.period_a], amounts[scope.period_b], ds.labels)
    status, pct = engine.variation(total_a, total_b, diag)
    ccy = currency or ""
    findings = engine.build_findings(scope.aggregate, scope.period_a, scope.period_b, ccy, total_a, total_b,
                                     status, pct, diag, contribs, rec)

    rubs = engine.rubriques(contribs, mapping, total_b - total_a)
    components: list[ResultComponent] = []
    comp_ok: bool | None = None
    if scope.aggregate == "result":
        rev_a, rev_b, exp_a, exp_b = (
            sum(engine.account_amounts(ds.flows[p], pre, sg).values(), ZERO)
            for pre, sg in ((mapping.revenue_prefixes, -1), (mapping.expense_prefixes, 1)) for p in (
                scope.period_a, scope.period_b))
        components, eff = engine.result_components(rev_a, rev_b, exp_a, exp_b)
        comp_ok = eff == total_b - total_a
        extra = engine.component_findings(components, ccy, scope.period_a, scope.period_b, total_b - total_a)
        if not comp_ok:
            extra.append("Les composantes produits et charges ne se réconcilient pas avec la variation du "
                         "résultat : résultats à ne pas utiliser.")
        for t in extra:
            findings.insert(len(findings) - 1, Finding(id="", kind="total", severity="info", text=t))
        for i, f in enumerate(findings, start=1):
            f.id = f"C{i}"

    # Preuves : ecritures des principaux comptes contributeurs
    movers = [c for c in contribs if c.delta != 0][:EVIDENCE_ACCOUNTS]
    lines = _Lines(session, org_id, ccy, ds.source, sign, set(ds.batches))
    evidence: list[Evidence] = []
    evidence_rows: set[tuple[str, int]] = set()
    for c in movers:
        for p in (scope.period_a, scope.period_b):
            ls = lines.fetch(c.account_code, p)
            if not ls:
                continue
            expected = c.amount_a if p == scope.period_a else c.amount_b
            total_effect = sum((x.effect for x in ls), ZERO)
            evidence_rows.update((x.batch_id, x.source_row) for x in ls)
            shown = sorted(ls, key=lambda x: (-abs(x.effect), x.source_row))[:MAX_EVIDENCE_LINES]
            evidence.append(Evidence(
                account_code=c.account_code, period=p, line_count=len(ls), lines=shown,
                truncated=len(ls) > len(shown), total_effect=total_effect,
                matches_contribution=total_effect == expected))

    related = _related_anomalies(session, org_id, evidence_rows, {c.account_code for c in movers},
                                 set(ds.batches))
    if related:
        sev = "attention" if any(r.severity in ("high", "medium") for r in related) else "info"
        findings.insert(len(findings) - 1, Finding(
            id=f"C{len(findings)}", kind="anomaly", severity=sev,
            text=f"{len(related)} anomalie(s) ouverte(s) portent sur les écritures de ces comptes : "
                 "à examiner avant de conclure (ce sont des signaux de contrôle, pas des preuves).",
            accounts=sorted({c.account_code for c in movers})))
        for i, f in enumerate(findings, start=1):  # ids contigus et stables
            f.id = f"C{i}"

    batches = [
        DataBasis(batch_id=sf.batch_id, original_name=sf.original_name, sha256=sf.sha256, kind=ds.source)
        for sf in session.scalars(select(SourceFile).where(SourceFile.batch_id.in_(ds.batches)))]
    shown_contribs = contribs[:MAX_CONTRIBUTIONS]
    other = sum((c.delta for c in contribs[MAX_CONTRIBUTIONS:]), ZERO)
    return InvestigationResult(
        scope=scope, status="completed", currency=currency, mapping_name=mapping.name,
        mapping_disclaimer=mapping.disclaimer, sign_convention=SIGN_CONVENTION[scope.aggregate],
        variation_status=status, total_a=total_a, total_b=total_b, total_change=total_b - total_a,
        total_change_pct=pct, diagnostics=diag, contributions=shown_contribs, other_accounts_change=other,
        reconciliation=rec, rubriques=rubs, components=components, components_reconciled=comp_ok,
        evidence=evidence, findings=findings,
        hypotheses=engine.build_hypotheses(contribs, scope.aggregate),
        missing_information=engine.build_missing(diag, mapping.disclaimer),
        suggested_checks=engine.build_checks(contribs), related_anomalies=related,
        assumptions=list(ds.flow_assumptions) + [
            "Variation calculée sur les flux de la période (débit − crédit) des comptes retenus."],
        data_basis=batches,
        generated_at=datetime.now(UTC))


def _related_anomalies(session: Session, org_id: str, rows: set[tuple[str, int]],
                       accounts: set[str], ids: set[str]) -> list[RelatedAnomaly]:
    out: list[RelatedAnomaly] = []
    for a in session.scalars(select(AccountingAnomaly).where(
            AccountingAnomaly.organization_id == org_id, AccountingAnomaly.status == "open",
            AccountingAnomaly.batch_id.in_(ids))):
        shared = sorted(r for r in a.source_rows if (a.batch_id, r) in rows)
        obs = a.observed.get("account")
        if shared:
            reason = "Une de ses lignes sources fait partie des écritures de ces comptes."
        elif isinstance(obs, str) and obs in accounts:
            reason = f"Elle porte sur le compte {obs}."
        else:
            continue
        out.append(RelatedAnomaly(
            id=a.id, kind=a.kind, severity=a.severity, description=a.description, rule=a.rule,
            source_rows=list(a.source_rows)[:20], reason=reason))
    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda r: (order.get(r.severity, 3), r.id))
    return out[:10]
