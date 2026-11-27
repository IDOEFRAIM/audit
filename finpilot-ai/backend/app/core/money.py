"""Convention monetaire : Decimal uniquement, jamais de float.

Precision de stockage et de calcul : 4 decimales (quantize ROUND_HALF_EVEN).
Les montants sont persistes en TEXT (representation decimale exacte).
"""

from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

MONEY_PLACES = Decimal("0.0001")
ZERO = Decimal("0")


def to_money(value: object) -> Decimal:
    """Convertit en Decimal 4 decimales. Refuse float, NaN et infinis."""
    if isinstance(value, float):
        raise TypeError("float interdit pour les montants ; utiliser str ou Decimal")
    if isinstance(value, bool):
        raise TypeError("bool n'est pas un montant")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"montant invalide : {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"montant non fini : {value!r}")
    return d.quantize(MONEY_PLACES, rounding=ROUND_HALF_EVEN)
