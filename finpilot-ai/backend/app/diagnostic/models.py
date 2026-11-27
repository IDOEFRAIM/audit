"""Contrats du diagnostic financier (tranche « performance »). Aucun champ n'est produit par un LLM.

Un diagnostic n'a PAS de score global : il est composé de dimensions, chacune avec ses indicateurs, constats,
signaux, hypothèses, informations manquantes et un niveau de certitude justifié. Les statuts sont descriptifs.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.investigation.models import (
    Contribution,
    DataBasis,
    Hypothesis,
    MissingInformation,
    Reconciliation,
    ResultComponent,
    RubriqueContribution,
)

DimensionStatus = Literal["favorable", "watch", "degradation", "insufficient", "not_evaluated"]
STATUS_LABEL: dict[str, str] = {
    "favorable": "Favorable selon les indicateurs disponibles",
    "watch": "À surveiller",
    "degradation": "Dégradation observée",
    "insufficient": "Données insuffisantes",
    "not_evaluated": "Non évalué",
}
MeasureName = Literal["revenue", "expenses", "result"]
MEASURE_LABEL: dict[str, str] = {
    "revenue": "Produits (classe 7)",
    "expenses": "Charges (classe 6)",
    "result": "Résultat (classes 6 et 7)",
}
MEASURE_FORMULA: dict[str, str] = {
    "revenue": "Produits = −Σ(débit − crédit) des comptes de produits du mapping (classe 7 par défaut)",
    "expenses": "Charges = Σ(débit − crédit) des comptes de charges du mapping (classe 6 par défaut)",
    "result": "Résultat = Produits − Charges (activités ordinaires ; classe 8 exclue)",
}


class DiagnosticScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    periods: list[str] | None = Field(default=None, max_length=24)  # None = toutes les périodes importées
    source: Literal["journal", "trial_balance"] | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    version_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    # Seuil de TRAVAIL (non normatif) au-delà duquel une variation est signalée « notable » ; configurable.
    rupture_threshold_pct: Decimal = Field(default=Decimal(30), ge=1, le=1000)
    # Valeur de LECTURE de la liquidité générale (non normative, configurable) : en dessous, « à surveiller ».
    liquidity_reference_ratio: Decimal = Field(default=Decimal(1), gt=0, le=100)


class FinancialFact(BaseModel):
    id: str  # ex. « F:revenue:2024-01 »
    kind: Literal["measure", "ratio"]
    label: str
    period: str
    value: Decimal | None  # None <=> non calculable ; jamais 0 par défaut
    unit: str
    formula: str
    accounts: list[str] = Field(default_factory=list)
    status: Literal["computed", "insufficient_data"]
    reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PeriodReading(BaseModel):
    period: str
    state: Literal["ok", "no_movement", "incomplete"]
    line_count: int
    revenue: Decimal | None
    expenses: Decimal | None
    result: Decimal | None
    notes: list[str] = Field(default_factory=list)


class MeasureDelta(BaseModel):
    name: MeasureName
    label: str
    value_a: Decimal | None
    value_b: Decimal | None
    delta: Decimal | None
    pct: Decimal | None
    status: Literal["defined", "reference_zero", "period_without_movement", "insufficient_data"]
    direction: Literal["up", "down", "flat", "n/a"]
    adverse: (
        bool | None
    )  # défavorable (produits/résultat en baisse, charges en hausse) ; None si non interprétable
    notable: bool  # |variation %| >= seuil de travail
    reason: str | None = None


class Step(BaseModel):
    id: str
    kind: Literal["sequential", "year_over_year"]
    period_a: str
    period_b: str
    consecutive: bool
    measures: list[MeasureDelta]
    components: list[ResultComponent] = Field(default_factory=list)
    components_reconciled: bool | None = None
    contributions: list[Contribution] = Field(default_factory=list)  # comptes, variation du RÉSULTAT
    other_accounts_change: Decimal = Decimal(0)
    reconciliation: Reconciliation | None = None
    rubriques: list[RubriqueContribution] = Field(default_factory=list)
    revenue_up_result_down: bool = False
    drilldown: dict[str, str]  # paramètres de l'investigation (écritures sources) pour ce pas


class DiagnosticFinding(BaseModel):
    id: str
    dimension: str
    kind: Literal["observation", "vigilance", "data_state", "no_cause"]
    severity: Literal["info", "attention"]
    text: str
    fact_ids: list[str] = Field(default_factory=list)
    step_id: str | None = None
    accounts: list[str] = Field(default_factory=list)


class Certainty(BaseModel):
    level: Literal["limited", "moderate", "insufficient"]
    justification: list[str]


class DiagnosticDimension(BaseModel):
    key: str
    label: str
    status: DimensionStatus
    status_label: str
    status_basis: list[str]  # règle qui a produit le statut (traçable)
    fact_ids: list[str] = Field(default_factory=list)
    finding_ids: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    certainty: Certainty


class NotComputable(BaseModel):
    code: str
    label: str
    reason: str
    prerequisite: str


class Comparability(BaseModel):
    granularity: Literal["monthly", "annual", "unknown"]
    periods: list[str]
    gaps: list[str]
    equivalent_periods_available: bool
    notes: list[str]


class BalanceIndicator(BaseModel):
    code: str
    dimension: Literal["liquidity", "structure", "working_capital", "treasury"]
    label: str
    value: Decimal | None
    unit: str
    formula: str
    needs: list[str]  # catégories de la classification nécessaires
    status: Literal["computed", "insufficient_data"]
    reason: str | None = None


class UnclassifiedAccount(BaseModel):
    account_code: str
    account_label: str | None
    balance: Decimal  # solde net débit − crédit


class BalanceReading(BaseModel):
    period: str
    usable: bool
    reasons: list[str] = Field(default_factory=list)
    amounts: dict[str, Decimal | None] = Field(default_factory=dict)  # montant par catégorie déclarée
    result_added: Decimal | None = None
    assumptions: list[str] = Field(default_factory=list)
    indicators: list[BalanceIndicator] = Field(default_factory=list)
    identity_gap: Decimal | None = None  # FRNG − BFR − trésorerie nette ; None si non vérifiable
    unclassified: list[UnclassifiedAccount] = Field(default_factory=list)
    sign_warnings: list[str] = Field(default_factory=list)


class BalanceDelta(BaseModel):
    code: str
    label: str
    period_a: str
    period_b: str
    consecutive: bool
    value_a: Decimal | None
    value_b: Decimal | None
    delta: Decimal | None
    pct: Decimal | None
    adverse: bool | None


class FundsLine(BaseModel):
    key: str
    label: str
    group: str
    value_a: Decimal
    value_b: Decimal
    delta: Decimal
    kind: Literal["use", "resource", "neutral"]  # emploi | ressource | sans variation
    amount: Decimal  # valeur absolue de la variation


class FundsFlow(BaseModel):
    period_a: str
    period_b: str
    consecutive: bool
    lines: list[FundsLine] = Field(default_factory=list)
    total_uses: Decimal | None = None  # None : non calculé (catégories manquantes ou rapprochement non nul)
    total_resources: Decimal | None = None
    reconciled: bool | None = None  # None : non vérifiable
    shares_a: dict[str, Decimal] | None = None  # part de chaque poste dans le total de son côté (%)
    shares_b: dict[str, Decimal] | None = None
    notes: list[str] = Field(default_factory=list)
    limits: str = ""


class BalanceSection(BaseModel):
    status: Literal["not_provided", "incomplete", "declared"]
    classification: dict[str, Any] | None = None  # copie de la classification utilisée (traçabilité)
    classification_fingerprint: str | None = None
    missing_categories: list[str] = Field(default_factory=list)
    periods: list[BalanceReading] = Field(default_factory=list)
    deltas: list[BalanceDelta] = Field(default_factory=list)
    funds: list[FundsFlow] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class DiagnosticResult(BaseModel):
    scope: DiagnosticScope
    status: Literal["completed", "impossible"]
    impossible_reason: str | None = None
    currency: str | None = None
    source: str | None = None
    mapping_name: str | None = None
    mapping_disclaimer: str | None = None
    global_statement: str = ""  # jamais un verdict global : indique ce qui est (ou non) évalué
    comparability: Comparability | None = None
    readings: list[PeriodReading] = Field(default_factory=list)
    facts: list[FinancialFact] = Field(default_factory=list)
    steps: list[Step] = Field(default_factory=list)
    balance: BalanceSection | None = None
    dimensions: list[DiagnosticDimension] = Field(default_factory=list)
    findings: list[DiagnosticFinding] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    suggested_checks: list[str] = Field(default_factory=list)
    not_computable: list[NotComputable] = Field(default_factory=list)
    formulas: dict[str, str] = Field(default_factory=dict)
    thresholds: dict[str, Any] = Field(default_factory=dict)
    data_basis: list[DataBasis] = Field(default_factory=list)
    generated_at: datetime
    data_version: dict[str, Any] | None = None
    rules_version: str | None = None
    run_id: str | None = None
