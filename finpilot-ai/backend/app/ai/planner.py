"""Comprehension de la question et choix des outils : DETERMINISTE (regles), jamais delegue au LLM.
Cela garantit que le modele ne peut ni choisir ni elargir les outils appeles.

Le planificateur utilise la memoire minimale de la conversation (agregat, periodes, comptes) pour
resoudre les questions de suivi (« et pour les produits ? », « detaille le compte 601000 »)."""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from app.ai.state import ConversationState

KEY_METRICS = ["revenue", "expenses", "result", "net_margin_rate"]
RISK_METRICS = ["result", "net_margin_rate", "treasury", "working_capital", "receivables", "payables"]
AGGREGATE_WORDS = {
    "expenses": ("charge", "depense"),
    "revenue": ("produit", "chiffre d.affaires", "vente", "recette"),
    "result": ("resultat", "benefice", "perte", "marge"),
}
INTENT_BY_AGGREGATE = {"expenses": "expense_increase", "revenue": "revenue_change", "result": "result_change"}
VARIATION_WORDS = ("augment", "hausse", "monte", "progress", "pourquoi", "explique", "evolu", "varie",
                   "baisse", "diminu", "recul", "chute", "ecart", "detail")
FOLLOW_UP_STARTS = ("et ", "pourquoi", "detaille", "plus de detail", "meme chose", "et pour", "mais ")
_PERIOD = re.compile(r"\b\d{4}-\d{2}\b")
_ACCOUNT = re.compile(r"(?<![\d-])\b(\d{3,8})\b(?![\d-])")


@dataclass
class Step:
    tool: str
    args: dict[str, Any]


@dataclass
class Plan:
    intent: str
    steps: list[Step] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    aggregate: str | None = None
    period_a: str | None = None
    period_b: str | None = None
    focus_account: str | None = None
    follow_up: bool = False  # la question a ete resolue grace a la memoire de conversation


def _norm(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _has(q: str, *words: str) -> bool:
    return any(re.search(rf"\b{w}", q) for w in words)


def _aggregate(q: str) -> str | None:
    for agg, words in AGGREGATE_WORDS.items():
        if _has(q, *words):
            return agg
    return None


def _resolve_periods(q: str, periods: list[str], state: ConversationState | None) -> tuple[str, str] | None:
    explicit = [p for p in _PERIOD.findall(q)]
    if len(explicit) >= 2:
        a, b = sorted(explicit[:2])
        return a, b
    if len(explicit) == 1:
        p = explicit[0]
        if p in periods and periods.index(p) > 0:
            return periods[periods.index(p) - 1], p
        if state and state.period_a and state.period_b and p not in (state.period_a, state.period_b):
            return state.period_a, p
        if p not in periods and periods:
            return periods[-1], p  # periode absente : l'enquete le dira explicitement (jamais zero)
        return None
    if state and state.period_a and state.period_b and _has(q, "et ", "meme", "pourquoi", "detail", "compte"):
        return state.period_a, state.period_b
    if len(periods) >= 2:
        return periods[-2], periods[-1]
    return None


def make_plan(question: str, periods: list[str], state: ConversationState | None = None) -> Plan:
    q = _norm(question)
    last = periods[-1] if periods else None

    if _has(q, "impot", "fiscal", "tva", "declaration", "legal", "legislat", "loi", "reglement",
            "conforme", "conformite", "audit", "certif"):
        return Plan("out_of_scope")
    if _has(q, "anomal", "verifi", "irregul", "suspect", "doublon", "incoheren"):
        return Plan("anomalies", [Step("open_anomalies", {"limit": 5}), Step("data_quality", {})])
    if _has(q, "risque"):
        return Plan("risks", [
            Step("open_anomalies", {"limit": 3}), Step("data_quality", {}),
            Step("metric_snapshot", {"period": last, "codes": RISK_METRICS}), Step("period_series", {}),
        ])

    follow = state is not None and state.aggregate is not None and (
        q.startswith(FOLLOW_UP_STARTS) or _has(q, "pourquoi", "detail", "explique"))
    explicit_agg = _aggregate(q)
    agg = explicit_agg or (state.aggregate if follow and state else None)
    account = None
    m = _ACCOUNT.search(question)
    if m and state is not None and (follow or m.group(1) in state.accounts):
        account = m.group(1)
    variation = (agg is not None and _has(q, *VARIATION_WORDS)) or (follow and agg is not None) \
        or account is not None

    if variation and agg is not None:
        p = Plan(INTENT_BY_AGGREGATE[agg], aggregate=agg, focus_account=account,
                 follow_up=follow or (account is not None))
        pr = _resolve_periods(q, periods, state)
        if pr is None:
            p.notes.append("Deux périodes sont nécessaires pour analyser une variation (une seule disponible "
                           "ou période précisée introuvable).")
            return p
        p.period_a, p.period_b = pr
        args: dict[str, Any] = {"aggregate": agg, "period_a": pr[0], "period_b": pr[1]}
        if account:
            args["focus_account"] = account
            p.intent = "account_detail"
        p.steps.append(Step("investigate_variation", args))
        return p

    if _has(q, "compar", "deux dernier", "performance"):
        p = Plan("compare")
        if len(periods) >= 2:
            p.steps.append(Step("compare_periods", {"period_a": periods[-2], "period_b": periods[-1]}))
        else:
            p.notes.append("Une seule période disponible : comparaison impossible.")
        p.steps.append(Step("metric_snapshot", {"period": last, "codes": KEY_METRICS}))
        return p
    return Plan("summary", [
        Step("metric_snapshot", {"period": last, "codes": KEY_METRICS}), Step("period_series", {}),
        Step("open_anomalies", {"limit": 3}),
    ])
