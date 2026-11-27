"""module d'audit : missions, feuilles de travail, revues (ajout de tables, non destructif)

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_engagement",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("materiality", sa.Text(), nullable=False),
        sa.Column("materiality_basis", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("closed_by", sa.String(100), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_engagement_organization_id", "audit_engagement", ["organization_id"])
    op.create_table(
        "audit_workpaper",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("engagement_id", sa.String(32), sa.ForeignKey("audit_engagement.id"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("data_version_id", sa.String(32), sa.ForeignKey("data_version.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("engine_version", sa.String(40), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_workpaper_engagement_id", "audit_workpaper", ["engagement_id"])
    op.create_index("ix_audit_workpaper_organization_id", "audit_workpaper", ["organization_id"])
    op.create_table(
        "audit_review",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("workpaper_id", sa.String(32), sa.ForeignKey("audit_workpaper.id"), nullable=False),
        sa.Column("item_ref", sa.String(40), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("reviewer", sa.String(100), nullable=False),
        sa.Column("data_version_id", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_review_workpaper_id", "audit_review", ["workpaper_id"])


def downgrade() -> None:
    op.drop_table("audit_review")
    op.drop_table("audit_workpaper")
    op.drop_table("audit_engagement")
