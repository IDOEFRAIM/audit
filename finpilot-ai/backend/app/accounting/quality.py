"""Controles qualite deterministes sur les donnees importees.

Une alerte signale un ecart observable ; elle n'affirme ni erreur comptable certaine ni fraude.
Non implemente a ce stade : comptes inconnus du referentiel (aucun referentiel charge).
"""

import hashlib
from collections import defaultdict
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.core.format import fmt_amount
from app.imports.normalize import BalanceRow, JournalRow

Severity = Literal["low", "medium", "high"]

UNSUPPORTED_CHECKS = ["unknown_accounts: aucun référentiel de comptes chargé"]


class QualityAlert(BaseModel):
    id: str
    kind: str
    severity: Severity
    description: str
    rule: str
    source_rows: list[int]
    observed: dict[str, str]
    status: Literal["open", "reviewed", "dismissed"] = "open"
    blocking: bool = Field(default=False, description="Empêche l'import (donnée non exploitable)")


def _alert(
    batch_key: str, kind: str, severity: Severity, rule: str, description: str,
    rows: list[int], observed: dict[str, str], blocking: bool = False,
) -> QualityAlert:
    rows = sorted(rows)
    key = f"{batch_key}|{kind}|{rule}|{rows}|{sorted(observed.items())}"
    h = hashlib.sha256(key.encode()).hexdigest()[:16]
    return QualityAlert(id=h, kind=kind, severity=severity, description=description, rule=rule,
                        source_rows=rows, observed=observed, blocking=blocking)


def _cap(rows: list[int], limit: int = 50) -> list[int]:
    return rows[:limit]


def check_journal(rows: list[JournalRow], batch_key: str) -> list[QualityAlert]:
    out: list[QualityAlert] = []
    if not rows:
        return out

    ccys = sorted({r.currency for r in rows})
    if len(ccys) > 1:
        out.append(_alert(batch_key, "mixed_currency", "high", "single_currency_per_import",
                          "Plusieurs devises dans le fichier ; aucune conversion n'est effectuée.",
                          [r.source_row for r in rows[:50]], {"currencies": ",".join(ccys)}, True))

    groups: dict[tuple[str, str, str], list[JournalRow]] = defaultdict(list)
    for r in rows:
        groups[(r.journal_code or "", r.entry_id, r.currency)].append(r)
    for (jc, eid, ccy), grp in groups.items():
        deb = sum((r.debit for r in grp), Decimal(0))
        cre = sum((r.credit for r in grp), Decimal(0))
        if deb != cre:
            out.append(_alert(
                batch_key, "unbalanced_entry", "high", "entry_debit_equals_credit",
                f"L'écriture {eid} n'est pas équilibrée (écart {fmt_amount(deb - cre, ccy)}).",
                [r.source_row for r in grp],
                {"entry_id": eid, "journal": jc, "debit": str(deb), "credit": str(cre)}))

    seen: dict[tuple[object, ...], list[int]] = defaultdict(list)
    for r in rows:
        key: tuple[object, ...] = (
            r.journal_code, r.entry_id, r.entry_date, r.account_code,
            r.debit, r.credit, r.description, r.currency,
        )
        seen[key].append(r.source_row)
    for key, srows in seen.items():
        if len(srows) > 1:
            out.append(_alert(
                batch_key, "potential_duplicate", "medium", "identical_lines",
                f"{len(srows)} lignes identiques (pièce {key[1]}, compte {key[3]}) : "
                "doublon potentiel à vérifier.", srows,
                {"entry_id": str(key[1]), "account": str(key[3]), "count": str(len(srows))}))

    neg = [r.source_row for r in rows if r.debit < 0 or r.credit < 0]
    if neg:
        out.append(_alert(batch_key, "negative_amount", "medium", "non_negative_amounts",
                          f"{len(neg)} ligne(s) avec montant négatif (extourne possible).",
                          _cap(neg), {"count": str(len(neg))}))

    both = [r.source_row for r in rows if r.debit != 0 and r.credit != 0]
    if both:
        out.append(_alert(batch_key, "debit_and_credit", "low", "one_side_per_line",
                          f"{len(both)} ligne(s) avec débit et crédit simultanés.",
                          _cap(both), {"count": str(len(both))}))

    dates = [r.entry_date for r in rows]
    lo, hi = min(dates), max(dates)
    if (hi - lo).days > 366:
        out.append(_alert(batch_key, "inconsistent_period", "low", "span_at_most_one_year",
                          f"Les dates couvrent plus d'un an ({lo} → {hi}).",
                          [], {"min_date": str(lo), "max_date": str(hi)}))
    return out


def _net(d: Decimal | None, c: Decimal | None) -> Decimal | None:
    return None if d is None or c is None else d - c


def check_balance(rows: list[BalanceRow], batch_key: str) -> list[QualityAlert]:
    out: list[QualityAlert] = []
    if not rows:
        return out

    ccys = sorted({r.currency for r in rows})
    if len(ccys) > 1:
        out.append(_alert(batch_key, "mixed_currency", "high", "single_currency_per_import",
                          "Plusieurs devises dans le fichier ; aucune conversion n'est effectuée.",
                          [r.source_row for r in rows[:50]], {"currencies": ",".join(ccys)}, True))

    periods = sorted({r.period for r in rows})
    if len(periods) > 1:
        out.append(_alert(batch_key, "inconsistent_period", "medium", "single_period_per_balance",
                          "Plusieurs périodes dans une même balance.", [],
                          {"periods": ",".join(periods)}))

    by_period: dict[str, list[BalanceRow]] = defaultdict(list)
    for r in rows:
        by_period[r.period].append(r)
    for period, grp in by_period.items():
        for label, dattr, cattr in (("ouverture", "opening_debit", "opening_credit"),
                                    ("mouvements", "movement_debit", "movement_credit"),
                                    ("clôture", "closing_debit", "closing_credit")):
            have = [r for r in grp if getattr(r, dattr) is not None]
            if len(have) != len(grp) or not have:
                continue  # total partiel : on ne conclut pas
            td = sum((getattr(r, dattr) for r in have), Decimal(0))
            tc = sum((getattr(r, cattr) for r in have), Decimal(0))
            if td != tc:
                out.append(_alert(
                    batch_key, "unbalanced_trial_balance", "high", f"balance_{dattr}_eq_{cattr}",
                    f"Balance déséquilibrée ({label}, {period}) : "
                    f"débit {fmt_amount(td)} ≠ crédit {fmt_amount(tc)}.",
                    [], {"period": period, "debit": str(td), "credit": str(tc)}))

        codes: dict[str, list[int]] = defaultdict(list)
        for r in grp:
            codes[r.account_code].append(r.source_row)
        for code, srows in codes.items():
            if len(srows) > 1:
                out.append(_alert(batch_key, "potential_duplicate", "medium", "unique_account_per_period",
                                  f"Compte {code} présent {len(srows)} fois pour {period}.", srows,
                                  {"account": code, "period": period}))

    for r in rows:
        o, m, c = (_net(r.opening_debit, r.opening_credit), _net(r.movement_debit, r.movement_credit),
                   _net(r.closing_debit, r.closing_credit))
        if o is not None and m is not None and c is not None and o + m != c:
            out.append(_alert(
                batch_key, "total_mismatch", "high", "closing_eq_opening_plus_movement",
                f"Compte {r.account_code} : solde de clôture {fmt_amount(c)} ≠ "
                f"ouverture {fmt_amount(o)} + mouvements {fmt_amount(m)}.",
                [r.source_row], {"account": r.account_code, "closing": str(c), "recomputed": str(o + m)}))
    return out


make_alert = _alert  # API publique pour les autres modules de detection
