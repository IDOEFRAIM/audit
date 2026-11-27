from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.accounting.quality import QualityAlert
from app.imports.normalize import InvalidRow


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    company_name: str | None = Field(default=None, max_length=200)
    chart_of_accounts: str | None = Field(default=None, max_length=50)
    default_currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class OrganizationOut(BaseModel):
    """Un dossier d'analyse = une organisation enrichie (nom du dossier, entreprise, statut)."""

    id: str
    name: str
    company_name: str | None = None
    status: str = "active"
    chart_of_accounts: str | None
    default_currency: str | None
    created_at: datetime | None = None
    updated_at: datetime | None = None


ImportMode = Literal["add", "complete", "replace", "correct"]


class ImportOptions(BaseModel):
    mapping: dict[str, str]
    default_currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    default_period: str | None = Field(default=None, max_length=50)
    accept_invalid_rows: bool = False
    # Semantique explicite (jamais d'ecrasement implicite) :
    #  add      : nouvelle(s) periode(s) ; refuse si une periode est deja couverte par un import du meme type
    #  complete : ajoute des ecritures a une periode existante (journal uniquement)
    #  replace  : remplace entierement l'import `replaces_batch_id`
    #  correct  : comme replace, avec une note de correction obligatoire
    mode: ImportMode = "add"
    replaces_batch_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    change_note: str | None = Field(default=None, max_length=500)


class StagedImport(BaseModel):
    batch_id: str
    kind: Literal["journal", "trial_balance"]
    original_name: str
    sha256: str
    size_bytes: int
    encoding: str | None
    delimiter: str | None
    columns: list[str]
    row_count: int
    preview: list[dict[str, str]]
    suggested_mapping: dict[str, str]
    required_fields: list[str]
    optional_fields: list[str]
    duplicate_of_batch: str | None = Field(
        default=None, description="Un fichier identique (SHA-256) a deja ete importe"
    )


class ImportReport(BaseModel):
    batch_id: str
    kind: Literal["journal", "trial_balance"]
    total_rows: int
    valid_rows: int
    invalid_rows: int
    invalid_row_samples: list[InvalidRow]
    missing_required: list[str]
    alerts: list[QualityAlert]
    checks_not_performed: list[str]
    can_commit: bool
    blocking_reasons: list[str]


class CommitResult(BaseModel):
    report: ImportReport
    status: Literal["committed"]
    imported_rows: int
    skipped_invalid_rows: int
    data_version: dict[str, object] | None = None  # version produite par cet import
    version_created: bool = False


class BatchSummary(BaseModel):
    id: str
    kind: str
    status: str
    original_name: str
    created_at: datetime
    committed_at: datetime | None
    mode: str = "add"
    periods: list[str] = []
    row_count: int | None = None
    replaces_batch_id: str | None = None
    superseded_by_batch_id: str | None = None
    change_note: str | None = None
    sha256: str | None = None
