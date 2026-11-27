"""Synthese deterministe (sans LLM) construite uniquement a partir des faits calcules."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal

from app.ai.facts import Fact
from app.ai.schemas import Claim


@dataclass
class Draft:
    """Reponse structuree commune au LLM valide et au repli deterministe."""

    observations: list[Claim] = field(default_factory=list)
    interpretations: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)


INTERPRETATION = {
    "compare": (
        "Ces écarts décrivent l'évolution entre les deux périodes ; "
        "ils n'en établissent pas la cause."),
    "expense_increase": (
        "Les catégories et comptes cités sont ceux qui pèsent le plus dans les charges ou dont la "
        "contribution varie le plus ; ils indiquent où investiguer, sans établir une cause."),
    "result_change": (
        "Les comptes cités sont ceux dont la contribution au résultat varie le plus entre les deux "
        "périodes ; ils indiquent où investiguer, sans établir une cause."),
    "revenue_change": (
        "Les comptes cités sont ceux dont la contribution aux produits varie le plus entre les deux "
        "périodes ; ils indiquent où investiguer, sans établir une cause."),
    "account_detail": (
        "Le détail d'un compte montre les écritures qui composent son solde ; il n'en établit pas "
        "la cause économique."),
    "anomalies": (
        "Les anomalies listées sont des signaux de contrôle ou statistiques ; elles ne prouvent ni "
        "erreur comptable ni irrégularité."),
    "risks": (
        "Les points ci-dessus sont des éléments visibles dans les données importées ; ils ne "
        "constituent pas une évaluation complète des risques."),
    "summary": (
        "Ces chiffres décrivent la situation d'après les données importées ; "
        "ils n'en expliquent pas les causes."),
}
OUT_OF_SCOPE = (
    "Cette question relève de la fiscalité, de la réglementation ou de l'audit : l'application ne fournit ni "
    "conseil fiscal ou juridique, ni avis d'audit. Elle peut en revanche présenter les indicateurs calculés."
)


def format_value(value: str, unit: str) -> str:
    d = Decimal(value)
    if d == d.to_integral_value():
        s = f"{int(d):,}".replace(",", " ")
    else:
        q = d.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
        whole, frac = f"{abs(q):f}".split(".")
        sign = "-" if q < 0 else ""
        s = f"{sign}{int(whole):,}".replace(",", " ") + "," + frac
    if unit == "%":
        return f"{s} %"
    return f"{s} {unit}".strip()


def _observation(f: Fact) -> str:
    label = f.label  # la periode est un champ distinct : jamais deja presente dans le libelle
    if f.period:
        label += f" ({f.period})"
    if f.account_label:
        label += f" — {f.account_label}"
    if f.value is not None:
        text = f"{label} : {format_value(f.value, f.unit)}"
        if f.note:
            text += f" — {f.note}"
        return text + "."
    return f"{label}" + (f" — {f.note}." if f.note else ".")


MAX_OBS = 12
MAX_ACCOUNT_OBS = 5
ACCOUNT_DEPENDENT = {"expense_increase", "result_change", "revenue_change", "account_detail"}


def _interpretation(intent: str, facts: list[Fact]) -> str:
    """Ne mentionne des « comptes cites » que si au moins un fait porte un compte."""
    if intent in ACCOUNT_DEPENDENT and not any(f.account_code for f in facts):
        return ("Aucun compte contributeur n'a pu être identifié sur ces données : les écarts ci-dessus "
                "décrivent les totaux sans en établir la cause.")
    return INTERPRETATION.get(intent, INTERPRETATION["summary"])


def build_deterministic(intent: str, facts: list[Fact], *, no_data: bool = False) -> Draft:
    if intent == "out_of_scope":
        return Draft(interpretations=[OUT_OF_SCOPE])
    if no_data:
        return Draft(
            interpretations=["Aucune donnée importée : aucune analyse n'est possible."],
            checks=["Importez un journal ou une balance depuis l'onglet Imports."])
    computed = [f for f in facts if f.status == "computed"]
    # Les faits portant un compte sont garantis dans la reponse (sinon l'interpretation citerait des
    # comptes absents de la liste) : on tronque d'abord les faits sans compte.
    with_acc = [f for f in computed if f.account_code][:MAX_ACCOUNT_OBS]
    keep = {f.id for f in with_acc}
    others = [f for f in computed if f.id not in keep][: MAX_OBS - len(with_acc)]
    keep |= {f.id for f in others}
    obs = [Claim(text=_observation(f), fact_ids=[f.id]) for f in computed if f.id in keep]
    facts = [f for f in facts if f.status != "computed" or f.id in keep]
    checks = [f"{f.label}{' (' + f.period + ')' if f.period else ''} : {f.note}"
              for f in facts if f.status == "insufficient_data"][:3]
    if any(f.account_code for f in facts):
        checks.append("Vérifier dans les pièces sources les comptes et écritures cités.")
    return Draft(
        observations=obs,
        interpretations=[_interpretation(intent, facts)],
        hypotheses=["Les données importées sont supposées complètes et correctement associées au "
                    "référentiel comptable choisi."],
        checks=checks[:4],
    )
