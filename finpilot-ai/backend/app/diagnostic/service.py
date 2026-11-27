"""Diagnostic financier (tranche performance) : lit les données de LA version demandée, calcule, enregistre.

100 % déterministe, hors ligne. Un diagnostic impossible est un résultat explicite (`impossible` + motif).
Dimensions évaluées : activité, rentabilité, qualité des données. Les autres (liquidité, solvabilité,
structure, BFR, trésorerie) sont « Non évalué » avec leurs prérequis : aucune formule n'est improvisée.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.chart import matches
from app.analytics.engine import Dataset, compute
from app.analytics.service import build_dataset, resolve_mapping
from app.core.format import fmt_amount, fmt_pct
from app.core.money import ZERO
from app.diagnostic import engine as eng
from app.diagnostic.balance import SPECS as BALANCE_SPECS
from app.diagnostic.balance_service import balance_outcome
from app.diagnostic.models import (
    MEASURE_FORMULA,
    MEASURE_LABEL,
    STATUS_LABEL,
    DiagnosticDimension,
    DiagnosticFinding,
    DiagnosticResult,
    DiagnosticScope,
    DimensionStatus,
    FinancialFact,
    NotComputable,
    PeriodReading,
    Step,
)
from app.imports.service import get_org
from app.investigation import engine as inv
from app.investigation.models import DataBasis, MissingInformation
from app.investigation.service import _incomplete_notes
from app.persistence.models import AccountingAnomaly, AnalysisRun, SourceFile, TrialBalance
from app.versioning import service as versions

MAX_YOY_STEPS = 12
NOT_EVALUATED = {
    "solvency": (
        "Solvabilité",
        "Capacité de remboursement : nécessite la capacité d'autofinancement (flux), les échéances "
        "des dettes et un mapping validé ; non évaluée. (L'autonomie financière et l'endettement "
        "figurent dans la structure financière.)",
    ),
}
NOT_COMPUTABLE = [
    (
        "gross_margin",
        "Marge brute",
        "Définition dépendante de l'activité (commerciale, industrielle, services).",
    ),
    ("value_added", "Valeur ajoutée", "Nécessite les rubriques de consommations intermédiaires validées."),
    (
        "ebitda",
        "Excédent brut d'exploitation (EBE)",
        "Nécessite VA, impôts et taxes, charges de personnel validés.",
    ),
    ("operating_result", "Résultat d'exploitation", "Séparation exploitation / financier / HAO non validée."),
    (
        "financial_result",
        "Résultat financier",
        "Nécessite les comptes 67 et 77 identifiés par un mapping validé.",
    ),
    (
        "net_result",
        "Résultat net",
        "Nécessite la classe 8 (HAO, impôt sur le résultat), exclue par prudence.",
    ),
]
NOT_COMPUTABLE += [
    (
        "bfr_days",
        "BFR en jours de chiffre d'affaires",
        "Nécessite un chiffre d'affaires défini (non isolé : produits = classe 7).",
    ),
    (
        "caf",
        "Capacité d'autofinancement",
        "Nécessite l'identification des charges et produits calculés (mapping validé).",
    ),
    (
        "cash_flow_statement",
        "Tableau de flux de trésorerie",
        "Nécessite les flux de l'exercice et leur classification ; non construit.",
    ),
]
PREREQ = "Mapping SYSCOHADA des rubriques validé par un professionnel (non fait)."
FORMULAS = {
    **MEASURE_FORMULA,
    "variation": "Variation = valeur(B) − valeur(A) ; % = variation / |valeur(A)| × 100 (non défini si A = 0 "
    "ou période sans mouvement)",
    "decomposition": "Δrésultat = Δproduits − Δcharges ; Σ contributions des comptes = Δrésultat (exact)",
    "rubrique": "Rubrique = regroupement des comptes par 2 premiers chiffres (libellés indicatifs)",
    "part_charges": "Part d'une rubrique = charges de la rubrique / charges totales × 100",
}

FORMULAS.update({code: formula for code, _d, _l, _u, formula, _n in BALANCE_SPECS})


def _impossible(scope: DiagnosticScope, reason: str, **base: Any) -> DiagnosticResult:
    return DiagnosticResult(
        scope=scope, status="impossible", impossible_reason=reason, generated_at=datetime.now(UTC), **base
    )


def _all_notes(session: Session, org_id: str, ds: Dataset, periods: list[str]) -> dict[str, list[str]]:
    """Notes de complétude par période. Balance : UNE seule requête (pas une par période)."""
    if ds.source == "journal":
        return {p: _incomplete_notes(session, org_id, ds, p) for p in periods}
    bad: dict[str, int] = {}
    q = select(
        TrialBalance.period, TrialBalance.movement_debit, TrialBalance.movement_credit,
        TrialBalance.closing_debit, TrialBalance.closing_credit,
    ).where(
        TrialBalance.organization_id == org_id, TrialBalance.currency == ds.currency,
        TrialBalance.batch_id.in_(ds.batches),
    )
    for period, md, mc, cd, cc in session.execute(q):
        if not ((md is not None and mc is not None) or (cd is not None and cc is not None)):
            bad[period] = bad.get(period, 0) + 1
    return {
        p: [f"{bad[p]} ligne(s) de balance sans mouvement ni solde exploitable"] if p in bad else []
        for p in periods
    }


def _readings(
    session: Session, org_id: str, ds: Dataset, periods: list[str], mapping: Any
) -> tuple[list[PeriodReading], dict[str, tuple[bool, bool]]]:
    out: list[PeriodReading] = []
    moved: dict[str, tuple[bool, bool]] = {}
    all_notes = _all_notes(session, org_id, ds, periods)
    has_rev = any(matches(c, mapping.revenue_prefixes) for f in ds.flows.values() for c in f)
    has_exp = any(matches(c, mapping.expense_prefixes) for f in ds.flows.values() for c in f)
    for p in periods:
        f = ds.flows[p]
        mr = any(matches(c, mapping.revenue_prefixes) for c in f)
        me = any(matches(c, mapping.expense_prefixes) for c in f)
        moved[p] = (mr, me)
        rev = (
            -sum((v for c, v in f.items() if matches(c, mapping.revenue_prefixes)), ZERO) if has_rev else None
        )
        exp = (
            sum((v for c, v in f.items() if matches(c, mapping.expense_prefixes)), ZERO) if has_exp else None
        )
        notes = all_notes[p]
        state = "no_movement" if not (mr or me) else "incomplete" if notes else "ok"
        out.append(
            PeriodReading(
                period=p,
                state=state,
                line_count=ds.row_counts.get(p, 0),
                revenue=rev,
                expenses=exp,
                result=rev - exp if rev is not None and exp is not None else None,
                notes=notes,
            )
        )
    return out, moved


def diagnose(session: Session, org_id: str, scope: DiagnosticScope) -> DiagnosticResult:
    org = get_org(session, org_id)
    mapping = resolve_mapping(org, None)
    ids = versions.batch_ids_for(session, org_id, scope.version_id)
    ccy = scope.currency.upper() if scope.currency else None
    ds, available, currency = build_dataset(session, org_id, scope.source, ccy, None, None, None, ids)
    base = {"currency": currency, "mapping_name": mapping.name, "mapping_disclaimer": mapping.disclaimer}
    if ds is None:
        return _impossible(scope, "Aucune donnée importée : diagnostic impossible.", **base)
    wanted = list(dict.fromkeys(scope.periods)) if scope.periods else sorted(ds.flows)
    absent = [p for p in wanted if p not in ds.flows]
    if absent:
        return _impossible(
            scope,
            f"Période(s) absente(s) des données importées : {', '.join(absent)}. "
            "Une période absente n'est pas une période à zéro.",
            **base,
        )
    comp, why = eng.comparability(sorted(wanted, key=lambda p: (eng.period_index(p) or ("", 0))[1]))
    if comp is None and len(wanted) > 1:
        return _impossible(scope, why or "Périodes non comparables.", **base)
    periods = sorted(wanted, key=lambda p: (eng.period_index(p) or ("", 0))[1])
    if comp is None:  # une seule période de format libre : lecture sans comparaison
        comp, _ = eng.comparability(periods) if eng.period_index(periods[0]) else (None, None)
    readings, moved = _readings(session, org_id, ds, periods, mapping)
    # Sans aucun mouvement 6/7, la performance n'est pas évaluable ; le diagnostic reste possible seulement
    # si une balance peut alimenter les dimensions de bilan.
    if all(r.state == "no_movement" for r in readings) and "trial_balance" not in available:
        return _impossible(
            scope,
            "Aucun mouvement sur les comptes de produits et de charges pour les périodes "
            "choisies : diagnostic de performance impossible.",
            **base,
        )
    thr = scope.rupture_threshold_pct

    # --- faits ---
    facts: list[FinancialFact] = []
    for r in readings:
        for name in ("revenue", "expenses", "result"):
            v = getattr(r, name)
            ok = v is not None and r.state != "no_movement"
            facts.append(
                FinancialFact(
                    id=f"F:{name}:{r.period}",
                    kind="measure",
                    label=MEASURE_LABEL[name],
                    period=r.period,
                    value=v if ok else None,
                    unit=currency or "",
                    formula=MEASURE_FORMULA[name],
                    status="computed" if ok else "insufficient_data",
                    reason=None
                    if ok
                    else (
                        "Période sans mouvement : valeur non confirmée, pas un zéro."
                        if r.state == "no_movement"
                        else "Aucun compte correspondant."
                    ),
                    warnings=list(r.notes),
                )
            )
    # indicateurs du moteur existant calculés sur le jeu de données DÉJÀ lu (pas de seconde lecture)
    for am in compute(ds, mapping).metrics:
        if (
            am.code in ("net_margin_rate", "commercial_margin", "commercial_margin_rate")
            and am.period in periods
        ):
            facts.append(
                FinancialFact(
                    id=f"F:{am.code}:{am.period}",
                    kind="ratio",
                    label=am.label,
                    period=am.period,
                    value=am.value,
                    unit=am.unit,
                    formula=am.formula,
                    accounts=am.source_accounts[:20],
                    status=am.status,
                    reason=am.reason,
                    warnings=am.warnings,
                )
            )

    # --- pas de comparaison ---
    steps: list[Step] = []
    rd = {r.period: r for r in readings}
    ranks = {p: (eng.period_index(p) or ("", i))[1] for i, p in enumerate(periods)}
    for a, b in zip(periods, periods[1:], strict=False):
        steps.append(
            eng.build_step(
                f"S{len(steps) + 1}",
                "seq",
                rd[a],
                rd[b],
                ranks[b] - ranks[a] == 1,
                ds.flows[a],
                ds.flows[b],
                ds.labels,
                moved,
                mapping,
                thr,
            )
        )
    if comp is not None and comp.granularity == "monthly":
        by_rank = {v: k for k, v in ranks.items()}
        for p in periods:
            prev = by_rank.get(ranks[p] - 12)
            if prev is not None and len([s for s in steps if s.kind == "year_over_year"]) < MAX_YOY_STEPS:
                steps.append(
                    eng.build_step(
                        f"S{len(steps) + 1}",
                        "yoy",
                        rd[prev],
                        rd[p],
                        True,
                        ds.flows[prev],
                        ds.flows[p],
                        ds.labels,
                        moved,
                        mapping,
                        thr,
                    )
                )

    # --- constats ---
    findings: list[DiagnosticFinding] = []

    def add(dim: str, kind: str, sev: str, text: str, **kw: Any) -> DiagnosticFinding:
        f = DiagnosticFinding(
            id=f"D{len(findings) + 1}", dimension=dim, kind=kind, severity=sev, text=text, **kw
        )
        findings.append(f)
        return f

    cur = currency or ""
    seq = [s for s in steps if s.kind == "sequential"]
    for s in steps:
        tag = "N/N-1 " if s.kind == "year_over_year" else ""
        if not s.consecutive:
            add(
                "activity",
                "data_state",
                "attention",
                f"{s.period_a} → {s.period_b} : périodes non consécutives ; la variation couvre un "
                "intervalle "
                "avec des périodes absentes (jamais comblées par zéro).",
                step_id=s.id,
            )
        for m in s.measures:
            if m.status == "defined" and m.pct is not None:
                dkey = "activity" if m.name != "result" else "profitability"
                sev = "attention" if m.notable and m.adverse else "info"
                add(
                    dkey,
                    "observation" if sev == "info" else "vigilance",
                    sev,
                    f"{tag}{m.label} : {fmt_amount(m.value_a or ZERO, cur)} ({s.period_a}) → "
                    f"{fmt_amount(m.value_b or ZERO, cur)} ({s.period_b}), écart "
                    f"{fmt_amount(m.delta or ZERO, cur, signed=True)} ({fmt_pct(m.pct, signed=True)})"
                    + (" — variation supérieure au seuil de travail." if m.notable else "."),
                    fact_ids=[f"F:{m.name}:{s.period_a}", f"F:{m.name}:{s.period_b}"],
                    step_id=s.id,
                )
            elif m.status != "defined" and m.reason:
                add(
                    "activity" if m.name != "result" else "profitability",
                    "data_state",
                    "attention",
                    f"{tag}{m.label} {s.period_a} → {s.period_b} : {m.reason}",
                    step_id=s.id,
                )
        if s.revenue_up_result_down and s.components:
            add(
                "profitability",
                "vigilance",
                "attention",
                f"{tag}{s.period_a} → {s.period_b} : les produits augmentent alors que le résultat diminue "
                "(les charges augmentent davantage). Constat comptable ; la cause n'est pas établie.",
                step_id=s.id,
                fact_ids=[f"F:result:{s.period_a}", f"F:result:{s.period_b}"],
            )
        for ct in s.contributions[:3]:
            share = (
                f", soit {fmt_pct(ct.share_of_change_pct)} de l'écart du résultat"
                if ct.share_of_change_pct
                else ""
            )
            add(
                "profitability",
                "observation",
                "info",
                f"{tag}{s.period_a} → {s.period_b} : le compte {ct.account_code}"
                f"{' (' + ct.account_label + ')' if ct.account_label else ''} contribue "
                f"{fmt_amount(ct.delta, cur, signed=True)} à la variation du résultat{share}.",
                step_id=s.id,
                accounts=[ct.account_code],
            )
        if s.reconciliation is not None and not s.reconciliation.reconciled:
            add(
                "quality",
                "data_state",
                "attention",
                f"{s.period_a} → {s.period_b} : contributions non réconciliées avec l'écart (résidu "
                f"{fmt_amount(s.reconciliation.residual, cur, signed=True)}) : "
                "conclusions à ne pas utiliser.",
                step_id=s.id,
            )

    # structure des charges de la dernière période
    last = next((x for x in reversed(readings) if x.state != "no_movement" and x.expenses), None)
    if last is not None and last.expenses:
        fl = {c: v for c, v in ds.flows[last.period].items() if matches(c, mapping.expense_prefixes)}
        groups: dict[str, Decimal] = {}
        for code, v in fl.items():
            groups[code[:2]] = groups.get(code[:2], ZERO) + v
        top = sorted(groups.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        if top and last.expenses > 0:
            parts = ", ".join(
                f"{mapping.expense_categories.get(k, 'Comptes ' + k + '*')} ({k}) "
                f"{fmt_pct(v / last.expenses * 100)}"
                for k, v in top
            )
            share0 = top[0][1] / last.expenses * 100
            add(
                "activity",
                "observation",
                "info",
                f"Répartition des charges {last.period} (libellés indicatifs) : {parts}.",
            )
            if share0 >= eng.CONCENTRATION_PCT:
                add(
                    "activity",
                    "vigilance",
                    "attention",
                    f"Concentration : la rubrique {top[0][0]} représente {fmt_pct(share0)} des charges.",
                )
    exp_up_faster = []
    for sq in seq:
        rv_m = next(x for x in sq.measures if x.name == "revenue")
        ex_m = next(x for x in sq.measures if x.name == "expenses")
        if rv_m.pct is not None and ex_m.pct is not None and ex_m.pct > rv_m.pct and ex_m.adverse:
            exp_up_faster.append(sq)
    for s in exp_up_faster[:1]:
        add(
            "profitability",
            "vigilance",
            "attention",
            f"{s.period_a} → {s.period_b} : les charges évoluent plus vite que les produits.",
            step_id=s.id,
        )

    # qualité des données
    anomalies = {sev: n for sev, n in _open_anomalies(session, org_id, set(ds.batches))}
    qual_issues: list[str] = []
    for rg in readings:
        if rg.state == "incomplete":
            qual_issues.append(f"{rg.period} possiblement incomplète : " + " ; ".join(rg.notes))
            add(
                "quality",
                "data_state",
                "attention",
                f"Période {rg.period} possiblement incomplète : " + " ; ".join(rg.notes),
            )
        elif rg.state == "no_movement":
            qual_issues.append(f"{rg.period} sans mouvement")
            add(
                "quality",
                "data_state",
                "attention",
                f"Période {rg.period} sans mouvement sur les produits et charges : "
                "ce n'est pas un zéro confirmé.",
            )
    if anomalies:
        txt = ", ".join(f"{n} de gravité {s}" for s, n in sorted(anomalies.items()))
        add(
            "quality",
            "data_state",
            "attention" if anomalies.get("high") else "info",
            f"Anomalies ouvertes sur ces imports : {txt} (signaux de contrôle, pas des preuves d'erreur).",
        )
        if anomalies.get("high"):
            qual_issues.append("anomalie(s) de gravité élevée ouverte(s)")
    add(
        "quality",
        "no_cause",
        "info",
        "Ces constats décrivent des variations comptables ; ils n'établissent pas leur cause économique.",
    )

    # --- dimensions ---
    def ids_of(dkey: str) -> list[str]:
        return [f.id for f in findings if f.dimension == dkey]

    data_attention = bool(qual_issues)
    all_rec = all(s.reconciliation is None or s.reconciliation.reconciled for s in steps)
    cert = eng.certainty(reconciled=all_rec, data_issues=qual_issues, periods=len(periods))
    dims: list[DiagnosticDimension] = []

    def add_dim(
        key: str,
        label: str,
        status: DimensionStatus,
        basis: list[str],
        fact_ids: list[str],
        missing: list[str],
    ) -> None:
        dims.append(
            DiagnosticDimension(
                key=key,
                label=label,
                status=status,
                status_label=STATUS_LABEL[status],
                status_basis=basis,
                fact_ids=fact_ids,
                finding_ids=ids_of(key),
                missing=missing,
                certainty=cert,
            )
        )

    st, basis = eng.trend_status(steps, "revenue", data_attention=data_attention)
    add_dim(
        "activity",
        "Activité",
        st,
        basis,
        [f.id for f in facts if f.label == MEASURE_LABEL["revenue"] or f.label == MEASURE_LABEL["expenses"]],
        ["Chiffre d'affaires non isolé : les produits sont l'ensemble de la classe 7 du mapping non validé."],
    )
    st, basis = eng.trend_status(steps, "result", data_attention=data_attention)
    if any(s.revenue_up_result_down for s in seq) and st == "favorable":
        st, basis = "watch", ["Produits en hausse avec résultat en baisse sur au moins un pas."]
    add_dim(
        "profitability",
        "Rentabilité",
        st,
        basis,
        [f.id for f in facts if f.kind == "ratio" or f.label == MEASURE_LABEL["result"]],
        [
            "Marge brute, valeur ajoutée, EBE, résultat d'exploitation, financier et net non calculés (voir "
            "indicateurs non calculables)."
        ],
    )
    if len(periods) < 2:
        qst: DimensionStatus = "insufficient"
        qbasis = ["Une seule période."]
    else:
        qst = "watch" if data_attention else "favorable"
        qbasis = (
            ["Période(s) incomplète(s), sans mouvement ou anomalie majeure."]
            if data_attention
            else ["Aucun signal des contrôles automatiques (ne prouve pas l'exhaustivité)."]
        )
    add_dim("quality", "Qualité des données", qst, qbasis, [], [mapping.disclaimer or ""])
    outcome = balance_outcome(session, org, ds, scope, mapping, currency, ids)
    facts += outcome.facts
    for bd in outcome.dims:
        for kind, sev, text, fids in bd.findings:
            add(bd.key, kind, sev, text, fact_ids=fids)
        dims.append(
            DiagnosticDimension(
                key=bd.key,
                label=bd.label,
                status=bd.status,
                status_label=STATUS_LABEL[bd.status],
                status_basis=bd.basis,
                fact_ids=bd.fact_ids,
                finding_ids=ids_of(bd.key),
                missing=bd.missing,
                certainty=bd.certainty,
            )
        )
    for key, (label, reason) in NOT_EVALUATED.items():
        dims.append(
            DiagnosticDimension(
                key=key,
                label=label,
                status="not_evaluated",
                status_label=STATUS_LABEL["not_evaluated"],
                status_basis=["Dimension hors périmètre de cette tranche : prérequis non remplis."],
                missing=[reason],
                certainty=eng.certainty(reconciled=True, data_issues=[], periods=0),
            )
        )
    evaluated = [d.label for d in dims if d.status != "not_evaluated"]
    not_eval = [d.label for d in dims if d.status == "not_evaluated"]
    stmt = (
        ("Diagnostic PARTIEL" if not_eval or any(d.status == "insufficient" for d in dims) else "Diagnostic")
        + f" : dimensions évaluées — {', '.join(evaluated)}."
        + (f" Non évaluées : {', '.join(not_eval)}." if not_eval else "")
        + " Aucun diagnostic global (santé, solvabilité, risque) n'est établi."
        + (
            " Les dimensions de bilan reposent sur une classification déclarée par "
            "l'utilisateur, non validée par un professionnel."
            if outcome.section.status != "not_provided"
            else ""
        )
    )

    # --- hypothèses, manques, vérifications ---
    last_step = next((s for s in reversed(seq) if s.contributions), None)
    hypos = inv.build_hypotheses(last_step.contributions, "result") if last_step else []
    missing = [
        MissingInformation(id=f"M{i + 1}", text=t)
        for i, t in enumerate(
            [
                "Aucun budget ni prévisionnel : pas d'écart par rapport à un objectif.",
                "Exhaustivité d'une période non vérifiable sans référence externe.",
                "Aucun plan de comptes validé : libellés de rubriques indicatifs.",
                mapping.disclaimer or "",
                *[f"{d.label} : {d.missing[0]}" for d in dims if d.status == "not_evaluated"],
            ]
        )
        if t
    ]
    checks = [
        "Confirmer auprès du client la cause économique de chaque variation notable avant toute conclusion.",
        "Vérifier le rattachement des charges et produits à la bonne période (cut-off).",
        "Rapprocher les comptes contributeurs de leurs pièces justificatives (voir l'investigation).",
    ]
    batches = [
        DataBasis(batch_id=sf.batch_id, original_name=sf.original_name, sha256=sf.sha256, kind=ds.source)
        for sf in session.scalars(select(SourceFile).where(SourceFile.batch_id.in_(ds.batches)))
    ]
    ver = (
        versions.get_version(session, org_id, scope.version_id)
        if scope.version_id
        else versions.current_version(session, org_id)
    )
    return DiagnosticResult(
        scope=scope.model_copy(update={"periods": periods}),
        balance=outcome.section,
        status="completed",
        currency=currency,
        source=ds.source,
        mapping_name=mapping.name,
        mapping_disclaimer=mapping.disclaimer,
        global_statement=stmt,
        comparability=comp,
        readings=readings,
        facts=facts,
        steps=steps,
        dimensions=dims,
        findings=findings,
        hypotheses=hypos,
        missing_information=missing,
        suggested_checks=checks,
        not_computable=[
            NotComputable(code=c, label=lb, reason=r, prerequisite=PREREQ) for c, lb, r in NOT_COMPUTABLE
        ],
        formulas=FORMULAS,
        thresholds={
            "rupture_threshold_pct": str(thr),
            "liquidity_reference_ratio": str(scope.liquidity_reference_ratio),
            "concentration_pct": str(eng.CONCENTRATION_PCT),
            "note": "Seuils de travail configurables ; non normatifs, non validés.",
        },
        data_basis=batches,
        generated_at=datetime.now(UTC),
        data_version=versions.version_ref(ver) if ver else None,
        rules_version=versions.ENGINE_RULES_VERSION,
    )


def _open_anomalies(session: Session, org_id: str, ids: set[str]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for sev in session.scalars(
        select(AccountingAnomaly.severity).where(
            AccountingAnomaly.organization_id == org_id,
            AccountingAnomaly.status == "open",
            AccountingAnomaly.batch_id.in_(ids),
        )
    ):
        counts[sev] = counts.get(sev, 0) + 1
    return list(counts.items())


def diagnose_recorded(
    session: Session, org_id: str, scope: DiagnosticScope, previous_run_id: str | None = None
) -> DiagnosticResult:
    """Diagnostic enregistré comme analyse (AnalysisRun, kind=diagnostic) rattaché à SA version de données."""
    r = diagnose(session, org_id, scope)
    if r.status == "completed" and r.data_version is not None:
        r.run_id = uuid.uuid4().hex
        n = len(r.scope.periods or [])
        session.add(
            AnalysisRun(
                id=r.run_id,
                organization_id=org_id,
                data_version_id=str(r.data_version["id"]),
                kind="diagnostic",
                title=f"Diagnostic de performance ({n} période{'s' if n > 1 else ''})",
                params=scope.model_dump(mode="json"),
                result=r.model_dump(mode="json"),
                engine_version=versions.ENGINE_RULES_VERSION,
                previous_run_id=previous_run_id,
            )
        )
    session.commit()
    return r
