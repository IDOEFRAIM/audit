"""Schemas cibles et suggestion de correspondance de colonnes."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.core.errors import ValidationFailure

ImportKind = Literal["journal", "trial_balance"]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    required: bool
    aliases: tuple[str, ...]


JOURNAL_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("entry_id", True, (
        "entryid", "piece", "numpiece", "numeropiece", "nopiece", "npiece", "ndepiece", "nodepiece",
        "numerodepiece", "reference", "ref", "numecriture")),
    FieldSpec("entry_date", True, ("entrydate", "date", "dateecriture", "dateecr", "datepiece")),
    FieldSpec("account_code", True, ("accountcode", "compte", "numcompte", "numerocompte",
                                     "comptegeneral", "codecompte")),
    FieldSpec("account_label", False, ("accountlabel", "libellecompte", "intitulecompte")),
    FieldSpec("description", False, ("description", "libelle", "libelleecriture", "designation")),
    FieldSpec("debit", True, ("debit", "montantdebit", "mtdebit")),
    FieldSpec("credit", True, ("credit", "montantcredit", "mtcredit")),
    FieldSpec("currency", False, ("currency", "devise", "monnaie")),
    FieldSpec("journal_code", False, ("journalcode", "journal", "codejournal", "jnl")),
)

BALANCE_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("account_code", True, ("accountcode", "compte", "numcompte", "numerocompte",
                                     "codecompte")),
    FieldSpec("account_label", False, ("accountlabel", "libelle", "intitule", "libellecompte")),
    FieldSpec("opening_debit", False, ("openingdebit", "soldeinitialdebit", "andebit",
                                       "debitouverture", "reportdebit")),
    FieldSpec("opening_credit", False, ("openingcredit", "soldeinitialcredit", "ancredit",
                                        "creditouverture", "reportcredit")),
    FieldSpec("movement_debit", False, ("movementdebit", "mouvementdebit", "mvtdebit",
                                        "totaldebit", "debit")),
    FieldSpec("movement_credit", False, ("movementcredit", "mouvementcredit", "mvtcredit",
                                         "totalcredit", "credit")),
    FieldSpec("closing_debit", False, ("closingdebit", "soldedebiteur", "soldedebit",
                                       "debitcloture")),
    FieldSpec("closing_credit", False, ("closingcredit", "soldecrediteur", "soldecredit",
                                        "creditcloture")),
    FieldSpec("period", False, ("period", "periode", "exercice")),
    FieldSpec("currency", False, ("currency", "devise", "monnaie")),
)

BALANCE_PAIRS = (
    ("opening_debit", "opening_credit"),
    ("movement_debit", "movement_credit"),
    ("closing_debit", "closing_credit"),
)


def fields_for(kind: ImportKind) -> tuple[FieldSpec, ...]:
    return JOURNAL_FIELDS if kind == "journal" else BALANCE_FIELDS


def normalize_header(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s)
    ascii_ = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", ascii_.lower())


def suggest_mapping(kind: ImportKind, columns: list[str]) -> dict[str, str]:
    by_norm = {normalize_header(c): c for c in columns}
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for spec in fields_for(kind):
        for alias in spec.aliases:
            col = by_norm.get(alias)
            if col is not None and col not in used:
                mapping[spec.name] = col
                used.add(col)
                break
    return mapping


def check_mapping(kind: ImportKind, mapping: dict[str, str], columns: list[str]) -> None:
    known = {f.name for f in fields_for(kind)}
    for target, source in mapping.items():
        if target not in known:
            raise ValidationFailure(f"Champ cible inconnu : {target!r}.")
        if source not in columns:
            raise ValidationFailure(f"Colonne source inexistante : {source!r}.")
    if len(set(mapping.values())) != len(mapping):
        raise ValidationFailure("Une même colonne source est associée à plusieurs champs.")


def missing_required(
    kind: ImportKind,
    mapping: dict[str, str],
    default_currency: str | None,
    default_period: str | None,
) -> list[str]:
    missing = [f.name for f in fields_for(kind) if f.required and f.name not in mapping]
    if "currency" not in mapping and not default_currency:
        missing.append("currency")
    if kind == "trial_balance":
        if "period" not in mapping and not default_period:
            missing.append("period")
        if not any(a in mapping or b in mapping for a, b in BALANCE_PAIRS):
            missing.append("montants (au moins un couple débit/crédit)")
    return missing
