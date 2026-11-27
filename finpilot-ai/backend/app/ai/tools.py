"""Registre d'outils backend EXPLICITEMENT autorises. Le modele n'en choisit aucun : le plan est
deterministe (planner.py). Tout appel hors registre ou aux arguments invalides est refuse.
Aucun SQL ni code genere n'est jamais execute."""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ai.facts import FactBook
from app.analytics.models import AnalysisResult, Comparison
from app.core.format import fmt_pct
from app.investigation.models import InvestigationResult

KIND_FR = {
    "unbalanced_entry": "écriture déséquilibrée", "potential_duplicate": "doublon potentiel",
    "negative_amount": "montant négatif", "debit_and_credit": "débit et crédit simultanés",
    "inconsistent_period": "période incohérente", "mixed_currency": "devises mixtes",
    "unbalanced_trial_balance": "balance déséquilibrée", "total_mismatch": "écart de totaux",
    "atypical_amount": "montant statistiquement atypique", "period_variation": "variation entre périodes",
    "unusual_date": "date inhabituelle", "unexpected_movement": "mouvement inattendu",
}
SEVERITY_FR = {"high": "élevée", "medium": "moyenne", "low": "faible"}
_ACCOUNT = re.compile(r"[0-9A-Za-z]{1,20}")

MetricCode = Literal[
    "revenue", "expenses", "result", "net_margin_rate", "commercial_margin", "commercial_margin_rate",
    "revenue_growth", "expenses_growth", "receivables", "payables", "treasury", "working_capital",
    "operating_wcr", "current_ratio",
]
PERIOD_PATTERN = r"^[\w\- ]{1,50}$"


class UnauthorizedTool(Exception):
    pass


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SnapshotArgs(_Args):
    period: str | None = Field(default=None, pattern=PERIOD_PATTERN)
    codes: list[MetricCode] = Field(min_length=1, max_length=14)


class NoArgs(_Args):
    pass


class CompareArgs(_Args):
    period_a: str = Field(pattern=r"^[\w\- ]{1,50}$")
    period_b: str = Field(pattern=r"^[\w\- ]{1,50}$")


class TopArgs(_Args):
    n: int = Field(default=5, ge=1, le=10)


class AnomalyArgs(_Args):
    severity: Literal["low", "medium", "high"] | None = None
    limit: int = Field(default=5, ge=1, le=10)


@dataclass
class AnomalyRecord:
    id: str
    kind: str
    severity: str
    rule: str
    observed: dict[str, Any]
    source_rows: list[int]
    status: str


class InvestigateArgs(_Args):
    aggregate: Literal["expenses", "revenue", "result"]
    period_a: str = Field(pattern=PERIOD_PATTERN)
    period_b: str = Field(pattern=PERIOD_PATTERN)
    focus_account: str | None = Field(default=None, pattern=r"^[0-9A-Za-z]{1,20}$")


@dataclass
class ToolContext:
    analysis: AnalysisResult
    anomalies: list[AnomalyRecord]
    compare: Callable[[str, str], Comparison]
    book: FactBook
    investigate: Callable[[str, str, str], InvestigationResult] | None = None
    investigation: InvestigationResult | None = None  # derniere enquete (pour le repli et la memoire)


def _snapshot(ctx: ToolContext, a: SnapshotArgs) -> None:
    an = ctx.analysis
    period = a.period or (an.periods[-1] if an.periods else None)
    for code in a.codes:
        m = next((m for m in an.metrics if m.code == code and m.period == period), None) or next(
            (m for m in an.metrics if m.code == code and m.period == "global"), None)
        if m is None:
            continue
        src = f"metric:{m.code}:{m.period} ; formule : {m.formula}"
        if m.value is None:
            ctx.book.add_missing(m.label, m.unit, m.reason or "Données insuffisantes", source=src,
                                 period=m.period)
        else:
            note = " ; ".join(m.warnings) or None
            ctx.book.add(m.label, m.value, m.unit, source=src, period=m.period, note=note)


def _series(ctx: ToolContext, _: NoArgs) -> None:
    for pt in ctx.analysis.series[-6:]:
        for label, v in (("Produits", pt.revenue), ("Charges", pt.expenses), ("Résultat", pt.result)):
            src = f"series:{pt.period}"
            if v is None:
                ctx.book.add_missing(label, ctx.analysis.currency or "", "Données insuffisantes",
                                     source=src, period=pt.period)
            else:
                ctx.book.add(label, v, ctx.analysis.currency or "", source=src, period=pt.period)


def _compare(ctx: ToolContext, a: CompareArgs) -> None:
    c = ctx.compare(a.period_a, a.period_b)
    ccy = c.currency or ""
    names = {"revenue": "Produits", "expenses": "Charges", "result": "Résultat"}
    for d in c.deltas:
        label = names.get(d.name, d.name)
        src = f"compare:{a.period_a}->{a.period_b}:{d.name}"
        flagged = d.status == "period_without_movement"
        # La periode est un champ a part (jamais dans le libelle). Un ecart entre une periode avec
        # mouvements et une periode SANS mouvement n'est pas presente comme une variation reelle.
        for lab, val, unit, per in (
            (label, d.value_a, ccy, a.period_a),
            (label, d.value_b, ccy, a.period_b),
            (f"{label} : écart B−A", d.delta, ccy, None),
            (f"{label} : écart relatif", d.delta_pct, "%", None),
        ):
            if val is None or (flagged and per is None):
                ctx.book.add_missing(lab, unit, d.reason or "Données insuffisantes", source=src, period=per)
            else:
                ctx.book.add(lab, val, unit, source=src, period=per,
                             note=d.reason if flagged else None)
    for imp in c.account_impacts[:5]:
        ctx.book.add(
            "Impact sur le résultat du compte " + imp.account_code,
            imp.impact_on_result, ccy, source=f"compare:{a.period_a}->{a.period_b}:account",
            account_code=imp.account_code, account_label=imp.account_label,
            note=f"Comparaison {a.period_a} → {a.period_b}")


AGG_FR = {"expenses": "Charges", "revenue": "Produits", "result": "Résultat"}
MAX_INVESTIGATION_ACCOUNTS = 3
MAX_EVIDENCE_ROWS_IN_NOTE = 5


def _investigate(ctx: ToolContext, a: InvestigateArgs) -> None:
    """Enquete deterministe (app/investigation) transformee en faits identifies."""
    if ctx.investigate is None:
        raise UnauthorizedTool("enquête indisponible")
    r = ctx.investigate(a.aggregate, a.period_a, a.period_b)
    ctx.investigation = r
    label, src = AGG_FR[a.aggregate], f"investigation:{a.aggregate}:{a.period_a}->{a.period_b}"
    if r.status == "impossible":
        ctx.book.add_missing(f"Enquête sur les {label.lower()}", "",
                             r.impossible_reason or "Enquête impossible", source=src)
        return
    ccy = r.currency or ""
    flagged = r.variation_status == "period_without_movement"
    for per, total in ((a.period_a, r.total_a), (a.period_b, r.total_b)):
        d = next((x for x in r.diagnostics if x.period == per), None)
        note = "; ".join(d.notes) if d and d.state in ("no_movement", "incomplete") and d.notes else None
        if d and d.state == "no_movement":
            note = "Aucun mouvement enregistré sur la période (≠ zéro confirmé)"
        ctx.book.add(label, total, ccy, source=src, period=per, note=note)
    if flagged:
        ctx.book.add_missing(f"{label} : écart", ccy,
                             "Une période est sans mouvement : écart non interprétable comme une "
                             "variation réelle", source=src)
    else:
        ctx.book.add(f"{label} : écart B−A", r.total_change, ccy, source=src)
        if r.total_change_pct is None:
            ctx.book.add_missing(f"{label} : écart relatif", "%",
                                 "Valeur de référence nulle : variation relative non définie", source=src)
        else:
            ctx.book.add(f"{label} : écart relatif", r.total_change_pct, "%", source=src)
    if r.reconciliation is not None and not r.reconciliation.reconciled:
        ctx.book.add_missing("Réconciliation des contributions", "", "Les contributions par compte ne se "
                             "réconcilient pas avec l'écart total : ne pas utiliser", source=src)
    movers = [c for c in r.contributions if c.delta != 0]
    focus = [c for c in r.contributions if c.account_code == a.focus_account] if a.focus_account else []
    for c in (focus or movers[:MAX_INVESTIGATION_ACCOUNTS]):
        notes = []
        if c.share_of_change_pct is not None:
            notes.append(f"part de l'écart {fmt_pct(c.share_of_change_pct)}")
        if c.scope != "both":
            only = a.period_b if c.scope == "only_b" else a.period_a
            notes.append(f"compte présent uniquement en {only}")
        ctx.book.add(f"Contribution du compte {c.account_code}", c.delta, ccy,
                     source=f"{src}:account", account_code=c.account_code,
                     account_label=c.account_label, note="; ".join(notes) or None)
    target = a.focus_account or (movers[0].account_code if movers else None)
    for e in [x for x in r.evidence if x.account_code == target]:
        rows = ", ".join(str(x.source_row) for x in e.lines[:MAX_EVIDENCE_ROWS_IN_NOTE])
        ctx.book.add(f"Nombre d'écritures du compte {e.account_code}", str(e.line_count), "",
                     source=f"{src}:evidence",
                     period=e.period, account_code=e.account_code,
                     note=f"lignes sources {rows}" + ("; liste tronquée" if e.truncated else ""))
    if r.related_anomalies:
        ctx.book.add("Anomalies ouvertes liées à ces comptes", str(len(r.related_anomalies)), "",
                     source=f"{src}:anomalies",
                     note="signaux de contrôle, pas des preuves")


def _top_accounts(ctx: ToolContext, a: TopArgs) -> None:
    for t in ctx.analysis.top_accounts[: a.n]:
        kind = "Produit" if t.kind == "revenue" else "Charge"
        ctx.book.add(f"{kind} — compte {t.account_code}", t.amount, ctx.analysis.currency or "",
                     source="top_accounts", account_code=t.account_code, account_label=t.account_label)


def _breakdown(ctx: ToolContext, _: NoArgs) -> None:
    for b in ctx.analysis.expense_breakdown[:5]:
        ccy = ctx.analysis.currency or ""
        ctx.book.add(f"Charges — {b.label}", b.amount, ccy, source=f"expense_breakdown:{b.key}")
        if b.share_pct is not None:
            ctx.book.add(f"Charges — {b.label} : part du total", b.share_pct, "%",
                         source=f"expense_breakdown:{b.key}")


def _anomalies(ctx: ToolContext, a: AnomalyArgs) -> None:
    open_ = [x for x in ctx.anomalies if x.status == "open"]
    counts = Counter(x.severity for x in open_)
    ctx.book.add("Nombre d'anomalies ouvertes", str(len(open_)), "", source="anomalies:count")
    for sev in ("high", "medium", "low"):
        if counts[sev]:
            ctx.book.add(f"Anomalies ouvertes de gravité {SEVERITY_FR[sev]}", str(counts[sev]), "",
                         source="anomalies:count")
    pool = [x for x in open_ if a.severity is None or x.severity == a.severity]
    order = {"high": 0, "medium": 1, "low": 2}
    for x in sorted(pool, key=lambda z: (order.get(z.severity, 3), z.id))[: a.limit]:
        acc = x.observed.get("account")
        code = acc if isinstance(acc, str) and _ACCOUNT.fullmatch(acc) else None
        rows = ", ".join(str(r) for r in x.source_rows[:5])
        note = f"règle {x.rule} ; gravité {SEVERITY_FR.get(x.severity, x.severity)}"
        if rows:
            note += f" ; lignes sources {rows}"
        ctx.book.add(f"Anomalie à vérifier : {KIND_FR.get(x.kind, x.kind)}", None, "",
                     source=f"anomaly:{x.id}", note=note, account_code=code)


def _quality(ctx: ToolContext, _: NoArgs) -> None:
    q = ctx.analysis.data_quality
    ctx.book.add("Nombre d'imports pris en compte", str(len(q.batches)), "", source="data_quality")
    for n in q.notes:
        ctx.book.add_missing("Contrôle non effectué", "", n, source="data_quality")
    insuff = sorted({m.label for m in ctx.analysis.metrics if m.status == "insufficient_data"})
    if insuff:
        ctx.book.add_missing("Indicateurs non calculables", "", ", ".join(insuff[:8]), source="data_quality")


@dataclass(frozen=True)
class Tool:
    name: str
    args: type[BaseModel]
    fn: Callable[[ToolContext, Any], None]
    doc: str


REGISTRY: dict[str, Tool] = {t.name: t for t in (
    Tool("metric_snapshot", SnapshotArgs, _snapshot, "Valeurs d'indicateurs calculés pour une période"),
    Tool("period_series", NoArgs, _series, "Produits, charges et résultat des dernières périodes"),
    Tool("compare_periods", CompareArgs, _compare, "Écarts entre deux périodes et comptes contributeurs"),
    Tool("investigate_variation", InvestigateArgs, _investigate,
         "Enquête déterministe : décomposition d'une variation par compte, écritures sources"),
    Tool("top_accounts", TopArgs, _top_accounts, "Principaux comptes de produits et de charges"),
    Tool("expense_breakdown", NoArgs, _breakdown, "Répartition des charges par catégorie"),
    Tool("open_anomalies", AnomalyArgs, _anomalies, "Anomalies ouvertes et leurs lignes sources"),
    Tool("data_quality", NoArgs, _quality, "Qualité des données et indicateurs non calculables"),
)}


def run_tool(ctx: ToolContext, name: str, raw_args: dict[str, Any]) -> None:
    tool = REGISTRY.get(name)
    if tool is None:
        raise UnauthorizedTool(f"Outil non autorisé : {name!r}")
    args = tool.args.model_validate(raw_args)  # arguments strictement valides, sinon ValidationError
    tool.fn(ctx, args)
