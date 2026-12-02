"""pointage bancaire en lot 1-n / n-1 : table de liaison (ajout non destructif)

Revision ID: 0013
Revises: 0012
"""
import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_bank_group_item",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("match_id", sa.String(32), sa.ForeignKey("audit_bank_match.id"), nullable=False),
        sa.Column("bank_line_id", sa.String(32), nullable=True),
        sa.Column("entry_source_row", sa.Integer(), nullable=True),
    )
    op.create_index("ix_audit_bank_group_item_match_id", "audit_bank_group_item", ["match_id"])


def downgrade() -> None:
    op.drop_table("audit_bank_group_item")
