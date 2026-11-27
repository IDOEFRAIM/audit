"""Types communs du moteur d'audit (ligne de journal, sérialisation d'une ligne en exception)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class AuditLine:
    source_row: int
    entry_id: str
    entry_date: date
    account_code: str
    debit: Decimal
    credit: Decimal
    description: str | None
    journal_code: str | None = None

    @property
    def amount(self) -> Decimal:
        return self.debit + self.credit


def line_dict(ln: AuditLine, detail: str) -> dict[str, Any]:
    return {
        "source_row": ln.source_row,
        "entry_id": ln.entry_id,
        "entry_date": ln.entry_date.isoformat(),
        "account_code": ln.account_code,
        "debit": str(ln.debit),
        "credit": str(ln.credit),
        "amount": str(ln.amount),
        "description": ln.description or "",
        "detail": detail,
    }
