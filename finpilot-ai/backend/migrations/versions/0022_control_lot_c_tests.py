"""etape III LOT C : appreciations, cheminements, populations, echantillons, tests d'attributs, resultats, exceptions

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def _row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False, index=True
        ),
    ]


def _j(name: str, default: str = "[]") -> sa.Column:
    return sa.Column(name, sa.JSON(), nullable=False, server_default=default)


def _s(name: str, n: int, nullable: bool = True, default: str | None = None) -> sa.Column:
    return sa.Column(name, sa.String(n), nullable=nullable, server_default=default)


def _t(name: str) -> sa.Column:
    return sa.Column(name, sa.Text(), nullable=True)


def _d(name: str) -> sa.Column:
    return sa.Column(name, sa.Date(), nullable=True)


def _dt(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _i(name: str, default: str = "0", nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=nullable, server_default=None if nullable else default)


def upgrade() -> None:
    op.create_table(
        "ic_assessment", *_row(),
        _s("kind", 16, False), _s("control_id", 32, False), _i("control_version", "1"), _s("title", 300), _t("scope"), _d("period_from"), _d("period_to"),
        _j("risk_ids"), _j("objective_ids"), _j("assertions"), _j("process_ids"), _t("expected"), _t("observed"), _j("criteria"), _j("methods"),
        _d("verified_on"), _j("people"), _j("operations"), _j("documents"), _j("systems"), _j("deviations"), _t("limits"), _t("info_examined"),
        _j("source_refs"), _j("evidence_ids"), _j("contradiction_refs"), _j("test_ids"), _j("walkthrough_ids"),
        _s("result", 20, False, "not_assessed"), _t("conclusion"), _s("review_state", 10, False, "draft"), _s("review_by", 100), _dt("review_at"), _t("review_note"),
        _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_assessment_control_id", "ic_assessment", ["control_id"])
    op.create_table(
        "ic_walkthrough", *_row(),
        _s("process_id", 32, False), _i("process_version", "1"), _s("process_fingerprint", 32), _s("control_id", 32), _s("transaction_ref", 120, False),
        _t("description"), _d("performed_on"), _j("steps"), _t("limits"), _s("status", 10, False, "draft"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_walkthrough_process_id", "ic_walkthrough", ["process_id"])
    op.create_table(
        "ic_population", *_row(),
        _s("title", 300, False), _t("description"), _s("source_kind", 20, False, "manual"), _s("source_label", 300), _s("data_version_id", 32),
        _d("period_from"), _d("period_to"), _t("inclusion"), _t("exclusion"), _s("unit", 80, False, "élément"), _i("declared_count", nullable=True),
        _j("required_fields"), _j("fields"), _s("currency", 3), _j("excluded_rows"), _j("quality", "{}"),
        _s("verification_state", 14, False, "unverified"), _t("verification_note"), _s("verified_by", 100), _dt("verified_at"), _s("fingerprint", 32), _t("limits"),
        _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_table(
        "ic_pop_item", *_row(),
        _s("population_id", 32, False), _i("seq"), _s("ref", 120, False), _d("item_date"), sa.Column("amount", sa.Text(), nullable=True), _j("data", "{}"),
    )  # fmt: skip
    op.create_index("ix_ic_pop_item_population_id", "ic_pop_item", ["population_id"])
    op.create_index("uq_ic_pop_item_ref", "ic_pop_item", ["population_id", "ref", "seq"], unique=True)
    op.create_table(
        "ic_test", *_row(),
        _s("control_id", 32, False), _i("control_version", "1"), _s("title", 300, False), _t("objective"), _j("risk_ids"), _j("assertions"), _j("cycle_keys"), _j("process_ids"),
        _t("scope"), _d("period_from"), _d("period_to"), _s("owner", 100), _s("population_id", 32), _s("sampling_unit", 80), _s("method", 14),
        _i("sample_size", nullable=True), _t("method_justification"), _t("size_justification"), _j("size_params", "{}"), _t("exception_criteria"), _j("expected_evidence"),
        _t("limits"), _d("due_date"), _s("plan_task_id", 32), _s("procedure_id", 32), _j("reuse_of"), _s("work_state", 12, False, "planned"),
        _s("decision", 10, False, "retained"), _t("decision_note"), _j("coverage"), _d("intermediate_date"), _t("followup_work"),
        _s("conclusion", 14, False, "not_concluded"), _j("conclusion_text", "{}"), _s("conclusion_by", 100), _dt("conclusion_at"), _j("workpaper_ids"), _j("review", "{}"),
        _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_test_control_id", "ic_test", ["control_id"])
    op.create_table(
        "ic_test_attribute", *_row(),
        _s("test_id", 32, False), _s("key", 40, False), _s("label", 300, False), _t("description"), _t("criterion"), _s("check_type", 20, False, "manual"),
        _j("rule", "{}"), _s("criterion_source", 300), _t("expected_evidence"), _t("applicability"), sa.Column("mandatory", sa.Boolean(), nullable=False, server_default=sa.true()),
        _i("position"), _i("version", "1"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_test_attribute_test_id", "ic_test_attribute", ["test_id"])
    op.create_table(
        "ic_sample", *_row(),
        _s("test_id", 32, False), _s("population_id", 32, False), _s("population_fingerprint", 32), _i("population_version", "1"), _s("method", 14, False),
        _s("kind", 14, False, "probabilistic"), _j("params", "{}"), _s("seed", 80), _i("population_count"), _j("items"), _t("note"), _t("limits"),
        _s("state", 10, False, "active"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_sample_test_id", "ic_sample", ["test_id"])
    op.create_table(
        "ic_result", *_row(),
        _s("test_id", 32, False), _s("sample_id", 32, False), _s("item_ref", 120, False), _i("item_seq"), _s("attribute_id", 32, False), _i("attribute_version", "1"),
        _s("value", 14, False, "not_tested"), _s("absence_kind", 14), _t("expected_value"), _t("observed_value"), _j("evidence_ids"), _s("document_ref", 300),
        _s("document_version", 60), _t("comment"), _t("explanation"), _j("auto", "{}"), _s("auto_state", 10), _t("auto_note"), _s("tested_by", 100), _dt("tested_at"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_result_test_id", "ic_result", ["test_id"])
    op.create_index(
        "uq_ic_result_cell", "ic_result", ["test_id", "item_ref", "item_seq", "attribute_id"], unique=True
    )
    op.create_table(
        "ic_exception", *_row(),
        _s("test_id", 32, False), _s("result_id", 32, False), _s("item_ref", 120, False), _s("attribute_id", 32, False), _t("expected_value"), _t("observed_value"), _t("source"),
        _j("evidence_ids"), _t("explanation"), sa.Column("cause_known", sa.Boolean(), nullable=True), _t("cause"), _t("effect"), _j("risk_ids"), _t("info_needed"),
        _s("compensating_control_id", 32), _s("decision", 10, False, "open"), _t("decision_note"), _s("decided_by", 100), _s("review_state", 10, False, "draft"),
        _j("raw", "{}"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_exception_test_id", "ic_exception", ["test_id"])
    op.create_index("ix_ic_exception_result_id", "ic_exception", ["result_id"])
    op.create_table(
        "ic_risk_proposal", *_row(),
        _s("risk_id", 32, False), _s("prior_level", 15, False), _s("proposed_level", 15, False), sa.Column("justification", sa.Text(), nullable=False),
        _j("control_ids"), _j("test_ids"), _j("assessment_ids"), _j("evidence_ids"), _t("limits"), _t("planning_impact"), _s("status", 10, False, "proposed"), _j("history"),
    )  # fmt: skip
    op.create_index("ix_ic_risk_proposal_risk_id", "ic_risk_proposal", ["risk_id"])


def downgrade() -> None:
    for t in (
        "ic_risk_proposal",
        "ic_exception",
        "ic_result",
        "ic_sample",
        "ic_test_attribute",
        "ic_test",
        "ic_pop_item",
        "ic_population",
        "ic_walkthrough",
        "ic_assessment",
    ):
        op.drop_table(t)
