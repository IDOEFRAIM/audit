"""Regles d'anomalies explicables, a seuils configurables. Fonctions pures.

Couverture des 6 regles du MVP :
 1. desequilibre debit/credit et 2. doublons -> controles d'import (accounting/quality.py)
 3. montants atypiques, 4. variations entre periodes, 5. dates inhabituelles,
 6. mouvements inattendus -> ce module.

Une alerte est un signal a verifier, JAMAIS une qualification d'irregularite ou de fraude.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.accounting.chart import matches
from app.accounting.quality import QualityAlert, Severity, make_alert
from app.core.format import fmt_amount

DISCLAIMER = "Signal statistique à vérifier ; ce n'est pas en soi une irrégularité."
MAD_SCALE = Decimal("1.4826")


class AnomalyConfig(BaseModel):
    zscore_threshold: Decimal = Decimal("3.5")
    min_samples: int = 8
    variation_pct: Decimal = Decimal("50")
    variation_min_abs: Decimal = Decimal("0")
    variation_prefixes: list[str] = Field(default_factory=lambda: ["6", "7"])
    flag_weekends: bool = True
    flag_future_dates: bool = True
    # prefixe -> cote attendu des mouvements ("debit" | "credit")
    expected_side: dict[str, str] = Field(default_factory=lambda: {"6": "debit", "7": "credit"})
    forbidden_prefixes: list[str] = Field(default_factory=list)
    max_alerts_per_rule: int = 50


@dataclass(frozen=True)
class EntryLine:
    source_row: int
    entry_id: str
    entry_date: date
    account_code: str
    debit: Decimal
    credit: Decimal


def _atypical_amounts(lines: list[EntryLine], cfg: AnomalyConfig, key: str) -> list[QualityAlert]:
    by_acc: dict[str, list[EntryLine]] = defaultdict(list)
    for ln in lines:
        by_acc[ln.account_code].append(ln)
    found: list[tuple[Decimal, QualityAlert]] = []
    for code, grp in by_acc.items():
        if len(grp) < cfg.min_samples:
            continue
        amounts = [ln.debit + ln.credit for ln in grp]
        med = statistics.median(amounts)
        mad = statistics.median([abs(a - med) for a in amounts])
        if mad == 0:
            continue
        for ln, amt in zip(grp, amounts, strict=True):
            score = abs(amt - med) / (MAD_SCALE * mad)
            if score > cfg.zscore_threshold:
                sev: Severity = "medium" if score > 2 * cfg.zscore_threshold else "low"
                found.append((score, make_alert(
                    key, "atypical_amount", sev, "robust_zscore_per_account",
                    f"Montant {fmt_amount(amt)} sur le compte {code} : écart de {score:.1f} "
                    f"écarts-types robustes à la médiane ({fmt_amount(med)}, {len(grp)} lignes). "
                    f"{DISCLAIMER}",
                    [ln.source_row],
                    {"account": code, "amount": str(amt), "median": str(med),
                     "robust_zscore": f"{score:.2f}", "samples": str(len(grp)),
                     "entry_id": ln.entry_id})))
    found.sort(key=lambda t: t[0], reverse=True)
    return [a for _, a in found[: cfg.max_alerts_per_rule]]


def _period_variations(lines: list[EntryLine], cfg: AnomalyConfig, key: str) -> list[QualityAlert]:
    net: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    rows: dict[tuple[str, str], list[int]] = defaultdict(list)
    months: set[str] = set()
    for ln in lines:
        if not matches(ln.account_code, cfg.variation_prefixes):
            continue
        m = f"{ln.entry_date:%Y-%m}"
        months.add(m)
        net[(ln.account_code, m)] += ln.debit - ln.credit
        rows[(ln.account_code, m)].append(ln.source_row)
    ordered = sorted(months)
    found: list[tuple[Decimal, QualityAlert]] = []
    for code in sorted({c for c, _ in net}):
        for prev, cur in zip(ordered, ordered[1:], strict=False):
            a, b = net.get((code, prev), Decimal(0)), net.get((code, cur), Decimal(0))
            if a == 0 or abs(b - a) < cfg.variation_min_abs:
                continue
            pct = (b - a) / abs(a) * 100
            if abs(pct) >= cfg.variation_pct:
                sev: Severity = "medium" if abs(pct) >= 2 * cfg.variation_pct else "low"
                found.append((abs(b - a), make_alert(
                    key, "period_variation", sev, "month_over_month_variation",
                    f"Compte {code} : variation de {pct:.1f} % entre {prev} ({a}) et {cur} ({b}). "
                    f"{DISCLAIMER}",
                    rows[(code, cur)][:50],
                    {"account": code, "from": prev, "to": cur, "net_from": str(a), "net_to": str(b),
                     "variation_pct": f"{pct:.2f}"})))
    found.sort(key=lambda t: t[0], reverse=True)
    return [a for _, a in found[: cfg.max_alerts_per_rule]]


def _unusual_dates(lines: list[EntryLine], cfg: AnomalyConfig, key: str, today: date) -> list[QualityAlert]:
    out: list[QualityAlert] = []
    if cfg.flag_future_dates:
        fut = [ln.source_row for ln in lines if ln.entry_date > today]
        if fut:
            out.append(make_alert(key, "unusual_date", "medium", "future_entry_date",
                                  f"{len(fut)} écriture(s) datée(s) dans le futur (après {today}). "
                                  "À vérifier.", fut[:50], {"count": str(len(fut)), "today": str(today)}))
    if cfg.flag_weekends:
        we = [ln.source_row for ln in lines if ln.entry_date.weekday() >= 5]
        if we:
            out.append(make_alert(key, "unusual_date", "low", "weekend_entry_date",
                                  f"{len(we)} écriture(s) datée(s) un samedi ou un dimanche. "
                                  "Pratique parfois normale ; à vérifier.", we[:50],
                                  {"count": str(len(we))}))
    return out


def _unexpected_movements(lines: list[EntryLine], cfg: AnomalyConfig, key: str) -> list[QualityAlert]:
    out: list[QualityAlert] = []
    by_acc: dict[tuple[str, str], list[EntryLine]] = defaultdict(list)
    for ln in lines:
        for prefix in cfg.forbidden_prefixes:
            if ln.account_code.startswith(prefix):
                by_acc[("forbidden", ln.account_code)].append(ln)
        for prefix, side in cfg.expected_side.items():
            if ln.account_code.startswith(prefix):
                opp = ln.credit if side == "debit" else ln.debit
                if opp != 0:
                    by_acc[(f"opposite_{side}", ln.account_code)].append(ln)
    for (kind, code), grp in sorted(by_acc.items()):
        rows = [g.source_row for g in grp]
        if kind == "forbidden":
            out.append(make_alert(key, "unexpected_movement", "medium", "forbidden_account_movement",
                                  f"Mouvement sur le compte {code}, configuré comme à surveiller "
                                  f"({len(grp)} ligne(s)).", rows[:50],
                                  {"account": code, "count": str(len(grp))}))
        else:
            side = kind.split("_", 1)[1]
            actual = "crédit" if side == "debit" else "débit"
            out.append(make_alert(
                key, "unexpected_movement", "low", "movement_opposite_to_expected_side",
                f"Compte {code} : {len(grp)} mouvement(s) au {actual} alors que le côté attendu "
                f"est le {side} (extourne possible). À vérifier.",
                rows[:50], {"account": code, "expected_side": side, "count": str(len(grp))}))
    return out[: cfg.max_alerts_per_rule]


def detect_statistical(
    lines: list[EntryLine], cfg: AnomalyConfig, batch_key: str, today: date
) -> list[QualityAlert]:
    if not lines:
        return []
    return (_atypical_amounts(lines, cfg, batch_key) + _period_variations(lines, cfg, batch_key)
            + _unusual_dates(lines, cfg, batch_key, today) + _unexpected_movements(lines, cfg, batch_key))
