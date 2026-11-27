"""Moteur d'analyse financiere : fonctions pures, independantes de la base et du LLM.

Regles :
- tout est Decimal ; aucune donnee manquante n'est remplacee par 0 sans justification ecrite
  dans `assumptions` ; sinon l'indicateur est `insufficient_data` avec un motif ;
- une somme sur un prefixe de comptes n'est calculable que si ce prefixe apparait dans le
  jeu de donnees (un mois sans mouvement sur un compte present vaut alors 0, justifie).
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from app.accounting.chart import AccountMapping, matches
from app.analytics.models import (
    AccountContribution,
    BreakdownItem,
    Metric,
    PeriodPoint,
)
from app.core.money import ZERO, to_money

NEEDS_BALANCE = (
    "Nécessite une balance générale (soldes de clôture) : un journal seul ne fournit pas "
    "les soldes d'ouverture."
)


NO_MOVEMENT_WARNING = (
    "Aucun mouvement de {} enregistré sur cette période : la valeur 0 n'est pas un zéro confirmé "
    "(période sans mouvement ou données non fournies)."
)


@dataclass
class Dataset:
    source: Literal["journal", "trial_balance"]
    currency: str
    flows: dict[str, dict[str, Decimal]]  # periode -> compte -> debit-credit du flux
    labels: dict[str, str | None]
    batches: set[str]
    row_counts: dict[str, int]  # periode -> nombre de lignes sources
    flow_assumptions: list[str] = field(default_factory=list)
    closing: dict[str, dict[str, Decimal]] | None = None  # balance : periode -> compte -> solde net
    closing_complete: dict[str, bool] = field(default_factory=dict)


@dataclass
class EngineOutput:
    periods: list[str]
    metrics: list[Metric]
    series: list[PeriodPoint]
    expense_breakdown: list[BreakdownItem]
    top_accounts: list[AccountContribution]


def _net(accts: dict[str, Decimal], prefixes: list[str]) -> Decimal:
    return sum((v for c, v in accts.items() if matches(c, prefixes)), ZERO)


def _codes(accts: dict[str, Decimal], prefixes: list[str]) -> list[str]:
    return sorted(c for c in accts if matches(c, prefixes))


def _pct(num: Decimal, den: Decimal) -> Decimal:
    return to_money(num / den * 100)


class _Builder:
    def __init__(self, ds: Dataset) -> None:
        self.ds = ds
        self.metrics: list[Metric] = []

    def add(
        self, code: str, label: str, value: Decimal | None, unit: str, period: str, formula: str,
        accounts: list[str], assumptions: list[str] | None = None,
        warnings: list[str] | None = None, reason: str | None = None,
    ) -> None:
        ok = value is not None
        self.metrics.append(Metric(
            code=code, label=label, value=None if value is None else to_money(value), unit=unit,
            period=period, formula=formula, source_accounts=accounts[:100],
            source_batches=sorted(self.ds.batches),
            source_row_count=self.ds.row_counts.get(period, sum(self.ds.row_counts.values())),
            assumptions=list(assumptions or []) + self.ds.flow_assumptions,
            warnings=list(warnings or []),
            status="computed" if ok else "insufficient_data",
            reason=None if ok else (reason or "Données insuffisantes"),
        ))

    def missing(self, code: str, label: str, unit: str, period: str, formula: str, reason: str) -> None:
        self.add(code, label, None, unit, period, formula, [], reason=reason)


def compute(ds: Dataset, mapping: AccountMapping) -> EngineOutput:
    b = _Builder(ds)
    cur = ds.currency
    periods = sorted(ds.flows)
    all_codes: set[str] = set()
    for accts in ds.flows.values():
        all_codes.update(accts)
    if ds.closing:
        for accts in ds.closing.values():
            all_codes.update(accts)

    def has(prefixes: list[str]) -> bool:
        return any(matches(c, prefixes) for c in all_codes)

    has_rev, has_exp = has(mapping.revenue_prefixes), has(mapping.expense_prefixes)
    pl_assump = ["Compte de résultat limité aux activités ordinaires (classes 6 et 7) ; "
                 "classe 8 exclue.",
                 "Un compte présent dans le jeu de données sans mouvement sur la période vaut 0."]

    revenue: dict[str, Decimal | None] = {}
    expenses: dict[str, Decimal | None] = {}
    moved_rev: dict[str, bool] = {}
    moved_exp: dict[str, bool] = {}
    series: list[PeriodPoint] = []
    for p in periods:
        f = ds.flows[p]
        revenue[p] = -_net(f, mapping.revenue_prefixes) if has_rev else None
        expenses[p] = _net(f, mapping.expense_prefixes) if has_exp else None
        moved_rev[p] = bool(_codes(f, mapping.revenue_prefixes))
        moved_exp[p] = bool(_codes(f, mapping.expense_prefixes))
        rv, ex = revenue[p], expenses[p]
        result = rv - ex if rv is not None and ex is not None else None
        series.append(PeriodPoint(period=p, revenue=rv, expenses=ex, result=result))

        why_rev = "Aucun compte de produits (classe 7) dans les données"
        why_exp = "Aucun compte de charges (classe 6) dans les données"
        w_rev = [] if moved_rev[p] or rv is None else [NO_MOVEMENT_WARNING.format("produits")]
        w_exp = [] if moved_exp[p] or ex is None else [NO_MOVEMENT_WARNING.format("charges")]
        b.add("revenue", "Produits", rv, cur, p, "−Σ(débit − crédit) des comptes 7*",
              _codes(f, mapping.revenue_prefixes), pl_assump, w_rev, reason=why_rev)
        b.add("expenses", "Charges", ex, cur, p, "Σ(débit − crédit) des comptes 6*",
              _codes(f, mapping.expense_prefixes), pl_assump, w_exp, reason=why_exp)
        pl_codes = _codes(f, mapping.revenue_prefixes + mapping.expense_prefixes)
        b.add("result", "Résultat des activités ordinaires", result, cur, p, "Produits − Charges",
              pl_codes, pl_assump, w_rev + w_exp, reason=why_rev if rv is None else why_exp)
        if result is not None and rv is not None:
            if rv == 0:
                b.missing("net_margin_rate", "Taux de marge nette", "%", p, "Résultat / Produits × 100",
                          "Produits nuls sur la période : division par zéro évitée")
            else:
                b.add("net_margin_rate", "Taux de marge nette", _pct(result, rv), "%", p,
                      "Résultat / Produits × 100", pl_codes, pl_assump)
        else:
            b.missing("net_margin_rate", "Taux de marge nette", "%", p, "Résultat / Produits × 100",
                      "Produits ou charges non disponibles")

        # Marge commerciale (SYSCOHADA : ventes de marchandises - achats +/- variation de stocks)
        if has(mapping.commercial_sales_prefixes) and has(mapping.commercial_purchases_prefixes):
            sales = -_net(f, mapping.commercial_sales_prefixes)
            purch = _net(f, mapping.commercial_purchases_prefixes)
            var = _net(f, mapping.stock_variation_prefixes)
            warns = [] if has(mapping.stock_variation_prefixes) else [
                "Variation de stocks de marchandises absente des données : non prise en compte."]
            macc = _codes(f, mapping.commercial_sales_prefixes + mapping.commercial_purchases_prefixes
                          + mapping.stock_variation_prefixes)
            margin = sales - purch - var
            b.add("commercial_margin", "Marge commerciale", margin, cur, p,
                  "Ventes de marchandises − Achats de marchandises − Variation de stocks",
                  macc, pl_assump, warns)
            if sales == 0:
                b.missing("commercial_margin_rate", "Taux de marge commerciale", "%", p,
                          "Marge commerciale / Ventes de marchandises × 100",
                          "Ventes de marchandises nulles : division par zéro évitée")
            else:
                b.add("commercial_margin_rate", "Taux de marge commerciale", _pct(margin, sales), "%",
                      p, "Marge commerciale / Ventes de marchandises × 100", macc, pl_assump, warns)
        else:
            for code, label, unit in (("commercial_margin", "Marge commerciale", cur),
                                      ("commercial_margin_rate", "Taux de marge commerciale", "%")):
                b.missing(code, label, unit, p, "Ventes − Achats de marchandises",
                          "Comptes de ventes (701) et/ou d'achats (601) de marchandises absents")

    # Evolutions entre periodes consecutives
    for i in range(1, len(periods)):
        p, q = periods[i], periods[i - 1]
        for code, label, d, moved in (("revenue_growth", "Évolution des produits", revenue, moved_rev),
                                      ("expenses_growth", "Évolution des charges", expenses, moved_exp)):
            now, before = d[p], d[q]
            formula = f"(valeur({p}) − valeur({q})) / |valeur({q})| × 100"
            if now is None or before is None:
                b.missing(code, label, "%", p, formula, "Données absentes sur l'une des périodes")
            elif not (moved[p] and moved[q]):
                empty = p if not moved[p] else q
                b.missing(code, label, "%", p, formula,
                          f"Période {empty} sans mouvement sur ces comptes (≠ zéro confirmé) : "
                          "variation non interprétable")
            elif before == 0:
                b.missing(code, label, "%", p, formula,
                          f"Valeur nulle en {q} : variation relative non définie")
            else:
                b.add(code, label, _pct(now - before, abs(before)), "%", p, formula, [])

    _balance_sheet_metrics(b, ds, mapping, periods)

    # Repartition des charges / contributeurs (cumul sur les periodes retenues)
    totals: dict[str, Decimal] = {}
    for f in ds.flows.values():
        for c, v in f.items():
            totals[c] = totals.get(c, ZERO) + v
    cats: dict[str, Decimal] = {}
    for c, v in totals.items():
        if matches(c, mapping.expense_prefixes):
            cats[c[:2]] = cats.get(c[:2], ZERO) + v
    exp_total = sum(cats.values(), ZERO)
    breakdown = [
        BreakdownItem(key=k, label=mapping.expense_categories.get(k, f"Comptes {k}*"), amount=v,
                      share_pct=_pct(v, exp_total) if exp_total > 0 else None)
        for k, v in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)
    ]
    contrib: list[AccountContribution] = []
    for c, v in totals.items():
        if matches(c, mapping.revenue_prefixes):
            contrib.append(AccountContribution(account_code=c, account_label=ds.labels.get(c),
                                               kind="revenue", amount=-v))
        elif matches(c, mapping.expense_prefixes):
            contrib.append(AccountContribution(account_code=c, account_label=ds.labels.get(c),
                                               kind="expense", amount=v))
    contrib.sort(key=lambda x: abs(x.amount), reverse=True)
    return EngineOutput(periods, b.metrics, series, breakdown, contrib[:10])


def _balance_sheet_metrics(
    b: _Builder, ds: Dataset, m: AccountMapping, periods: list[str]
) -> None:
    cur = ds.currency
    specs = (
        ("receivables", "Créances clients", cur, "Σ(débit − crédit) des soldes de clôture 411*"),
        ("payables", "Dettes fournisseurs", cur, "Σ(crédit − débit) des soldes de clôture 401*"),
        ("treasury", "Trésorerie identifiable", cur, "Σ(débit − crédit) des soldes de clôture 52*, 53*, 57*"),
        ("working_capital", "Fonds de roulement net global", cur,
         "Ressources stables (classe 1) + Résultat − Actif immobilisé net (classe 2)"),
        ("operating_wcr", "BFR d'exploitation simplifié", cur,
         "Stocks (3*) + Créances clients (411*) − Dettes fournisseurs (401*)"),
        ("current_ratio", "Ratio de liquidité générale", "ratio",
         "(Stocks + Créances clients + Trésorerie) / Dettes à court terme"),
    )
    if ds.closing is None:
        for code, label, unit, formula in specs:
            b.missing(code, label, unit, "global", formula, NEEDS_BALANCE)
        return
    closing_all: set[str] = {c for a in ds.closing.values() for c in a}

    def present(prefixes: list[str]) -> bool:
        return any(matches(c, prefixes) for c in closing_all)

    for p in periods:
        cl = ds.closing.get(p)
        if cl is None or not ds.closing_complete.get(p, False):
            for code, label, unit, formula in specs:
                b.missing(code, label, unit, p, formula,
                          "Soldes de clôture absents ou incomplets pour cette période")
            continue
        cust = _net(cl, m.customers_prefixes)
        supp = -_net(cl, m.suppliers_prefixes)
        treas = _net(cl, m.treasury_prefixes)
        stock = _net(cl, m.stock_prefixes)
        def acc(pref: list[str], cl: dict[str, Decimal] = cl) -> list[str]:
            return _codes(cl, pref)

        def one(code: str, label: str, val: Decimal, pref: list[str], ok: bool, why: str,
                p: str = p) -> None:
            fm = next(f for c, _, _, f in specs if c == code)
            if ok:
                b.add(code, label, val, cur, p, fm, acc(pref))
            else:
                b.missing(code, label, cur, p, fm, why)

        one("receivables", "Créances clients", cust, m.customers_prefixes,
            present(m.customers_prefixes), "Aucun compte client (411) dans la balance")
        one("payables", "Dettes fournisseurs", supp, m.suppliers_prefixes,
            present(m.suppliers_prefixes), "Aucun compte fournisseur (401) dans la balance")
        one("treasury", "Trésorerie identifiable", treas, m.treasury_prefixes,
            present(m.treasury_prefixes), "Aucun compte de trésorerie (52/53/57) dans la balance")

        balanced = sum(cl.values(), ZERO) == 0
        pl_present = present(m.revenue_prefixes) or present(m.expense_prefixes)
        result = -(_net(cl, m.revenue_prefixes) + _net(cl, m.expense_prefixes))
        wc_acc = acc(m.stable_resources_prefixes + m.fixed_assets_prefixes
                     + m.revenue_prefixes + m.expense_prefixes)
        wc_ok = balanced and present(m.stable_resources_prefixes) and present(m.fixed_assets_prefixes)
        if wc_ok:
            wc = -_net(cl, m.stable_resources_prefixes) + result - _net(cl, m.fixed_assets_prefixes)
            assump = [] if pl_present else [
                "Aucun compte 6/7 : balance supposée après clôture (résultat déjà dans les capitaux)."]
            b.add("working_capital", "Fonds de roulement net global", wc, cur, p, specs[3][3],
                  wc_acc, assump)
        else:
            why = ("Balance de clôture déséquilibrée : calcul non fiable" if not balanced
                   else "Comptes de classe 1 et/ou 2 absents : bilan insuffisamment structuré")
            b.missing("working_capital", "Fonds de roulement net global", cur, p, specs[3][3], why)

        if present(m.customers_prefixes) and present(m.suppliers_prefixes):
            w = [] if present(m.stock_prefixes) else [
                "Aucun compte de stock (classe 3) : stocks supposés nuls."]
            b.add("operating_wcr", "BFR d'exploitation simplifié", stock + cust - supp, cur, p,
                  specs[4][3], acc(m.stock_prefixes + m.customers_prefixes + m.suppliers_prefixes),
                  ["Hors autres créances et dettes circulantes (personnel, État, etc.)."], w)
        else:
            b.missing("operating_wcr", "BFR d'exploitation simplifié", cur, p, specs[4][3],
                      "Comptes clients (411) et/ou fournisseurs (401) absents")

        if not m.current_liabilities_prefixes:
            b.missing("current_ratio", "Ratio de liquidité générale", "ratio", p, specs[5][3],
                      "Dettes à court terme non identifiables : mapping non configuré "
                      "(current_liabilities_prefixes)")
        elif not present(m.current_liabilities_prefixes):
            b.missing("current_ratio", "Ratio de liquidité générale", "ratio", p, specs[5][3],
                      "Aucun compte de dettes à court terme dans la balance")
        else:
            cl_debt = -_net(cl, m.current_liabilities_prefixes)
            if cl_debt <= 0:
                b.missing("current_ratio", "Ratio de liquidité générale", "ratio", p, specs[5][3],
                          "Dettes à court terme nulles ou débitrices : ratio non défini")
            else:
                b.add("current_ratio", "Ratio de liquidité générale", (stock + cust + treas) / cl_debt,
                      "ratio", p, specs[5][3],
                      acc(m.stock_prefixes + m.customers_prefixes + m.treasury_prefixes
                          + m.current_liabilities_prefixes),
                      ["Actif circulant limité aux stocks, clients (411) et trésorerie identifiée."])
