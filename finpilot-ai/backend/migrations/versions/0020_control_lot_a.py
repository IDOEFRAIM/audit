"""etape III LOT A : objectifs de controle, registre des controles, candidats (schema additif)

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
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


def upgrade() -> None:
    op.create_table(
        "ic_objective",
        *_row(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _j("risk_ids"),
        _j("assertions"),
        _j("cycle_keys"),
        _j("plan_objective_ids"),
        _j("process_ids"),
        sa.Column("origin", sa.String(20), nullable=False, server_default="auditor"),
        sa.Column("library_key", sa.String(80), nullable=True),
        sa.Column("library_version", sa.String(20), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="candidate"),
        sa.Column("rationale", sa.Text(), nullable=True),
        _j("source_refs"),
        _j("evidence_ids"),
        sa.Column("decided_by", sa.String(100), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _j("history"),
    )
    op.create_table(
        "ic_control",
        *_row(),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _j("objective_ids"),
        _j("risk_ids"),
        _j("cycle_keys"),
        _j("process_ids"),
        _j("activity_refs"),
        _j("actor_ids"),
        _j("system_ids"),
        sa.Column("control_type", sa.String(12), nullable=False, server_default="unknown"),
        sa.Column("execution_mode", sa.String(18), nullable=False, server_default="unknown"),
        sa.Column("frequency", sa.String(200), nullable=True),
        sa.Column("frequency_basis", sa.String(12), nullable=True),
        sa.Column("trigger", sa.Text(), nullable=True),
        sa.Column("execution_description", sa.Text(), nullable=True),
        _j("expected_documents"),
        _j("planned_exceptions"),
        sa.Column("limits", sa.Text(), nullable=True),
        _j("unknown_fields"),
        _j("evidence_ids"),
        _j("source_refs"),
        sa.Column("identification_status", sa.String(12), nullable=False, server_default="identified"),
        sa.Column("drop_reason", sa.Text(), nullable=True),
        sa.Column("design_status", sa.String(20), nullable=False, server_default="not_assessed"),
        sa.Column("implementation_status", sa.String(20), nullable=False, server_default="not_verified"),
        sa.Column("operating_status", sa.String(20), nullable=False, server_default="not_tested"),
        sa.Column("review_state", sa.String(12), nullable=False, server_default="draft"),
        sa.Column("review_by", sa.String(100), nullable=True),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _j("history"),
    )
    op.create_table(
        "ic_candidate",
        *_row(),
        sa.Column("source_key", sa.String(220), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("basis", sa.String(12), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        _j("context", "{}"),
        _j("source_ref", "{}"),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("state", sa.String(12), nullable=False, server_default="candidate"),
        sa.Column("control_id", sa.String(32), nullable=True, index=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        _j("link_history"),
        _j("text_history"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_state", sa.String(12), nullable=False, server_default="up_to_date"),
        sa.Column("replaced_by_key", sa.String(220), nullable=True),
        sa.Column("source_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("uq_ic_candidate_source", "ic_candidate", ["engagement_id", "source_key"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_ic_candidate_source", table_name="ic_candidate")
    op.drop_table("ic_candidate")
    op.drop_table("ic_control")
    op.drop_table("ic_objective")
