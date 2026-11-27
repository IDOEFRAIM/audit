"""Emplois et ressources : variation du bilan entre deux clôtures successives. Fonctions pures, Decimal.

Lecture descriptive, jamais causale : une variation de poste n'est pas « financée par » un autre poste (les
ressources sont fongibles). Le tableau n'est réconcilié (Σ emplois = Σ ressources) que si TOUTES les
catégories du bilan sont déclarées dans les deux périodes et si le rapprochement FRNG − BFR = trésorerie est
nul. Sinon les lignes disponibles sont montrées sans totaux.
"""

from decimal import Decimal

from app.accounting.classification import CATEGORIES
from app.core.money import ZERO, to_money
from app.diagnostic.models import BalanceReading, FundsFlow, FundsLine

GROUPS: list[tuple[str, str, list[str]]] = [
    ("durable", "Financement durable", ["equity", "long_term_financial_debt", "fixed_assets_net"]),
    (
        "exploitation",
        "Cycle d'exploitation",
        ["stocks", "operating_receivables", "other_current_assets", "operating_payables",
         "other_current_liabilities"],
    ),
    ("tresorerie", "Trésorerie et dettes financières CT", ["treasury_assets", "short_term_financial_debt"]),
]
SIDE = {k: v[1] for k, v in CATEGORIES.items()}
LIMITS = (
    "Lecture descriptive des variations de bilan : elle ne dit pas pourquoi les postes ont varié ni quel "
    "emploi a été financé par quelle ressource. L'origine interne ou externe d'une variation relève de "
    "l'analyse de l'auditeur (pièces, contrats), pas des seules données comptables."
)


def _amount(r: BalanceReading, k: str) -> Decimal | None:
    a = r.amounts.get(k)
    if a is None:
        return None
    if k == "equity" and r.result_added is not None:
        return a + r.result_added
    return a


def _line(key: str, label: str, side: str, a: Decimal, b: Decimal, group: str) -> FundsLine:
    d = b - a
    # actif : hausse = emploi ; passif : hausse = ressource
    is_resource = (d > 0) if side == "liability" else (d < 0)
    return FundsLine(
        key=key, label=label, group=group, value_a=to_money(a), value_b=to_money(b), delta=to_money(d),
        kind=("neutral" if d == 0 else ("resource" if is_resource else "use")), amount=to_money(abs(d)),
    )


def _shares(r: BalanceReading) -> dict[str, Decimal] | None:
    vals = {k: _amount(r, k) for k in CATEGORIES}
    if any(v is None for v in vals.values()):
        return None
    assets = {k: v for k, v in vals.items() if SIDE[k] == "asset" and v is not None}
    total_a = sum(assets.values(), ZERO)
    total_p = sum((v for k, v in vals.items() if SIDE[k] == "liability" and v is not None), ZERO)
    out: dict[str, Decimal] = {}
    if total_p > 0:
        for k, v in vals.items():
            if SIDE[k] == "liability" and v is not None:
                out[k] = to_money(v / total_p * 100)
    if total_a > 0:
        for k, v in assets.items():
            out[k] = to_money(v / total_a * 100)
    return out or None


def funds_flow(a: BalanceReading, b: BalanceReading, consecutive: bool) -> FundsFlow:
    lines: list[FundsLine] = []
    notes: list[str] = []
    split = a.result_added is not None and b.result_added is not None
    for _gkey, glabel, keys in GROUPS:
        for k in keys:
            va, vb = _amount(a, k), _amount(b, k)
            if va is None or vb is None:
                continue
            if k == "equity" and split and a.amounts.get(k) is not None and b.amounts.get(k) is not None:
                ea, eb = a.amounts[k], b.amounts[k]
                assert ea is not None and eb is not None and a.result_added is not None
                assert b.result_added is not None
                lines.append(_line("equity_other", "Capitaux propres hors résultat (apports, distributions, "
                                   "affectations)", "liability", ea, eb, glabel))
                lines.append(_line("result", "Résultat de la période", "liability", a.result_added,
                                   b.result_added, glabel))
                continue
            lines.append(_line(k, CATEGORIES[k][0], SIDE[k], va, vb, glabel))
    missing = [CATEGORIES[k][0] for k in CATEGORIES if _amount(a, k) is None or _amount(b, k) is None]
    gaps_ok = all(r.identity_gap == 0 for r in (a, b))
    reconciled: bool | None = None
    tot_use = tot_res = None
    if not missing and gaps_ok:
        tot_use = sum((x.amount for x in lines if x.kind == "use"), ZERO)
        tot_res = sum((x.amount for x in lines if x.kind == "resource"), ZERO)
        reconciled = tot_use == tot_res
        if not reconciled:
            notes.append("Σ emplois ≠ Σ ressources : tableau non réconcilié, à ne pas interpréter.")
    elif missing:
        notes.append("Catégories non renseignées : " + ", ".join(missing) + " ; totaux non calculés.")
    else:
        notes.append("Rapprochement FRNG − BFR = trésorerie non nul : totaux non calculés.")
    if not consecutive:
        notes.append(f"Variation entre les clôtures {a.period} et {b.period} (périodes non consécutives).")
    if not split and (a.result_added is not None or b.result_added is not None):
        notes.append(
            "Les deux balances ne se présentent pas de la même façon (avant/après affectation du résultat) : "
            "le résultat reste inclus dans les capitaux propres."
        )
    return FundsFlow(
        period_a=a.period, period_b=b.period, consecutive=consecutive, lines=lines,
        total_uses=to_money(tot_use) if tot_use is not None else None,
        total_resources=to_money(tot_res) if tot_res is not None else None,
        reconciled=reconciled, shares_a=_shares(a), shares_b=_shares(b), notes=notes, limits=LIMITS,
    )


def build(readings: list[BalanceReading], ranks: dict[str, int]) -> list[FundsFlow]:
    use = [r for r in readings if r.usable]
    return [
        funds_flow(a, b, ranks.get(b.period, 0) - ranks.get(a.period, 0) == 1)
        for a, b in zip(use, use[1:], strict=False)
    ]
