"""Contrats de l'enquete financiere deterministe. Aucun champ n'est produit par un LLM."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

Aggregate = Literal["expenses", "revenue", "result"]
PeriodState = Literal["absent", "no_movement", "incomplete", "confirmed_zero", "ok"]
FindingKind = Literal["total", "contributor", "concentration", "scope", "offset", "data_state", "anomaly",
                      "no_cause"]
FindingSeverity = Literal["info", "attention"]
VariationStatus =Literal["defined", "reference_zero", "period_without_movement", "not_comparable"]

SIGN_CONVENTION: dict[str, str] = {
    "expenses": "Charges : montant = Σ(débit − crédit) des comptes de charges ; positif = charge. "
                "Contribution positive = le compte augmente les charges.",
    "revenue": "Produits : montant = −Σ(débit − crédit) des comptes de produits ; positif = produit. "
               "Contribution positive = le compte augmente les produits.",
    "result": "Résultat : montant = −Σ(débit − crédit) des comptes de classes 6 et 7 ; un produit compte "
              "positivement, une charge négativement. "
              "Contribution positive = le compte améliore le résultat.",
}


class InvestigationScope(BaseModel):
    aggregate: Aggregate
    period_a: str = Field(pattern=r"^[\w\- ]{1,50}$")
    period_b: str = Field(pattern=r"^[\w\- ]{1,50}$")
    source: Literal["journal", "trial_balance"] | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    # Version des donnees analysee (par defaut : la version courante). Permet de reproduire une enquete
    # sur une version historique tant que ses lignes sont conservees.
    version_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class PeriodDiagnostic(BaseModel):
    period: str
    state: PeriodState
    total: Decimal | None
    line_count: int
    notes: list[str] = Field(default_factory=list)


class Contribution(BaseModel):
    account_code: str
    account_label: str | None
    amount_a: Decimal
    amount_b: Decimal
    delta: Decimal  # contribution a la variation totale (convention de signe : voir sign_convention)
    share_of_change_pct: Decimal | None  # delta / variation totale ; None si variation totale nulle
    scope: Literal["both", "only_a", "only_b"]  # compte present dans les deux periodes ou une seule
    effect: Literal["raises", "lowers", "none"]  # effet sur l'agregat


class Reconciliation(BaseModel):
    total_change: Decimal
    sum_of_contributions: Decimal
    residual: Decimal
    reconciled: bool


class RubriqueContribution(BaseModel):
    """Niveau intermediaire Indicateur -> Rubrique -> Compte : regroupement par les 2 premiers chiffres du
    compte. Les libelles de rubriques sont INDICATIFS (mapping non valide) ; les montants sont exacts."""

    key: str
    label: str
    label_source: Literal["mapping_indicatif", "aucun"]
    amount_a: Decimal
    amount_b: Decimal
    delta: Decimal
    share_of_change_pct: Decimal | None
    accounts: list[str]


class ResultComponent(BaseModel):
    """Pour un resultat : produits et charges dans la variation (Δresultat = Δproduits − Δcharges)."""

    name: Literal["revenue", "expenses"]
    label: str
    amount_a: Decimal
    amount_b: Decimal
    delta: Decimal
    effect_on_result: Decimal  # +Δproduits ; −Δcharges
    variation_pct: Decimal | None


class EvidenceLine(BaseModel):
    batch_id: str
    source_row: int
    entry_id: str | None
    entry_date: str | None
    account_code: str
    account_label: str | None
    description: str | None  # donnee importee NON FIABLE, affichee telle quelle (jamais interpretee)
    debit: Decimal | None
    credit: Decimal | None
    effect: Decimal  # effet de la ligne sur l'agregat (meme convention de signe)


class Evidence(BaseModel):
    account_code: str
    period: str
    line_count: int
    lines: list[EvidenceLine]
    truncated: bool
    total_effect: Decimal  # somme sur TOUTES les lignes du compte et de la periode
    matches_contribution: bool  # total_effect == montant de la contribution


class Finding(BaseModel):
    id: str
    kind: FindingKind
    severity: FindingSeverity
    text: str
    accounts: list[str] = Field(default_factory=list)


class Hypothesis(BaseModel):
    id: str
    text: str
    basis: str  # constat qui motive l'hypothese
    verification: str  # comment la confirmer ou l'infirmer
    status: Literal["non_demontree"] = "non_demontree"


class MissingInformation(BaseModel):
    id: str
    text: str


class RelatedAnomaly(BaseModel):
    id: str
    kind: str
    severity: str
    description: str
    rule: str
    source_rows: list[int]
    reason: str  # pourquoi elle est rapprochee de cette enquete


class DataBasis(BaseModel):
    batch_id: str
    original_name: str
    sha256: str
    kind: str


class InvestigationResult(BaseModel):
    scope: InvestigationScope
    status: Literal["completed", "impossible"]
    impossible_reason: str | None = None
    currency: str | None = None
    mapping_name: str | None = None
    mapping_disclaimer: str | None = None
    sign_convention: str
    variation_status: VariationStatus | None = None
    total_a: Decimal | None = None
    total_b: Decimal | None = None
    total_change: Decimal | None = None
    total_change_pct: Decimal | None = None
    diagnostics: list[PeriodDiagnostic] = Field(default_factory=list)
    contributions: list[Contribution] = Field(default_factory=list)
    other_accounts_change: Decimal = Decimal(0)  # somme des contributions non listees (troncature)
    reconciliation: Reconciliation | None = None
    rubriques: list[RubriqueContribution] = Field(default_factory=list)
    components: list[ResultComponent] = Field(default_factory=list)
    components_reconciled: bool | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    suggested_checks: list[str] = Field(default_factory=list)
    related_anomalies: list[RelatedAnomaly] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    data_basis: list[DataBasis] = Field(default_factory=list)
    generated_at: datetime
    data_version: dict[str, Any] | None = None  # provenance : version des donnees utilisee
    rules_version: str | None = None
    run_id: str | None = None  # enregistrement de l'analyse (voir AnalysisRun)
