"""Faits deterministes : seule matiere premiere autorisee pour le LLM."""

import re
import unicodedata
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def sanitize_untrusted(s: str | None, limit: int = 60) -> str | None:
    """Texte issu d'un fichier importe : nettoye et tronque. Reste une DONNEE (jamais une instruction)."""
    if not s:
        return None
    s = unicodedata.normalize("NFKC", s)
    s = _CTRL.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit] or None


class Fact(BaseModel):
    id: str
    label: str  # libelle genere par le serveur
    value: str | None  # decimal exact en chaine ; None si non calculable
    unit: str
    period: str | None = None
    status: Literal["computed", "insufficient_data"] = "computed"
    note: str | None = None  # texte genere par le serveur (motif, formule, lignes sources)
    source: str  # ex. "metric:result:2024-01" ou "tool:compare_periods"
    account_code: str | None = None
    account_label: str | None = None  # NON FIABLE (fichier importe), nettoye


class FactBook:
    def __init__(self) -> None:
        self.facts: list[Fact] = []

    def add(self, label: str, value: str | Decimal | None, unit: str, *, source: str,
            period: str | None = None, note: str | None = None, account_code: str | None = None,
            account_label: str | None = None) -> Fact:
        fact = Fact(
            id=f"F{len(self.facts) + 1}", label=label, value=None if value is None else str(value),
            unit=unit, period=period, status="computed", note=note, source=source, account_code=account_code,
            account_label=sanitize_untrusted(account_label),
        )
        self.facts.append(fact)
        return fact

    def add_missing(self, label: str, unit: str, reason: str, *, source: str,
                    period: str | None = None) -> Fact:
        fact = Fact(id=f"F{len(self.facts) + 1}", label=label, value=None, unit=unit, period=period,
                    status="insufficient_data", note=reason, source=source)
        self.facts.append(fact)
        return fact

    def by_id(self) -> dict[str, Fact]:
        return {f.id: f for f in self.facts}
