from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class Metric(BaseModel):
    code: str
    label: str
    value: Decimal | None  # None <=> "Données insuffisantes" ; jamais 0 par defaut
    unit: str  # code devise, "%" ou "ratio"
    period: str
    formula: str
    source_accounts: list[str]
    source_batches: list[str]
    source_row_count: int
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    status: Literal["computed", "insufficient_data"]
    reason: str | None = None  # motif si non calculable


class PeriodPoint(BaseModel):
    period: str
    revenue: Decimal | None
    expenses: Decimal | None
    result: Decimal | None


class BreakdownItem(BaseModel):
    key: str
    label: str
    amount: Decimal
    share_pct: Decimal | None


class AccountContribution(BaseModel):
    account_code: str
    account_label: str | None
    kind: Literal["revenue", "expense"]
    amount: Decimal


class BatchRef(BaseModel):
    batch_id: str
    original_name: str
    kind: str
    row_count: int


class DataQuality(BaseModel):
    batches: list[BatchRef]
    open_anomalies: dict[str, int]
    notes: list[str]


class AnalysisResult(BaseModel):
    organization_id: str
    source: Literal["journal", "trial_balance"] | None
    available_sources: list[str]
    currency: str | None
    mapping_name: str | None
    mapping_disclaimer: str | None = None
    periods: list[str]
    metrics: list[Metric]
    series: list[PeriodPoint]
    expense_breakdown: list[BreakdownItem]
    top_accounts: list[AccountContribution]
    data_quality: DataQuality
    no_data: bool = False
    message: str | None = None


class AccountImpact(BaseModel):
    account_code: str
    account_label: str | None
    amount_a: Decimal
    amount_b: Decimal
    impact_on_result: Decimal  # >0 : ameliore le resultat ; <0 : le degrade


class DeltaValue(BaseModel):
    name: str
    value_a: Decimal | None
    value_b: Decimal | None
    delta: Decimal | None
    delta_pct: Decimal | None
    reason: str | None = None
    # defined : ecart interpretable ; reference_zero : variation relative non definie ;
    # period_without_movement : une periode n'a aucun mouvement sur ces comptes (!= zero confirme) ;
    # insufficient_data : donnees absentes.
    status: Literal["defined", "reference_zero", "period_without_movement", "insufficient_data"] = "defined"


class Comparison(BaseModel):
    period_a: str
    period_b: str
    currency: str | None
    deltas: list[DeltaValue]
    account_impacts: list[AccountImpact]
    formula: str
