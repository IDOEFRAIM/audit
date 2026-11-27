"""audit : prise de connaissance, controle interne, suivi des recommandations (ajouts non destructifs)

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("audit_engagement") as b:
        b.add_column(sa.Column("knowledge", sa.JSON(), nullable=True))
    op.create_table(
        "audit_control",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("cycle", sa.String(40), nullable=False),
        sa.Column("risk", sa.Text(), nullable=False),
        sa.Column("risk_level", sa.String(15), nullable=False),
        sa.Column("control", sa.Text(), nullable=False),
        sa.Column("design", sa.String(15), nullable=False),
        sa.Column("operating", sa.String(15), nullable=False),
        sa.Column("procedure_id", sa.String(32), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_control_engagement_id", "audit_control", ["engagement_id"])
    op.create_table(
        "audit_followup",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("finding_id", sa.String(32), sa.ForeignKey("audit_finding.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("owner", sa.String(100), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_followup_engagement_id", "audit_followup", ["engagement_id"])
    op.create_index("ix_audit_followup_finding_id", "audit_followup", ["finding_id"])


def downgrade() -> None:
    op.drop_table("audit_followup")
    op.drop_table("audit_control")
    with op.batch_alter_table("audit_engagement") as b:
        b.drop_column("knowledge")
