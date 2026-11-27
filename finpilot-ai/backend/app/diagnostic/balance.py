"""Dimensions de bilan (liquidité, structure, BFR, trésorerie) : fonctions pures, sans base ni LLM.

Tout part de la classification EXPLICITE du dossier. Un indicateur n'est calculé que si toutes les catégories
dont il dépend sont déclarées ; sinon il est « Données insuffisantes » avec la liste des catégories
manquantes. Une période n'est utilisable que si la balance de clôture est complète et équilibrée.
Contrôle structurel : FRNG − BFR = trésorerie nette, qui n'est vrai que si toute la balance est classée.
"""

from decimal import Decimal
from typing import Any

from app.accounting.chart import AccountMapping, matches
from app.accounting.classification import CATEGORIES, BalanceClassification
from app.core.money import ZERO, to_money
from app.diagnostic.models import (
    BalanceDelta,
    BalanceIndicator,
    BalanceReading,
    DimensionStatus,
    UnclassifiedAccount,
)

# code, dimension, libellé, unité, formule, catégories nécessaires
SPECS: list[tuple[str, str, str, str, str, tuple[str, ...]]] = [
    (
        "frng",
        "structure",
        "Fonds de roulement net global (FRNG)",
        "ccy",
        "Capitaux propres (+ résultat) + Dettes financières LT − Actif immobilisé net",
        ("equity", "long_term_financial_debt", "fixed_assets_net"),
    ),
    (
        "autonomy",
        "structure",
        "Autonomie financière",
        "%",
        "Capitaux propres / (Capitaux propres + Dettes financières LT + Passif circulant) × 100",
        (
            "equity",
            "long_term_financial_debt",
            "operating_payables",
            "other_current_liabilities",
            "short_term_financial_debt",
        ),
    ),
    (
        "debt_to_equity",
        "structure",
        "Endettement financier / capitaux propres",
        "ratio",
        "(Dettes financières LT + CT) / Capitaux propres",
        ("equity", "long_term_financial_debt", "short_term_financial_debt"),
    ),
    (
        "fixed_assets_coverage",
        "structure",
        "Couverture des immobilisations par les ressources stables",
        "ratio",
        "(Capitaux propres + Dettes financières LT) / Actif immobilisé net",
        ("equity", "long_term_financial_debt", "fixed_assets_net"),
    ),
    (
        "bfr_operating",
        "working_capital",
        "BFR d'exploitation",
        "ccy",
        "Stocks + Créances d'exploitation − Dettes d'exploitation",
        ("stocks", "operating_receivables", "operating_payables"),
    ),
    (
        "bfr_non_operating",
        "working_capital",
        "BFR hors exploitation",
        "ccy",
        "Autres actifs circulants − Autres dettes circulantes",
        ("other_current_assets", "other_current_liabilities"),
    ),
    (
        "bfr",
        "working_capital",
        "Besoin en fonds de roulement (BFR)",
        "ccy",
        "BFR d'exploitation + BFR hors exploitation",
        (
            "stocks",
            "operating_receivables",
            "operating_payables",
            "other_current_assets",
            "other_current_liabilities",
        ),
    ),
    (
        "net_treasury",
        "treasury",
        "Trésorerie nette",
        "ccy",
        "Trésorerie-actif − Dettes financières à court terme",
        ("treasury_assets", "short_term_financial_debt"),
    ),
    (
        "treasury_identity",
        "treasury",
        "Écart de rapprochement FRNG − BFR − trésorerie nette",
        "ccy",
        "FRNG − BFR − Trésorerie nette (doit valoir 0 si toute la balance est classée)",
        tuple(CATEGORIES),
    ),
    (
        "current_ratio",
        "liquidity",
        "Liquidité générale",
        "ratio",
        "(Stocks + Créances d'exploitation + Autres actifs circulants + Trésorerie-actif) / Passif circulant",
        (
            "stocks",
            "operating_receivables",
            "other_current_assets",
            "treasury_assets",
            "operating_payables",
            "other_current_liabilities",
            "short_term_financial_debt",
        ),
    ),
    (
        "quick_ratio",
        "liquidity",
        "Liquidité réduite",
        "ratio",
        "(Créances d'exploitation + Autres actifs circulants + Trésorerie-actif) / Passif circulant",
        (
            "operating_receivables",
            "other_current_assets",
            "treasury_assets",
            "operating_payables",
            "other_current_liabilities",
            "short_term_financial_debt",
        ),
    ),
    (
        "cash_ratio",
        "liquidity",
        "Liquidité immédiate (couverture des dettes exigibles par la trésorerie)",
        "ratio",
        "Trésorerie-actif / Passif circulant",
        ("treasury_assets", "operating_payables", "other_current_liabilities", "short_term_financial_debt"),
    ),
]
ADVERSE_WHEN_UP = {"bfr": True, "bfr_operating": True, "bfr_non_operating": True, "debt_to_equity": True}
HIGHER_IS_BETTER = {
    "frng",
    "autonomy",
    "fixed_assets_coverage",
    "net_treasury",
    "current_ratio",
    "quick_ratio",
    "cash_ratio",
}
TREND_KEYS: dict[str, list[str]] = {
    "liquidity": ["current_ratio", "quick_ratio", "cash_ratio"],
    "structure": ["autonomy", "frng", "fixed_assets_coverage"],
    "working_capital": ["bfr", "bfr_operating"],
    "treasury": ["net_treasury"],
}
LABEL = {c: lb for c, _, lb, *_ in SPECS}


def _net(closing: dict[str, Decimal], prefixes: list[str]) -> Decimal:
    return sum((v for c, v in closing.items() if matches(c, prefixes)), ZERO)


def read_period(
    period: str,
    closing: dict[str, Decimal] | None,
    complete: bool,
    labels: dict[str, str | None],
    mapping: AccountMapping,
    cls: BalanceClassification,
    ccy: str,
) -> BalanceReading:
    if closing is None or not complete:
        return BalanceReading(
            period=period,
            usable=False,
            reasons=["Soldes de clôture absents ou incomplets pour cette période."],
        )
    if sum(closing.values(), ZERO) != 0:
        return BalanceReading(
            period=period,
            usable=False,
            reasons=["Balance de clôture déséquilibrée : calcul de bilan non fiable."],
        )
    declared = cls.declared()
    side = {k: v[1] for k, v in CATEGORIES.items()}
    amounts: dict[str, Decimal | None] = {}
    warnings: list[str] = []
    for k in CATEGORIES:
        if k not in declared:
            amounts[k] = None
            continue
        net = _net(closing, declared[k])
        amounts[k] = net if side[k] == "asset" else -net
        if k not in ("fixed_assets_net", "stocks") and amounts[k] < 0:  # type: ignore[operator]
            warnings.append(
                f"{CATEGORIES[k][0]} : total de sens inhabituel ({amounts[k]}) — vérifier la classification "
                "(ex. avances clients, fournisseurs débiteurs)."
            )
    pl = mapping.revenue_prefixes + mapping.expense_prefixes
    pl_present = any(matches(c, pl) for c in closing)
    result = -_net(closing, pl) if pl_present else None
    assumptions = (
        ["La balance contient des comptes 6/7 : le résultat de la période est ajouté aux capitaux propres."]
        if pl_present
        else [
            "Aucun compte 6/7 : balance supposée après affectation du résultat "
            "(résultat déjà dans les capitaux propres)."
        ]
    )
    eq_total = (amounts["equity"] + (result or ZERO)) if amounts["equity"] is not None else None

    def have(needs: tuple[str, ...]) -> bool:
        return all(amounts[n] is not None for n in needs)

    def val(k: str) -> Decimal:
        x = eq_total if k == "equity" else amounts[k]
        assert x is not None
        return x

    vals: dict[str, Decimal | None] = {}
    if have(("equity", "long_term_financial_debt", "fixed_assets_net")):
        vals["frng"] = val("equity") + val("long_term_financial_debt") - val("fixed_assets_net")
    ca_cats = ("stocks", "operating_receivables", "other_current_assets", "treasury_assets")
    cl_cats = ("operating_payables", "other_current_liabilities", "short_term_financial_debt")
    cl = sum((val(k) for k in cl_cats), ZERO) if have(cl_cats) else None
    if have(("stocks", "operating_receivables", "operating_payables")):
        vals["bfr_operating"] = val("stocks") + val("operating_receivables") - val("operating_payables")
    if have(("other_current_assets", "other_current_liabilities")):
        vals["bfr_non_operating"] = val("other_current_assets") - val("other_current_liabilities")
    if "bfr_operating" in vals and "bfr_non_operating" in vals:
        vals["bfr"] = vals["bfr_operating"] + vals["bfr_non_operating"]  # type: ignore[operator]
    if have(("treasury_assets", "short_term_financial_debt")):
        vals["net_treasury"] = val("treasury_assets") - val("short_term_financial_debt")
    if all(k in vals for k in ("frng", "bfr", "net_treasury")):
        vals["treasury_identity"] = vals["frng"] - vals["bfr"] - vals["net_treasury"]  # type: ignore[operator]
    reasons: dict[str, str] = {}
    if cl is not None:
        if cl > 0:
            if have(ca_cats):
                vals["current_ratio"] = sum((val(k) for k in ca_cats), ZERO) / cl
            if have(("operating_receivables", "other_current_assets", "treasury_assets")):
                vals["quick_ratio"] = (
                    val("operating_receivables") + val("other_current_assets") + val("treasury_assets")
                ) / cl
            if have(("treasury_assets",)):
                vals["cash_ratio"] = val("treasury_assets") / cl
        else:
            for k in ("current_ratio", "quick_ratio", "cash_ratio"):
                reasons[k] = "Passif circulant nul ou négatif : ratio non défini."
        if have(("long_term_financial_debt", "equity")):
            tot = val("equity") + val("long_term_financial_debt") + cl
            if tot > 0:
                vals["autonomy"] = val("equity") / tot * 100
            else:
                reasons["autonomy"] = "Total des ressources nul ou négatif : ratio non défini."
    if have(("equity", "long_term_financial_debt", "short_term_financial_debt")):
        if val("equity") > 0:
            vals["debt_to_equity"] = (
                val("long_term_financial_debt") + val("short_term_financial_debt")
            ) / val("equity")
        else:
            reasons["debt_to_equity"] = "Capitaux propres nuls ou négatifs : ratio non défini."
    if have(("equity", "long_term_financial_debt", "fixed_assets_net")):
        if val("fixed_assets_net") > 0:
            vals["fixed_assets_coverage"] = (val("equity") + val("long_term_financial_debt")) / val(
                "fixed_assets_net"
            )
        else:
            reasons["fixed_assets_coverage"] = "Actif immobilisé net nul ou négatif : ratio non défini."

    indicators: list[BalanceIndicator] = []
    for code, dim, label, unit, formula, needs in SPECS:
        missing = [CATEGORIES[n][0] for n in needs if amounts[n] is None]
        x = vals.get(code)
        ok = x is not None
        reason = None
        if not ok:
            reason = (
                ("Catégories non renseignées : " + ", ".join(missing))
                if missing
                else reasons.get(code, "Non calculable avec les données de cette période.")
            )
        indicators.append(
            BalanceIndicator(
                code=code,
                dimension=dim,
                label=label,
                value=to_money(x) if x is not None else None,
                unit=ccy if unit == "ccy" else unit,
                formula=formula,
                needs=list(needs),
                status="computed" if ok else "insufficient_data",
                reason=reason,
            )
        )

    gap = vals.get("treasury_identity")
    unclassified = [
        UnclassifiedAccount(account_code=c, account_label=labels.get(c), balance=b)
        for c, b in sorted(closing.items())
        if c[:1] in "12345" and b != 0 and cls.category_of(c) is None and not matches(c, pl)
    ]
    return BalanceReading(
        period=period,
        usable=True,
        amounts={k: (to_money(a) if a is not None else None) for k, a in amounts.items()},
        result_added=to_money(result) if result is not None else None,
        assumptions=assumptions,
        indicators=indicators,
        identity_gap=to_money(gap) if gap is not None else None,
        unclassified=unclassified,
        sign_warnings=warnings,
    )


def indicator(r: BalanceReading, code: str) -> BalanceIndicator | None:
    return next((i for i in r.indicators if i.code == code), None)


def deltas(readings: list[BalanceReading], ranks: dict[str, int]) -> list[BalanceDelta]:
    """Variations entre périodes utilisables successives, pour chaque indicateur calculé."""
    use = [r for r in readings if r.usable]
    out: list[BalanceDelta] = []
    for a, b in zip(use, use[1:], strict=False):
        consecutive = ranks.get(b.period, 0) - ranks.get(a.period, 0) == 1
        for code, *_ in SPECS:
            if code == "treasury_identity":
                continue
            ia, ib = indicator(a, code), indicator(b, code)
            if ia is None or ib is None or ia.value is None or ib.value is None:
                continue
            d = ib.value - ia.value
            pct = to_money(d / abs(ia.value) * 100) if ia.value != 0 else None
            adverse: bool | None = None
            if d != 0:
                adverse = (d > 0) if code in ADVERSE_WHEN_UP else (d < 0)
            out.append(
                BalanceDelta(
                    code=code,
                    label=LABEL[code],
                    period_a=a.period,
                    period_b=b.period,
                    consecutive=consecutive,
                    value_a=ia.value,
                    value_b=ib.value,
                    delta=d,
                    pct=pct,
                    adverse=adverse,
                )
            )
    return out


def dimension_status(
    dim: str, readings: list[BalanceReading], dl: list[BalanceDelta], ref_ratio: Decimal, selected: int
) -> tuple[DimensionStatus, list[str], list[str]]:
    """(statut, base du statut, signaux de vigilance) pour une dimension de bilan évaluable."""
    use = [r for r in readings if r.usable]
    if not use:
        return "insufficient", ["Aucune période de balance utilisable (voir les motifs par période)."], []
    gaps = [r for r in use if r.identity_gap is not None and r.identity_gap != 0]
    if gaps:
        return (
            "insufficient",
            [
                f"Rapprochement FRNG−BFR=trésorerie non réconcilié ({', '.join(r.period for r in gaps)}) : "
                "classification incomplète ou balance incohérente."
            ],
            [],
        )
    keys = TREND_KEYS[dim]
    last = use[-1]
    flags: list[str] = []
    code = next((k for k in keys if (i := indicator(last, k)) is not None and i.value is not None), None)
    if code is None:
        return "insufficient", ["Aucun indicateur de cette dimension n'est calculable (voir les motifs)."], []
    li = indicator(last, code)
    assert li is not None and li.value is not None
    if dim == "liquidity" and code == "current_ratio" and li.value < ref_ratio:
        flags.append(
            f"Liquidité générale {li.value} inférieure à la valeur de lecture {ref_ratio} (non normative)."
        )
    if dim == "treasury" and li.value < 0:
        flags.append("Trésorerie nette négative.")
    if dim == "structure":
        f = indicator(last, "frng")
        if f is not None and f.value is not None and f.value < 0:
            flags.append("FRNG négatif.")
        eq = last.amounts.get("equity")
        if eq is not None and eq + (last.result_added or ZERO) <= 0:
            flags.append("Capitaux propres nuls ou négatifs.")
    series = [d for d in dl if d.code == code]
    if series:
        if series[-1].adverse:
            return (
                "degradation",
                [
                    f"{LABEL[code]} : dernière variation défavorable "
                    f"({series[-1].period_a} → {series[-1].period_b})."
                ],
                flags,
            )
        basis = []
        if any(d.adverse for d in series[:-1]):
            basis.append("Au moins une variation antérieure défavorable.")
        if len(use) < selected:
            basis.append("Au moins une période sélectionnée est inutilisable.")
        basis += flags
        if basis:
            return "watch", basis, flags
        return (
            "favorable",
            [f"{LABEL[code]} : aucune variation défavorable sur les périodes utilisables."],
            flags,
        )
    if flags:
        return "watch", flags, flags
    return "insufficient", ["Une seule période de balance utilisable : évolution non évaluable."], flags


def classification_state(cls: BalanceClassification | None) -> tuple[str, list[str]]:
    if cls is None:
        return "not_provided", list(CATEGORIES)
    miss = cls.missing()
    return ("incomplete" if len(miss) == len(CATEGORIES) else "declared"), miss


def evaluable(dim: str, cls: BalanceClassification | None) -> tuple[bool, list[str]]:
    """Une dimension est évaluable si au moins un de ses indicateurs a toutes ses catégories déclarées."""
    if cls is None:
        return False, [CATEGORIES[k][0] for k in CATEGORIES]
    declared = set(cls.declared())
    specs = [s for s in SPECS if s[1] == dim and s[0] != "treasury_identity"]
    if any(all(n in declared for n in needs) for *_, needs in specs):
        return True, []
    needed: list[str] = []
    for *_, needs in specs:
        for n in needs:
            if n not in declared and CATEGORIES[n][0] not in needed:
                needed.append(CATEGORIES[n][0])
    return False, needed


def summary_dict(r: BalanceReading) -> dict[str, Any]:
    return {i.code: str(i.value) for i in r.indicators if i.value is not None}
