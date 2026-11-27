"""notes de l'utilisateur sur les analyses (ajout d'une table, non destructif)

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analysis_note",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("organization_id", sa.String(length=32), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("run_id", sa.String(length=32), sa.ForeignKey("analysis_run.id"), nullable=False),
        sa.Column("data_version_id", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_analysis_note_organization_id", "analysis_note", ["organization_id"])
    op.create_index("ix_analysis_note_run_id", "analysis_note", ["run_id"])


def downgrade() -> None:
    op.drop_table("analysis_note")
