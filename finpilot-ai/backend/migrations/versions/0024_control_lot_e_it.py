"""etape III LOT E : perimetre informatique, comptes, enregistrements d'examen, interfaces, rapprochements, dependances

Migration ADDITIVE : six nouvelles tables ; aucune table existante n'est modifiee (migrations 0020 a 0023 inchangees).

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def _row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True),
    ]


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def _s(name: str, n: int, nullable: bool = True, default: str | None = None) -> sa.Column:
    return sa.Column(name, sa.String(n), nullable=nullable, server_default=default)


def _t(name: str) -> sa.Column:
    return sa.Column(name, sa.Text(), nullable=True)


def _d(name: str) -> sa.Column:
    return sa.Column(name, sa.Date(), nullable=True)


def _i(name: str, default: str = "1") -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "ic_it_scope", *_row(),
        _s("system_id", 32, False), sa.Column("significant", sa.Boolean(), nullable=True), _t("significance_note"), _d("period_from"), _d("period_to"), _s("app_version", 80),
        _j("modules"), _s("environment", 120), _j("sites"), _j("process_ids"), _j("data_examined"), _j("domains_in"), _j("domains_out"), _t("access_limits"), _j("changes"),
        _s("source_fingerprint", 40), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_it_scope_system_id", "ic_it_scope", ["system_id"])
    op.create_table(
        "ic_it_account", *_row(),
        _s("system_id", 32, False), _s("account_ref", 120, False), _s("person_id", 32), _s("function_id", 32), _s("profile", 200), _j("rights_declared"), _j("rights_observed"),
        _s("account_kind", 12, False, "individual"), _s("status", 10, False, "unknown"), _d("granted_on"), _d("modified_on"), _d("disabled_on"), _s("granted_by", 200), _d("last_activity"), _d("person_left_on"),
        _s("verification", 10, False, "declared"), _j("business_meaning"), _t("source"), _j("evidence_ids"), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_it_account_system_id", "ic_it_account", ["system_id"])
    op.create_table(
        "ic_it_record", *_row(),
        _s("system_id", 32, False), _s("kind", 14, False), _s("ref", 120), sa.Column("title", sa.String(300), nullable=False), _d("occurred_on"), _d("period_from"), _d("period_to"),
        _s("status", 12, False, "declared"), _j("control_ids"), _j("data", "{}"), _j("evidence_ids"), _t("limits"), _s("source_fingerprint", 40), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_it_record_system_id", "ic_it_record", ["system_id"])
    op.create_index("ix_ic_it_record_kind", "ic_it_record", ["kind"])
    op.create_table(
        "ic_it_interface", *_row(),
        _s("source_system_id", 32), _s("dest_system_id", 32), sa.Column("title", sa.String(300), nullable=False), _s("data_nature", 300), _s("frequency", 80), _s("mode", 80),
        _s("trigger", 200), _s("owner", 200), _j("controls", "{}"), _j("recon_config", "{}"), _j("evidence_ids"), _i("version"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_it_recon", *_row(),
        _s("interface_id", 32), _s("source_population_id", 32, False), _s("dest_population_id", 32, False), _s("source_fingerprint", 32), _s("dest_fingerprint", 32),
        _i("source_version"), _i("dest_version"), _j("params", "{}"), _j("results", "{}"), _j("decisions"), _s("population_id", 32), _s("run_hash", 40),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_it_dependency", *_row(),
        _s("control_id", 32, False), _s("system_id", 32, False), _s("domain", 14, False), sa.Column("note", sa.Text(), nullable=False), _s("state", 10, False, "proposed"),
        _s("decided_by", 100), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_it_dependency_control_id", "ic_it_dependency", ["control_id"])
    op.create_index("ix_ic_it_dependency_system_id", "ic_it_dependency", ["system_id"])


def downgrade() -> None:
    for t in ("ic_it_dependency", "ic_it_recon", "ic_it_interface", "ic_it_record", "ic_it_account", "ic_it_scope"):
        op.drop_table(t)
