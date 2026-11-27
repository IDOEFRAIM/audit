"""mission d'audit complete : planification, programme, echantillons audites, anomalies, points d'audit
(ajout de colonnes nullables et de tables, non destructif)

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

FK_ENG = "audit_engagement.id"


def upgrade() -> None:
    with op.batch_alter_table("audit_engagement") as b:
        b.add_column(sa.Column("planning", sa.JSON(), nullable=True))
        b.add_column(sa.Column("performance_materiality", sa.Text(), nullable=True))
        b.add_column(sa.Column("trivial_threshold", sa.Text(), nullable=True))
        b.add_column(sa.Column("conclusion", sa.Text(), nullable=True))
    op.create_table(
        "audit_procedure",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey(FK_ENG), nullable=False),
        sa.Column("cycle", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("assertions", sa.String(40), nullable=False),
        sa.Column("test_code", sa.String(40), nullable=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("workpaper_ids", sa.JSON(), nullable=False),
        sa.Column("conclusion", sa.Text(), nullable=True),
        sa.Column("na_reason", sa.Text(), nullable=True),
        sa.Column("prepared_by", sa.String(100), nullable=True),
        sa.Column("prepared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.String(100), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_procedure_engagement_id", "audit_procedure", ["engagement_id"])
    op.create_table(
        "audit_sample_item",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("workpaper_id", sa.String(32), sa.ForeignKey("audit_workpaper.id"), nullable=False),
        sa.Column("item_ref", sa.String(40), nullable=False),
        sa.Column("audited_value", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("auditor", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_sample_item_workpaper_id", "audit_sample_item", ["workpaper_id"])
    op.create_table(
        "audit_misstatement",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey(FK_ENG), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("cycle", sa.String(40), nullable=True),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("amount", sa.Text(), nullable=False),
        sa.Column("effect_result", sa.Text(), nullable=False),
        sa.Column("effect_equity", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("workpaper_id", sa.String(32), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("decided_by", sa.String(100), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_misstatement_engagement_id", "audit_misstatement", ["engagement_id"])
    op.create_table(
        "audit_finding",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey(FK_ENG), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("observation", sa.Text(), nullable=False),
        sa.Column("risk", sa.String(10), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("management_response", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("procedure_id", sa.String(32), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_finding_engagement_id", "audit_finding", ["engagement_id"])


def downgrade() -> None:
    op.drop_table("audit_finding")
    op.drop_table("audit_misstatement")
    op.drop_table("audit_sample_item")
    op.drop_table("audit_procedure")
    with op.batch_alter_table("audit_engagement") as b:
        b.drop_column("conclusion")
        b.drop_column("trivial_threshold")
        b.drop_column("performance_materiality")
        b.drop_column("planning")
