"""Parsing strict des montants et dates (formats comptables francophones inclus)."""

import re
from datetime import date, datetime
from decimal import Decimal

from app.core.money import to_money

_SPACES = re.compile(r"[\s  ]")
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d")


def parse_amount(raw: str) -> Decimal | None:
    """Retourne None si la cellule est vide. Leve ValueError si invalide ou ambigue.

    Formats : 1234.56 | 1 234,56 | 1.234,56 | 1,234.56 | (123,45) = negatif | -12.
    Un separateur unique suivi de exactement 3 chiffres (ex. '1,234') est ambigu : rejete.
    """
    s = _SPACES.sub("", raw)
    if s == "":
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.startswith("-"):
        neg, s = not neg, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if not s or not re.fullmatch(r"[0-9.,]+", s):
        raise ValueError(f"montant invalide : {raw!r}")
    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        if s.count(dec) != 1 or s.rfind(thou) > s.rfind(dec):
            raise ValueError(f"montant invalide : {raw!r}")
        groups = s.split(dec)[0].split(thou)
        if not (1 <= len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:])):
            raise ValueError(f"montant invalide (groupes de milliers) : {raw!r}")
        s = s.replace(thou, "").replace(dec, ".")
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = s.split(sep)
        if len(parts) > 2:  # separateur de milliers repete
            if not all(len(p) == 3 for p in parts[1:]):
                raise ValueError(f"montant invalide : {raw!r}")
            s = "".join(parts)
        else:
            if len(parts[1]) == 3 and 1 <= len(parts[0]) <= 3 and parts[0] != "0":
                raise ValueError(f"montant ambigu (milliers ou décimales ?) : {raw!r}")
            s = parts[0] + "." + parts[1]
    if s.startswith(".") or s.endswith("."):
        raise ValueError(f"montant invalide : {raw!r}")
    d = to_money(s)
    return -d if neg else d


def parse_date(raw: str) -> date:
    s = raw.strip()
    if "T" in s or (len(s) > 10 and s[10] == " "):
        s = s[:10]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()  # noqa: DTZ007
        except ValueError:
            continue
    raise ValueError(f"date invalide : {raw!r}")
