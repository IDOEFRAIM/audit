"""Formatage francais des montants (texte uniquement ; aucun calcul)."""

from decimal import Decimal


def fmt_decimal(value: Decimal, places: int = 2) -> str:
    q = Decimal(1).scaleb(-places)
    s = f"{value.quantize(q):,.{places}f}"
    return s.replace(",", " ").replace(".", ",")


def fmt_amount(value: Decimal, currency: str | None = None, *, signed: bool = False) -> str:
    """Montants entiers sans decimales si exacts (1 000 000 XOF), sinon 2 decimales."""
    places = 0 if value == value.to_integral_value() else 2
    s = fmt_decimal(value, places)
    if signed and value > 0:
        s = "+" + s
    return f"{s} {currency}".strip() if currency else s


def fmt_pct(value: Decimal, *, signed: bool = False) -> str:
    s = fmt_decimal(value, 1 if value != value.to_integral_value() else 0)
    if signed and value > 0:
        s = "+" + s
    return f"{s} %"
