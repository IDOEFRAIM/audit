"""Normalisation : lignes brutes -> lignes typees valides + lignes invalides motivees."""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.core.money import ZERO
from app.imports.parsing import parse_amount, parse_date
from app.imports.reader import ParsedTable
from app.imports.schema import BALANCE_PAIRS

_CODE = re.compile(r"[0-9A-Za-z]{1,20}")
_CCY = re.compile(r"[A-Za-z]{3}")


class RowIssue(BaseModel):
    field: str
    message: str


class InvalidRow(BaseModel):
    source_row: int
    issues: list[RowIssue]


@dataclass(frozen=True)
class JournalRow:
    source_row: int
    entry_id: str
    entry_date: date
    account_code: str
    account_label: str | None
    description: str | None
    debit: Decimal
    credit: Decimal
    currency: str
    journal_code: str | None


@dataclass(frozen=True)
class BalanceRow:
    source_row: int
    account_code: str
    account_label: str | None
    period: str
    currency: str
    opening_debit: Decimal | None
    opening_credit: Decimal | None
    movement_debit: Decimal | None
    movement_credit: Decimal | None
    closing_debit: Decimal | None
    closing_credit: Decimal | None


class _Ctx:
    def __init__(self, vals: dict[str, str], mapping: dict[str, str]) -> None:
        self.vals = vals
        self.mapping = mapping
        self.issues: list[RowIssue] = []

    def raw(self, f: str) -> str:
        col = self.mapping.get(f)
        return self.vals[col] if col else ""

    def text(self, f: str, *, required: bool, max_len: int) -> str | None:
        v = self.raw(f)
        if not v:
            if required:
                self.issues.append(RowIssue(field=f, message="valeur obligatoire manquante"))
            return None
        if len(v) > max_len:
            self.issues.append(RowIssue(field=f, message=f"trop long (max {max_len})"))
            return None
        return v

    def amount(self, f: str) -> Decimal | None:
        try:
            return parse_amount(self.raw(f))
        except ValueError as exc:
            self.issues.append(RowIssue(field=f, message=str(exc)))
            return None

    def code(self, f: str) -> str | None:
        v = self.text(f, required=True, max_len=20)
        if v is not None and not _CODE.fullmatch(v):
            self.issues.append(RowIssue(field=f, message=f"code invalide : {v!r}"))
            return None
        return v

    def currency(self, default: str | None) -> str | None:
        v = self.raw("currency") or (default or "")
        if not _CCY.fullmatch(v):
            self.issues.append(RowIssue(field="currency", message=f"devise invalide : {v!r}"))
            return None
        return v.upper()


def _one_sided(a: Decimal | None, b: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """Convention documentee : si un seul cote d'un couple debit/credit est renseigne,
    l'autre vaut 0 (colonnes mutuellement exclusives). Si aucun, les deux restent None."""
    if a is None and b is None:
        return None, None
    return (ZERO if a is None else a), (ZERO if b is None else b)


def normalize_journal(
    table: ParsedTable, mapping: dict[str, str], default_currency: str | None
) -> tuple[list[JournalRow], list[InvalidRow]]:
    ok: list[JournalRow] = []
    bad: list[InvalidRow] = []
    for lineno, vals in table.rows:
        c = _Ctx(vals, mapping)
        if lineno in table.malformed:
            c.issues.append(RowIssue(field="*", message=table.malformed[lineno]))
        entry_id = c.text("entry_id", required=True, max_len=100)
        d: date | None = None
        try:
            d = parse_date(c.raw("entry_date"))
        except ValueError as exc:
            c.issues.append(RowIssue(field="entry_date", message=str(exc)))
        code = c.code("account_code")
        debit, credit = _one_sided(c.amount("debit"), c.amount("credit"))
        if debit is None or credit is None:
            c.issues.append(RowIssue(field="debit/credit", message="aucun montant renseigné"))
        elif debit == 0 and credit == 0:
            c.issues.append(RowIssue(field="debit/credit", message="débit et crédit nuls"))
        ccy = c.currency(default_currency)
        label = c.text("account_label", required=False, max_len=300)
        desc = c.text("description", required=False, max_len=2000)
        jcode = c.text("journal_code", required=False, max_len=20)
        if c.issues:
            bad.append(InvalidRow(source_row=lineno, issues=c.issues))
        elif entry_id and d and code and debit is not None and credit is not None and ccy:
            ok.append(JournalRow(lineno, entry_id, d, code, label, desc, debit, credit, ccy, jcode))
    return ok, bad


def normalize_balance(
    table: ParsedTable,
    mapping: dict[str, str],
    default_currency: str | None,
    default_period: str | None,
) -> tuple[list[BalanceRow], list[InvalidRow]]:
    ok: list[BalanceRow] = []
    bad: list[InvalidRow] = []
    for lineno, vals in table.rows:
        c = _Ctx(vals, mapping)
        if lineno in table.malformed:
            c.issues.append(RowIssue(field="*", message=table.malformed[lineno]))
        code = c.code("account_code")
        label = c.text("account_label", required=False, max_len=300)
        period = c.raw("period") or (default_period or "")
        if not period or len(period) > 50:
            c.issues.append(RowIssue(field="period", message="période manquante ou trop longue"))
        ccy = c.currency(default_currency)
        amounts: dict[str, Decimal | None] = {}
        for a, b in BALANCE_PAIRS:
            amounts[a], amounts[b] = _one_sided(c.amount(a), c.amount(b))
        if all(v is None for v in amounts.values()) and not c.issues:
            c.issues.append(RowIssue(field="montants", message="aucun montant renseigné"))
        if c.issues:
            bad.append(InvalidRow(source_row=lineno, issues=c.issues))
        elif code and ccy:
            ok.append(BalanceRow(lineno, code, label, period, ccy, **amounts))
    return ok, bad
