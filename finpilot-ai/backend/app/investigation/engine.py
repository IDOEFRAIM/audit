"""Coeur deterministe de l'enquete : decomposition d'une variation par compte + constats.

Fonctions pures (aucune base, aucun LLM). Invariant central : la somme des contributions par compte
est EXACTEMENT egale a la variation totale (Decimal) ; sinon `reconciled` est faux et l'enquete le dit.
"""

from decimal import Decimal

from app.accounting.chart import AccountMapping, matches
from app.core.format import fmt_amount, fmt_pct
from app.core.money import ZERO, to_money
from app.investigation.models import (
    Aggregate,
    Contribution,
    Finding,
    FindingKind,
    FindingSeverity,
    Hypothesis,
    MissingInformation,
    PeriodDiagnostic,
    Reconciliation,
    ResultComponent,
    RubriqueContribution,
    VariationStatus,
)

CONCENTRATION_PCT = Decimal(50)
TOP_FINDINGS = 3


def aggregate_spec(aggregate: Aggregate, m: AccountMapping) -> tuple[list[str], int]:
    """(prefixes de comptes, signe applique a debit-credit)."""
    if aggregate == "expenses":
        return m.expense_prefixes, 1
    if aggregate == "revenue":
        return m.revenue_prefixes, -1
    return m.revenue_prefixes + m.expense_prefixes, -1


def account_amounts(flows: dict[str, Decimal], prefixes: list[str], sign: int) -> dict[str, Decimal]:
    return {c: sign * v for c, v in flows.items() if matches(c, prefixes)}


def decompose(
    a: dict[str, Decimal], b: dict[str, Decimal], labels: dict[str, str | None],
) -> tuple[Decimal, Decimal, list[Contribution], Reconciliation]:
    total_a = sum(a.values(), ZERO)
    total_b = sum(b.values(), ZERO)
    change = total_b - total_a
    contribs: list[Contribution] = []
    for code in sorted(set(a) | set(b)):
        va, vb = a.get(code, ZERO), b.get(code, ZERO)
        delta = vb - va
        contribs.append(Contribution(
            account_code=code, account_label=labels.get(code), amount_a=va, amount_b=vb, delta=delta,
            share_of_change_pct=to_money(delta / change * 100) if change != 0 else None,
            scope="both" if code in a and code in b else ("only_a" if code in a else "only_b"),
            effect="raises" if delta > 0 else ("lowers" if delta < 0 else "none")))
    contribs.sort(key=lambda c: (-abs(c.delta), c.account_code))
    s = sum((c.delta for c in contribs), ZERO)
    return total_a, total_b, contribs, Reconciliation(
        total_change=change, sum_of_contributions=s, residual=change - s, reconciled=change == s)


def variation(total_a: Decimal, total_b: Decimal, diag: list[PeriodDiagnostic]
              ) -> tuple[VariationStatus, Decimal | None]:
    """Statut de la variation relative. Un ecart avec une periode SANS mouvement n'est pas une
    variation reelle ; une reference nulle n'a pas de pourcentage defini."""
    if any(d.state == "no_movement" for d in diag):
        return "period_without_movement", None
    if total_a == 0:
        return "reference_zero", None
    return "defined", to_money((total_b - total_a) / abs(total_a) * 100)


def _label(c: Contribution) -> str:
    return c.account_code + (f" ({c.account_label})" if c.account_label else "")


NOUN = {"expenses": "les charges", "revenue": "les produits", "result": "le résultat"}
SUBJECT = {"expenses": "Les charges passent", "revenue": "Les produits passent",
           "result": "Le résultat passe"}


def build_findings(
    aggregate: Aggregate, period_a: str, period_b: str, currency: str, total_a: Decimal,
    total_b: Decimal, status: VariationStatus, pct: Decimal | None, diag: list[PeriodDiagnostic],
    contribs: list[Contribution], rec: Reconciliation,
) -> list[Finding]:
    out: list[Finding] = []
    n = NOUN[aggregate]
    change = total_b - total_a

    def add(kind: FindingKind, severity: FindingSeverity, text: str,
            accounts: list[str] | None = None) -> None:
        out.append(Finding(id=f"C{len(out) + 1}", kind=kind, severity=severity, text=text,
                           accounts=accounts or []))

    head = (f"{SUBJECT[aggregate]} de {fmt_amount(total_a, currency)} ({period_a}) à "
            f"{fmt_amount(total_b, currency)} ({period_b}) : écart de "
            f"{fmt_amount(change, currency, signed=True)}")
    if status == "defined" and pct is not None:
        head += f" ({fmt_pct(pct, signed=True)})."
    elif status == "reference_zero":
        head += " ; variation relative non définie (valeur de référence nulle)."
    else:
        head += "."
    add("total", "info", head)

    for d in diag:
        if d.state == "no_movement":
            add("data_state", "attention",
                f"La période {d.period} n'a aucun mouvement sur ces comptes : ce n'est pas un zéro confirmé. "
                "L'écart ci-dessus ne doit pas être lu comme une variation réelle avant vérification de "
                "l'exhaustivité des données.")
        elif d.state == "confirmed_zero":
            add("data_state", "info",
                f"Sur la période {d.period}, des écritures existent et leur total est nul (zéro confirmé).")
        elif d.state == "incomplete":
            add("data_state", "attention",
                f"Période {d.period} possiblement incomplète : " + " ; ".join(d.notes))

    if not rec.reconciled:
        add("data_state", "attention",
            f"Les contributions par compte ne se réconcilient pas avec l'écart total "
            f"(résidu {fmt_amount(rec.residual, currency, signed=True)}) : résultats à ne pas utiliser.")

    movers = [c for c in contribs if c.delta != 0]
    for c in movers[:TOP_FINDINGS]:
        share = ""
        if c.share_of_change_pct is not None:
            share = f", soit {fmt_pct(c.share_of_change_pct)} de l'écart total"
        verb = "augmente" if c.effect == "raises" else "diminue"
        add("contributor", "info",
            f"Le compte {_label(c)} {verb} {n} de {fmt_amount(abs(c.delta), currency)}{share} "
            f"({fmt_amount(c.amount_a, currency)} → {fmt_amount(c.amount_b, currency)}).", [c.account_code])

    if movers and change != 0 and movers[0].share_of_change_pct is not None \
            and abs(movers[0].share_of_change_pct) >= CONCENTRATION_PCT and len(movers) > 1:
        add("concentration", "info",
            f"L'écart est concentré : le compte {_label(movers[0])} en représente "
            f"{fmt_pct(abs(movers[0].share_of_change_pct))}.", [movers[0].account_code])

    new = [c for c in contribs if c.scope == "only_b" and c.delta != 0]
    gone = [c for c in contribs if c.scope == "only_a" and c.delta != 0]
    if new:
        add("scope", "attention",
            "Comptes présents uniquement en " + period_b + " (périmètre différent entre les périodes) : "
            + ", ".join(_label(c) for c in new[:5]) + ".", [c.account_code for c in new[:5]])
    if gone:
        add("scope", "attention",
            "Comptes présents uniquement en " + period_a + " (absents ensuite) : "
            + ", ".join(_label(c) for c in gone[:5]) + ".", [c.account_code for c in gone[:5]])

    up = sum((c.delta for c in contribs if c.delta > 0), ZERO)
    down = sum((c.delta for c in contribs if c.delta < 0), ZERO)
    if up != 0 and down != 0:
        add("offset", "info",
            f"Des contributions de sens opposé se compensent partiellement : "
            f"{fmt_amount(up, currency, signed=True)} d'un côté, {fmt_amount(down, currency, signed=True)} "
            "de l'autre ; l'écart total ne reflète que leur solde.")

    add("no_cause", "info",
        "Ces constats décrivent des variations comptables ; ils n'établissent pas leur cause économique.")
    return out


def build_hypotheses(contribs: list[Contribution], aggregate: Aggregate) -> list[Hypothesis]:
    movers = [c for c in contribs if c.delta != 0]
    out: list[Hypothesis] = []
    if movers:
        codes = " et ".join(c.account_code for c in movers[:2])
        out.append(Hypothesis(
            id=f"H{len(out) + 1}",
            text="La variation de ces comptes peut provenir d'un changement de volume ou de prix, d'un "
                 "décalage de période de comptabilisation ou d'une écriture exceptionnelle.",
            basis=f"Contribution des comptes {codes} à l'écart.",
            verification="Ouvrir les écritures listées en preuve et les rapprocher des pièces "
                         "justificatives."))
    for c in [x for x in movers if x.scope != "both"][:2]:
        out.append(Hypothesis(
            id=f"H{len(out) + 1}",
            text="Un compte présent dans une seule période peut correspondre à une opération nouvelle ou "
                 "à un reclassement depuis un autre compte.",
            basis=f"Le compte {c.account_code} n'existe que sur "
                  f"{'la seconde' if c.scope == 'only_b' else 'la première'} période.",
            verification="Comparer avec le plan de comptes et les écritures de reclassement éventuelles."))
    return out


def build_missing(diag: list[PeriodDiagnostic], disclaimer: str | None) -> list[MissingInformation]:
    texts = [
        "Aucun budget ni prévisionnel fourni : pas d'écart par rapport à un objectif.",
        "Aucune information analytique (centres de coûts, projets, activités) : la ventilation reste "
        "au niveau du compte.",
        "L'exhaustivité d'une période (toutes les écritures du mois saisies) ne peut pas être vérifiée "
        "sans référence externe.",
        "Les libellés de comptes proviennent des fichiers importés ; aucun plan de comptes n'a été chargé "
        "pour les valider.",
    ]
    if disclaimer:
        texts.append(disclaimer)
    if any(d.state in ("no_movement", "incomplete") for d in diag):
        texts.append("Données à confirmer pour les périodes signalées sans mouvement ou incomplètes.")
    return [MissingInformation(id=f"M{i + 1}", text=t) for i, t in enumerate(texts)]


def build_checks(contribs: list[Contribution]) -> list[str]:
    checks = []
    for c in [x for x in contribs if x.delta != 0][:3]:
        checks.append(f"Examiner les écritures du compte {_label(c)} et leurs pièces justificatives.")
    checks.append("Vérifier le rattachement des charges et produits à la bonne période (cut-off).")
    checks.append("Confirmer auprès du client la cause économique avant toute conclusion.")
    return checks


def rubriques(contribs: list[Contribution], m: AccountMapping, change: Decimal) -> list[RubriqueContribution]:
    """Regroupe les contributions par rubrique (2 premiers chiffres). Somme des deltas = variation totale
    (meme donnees que le niveau compte, regroupees : la reconciliation est conservee)."""
    groups: dict[str, list[Contribution]] = {}
    for c in contribs:
        groups.setdefault(c.account_code[:2], []).append(c)
    out: list[RubriqueContribution] = []
    for key, items in groups.items():
        delta = sum((c.delta for c in items), ZERO)
        label = m.expense_categories.get(key)
        out.append(RubriqueContribution(
            key=key, label=label or f"Comptes {key}*", label_source="mapping_indicatif" if label else "aucun",
            amount_a=sum((c.amount_a for c in items), ZERO), amount_b=sum((c.amount_b for c in items), ZERO),
            delta=delta, share_of_change_pct=to_money(delta / change * 100) if change != 0 else None,
            accounts=sorted(c.account_code for c in items)))
    out.sort(key=lambda r: (-abs(r.delta), r.key))
    return out


def result_components(rev_a: Decimal, rev_b: Decimal, exp_a: Decimal, exp_b: Decimal
                      ) -> tuple[list[ResultComponent], Decimal]:
    """Δresultat = Δproduits − Δcharges. Retourne les composantes et la somme de leurs effets."""
    def pct(a: Decimal, b: Decimal) -> Decimal | None:
        return to_money((b - a) / abs(a) * 100) if a != 0 else None

    comps = [
        ResultComponent(name="revenue", label="Produits (classe 7)", amount_a=rev_a, amount_b=rev_b,
                        delta=rev_b - rev_a, effect_on_result=rev_b - rev_a, variation_pct=pct(rev_a, rev_b)),
        ResultComponent(name="expenses", label="Charges (classe 6)", amount_a=exp_a, amount_b=exp_b,
                        delta=exp_b - exp_a, effect_on_result=exp_a - exp_b, variation_pct=pct(exp_a, exp_b)),
    ]
    return comps, sum((c.effect_on_result for c in comps), ZERO)


def component_findings(comps: list[ResultComponent], currency: str, period_a: str, period_b: str,
                       result_change: Decimal) -> list[str]:
    """Constats factuels sur l'articulation produits / charges / resultat (aucune cause economique)."""
    rev = next(c for c in comps if c.name == "revenue")
    exp = next(c for c in comps if c.name == "expenses")
    out = [f"Décomposition : variation du résultat {fmt_amount(result_change, currency, signed=True)} = "
           f"produits {fmt_amount(rev.delta, currency, signed=True)} − charges "
           f"{fmt_amount(exp.delta, currency, signed=True)}."]
    if rev.delta > 0 and result_change < 0:
        out.append(f"Les produits augmentent ({fmt_amount(rev.delta, currency, signed=True)}) alors que le "
                   f"résultat diminue : les charges augmentent davantage "
                   f"({fmt_amount(exp.delta, currency, signed=True)}). Constat comptable, cause non établie.")
    elif rev.delta < 0 and result_change > 0:
        out.append(f"Les produits diminuent ({fmt_amount(rev.delta, currency, signed=True)}) alors que le "
                   f"résultat augmente : les charges diminuent davantage "
                   f"({fmt_amount(exp.delta, currency, signed=True)}). Constat comptable, cause non établie.")
    return out
