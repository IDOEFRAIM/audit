"""Planification d'une mission : seuils de signification, cycles d'audit, bibliothèque de procédures.

Les SEUILS sont calculés par le moteur à partir d'un repère chiffré du dossier et de pourcentages CHOISIS par
l'auditeur (jamais imposés). Les fourchettes affichées sont des repères de pratique couramment cités, non
normatifs. Le regroupement par cycles est une proposition de travail modifiable, pas une classification
validée. Fonctions pures, Decimal.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Benchmark = Literal["revenue", "expenses", "result", "total_assets", "equity", "manual"]
BENCHMARKS: dict[str, tuple[str, str]] = {
    "revenue": ("Produits (classe 7 du mapping) de la période", "repère courant : 0,5 % à 1 %"),
    "expenses": ("Charges (classe 6 du mapping) de la période", "repère courant : 0,5 % à 1 %"),
    "result": ("Résultat (produits − charges, valeur absolue)", "repère courant : 5 % à 10 %"),
    "total_assets": (
        "Total de l'actif (balance de clôture, classification déclarée)",
        "repère courant : 1 % à 2 %",
    ),
    "equity": (
        "Capitaux propres (balance de clôture, classification déclarée)",
        "repère courant : 1 % à 5 %",
    ),
    "manual": ("Montant saisi par l'auditeur", "—"),
}
PRACTICE_NOTE = (
    "Les fourchettes sont des repères de pratique couramment "
    "cités, non normatifs : le choix du repère et des "
    "pourcentages relève du jugement professionnel de l'auditeur et doit être justifié."
)
Q = Decimal("0.01")


class MaterialityPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    benchmark: Benchmark
    benchmark_value: Decimal | None = Field(default=None, gt=0)  # requis pour « manual »
    pct: Decimal = Field(gt=0, le=20)  # % du repère → seuil de signification global
    performance_pct: Decimal = Field(default=Decimal(75), gt=0, le=100)  # % du seuil global
    trivial_pct: Decimal = Field(default=Decimal(5), gt=0, le=50)  # % du seuil global
    justification: str = Field(min_length=10, max_length=4000)
    decided_by: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _manual(self) -> "MaterialityPlan":
        if self.benchmark == "manual" and self.benchmark_value is None:
            raise ValueError("Repère manuel : montant requis.")
        return self


def compute_thresholds(base: Decimal, plan: MaterialityPlan) -> dict[str, Decimal]:
    overall = (base * plan.pct / 100).quantize(Q, ROUND_HALF_UP)
    perf = (overall * plan.performance_pct / 100).quantize(Q, ROUND_HALF_UP)
    trivial = (overall * plan.trivial_pct / 100).quantize(Q, ROUND_HALF_UP)
    return {"overall": overall, "performance": perf, "trivial": trivial}


# ---------- cycles ----------


class Cycle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-z_]+$")
    label: str = Field(min_length=1, max_length=120)
    prefixes: list[str] = Field(max_length=60)


DEFAULT_CYCLES: list[dict[str, Any]] = [
    {"key": "equity", "label": "Capitaux propres", "prefixes": ["10", "11", "12", "13", "14", "15"]},
    {"key": "debt", "label": "Emprunts et dettes financières", "prefixes": ["16", "17", "18"]},
    {"key": "fixed_assets", "label": "Immobilisations", "prefixes": ["2", "68", "78"]},
    {"key": "inventory", "label": "Stocks", "prefixes": ["3", "603"]},
    {"key": "purchases", "label": "Achats – fournisseurs", "prefixes": ["40", "60", "61", "62", "63"]},
    {"key": "sales", "label": "Ventes – clients", "prefixes": ["41", "70", "71", "72", "73"]},
    {"key": "payroll", "label": "Personnel et organismes sociaux", "prefixes": ["42", "43", "66"]},
    {"key": "taxes", "label": "Impôts et taxes", "prefixes": ["44", "64", "89"]},
    {"key": "other_third", "label": "Autres tiers", "prefixes": ["45", "46", "47", "48", "49"]},
    {"key": "treasury", "label": "Trésorerie", "prefixes": ["5"]},
    {"key": "financial", "label": "Charges et produits financiers", "prefixes": ["67", "77"]},
    {"key": "other_pl", "label": "Autres charges et produits", "prefixes": ["65", "69", "75", "79", "8"]},
]
CYCLES_NOTE = (
    "Regroupement de travail par préfixes (inspiré du plan SYSCOHADA, simplifié), modifiable, non validé. "
    "Un compte non couvert est affiché « Non affecté » : il n'est jamais rattaché arbitrairement."
)


def cycle_of(account: str, cycles: list[Cycle]) -> str | None:
    """Cycle du préfixe le plus long qui couvre le compte."""
    best: tuple[int, str] | None = None
    for c in cycles:
        for p in c.prefixes:
            if account.startswith(p) and (best is None or len(p) > best[0]):
                best = (len(p), c.key)
    return best[1] if best else None


def overlapping(cycles: list[Cycle]) -> list[str]:
    seen: dict[str, str] = {}
    out = []
    for c in cycles:
        for p in c.prefixes:
            if p in seen and seen[p] != c.key:
                out.append(f"{p} ({seen[p]} / {c.key})")
            seen[p] = c.key
    return out


# ---------- bibliothèque de procédures ----------

ASSERTIONS = {
    "E": "Existence / réalité",
    "C": "Exhaustivité",
    "A": "Exactitude / mesure",
    "V": "Évaluation",
    "S": "Séparation des exercices",
    "D": "Droits et obligations",
    "P": "Présentation",
}
# cycle, titre, assertions, test automatique associé (ou None)
LIBRARY: list[tuple[str, str, str, str | None]] = [
    ("journal", "Contrôler l'équilibre de chaque pièce du journal", "A", "unbalanced_entries"),
    ("journal", "Rechercher les doublons de saisie", "E A", "duplicate_lines"),
    ("journal", "Contrôler la continuité de la numérotation des pièces", "C", "sequence_gaps"),
    ("journal", "Examiner les associations de comptes inhabituelles", "E A", "rare_account_pairs"),
    (
        "journal",
        "Examiner les libellés évoquant corrections, annulations, divers",
        "E A",
        "sensitive_keywords",
    ),
    ("journal", "Examiner les montants juste sous le seuil de travail", "E", "near_threshold"),
    ("journal", "Examiner les écritures significatives du week-end", "E", "weekend_entries"),
    ("journal", "Examiner les écritures sans libellé", "E", "missing_description"),
    ("journal", "Analyser la distribution des montants (Benford)", "E A", "benford"),
    ("journal", "Examiner les écritures ≥ seuil de travail (revue exhaustive)", "E A", "above_materiality"),
    ("journal", "Examiner les montants ronds significatifs", "E", "round_amounts"),
    (
        "journal",
        "Vérifier l'existence d'une pièce justificative pour les écritures significatives",
        "E A",
        "unsupported_entries",
    ),
    ("equity", "Rapprocher les capitaux propres des décisions d'assemblée et des statuts", "E D P", None),
    ("equity", "Vérifier l'affectation du résultat de l'exercice précédent", "A P", None),
    (
        "debt",
        "Rapprocher les soldes d'emprunts des tableaux d'amortissement et des confirmations bancaires",
        "E C A",
        None,
    ),
    ("debt", "Vérifier le classement long terme / court terme et les intérêts courus", "S P", None),
    (
        "fixed_assets",
        "Examiner les acquisitions et cessions significatives (pièces justificatives)",
        "E D A",
        None,
    ),
    ("fixed_assets", "Recalculer les dotations aux amortissements", "V A", None),
    ("inventory", "Assister à l'inventaire physique ou en exploiter les résultats", "E C", None),
    ("inventory", "Contrôler la valorisation et les dépréciations des stocks", "V", None),
    ("purchases", "Circulariser ou rapprocher les principaux soldes fournisseurs", "E C", None),
    ("purchases", "Rechercher les dettes non comptabilisées (factures reçues après clôture)", "C S", None),
    ("sales", "Circulariser ou rapprocher les principaux soldes clients", "E D", None),
    ("sales", "Contrôler la séparation des exercices sur les ventes de fin d'année", "S", "period_end"),
    ("sales", "Examiner les créances anciennes et les dépréciations", "V", None),
    ("payroll", "Rapprocher la masse salariale des états de paie et des déclarations sociales", "A C", None),
    ("taxes", "Rapprocher les soldes fiscaux des déclarations déposées", "A C", None),
    ("treasury", "Rapprocher les soldes bancaires des relevés et confirmations", "E C A", None),
    ("treasury", "Examiner les contre-passations de début d'exercice suivant", "S", "post_closing_reversals"),
    ("other_third", "Analyser les comptes d'attente et de régularisation", "E V", None),
    ("financial", "Rapprocher les charges financières des emprunts", "A C", None),
    ("other_pl", "Examiner les produits et charges exceptionnels (hors activités ordinaires)", "E P", None),
]
LIBRARY_NOTE = (
    "Bibliothèque de travail proposée par l'outil : procédures "
    "génériques à adapter. Elle ne constitue pas un "
    "programme conforme à une norme d'audit (ISA, normes "
    "locales) et n'a pas été validée par un professionnel."
)
