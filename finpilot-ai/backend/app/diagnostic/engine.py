"""Cœur déterministe du diagnostic de performance : fonctions pures (aucune base, aucun LLM).

Règles de statut (descriptives, documentées dans docs/phase8.md) :
- un statut est dérivé UNIQUEMENT des variations interprétables entre périodes (jamais d'un score) ;
- une variation avec une période sans mouvement ou des données insuffisantes n'est pas interprétable ;
- le seuil de variation « notable » est un seuil de travail configurable, pas une norme.
"""

import re
from decimal import Decimal

from app.accounting.chart import AccountMapping, matches
from app.core.money import ZERO, to_money
from app.diagnostic.models import (
    MEASURE_LABEL,
    Certainty,
    Comparability,
    DimensionStatus,
    MeasureDelta,
    MeasureName,
    PeriodReading,
    Step,
)
from app.investigation import engine as inv
from app.investigation.models import ResultComponent

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_YEAR = re.compile(r"^(\d{4})$")
CONCENTRATION_PCT = Decimal(50)
TOP_CONTRIBUTIONS = 15
ADVERSE_WHEN_UP: dict[str, bool] = {"revenue": False, "expenses": True, "result": False}


def period_index(p: str) -> tuple[str, int] | None:
    """(granularité, rang) : mois = année*12+mois-1 ; année = année. None si le format n'est pas reconnu."""
    if m := _MONTH.match(p):
        return "monthly", int(m.group(1)) * 12 + int(m.group(2)) - 1
    if m := _YEAR.match(p):
        return "annual", int(m.group(1))
    return None


def comparability(periods: list[str]) -> tuple[Comparability | None, str | None]:
    """Vérifie que les périodes sont comparables. Retourne (résultat, motif d'impossibilité)."""
    idx = [period_index(p) for p in periods]
    if any(i is None for i in idx):
        return None, (
            "Format de période non reconnu (attendu AAAA-MM ou AAAA) : comparaison pluri-périodes impossible."
        )
    kinds = {i[0] for i in idx if i}
    if len(kinds) > 1:
        return None, (
            "Périodes de granularité différente (mois et année) : aucune comparaison sans "
            "normalisation explicite, non faite."
        )
    ranks = [i[1] for i in idx if i]
    kind = kinds.pop() if kinds else "unknown"
    pairs = list(
        zip(zip(periods, ranks, strict=True), zip(periods[1:], ranks[1:], strict=True), strict=False)
    )
    gaps = [f"{a} → {b} : {r2 - r1 - 1} période(s) manquante(s)" for (a, r1), (b, r2) in pairs if r2 - r1 > 1]
    yoy = kind == "monthly" and any(r - 12 in ranks for r in ranks)
    notes = ["Les périodes manquantes ne sont jamais comblées par zéro."] if gaps else []
    if kind == "monthly" and not yoy and len(periods) > 1:
        notes.append("Aucune période équivalente de l'année précédente (N/N-1) dans la sélection.")
    return Comparability(
        granularity="monthly" if kind == "monthly" else "annual" if kind == "annual" else "unknown",
        periods=periods,
        gaps=gaps,
        equivalent_periods_available=yoy,
        notes=notes,
    ), None


def measure_delta(
    name: MeasureName, a: Decimal | None, b: Decimal | None, moved_a: bool, moved_b: bool, threshold: Decimal
) -> MeasureDelta:
    label = MEASURE_LABEL[name]
    if a is None or b is None:
        return MeasureDelta(
            name=name,
            label=label,
            value_a=a,
            value_b=b,
            delta=None,
            pct=None,
            status="insufficient_data",
            direction="n/a",
            adverse=None,
            notable=False,
            reason="Données insuffisantes : aucun compte correspondant dans les données.",
        )
    d = b - a
    direction = "up" if d > 0 else "down" if d < 0 else "flat"
    empty = [x for x, m in (("A", moved_a), ("B", moved_b)) if not m]
    if empty:
        return MeasureDelta(
            name=name,
            label=label,
            value_a=a,
            value_b=b,
            delta=d,
            pct=None,
            status="period_without_movement",
            direction=direction,
            adverse=None,
            notable=False,
            reason="Une période est sans mouvement sur ces comptes (≠ zéro confirmé) : "
            "écart non interprétable.",
        )
    if a == 0:
        adverse = None if d == 0 else (d > 0) == ADVERSE_WHEN_UP[name]
        return MeasureDelta(
            name=name,
            label=label,
            value_a=a,
            value_b=b,
            delta=d,
            pct=None,
            status="reference_zero",
            direction=direction,
            adverse=adverse,
            notable=False,
            reason="Valeur de référence nulle : variation relative non définie.",
        )
    pct = to_money(d / abs(a) * 100)
    adverse = None if d == 0 else (d > 0) == ADVERSE_WHEN_UP[name]
    return MeasureDelta(
        name=name,
        label=label,
        value_a=a,
        value_b=b,
        delta=d,
        pct=pct,
        status="defined",
        direction=direction,
        adverse=adverse,
        notable=abs(pct) >= threshold,
    )


def build_step(
    step_id: str,
    kind: str,
    ra: PeriodReading,
    rb: PeriodReading,
    consecutive: bool,
    flows_a: dict[str, Decimal],
    flows_b: dict[str, Decimal],
    labels: dict[str, str | None],
    moved: dict[str, tuple[bool, bool]],
    mapping: AccountMapping,
    threshold: Decimal,
) -> Step:
    """Un pas de comparaison A -> B : variations, décomposition du résultat, contributions, rubriques."""
    names: tuple[MeasureName, ...] = ("revenue", "expenses", "result")
    measures = [
        measure_delta(
            n,
            getattr(ra, n),
            getattr(rb, n),
            moved[ra.period][i if n != "result" else 0],
            moved[rb.period][i if n != "result" else 0],
            threshold,
        )
        for n, i in zip(names, (0, 1, 0), strict=True)
    ]
    # le résultat n'est interprétable que si produits ET charges ont mouvé sur les deux périodes
    res = next(m for m in measures if m.name == "result")
    if res.status == "defined" and not all(moved[p][i] for p in (ra.period, rb.period) for i in (0, 1)):
        res.status, res.pct, res.adverse, res.notable = "period_without_movement", None, None, False
        res.reason = (
            "Produits ou charges sans mouvement sur une période : écart du résultat non interprétable."
        )
    pl = mapping.revenue_prefixes + mapping.expense_prefixes
    a = {c: -v for c, v in flows_a.items() if matches(c, pl)}
    b = {c: -v for c, v in flows_b.items() if matches(c, pl)}
    total_a, total_b, contribs, rec = inv.decompose(a, b, labels)
    movers = [c for c in contribs if c.delta != 0]
    comps: list[ResultComponent] = []
    comp_ok: bool | None = None
    rev, exp = (next(m for m in measures if m.name == n) for n in ("revenue", "expenses"))
    if None not in (rev.value_a, rev.value_b, exp.value_a, exp.value_b):
        comps, eff = inv.result_components(
            rev.value_a or ZERO, rev.value_b or ZERO, exp.value_a or ZERO, exp.value_b or ZERO
        )
        comp_ok = eff == rec.total_change
    paradox = bool(rev.delta is not None and res.delta is not None and rev.delta > 0 and res.delta < 0)
    return Step(
        id=step_id,
        kind="year_over_year" if kind == "yoy" else "sequential",
        period_a=ra.period,
        period_b=rb.period,
        consecutive=consecutive,
        measures=measures,
        components=comps,
        components_reconciled=comp_ok,
        contributions=movers[:TOP_CONTRIBUTIONS],
        other_accounts_change=sum((c.delta for c in movers[TOP_CONTRIBUTIONS:]), ZERO),
        reconciliation=rec,
        rubriques=inv.rubriques(movers, mapping, rec.total_change),
        revenue_up_result_down=paradox,
        drilldown={"aggregate": "result", "period_a": ra.period, "period_b": rb.period},
    )


def trend_status(
    steps: list[Step], measure: MeasureName, *, data_attention: bool
) -> tuple[DimensionStatus, list[str]]:
    """Statut descriptif d'une mesure sur les pas séquentiels. Règles :
    1 aucune variation interprétable -> données insuffisantes ;
    2 dernier pas interprétable défavorable -> dégradation observée ;
    3 sinon, pas défavorable antérieur, pas non interprétable ou donnée à confirmer
      -> à surveiller (une variation notable favorable est signalée dans les constats, pas dans le statut) ;
    4 sinon favorable selon les indicateurs disponibles."""
    ds = [(s, next(m for m in s.measures if m.name == measure)) for s in steps if s.kind == "sequential"]
    if not ds:
        return "insufficient", ["Moins de deux périodes : aucune évolution évaluable."]
    usable = [
        (s, m) for s, m in ds if m.adverse is not None or m.direction == "flat" and m.status == "defined"
    ]
    if not usable:
        return "insufficient", [
            "Aucune variation interprétable (période sans mouvement ou données insuffisantes)."
        ]
    last_s, last = usable[-1]
    if last.adverse:
        return "degradation", [
            f"Dernière variation interprétable ({last_s.period_a} → {last_s.period_b}) défavorable."
        ]
    basis: list[str] = []
    if any(m.adverse for _, m in usable[:-1]):
        basis.append("Au moins une variation antérieure défavorable.")
    if len(usable) < len(ds):
        basis.append("Au moins un pas non interprétable (période sans mouvement ou données insuffisantes).")
    if data_attention:
        basis.append("Données à confirmer (période incomplète ou anomalie majeure ouverte).")
    if basis:
        return "watch", basis
    return "favorable", [
        "Aucune variation défavorable, notable ou non interprétable sur les périodes disponibles."
    ]


def certainty(*, reconciled: bool, data_issues: list[str], periods: int) -> Certainty:
    just = ["Mapping comptable par préfixes non validé par un professionnel (plafonne la certitude)."]
    if periods < 2:
        return Certainty(
            level="insufficient", justification=["Une seule période : pas d'évolution évaluable.", *just]
        )
    if not reconciled:
        return Certainty(
            level="insufficient", justification=["Contributions non réconciliées avec l'écart total.", *just]
        )
    if data_issues:
        return Certainty(level="limited", justification=[*data_issues, *just])
    return Certainty(
        level="moderate",
        justification=[
            "Variations réconciliées exactement avec la somme des contributions par compte.",
            "Exhaustivité des périodes non vérifiable sans référence externe.",
            *just,
        ],
    )
