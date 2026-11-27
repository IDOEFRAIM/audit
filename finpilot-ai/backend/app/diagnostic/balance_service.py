"""Dimensions de bilan : lecture de la balance de clôture, classification déclarée, statuts et constats.

S'appuie sur app.diagnostic.balance (fonctions pures). Aucune classification inférée : sans classification
suffisante la dimension est « Non évaluée » avec la liste exacte des catégories à renseigner.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.orm import Session

from app.accounting.chart import AccountMapping
from app.accounting.classification import CATEGORIES, BalanceClassification
from app.analytics.engine import Dataset
from app.analytics.service import build_dataset
from app.core.errors import NotFoundError
from app.core.format import fmt_amount, fmt_decimal
from app.diagnostic import balance as bal
from app.diagnostic import engine as eng
from app.diagnostic import funds as fnd
from app.diagnostic.models import (
    STATUS_LABEL,
    BalanceReading,
    BalanceSection,
    Certainty,
    DiagnosticScope,
    DimensionStatus,
    FinancialFact,
)
from app.persistence.models import Organization
from app.versioning import service as versions

BALANCE_DIMS = {
    "liquidity": "Liquidité",
    "structure": "Structure financière",
    "working_capital": "Besoin en fonds de roulement",
    "treasury": "Trésorerie",
}
Finding = tuple[str, str, str, list[str]]  # kind, severity, texte, faits


@dataclass
class DimOutcome:
    key: str
    label: str
    status: DimensionStatus
    basis: list[str]
    missing: list[str]
    certainty: Certainty
    findings: list[Finding] = field(default_factory=list)
    fact_ids: list[str] = field(default_factory=list)


@dataclass
class BalanceOutcome:
    section: BalanceSection
    facts: list[FinancialFact]
    dims: list[DimOutcome]


def _fmt(code: str, value: Decimal, unit: str) -> str:
    if unit == "%":
        return f"{fmt_decimal(value)} %"
    if unit == "ratio":
        return fmt_decimal(value)
    return fmt_amount(value, unit)


def _certainty(
    readings: list[BalanceReading], cls: BalanceClassification | None, selected: int
) -> Certainty:
    just = [
        "Classification du bilan déclarée par l'utilisateur, non validée par un professionnel (plafonne la "
        "certitude)."
    ]
    use = [r for r in readings if r.usable]
    if not use:
        return Certainty(level="insufficient", justification=["Aucune période de balance utilisable.", *just])
    issues: list[str] = []
    gaps = [r for r in use if r.identity_gap not in (None, 0)]
    if gaps:
        return Certainty(
            level="insufficient",
            justification=[
                "Rapprochement FRNG − BFR = trésorerie non réconcilié : classification incomplète ou balance "
                "incohérente.",
                *just,
            ],
        )
    if cls is None or cls.missing():
        issues.append("Rapprochement FRNG − BFR = trésorerie non vérifiable (catégories non renseignées).")
    if any(r.unclassified for r in use):
        issues.append("Comptes de bilan non classés présents dans la balance.")
    if any(r.sign_warnings for r in use):
        issues.append("Totaux de sens inhabituel signalés.")
    if len(use) < selected:
        issues.append("Une ou plusieurs périodes de balance inutilisables.")
    if len(use) < 2:
        issues.append("Une seule période de balance : pas d'évolution.")
    if issues:
        return Certainty(level="limited", justification=[*issues, *just])
    return Certainty(
        level="moderate",
        justification=[
            "Rapprochement FRNG − BFR = trésorerie nette vérifié (écart nul) sur les périodes utilisables.",
            "Aucun compte de bilan non classé.",
            *just,
        ],
    )


def balance_outcome(
    session: Session,
    org: Organization,
    ds: Dataset,
    scope: DiagnosticScope,
    mapping: AccountMapping,
    currency: str | None,
    ids: set[str],
) -> BalanceOutcome:
    # Reproduction historique : la classification est celle de la VERSION analysée (copiée dans ses règles),
    # jamais celle d'aujourd'hui.
    if scope.version_id:
        raw = (versions.get_version(session, org.id, scope.version_id).change.get("rules") or {}).get(
            "classification"
        )
    else:
        raw = org.balance_classification
    cls = BalanceClassification.model_validate(raw) if raw else None
    state, missing_cats = bal.classification_state(cls)
    section = BalanceSection(
        status=state,
        classification=cls.model_dump(mode="json") if cls else None,
        classification_fingerprint=cls.fingerprint() if cls else None,
        missing_categories=[CATEGORIES[k][0] for k in missing_cats],
    )
    dims: list[DimOutcome] = []

    ds_bal: Dataset | None = None
    if ds.source == "trial_balance":
        ds_bal = ds
    else:
        try:
            cand, _, _ = build_dataset(session, org.id, "trial_balance", currency, None, None, None, ids)
            ds_bal = cand
        except NotFoundError:
            ds_bal = None

    def not_evaluated(key: str, reason: list[str]) -> DimOutcome:
        return DimOutcome(
            key,
            BALANCE_DIMS[key],
            "not_evaluated",
            [reason[0]] if reason else [],
            reason,
            eng.certainty(reconciled=True, data_issues=[], periods=0),
        )

    if ds_bal is None or ds_bal.closing is None:
        why = ["Aucune balance importée : un journal seul ne fournit pas les soldes de clôture du bilan."]
        section.notes += why
        return BalanceOutcome(section, [], [not_evaluated(k, why) for k in BALANCE_DIMS])

    avail = sorted(ds_bal.flows, key=lambda p: (eng.period_index(p) or ("", 0))[1])
    chosen = [p for p in avail if p in set(scope.periods)] if scope.periods else avail
    if not chosen:
        why = [
            "Aucune période de balance dans la sélection (périodes de balance : " + ", ".join(avail) + ")."
        ]
        section.notes += why
        return BalanceOutcome(section, [], [not_evaluated(k, why) for k in BALANCE_DIMS])
    if cls is None:
        why = ["Classification du bilan non déclarée : renseignez-la pour ce dossier (jamais inférée)."]
        section.notes += why
        return BalanceOutcome(section, [], [not_evaluated(k, why) for k in BALANCE_DIMS])
    ranks = {p: (eng.period_index(p) or ("", i))[1] for i, p in enumerate(chosen)}
    readings = [
        bal.read_period(
            p,
            ds_bal.closing.get(p),
            ds_bal.closing_complete.get(p, False),
            ds_bal.labels,
            mapping,
            cls,
            ds_bal.currency,
        )
        for p in chosen
    ]
    section.periods = readings
    section.deltas = bal.deltas(readings, ranks)
    section.funds = fnd.build(readings, ranks)
    facts: list[FinancialFact] = []
    for r in readings:
        for i in r.indicators:
            facts.append(
                FinancialFact(
                    id=f"F:{i.code}:{r.period}",
                    kind="measure" if i.unit == ds_bal.currency else "ratio",
                    label=i.label,
                    period=r.period,
                    value=i.value,
                    unit=i.unit,
                    formula=i.formula,
                    status=i.status,
                    reason=i.reason,
                    warnings=r.sign_warnings,
                )
            )
    cert = _certainty(readings, cls, len(chosen))
    use = [r for r in readings if r.usable]
    last = use[-1] if use else None

    for key, label in BALANCE_DIMS.items():
        ok, need = bal.evaluable(key, cls)
        if not ok:
            dims.append(
                not_evaluated(key, ["Catégories de la classification non renseignées : " + ", ".join(need)])
            )
            continue
        status, basis, flags = bal.dimension_status(
            key, readings, section.deltas, scope.liquidity_reference_ratio, len(chosen)
        )
        out = DimOutcome(
            key,
            label,
            status,
            basis,
            [],
            cert,
            fact_ids=[f.id for f in facts if f.id.split(":")[1] in {c for c, d, *_ in bal.SPECS if d == key}],
        )
        findings = out.findings
        if last is not None:
            for code, d, lb, *_ in bal.SPECS:
                if d != key or code == "treasury_identity":
                    continue
                ind = bal.indicator(last, code)
                if ind is not None and ind.value is not None:
                    findings.append(
                        (
                            "observation",
                            "info",
                            f"{lb} ({last.period}) : {_fmt(code, ind.value, ind.unit)}.",
                            [f"F:{code}:{last.period}"],
                        )
                    )
                elif ind is not None and ind.reason:
                    findings.append(("data_state", "info", f"{lb} ({last.period}) : {ind.reason}", []))
            for dlt in [
                x
                for x in section.deltas
                if bal.LABEL.get(x.code)
                and x.adverse
                and any(s[1] == key and s[0] == x.code for s in bal.SPECS)
            ][-2:]:
                findings.append(
                    (
                        "vigilance",
                        "attention",
                        f"{dlt.label} : variation défavorable {dlt.period_a} → {dlt.period_b} "
                        f"({fmt_decimal(dlt.value_a or Decimal(0))} → "
                        f"{fmt_decimal(dlt.value_b or Decimal(0))}). "
                        "Constat comptable ; la cause n'est pas établie.",
                        [f"F:{dlt.code}:{dlt.period_a}", f"F:{dlt.code}:{dlt.period_b}"],
                    )
                )
        for fl in flags:
            findings.append(("vigilance", "attention", fl, []))
        for r in readings:
            if not r.usable:
                findings.append(
                    (
                        "data_state",
                        "attention",
                        f"Période de balance {r.period} inutilisable : " + " ".join(r.reasons),
                        [],
                    )
                )
        dims.append(out)

    # constats transversaux (classification, rapprochement, comptes non classés) attachés à la trésorerie ou à
    # la première dimension évaluée
    host = next(
        (d for d in dims if d.key == "treasury" and d.status != "not_evaluated"),
        next((d for d in dims if d.status != "not_evaluated"), None),
    )
    if host is not None:
        for r in use:
            if r.identity_gap not in (None, 0):
                host.findings.append(
                    (
                        "data_state",
                        "attention",
                        f"{r.period} : FRNG − BFR − trésorerie nette = "
                        f"{fmt_decimal(r.identity_gap or Decimal(0))} "
                        "(devrait valoir 0) : classification incomplète ou balance incohérente ; "
                        "conclusions de bilan non fiables.",
                        [],
                    )
                )
            elif r.identity_gap == 0:
                host.findings.append(
                    (
                        "observation",
                        "info",
                        f"{r.period} : rapprochement FRNG − BFR = trésorerie nette vérifié (écart nul).",
                        [],
                    )
                )
            if r.unclassified:
                tot = ", ".join(f"{u.account_code} ({fmt_decimal(u.balance)})" for u in r.unclassified[:5])
                host.findings.append(
                    (
                        "data_state",
                        "attention",
                        f"{r.period} : {len(r.unclassified)} compte(s) de bilan non classé(s) avec solde "
                        f"non nul : {tot}. Non interprétés par le moteur.",
                        [],
                    )
                )
            for w in r.sign_warnings:
                host.findings.append(("data_state", "attention", f"{r.period} : {w}", []))
        if cls.missing():
            host.findings.append(
                (
                    "data_state",
                    "info",
                    "Catégories non renseignées : "
                    + ", ".join(CATEGORIES[k][0] for k in cls.missing())
                    + " ; les indicateurs qui en dépendent restent « Données insuffisantes ».",
                    [],
                )
            )
    return BalanceOutcome(section, facts, dims)


def statement_part(dims: list[DimOutcome]) -> str:
    done = [d.label for d in dims if d.status != "not_evaluated"]
    return ", ".join(done) if done else ""


__all__ = ["BalanceOutcome", "DimOutcome", "balance_outcome", "STATUS_LABEL"]
