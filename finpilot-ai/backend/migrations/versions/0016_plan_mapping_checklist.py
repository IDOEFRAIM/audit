"""corrections manuelles du mapping des comptes et checklist documentaire de la planification

Revision ID: 0016
Revises: 0015
"""
import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("plan_risk") as b:
        b.add_column(sa.Column("lineage", sa.JSON(), nullable=False, server_default="{}"))
        b.add_column(sa.Column("grid_version", sa.Integer(), nullable=True))
    with op.batch_alter_table("plan_task") as b:
        b.add_column(sa.Column("desirable_skills", sa.JSON(), nullable=False, server_default="[]"))
        b.add_column(sa.Column("min_experience", sa.String(15), nullable=True))
    with op.batch_alter_table("plan_auditor") as b:
        b.add_column(sa.Column("verified_skills", sa.JSON(), nullable=False, server_default="[]"))
    op.create_table(
        "plan_risk_grid",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False, unique=True),
        sa.Column("mapping", sa.JSON(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("author", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "plan_account_override",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("account", sa.String(40), nullable=False),
        sa.Column("cycle_key", sa.String(40), nullable=False),
        sa.Column("justification", sa.Text(), nullable=False),
        sa.Column("provisional", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_plan_account_override_engagement_id", "plan_account_override", ["engagement_id"])
    op.create_index("uq_plan_override_account", "plan_account_override", ["engagement_id", "account"], unique=True)
    op.create_table(
        "plan_checklist_item",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("key", sa.String(60), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("cycle_key", sa.String(40), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(15), nullable=False, server_default="expected"),
        sa.Column("requested_on", sa.Date(), nullable=True),
        sa.Column("received_on", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("plan_document_id", sa.String(32), nullable=True),
        sa.Column("origin", sa.String(10), nullable=False, server_default="library"),
        sa.Column("created_by", sa.String(100), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_plan_checklist_item_engagement_id", "plan_checklist_item", ["engagement_id"])
    op.create_index("ix_plan_checklist_eng_key", "plan_checklist_item", ["engagement_id", "key"])


def downgrade() -> None:
    op.drop_table("plan_risk_grid")
    with op.batch_alter_table("plan_auditor") as b:
        b.drop_column("verified_skills")
    with op.batch_alter_table("plan_task") as b:
        b.drop_column("min_experience")
        b.drop_column("desirable_skills")
    with op.batch_alter_table("plan_risk") as b:
        b.drop_column("grid_version")
        b.drop_column("lineage")
    op.drop_table("plan_checklist_item")
    op.drop_table("plan_account_override")
